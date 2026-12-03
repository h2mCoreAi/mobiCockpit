"""Game-controller axis reading (rule 12: read-only) and the throttle logic ported from the owner's mobiThrottle.

Devices and axes come from the Windows joystick interface (winmm `joyGetPosEx`) through a private ctypes handle: no handle is kept
between reads, so a device that is unplugged can never leave a stale pointer behind. Nothing is ever sent to a device.

The device layer (`Winmm`) is injectable, so everything else here is pure and tested with a fake. Values are -1..1.
"""
import math
import sys

AXIS_NAMES = ("X", "Y", "Z", "R", "U", "V")              # winmm order
JOYERR_NOERROR, JOYERR_UNPLUGGED = 0, 167
JOY_RETURNALL = 0xFF
HAS_AXIS_BIT = {"Z": 1, "R": 2, "U": 4, "V": 8}          # JOYCAPS_HASZ, HASR, HASU, HASV in wCaps
OEM_KEY = r"System\CurrentControlSet\Control\MediaProperties\PrivateProperties\Joystick\OEM"
MAX_ID = 16

DETECT_SECONDS = 3.0
DETECT_MIN_TRAVEL = 0.25                                  # an axis must sweep at least this much (of 2.0)
DETECT_CENTER_BAND = 0.15                                 # a final value this close to its start = a sprung stick axis
REST_WINDOW, REST_SPAN = 30, 0.05                         # ~0.5 s at 60 Hz; a window this still counts as "at rest"
MIN_DEADZONE = 0.02


class DeviceGone(Exception):
    """The device was unplugged or could not be read."""


# ------------------------------------------------------------------ pure helpers
def normalise(v, lo, hi):
    """A raw axis reading in [lo, hi] as -1..1 (centre 0). A degenerate range reads as 0."""
    if hi <= lo:
        return 0.0
    return max(-1.0, min(1.0, 2.0 * (v - lo) / float(hi - lo) - 1.0))


def shape(raw, reverse=False, deadzone=0.0):
    """What the bar shows: reversed if asked, a small dead band around zero snapped to zero."""
    v = -raw if reverse else raw
    return 0.0 if abs(v) < deadzone else v


def detent_crossed(prev, cur, pos):
    """True when the axis moved across (or onto) `pos` between two polls."""
    if prev == cur:
        return False
    lo, hi = (prev, cur) if prev < cur else (cur, prev)
    return lo < pos <= hi if cur > prev else lo <= pos < hi


def pick_axis(ranges, min_travel=DETECT_MIN_TRAVEL, ends=None):
    """ranges: {key: (min_seen, max_seen)}; ends (optional): {key: (start, last)}. Prefers throttle-like axes: moved at least
    `min_travel` AND ended away from where they started (a throttle stays put; a sprung stick axis returns to its start). Falls
    back to the largest sweep only if no axis stayed put."""
    def best_of(keys):
        best, travel = None, min_travel
        for k in keys:
            lo, hi = ranges[k]
            if hi - lo > travel:
                best, travel = k, hi - lo
        return best

    if ends:
        stayed = [k for k in ranges if k in ends and abs(ends[k][1] - ends[k][0]) >= DETECT_CENTER_BAND]
        k = best_of(stayed)
        if k is not None:
            return k
    return best_of(ranges)


class Detector:
    """Auto-detect: feed() it samples of every axis of every device for DETECT_SECONDS, then result() names the most
    throttle-like one. No timer inside; the caller decides when to sample (and pauses its normal reads meanwhile)."""

    def __init__(self):
        self.ranges, self.ends, self.samples = {}, {}, 0

    def feed(self, readings):
        """readings: {(device_key, axis_name): value}."""
        self.samples += 1
        for key, v in readings.items():
            lo, hi = self.ranges.get(key, (v, v))
            self.ranges[key] = (min(lo, v), max(hi, v))
            self.ends[key] = (self.ends.get(key, (v, v))[0], v)

    def result(self):
        """(device_key, axis_name) or None."""
        return pick_axis(self.ranges, ends=self.ends) if self.ranges else None


class AxisStats:
    """Display-only readout: raw value, min and max seen, jitter while at rest, and a one-line hint."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.raw = self.lo = self.hi = self.rest_value = self.rest_jitter = None
        self._window = []

    def add(self, raw):
        self.raw = raw
        self.lo = raw if self.lo is None else min(self.lo, raw)
        self.hi = raw if self.hi is None else max(self.hi, raw)
        self._window.append(raw)
        if len(self._window) > REST_WINDOW:
            self._window.pop(0)
        if len(self._window) == REST_WINDOW:
            span = max(self._window) - min(self._window)
            if span < REST_SPAN:
                self.rest_jitter = span
                self.rest_value = sum(self._window) / REST_WINDOW

    def suggested_deadzone(self, minimum=MIN_DEADZONE):
        if self.rest_jitter is None:
            return minimum
        return max(minimum, math.ceil(round(self.rest_jitter * 150, 6)) / 100)       # 1.5 x jitter, rounded up

    def hint(self, reverse=False):
        if self.raw is None:
            return "Move the throttle to see readings."
        if self.rest_value is None:
            return "Hold the throttle still for a moment to measure rest jitter."
        shown = -self.rest_value if reverse else self.rest_value
        if shown > 0.6:
            h = "Rests at the far end: if that is idle, tick Reverse."
        elif shown < -0.6:
            h = "Rests at the near end: direction looks right."
        else:
            h = "Rests near centre: tick Reverse only if forward moves the bar backward."
        return "%s Suggested deadzone >= %.2f." % (h, self.suggested_deadzone())


def device_key(vid, pid, nth=0):
    """A stable name for a device: vid:pid, plus which one of that model when there are several. The winmm id is NOT stable
    (it changes with the plug order), so it is never saved."""
    return "%04x:%04x#%d" % (vid, pid, nth)


def find_device(devices, key=None, name=None):
    """The saved device in a fresh listing: by key, else by name, else None (the caller may then pick the first with an axis)."""
    for d in devices:
        if key and d["key"] == key:
            return d
    for d in devices:
        if name and d["name"] == name:
            return d
    return None


# ------------------------------------------------------------------ winmm
class Winmm:
    """The real device layer. list() gives [{id, key, name, vid, pid, axes: [names], ranges: {axis: (lo, hi)}}]; read(id, d)
    gives {axis: -1..1} or raises DeviceGone. Windows only; elsewhere list() is empty."""

    def __init__(self):
        self.ok = False
        if sys.platform != "win32":
            return
        import ctypes
        from ctypes import wintypes as w
        self.ctypes = ctypes
        mm = ctypes.WinDLL("winmm")                      # private handle: nobody else's argtypes are touched

        class CAPS(ctypes.Structure):
            _fields_ = [("wMid", w.WORD), ("wPid", w.WORD), ("szPname", ctypes.c_wchar * 32)] + \
                       [(n, w.UINT) for n in ("wXmin", "wXmax", "wYmin", "wYmax", "wZmin", "wZmax", "wNumButtons", "wPeriodMin",
                                              "wPeriodMax", "wRmin", "wRmax", "wUmin", "wUmax", "wVmin", "wVmax", "wCaps",
                                              "wMaxAxes", "wNumAxes", "wMaxButtons")] + \
                       [("szRegKey", ctypes.c_wchar * 32), ("szOEMVxD", ctypes.c_wchar * 260)]

        class INFOEX(ctypes.Structure):
            _fields_ = [(n, w.DWORD) for n in ("dwSize", "dwFlags", "dwXpos", "dwYpos", "dwZpos", "dwRpos", "dwUpos", "dwVpos",
                                               "dwButtons", "dwButtonNumber", "dwPOV", "dwReserved1", "dwReserved2")]
        self.CAPS, self.INFOEX, self.mm = CAPS, INFOEX, mm
        mm.joyGetDevCapsW.argtypes = [ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        mm.joyGetPosEx.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        self.ok = True

    @staticmethod
    def oem_name(vid, pid):
        """The real device name (winmm itself reports a generic 'Microsoft PC-joystick driver'), from the registry; None if absent."""
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, OEM_KEY + "\\VID_%04X&PID_%04X" % (vid, pid)) as k:
                n = winreg.QueryValueEx(k, "OEMName")[0]
            return str(n).strip() or None
        except (OSError, ImportError):
            return None

    def list(self):
        if not self.ok:
            return []
        out, seen = [], {}
        for i in range(MAX_ID):
            c = self.CAPS()
            if self.mm.joyGetDevCapsW(i, self.ctypes.byref(c), self.ctypes.sizeof(c)) != JOYERR_NOERROR:
                continue
            info = self.INFOEX()
            info.dwSize, info.dwFlags = self.ctypes.sizeof(info), JOY_RETURNALL
            if self.mm.joyGetPosEx(i, self.ctypes.byref(info)) != JOYERR_NOERROR:
                continue                                  # a driver entry with nothing plugged in
            nth = seen.get((c.wMid, c.wPid), 0)
            seen[(c.wMid, c.wPid)] = nth + 1
            axes = ["X", "Y"] + [a for a in ("Z", "R", "U", "V") if c.wCaps & HAS_AXIS_BIT[a]]
            rng = {a: (getattr(c, "w%smin" % a), getattr(c, "w%smax" % a)) for a in axes}
            out.append({"id": i, "key": device_key(c.wMid, c.wPid, nth), "vid": c.wMid, "pid": c.wPid, "axes": axes, "ranges": rng,
                        "name": self.oem_name(c.wMid, c.wPid) or c.szPname.strip() or "Joystick %d" % (i + 1)})
        return out

    def read(self, did, device):
        info = self.INFOEX()
        info.dwSize, info.dwFlags = self.ctypes.sizeof(info), JOY_RETURNALL
        if self.mm.joyGetPosEx(did, self.ctypes.byref(info)) != JOYERR_NOERROR:
            raise DeviceGone("joystick %d is not available" % did)
        pos = {"X": info.dwXpos, "Y": info.dwYpos, "Z": info.dwZpos, "R": info.dwRpos, "U": info.dwUpos, "V": info.dwVpos}
        return {a: normalise(pos[a], *device["ranges"][a]) for a in device["axes"]}

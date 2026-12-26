"""Game-controller axis reading (rule 12: read-only) and the throttle logic ported from the owner's mobiThrottle.

Devices and axes come from the Windows joystick interface (winmm `joyGetPosEx`) through a private ctypes handle: no handle is kept
between reads, so a device that is unplugged can never leave a stale pointer behind. Nothing is ever sent to a device.

The device layer (`Winmm`) is injectable, so everything else here is pure and tested with a fake. Values are -1..1.
"""
import logging
import math
import sys
import threading
import time

from . import errors

log = logging.getLogger(__name__)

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


RESCAN_SECONDS = 5.0                                      # how often to look for a missing device (cheap: no re-init of anything)
POLL_HZ = 60
PUBLISH_HZ = 10                                           # the page and its stream get the value at most this often, in 1 % steps
PREVIEW_SECONDS = 4.0                                     # the settings page asks again every second or so; it stops reading after this
DEADZONE_RANGE = (0.0, 0.3)

DEFAULTS = {
    "enabled": False,                                     # off by default: a player without a stick pays nothing
    "device": None, "device_name": None,                  # the saved controller: device_key() and its name
    "axis": "Z",                                          # a winmm axis NAME (never an index; see docs/THROTTLE_PLAN.md)
    "reverse": False, "deadzone": 0.0,
    "detents": [None, None],                              # two axis values in -1..1, or None
    # the bar (ported from mobiThrottle's settings; sizes in logical pixels, scaled with the HUD size)
    "orientation": "vertical", "bar_w": 60, "bar_h": 260,
    "bg_opacity": 0.85, "line_opacity": 1.0, "centre_zero": False,
    "bar_visible": True, "click_through": True,           # click-through: the mouse goes to the game (Edit mode still drags it)
    "monitor": 0, "x": None, "y": None,                   # offset from that monitor's top-left; None = a default spot
    "pos1": None, "pos2": None, "pos_active": 0,          # two saved spots ({monitor, x, y}), e.g. SCM and NAV, and which is in use
    "chirp_home": True, "chirp_count": 1, "chirp_cooldown": 2.0,       # a tick when the throttle comes home (see cockpit/chirp.py)
    "hotkey_toggle": "", "hotkey_spot": "",               # hide/show the bar, swap spots 1 and 2 (validated in hud.clean_config; same methods as the drawer hotkey)
    "chirp_detent": [False, False], "chirp_lost": True,   # a tick at each detent (opt-in); a low tone when the controller is lost
}
CHIRP_COUNT_RANGE, CHIRP_COOLDOWN_RANGE = (1, 10), (0.5, 30.0)
BAR_SIZE_RANGE = (14, 1200)
HOME_BAND = 0.03                                          # |value| below this is "home" (centre): the knob pops
HOME_FLASH_SECONDS = 0.18


def _spot(raw):
    """{monitor, x, y} made safe, or None."""
    if not isinstance(raw, dict):
        return None
    n = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and -20000 < v < 20000   # noqa: E731
    if not (n(raw.get("x")) and n(raw.get("y"))):
        return None
    m = raw.get("monitor")
    return {"monitor": m if isinstance(m, int) and not isinstance(m, bool) and 0 <= m < 16 else 0, "x": int(raw["x"]), "y": int(raw["y"])}


def clean_config(raw):
    """Saved or posted throttle settings made safe: unknown keys dropped, types and ranges enforced."""
    raw = raw if isinstance(raw, dict) else {}
    d = DEFAULTS
    out = {"enabled": raw.get("enabled") is True, "reverse": raw.get("reverse") is True}
    for k in ("device", "device_name"):
        v = raw.get(k)
        out[k] = v[:80] if isinstance(v, str) and v else None
    out["axis"] = raw.get("axis") if raw.get("axis") in AXIS_NAMES else d["axis"]
    dz = raw.get("deadzone")
    out["deadzone"] = min(DEADZONE_RANGE[1], max(DEADZONE_RANGE[0], float(dz))) if isinstance(dz, (int, float)) and not isinstance(dz, bool) and dz == dz else d["deadzone"]
    det = raw.get("detents") if isinstance(raw.get("detents"), list) else []
    out["detents"] = [min(1.0, max(-1.0, float(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None
                      for v in (det + [None, None])[:2]]
    out["orientation"] = raw.get("orientation") if raw.get("orientation") in ("vertical", "horizontal") else d["orientation"]
    for k in ("bar_w", "bar_h"):
        v = raw.get(k)
        out[k] = int(min(BAR_SIZE_RANGE[1], max(BAR_SIZE_RANGE[0], v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else d[k]
    for k, lo in (("bg_opacity", 0.0), ("line_opacity", 0.1)):
        v = raw.get(k)
        out[k] = min(1.0, max(lo, float(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else d[k]
    out["centre_zero"] = raw.get("centre_zero") is True
    out["bar_visible"] = raw.get("bar_visible") is not False
    out["click_through"] = raw.get("click_through") is not False
    spot = _spot({"x": raw.get("x"), "y": raw.get("y"), "monitor": raw.get("monitor")})
    out["monitor"], out["x"], out["y"] = (spot["monitor"], spot["x"], spot["y"]) if spot else (0, None, None)
    for k in ("hotkey_toggle", "hotkey_spot"):
        v = raw.get(k)
        out[k] = v[:40] if isinstance(v, str) else ""
    out["chirp_home"] = raw.get("chirp_home") is not False
    out["chirp_lost"] = raw.get("chirp_lost") is not False
    c = raw.get("chirp_count")
    out["chirp_count"] = int(min(CHIRP_COUNT_RANGE[1], max(CHIRP_COUNT_RANGE[0], c))) if isinstance(c, (int, float)) and not isinstance(c, bool) and c == c else d["chirp_count"]
    c = raw.get("chirp_cooldown")
    out["chirp_cooldown"] = min(CHIRP_COOLDOWN_RANGE[1], max(CHIRP_COOLDOWN_RANGE[0], float(c))) if isinstance(c, (int, float)) and not isinstance(c, bool) and c == c else d["chirp_cooldown"]
    cd = raw.get("chirp_detent") if isinstance(raw.get("chirp_detent"), list) else []
    out["chirp_detent"] = [v is True for v in (cd + [False, False])[:2]]
    out["pos1"], out["pos2"] = _spot(raw.get("pos1")), _spot(raw.get("pos2"))
    pa = raw.get("pos_active")
    out["pos_active"] = pa if pa in (1, 2) and out["pos%d" % pa] else 0
    return out


def merge_config(cur, want):
    """A partial change over the current settings, cleaned."""
    new = dict(cur)
    if isinstance(want, dict):
        new.update({k: v for k, v in want.items() if k in DEFAULTS})
    return clean_config(new)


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


# ------------------------------------------------------------------ the engine
class Engine:
    """One throttle axis: finds the saved device, reads it, shapes the value, and says what is going on. No threads and no clock of its
    own (`now` is passed in) so it is fully testable; `backend` is a Winmm or a fake. Never keeps a device handle."""

    def __init__(self, backend, cfg=None):
        self.backend, self.cfg = backend, clean_config(cfg)
        self.device = None                                # the listing entry in use
        self.devices = []                                 # the last listing (for the settings pulldown)
        self.value = 0.0                                  # shaped, what the bar shows
        self.raw = 0.0
        self.connected = False
        self.stats = AxisStats()
        self.detector = None
        self.detected = None                              # (device_key, axis) once a detect run finished
        self._scan_at = -1e9
        self._prev = 0.0
        self.crossed = []                                 # detents crossed on the last tick (indexes 0/1), for the chirp (Phase 5)
        self.flash_until = 0.0                            # the knob pops until this time (it just came home)
        self.home_entered = False                         # True on the tick the value came home (for the chirp, Phase 5)
        self._in_home = False
        self.lost = False                                 # the controller was lost on this tick while the feature is on (for the low tone)
        self.axes_now = {}                                # every axis of the device in use, shaped like raw (for the settings preview)
        self.preview_until = 0.0                          # the settings page is open: read even while the feature is off
        self.want_scan = self.want_detect = False         # asked from another thread; done on the poll thread, never in two places

    def ask(self, kind, now=None):
        """Called from the page's thread: 'preview' (keep reading for a few seconds), 'scan' (refresh the device list), 'detect'."""
        now = time.monotonic() if now is None else now
        if kind == "preview":
            self.preview_until = now + PREVIEW_SECONDS
        elif kind == "scan":
            self.want_scan = True
        elif kind == "detect":
            self.want_detect = True

    def active(self, now=None):
        """Does the poll thread have anything to do? Off and not asked: no, and it reads nothing."""
        now = time.monotonic() if now is None else now
        return bool(self.cfg["enabled"] or self.detector is not None or now < self.preview_until or self.want_scan or self.want_detect)

    def configure(self, cfg):
        cfg = clean_config(cfg)
        if (cfg["device"], cfg["axis"]) != (self.cfg["device"], self.cfg["axis"]):
            self.device = None                            # a different device or axis: look again, forget the old statistics
            self._scan_at = -1e9
            self.stats.reset()
        self.cfg = cfg

    def rescan(self, now=None):
        """Refresh the device list and find the saved device (or, with none saved, the first with an axis)."""
        self.devices = self.backend.list()
        self._scan_at = time.monotonic() if now is None else now
        d = find_device(self.devices, self.cfg["device"], self.cfg["device_name"])
        self.device = d or (None if self.cfg["device"] or self.cfg["device_name"] else (self.devices[0] if self.devices else None))
        return self.device

    def start_detect(self):
        self.detector, self.detected = Detector(), None
        self.rescan()

    def tick(self, now):
        """One poll. Returns True when the published picture changed."""
        before = (self.connected, round(self.value, 2), self.device and self.device["key"])
        self.crossed, self.home_entered, self.lost = [], False, False
        if self.want_scan:
            self.want_scan = False
            self.rescan(now)
        if self.want_detect:
            self.want_detect = False
            self.start_detect()
        reading = self.cfg["enabled"] or now < self.preview_until
        if self.detector is not None:
            self._detect_step(now)
        elif not reading:
            self.connected = False
        else:
            if self.device is None and now - self._scan_at >= RESCAN_SECONDS:
                self.rescan(now)
            if self.device is not None and self.cfg["axis"] in self.device["axes"]:
                try:
                    was = self.connected
                    self.axes_now = self.backend.read(self.device["id"], self.device)
                    self.raw = self.axes_now[self.cfg["axis"]]
                    self.connected = True
                    self.stats.add(self.raw)
                    self.value = shape(self.raw, self.cfg["reverse"], self.cfg["deadzone"])
                    if not was:                           # just (re)connected: no stale "crossing" or "came home" from the old position
                        self._prev, self._in_home = self.value, abs(self.value) < HOME_BAND
                    for i, pos in enumerate(self.cfg["detents"]):
                        if pos is not None and detent_crossed(self._prev, self.value, pos):
                            self.crossed.append(i)
                    self._prev = self.value
                    home = abs(self.value) < HOME_BAND
                    if home and not self._in_home:
                        self.home_entered, self.flash_until = True, now + HOME_FLASH_SECONDS
                    self._in_home = home
                except DeviceGone:
                    self.lost = self.connected and self.cfg["enabled"]
                    self.device, self.connected = None, False       # never touch it again; the next rescan finds it if it comes back
                    self._scan_at = now
                except (KeyError, OSError):
                    log.exception("the controller could not be read")
                    self.lost = self.connected and self.cfg["enabled"]
                    self.device, self.connected = None, False
                    self._scan_at = now
            else:
                self.connected = False
        return before != (self.connected, round(self.value, 2), self.device and self.device["key"])

    def _detect_step(self, now):
        if self.detector.samples == 0:
            self._detect_from = now
        reads = {}
        for d in self.devices:
            try:
                for a, v in self.backend.read(d["id"], d).items():
                    reads[(d["key"], a)] = v
            except (DeviceGone, KeyError, OSError):
                continue
        self.detector.feed(reads)
        if now - self._detect_from >= DETECT_SECONDS:
            self.detected, self.detector = self.detector.result(), None

    def snapshot(self):
        """What the page and the stream get."""
        return {"enabled": self.cfg["enabled"], "connected": self.connected, "device": self.device["name"] if self.device else self.cfg["device_name"],
                "axis": self.cfg["axis"], "value": round(self.value, 2), "detecting": self.detector is not None}

    def detail(self, now=None):
        """The settings page's view: the listing, every axis live, the rest statistics and the last detect result."""
        s, d = self.snapshot(), self.detected
        dev = next((x for x in self.devices if d and x["key"] == d[0]), None)
        s.update(devices=[{"key": x["key"], "name": x["name"], "axes": list(x["axes"])} for x in self.devices],
                 device_key=self.device["key"] if self.device else None,
                 axes={a: round(v, 2) for a, v in self.axes_now.items()} if self.connected else {},
                 raw=round(self.raw, 3), lo=self.stats.lo, hi=self.stats.hi, hint=self.stats.hint(self.cfg["reverse"]),
                 suggested_deadzone=self.stats.suggested_deadzone() if self.stats.rest_jitter is not None else None,
                 detected={"device": d[0], "device_name": dev["name"] if dev else None, "axis": d[1]} if d else None)
        return s


class Service:
    """The poll thread. Idle (a half-second wait) while the feature is off; 60 Hz while it is on. `get_cfg()` returns the live settings,
    `publish(snapshot)` is called when the picture changed, at most PUBLISH_HZ times a second."""

    def __init__(self, get_cfg, publish, backend=None, sound=None):
        self.get_cfg, self.publish, self.sound = get_cfg, publish, sound      # sound(kind, count) or None
        self._last_sound = {}
        self.engine = Engine(backend or Winmm(), get_cfg())
        self._stop = threading.Event()
        self._thread = None
        self.error = None

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True, name="throttle")
            self._thread.start()

    def stop(self, wait=1.0):
        self._stop.set()
        if self._thread:
            self._thread.join(wait)
        self._thread = None

    def _plan(self, now):
        from . import chirp
        return chirp.plan(self.engine, self.engine.cfg, now, self._last_sound)

    def _run(self):
        last_pub, was_on, pending = 0.0, False, False
        while not self._stop.is_set():
            try:
                self.engine.configure(self.get_cfg())
                now = time.monotonic()
                on = self.engine.active(now)
                if on:
                    pending |= self.engine.tick(now)
                    if self.sound:
                        for kind, n in self._plan(now):
                            self.sound(kind, n)
                if on != was_on:                          # switched on or off: say so at once
                    was_on, pending = on, True
                    if not on:
                        self.engine.connected = False
                if pending and now - last_pub >= 1.0 / PUBLISH_HZ:       # a change is never lost: it waits for the next slot
                    self.publish(self.engine.snapshot())
                    last_pub, pending = now, False
                self.error = None
            except Exception as e:                        # a controller driver can misbehave; never end the thread over it
                self.error = errors.plain(e)
                log.exception("the throttle hit an error and goes on")
            self._stop.wait(1.0 / POLL_HZ if self.engine.active() else 0.5)

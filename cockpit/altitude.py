"""The altitude warning: its settings (settings.json, key "altitude") and the one rule that decides when it speaks. No Win32 and
no drawing here: the HUD strip and the overlay window are in hud.py and hudwin.py, the sound is the page's.

Level 0 is quiet, 1 is below the warning altitude, 2 is below the emergency altitude. So that a take-off does not set it off, it only speaks
once the ship has climbed to the warning altitude since it last stood on the ground (or is about to hit the ground before it got there). It also stays quiet when the alerts are off, not
connected, not in a ship, landed, with the gear down or coming down, in quantum travel, or without a radar altitude above 0.
"""

DEFAULTS = {"on": True,            # the alerts only; the overlay still shows the altitude while off
            "hud": False,          # the warning in the HUD's alert strip
            "overlay": False,      # the separate altitude window
            "warn": 150, "emergency": 50,         # radar altitude in metres
            "opacity": 100}                      # the overlay window, percent
RANGE = (10, 5000)
SIZE_RANGE = (0.6, 3.0)                 # the overlay's size, times normal
MOVE_LEASE = 4.0                        # seconds: it takes clicks only while the settings dialog keeps asking for it
OPACITY_RANGE = (25, 100)               # percent; never so faint the overlay is lost
RADAR, LANDED, GEAR, QUANTUM = "3.2.8.3.7", "3.2.8.1.1", "3.2.8.1.2", "3.2.13.1"
RADAR_MAX = 250000                                      # metres; a live session jumped to 5.75e10, which is not a height
GEAR_DOWN = ("deployed", "deploying")
IN_QUANTUM = ("aligning", "traveling", "cooldown")      # the other states (unspecified, off, idle) are ordinary flight


VSPEED = "3.2.8.3.8"
SINK_SPEED, SINK_SECONDS = 12.0, 4.0                    # the safety net: sinking faster than this with the ground less than this far away


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v


def radar_metres(v):
    """A usable radar height, or None when the reading is missing, not a number, or impossibly large."""
    return v if _number(v) and 0 < v <= RADAR_MAX else None


def clean_fields(fields):
    """Drop an impossible radar altitude so every reader falls back the same way. Other fields stay as they are."""
    if not isinstance(fields, dict) or RADAR not in fields:
        return fields
    if radar_metres(fields.get(RADAR)) is not None:
        return fields
    out = dict(fields)
    out[RADAR] = None
    return out


def clean(raw):
    """Saved or posted settings made safe: unknown keys dropped, whole metres clamped, emergency never above warn."""
    raw = raw if isinstance(raw, dict) else {}
    out = {k: raw[k] if isinstance(raw.get(k), bool) else DEFAULTS[k] for k in ("on", "hud", "overlay")}
    for k in ("warn", "emergency"):
        v = raw.get(k)
        out[k] = int(round(min(RANGE[1], max(RANGE[0], v)))) if _number(v) else DEFAULTS[k]
    out["emergency"] = min(out["emergency"], out["warn"])
    v = raw.get("opacity")
    out["opacity"] = int(round(min(OPACITY_RANGE[1], max(OPACITY_RANGE[0], v)))) if _number(v) else DEFAULTS["opacity"]
    return out


def clean_spot(raw):
    """The overlay's saved screen position (settings key "altitude_spot") as (x, y), or None."""
    if not isinstance(raw, dict):
        return None
    x, y = raw.get("x"), raw.get("y")
    if not all(_number(v) and -100000 < v < 100000 for v in (x, y)):
        return None
    return int(x), int(y)


class Arming:
    """Whether the warning may speak: not after a take-off until the ship has been up to the warning altitude. Landing, or leaving the ship, starts over."""

    def __init__(self):
        self.armed = False

    def update(self, f, warn, ship):
        if f.get(LANDED) or (not ship and "6.2.1" in f):        # on the ground, or a person who is in no ship (a frame without a person says nothing)
            self.armed = False
        elif ship:
            radar, vs = radar_metres(f.get(RADAR)), f.get(VSPEED)
            if radar is not None and (radar >= warn or (_number(vs) and vs < -SINK_SPEED and radar / -vs < SINK_SECONDS)):
                self.armed = True
        return self.armed


_ARM = Arming()

STEADY_SECONDS = 3.0                                    # a warning only steps down once the higher reading has been gone this long


class Steady:
    """Over broken ground or buildings the radar jumps between two heights several times a second. A warning rises at once and
    steps down only after STEADY_SECONDS without the higher level; `over` (landed, gear down, ...) ends it at once."""

    def __init__(self):
        self.held = None                                # (level, radar, when last seen)

    def update(self, lv, radar, now, over):
        if not over and self.held and lv < self.held[0] and now - self.held[2] < STEADY_SECONDS:
            return self.held[0], self.held[1]
        self.held = None if over or not lv else (lv, radar, now)
        return lv, radar


def over(snap, cfg, gear_name, qt_name=""):
    """Whether there is nothing to warn about, whatever the radar reads."""
    from .hud import in_ship
    f = (snap or {}).get("fields") or {}
    return bool(not clean(cfg)["on"] or not (snap and snap.get("connected")) or not in_ship(f) or f.get(LANDED)
                or gear_name in GEAR_DOWN or qt_name in IN_QUANTUM)


def level(snap, cfg, gear_name, qt_name=""):
    """(0, 1 or 2, radar altitude in metres or None). The reading is returned whenever there is one, also while the level is 0.
    `gear_name` and `qt_name` are the short enum names (hud.enum_name) of the landing gear and the quantum drive."""
    from .hud import in_ship                            # here: hud imports this module
    f = (snap or {}).get("fields") or {}
    radar = radar_metres(f.get(RADAR))
    c = clean(cfg)
    armed = bool(snap and snap.get("connected")) and _ARM.update(f, c["warn"], in_ship(f))       # followed also while the alerts are off
    if not armed or radar is None or over(snap, c, gear_name, qt_name):
        return 0, radar
    return (2 if radar < c["emergency"] else 1 if radar < c["warn"] else 0), radar


def clean_size(raw):
    """The overlay's saved size (settings key "altitude_size") as a multiple of its normal size."""
    return float(min(SIZE_RANGE[1], max(SIZE_RANGE[0], raw))) if _number(raw) else 1.0

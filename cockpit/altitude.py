"""The altitude warning: its settings (settings.json, key "altitude") and the one rule that decides when it speaks. No Win32 and
no drawing here: the HUD strip and the overlay window are in hud.py and hudwin.py, the sound is the page's.

Level 0 is quiet, 1 is below the warning altitude, 2 is below the emergency altitude. So that a take-off does not set it off, it only speaks
once the ship has climbed to the warning altitude since it last stood on the ground (or is about to hit the ground before it got there). It also stays quiet when the alerts are off, not
connected, not in a ship, landed, with the gear down or coming down, in quantum travel, or without a radar altitude above 0.
"""

DEFAULTS = {"on": True,            # the alerts only; the overlay still shows the altitude while off
            "hud": False,          # the warning in the HUD's alert strip
            "overlay": False,      # the separate altitude window
            "move": False,         # the window can be dragged (otherwise click-through); not kept over a restart
            "warn": 150, "emergency": 50}        # radar altitude in metres
RANGE = (10, 5000)
RADAR, LANDED, GEAR, QUANTUM = "3.2.8.3.7", "3.2.8.1.1", "3.2.8.1.2", "3.2.13.1"
GEAR_DOWN = ("deployed", "deploying")
IN_QUANTUM = ("aligning", "traveling", "cooldown")      # the other states (unspecified, off, idle) are ordinary flight


VSPEED = "3.2.8.3.8"
SINK_SPEED, SINK_SECONDS = 12.0, 4.0                    # the safety net: sinking faster than this with the ground less than this far away


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v


def clean(raw):
    """Saved or posted settings made safe: unknown keys dropped, whole metres clamped, emergency never above warn."""
    raw = raw if isinstance(raw, dict) else {}
    out = {k: raw[k] if isinstance(raw.get(k), bool) else DEFAULTS[k] for k in ("on", "hud", "overlay", "move")}
    for k in ("warn", "emergency"):
        v = raw.get(k)
        out[k] = int(round(min(RANGE[1], max(RANGE[0], v)))) if _number(v) else DEFAULTS[k]
    out["emergency"] = min(out["emergency"], out["warn"])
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
            radar, vs = f.get(RADAR), f.get(VSPEED)
            if _number(radar) and radar > 0 and (radar >= warn or (_number(vs) and vs < -SINK_SPEED and radar / -vs < SINK_SECONDS)):
                self.armed = True
        return self.armed


_ARM = Arming()


def level(snap, cfg, gear_name, qt_name=""):
    """(0, 1 or 2, radar altitude in metres or None). The reading is returned whenever there is one, also while the level is 0.
    `gear_name` and `qt_name` are the short enum names (hud.enum_name) of the landing gear and the quantum drive."""
    from .hud import in_ship                            # here: hud imports this module
    f = (snap or {}).get("fields") or {}
    v = f.get(RADAR)
    radar = v if _number(v) and v > 0 else None
    c = clean(cfg)
    armed = bool(snap and snap.get("connected")) and _ARM.update(f, c["warn"], in_ship(f))       # followed also while the alerts are off
    if (not armed or radar is None or not c["on"] or not snap.get("connected") or not in_ship(f) or f.get(LANDED)
            or gear_name in GEAR_DOWN or qt_name in IN_QUANTUM):
        return 0, radar
    return (2 if radar < c["emergency"] else 1 if radar < c["warn"] else 0), radar


OPACITY = (100, 85, 70, 55, 40, 25)      # the overlay's steps in percent (settings key "altitude_opacity"); never so faint it is lost


def clean_opacity(raw):
    return raw if _number(raw) and raw in OPACITY else OPACITY[0]


def next_opacity(raw):
    """One right-click: the next step down, and from the faintest back to solid."""
    return OPACITY[(OPACITY.index(clean_opacity(raw)) + 1) % len(OPACITY)]


def forget_move(settings):
    """At start: "move" never survives a restart, or the overlay would sit over the game taking clicks."""
    saved = settings.get().get("altitude")
    if isinstance(saved, dict) and saved.get("move"):
        try:
            settings.update({"altitude": dict(clean(saved), move=False)}, trusted=True)
        except (OSError, ValueError):
            pass

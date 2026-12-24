"""The HUD, drawn by us: configuration, context logic and Pillow renderers. No Win32 in here (see hudwin.py), so all of
it is testable without a display.

Why it draws itself: an HTML (WebView2) window cannot be see-through per pixel (measured, docs/HUD.md section 5), and a
single window-wide opacity fades text together with the background. Here every look element lives on one of four layers
with its own opacity, plus an alert layer that is never faded:

  panel   the dark backdrop       frame   outline and corner ticks
  labels  small captions          values  numbers, bars, chips

Everything is laid out in logical pixels and multiplied by `k` (display scale times the user's HUD size).
"""
import pathlib
import re
import time
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFont

from . import altitude, gamelog, joy, makers

LAYERS = ("panel", "frame", "labels", "values")
LAYER_TITLES = {"panel": "Backdrop", "frame": "Outline", "labels": "Labels", "values": "Values"}
VALUES_FLOOR = 0.3                 # Values may be faded, but never to invisible
SCALE_RANGE = (0.7, 1.8)
IDLE_RANGE = (0.15, 1.0)
CLOSE_AFTER_RANGE = (0, 60)
MODES = ("auto", "flight", "foot")
EDGES = ("right", "left")
HOTKEY_MODES = ("system", "poll")                  # RegisterHotKey, or watching the key state (for games that run as administrator)

DEFAULTS = {
    "enabled": False,
    "mode": "auto",                                   # auto-switch on boarding, or pin Flight / On foot
    "layers": {"panel": 0.6, "frame": 0.8, "labels": 0.85, "values": 1.0},
    "idle": 1.0,                                      # opacity everything eases to while calm (1.0 = never fades)
    "scale": 1.0,
    "locked": True,                                   # click-through: the mouse goes to the game
    "edit": False,                                    # runtime only (never saved): drag the HUD to move it
    "smonitor": 0, "sx": None, "sy": None,            # the strip's monitor index and its offset from that monitor's top-left (None = top centre); only used when snap_bottom is off
    "throttle": joy.DEFAULTS,                         # the throttle bar and its controller (cockpit/joy.py)
    "snap_bottom": True,                               # the HUD (flight or foot) always sits at the bottom middle of its monitor, whatever its size
    "clock": True,                                    # the local-time window to the left of the strip
    "clock24": True,                                  # 24-hour display (False: 12-hour with AM/PM)
    "place": True,                                    # the location window to the right of the strip
    "combat_line": True,                              # on foot outside armistice zones the strip shows combat readings
    "ship_combat_line": True,                         # in a ship in a fight (or armed, outside armistice) the flight strip shows combat readings
    "drawer": True,
    "drawer_edge": "right",
    "drawer_y": 0.30,                                 # fraction of the monitor height
    "close_after": 8,                                 # seconds the drawer waits (pointer away) before closing; 0 = never
    "game_running": False,                            # with game_only: keep showing while the game is running, even when another window (a screenshot tool) is in front
    "game_only": False,                               # show only while Star Citizen (or mobiCockpit) is the front window
    "hotkey": "",                                     # toggles the contracts drawer, e.g. "Ctrl+Alt+C"; "" = none
    "hotkey_mode": "poll",                            # "poll" works over games run as administrator and takes no key from the game
}

PANEL, ACCENT, WHITE, DIM = (4, 8, 13), (88, 176, 224), (228, 233, 245), (129, 148, 166)
GREEN, YELLOW, AMBER, RED = (53, 232, 160), (230, 214, 74), (255, 180, 67), (255, 92, 92)
ALERT_H, PAD = 30, 16                                 # logical px: reserved alert strip above the panel, inner padding

ASSETS = pathlib.Path(__file__).with_name("assets") / "fonts"


# ------------------------------------------------------------------ configuration
# ------------------------------------------------------------------ hotkey
MOD_BITS = (("Ctrl", 0x2), ("Alt", 0x1), ("Shift", 0x4), ("Win", 0x8))       # RegisterHotKey modifier flags, display order
NAMED_KEYS = {"Space": 0x20, "PageUp": 0x21, "PageDown": 0x22, "End": 0x23, "Home": 0x24, "Left": 0x25, "Up": 0x26, "Right": 0x27,
              "Down": 0x28, "Insert": 0x2D, "Delete": 0x2E, "Backquote": 0xC0, "Tab": 0x09}
KEY_VK = dict(NAMED_KEYS)
KEY_VK.update({chr(c): c for c in range(0x41, 0x5B)})                         # A-Z
KEY_VK.update({str(d): 0x30 + d for d in range(10)})                          # 0-9
KEY_VK.update({"F%d" % n: 0x70 + n - 1 for n in range(1, 25)})                 # F1-F24
KEY_VK.update({"Num%d" % d: 0x60 + d for d in range(10)})                     # numpad 0-9


BARE_OK = ("Insert", "Delete", "Home", "End", "PageUp", "PageDown") + tuple("F%d" % n for n in range(1, 25)) + tuple("Num%d" % d for d in range(10))


def parse_hotkey(text, bare=False):
    """"Ctrl+Alt+C" -> (modifier flags, virtual key, normalised text), or None when it is not an acceptable hotkey.
    The standard method takes the combination over system-wide while the HUD runs (the game never sees it), so it must include
    a modifier, except the rarely used F13-F24. With bare=True (the compatibility method, which takes nothing) a plain F-key,
    editing key or numpad digit is accepted too; letters, digits, arrows and Space never are (they are typing and movement)."""
    if not isinstance(text, str) or not text.strip() or len(text) > 40:
        return None
    parts = [p.strip() for p in text.split("+")]
    if not parts or any(not p for p in parts):
        return None
    names = {"ctrl": "Ctrl", "control": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win", "meta": "Win"}
    mods, key = 0, None
    for p in parts:
        m = names.get(p.lower())
        if m:
            bit = dict(MOD_BITS)[m]
            if mods & bit:
                return None
            mods |= bit
        else:
            if key is not None:
                return None
            key = next((k for k in KEY_VK if k.lower() == p.lower()), None)
            if key is None:
                return None
    if key is None:
        return None
    if key == "Delete" and mods == 0x3:                 # Ctrl+Alt+Delete is reserved by Windows
        return None
    f = key[1:] if key[0] == "F" and key[1:].isdigit() else None
    if not mods and not (f and int(f) >= 13) and not (bare and key in BARE_OK):
        return None
    text = "+".join([n for n, b in MOD_BITS if mods & b] + [key])
    return mods, KEY_VK[key], text


def system_ok(parsed):
    """Can the standard (RegisterHotKey) method take this combination without costing the game a plain key?"""
    return bool(parsed) and (parsed[0] != 0 or 0x7C <= parsed[1] <= 0x87)


def _num(v, lo, hi, default):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        return default
    return min(hi, max(lo, float(v)))


def clean_config(raw):
    """Saved or posted HUD settings made safe: unknown keys dropped, numbers clamped, runtime flags never kept."""
    raw = raw if isinstance(raw, dict) else {}
    d = DEFAULTS
    out = {"enabled": bool(raw.get("enabled", d["enabled"])), "locked": bool(raw.get("locked", d["locked"])), "edit": False,
           "clock": bool(raw.get("clock", d["clock"])), "place": bool(raw.get("place", d["place"])),
           "combat_line": bool(raw.get("combat_line", d["combat_line"])),
           "ship_combat_line": bool(raw.get("ship_combat_line", d["ship_combat_line"])),
           "clock24": bool(raw.get("clock24", d["clock24"])), "snap_bottom": raw.get("snap_bottom") is not False,
           "drawer": bool(raw.get("drawer", d["drawer"])), "game_only": bool(raw.get("game_only", d["game_only"])),
           "game_running": bool(raw.get("game_running", d["game_running"]))}
    out["mode"] = raw.get("mode") if raw.get("mode") in MODES else d["mode"]
    out["hotkey_mode"] = raw.get("hotkey_mode") if raw.get("hotkey_mode") in HOTKEY_MODES else d["hotkey_mode"]
    hk = parse_hotkey(raw.get("hotkey"), bare=True)               # bare keys are kept; the standard method refuses them at registration
    out["hotkey"] = hk[2] if hk else ""
    out["drawer_edge"] = raw.get("drawer_edge") if raw.get("drawer_edge") in EDGES else d["drawer_edge"]
    lay = raw.get("layers") if isinstance(raw.get("layers"), dict) else {}
    out["layers"] = {n: _num(lay.get(n), VALUES_FLOOR if n == "values" else 0.0, 1.0, d["layers"][n]) for n in LAYERS}
    out["throttle"] = joy.clean_config(raw.get("throttle"))
    for k in ("hotkey_toggle", "hotkey_spot"):                    # a combination the HUD's own parser accepts, normalised, or none
        hk = parse_hotkey(out["throttle"][k], bare=True)
        out["throttle"][k] = hk[2] if hk else ""
    out["idle"] = _num(raw.get("idle"), *IDLE_RANGE, d["idle"])
    out["scale"] = _num(raw.get("scale"), *SCALE_RANGE, d["scale"])
    out["drawer_y"] = _num(raw.get("drawer_y"), 0.0, 0.9, d["drawer_y"])
    out["close_after"] = int(_num(raw.get("close_after"), *CLOSE_AFTER_RANGE, d["close_after"]))
    for mk, xk, yk in POSITION_KEYS:
        m = raw.get(mk)
        out[mk] = m if isinstance(m, int) and not isinstance(m, bool) and 0 <= m < 16 else 0
        for k in (xk, yk):
            v = raw.get(k)
            out[k] = int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and -20000 < v < 20000 else None
        if out[xk] is None or out[yk] is None:
            out[xk] = out[yk] = None
    return out


POSITION_KEYS = (("smonitor", "sx", "sy"),)             # (monitor, x, y) setting names of the strip


def position_of(cfg):
    """{'monitor', 'x', 'y'} of the strip."""
    mk, xk, yk = POSITION_KEYS[0]
    return {"monitor": cfg.get(mk, 0), "x": cfg.get(xk), "y": cfg.get(yk)}


def position_patch(cfg, monitor, x, y):
    """The settings to save when the strip was dropped at (monitor, x, y)."""
    mk, xk, yk = POSITION_KEYS[0]
    return {mk: monitor, xk: x, yk: y}


def merge_config(cur, want):
    """Apply a partial change (from the page) to the current settings; layers merge one by one."""
    new = dict(cur)
    want = want if isinstance(want, dict) else {}
    for k, v in want.items():
        if k == "layers" and isinstance(v, dict):
            new["layers"] = dict(cur.get("layers", {}), **v)
        elif k == "throttle" and isinstance(v, dict):
            new["throttle"] = joy.merge_config(cur.get("throttle", {}), v)
        elif k == "throttle":
            continue                                          # not a settings object: ignore it, never wipe what is saved
        elif k in DEFAULTS:
            new[k] = v
    if "edit" in want:
        new["edit"] = bool(want["edit"])
    keep_edit = new.get("edit", False)
    new = clean_config(new)
    new["edit"] = bool(keep_edit)                     # runtime flag survives a merge, never a save
    return new


# ------------------------------------------------------------------ data
def val(f, p, zero=False):
    return f[p] if p in f else (0 if zero else None)


def in_ship(f):
    return "3.2.1" in f or "3.2.2" in f


def in_vehicle_seat(snap):
    """Sitting in a ship or a ground vehicle, which is when the throttle bar shows. Standing or floating (6.2.1 of 1 or 2) never counts, aboard a ship or not."""
    f = (snap or {}).get("fields") or {}
    if not (snap or {}).get("connected") or f.get("6.2.1") in (1, 2):
        return False
    return in_ship(f) or gamelog.seat_vehicle(f) is not None


# Manufacturer colours, from the ship's class-name prefix: the one shared table (`cockpit/makers.py`, which the dashboard page also reads): (primary, secondary).
MFR_COLORS = makers.COLORS
ACCENT2 = (152, 200, 232)                               # the default secondary (mobiGlass, picked from a screenshot)


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _maker(snap):
    f = (snap or {}).get("fields") or {}
    if in_ship(f):
        cls = re.sub(r"_\d{6,}$", "", str(f.get("3.2.2") or f.get("3.2.1") or ""))
    else:
        cls = gamelog.seat_vehicle(f)                   # a ground vehicle sends no vehicle block: its seat name gives the maker (the layout stays on foot)
        if not cls:
            return None
    return MFR_COLORS.get(cls.split("_")[0].upper())


def accent_for(snap):
    """The HUD's primary colour: the manufacturer's while you are in a ship it is known for, else the default ACCENT. Same rule as the page."""
    m = _maker(snap)
    return _rgb(m[0]) if m else ACCENT


def accent2_for(snap):
    """The secondary colour, by the same rule (default ACCENT2)."""
    m = _maker(snap)
    return _rgb(m[1]) if m else ACCENT2


def context(snap, cfg):
    """'flight' or 'foot': pinned by the user, else whatever the telemetry says right now."""
    mode = cfg.get("mode", "auto")
    if mode in ("flight", "foot"):
        return mode
    return "flight" if in_ship(snap.get("fields") or {}) else "foot"


def enum_name(labels, path, v):
    """Enum value to a short lower-case name, like the page does (shared prefix removed)."""
    m = ((labels or {}).get(path) or {}).get("enum")
    if not m or str(v) not in m:
        return str(v)
    names = list(m.values())
    pre = names[0]
    for n in names:
        while not n.startswith(pre):
            pre = pre[:-1]
    pre = pre[:pre.rfind("_") + 1]
    return m[str(v)][len(pre):].lower().replace("_", " ")


def vital_frac(f, cur, mx):
    c, m = f.get(cur), f.get(mx)
    if not isinstance(c, (int, float)) or not isinstance(m, (int, float)) or m <= 0:
        return None
    return max(0.0, min(1.0, c / m))


VITALS = (("HEALTH", "6.1.1.1", "6.1.1.2"), ("OXYGEN", "6.1.2.1", "6.1.2.2"),
          ("FOOD", "6.1.3.1", "6.1.3.2"), ("WATER", "6.1.4.1", "6.1.4.2"))


def vital_color(frac):
    return RED if frac < .15 else AMBER if frac < .35 else YELLOW if frac < .6 else GREEN


RRR_TEXT = "RRR REMINDER: REPAIR, REARM, REFUEL"


class RrrReminder:
    """Same rule as the Flight tab (owner 2026-12-21): an armistice zone seen in the last 10 minutes arms it; when the ship then settles on a pad
    (landed for 1 s; a hop shorter than HOP_S stays the same landing) the reminder shows for 15 s, once per landing. Needs the clock, so it is a small object, not part of the pure `alerts`."""
    ARM_S, DELAY_S, SHOW_S, HOP_S = 600.0, 1.0, 16.0, 3.0

    def __init__(self):
        self.arm_at, self.landed_at, self.armed, self.done, self.was = -1e9, 0.0, False, False, False
        self.down_at = -1e9

    def update(self, snap, now):
        f = snap.get("fields") or {}
        ship = in_ship(f)
        zone = ((snap.get("game") or {}).get("zone") or {})
        official = any(isinstance(k, str) and k.startswith("6.2.6.") for k in f)
        arm = bool(f.get("6.2.6.3")) if official else zone.get("armistice") is True
        if ship and f.get("3.2.8.1.1"):
            self.down_at = now
        landed = bool(ship and now - self.down_at < self.HOP_S)                # a bounce on the pad is not a take-off
        if ship and arm:
            self.arm_at = now
        if landed and not self.was:
            self.landed_at, self.armed, self.done = now, now - self.arm_at < self.ARM_S, False
        self.was = landed
        if not (landed and self.armed and not self.done and now - self.landed_at >= self.DELAY_S):
            return None
        if now - self.landed_at > self.SHOW_S:
            self.done = True
            return None
        return RRR_TEXT

    def lit(self, now):
        """False during the two off beats that make a new reminder flash; steady afterwards."""
        age = now - self.landed_at - self.DELAY_S
        return age >= 2.0 or int(age / 0.4) % 2 == 0



def altitude_level(snap, acfg, labels=None):
    """altitude.level with the gear and quantum names read from the telemetry: (level, radar metres or None)."""
    f = (snap or {}).get("fields") or {}
    gear = enum_name(labels, altitude.GEAR, f.get(altitude.GEAR, 0))
    qt = enum_name(labels, altitude.QUANTUM, f[altitude.QUANTUM]) if altitude.QUANTUM in f else ""
    return altitude.level(snap, acfg, gear, qt)


STRIP_FIRST = ("altitude", "threat")                     # first among the alerts of their level


def alerts(snap, cfg=None):
    """[(level, text)] worst first. Level 2 = flashing red, 1 = amber (the RRR reminder is drawn blue).
    The alerts themselves are the engine's (alerts.py): every state in cfg["alerts"] ({id: state}) with its HUD toggle on and a level above 0.
    Only NO BREATHABLE AIR is decided here."""
    f = snap.get("fields") or {}
    states = (cfg or {}).get("alerts") or {}
    first, rest = [], []
    for aid in sorted(states, key=lambda i: STRIP_FIRST.index(i) if i in STRIP_FIRST else len(STRIP_FIRST)):
        s = states[aid]
        if (s.get("cfg") or {}).get("hud") and s.get("level", 0) > 0 and s.get("text"):
            (first if aid in STRIP_FIRST else rest).append((s["level"], s["text"]))
    out = first
    if f.get("6.2.1") in (1, 2) and "6.1.1.1" in f and not f.get("6.3.3"):
        out.append((2, "NO BREATHABLE AIR"))
    out += rest
    return sorted(out, key=lambda a: -a[0])


def contracts(snap):
    """Active contracts for the drawer: [{title, rep, open: [objective text], done, total}]."""
    out = []
    for m in (snap.get("game") or {}).get("missions", []):
        if m.get("status") != "active":
            continue
        seen = {}
        for o in m.get("objectives", []):
            if o.get("text") and not o.get("hidden"):
                p = seen.get(o["text"])
                if p is None or (p["state"] == "completed" and o.get("state") != "completed"):
                    seen[o["text"]] = o
        obs = list(seen.values())
        out.append({"title": m.get("title") or "(title unknown)", "rep": m.get("rep"),
                    "open": [o["text"] for o in obs if o.get("state") != "completed"],
                    "done": sum(1 for o in obs if o.get("state") == "completed"), "total": len(obs)})
    return out


def fmt_dur(seconds):
    """'under 2 min', '17 min', '1 h 12 min'."""
    if not isinstance(seconds, (int, float)) or seconds != seconds or seconds < 0:
        return "--"
    if seconds < 90:
        return "under 2 min"
    mins = int(round(seconds / 60))                     # round once, then split: 7190 s is 2 h 0 min, not 1 h 0 min
    if mins < 60:
        return "%d min" % mins
    return "%d h %d min" % divmod(mins, 60)


def server_lines(snap, now=None):
    """The two lines the drawer shows about the server (from Game.log), or None when not on a server:
    ('Europe West (EUW1B)  -  shard 440', 'connected 12 min'). The region name is a guess from the shard code."""
    import time as _t
    sv = (snap.get("game") or {}).get("server") or {}
    if not sv.get("connected") or not sv.get("shard"):
        return None
    code = ((sv.get("region_code") or "") + (sv.get("zone") or "")).upper()
    where = ("%s (%s)" % (sv["region_name"], code) if sv.get("region_name") and code else code or "server")
    num = sv.get("number")
    up = (now if now is not None else _t.time()) - sv["joined_at"] if sv.get("joined_at") else None
    return where + ("  -  shard %s" % num if num else ""), ("connected " + fmt_dur(up)) if up is not None else "connected"


def place_line(snap):
    """The place the game reports (cockpit/place.py), e.g. 'New Babbage, microTech', or '' when the frame carries none."""
    from . import place
    return place.short(place.chain(snap.get("fields")))


def live_line(snap):
    """'Ping: 31 ms | Server: 14 fps | Client: 98 fps': the game's own figures (game.debug 9.5.7.1, 9.5.8.1, 9.5.1), only the ones it sends,
    which needs Game Telemetry Debug Info on. '' when none."""
    f = snap.get("fields") or {}
    num = lambda k: f[k] if isinstance(f.get(k), (int, float)) and not isinstance(f.get(k), bool) else None      # noqa: E731
    ping, sfps, cfps = num("9.5.7.1"), num("9.5.8.1"), num("9.5.1")
    return " | ".join(p for p in ("Ping: %d ms" % round(ping) if ping is not None else "", "Server: %d fps" % round(sfps) if sfps is not None else "",
                                  "Client: %d fps" % round(cfps) if cfps is not None else "") if p)


def drop_line(snap):
    """One line for the drawer about the server of the last dropped connection (from the shard history): (text, 'ok'|'warn'), or None
    when there is none or you are not on a server. 'warn' = you are on a different server than where the last drop happened."""
    sh = (snap.get("game") or {}).get("shards") or {}
    ld, m = sh.get("last_drop"), sh.get("match")
    if not ld or m not in ("same", "different"):
        return None
    code = ((ld.get("region_code") or "") + (ld.get("zone") or "")).upper()
    where = ("%s %s" % (code, ld["number"]) if code and ld.get("number") else ld.get("shard") or "?")
    return ("Same server as your last drop" if m == "same" else "Not your last drop server (%s)" % where), ("ok" if m == "same" else "warn")


def fmt_alt(v):
    if v is None:
        return "--", "m"
    return ("%.1f" % (v / 1000), "km") if abs(v) >= 10000 else ("{:,}".format(round(v)), "m")


def card8(h):
    return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int(round(((h % 360) + 360) % 360 / 45)) % 8]


# ------------------------------------------------------------------ drawing kit
@lru_cache(maxsize=64)
def _font(kind, px):
    px = max(6, int(px))
    names = {"num": [str(ASSETS / "Orbitron-Bold.ttf")], "ui": ["segoeui.ttf", "arial.ttf"], "semi": ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf", "arial.ttf"], "mono": ["consola.ttf", "cour.ttf"]}[kind]
    for n in names:
        try:
            return ImageFont.truetype(n, px)
        except OSError:
            continue
    return ImageFont.load_default()


@lru_cache(maxsize=128)
def _lut(f):
    return [min(255, int(round(i * f / 100.0))) for i in range(256)]


def fade_layer(img, f):
    """Scale a layer's alpha by f (0..1); colours untouched."""
    pct = int(round(max(0.0, min(1.0, f)) * 100))
    if pct >= 100:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(_lut(pct)))
    return out


class Canvas:
    """The five layers of one widget at one size. compose() applies each layer's own opacity."""
    ORDER = LAYERS + ("alert",)

    def __init__(self, w, h, static=None):
        self.size = (w, h)
        self.im = dict(static or {})
        for n in self.ORDER:
            self.im.setdefault(n, Image.new("RGBA", self.size, (0, 0, 0, 0)))
        self.dr = {n: ImageDraw.Draw(self.im[n]) for n in self.ORDER}

    def compose(self, layers, fade=1.0):
        out = Image.new("RGBA", self.size, (0, 0, 0, 0))
        for n in self.ORDER:
            f = 1.0 if n == "alert" else layers.get(n, 1.0) * fade          # alerts are never faded
            if f <= 0.004:
                continue
            out = Image.alpha_composite(out, fade_layer(self.im[n], f))
        return out


def frame_color(accent, accent2):
    """The panel outline: the full secondary colour (owner, 2026-12-19), while the corner ticks stay the primary. Falls back to the primary when
    there is no secondary."""
    return tuple(accent2 or accent)


def _shape_layers(w, h, k, top=0, accent=None, accent2=None):
    """Backdrop (rounded panel) and outline (frame + corner ticks) for a panel of w x h starting `top` px down. Drawn at 3x
    and scaled down so the edges are smooth."""
    accent = accent or ACCENT
    ss = 3
    r = int(8 * k * ss)
    panel = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    frame = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    box = (1, top * ss + 1, w * ss - 2, h * ss - 2)
    ImageDraw.Draw(panel).rounded_rectangle(box, radius=r, fill=PANEL + (255,))
    fd = ImageDraw.Draw(frame)
    fd.rounded_rectangle(box, radius=r, outline=frame_color(accent, accent2) + (200,), width=max(1, int(k * ss * 1.1)))      # thin, but thinner than the corner ticks below
    t = int(14 * k * ss)                                    # brighter corner ticks
    for (x0, y0, dx, dy) in ((box[0], box[1], 1, 1), (box[2], box[1], -1, 1), (box[0], box[3], 1, -1), (box[2], box[3], -1, -1)):
        fd.line([(x0, y0 + dy * r), (x0, y0 + dy * (r + t))], fill=accent + (255,), width=max(2, int(k * ss * 1.6)))
        fd.line([(x0 + dx * r, y0), (x0 + dx * (r + t), y0)], fill=accent + (255,), width=max(2, int(k * ss * 1.6)))
    return panel.resize((w, h), Image.LANCZOS), frame.resize((w, h), Image.LANCZOS)


_static_cache = {}


def _static(kind, w, h, k, top, draw_labels, accent=ACCENT, accent2=ACCENT2):
    """Layers that do not change frame to frame (backdrop, outline, captions), cached per widget and size."""
    key = (kind, w, h, round(k, 3), accent, accent2)
    hit = _static_cache.get(key)
    if hit is None:
        if len(_static_cache) > 24:
            _static_cache.clear()
        panel, frame = _shape_layers(w, h, k, top, accent, accent2)
        labels = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw_labels(labels)
        hit = _static_cache[key] = {"panel": panel, "frame": frame, "labels": labels}
    return hit


def _text(d, xy, s, kind, px, fill, anchor="ls"):
    d.text(xy, s, font=_font(kind, px), fill=fill + (255,), anchor=anchor)


def _bar(d, x, y, w, h, frac, color, track=(26, 43, 58)):
    d.rectangle((x, y, x + w, y + h), fill=track + (255,))
    if frac and frac > 0:
        d.rectangle((x, y, x + max(1, int(w * frac)), y + h), fill=color + (255,))


def _wrap(s, font, width, max_lines):
    words, lines, cur = str(s).split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if font.getlength(t) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and font.getlength(lines[-1] + "...") > width:
            lines[-1] = lines[-1][:-1]
        lines[-1] = lines[-1].rstrip() + "..."
    return lines


# ------------------------------------------------------------------ main panel
SMALL_SIZE = {"flight": (882, 46), "foot": (438, 34)}      # the one-line HUD (the alert strip is added on top)
CLOCK_W = 150                                             # the clock window's width (logical px)
CLK_GAP = 6                                               # logical px between the strip and the clock window
PLACE_W = 190                                             # the location window's width (logical px): fixed, the name shrinks to fit


THR_CELL_W = 76                                          # extra width of the throttle cell in the flight strip


def throttle_on(cfg, ctx):
    """True when the throttle readout belongs in this HUD view (the feature is on and the view is the flight one)."""
    return bool((cfg.get("throttle") or {}).get("enabled")) and ctx == "flight"


def main_size(ctx, k, thr=False):
    w, h = SMALL_SIZE[ctx]
    if thr and ctx == "flight":
        w += THR_CELL_W
    return int(w * k), int((h + ALERT_H) * k)


def _icon(d, kind, cx, cy, r, color):
    """A small pictogram centred on (cx, cy), r px tall/wide, drawn from plain shapes (no image files)."""
    w = max(1, r // 6)
    if kind == "health":                                                    # medkit: rounded square with a cross cut out
        d.rounded_rectangle((cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2), radius=max(2, r // 5), fill=color + (255,))
        t = max(2, r // 4)
        d.rectangle((cx - t // 2, cy - r // 3, cx + t // 2, cy + r // 3), fill=PANEL + (255,))
        d.rectangle((cx - r // 3, cy - t // 2, cx + r // 3, cy + t // 2), fill=PANEL + (255,))
    elif kind == "oxygen":                                                  # O2
        f = _font("num", max(8, int(r * 0.85)))
        d.text((cx - r // 2, cy), "O", font=f, fill=color + (255,), anchor="lm")
        d.text((cx - r // 2 + int(f.getlength("O")), cy + r // 4), "2", font=_font("num", max(6, int(r * 0.5))), fill=color + (255,), anchor="lm")
    elif kind == "food":                                                    # fork and knife
        for dx in (-r // 2, -r // 4, 0):
            d.line((cx - r // 4 + dx + r // 4, cy - r // 2, cx - r // 4 + dx + r // 4, cy - r // 8), fill=color + (255,), width=max(1, w))
        d.line((cx - r // 4, cy - r // 8, cx - r // 4, cy + r // 2), fill=color + (255,), width=w + 1)
        d.rounded_rectangle((cx + r // 4, cy - r // 2, cx + r // 2, cy + r // 8), radius=w, fill=color + (255,))
        d.line((cx + r // 3 + w // 2, cy, cx + r // 3 + w // 2, cy + r // 2), fill=color + (255,), width=w + 1)
    elif kind == "heart":                                                   # heart (parametric curve) with a pulse line
        import math
        s = r / 36.0
        pts = [(cx + s * 16 * math.sin(a) ** 3, cy - s * (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)) + s * 1)
               for a in [i * math.pi / 30 for i in range(61)]]
        d.polygon(pts, fill=color + (255,))
        d.line([(cx - r // 2 + 1, cy), (cx - r // 6, cy), (cx - r // 12, cy - r // 4), (cx + r // 12, cy + r // 4), (cx + r // 6, cy), (cx + r // 2 - 1, cy)], fill=PANEL + (255,), width=max(1, r // 14))
    elif kind == "temp":                                                    # thermometer
        d.rounded_rectangle((cx - r // 8 - w // 2, cy - r // 2, cx + r // 8 + w // 2, cy + r // 5), radius=r // 8, outline=color + (255,), width=max(1, w))
        d.ellipse((cx - r // 4, cy + r // 8, cx + r // 4, cy + r // 2), fill=color + (255,))
        d.line((cx, cy - r // 6, cx, cy + r // 4), fill=color + (255,), width=w + 1)
    elif kind == "water":                                                   # drop
        d.polygon([(cx, cy - r // 2), (cx - r // 3, cy + r // 12), (cx + r // 3, cy + r // 12)], fill=color + (255,))
        d.ellipse((cx - r // 3, cy - r // 12, cx + r // 3, cy + r // 2), fill=color + (255,))
    elif kind == "speed":                                                   # dial: half ring and a needle
        d.arc((cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2 + r // 4), 180, 360, fill=color + (255,), width=w + 1)
        d.line((cx, cy + r // 8, cx + r // 3, cy - r // 3), fill=color + (255,), width=w)
    elif kind == "altitude":                                                # peak
        d.polygon([(cx - r // 2, cy + r // 2), (cx - r // 8, cy - r // 3), (cx + r // 8, cy + r // 12), (cx + r // 4, cy - r // 8), (cx + r // 2, cy + r // 2)], fill=color + (255,))
    elif kind == "throttle":                                                # lever in its slot
        d.rounded_rectangle((cx - r // 4, cy - r // 2, cx + r // 4, cy + r // 2), radius=max(2, r // 5), outline=color + (255,), width=max(1, w))
        d.rounded_rectangle((cx - r // 2, cy - r // 8, cx + r // 2, cy + r // 4), radius=max(1, r // 8), fill=color + (255,), outline=PANEL + (255,))
    elif kind == "heading":                                                 # compass: ring and a needle
        d.ellipse((cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2), outline=color + (255,), width=w)
        d.polygon([(cx + r // 4, cy - r // 4), (cx + r // 12, cy + r // 12), (cx - r // 4, cy + r // 4), (cx - r // 12, cy - r // 12)], fill=color + (255,))
    elif kind == "g":                                                       # G-load: ring with a G
        d.ellipse((cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2), outline=color + (255,), width=w)
        d.text((cx, cy), "G", font=_font("ui", max(6, int(r * 0.55))), fill=color + (255,), anchor="mm")
    elif kind == "fuel":                                                    # fuel pump
        d.rounded_rectangle((cx - r // 2, cy - r // 2, cx + r // 8, cy + r // 2), radius=max(1, r // 10), fill=color + (255,))
        d.rectangle((cx - r // 3, cy - r // 3, cx, cy - r // 12), fill=PANEL + (255,))
        d.line([(cx + r // 8, cy - r // 6), (cx + r // 3, cy - r // 6), (cx + r // 3, cy + r // 3), (cx + r // 2, cy + r // 3), (cx + r // 2, cy - r // 4)], fill=color + (255,), width=max(1, w))
    elif kind == "qt":                                                      # atom: nucleus and two orbits
        d.ellipse((cx - w, cy - w, cx + w, cy + w), fill=color + (255,))
        d.ellipse((cx - r // 2, cy - r // 5, cx + r // 2, cy + r // 5), outline=color + (255,), width=max(1, w // 2 + 1))
        d.ellipse((cx - r // 5, cy - r // 2, cx + r // 5, cy + r // 2), outline=color + (255,), width=max(1, w // 2 + 1))
    elif kind == "boost":                                                   # rocket
        d.polygon([(cx + r // 2, cy - r // 2), (cx + r // 6, cy - r // 2), (cx - r // 3, cy + r // 12), (cx, cy + r // 3)], fill=color + (255,))
        d.polygon([(cx - r // 3, cy + r // 12), (cx - r // 2, cy + r // 2), (cx - r // 12, cy + r // 3)], fill=color + (255,))
    elif kind == "hull":                                                    # a ship from above
        d.polygon([(cx, cy - r // 2), (cx + r // 6, cy), (cx + r // 2, cy + r // 3), (cx, cy + r // 5), (cx - r // 2, cy + r // 3),
                   (cx - r // 6, cy)], fill=color + (255,))
    elif kind == "shield":
        d.polygon([(cx - r // 2 + w, cy - r // 2), (cx + r // 2 - w, cy - r // 2), (cx + r // 2 - w, cy), (cx, cy + r // 2),
                   (cx - r // 2 + w, cy)], fill=color + (255,))
    elif kind == "decoy":                                                   # a flare: a dot with rays
        d.ellipse((cx - r // 6, cy - r // 6, cx + r // 6, cy + r // 6), fill=color + (255,))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            far = r // 2 if not (dx and dy) else r // 3
            d.line((cx + dx * r // 4, cy + dy * r // 4, cx + dx * far, cy + dy * far), fill=color + (255,), width=w)
    elif kind == "noise":                                                   # waves from a point
        d.ellipse((cx - r // 2, cy - w, cx - r // 2 + 2 * w, cy + w), fill=color + (255,))
        for n in (r // 2, r - w):
            d.arc((cx - r // 2 - n + w, cy - n // 2 - w, cx - r // 2 + n + w, cy + n // 2 + w), 300, 60, fill=color + (255,), width=w + 1)
    elif kind == "kills":                                                   # crosshair
        d.ellipse((cx - r // 3, cy - r // 3, cx + r // 3, cy + r // 3), outline=color + (255,), width=w + 1)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            d.line((cx + dx * r // 6, cy + dy * r // 6, cx + dx * r // 2, cy + dy * r // 2), fill=color + (255,), width=w)
    elif kind == "medpen":                                                  # an injector: grip, barrel, needle
        d.rectangle((cx - r // 4, cy - r // 2, cx + r // 4, cy - r // 2 + w), fill=color + (255,))
        d.rounded_rectangle((cx - r // 6, cy - r // 3, cx + r // 6, cy + r // 4), radius=w, fill=color + (255,))
        d.line((cx, cy + r // 4, cx, cy + r // 2), fill=color + (255,), width=w)
    elif kind == "grenade":                                                 # round body, cap and lever
        d.ellipse((cx - r // 3, cy - r // 5, cx + r // 3, cy + r // 2), fill=color + (255,))
        d.rectangle((cx - r // 8, cy - r // 3, cx + r // 8, cy - r // 6), fill=color + (255,))
        d.line([(cx - r // 8, cy - r // 2), (cx + r // 4, cy - r // 2), (cx + r // 2 - w, cy - r // 6)], fill=color + (255,), width=w)
    elif kind == "mag":                                                     # a slightly raked magazine with its floor plate
        d.polygon([(cx - r // 4, cy - r // 2), (cx + r // 5, cy - r // 2), (cx + r // 3, cy + r // 3), (cx - r // 8, cy + r // 3)], fill=color + (255,))
        d.line((cx - r // 6, cy + r // 2, cx + r // 2 - w, cy + r // 2), fill=color + (255,), width=w + 1)
    elif kind == "drug":                                                    # a capsule, split across the middle
        d.rounded_rectangle((cx - r // 4, cy - r // 2, cx + r // 4, cy + r // 2), radius=r // 4, fill=color + (255,))
        d.line((cx - r // 4, cy, cx + r // 4, cy), fill=PANEL + (255,), width=w)
    elif kind == "clock":                                                   # ring with two hands
        d.ellipse((cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2), outline=color + (255,), width=w + 1)
        d.line((cx, cy, cx, cy - r // 3), fill=color + (255,), width=w + 1)
        d.line((cx, cy, cx + r // 4, cy + r // 8), fill=color + (255,), width=w + 1)
    elif kind == "pin":                                                     # a map pin: round head with a hole, point below
        d.ellipse((cx - r // 3, cy - r // 2, cx + r // 3, cy + r // 6), fill=color + (255,))
        d.polygon([(cx - r // 4, cy), (cx + r // 4, cy), (cx, cy + r // 2)], fill=color + (255,))
        d.ellipse((cx - r // 8, cy - r // 4, cx + r // 8, cy), fill=PANEL + (255,))
    elif kind == "landed":                                                  # arrow down onto the ground
        d.line((cx, cy - r // 2, cx, cy + r // 6), fill=color + (255,), width=w + 1)
        d.polygon([(cx - r // 4, cy), (cx + r // 4, cy), (cx, cy + r // 3)], fill=color + (255,))
        d.line((cx - r // 2, cy + r // 2, cx + r // 2, cy + r // 2), fill=color + (255,), width=w + 1)
    elif kind == "inflight":                                                # arrow up
        d.line((cx, cy + r // 2, cx, cy - r // 6), fill=color + (255,), width=w + 1)
        d.polygon([(cx - r // 4, cy), (cx + r // 4, cy), (cx, cy - r // 2)], fill=color + (255,))
    elif kind == "gear":                                                    # cog
        d.ellipse((cx - r // 3, cy - r // 3, cx + r // 3, cy + r // 3), outline=color + (255,), width=w + 1)
        for ang in range(0, 360, 45):
            import math
            x2, y2 = cx + math.cos(math.radians(ang)) * r // 2, cy + math.sin(math.radians(ang)) * r // 2
            d.line((cx + math.cos(math.radians(ang)) * r // 3, cy + math.sin(math.radians(ang)) * r // 3, x2, y2), fill=color + (255,), width=w + 1)
    elif kind in ("coupled", "decoupled"):                                  # two arrows: facing each other (coupled) or apart
        for y, dx in ((cy - r // 6, 1), (cy + r // 4, -1)):
            d.line((cx - r // 2, y, cx + r // 2, y), fill=color + (255,), width=w)
            tip = cx + dx * r // 2
            d.polygon([(tip, y), (tip - dx * r // 4, y - r // 6), (tip - dx * r // 4, y + r // 6)], fill=color + (255,))
        if kind == "decoupled":
            d.line((cx - r // 2, cy + r // 2, cx + r // 2, cy - r // 2), fill=color + (255,), width=w)


def _level_color(fr, accent=ACCENT):
    return RED if fr is not None and fr < .15 else AMBER if fr is not None and fr < .35 else accent


def throttle_text(snap):
    """Signed percent of full deflection (the bar is centre-zero), or "--" while there is no reading."""
    th = snap.get("throttle") or {}
    return ("%+d%%" % round(th["value"] * 100)) if th.get("connected") and isinstance(th.get("value"), (int, float)) else "--"


def small_cells(snap, ctx, labels=None, thr=False, accent=ACCENT):
    """What the HUD strip shows: [(icon, text, colour, sub)] in order; sub is a second small line (unit) or "". Same sources
    colour follows the value."""
    f = snap.get("fields") or {}
    out = []
    if ctx == "flight":
        ship = in_ship(f)
        spd = val(f, "3.2.8.3.1", ship) if ship else None
        alt = val(f, "3.2.8.3.6") if ship else None
        hdg = val(f, "3.2.8.3.10", ship) if ship else None
        gl = val(f, "3.2.8.3.4.1", ship) if ship else None
        av, au = fmt_alt(alt)
        out = [("speed", ("%d" % round(spd)) if spd is not None else "--", WHITE, "m/s"),
               ("altitude", av if alt is not None else "--", WHITE, au),
               ("heading", ("%03d" % (round(hdg) % 360)) if hdg is not None else "--", WHITE, card8(hdg) if hdg is not None else ""),
               ("g", ("%.1f" % gl) if gl is not None else "--", WHITE, "G")]
        if thr:
            out.append(("throttle", throttle_text(snap), WHITE, "THR"))
        for icon, name, p, zero in (("fuel", "H2", "3.2.8.3.2", False), ("qt", "QT", "3.2.8.3.3", False), ("boost", "BOOST", "3.2.8.3.5.3", True)):
            v = val(f, p, zero) if ship else None
            fr = max(0.0, min(1.0, v)) if isinstance(v, (int, float)) else None
            out.append((icon, "%s %s" % (name, ("%d%%" % round(fr * 100)) if fr is not None else "--%"), _level_color(fr, accent), ""))
    else:
        for (name, c, m), icon in zip(VITALS, ("health", "oxygen", "food", "water")):
            fr = vital_frac(f, c, m)
            out.append((icon, ("%d%%" % round(fr * 100)) if fr is not None else "--", vital_color(fr) if fr is not None else DIM, ""))
        hr, bt = f.get("6.1.7"), f.get("6.1.5.1")
        out += [("heart", ("%d" % round(hr)) if isinstance(hr, (int, float)) else "--", WHITE, ""),
                ("temp", ("%.1f C" % bt) if isinstance(bt, (int, float)) else "--", WHITE, "")]
    return out


def combat_line(snap, cfg, ctx):
    """True when the strip shows the combat readings: on foot, and the telemetry (else the game log) says NOT in an armistice zone."""
    f = snap.get("fields") or {}
    if ctx != "foot" or not cfg.get("combat_line", True) or not snap.get("connected") or not f:
        return False
    if any(k.startswith("6.2.6.") for k in f):
        return not f.get("6.2.6.3")
    return ((snap.get("game") or {}).get("zone") or {}).get("armistice") is False


def combat_cells(snap):
    """The combat strip's cells, shaped like small_cells(). Counts are "--" until the kit is known; 0 is red, 1 amber."""
    f = snap.get("fields") or {}
    kit = ((snap.get("game") or {}).get("fps") or {}).get("kit") or {}
    if not kit.get("known"):
        kit = {}
    weapons = kit.get("weapons") or [{}]

    def count(icon, n):
        if not isinstance(n, (int, float)):
            return icon, "--", DIM, ""
        return icon, "%d" % n, RED if n <= 0 else AMBER if n == 1 else WHITE, ""

    hp, ox = vital_frac(f, "6.1.1.1", "6.1.1.2"), vital_frac(f, "6.1.2.1", "6.1.2.2")
    if hp is None and f.get("6.1.1.2"):
        hp = 0.0                                              # proto3 leaves a zero out
    if ox is None and f.get("6.1.2.2"):
        ox = 0.0
    out = [("health", "%d%%" % round(hp * 100) if hp is not None else "--", vital_color(hp) if hp is not None else DIM, "")]
    if ox is not None and round(ox * 100) < 100:
        out.append(("oxygen", "%d%%" % round(ox * 100), vital_color(ox), ""))
    hr, drug = f.get("6.1.7"), f.get("6.1.10")
    out.append(("heart", "%d" % round(hr) if isinstance(hr, (int, float)) else "--", WHITE, ""))
    out += [count("medpen", kit.get("medpens")), count("grenade", kit.get("grenades")), count("mag", (weapons[0] or {}).get("spare"))]
    if isinstance(drug, (int, float)) and drug > 0:
        out.append(("drug", "%d" % drug, RED if drug >= 3 else AMBER, ""))
    return out


def _line_info(cfg):
    """What the alert engine says about the ship you are in (alerts.py), {} without it."""
    return (((cfg or {}).get("alerts") or {}).get("debrief") or {}).get("line") or {}


def ship_combat_line(snap, cfg, ctx):
    """True when the flight strip shows the ship combat readings: in a ship and in a fight (the engine says), or in SCM with the weapons
    powered and known to be outside an armistice zone."""
    f = snap.get("fields") or {}
    if ctx != "flight" or not cfg.get("ship_combat_line", True) or not snap.get("connected") or not in_ship(f):
        return False
    if _line_info(cfg).get("fighting"):
        return True
    if f.get("3.2.12.1") != 2 or not f.get("3.2.9.3"):
        return False
    if any(k.startswith("6.2.6.") for k in f):
        return not f.get("6.2.6.3")
    return ((snap.get("game") or {}).get("zone") or {}).get("armistice") is False


def ship_cells(snap, cfg):
    """The ship combat strip's cells, shaped like small_cells(): hull, weakest shield face, decoys, noise, boost, speed, kills."""
    from .alerts import DEFS, _countermeasures, _faces               # here: alerts imports this module
    f = snap.get("fields") or {}
    lim = {p["key"]: p["default"] for ident in ("shields", "countermeasures") for p in DEFS[ident]["params"]}
    lim.update(_line_info(cfg))
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)      # noqa: E731
    pct = lambda v: max(0.0, min(1.0, v)) * 100                                     # noqa: E731
    level = lambda pc, warn, crit: RED if pc < crit else AMBER if pc < warn else WHITE  # noqa: E731
    hull = f.get("3.2.11")
    out = [("hull", "%d%%" % round(pct(hull)), level(pct(hull), lim["hull_warn"], lim["hull_crit"]), "") if number(hull)
           else ("hull", "--", DIM, "")]
    faces, whole = _faces(f), f.get("3.2.10.1")
    if not f.get("3.2.9.8") and any(k.startswith("3.2.9.") for k in f):
        out.append(("shield", "OFF", AMBER, ""))
    elif faces or number(whole):
        i = min(range(len(faces)), key=faces.__getitem__) if faces else 0
        pc = pct(faces[i] if faces else whole)
        out.append(("shield", ("FBLR"[i] + " " if len(faces) == 4 else "") + "%d%%" % round(pc), level(pc, lim["shield_warn"], lim["shield_crit"]), ""))
    else:
        out.append(("shield", "--", DIM, ""))
    have = _countermeasures(f)
    for icon, key in (("decoy", "decoys"), ("noise", "noise")):
        n = have.get(key)
        out.append((icon, "--", DIM, "") if n is None else (icon, "%d" % n, RED if n <= 0 else AMBER if n < lim[key] else WHITE, ""))
    flight = any(k.startswith("3.2.8.3.") for k in f)                # inside a block that is sent, a missing value is 0
    boost = val(f, "3.2.8.3.5.3", flight)
    out.append(("boost", "%d%%" % round(pct(boost)), _level_color(pct(boost) / 100, accent_for(snap)), "") if number(boost)
               else ("boost", "--", DIM, ""))
    speed = val(f, "3.2.8.3.1", flight)
    out.append(("speed", "%d" % round(speed) if number(speed) else "--", WHITE, "m/s"))
    kills = ((snap.get("game") or {}).get("fight") or {}).get("kills")
    out.append(("kills", "%d" % kills if number(kills) else "--", WHITE if number(kills) else DIM, ""))
    return out


def small_chips(snap, labels=None, accent=ACCENT):
    """Flight state pills at the right end of the flight strip: [(icon, text, colour)] (empty when not in a ship)."""
    f = snap.get("fields") or {}
    if not in_ship(f):
        return []
    gear = enum_name(labels, "3.2.8.1.2", f.get("3.2.8.1.2", 0))
    coupled = bool(f.get("3.2.8.2.1.2"))
    landed = bool(f.get("3.2.8.1.1"))
    return [("landed" if landed else "inflight", "LANDED" if landed else "IN FLIGHT", accent),
            ("gear", "GEAR", GREEN if gear == "deployed" else AMBER if gear not in ("retracted", "0") else DIM),
            ("coupled" if coupled else "decoupled", "COUPLED" if coupled else "DECOUPLED", accent if coupled else AMBER)]


SMALL_CELL_W = {"foot": (70, 70, 70, 70, 54, 80), "flight": (72, 86, 66, 66, 96, 96, 122)}   # logical px per cell; a cell is 27 + its widest text + 14 (the 2 px dividers made the old widths look crowded)
COMBAT_CELL_W = {"health": 72, "oxygen": 72, "heart": 62, "medpen": 52, "grenade": 52, "mag": 56, "drug": 48}   # relative: percentages need the room
SHIP_CELL_W = {"hull": 72, "shield": 90, "decoy": 56, "noise": 56, "boost": 72, "speed": 86, "kills": 56}        # relative, like the above
SMALL_CHIP_W = (86, 64, 100)                                                       # flight pills: LANDED/IN FLIGHT, GEAR, (DE)COUPLED
SMALL_PAD = 12


def render_small(snap, cfg, k, t, fade, ctx, labels=None):
    thr = throttle_on(cfg, ctx)
    acc = accent_for(snap)
    W, H = main_size(ctx, k, thr)
    u = lambda v: int(round(v * k))                                      # noqa: E731
    top = u(ALERT_H)
    ship = ship_combat_line(snap, cfg, ctx)
    combat = ship or combat_line(snap, cfg, ctx)
    if combat:                                                             # same strip, its width shared by however many cells there are
        cells, table = (ship_cells(snap, cfg), SHIP_CELL_W) if ship else (combat_cells(snap), COMBAT_CELL_W)
        share = (sum(SMALL_CELL_W[ctx]) + (THR_CELL_W if thr else 0)) / sum(table[c[0]] for c in cells)
        widths = tuple(table[c[0]] * share for c in cells)
    else:
        cells = small_cells(snap, ctx, labels, thr, acc)
        widths = SMALL_CELL_W[ctx][:4] + (THR_CELL_W,) + SMALL_CELL_W[ctx][4:] if thr else SMALL_CELL_W[ctx]
    starts = [SMALL_PAD + sum(widths[:i]) for i in range(len(cells))]
    mid = top + (H - top) // 2

    acc2 = accent2_for(snap)

    def static_dividers(img):                                              # the secondary colour: the one place it shows as itself on the bar
        d = ImageDraw.Draw(img)
        for x in starts[1:]:
            d.line((u(x), top + u(8), u(x), H - u(8)), fill=acc2 + (255,), width=max(2, u(2)))
    st = _static("small-" + ctx + ("-thr" if thr else "") + ("-combat-" + "-".join(c[0] for c in cells) if combat else ""), W, H, k, top, static_dividers, acc, acc2)
    cv = Canvas(W, H, {"panel": st["panel"], "frame": st["frame"], "labels": st["labels"]})
    cv.im["values"] = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vd = ImageDraw.Draw(cv.im["values"])
    if not snap.get("connected") and not (snap.get("fields") or {}):
        _text(vd, (W // 2, mid), "WAITING FOR THE GAME", "num", u(10), DIM, "mm")
    else:
        for x, (icon, text, color, sub) in zip(starts, cells):
            _icon(vd, icon, u(x + 12), mid, u(15), color if icon in ("health", "oxygen", "food", "water", "fuel", "qt", "boost", "medpen", "grenade", "mag", "drug", "hull", "shield", "decoy", "noise") else acc)
            tx = u(x + 27)
            if sub:
                _text(vd, (tx, mid - u(7)), text, "num", u(10), color, "lm")
                _text(vd, (tx, mid + u(9)), sub, "ui", u(9), DIM, "lm")
            else:
                _text(vd, (tx, mid), text, "num", u(10), color, "lm")
        x = SMALL_PAD + sum(widths) + 4
        for (icon, text, color), cw in zip(small_chips(snap, labels, acc) if ctx == "flight" else [], SMALL_CHIP_W):
            vd.rounded_rectangle((u(x), mid - u(10), u(x + cw - 6), mid + u(10)), radius=u(5), fill=color + (40,), outline=color + (90,))
            _icon(vd, icon, u(x + 11), mid, u(11), color)
            _text(vd, (u(x + 21), mid), text, "ui", u(10), color, "lm")
            x += cw
    _alert_strip(cv.dr["alert"], snap, W, top, u, t, cfg)
    if cfg.get("edit"):
        cv.dr["alert"].rectangle((0, top, W - 1, H - 1), outline=WHITE + (200,), width=max(1, u(1)))
    return cv.compose(cfg.get("layers", {}), fade)


def _alert_strip(ad, snap, W, top, u, t, cfg=None):
    al = alerts(snap, cfg)
    if al:
        on = int(t * 2.5) % 2 == 0 or al[0][0] < 2                      # level 2 flashes, level 1 and 0 stay on
        color = RED if al[0][0] >= 2 else AMBER if al[0][0] == 1 else ACCENT
        if al[0][1] == RRR_TEXT:
            from .alerts import ENGINE                                   # here: alerts imports this module
            r = ENGINE.rrr                                              # read once: a disconnect clears it from another thread
            color, on = ACCENT, r is None or r.lit(time.time())      # calm blue; a new one blinks a couple of times
        if on:
            ad.rounded_rectangle((u(2), u(2), W - u(3), top - u(5)), radius=u(6), fill=color + (235,))
            said = "  /  ".join(a[1] for a in al[:2])                    # a contract objective can be longer than the panel
            px = _fit(said, "num", 11, W - u(16), u(1000) / 1000)
            _text(ad, (W // 2, top // 2), _clip(said, _font("num", px), W - u(16)), "num", px, (20, 8, 8), "mm")


def render_main(snap, cfg, k, t=0.0, fade=1.0, labels=None):
    """The HUD strip as a straight-alpha RGBA image (alert strip on top, one line below). `t` drives the flashing."""
    return render_small(snap, cfg, k, t, fade, context(snap, cfg), labels)


def clock_text(now, h24):
    """Local time as shown in the clock window: '21:47' or '9:47 PM'."""
    if h24:
        return "%02d:%02d" % (now.hour, now.minute)
    return "%d:%02d %s" % (now.hour % 12 or 12, now.minute, "AM" if now.hour < 12 else "PM")


def clock_size(ctx, k):
    return int(CLOCK_W * k), main_size(ctx, k)[1]


def render_clock(now, cfg, k, fade, ctx, accent=ACCENT, accent2=ACCENT2):
    """The clock window left of the strip: a clock icon, the PC's local time in white, LOCAL TIME in grey below it."""
    W, H = clock_size(ctx, k)
    u = lambda v: int(round(v * k))                                      # noqa: E731
    top = u(ALERT_H)
    st = _static("clk-" + ctx, W, H, k, top, lambda img: None, accent, accent2)
    cv = Canvas(W, H, {"panel": st["panel"], "frame": st["frame"], "labels": st["labels"]})
    cv.im["values"] = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vd = ImageDraw.Draw(cv.im["values"])
    mid = top + (H - top) // 2
    _icon(vd, "clock", u(24), mid, u(15), accent2)                       # the secondary colour (owner, 2026-12-19)
    _text(vd, (u(42), mid - u(7)), clock_text(now, cfg.get("clock24", True)), "num", u(12), WHITE, "lm")
    _text(vd, (u(42), mid + u(9)), "LOCAL TIME", "ui", u(9), DIM, "lm")
    return cv.compose(cfg.get("layers", {}), fade)


def place_name(snap):
    """Only the last part of the location ('Seraphim Station'), '--' when the game reports none."""
    from . import place
    names = place.chain(snap.get("fields"))
    return names[-1] if names else "--"


def fit_text(s, kind, px, width, k):
    """(text, pixel size): as large as `px` allows inside `width` physical px, down to 6 logical px; only then cut with an ellipsis."""
    size, low = max(6, int(round(px * k))), max(6, int(round(6 * k)))
    while size > low and _font(kind, size).getlength(s) > width:
        size -= 1
    if _font(kind, size).getlength(s) > width:
        while len(s) > 1 and _font(kind, size).getlength(s + "\u2026") > width:
            s = s[:-1]
        s = s.rstrip() + "\u2026"
    return s, size


def place_size(ctx, k):
    return int(PLACE_W * k), main_size(ctx, k)[1]


def render_place(name, cfg, k, fade, ctx, accent=ACCENT, accent2=ACCENT2):
    """The location window right of the strip: a pin, the place's name in white (sized to fit), LOCATION in grey below it."""
    W, H = place_size(ctx, k)
    u = lambda v: int(round(v * k))                                      # noqa: E731
    top = u(ALERT_H)
    st = _static("loc-" + ctx, W, H, k, top, lambda img: None, accent, accent2)
    cv = Canvas(W, H, {"panel": st["panel"], "frame": st["frame"], "labels": st["labels"]})
    cv.im["values"] = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vd = ImageDraw.Draw(cv.im["values"])
    mid = top + (H - top) // 2
    _icon(vd, "pin", u(21), mid, u(17), accent2)
    text, size = fit_text(name, "num", 12, W - u(36) - u(10), k)
    vd.text((u(36), mid - u(7)), text, font=_font("num", size), fill=WHITE + (255,), anchor="lm")
    _text(vd, (u(36), mid + u(9)), "LOCATION", "ui", u(9), DIM, "lm")
    return cv.compose(cfg.get("layers", {}), fade)


# ------------------------------------------------------------------ altitude overlay
ALT_SIZE = (190, 104)                                    # logical px


def altitude_size(k):
    return int(ALT_SIZE[0] * k), int(ALT_SIZE[1] * k)


def render_altitude(snap, level, metres, acfg, k=1.0, t=0.0, layers=None):
    """The altitude overlay: a caption, the radar altitude large ("-- m" without a reading) and a state line. `t` drives the flashing."""
    W, H = altitude_size(k)
    u = lambda v: int(round(v * k))                                      # noqa: E731
    acc, acc2 = accent_for(snap), accent2_for(snap)

    def caption(img):
        _text(ImageDraw.Draw(img), (W // 2, u(18)), "ALTITUDE", "semi", u(11), DIM, "mm")
    st = _static("altitude", W, H, k, 0, caption, acc, acc2)
    cv = Canvas(W, H, {"panel": st["panel"], "frame": st["frame"], "labels": st["labels"]})
    color = RED if level == 2 else AMBER if level == 1 else WHITE
    _text(cv.dr["values"], (W // 2, u(48)), "%d m" % round(metres) if metres is not None else "-- m", "num", u(28), color, "mm")
    box = (u(10), u(72), W - u(11), u(94))
    if level:
        if level < 2 or int(t * 2.5) % 2 == 0:                           # the same flashing as the HUD's alert strip
            cv.dr["alert"].rounded_rectangle(box, radius=u(6), fill=color + (235,))
            _text(cv.dr["alert"], (W // 2, u(83)), "PULL UP" if level == 2 else "LOW ALTITUDE", "num", u(11), (20, 8, 8), "mm")
    else:
        c = altitude.clean(acfg)
        word = "DRAG TO MOVE" if acfg.get("move") else "ALERTS OFF" if not c["on"] else ""
        if word:
            _text(cv.dr["alert"], (W // 2, u(83)), word, "semi", u(11), acc if acfg.get("move") else DIM, "mm")
    if acfg.get("move"):                                                 # the resize grip in the bottom right corner
        _grip(cv.dr["alert"], W, H, u)
    return cv.compose(layers or DEFAULTS["layers"])


def _grip(d, W, H, u):
    for n in (6, 11, 16):
        d.line((W - u(4) - u(n), H - u(4), W - u(4), H - u(4) - u(n)), fill=WHITE + (255,), width=max(1, u(2)))


# ------------------------------------------------------------------ generic alert card
CARD_SIZE, BANNER_SIZE = (190, 104), (380, 70)           # logical px; a card grows downwards for its bars or ring
MAX_BARS = 6


def _card_bars(state):
    """(ring faces or [], rows of bars) from a state: bars are the faces then the hull when `ring` is set."""
    bars = [b for b in (state.get("bars") or []) if isinstance(b, (list, tuple)) and len(b) == 2][:MAX_BARS + 4]
    if not state.get("ring"):
        return [], bars[:MAX_BARS]
    hull = [b for b in bars if str(b[0]).upper().startswith("HULL")]
    return [b for b in bars if b not in hull], hull[:1]


STATS_TOP, STATS_ROW = 30, 16
WRAP_H = 30                                             # two lines of `sub` under the value, for a state with `wrap`


def _clip(s, font, width):
    """`s`, cut with "..." when it is wider than `width`."""
    if font.getlength(s) <= width:
        return s
    while s and font.getlength(s.rstrip() + "...") > width:
        s = s[:-1]
    return s.rstrip() + "..."


def card_size(state, k):
    if state.get("big"):
        w, h = BANNER_SIZE
    else:
        w, h = CARD_SIZE
        if state.get("stats"):                                           # a table of readings instead of one big value
            return int(w * k), int((STATS_TOP + STATS_ROW * len(state["stats"]) + 36) * k)
        faces, rows = _card_bars(state)
        h += (56 if faces else 0) + 13 * len(rows)
        if not faces and not rows and state.get("frac") is not None:
            h += 10
        if state.get("wrap"):
            h += WRAP_H
    return int(w * k), int(h * k)


def _fit(s, kind, px, width, k):
    """The size at which `s` fits `width`, from `px` down to 9 logical px."""
    while px > 9 and _font(kind, int(px * k)).getlength(s) > width:
        px -= 1
    return int(px * k)


def render_card(state, move=False, k=1.0, t=0.0, layers=None, snap=None):
    """One alert's overlay, from the engine's state: title, big value, bar(s) or shield ring, and a state line (a wide banner when `big`).
    `move` adds the grip and, on a quiet card, DRAG TO MOVE; `t` drives the flashing; `snap` only picks the maker's colours."""
    W, H = card_size(state, k)
    u = lambda v: int(round(v * k))                                      # noqa: E731
    acc, acc2 = accent_for(snap), accent2_for(snap)
    level = state.get("level") or 0
    color = RED if level >= 2 else AMBER if level == 1 else WHITE
    lit = level == 1 or (level >= 2 and int(t * 2.5) % 2 == 0)           # red flashes, amber stays on
    title = str(state.get("title") or "").upper()
    word = str(state.get("word") or state.get("text") or "")
    value = state.get("value")
    value = "" if value is None else str(value)
    on = (state.get("cfg") or {}).get("on", True)
    quiet = "DRAG TO MOVE" if move else "ALERTS OFF" if not on else ""
    big = bool(state.get("big"))

    def caption(img):
        if not big:
            _text(ImageDraw.Draw(img), (W // 2, u(18)), title, "semi", _fit(title, "semi", 11, W - u(20), k), DIM, "mm")
    st = _static("card-%s-%d" % (title, big), W, H, k, 0, caption, acc, acc2)
    cv = Canvas(W, H, {"panel": st["panel"], "frame": st["frame"], "labels": st["labels"]})
    vd, ad = cv.dr["values"], cv.dr["alert"]

    def line(d, y, s, kind, px, fill):
        _text(d, (W // 2, u(y)), s, kind, _fit(s, kind, px, W - u(20), k), fill, "mm")

    if big:
        head = word or value or title or "--"
        sub = str(state.get("sub") or (state.get("text") if state.get("text") != head else "") or "")
        ink = color
        if level and lit:
            ad.rounded_rectangle((u(4), u(4), W - u(5), H - u(5)), radius=u(6), fill=color + (235,))
            ink = (20, 8, 8)
        d = ad if level else vd                                          # an alert is never faded
        line(d, 14, title, "semi", 11, ink if level else DIM)
        line(d, 36, head, "num", 22, ink)
        under = sub if level else quiet or sub
        if under:
            line(d, 56, under, "semi", 11, ink if level else DIM)
    elif state.get("stats"):
        for i, (label, reading, cause) in enumerate(state["stats"]):
            y = STATS_TOP + STATS_ROW * i
            d, ink, dim = vd, WHITE, DIM
            if cause:                                                    # what makes the link unstable: boxed, never faded
                ad.rounded_rectangle((u(7), u(y), W - u(8), u(y + 15)), radius=u(4), fill=AMBER + (235,))
                d, ink, dim = ad, (20, 8, 8), (20, 8, 8)
            font = _font("semi", u(11))
            reading = _clip(str(reading), font, (W - u(24)) * 0.6)
            room = W - u(30) - font.getlength(reading)                   # what the reading leaves for the name
            px = _fit(str(label), "semi", 11, room, k)
            _text(d, (u(12), u(y + 8)), _clip(str(label), _font("semi", px), room), "semi", px, dim, "lm")
            _text(d, (W - u(12), u(y + 8)), reading, "semi", u(11), ink, "rm")
        under = word if level else quiet or str(state.get("ok") or "")
        line(ad, H / k - 18, under, "num" if level else "semi", 11, AMBER if level else acc if move else DIM)
    else:
        shown = value or "--"
        if _font("num", u(14)).getlength(shown) <= W - u(20):
            line(vd, 48, shown, "num", 28, color)
        else:                                                            # a long one (a contract objective): two smaller lines
            for i, s in enumerate(_wrap(shown, _font("semi", u(12)), W - u(20), 2)):
                _text(vd, (W // 2, u(41 + i * 16)), s, "semi", u(12), color, "mm")
        y = 66
        faces, rows = _card_bars(state)
        if faces:
            n, cx, cy, r = len(faces), W // 2, u(y + 26), u(25)
            gap = 8 if n > 1 else 0
            for i, (_, fr) in enumerate(faces):
                a0 = -90 - 180 / n + i * 360 / n + gap / 2
                box = (cx - r, cy - r, cx + r, cy + r)
                vd.arc(box, a0, a0 + 360 / n - gap, fill=(26, 43, 58, 255), width=u(7))
                if fr:
                    vd.arc(box, a0, a0 + (360 / n - gap) * min(1.0, fr), fill=vital_color(fr) + (255,), width=u(7))
            y += 56
        for label, fr in rows:
            _text(vd, (u(10), u(y + 4)), str(label)[:10].upper(), "ui", u(9), DIM, "lm")
            _bar(vd, u(70), u(y + 1), W - u(81), u(6), min(1.0, fr) if fr is not None else 0, vital_color(fr or 0))
            y += 13
        if not faces and not rows and state.get("frac") is not None:
            _bar(vd, u(10), u(y + 1), W - u(21), u(5), max(0.0, min(1.0, state["frac"])), color if level else acc)
        if state.get("wrap"):
            for i, s in enumerate(_wrap(str(state.get("sub") or ""), _font("semi", u(11)), W - u(20), 2)):
                _text(vd, (W // 2, u(y + 4 + i * 14)), s, "semi", u(11), WHITE, "mm")
        base = H / k - 32                                                # the state line: the same box as the altitude card's
        if level:
            if lit:
                ad.rounded_rectangle((u(10), u(base), W - u(11), u(base + 22)), radius=u(6), fill=color + (235,))
                line(ad, base + 11, word, "num", 11, (20, 8, 8))
        else:
            under = quiet or ("" if state.get("wrap") else str(state.get("sub") or ""))
            if under:
                line(ad, base + 11, under, "semi", 11, acc if move else DIM)
    if move:
        _grip(ad, W, H, u)
    return cv.compose(layers or DEFAULTS["layers"])


# ------------------------------------------------------------------ throttle bar (ported from mobiThrottle's bar.py)
THROTTLE_LOOK = {"orientation": "vertical", "w": 60, "h": 260, "bg_opacity": 0.85, "line_opacity": 1.0, "centre_zero": False,
                 "detents": [None, None]}
FORWARD_COLOR, REVERSE_COLOR, GREY = (94, 224, 138), (255, 107, 90), (72, 88, 106)
ZERO_BAND = 0.03


def throttle_size(look, k=1.0):
    """(width, height) in pixels: the long side is the travel."""
    a, b = look.get("w", 60), look.get("h", 260)
    long_, short = max(a, b), min(a, b)
    return (int(round(short * k)), int(round(long_ * k))) if look.get("orientation", "vertical") != "horizontal" else (int(round(long_ * k)), int(round(short * k)))


def _mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def indicator_color(value, line, centre_zero):
    """Colour of the moving indicator: the line colour at zero shading to amber at full deflection, or (centre-zero mode) green above
    zero and red below."""
    if centre_zero:
        return line if abs(value) < ZERO_BAND else FORWARD_COLOR if value > 0 else REVERSE_COLOR
    return _mix(line, AMBER, max(0.0, min(1.0, (abs(value) - ZERO_BAND) / (1.0 - ZERO_BAND))))


@lru_cache(maxsize=16)
def _throttle_base(orientation, W, H, k, bg_opacity, line_opacity, connected, detents):
    """Everything on the bar except the knob (panel, track, centre line, ticks, detent marks), drawn once per look and size."""
    ss = 3
    w, h = W * ss, H * ss
    vertical = orientation != "horizontal"
    length, thick = (h, w) if vertical else (w, h)
    xy = (lambda along, cross: (cross, along)) if vertical else (lambda along, cross: (along, cross))
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    radius = int(min(40 * k, max(8 * k, min(W, H) * 0.22)) * ss)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=PANEL + (int(255 * max(0.0, min(1.0, bg_opacity))),))
    line = GREY if not connected else ACCENT
    lo = int(255 * max(0.0, min(1.0, line_opacity)) * (1.0 if connected else 0.45))
    dim = _mix(line, PANEL, 0.45)
    margin = int(10 * k * ss)
    c0, c1 = margin, thick - margin
    lw = max(1, int(k * ss))
    box = [xy(0, c0), xy(length - 1, c1)]
    d.rounded_rectangle((min(box[0][0], box[1][0]), min(box[0][1], box[1][1]), max(box[0][0], box[1][0]), max(box[0][1], box[1][1])),
                        radius=radius, outline=dim + (lo,), width=lw)
    mid = thick // 2
    d.line([xy(0, mid), xy(length, mid)], fill=dim + (lo,), width=2 * lw)
    for i in range(11):                                                  # ticks, skipped where the corner curves away
        along = i / 10.0 * length
        if along < radius or along > length - radius:
            continue
        major = abs(along - length / 2) < 2 * ss
        tl = margin - (2 if major else 5) * ss
        col = line if major else dim
        for a0, a1 in ((c0 - tl, c0), (c1, c1 + tl)):
            d.line([xy(along, a0), xy(along, a1)], fill=col + (lo,), width=(2 if major else 1) * lw)
    for pos in detents:
        along = (pos + 1.0) / 2.0 * length
        d.line([xy(along, c0 - 6 * ss), xy(along, c1 + 6 * ss)], fill=AMBER + (lo,), width=2 * lw)
    return img.resize((W, H), Image.LANCZOS)


def render_throttle(value, look=None, k=1.0, connected=True, flash=False, fade=1.0):
    """The throttle bar as a straight-alpha RGBA image: rounded panel, track, centre line, ticks, amber detent marks and the knob.
    `value` is -1..1; `flash` pops the knob wider for a moment (a home crossing); `connected` False greys it out. The static parts are
    cached; only the knob is drawn per call (about a tenth of the cost of drawing everything)."""
    look = dict(THROTTLE_LOOK, **(look or {}))
    W, H = throttle_size(look, k)
    vertical = look["orientation"] != "horizontal"
    dets = tuple(sorted(max(-1.0, min(1.0, float(p))) for p in (look.get("detents") or []) if isinstance(p, (int, float)) and not isinstance(p, bool) and p == p))
    base = _throttle_base("vertical" if vertical else "horizontal", W, H, round(k, 3), round(float(look["bg_opacity"]), 3),
                          round(float(look["line_opacity"]), 3), bool(connected), dets)
    v = max(-1.0, min(1.0, float(value))) if isinstance(value, (int, float)) and value == value else 0.0
    ss = 3
    length, thick = (H, W) if vertical else (W, H)
    margin = 10 * k
    half = (11 if flash else 4) * k
    pos = (v + 1.0) / 2.0 * length
    a0, a1 = int(pos - half) - 1, int(pos + half) + 2                    # the knob's span along the travel, in whole pixels
    lo = int(255 * max(0.0, min(1.0, float(look["line_opacity"]))) * (1.0 if connected else 0.45))
    knob = GREY if not connected else indicator_color(v, ACCENT, bool(look.get("centre_zero")))
    sw, sh = ((thick, a1 - a0) if vertical else (a1 - a0, thick))
    sprite = Image.new("RGBA", (sw * ss, sh * ss), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sprite)
    lw = max(1, int(k * ss))

    def to(along, cross):                                                # (along, cross) in 1x px -> sprite px
        al = (along - a0) * ss
        return (cross * ss, al) if vertical else (al, cross * ss)
    p0, p1 = to(pos - half, margin - 4 * k), to(pos + half, thick - margin + 4 * k)
    sd.rounded_rectangle((min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1])), radius=int(6 * k * ss),
                         fill=knob + (lo,), outline=PANEL + (lo,), width=lw)
    h0, h1 = to(pos - half + 2 * k, margin - 2 * k), to(pos - half + 2 * k, thick - margin + 2 * k)
    sd.line([h0, h1], fill=WHITE + (lo,), width=lw)
    sprite = sprite.resize((sw, sh), Image.LANCZOS)
    img = base.copy()
    img.alpha_composite(sprite, (0, a0) if vertical else (a0, 0)) if a0 >= 0 and a1 <= length else img.alpha_composite(
        sprite.crop((0, max(0, -a0), sw, sh - max(0, a1 - length))) if vertical else sprite.crop((max(0, -a0), 0, sw - max(0, a1 - length), sh)),
        (0, max(0, a0)) if vertical else (max(0, a0), 0))
    return fade_layer(img, fade) if fade < 1.0 else img


# ------------------------------------------------------------------ contracts drawer
# Visor look (owner, 2026-12-20): glass panel with a faint reflection and scanlines, curved corner brackets, one bordered card per contract
# with an accent edge and a segmented progress bar, captioned sections with a fading rule, and a handle that is a proper tab.
HANDLE_W, HANDLE_H, DRAWER_W, DRAWER_MAX_H = 28, 132, 352, 520
CARD_EDGE, CARD_FILL, TRACK = (34, 62, 86), (14, 30, 46), (26, 43, 58)


def _spaced(d, xy, s, kind, px, fill, gap):
    """Text with extra space between the letters (the visor's captions)."""
    x, y = xy
    f = _font(kind, px)
    for ch in s:
        d.text((x, y), ch, font=f, fill=fill + (255,), anchor="ls")
        x += f.getlength(ch) + gap


def _drawer_shape(w, h, k, hw, edge, accent, accent2):
    """The drawer's glass: a gradient panel with a faint diagonal reflection and scanlines, a tab for the handle, the outline in the secondary
    colour and curved corner brackets in the primary (like the pilot visor). Drawn at 3x and scaled down."""
    ss = 3
    r = int(12 * k * ss)
    big = (w * ss, h * ss)
    box = (1, 1, w * ss - 2, h * ss - 2)
    mask = Image.new("L", big, 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=r, fill=255)
    grad = Image.linear_gradient("L").resize(big)                                   # black at the top, white at the bottom
    top, bot = Image.new("RGBA", big, (17, 34, 50, 255)), Image.new("RGBA", big, PANEL + (255,))
    panel = Image.composite(bot, top, grad)
    glare = Image.new("RGBA", big, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glare)
    gd.polygon([(0, int(h * ss * .08)), (int(w * ss * .55), 0), (int(w * ss * .72), 0), (0, int(h * ss * .5))], fill=(190, 225, 255, 20))
    for y in range(0, h * ss, 3 * ss):                                              # scanlines
        gd.line([(0, y), (w * ss, y)], fill=(0, 0, 0, 34), width=ss)
    hx0 = (w - hw) * ss if edge == "right" else 0
    gd.rectangle((hx0, 0, hx0 + hw * ss, h * ss), fill=(150, 205, 240, 14))         # the tab is a touch lighter
    panel = Image.alpha_composite(panel, glare)
    panel.putalpha(mask)
    frame = Image.new("RGBA", big, (0, 0, 0, 0))
    fd = ImageDraw.Draw(frame)
    fd.rounded_rectangle(box, radius=r, outline=frame_color(accent, accent2) + (190,), width=max(1, int(k * ss * 1.1)))
    sx = hx0 if edge == "left" else hx0
    sx = (hx0 + hw * ss) if edge == "left" else hx0                                 # the line between the handle and the list
    fd.line([(sx, int(r * .9)), (sx, h * ss - int(r * .9))], fill=frame_color(accent, accent2) + (120,), width=max(1, int(k * ss)))
    lw, leg = max(2, int(k * ss * 1.8)), int(16 * k * ss)
    a = accent + (255,)
    x0, y0, x1, y1 = box
    for cx, cy, a0, dx, dy in ((x0, y0, 180, 1, 1), (x1, y0, 270, -1, 1), (x1, y1, 0, -1, -1), (x0, y1, 90, 1, -1)):
        ex, ey = cx + dx * 2 * r, cy + dy * 2 * r                                   # the corner circle's opposite corner
        fd.arc((min(cx, ex), min(cy, ey), max(cx, ex), max(cy, ey)), a0, a0 + 90, fill=a, width=lw)
        fd.line([(cx, cy + dy * r), (cx, cy + dy * (r + leg))], fill=a, width=lw)
        fd.line([(cx + dx * r, cy), (cx + dx * (r + leg), cy)], fill=a, width=lw)
    return panel.resize((w, h), Image.LANCZOS), frame.resize((w, h), Image.LANCZOS)


_card_cache = {}


def _card_layers(w, h, rects, k, accent):
    """Fills (panel layer) and borders with the accent edge (frame layer) for the contract cards, drawn at 3x. Cached: the rectangles
    only change when the contracts do."""
    key = (w, h, tuple(rects), round(k, 3), accent)
    hit = _card_cache.get(key)
    if hit is None:
        if len(_card_cache) > 12:
            _card_cache.clear()
        ss = 3
        fill, line = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0)), Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        fd, ld = ImageDraw.Draw(fill), ImageDraw.Draw(line)
        r = int(7 * k * ss)
        for (x0, y0, x1, y1) in rects:
            b = (x0 * ss, y0 * ss, x1 * ss - 1, y1 * ss - 1)
            fd.rounded_rectangle(b, radius=r, fill=CARD_FILL + (200,))
            ld.rounded_rectangle(b, radius=r, outline=CARD_EDGE + (255,), width=max(1, int(k * ss)))
            ld.rounded_rectangle((b[0], b[1], b[0] + int(5 * k * ss), b[3]), radius=r, fill=accent + (255,))        # the accent edge ...
            fd.rectangle((b[0] + int(3 * k * ss), b[1] + 1, b[0] + int(8 * k * ss), b[3] - 1), fill=CARD_FILL + (200,))   # ... only 3 px of it shows
            ld.rectangle((b[0] + int(3 * k * ss), b[1] + 1, b[0] + int(5 * k * ss), b[3] - 1), fill=(0, 0, 0, 0))
        hit = _card_cache[key] = (fill.resize((w, h), Image.LANCZOS), line.resize((w, h), Image.LANCZOS))
    return hit


def _drawer_plan(items, k, chw, acc, loc, srv, live, drop):
    """Lay the drawer out once, for measuring and drawing alike: returns (ops, height, card rectangles). All numbers are device pixels."""
    u = lambda v: int(round(v * k))                                      # noqa: E731
    ops, cards = [], []
    px, iw = u(PAD), chw - u(2 * PAD)
    F = lambda kind, p: _font(kind, u(p))                                # noqa: E731

    def T(layer, x, y, s, kind, p, fill, anchor="ls", gap=0):
        ops.append(("text", layer, x, y, s, kind, p, fill, anchor, gap))

    def caption(y, s, color=None):                                       # CAPTION with a rule fading out to the right
        T("labels", px, y + u(9), s, "semi", 10, color or acc, "ls", u(1.6) if k else 1)
        ops.append(("rule", "frame", px + int(F("semi", 10).getlength(s) + u(1.6) * len(s)) + u(8), y + u(5), px + iw, CARD_EDGE))

    # footer first: its height decides how many cards fit
    foot, fy = [], 0
    if loc:
        fy += u(8)
        foot.append(("cap", fy, "LOCATION"))
        foot.append(("txt", fy + u(26), loc, "semi", 12, WHITE))
        fy += u(34)
    if srv:
        fy += u(8)
        foot.append(("cap", fy, "SERVER"))
        foot.append(("txt", fy + u(26), srv[0], "semi", 12, WHITE))
        foot.append(("dim", fy + u(42), srv[1], "ui", 11, DIM))
        fy += u(48)
        if live:
            foot.append(("txt", fy + u(9), live, "ui", 11, WHITE))
            fy += u(15)
        if drop:
            foot.append(("dot", fy + u(9), drop[0], "ui", 11, AMBER if drop[1] == "warn" else GREEN))
            fy += u(15)
    cap_h = u(DRAWER_MAX_H)
    y = u(16)
    T("values", px, y + u(10), "ACTIVE CONTRACTS", "semi", 11, WHITE, "ls", u(1.8))
    ops.append(("rule", "frame", px, y + u(18), px + iw, CARD_EDGE))
    y += u(30)
    if not items:
        cards.append((px, y, px + iw, y + u(36)))
        T("labels", px + u(16), y + u(23), "No active contracts", "ui", 13, DIM)
        y += u(46)
    shown, more = 0, 0
    for idx, c in enumerate(items[:12]):
        x0, inner = px, px + u(16)
        tw = iw - u(16 + 12)
        tl = _wrap(c["title"], F("semi", 13), tw, 2)
        obs = []
        for o in c["open"][:3]:
            obs += [(ln, j == 0) for j, ln in enumerate(_wrap(o, F("ui", 11), tw - u(14), 2))]
        hidden = max(0, len(c["open"]) - 3)
        h = u(12) + len(tl) * u(16) + (u(6) + len(obs) * u(15) if obs else 0) + (u(14) if hidden else 0) + (u(10) + u(4) + u(15) if c["total"] else 0) + u(8)
        if idx and y + h + u(8) + fy + u(30) > cap_h:
            more = len(items) - idx
            break
        cy = y + u(12)
        for ln in tl:
            cy += u(16)
            T("values", inner, cy - u(4), ln, "semi", 13, WHITE)
        cy += u(-4) if not obs else u(2)
        first = True
        for ln, head in obs:
            cy += u(15)
            T("values", inner + u(14), cy - u(3), ln, "ui", 11, _mix(acc, WHITE, .4))
            if head:
                ops.append(("marker", inner + u(4), cy - u(8), u(3), acc, first))
                first = False
        if hidden:
            cy += u(14)
            T("labels", inner + u(14), cy - u(3), "+%d more steps" % hidden, "ui", 10, DIM)
        if c["total"]:
            cy += u(10)
            ops.append(("bar", inner, cy, iw - u(16 + 12), u(4), c["done"], c["total"], acc))
            cy += u(4) + u(15)
            T("labels", inner, cy - u(3), "%d of %d done" % (c["done"], c["total"]), "ui", 10, DIM)
            if c.get("rep"):
                T("values", inner + iw - u(16 + 12), cy - u(3), str(c["rep"]), "semi", 10, acc, "rs")
        cards.append((x0, y, x0 + iw, y + h))
        y += h + u(8)
        shown += 1
    if more:
        T("labels", px, y + u(10), "+%d more in the dashboard" % more, "ui", 10, DIM)
        y += u(22)
    for kind, fy0, *a in foot:
        yy = y + fy0
        if kind == "cap":
            caption(yy, a[0])
        elif kind == "txt":
            T("values", px, yy, a[0], a[1], a[2], a[3])
        elif kind == "dim":
            T("labels", px, yy, a[0], a[1], a[2], a[3])
        elif kind == "dot":
            ops.append(("dot", px + u(3), yy - u(4), u(3), a[3]))
            T("values", px + u(12), yy, a[0], a[1], a[2], a[3])
    y += fy + u(14)
    return ops, min(y, cap_h), cards


def render_drawer(snap, cfg, k, openness=0.0, hover=False, fade=1.0, now=None):
    """The contracts drawer. Returns (image, handle_width): the image already holds the handle on the screen-edge side and
    is cropped to the current openness (0 = handle only, 1 = fully out)."""
    items = contracts(snap)
    acc, acc2 = accent_for(snap), accent2_for(snap)
    edge = cfg.get("drawer_edge", "right")
    u = lambda v: int(round(v * k))                                      # noqa: E731
    hw, chw = u(HANDLE_W), int(DRAWER_W * k)
    srv = server_lines(snap, now)
    drop = drop_line(snap) if srv else None
    loc, live = place_line(snap), (live_line(snap) if srv else "")
    ops, ch, cards = _drawer_plan(items, k, chw, acc, loc, srv, live, drop)
    H = max(u(HANDLE_H), ch)
    W = hw + chw

    def static_labels(img):                                              # the handle's caption, drawn rotated, and its chevron
        tl = int(_font("semi", u(10)).getlength("CONTRACTS")) + u(6) + u(1.5) * 9
        tag = Image.new("RGBA", (int(tl), hw), (0, 0, 0, 0))
        _spaced(ImageDraw.Draw(tag), (u(3), hw // 2 + u(4)), "CONTRACTS", "semi", u(10), DIM, u(1.5))
        rot = tag.rotate(90 if edge == "left" else -90, expand=True)
        img.paste(rot, ((W - hw) if edge == "right" else 0, u(40)), rot)
        d = ImageDraw.Draw(img)
        cx, cy, s = ((W - hw // 2) if edge == "right" else hw // 2), H - u(20), u(4)
        sgn = -1 if edge == "right" else 1                               # points toward where the list opens
        d.line([(cx - sgn * s // 2, cy - s), (cx + sgn * s // 2, cy), (cx - sgn * s // 2, cy + s)], fill=DIM + (255,), width=max(1, u(1.5)), joint="curve")
    st = _static("drawer2-" + edge, W, H, k, 0, static_labels, acc, acc2)
    cv = Canvas(W, H, {"panel": st["panel"], "frame": st["frame"], "labels": st["labels"].copy()})
    cv.im["values"] = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hx = (W - hw) if edge == "right" else 0
    cx = 0 if edge == "right" else hw
    if openness > 0.01 and cards:
        fl, ln = _card_layers(W, H, [(cx + a, b, cx + c, d) for a, b, c, d in cards], k, acc)
        cv.im["panel"] = Image.alpha_composite(cv.im["panel"], fl)
        cv.im["frame"] = Image.alpha_composite(cv.im["frame"], ln)
    lay = {n: ImageDraw.Draw(cv.im[n]) for n in ("panel", "frame", "labels", "values")}
    n = len(items)
    badge = acc if n else DIM
    pill = (hx + u(4), u(12), hx + hw - u(5), u(36))                     # the count sits in a pill
    lay["frame"].rounded_rectangle(pill, radius=u(7), outline=badge + (200,), width=max(1, u(1)))
    _text(lay["values"], (hx + hw // 2, u(24)), str(n), "num", u(12), badge, "mm")
    if hover:
        lay["values"].rectangle((hx + u(3), u(6), hx + hw - u(4), u(8)), fill=acc + (255,))
    if openness > 0.01:
        for op in ops:
            d = lay[op[1]] if op[0] in ("text", "rule") else lay["values"]
            if op[0] == "text":
                _, _, x, y, s, kind, p, fill, anchor, gap = op
                if gap:
                    _spaced(d, (cx + x, y), s, kind, u(p), fill, gap)
                else:
                    d.text((cx + x, y), s, font=_font(kind, u(p)), fill=fill + (255,), anchor=anchor)
            elif op[0] == "rule":
                _, _, x0, y, x1, col = op
                for x in range(x0, x1):
                    d.point((cx + x, y), fill=col + (int(230 * (1 - (x - x0) / max(1, x1 - x0))),))
            elif op[0] == "marker":
                _, x, y, r, col, cur = op
                d.ellipse((cx + x - r, y + 0 - r + r, cx + x + r, y + r + r), outline=col + (255,), width=max(1, u(1)), fill=(col + (255,)) if cur else None)
            elif op[0] == "bar":
                _, x, y, w, hh, done, total, col = op
                gap = u(3) if total <= 10 else 0
                seg = (w - gap * (total - 1)) / float(total)
                for i in range(total):
                    sx = x + i * (seg + gap)
                    d.rectangle((cx + int(sx), y, cx + int(sx + seg) - (0 if gap else 0), y + hh), fill=(col if i < done else TRACK) + (255,))
            elif op[0] == "dot":
                _, x, y, r, col = op
                d.ellipse((cx + x - r, y - r, cx + x + r, y + r), fill=col + (255,))
    full = cv.compose(cfg.get("layers", {}), 1.0 if hover else fade)
    cur_w = hw + int((W - hw) * max(0.0, min(1.0, openness)))
    box = (W - cur_w, 0, W, H) if edge == "right" else (0, 0, cur_w, H)
    return full.crop(box), hw

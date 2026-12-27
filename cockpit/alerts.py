"""The alert engine (docs/ALERTS_CONTRACT.md): what every alert is, its settings, and the one place that decides what each says now.
The page and the overlay windows only show its states. No Win32 and no drawing here; it reads nothing but the telemetry snapshot.

`ENGINE.evaluate(snap, all_settings, labels)` -> {id: state} for every id of REGISTRY. It may be called many times a second from several
threads: the same frame twice changes nothing. A missing telemetry field means 0 where the game sends it as part of a live block
(proto3 leaves zeros out); where the game may not send a value at all (hull, balance outside a live frame) it means no value.
"""
import copy
import math
import re
import threading
import time

from . import altitude, deaths, facts, gamelog, place
from .errors import Refused
from .state import follow

SOUNDS = ("none", "soft", "chirp", "triple", "low", "high")
EVENT_SECONDS = 6.0                         # how long a transient event (arrived, left armistice, money, playtime) stays at level 1
KITCHECK_SECONDS = 15.0                     # the kit check stays longer: it is something to read and act on
FALL_SECONDS, HIT_SECONDS = 5.0, 6.0        # damage: the window a fall is measured over, and how long it holds after the last one
TRACE_SECONDS, RUN_GAP = 20.0, 5.0          # death recap: the health kept, and the pause that ends a run of hits
RECAP_AFTER, RECAP_MAX = 60.0, 180.0        # it stays this long after the respawn, and never longer than this after the death
GONE_GRACE = 3.0                            # a death event may follow the frame that lost the health gauge by this much
SPAWN_SETTLE, SPAWN_WAIT = 3.0, 120.0       # kit check after a respawn: the loadout arrives item by item; give up after the wait
CRIME_RECENT = 30.0                         # a crime line older than this is history (log read again), not news
FIGHT_QUIET, FIGHT_MIN = 30.0, 10.0         # ship fight: over after this long without a sign of it; a debrief only for one that lasted this long
FIGHT_DROP = 0.0199                         # a fall of 2 points of hull or a shield face (within FALL_SECONDS) is a sign of a fight
TARGET_SECONDS, LOST_SECONDS = 8.0, 15.0    # target down, ship lost
SHIPCHECK_SECONDS, DEBRIEF_SECONDS = 15.0, 60.0
HAUL_SECONDS, REFINERY_SECONDS = 20.0, 20.0
HAUL_AWAY = 120.0                           # this long away from a destination and coming back is a new arrival
# systems, planets and moons: the game's location may end at one, and being at "Hurston" is not being at a destination on it
_BODIES = re.compile(r"(?:(?:stanton|pyro|nyx)(?: (?:[ivx]+|\d))?(?: system)?|hurston|crusader|arccorp|microtech|arial|aberdeen|magda|ita|cellin|"
                     r"daymar|yela|lyria|wala|calliope|clio|euterpe|monox|bloom|terminus|ignis|vatra|adir|fairo|fuego|vuur|delamar)", re.I)
_ON_BODY = re.compile(r"\s+(?:on|above|near|at|in)\s+(?:%s)$" % _BODIES.pattern, re.I)
_HOSTILES = re.compile(r"hostile|eliminat", re.I)
OPACITY_RANGE = altitude.OPACITY_RANGE
MAX_SHIPS = 100
_SHIP_KEY = re.compile(r"^[A-Za-z0-9_]{1,80}$")


# The HUD Manager's groups and what is in each: every id of REGISTRY once. A group is also a breaker (settings key "breakers").
CATS = (("flight", "Flight", ("altitude", "gearup", "fuel", "gload", "quantum", "rrr")),
        ("combat", "Ship combat", ("threat", "shields", "countermeasures", "target", "shipcheck", "debrief")),
        ("foot", "On foot", ("oxygen", "health", "food", "water", "surroundings", "damage", "injury", "drugs", "kit", "kitcheck", "armor", "combat", "recap")),
        ("industry", "Industry", ("haul", "refinery", "money")),
        ("general", "General", ("link", "zones", "contract", "playtime", "trespass")))
CAT_OF = {i: cat for cat, _, ids in CATS for i in ids}
# the pieces of the HUD that are not alerts (their own switches are in window.json): the setting, and its group
PARTS = {"enabled": "general", "clock": "general", "place": "general", "drawer": "general", "combat_line": "foot", "ship_combat_line": "combat",
         "throttle": "flight"}
GROUP_IDS = ("g1", "g2", "g3")              # the player's own hotkey groups: any HUDs, hidden and shown together by a key (names and members: settings key "hud_groups")
CARDS = ("contract", "kit")                 # they never alert: their overlay is all there is
# alerts about a value that is there all the time: their overlay can stay up ("always"), or come only with the alert
LIVE = ("altitude", "gearup", "fuel", "shields", "countermeasures", "threat", "oxygen", "health", "food", "water", "surroundings", "gload", "link",
        "money", "playtime", "armor")
_STOOD = tuple(i for i in LIVE if i not in ("threat", "money"))       # up to 0.7.10 the overlay of these was always up


def _p(key, label, unit, lo, hi, step, default):
    return {"key": key, "label": label, "unit": unit, "min": lo, "max": hi, "step": step, "default": default}


def _pct(key, label, default):
    return _p(key, label, "%", 0, 100, 1, default)


def _d(ident, title, group, note, params=(), on=True, hud=False, sound="soft"):
    return {"id": ident, "title": title, "group": group, "note": note, "params": list(params),
            "live": ident in LIVE, "defaults": {"power": on and ident not in CARDS, "on": True, "hud": hud, "overlay": ident in CARDS, "always": False,
                                                "opacity": 100, "sound": sound}}


def _vital(ident, title):
    return _d(ident, title, "suit", "Warns when the suit's %s gauge runs low." % ident,
              [_pct("warn", "Warning below", 35), _pct("critical", "Critical below", 15)], hud=True, sound="triple")


REGISTRY = [
    _d("altitude", "Altitude warning", "ship", "Warns when the ground comes close (radar altitude) with the gear up.",
       [_p("warn", "Warning below", "m", altitude.RANGE[0], altitude.RANGE[1], 10, 150),
        _p("emergency", "Emergency below", "m", altitude.RANGE[0], altitude.RANGE[1], 10, 50)], sound="triple"),
    _d("gearup", "Gear up", "ship", "Warns when you come down low and slow with the landing gear still up.",
       [_p("height", "Below radar altitude", "m", 20, 1000, 10, 100), _p("speed", "Below speed", "m/s", 10, 1000, 10, 120)], sound="chirp"),
    _d("fuel", "Hydrogen fuel", "ship", "Warns when hydrogen fuel runs low.",
       [_pct("warn", "Warning below", 25), _pct("critical", "Critical below", 10)]),
    _d("shields", "Shields and hull", "ship", "Warns when a shield face or the hull is weak.",
       [_pct("shield_warn", "Shield warning below", 30), _pct("shield_crit", "Shield critical below", 15),
        _pct("hull_warn", "Hull warning below", 50), _pct("hull_crit", "Hull critical below", 25)], sound="low"),
    _d("countermeasures", "Countermeasures", "ship", "Warns when decoys or noise run low.",
       [_p("decoys", "Decoys below", "", 0, 200, 1, 6), _p("noise", "Noise below", "", 0, 200, 1, 4)]),
    _d("threat", "Missile and hit", "ship", "The ship's missile and hit warning lamps.", hud=True, sound="high"),
    _vital("oxygen", "Oxygen"), _vital("health", "Health"), _vital("food", "Food"), _vital("water", "Water"),
    _d("surroundings", "Surroundings", "suit", "Warns about radiation or extreme temperature around you.",
       [_p("radiation", "Radiation above", "", 0, 1000, 0.01, 0.0), _p("temp_low", "Temperature below", "\u00b0C", -270, 100, 5, -40),
        _p("temp_high", "Temperature above", "\u00b0C", -50, 1000, 5, 60)], on=False, sound="low"),
    _d("gload", "G-load", "ship", "Warns when the G-load passes your limit.", [_p("limit", "Limit", "G", 1, 20, 0.5, 6.0)], on=False),
    _d("link", "Connection", "info", "Warns about high ping, packet loss or a slow server (needs the game's Debug Info).",
       [_p("ping", "Ping above", "ms", 10, 2000, 10, 250), _p("loss", "Packet loss above", "%", 0, 100, 1, 5),
        _p("fps", "Server fps below", "fps", 1, 60, 1, 10)]),
    _d("quantum", "Quantum travel", "ship", "Shows quantum travel progress and says when you arrive.", on=False),
    _d("zones", "Zones", "info", "Says when you leave armistice or monitored space, or your CrimeStat rises.", on=False),
    _d("contract", "Tracked contract", "info", "Shows the tracked contract's objective.", on=False, sound="none"),
    _d("money", "aUEC", "info", "Says when your balance changes by a large amount.",
       [_p("minimum", "At least", "aUEC", 1, 1000000000, 100, 1000)], on=False),
    _d("playtime", "Play time", "info", "Time connected this session, with a reminder now and then.",
       [_p("minutes", "Remind every", "min", 5, 600, 5, 60)], on=False),
    _d("rrr", "RRR reminder", "ship", "After you land at a pad in an armistice zone, reminds you to repair, rearm and refuel.", hud=True, sound="chirp"),
    _d("damage", "Taking damage", "suit", "Warns when your health is falling fast.",
       [_p("drop", "Health lost in 5 s", "%", 1, 100, 1, 8), _pct("critical", "Critical below health", 35)], hud=True, sound="high"),
    _d("injury", "Injuries", "suit", "Lists your injuries until they are healed.", hud=True, sound="chirp"),
    _d("kit", "Combat kit", "suit", "Shows the weapons and supplies you carry (needs a spawn seen in the game log).", sound="none"),
    _d("kitcheck", "Kit check", "suit", "When you leave an armistice zone, says if you are short of med pens or magazines.",
       [_p("medpens", "Med pens below", "", 0, 20, 1, 2), _p("mags", "Spare magazines below", "", 0, 20, 1, 3)], hud=True, sound="chirp"),
    _d("trespass", "Restricted area", "info", "Warns in a restricted area or on private property, and when you commit a crime.", hud=True, sound="low"),
    _d("armor", "Armor and weather", "suit", "Warns when it is too hot or too cold outside for your armor.",
       [_p("margin", "Margin past the range", "\u00b0C", 0, 100, 1, 0)], hud=True),
    _d("combat", "Combat contract", "info", "Shows the objective of a tracked combat contract while you are on foot.", hud=True, sound="none"),
    _d("recap", "Death recap", "suit", "After a death or a knock-down, says how fast it went and how many hits it took.", sound="none"),
    _d("drugs", "Drug level", "suit", "Warns when another med pen may overdose you.", hud=True, sound="chirp"),
    _d("target", "Target down", "ship", "Says when you destroy or disable a ship, or lose yours (from the game log).", hud=True, sound="chirp"),
    _d("shipcheck", "Ship check", "ship", "When you leave an armistice zone in your ship, says what is low or switched off.",
       [_p("decoys", "Decoys below", "", 0, 200, 1, 10), _p("noise", "Noise below", "", 0, 200, 1, 4),
        _pct("hull", "Hull below", 90), _pct("fuel", "Fuel below", 40)], hud=True, sound="chirp"),
    _d("debrief", "Fight debrief", "ship", "After a ship fight, says how long it took and what it cost.", sound="none"),
    _d("haul", "Hauling drop-off", "ship", "Says when you arrive where you still have cargo to deliver (from the game log).", hud=True, sound="chirp"),
    _d("refinery", "Refinery order ready", "info", "Says when a refinery order is complete or one of your refinery timers runs out.", hud=True, sound="chirp"),
]
DEFS = {d["id"]: d for d in REGISTRY}
_CFG = {d["id"]: ("power", "on", "hud", "overlay", "always", "opacity", "sound") + tuple(p["key"] for p in d["params"]) for d in REGISTRY}      # sent with every state; the page colors by the limits
# (low, high): the first value may never be above the second
_ORDER = {"altitude": (("emergency", "warn"),), "fuel": (("critical", "warn"),), "oxygen": (("critical", "warn"),),
          "health": (("critical", "warn"),), "food": (("critical", "warn"),), "water": (("critical", "warn"),),
          "shields": (("shield_crit", "shield_warn"), ("hull_crit", "hull_warn")), "surroundings": (("temp_low", "temp_high"),)}


# ------------------------------------------------------------------ settings
def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v


def _value(param, v):
    if not _number(v):
        v = param["default"]
    v = min(param["max"], max(param["min"], v))
    return int(round(v)) if isinstance(param["step"], int) else round(float(v), 3)


def _ordered(ident, cfg):
    for low, high in _ORDER.get(ident, ()):
        if low in cfg and high in cfg:
            cfg[low] = min(cfg[low], cfg[high])
    return cfg


def _with_power(ident, raw):
    """Settings from before the switch (0.7.10 and older) in today's shape, doing what they did. One that showed nothing is switched off, with
    what it is for ticked inside, so that switching it on does something."""
    if isinstance(raw.get("power"), bool):
        return raw
    flag = lambda k, default: raw[k] if isinstance(raw.get(k), bool) else default       # noqa: E731
    alert, overlay = ident not in CARDS and flag("on", DEFS[ident]["defaults"]["power"]), flag("overlay", False)
    if not (alert or overlay):
        return dict(raw, power=False, on=True, overlay=ident in CARDS, always=False)
    return dict(raw, power=True, on=alert or ident in CARDS, overlay=overlay, always=flag("always", overlay and ident in _STOOD))


def breakers(all_settings):
    """The main switches: {"all": bool, one per group and one per hotkey group}. Missing means on."""
    raw = all_settings.get("breakers") if isinstance(all_settings, dict) else None
    raw = raw if isinstance(raw, dict) else {}
    return {k: raw.get(k) is not False for k in ("all",) + tuple(c[0] for c in CATS) + GROUP_IDS}


def hud_groups(all_settings):
    """The three hotkey groups: {"g1": {"name", "ids"}, ...}. An id is one of REGISTRY or of PARTS; anything else is dropped."""
    raw = all_settings.get("hud_groups") if isinstance(all_settings, dict) else None
    out = {}
    for n, gid in enumerate(GROUP_IDS, 1):
        one = raw.get(gid) if isinstance(raw, dict) else None
        one = one if isinstance(one, dict) else {}
        name, ids = one.get("name"), one.get("ids")
        out[gid] = {"name": (name.strip() if isinstance(name, str) else "") or "Group %d" % n,
                    "ids": [i for i in ids if isinstance(i, str) and (i in CAT_OF or i in PARTS)] if isinstance(ids, list) else []}
    return out


def group_cut(all_settings):
    """What the hotkey groups hide now. A HUD in more than one group shows while any of them is on."""
    b, on, off = breakers(all_settings), set(), set()
    for gid, g in hud_groups(all_settings).items():
        (on if b[gid] else off).update(g["ids"])
    return off - on


def flip_group(all_settings, gid):
    """What to save when a group's hotkey is pressed: the main switches with that one turned over."""
    raw = all_settings.get("breakers")
    return {"breakers": dict(raw if isinstance(raw, dict) else {}, **{gid: not breakers(all_settings)[gid]})}


def cut_config(hud_cfg, all_settings):
    """The HUD's settings with everything off that a main switch cuts. Only for what is drawn and played: never save it."""
    b = breakers(all_settings)
    if all(b.values()):
        return hud_cfg
    hidden = group_cut(all_settings)
    out = dict(hud_cfg)
    for key, cat in PARTS.items():
        if (key in hidden or not (b["all"] and b[cat])) and key in out:
            out[key] = dict(out[key], enabled=False) if key == "throttle" else False
    return out


def clean(ident, raw):
    """One alert's saved or posted settings made safe: unknown keys dropped, numbers clamped, per-ship values only for ship alerts.
    "power" is the HUD's own switch (off: nothing shows or sounds), "on" the alerts, "always" an overlay that stays up between alerts."""
    d = DEFS[ident]
    raw = _with_power(ident, raw if isinstance(raw, dict) else {})
    out = {k: raw[k] if isinstance(raw.get(k), bool) else d["defaults"][k] for k in ("power", "on", "hud", "overlay", "always")}
    out["always"] = out["always"] and d["live"]
    v = raw.get("opacity")
    out["opacity"] = int(round(min(OPACITY_RANGE[1], max(OPACITY_RANGE[0], v)))) if _number(v) else d["defaults"]["opacity"]
    out["sound"] = raw["sound"] if raw.get("sound") in SOUNDS else d["defaults"]["sound"]
    for p in d["params"]:
        out[p["key"]] = _value(p, raw.get(p["key"]))
    _ordered(ident, out)
    ships = {}
    if d["group"] == "ship" and d["params"] and isinstance(raw.get("ships"), dict):
        for cls, vals in raw["ships"].items():
            if len(ships) >= MAX_SHIPS or not (isinstance(cls, str) and _SHIP_KEY.match(cls) and isinstance(vals, dict)):
                continue
            own = {p["key"]: _value(p, vals[p["key"]]) for p in d["params"] if _number(vals.get(p["key"]))}
            if own:
                ships[cls] = _ordered(ident, own)
    out["ships"] = ships
    return out


def _stored(all_settings, ident):
    s = all_settings if isinstance(all_settings, dict) else {}
    if ident == "altitude":                                   # keeps its own key from before the engine
        raw = s.get("altitude")
    else:
        a = s.get("alerts")
        raw = a.get(ident) if isinstance(a, dict) else None
    return raw if isinstance(raw, dict) else {}


def settings_for(all_settings, ident, ship_class=""):
    """The cleaned settings of one alert; with a ship class, that ship's own values replace the common ones."""
    out = clean(ident, _stored(all_settings, ident))
    own = out["ships"].get(ship_class) if ship_class else None
    if own:
        out.update(own)
        _ordered(ident, out)
    return out


def _check_kinds(ident, cfg, stored):
    """Refuse a posted alert with a value of the wrong kind (None means the default). The page posts all it holds, so an odd value that was already in
    the file is no reason to refuse a change to something else. Numbers out of range are not wrong, `clean` puts them right."""
    def number(v):
        return _number(v) and math.isfinite(v)
    d = DEFS[ident]
    kinds = dict({k: lambda v: isinstance(v, bool) for k in ("power", "on", "hud", "overlay", "always")}, opacity=number, sound=lambda v: isinstance(v, str),
                 ships=lambda v: isinstance(v, dict) and all(isinstance(one, dict) and all(x is None or number(x) for x in one.values()) for one in v.values()))
    kinds.update({p["key"]: number for p in d["params"]})
    for k, ok in kinds.items():
        if cfg.get(k) is not None and not ok(cfg[k]) and not (k in stored and stored[k] == cfg[k]):
            raise Refused("wrong kind of value in the settings of an alert")


def apply_post(stored, changes, local):
    """What POST /api/settings should write for the "alerts" and "altitude" keys. A posted alert is merged over the stored one (its "ships"
    is replaced as a whole when posted). A device on the network (local False) deletes nothing (it may set hud, overlay and opacity: owner, 2026-12-23)."""
    out = dict(changes)

    def merged(ident, cfg):
        return clean(ident, dict(_stored(stored, ident), **(cfg or {})))

    def altitude_entry(cfg):
        new = merged("altitude", cfg)
        keep = dict(_stored(stored, "altitude"), **cfg)
        for k in ("sound", "ships"):                           # only kept once set, so the old shape stays as it was
            if k not in keep:
                del new[k]
        return new

    for key in ("alerts", "altitude"):
        if key not in out:
            continue
        v = out[key]
        if v is None:
            if not local:
                del out[key]
            continue
        if not isinstance(v, dict):
            raise Refused("%s must be an object" % key)
    if isinstance(out.get("altitude"), dict):
        _check_kinds("altitude", out["altitude"], _stored(stored, "altitude"))
        out["altitude"] = altitude_entry(out["altitude"])
    posted = out.get("alerts")
    if isinstance(posted, dict):
        have = stored.get("alerts")
        new = dict(have) if isinstance(have, dict) else {}
        for ident, cfg in posted.items():
            if not (cfg is None or isinstance(cfg, dict)):
                raise Refused("the settings of an alert must be an object")
            if ident not in DEFS:
                continue
            _check_kinds(ident, cfg or {}, _stored(stored, ident))
            if ident == "altitude":
                if cfg is not None:
                    out["altitude"] = altitude_entry(cfg)
            elif cfg is None:
                if local:
                    new.pop(ident, None)
            else:
                new[ident] = merged(ident, cfg)
        out["alerts"] = new
    return out


# ------------------------------------------------------------------ data
def ship_class(fields):
    """The class of the ship you are in ('AEGS_Gladius'), or ''."""
    f = fields or {}
    name = f.get("3.2.2") or f.get("3.2.1")
    return gamelog.ship_class(name) or "" if isinstance(name, str) else ""


def _num(f, path, default=None):
    v = f.get(path)
    return v if _number(v) else default


def _pc(x):
    return "%d%%" % round(x * 100)


def _clamp01(x):
    return max(0.0, min(1.0, float(x)))


def _state(level=0, text="", word="", value="--", sub="", frac=None, bars=None, ring=False, big=False, show=False):
    return {"level": level, "text": text if level else "", "word": word if level else "", "value": value, "sub": sub, "frac": frac,
            "bars": bars, "ring": ring, "big": big, "show": show}


def _rate(bits):
    if bits is None:
        return "--"
    return "%.2f Mbit/s" % (bits / 1e6) if bits >= 1e6 else "%.1f kbit/s" % (bits / 1e3)


def _below(x, warn, crit):
    return 2 if x < crit else 1 if x < warn else 0


def _dict(v):
    return v if isinstance(v, dict) else {}


def _plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def _weapons(kit):
    w = kit.get("weapons")
    return [x for x in w if isinstance(x, dict) and x.get("name")] if isinstance(w, list) else []


def _kit_short(kit, c):
    """What the kit is short of, as words: ["1 med pen", "2 magazines"]. Magazines are the primary weapon's; an unknown count is not short."""
    out = []
    pens = _num(kit, "medpens")
    if pens is not None and pens < c["medpens"]:
        out.append(_plural(pens, "med pen"))
    weapons = _weapons(kit)
    spare = _num(weapons[0], "spare") if weapons else None
    if spare is not None and spare < c["mags"]:
        out.append(_plural(spare, "magazine"))
    return out


def _missing(fps):
    """What is missing against the saved loadout ([] = complete), or None without a saved loadout or a known kit."""
    got = fps.get("missing")
    if not _dict(fps.get("standard")) or not isinstance(got, list):
        return None
    return [m for m in got if isinstance(m, dict) and m.get("what")]


def _missing_rows(missing):
    return [[str(m["what"]), "%d/%d" % (_num(m, "have", 0), _num(m, "want", 0)), True] for m in missing]


def _missing_words(missing):
    """"3 Med pens, P4-AR magazines x2": at most three items, then +N."""
    out = []
    for m in missing[:3]:
        what, n = str(m["what"]), int(_num(m, "want", 0) - _num(m, "have", 0))
        if what in ("Med pens", "Grenades", "Oxy pens"):
            out.append("%d %s" % (n, what[:-1] if n == 1 else what))
        else:
            out.append("%s x%d" % (what, n) if what.endswith(" magazines") else what)
    return ", ".join(out) + (" +%d" % (len(missing) - 3) if len(missing) > 3 else "")


def _kit_rows(kit, c):
    """[label, reading, is it short] for the kit card: at most eight rows. c None: nothing is marked (the saved loadout decides)."""
    weapons = _weapons(kit)[:3]
    rows = []
    for w in weapons:
        spare = _num(w, "spare")
        rows.append([str(w["name"]), _plural(spare, "mag") if spare is not None else "--", c is not None and spare is not None and spare < c["mags"]])
    if weapons:
        first = weapons[0]
        fire = first.get("fire")
        if isinstance(fire, list) and fire:
            rows.append(["Fire", ", ".join(str(x) for x in fire), False])
        rate, mag = _num(first, "rpm"), _num(first, "mag")
        got = (["%d rpm" % rate] if rate else []) + (["%d rounds" % mag] if mag else [])
        if got:
            rows.append(["Rate, magazine", " \u00b7 ".join(got), False])
    for key, label in (("medpens", "Med pens"), ("grenades", "Grenades"), ("oxypens", "Oxy pens")):
        n = _num(kit, key)
        rows.append([label, "%d" % n if n is not None else "--", c is not None and key == "medpens" and n is not None and n < c["medpens"]])
    return rows


def _faces(f):
    """The shield faces that are sent (front, back, left, right), or the one value of a ship with a single shield."""
    faces = [_num(f, "3.2.10.2[%d]" % i) for i in range(4)]
    return [x for x in faces if x is not None] or [x for x in [_num(f, "3.2.10.2")] if x is not None]


def _fell(seen, v, now):
    """Adds a reading to [[last seen, value]]; returns the highest recent value when `v` is FIGHT_DROP or more under it, else None."""
    while len(seen) > 1 and now - seen[0][0] > FALL_SECONDS:
        seen.pop(0)
    top = max((x for _, x in seen), default=v)
    if seen and seen[-1][1] == v:
        seen[-1][0] = now
    else:
        seen.append([now, v])
    if top - v < FIGHT_DROP:
        return None
    seen[:] = [[now, v]]                                                    # this fall is counted
    return top


def _countermeasures(f):
    got = {}
    for path, v in f.items():
        m = re.match(r"^4\.5(\[\d+\])?\.([12])$", path)
        if m:
            got.setdefault(m.group(1) or "", {})[m.group(2)] = v
    out = {}
    for item in got.values():
        kind = {1: "decoys", 2: "noise"}.get(item.get("1"))
        if kind:
            amount = item.get("2", 0)
            out[kind] = out.get(kind, 0) + (int(amount) if _number(amount) else 0)
    return out


def _place_part(name):
    """'port tressler' of 'Port Tressler above microTech'."""
    return _ON_BODY.sub("", str(name).strip()).lower()


def at_destination(location, dest):
    """Is the location name `location` the hauling destination `dest`? Loosely: either contains the other's place part, as whole words.
    Never for a bare system, planet or moon."""
    a, b = _place_part(location), _place_part(dest)
    if any(len(x) < 3 or _BODIES.fullmatch(x) for x in (a, b)):
        return False
    inside = lambda part, whole: re.search(r"(?<!\w)%s(?!\w)" % re.escape(part), str(whole).lower())    # noqa: E731
    return bool(inside(a, dest) or inside(b, location))


class Engine:
    def __init__(self):
        self.lock = threading.Lock()
        self.seqs = {d["id"]: 0 for d in REGISTRY}
        self.levels = {d["id"]: 0 for d in REGISTRY}
        self.last = None
        self.last_frame = None
        self.cleaned = None                   # (ship, the raw settings, the cleaned ones): see _settings
        self.here = {}                            # hauling destination -> when you were last there; kept over a reconnect
        self.haul_dest = ""                       # the destination the hauling alert is about
        self.started = None                       # first evaluation: a refinery timer that ran out before it is old news
        self.refinery_seq = None                  # game.industry.refinery.completed_seq last seen
        self.refinery_told = set()                # (order id, due) already announced, or already done before it was due
        self._reset()

    def _reset(self):
        """Forget everything that only holds while connected."""
        kept = getattr(self, "events", {}).get("refinery")          # a refinery timer runs out whether or not the game is connected
        self.events = {"refinery": kept} if kept else {}            # id -> (start time, state fields)
        self.muted = set()                        # ids whose alarm the player silenced; shared, so the PC and a tablet fall quiet together
        self.rrr = None                           # facts.RrrReminder, made on the first frame
        self.gear_arm = altitude.Arming()
        self.alt_steady = altitude.Steady()
        self.peak, self.peak_ship = 0.0, None
        self.was_travelling = False
        self.hurt = set()                     # (part, tier) seen injured, so a new or worse injury sounds again
        self.too_temp = ""                    # the armor temperature warning now up
        self.shields_up = False               # shields are still charging after boarding until they have once been above the warning
        self.armistice = self.monitored = self.crime = self.money = None
        self.since, self.reminded, self.interval = None, 0, None
        self.health = []                      # [[last seen, health %]] of the last few seconds, oldest first
        self.hit = None                       # (holds until, level) after a fall
        self.crime_line = None                # seq of the last crime line seen
        self.spawn_seq = None                 # game.fps.spawn_seq last seen
        self.spawn_check = None               # after a respawn: [when, the missing list, since when it is unchanged]
        self.kit_stats = []                   # the rows of the kit check now up
        self.last_ev = None                   # newest game event seen; None: nothing seen yet, so old ones are history
        self.trace = []                       # [[when, health %]] at each change, the last TRACE_SECONDS
        self.gone_since = None                # since when the health gauge is not sent
        self.recap = None                     # the frozen death recap
        self.spawned, self.deaths, self.place = None, 0, ""
        self.fight = None                     # the ship fight now on (or in its quiet time)
        self.fight_seq = self.fight_kills = None          # game.fight.last.seq and kills of the last frame
        self.seat_ship = None                 # the ship the histories below belong to
        self.hull_seen, self.face_seen = [], {}           # recent hull and shield face readings, to see a fall
        self.seat_decoys, self.seat_missile = None, False
        self.check_stats, self.debrief_stats = [], []

    def silence(self):
        """Quiet every alarm that is critical now. It sounds again the next time: after the warning has ended (altitude: all of it, so
        hovering around the emergency height stays quiet; the others: once no longer critical)."""
        with self.lock:
            now_critical = {i for i, lv in self.levels.items() if lv == 2}
            self.muted |= now_critical
            if self.last:                               # a new dict: a caller that kept the old one must see a change
                self.last = dict(self.last, **{i: dict(self.last[i], muted=True) for i in now_critical})

    def _settings(self, all_settings, cls):
        """The settings of every alert as they count now (cleaned, and cut by the switches), made again only when they or the ship changed: this runs for every frame."""
        s = all_settings if isinstance(all_settings, dict) else {}
        raw = (s.get("alerts"), s.get("altitude"), s.get("breakers"), s.get("hud_groups"))
        if self.cleaned is None or self.cleaned[0] != cls or self.cleaned[1] != raw:
            closed, hidden = breakers(s), group_cut(s)
            now = {d["id"]: settings_for(s, d["id"], cls) for d in REGISTRY}
            for ident, c in now.items():                        # switched off, here or by a main switch: no alert, HUD line, overlay or sound
                if not (c["power"] and closed["all"] and closed[CAT_OF[ident]] and ident not in hidden):
                    c.update(power=False, on=False, hud=False, overlay=False)
            self.cleaned = (cls, copy.deepcopy(raw), now)
        return self.cleaned[2]

    def evaluate(self, snap, all_settings, labels=None, now=None):
        snap = snap or {}
        with self.lock:
            now = time.time() if now is None else now
            frame = snap.get("seq")
            if self.last is not None and isinstance(frame, int) and self.last_frame is not None and 0 < self.last_frame - frame <= 30:
                return self.last                  # another thread has already seen a newer frame
            self.last_frame = frame
            self.last = self._evaluate(snap, all_settings, labels, now)
            return self.last

    def _event(self, ident, now, **fields):
        self.events[ident] = (now, fields)
        self.seqs[ident] += 1

    def _transient(self, ident, now, seconds=EVENT_SECONDS):
        e = self.events.get(ident)
        if e and now - e[0] < seconds:
            return e[1]
        return None

    def _ship_fight(self, f, game, ship, qt, decoys, event, now):
        """Target down, ship lost and the fight they belong to. A fight: seated in a ship and, in the last FIGHT_QUIET seconds, a hit
        or missile lamp, a fall of hull or a shield face, or a new game.fight event. Returns True while one is on in this ship."""
        fight = game if isinstance(game, dict) else None
        kills = _num(fight or {}, "kills", 0)
        kills_before = kills if self.fight_kills is None else self.fight_kills
        new = None
        if fight is not None:
            last = _dict(fight.get("last"))
            seq = _num(last, "seq", 0)
            if self.fight_seq is not None and seq > self.fight_seq:
                new = last
            self.fight_seq, self.fight_kills = seq, kills
        kind = new.get("kind") if new else None
        if kind == "loss":
            by, reason, what = (str(new.get(k) or "") for k in ("by", "reason", "ship"))
            text = "SHIP LOST to %s" % by if by else "SHIP LOST: %s" % reason if reason else "SHIP LOST"
            event("target", level=2, word="SHIP LOST", text=text, value=what or "SHIP", sub=by or reason)
        elif kind in ("kill", "disabled"):
            word = "TARGET DOWN" if kind == "kill" else "TARGET DISABLED"
            what = str(new.get("ship") or "Ship")
            count = _num(fight, "kills" if kind == "kill" else "disabled", 0)
            event("target", level=1, word=word, text="%s: %s (%d)" % (word, what, count), value=what, sub="NPC" if new.get("npc") else "PLAYER")

        name = (f.get("3.2.2") or f.get("3.2.1")) if ship else None
        if self.fight and (now - self.fight["last"] >= FIGHT_QUIET or (name and name != self.fight["ship"])):
            self._fight_over(kills_before, False, event)
        if name != self.seat_ship:                                   # another ship, or none: nothing to compare with
            self.seat_ship, self.hull_seen, self.face_seen = name, [], {}
            self.seat_decoys, self.seat_missile = None, False

        signal, missile, hull, hull_top, faces, shields = new is not None and bool(name), False, None, None, [], False
        if name:
            lamp = lambda p: isinstance(f.get(p, 0), int) and f.get(p, 0) >= 3      # noqa: E731
            missile = lamp("3.2.7.10")
            signal = signal or missile or lamp("3.2.7.9")
            hull = _num(f, "3.2.11")
            if hull is not None:
                hull = _clamp01(hull)
                hull_top = _fell(self.hull_seen, hull, now)
                signal = signal or hull_top is not None
            # shields that are switched off, or going off (NAV mode, a mode change, quantum), fall without anyone shooting
            shields = (bool(f.get("3.2.9.8")) and f.get("3.2.12.1") != 1 and not ("3.2.12.1" in f and not f.get("3.2.12.2"))
                       and qt not in altitude.IN_QUANTUM)
            faces = [_clamp01(x) for x in _faces(f)] if shields else []
            if not shields:
                self.face_seen = {}
            # the faces together: moving strength from one face to another is shield management, not a hit
            if faces and _fell(self.face_seen.setdefault("all", []), sum(faces), now) is not None:
                signal = True

        if signal and not self.fight:
            self.fight = {"ship": name, "start": now, "last": now, "kills": kills_before, "hull": hull_top if hull_top is not None else hull,
                          "low": hull, "shield": None, "missiles": 0, "used": None}
        r = self.fight
        if r and name:
            if signal:
                r["last"] = now
            if hull is not None:
                r["hull"] = hull if r["hull"] is None else r["hull"]
                r["low"] = hull if r["low"] is None else min(r["low"], hull)
            if faces:
                r["shield"] = min(faces + ([] if r["shield"] is None else [r["shield"]]))
            if missile and not self.seat_missile:
                r["missiles"] += 1
            if decoys is not None:
                before = decoys if self.seat_decoys is None else self.seat_decoys
                r["used"] = (r["used"] or 0) + max(0, before - decoys)
        self.seat_decoys, self.seat_missile = decoys if name else None, missile
        if r and kind == "loss":
            self._fight_over(kills, True, event)
        return bool(name and self.fight)

    def _fight_over(self, kills, lost, event):
        r, self.fight = self.fight, None
        secs = r["last"] - r["start"]
        if secs < FIGHT_MIN and not lost:
            return
        long, n = "%d:%02d" % divmod(int(secs), 60), max(0, int(kills - r["kills"]))
        self.debrief_stats = [["Kills", "%d" % n, False],
                              ["Hull lost", _pc(max(0.0, r["hull"] - r["low"])) if r["low"] is not None else "--", False],
                              ["Lowest shield", _pc(r["shield"]) if r["shield"] is not None else "--", False],
                              ["Missile warnings", "%d" % r["missiles"], False],
                              ["Decoys used", "%d" % r["used"] if r["used"] is not None else "--", False]]
        event("debrief", word="FIGHT", text="FIGHT %s - %s" % (long, _plural(n, "kill")), value=long, sub=_plural(n, "kill"))

    def _damage(self, st, f, c, now):
        """Health falling fast. The same frame twice is no new fall. No health reading (no actor, or death) forgets everything."""
        top = _num(f, "6.1.1.2")
        if not top or top <= 0 or _num(f, "6.1.1.1") is None:
            self.health, self.hit = [], None
            return
        x = round(_clamp01(_num(f, "6.1.1.1") / top) * 100, 3)
        seen = self.health
        while len(seen) > 1 and now - seen[0][0] > FALL_SECONDS:
            seen.pop(0)
        fell = bool(seen) and x < seen[-1][1]
        if seen and seen[-1][1] == x:
            seen[-1][0] = now
        else:
            seen.append([now, x])
        if self.hit and now - self.hit[0] >= 0:
            self.hit = None
        if fell:
            lost = max(v for _, v in seen) - x
            lv = self.hit[1] if self.hit else 0
            if lost >= c["drop"]:
                lv = max(lv, 2 if x < c["critical"] or lost >= 2 * c["drop"] else 1)
            elif lv and x < c["critical"]:
                lv = 2
            if lv:
                self.hit = (now + HIT_SECONDS, lv)
        lv, pc = self.hit[1] if self.hit else 0, "%d%%" % round(x)
        st["damage"] = _state(lv, "TAKING DAMAGE - health " + pc, "TAKING DAMAGE", pc, "Health", frac=x / 100,
                              show=bool(lv and c["on"]))

    def _recap(self, st, f, events, c, now):
        """Death recap. Health is followed while alive; a death or knock-down freezes what the last run of hits did."""
        new = [e for e in events if e.get("t", 0) > self.last_ev] if self.last_ev is not None else []
        self.last_ev = max([self.last_ev or 0.0] + [e.get("t", 0) for e in events])
        types = {e.get("type") for e in new}
        dead, respawn = deaths.EV_DEAD in types, deaths.EV_RESPAWN in types
        downed = deaths.EV_DOWNED in types
        top = _num(f, "6.1.1.2")                # no maximum: no gauge at all (menu, or the dead have none)
        x = round(_clamp01(_num(f, "6.1.1.1", 0) / top) * 100, 3) if top and top > 0 else None
        names = place.chain(f)
        if x and names:
            self.place = names[-1]
        r = self.recap
        if r and r["open"]:
            if dead and not r["died"]:
                r["died"] = True
                self.deaths += 1
            r["gone"] = r["gone"] or not x
            if respawn or (x and (r["gone"] or x > r["low"])):
                r["open"], r["back"] = False, now
                if r["died"] or respawn:
                    self.spawned = now
        elif respawn:
            self.spawned = now
        if r and (now - r["t"] >= RECAP_MAX or (r["back"] is not None and now - r["back"] >= RECAP_AFTER)):
            r = self.recap = None
        if not (r and r["open"]):
            if self.gone_since is not None and now - self.gone_since > GONE_GRACE:
                self.trace = []
            self.gone_since = None if x is not None else now if self.gone_since is None else self.gone_since
            zero = x == 0 and bool(self.trace) and self.trace[-1][1] > 0
            if self.trace and (zero or dead or downed):
                if r:
                    self.seqs["recap"] += 1                     # a new one while the last is still up sounds again
                self._freeze(x or 0, dead or (zero and not downed), now)
            elif x and (not self.trace or self.trace[-1][1] != x):
                self.trace.append([now, x])
                while len(self.trace) > 1 and self.trace[1][0] < now - TRACE_SECONDS:
                    self.trace.pop(0)
        r = self.recap
        if r:
            secs = "%.1f s" % r["secs"] if r["secs"] is not None else "--"
            hits = r["hits"]
            text = "DOWN IN %s - %s" % (secs, _plural(len(hits), "hit")) if hits else "DEATH RECAP"
            st["recap"] = _state(1, text, "DEATH RECAP", secs, r["place"], show=c["on"])
            st["recap"]["stats"] = [["Down in", secs, True], ["Where", r["place"] or "--", False], ["Hits", "%d" % len(hits), False],
                                    ["Biggest hit", "%d%%" % round(max(h[1] for h in hits)) if hits else "--", True],
                                    ["Alive for", r["alive"], False], ["Deaths", "%d" % self.deaths, False]]

    def _freeze(self, x, died, now):
        trace = self.trace + ([[now, x]] if x != self.trace[-1][1] else [])
        hits = [(t, a - b, a) for (_, a), (t, b) in zip(trace, trace[1:]) if b < a and t >= now - TRACE_SECONDS]
        run = hits[-1:]
        for h in reversed(hits[:-1]):
            if run[0][0] - h[0] > RUN_GAP:
                break
            run.insert(0, h)
        if run and now - run[-1][0] > RUN_GAP:            # that fight was over before this death or knock-down
            run = []
        self.deaths += 1 if died else 0
        alive = "%d:%02d" % divmod(int(now - self.spawned), 60) if self.spawned is not None else "--"
        self.recap = {"t": now, "back": None, "open": True, "died": died, "gone": not x, "low": x, "hits": run,
                      "secs": now - run[0][0] if run else None, "place": self.place, "alive": alive}
        self.trace = []

    def _evaluate(self, snap, all_settings, labels, now):
        if self.started is None:
            self.started = now
        f = snap.get("fields") or {}
        connected = bool(snap.get("connected"))
        if not connected:
            self._reset()
            f = {}
        ship = facts.in_ship(f)
        cls = ship_class(f) if ship else ""
        cfg = self._settings(all_settings, cls)
        live = "6.1.1.1" in f                     # a frame with a living actor: a missing actor value is 0
        flight = ship and any(k.startswith("3.2.8.3.") for k in f)
        enum = lambda p: facts.enum_name(labels, p, f.get(p, 0))              # noqa: E731
        fresh = set()                             # transient ids whose seq _event() raised in this call
        st = {d["id"]: _state() for d in REGISTRY}

        def event(ident, **fields):
            if cfg[ident]["on"]:
                self._event(ident, now, **fields)
                fresh.add(ident)

        # ---- altitude: the existing rule, unchanged
        c = cfg["altitude"]
        gear, qt = enum(altitude.GEAR), enum(altitude.QUANTUM) if altitude.QUANTUM in f else ""
        lv, radar = altitude.level(dict(snap, fields=f), c, gear, qt)
        lv, radar = self.alt_steady.update(lv, radar, now, altitude.over(dict(snap, fields=f), c, gear, qt))
        word = "PULL UP" if lv == 2 else "LOW ALTITUDE"
        st["altitude"] = _state(lv, "%s  -  %d m" % (word, round(radar)) if lv else "", word,
                                "%d m" % round(radar) if radar is not None else "-- m",
                                "Radar %d m, under the %d m %s altitude" % (round(radar), c["emergency" if lv == 2 else "warn"], "emergency" if lv == 2 else "warning") if lv else "",
                                show=bool(ship and radar is not None))

        # ---- gear up
        c = cfg["gearup"]
        armed = connected and self.gear_arm.update(f, c["height"], ship)
        radar = altitude.radar_metres(f.get(altitude.RADAR))
        speed, sink = _num(f, "3.2.8.3.1", 0), _num(f, altitude.VSPEED, 0)
        low = bool(armed and ship and radar is not None and radar < c["height"] and speed < c["speed"] and sink < 0
                   and not f.get(altitude.LANDED) and enum(altitude.GEAR) == "retracted"
                   and not (altitude.QUANTUM in f and enum(altitude.QUANTUM) in altitude.IN_QUANTUM))
        st["gearup"] = _state(int(low), "GEAR UP", "GEAR UP", "%d m" % round(radar) if ship and radar is not None else "-- m",
                              "%d m/s" % round(speed) if ship else "", show=bool(ship and radar is not None))

        # ---- hydrogen
        c = cfg["fuel"]
        if flight and "3.2.8.3.2" in f:                       # missing is unknown, not empty (state.py fills in a real 0)
            x = _clamp01(_num(f, "3.2.8.3.2", 0))
            lv = _below(x * 100, c["warn"], c["critical"])
            st["fuel"] = _state(lv, "LOW FUEL %s" % _pc(x), "LOW FUEL", _pc(x), "Hydrogen", frac=x, show=True)

        # ---- shields and hull
        if not ship:
            self.shields_up = False
        if ship:
            c = cfg["shields"]
            faces = _faces(f)
            whole, hull = _num(f, "3.2.10.1"), _num(f, "3.2.11")
            have = faces + ([whole] if whole is not None else [])
            low_sh = _clamp01(min(have)) if have else None
            hull = _clamp01(hull) if hull is not None else None
            names = ("FRONT", "BACK", "LEFT", "RIGHT") if len(faces) > 1 else ("SHIELD",)
            bars = [[n, _clamp01(x)] for n, x in zip(names, faces or ([whole] if whole is not None else []))]
            if hull is not None:
                bars.append(["HULL", hull])
            powered = low_sh is not None and bool(f.get("3.2.9.8"))                                                              # switched off is not low
            if powered and max(have) * 100 >= max(70, c["shield_warn"]):        # any face well up: not just powering on
                self.shields_up = True
            sh_lv = _below(low_sh * 100, c["shield_warn"], c["shield_crit"]) if powered and self.shields_up else 0
            hu_lv = _below(hull * 100, c["hull_warn"], c["hull_crit"]) if hull is not None else 0
            lv = max(sh_lv, hu_lv)
            if hu_lv >= sh_lv and hu_lv:
                word, x = ("HULL CRITICAL" if hu_lv == 2 else "LOW HULL"), hull
            else:
                word, x = ("SHIELDS CRITICAL" if sh_lv == 2 else "LOW SHIELDS"), low_sh
            shown = low_sh if low_sh is not None else hull
            said = "%s %s" % (word, _pc(x)) if lv else ""
            if lv and word.startswith(("SHIELDS", "LOW SHIELDS")) and len(faces) == 4:        # which face, and which one to turn to them
                weak, strong = min(range(4), key=faces.__getitem__), max(range(4), key=faces.__getitem__)
                if _below(_clamp01(faces[weak]) * 100, c["shield_warn"], c["shield_crit"]):
                    turn = ("FRONT", "REAR", "LEFT", "RIGHT")
                    said = "%s SHIELD %s" % (turn[weak], _pc(_clamp01(faces[weak])))
                    if faces[strong] > faces[weak]:
                        said += " - SHOW %s" % turn[strong]
            st["shields"] = _state(lv, said, word, _pc(shown) if shown is not None else "--",
                                   "Hull %s" % _pc(hull) if hull is not None else "", frac=shown, bars=bars or None, ring=len(faces) > 1,
                                   show=shown is not None)

        # ---- countermeasures
        have = _countermeasures(f) if ship else {}
        if have:
            c = cfg["countermeasures"]
            short = [k for k in ("decoys", "noise") if k in have and have[k] < c[k]]
            word = "LOW " + " AND ".join(k.upper() for k in short)
            st["countermeasures"] = _state(int(bool(short)), "%s %s" % (word, " / ".join(str(have[k]) for k in short)), word,
                                           " / ".join(str(have[k]) for k in ("decoys", "noise") if k in have),
                                           " / ".join(k for k in ("decoys", "noise") if k in have), show=True)

        # ---- missile and hit lamps
        lit = []
        if ship:
            for p, name in (("3.2.7.10", "MISSILE"), ("3.2.7.9", "HIT")):
                s = f.get(p, 0)
                if isinstance(s, int) and s >= 3:
                    lit.append((2 if s >= 5 else 1, name))
        lit.sort(key=lambda a: -a[0])                              # stable: the missile first among equals
        if lit:
            lv, name = lit[0]
            sub = " and ".join(n.lower() for _, n in lit) + " warning lamp"
            if "decoys" in have and any(n == "MISSILE" for _, n in lit):
                sub += ", " + _plural(have["decoys"], "decoy")
            st["threat"] = _state(lv, " + ".join(n for _, n in lit) + " WARNING", name, name, sub, big=True, show=True)
        else:
            st["threat"] = _state(value="CLEAR" if ship else "--", big=True, show=ship)

        # ---- ship fight: target down, ship lost, debrief
        fighting = connected and self._ship_fight(f, _dict(snap.get("game")).get("fight"), ship,
                                                  enum(altitude.QUANTUM) if altitude.QUANTUM in f else "", have.get("decoys"), event, now)

        # ---- suit gauges
        for name, cur, mx in facts.VITALS:
            ident = name.lower()
            top = _num(f, mx)
            if not top or top <= 0 or (name == "HEALTH" and cur not in f):    # at death the game leaves health out: no reading, not 0
                continue
            c = cfg[ident]
            x = _clamp01(_num(f, cur, 0) / top)
            lv = _below(x * 100, c["warn"], c["critical"])
            word = ("%s CRITICAL" if lv == 2 else "LOW %s") % name
            st[ident] = _state(lv, "%s %s" % (word, _pc(x)), word, _pc(x), name.title(), frac=x, show=True)

        # ---- surroundings
        if live or any(k.startswith("6.3.") for k in f):
            c = cfg["surroundings"]
            temp, rad = _num(f, "6.3.1", 0), _num(f, "6.3.2", 0)
            bad = [w for w, hit in (("RADIATION", rad > c["radiation"]), ("EXTREME COLD", temp < c["temp_low"]), ("EXTREME HEAT", temp > c["temp_high"])) if hit]
            word = bad[0] if bad else ""
            st["surroundings"] = _state(int(bool(bad)), "%s %s" % (word, "%.3f" % rad if word == "RADIATION" else "%d \u00b0C" % round(temp)), word,
                                        "%d \u00b0C" % round(temp), "Radiation %.3f" % rad, show=True)

        # ---- G-load
        if not ship or cls != self.peak_ship:
            self.peak, self.peak_ship = 0.0, cls if ship else None
        if flight:
            g, top = abs(_num(f, "3.2.8.3.4.1", 0)), _num(f, "3.2.8.3.4.2", 0)
            self.peak = max(self.peak, g)
            limit = cfg["gload"]["limit"]
            st["gload"] = _state(int(g > limit), "HIGH G %.1f" % g, "HIGH G", "%.1f G" % g, "Peak %.1f G" % self.peak,
                                 frac=_clamp01(g / (top if top > 0 else limit)), show=True)

        # ---- connection
        net, srv = any(k in f for k in ("9.5.7.1", "9.5.7.2")), "9.5.8.1" in f
        if net or srv:
            c = cfg["link"]
            ping, loss, fps = _num(f, "9.5.7.1", 0), _num(f, "9.5.7.2", 0), _num(f, "9.5.8.1", 0)
            slow, lossy, lag = net and ping > c["ping"], net and loss > c["loss"], srv and fps < c["fps"]
            bad = bool(slow or lossy or lag)
            parts = (["%.1f %% loss" % loss] if net else []) + (["server %d fps" % round(fps)] if srv else [])
            why = (["ping %d ms" % round(ping)] if slow else []) + (["loss %.1f %%" % loss] if lossy else []) + (["server %d fps" % round(fps)] if lag else [])
            st["link"] = _state(int(bad), "LINK UNSTABLE: %s" % ", ".join(why), "LINK UNSTABLE", "%d ms" % round(ping) if net else "%d fps" % round(fps),
                                ", ".join(parts), show=True)
            st["link"]["ok"] = "LINK OK"
            st["link"]["stats"] = [["Ping", "%d ms" % round(ping) if net else "--", bool(slow)],               # [label, reading, is it a cause]
                                   ["Packet loss", "%.1f %%" % loss if net else "--", bool(lossy)],
                                   ["Server FPS", "%d" % round(fps) if srv else "--", bool(lag)],
                                   ["Server hitches", "%d" % _num(f, "9.5.8.4", 0) if srv else "--", False],
                                   ["Data in", _rate(_num(f, "9.5.7.3")), False], ["Data out", _rate(_num(f, "9.5.7.4")), False]]

        # ---- quantum travel
        qt = enum(altitude.QUANTUM) if ship and altitude.QUANTUM in f else ""
        travelling = qt == "traveling"
        if ship and self.was_travelling and not travelling:
            event("quantum", text="ARRIVED", word="ARRIVED", value="ARRIVED", sub="Quantum travel finished", frac=1.0)
        self.was_travelling = travelling
        if travelling:
            self.events.pop("quantum", None)
            x, eta = _clamp01(_num(f, "3.2.13.2", 0)), _num(f, "3.2.13.5")
            st["quantum"] = _state(value=_pc(x), sub="ETA %d s" % round(eta) if eta else "Travelling", frac=x, show=True)

        # ---- zones (compared only between frames that say something)
        left_armistice = back_armistice = False
        if live:
            official = any(k.startswith("6.2.6.") for k in f)
            zone = (snap.get("game") or {}).get("zone") or {}
            armistice = bool(f.get("6.2.6.3")) if official else zone.get("armistice")
            monitored = zone.get("monitored")
            crime = _num(f, "6.2.8", 0)
            said = []
            left_armistice = self.armistice is True and armistice is False
            back_armistice = self.armistice is False and armistice is True
            if left_armistice:
                said.append(("LEFT ARMISTICE", "ARMISTICE", "Left the armistice zone"))
            if self.monitored is True and monitored is False:
                said.append(("UNMONITORED SPACE", "UNMONITORED", "Entered unmonitored space"))
            if self.crime is not None and crime > self.crime:
                said.append(("CRIMESTAT %d" % crime, "CRIMESTAT", "CrimeStat rose to %d" % crime))
            if said:
                text, word, sub = said[-1]
                event("zones", text=text, word=word, value=text, sub=sub)
            self.armistice = self.armistice if armistice is None else armistice
            self.monitored = self.monitored if monitored is None else monitored
            self.crime = crime

        # ---- tracked contract (a card only, never an alert)
        ct = (snap.get("contract") or {}) if connected else {}
        if ct.get("title") or ct.get("revision"):
            done, total = _num(ct, "done", 0), _num(ct, "total", 0)
            st["contract"] = _state(value="%d / %d" % (done, total) if total else "--", sub=ct.get("objective") or ct.get("title") or "",
                                    frac=_clamp01(done / total) if total else None, show=True)

        # ---- aUEC
        balance = _num(f, "6.2.4", 0 if live else None)
        if balance is not None:
            if self.money is not None and abs(balance - self.money) >= cfg["money"]["minimum"]:
                delta = "{:+,}".format(int(balance - self.money))
                event("money", text=delta + " aUEC", word=delta, value=delta, sub="Balance {:,}".format(int(balance)))
            self.money = balance
            st["money"] = _state(value="{:,}".format(int(balance)), sub="aUEC", show=True)

        # ---- play time
        if connected:
            if self.since is None:
                self.since = now
            elapsed, every = max(0.0, now - self.since), cfg["playtime"]["minutes"] * 60
            count = int(elapsed // every)
            if every != self.interval:                              # a new interval starts counting from here, without a reminder
                self.interval, self.reminded = every, count
            played = "%d:%02d" % divmod(int(elapsed // 60), 60)
            if count > self.reminded:
                self.reminded = count
                long = facts.fmt_dur(elapsed)
                event("playtime", text="PLAYING FOR " + long.upper(), word="BREAK?", value=played, sub="Connected " + long)
            st["playtime"] = _state(value=played, sub="Connected this session", show=True)

        # ---- on foot: what Game.log and the game files say (snap["game"]["fps"]; any part may be missing)
        fps = _dict(_dict(snap.get("game")).get("fps")) if connected else {}
        foot = live and not ship
        self._damage(st, f, cfg["damage"], now)
        if connected:
            self._recap(st, f, snap.get("events") or [], cfg["recap"], now)

        level = _num(f, "6.1.10", 0)                                                    # 0 to 3; proto3 leaves 0 out
        if level >= 1:
            lv = 2 if level >= 3 else 1 if level >= 2 else 0
            word = "OVERDOSE" if lv == 2 else "DRUG LEVEL HIGH"
            st["drugs"] = _state(lv, "OVERDOSE" if lv == 2 else "DRUG LEVEL HIGH - next pen may overdose", word, "%d / 3" % level,
                                 "Drug level", frac=_clamp01(level / 3), show=True)

        hurt = [x for x in fps.get("injuries") or [] if isinstance(x, dict) and x.get("part")]
        if hurt:
            tier = lambda x: _num(x, "tier", 99)                                        # noqa: E731  tier 1 is the worst
            hurt.sort(key=lambda x: (tier(x), -_num(x, "t", 0)))
            name = lambda x: "%s T%d" % (x["part"], x["tier"]) if _num(x, "tier") else str(x["part"])      # noqa: E731
            first, more = name(hurt[0]), len(hurt) - 1
            st["injury"] = _state(1, "INJURED: %s%s" % (first, " +%d" % more if more else ""), "INJURED", first,
                                  "+%d more" % more if more else "", show=True)
            st["injury"]["stats"] = [[str(x["part"]), "Tier %d" % x["tier"] if _num(x, "tier") else "--", tier(x) == tier(hurt[0])]
                                     for x in hurt]
        now_hurt = {(str(x["part"]), _num(x, "tier", 99)) for x in hurt}
        if self.hurt and now_hurt - self.hurt:                      # the first injury raises seq by the level; this is a further one
            self.seqs["injury"] += 1
        self.hurt = now_hurt

        kit = _dict(fps.get("kit"))
        standard, missing = _dict(fps.get("standard")), _missing(fps)
        if kit.get("known"):
            weapons, hand = _weapons(kit), str(_dict(kit.get("hand")).get("name") or "")
            st["kit"] = _state(value=hand or (str(weapons[0]["name"]) if weapons else "--"), show=foot)
            st["kit"]["stats"] = (_missing_rows(missing or []) + _kit_rows(kit, None if standard else cfg["kitcheck"]))[:8]
            if missing == []:
                st["kit"]["value"] = "READY"
            if hand:
                st["kit"]["ok"] = "IN HAND: " + hand

        if back_armistice:
            self.events.pop("kitcheck", None)
        def check(sub):                                                                 # against the saved loadout
            said = _missing_words(missing)
            self.kit_stats = _missing_rows(missing)
            event("kitcheck", text="MISSING: " + said, word="CHECK YOUR KIT", value=said, sub=sub)

        if fps:
            seq = _num(fps, "spawn_seq", 0)
            if self.spawn_seq is not None and seq > self.spawn_seq:
                self.spawn_check = [now, None, now]
            self.spawn_seq = seq
        if self.spawn_check:
            began, seen, since = self.spawn_check
            if now - began > SPAWN_WAIT:
                self.spawn_check = None
            elif kit.get("known") and missing is not None:
                if missing != seen:
                    self.spawn_check = [began, missing, now]
                elif now - since >= SPAWN_SETTLE:
                    self.spawn_check = None
                    if missing:
                        check("After respawn")
        if left_armistice and kit.get("known"):
            if standard:
                if missing:
                    check("Leaving the armistice zone")
            else:
                short = _kit_short(kit, cfg["kitcheck"])
                if short:
                    said = ", ".join(short)
                    self.kit_stats = []
                    event("kitcheck", text="CHECK YOUR KIT: " + said, word="CHECK YOUR KIT", value=said, sub="Leaving the armistice zone")

        crime = _dict(fps.get("crime"))
        line, when = _num(crime, "seq"), _num(crime, "t")
        if line is not None and line != self.crime_line:
            news = now - when < CRIME_RECENT if when is not None else self.crime_line is not None
            self.crime_line = line
            if news and crime.get("text"):
                said = str(crime["text"])
                event("trespass", text=said, word=said, value=said, sub="Crime")
        area = _dict(fps.get("area"))
        said = {"restricted": "RESTRICTED AREA", "private": "PRIVATE PROPERTY"}.get(area.get("state"))
        if said:
            st["trespass"] = _state(1, said, said, said, str(area.get("text") or ""), show=cfg["trespass"]["on"])

        armor = _dict(fps.get("armor"))
        if armor:
            tmin, tmax, cut = _num(armor, "tmin"), _num(armor, "tmax"), _num(armor, "reduction")
            temp = _num(f, "6.3.1", 0) if live else _num(f, "6.3.1")
            margin, word = cfg["armor"]["margin"], ""
            if foot and temp is not None:
                back = lambda w: 2 if self.too_temp == w else 0               # noqa: E731  once up, 2 degrees back inside ends it
                if tmax is not None and temp > tmax + margin - back("TOO HOT FOR ARMOR"):
                    word = "TOO HOT FOR ARMOR"
                elif tmin is not None and temp < tmin - margin + back("TOO COLD FOR ARMOR"):
                    word = "TOO COLD FOR ARMOR"
            self.too_temp = word
            outside = "Outside %d \u00b0C" % round(temp) if temp is not None else ""
            st["armor"] = _state(int(bool(word)), word, word, str(armor.get("weight") or "--"), outside, show=foot)
            bound = lambda v: "%d" % round(v) if v is not None else "--"                 # noqa: E731
            st["armor"]["stats"] = [["Protection", _pc(cut) if cut is not None else "--", False],
                                    ["Range", "%s to %s \u00b0C" % (bound(tmin), bound(tmax)), bool(word)]]
            st["armor"]["ok"] = outside.upper()

        objective = str(ct.get("objective") or "")
        if foot and _HOSTILES.search(objective):
            done, total = _num(ct, "done", 0), _num(ct, "total", 0)
            st["combat"] = _state(1, objective, "OBJECTIVE", "%d / %d" % (done, total) if total else "--", objective, show=cfg["combat"]["on"])
            st["combat"]["wrap"] = True                                                  # the card shows the objective under the count

        # ---- ship check: once, when you fly out of an armistice zone
        if back_armistice:
            self.events.pop("shipcheck", None)
        if left_armistice and ship:
            c, short, rows = cfg["shipcheck"], [], []
            counts = _countermeasures(f)
            for key in ("decoys", "noise"):
                if key in counts:
                    low = counts[key] < c[key]
                    rows.append([key.title(), "%d" % counts[key], low])
                    if low:
                        short.append("%d %s" % (counts[key], key[:-1] if key == "decoys" and counts[key] == 1 else key))
            for key, label, path in (("hull", "Hull", "3.2.11"), ("fuel", "Fuel", "3.2.8.3.2")):
                x = _num(f, path)
                if x is not None:
                    low = _clamp01(x) * 100 < c[key]
                    rows.append([label, _pc(_clamp01(x)), low])
                    if low:
                        short.append("%s %s" % (key, _pc(_clamp01(x))))
            if any(k.startswith("3.2.9.") for k in f):                      # no power block at all: unknown, not off
                for label, path in (("Shields", "3.2.9.8"), ("Weapons", "3.2.9.3")):
                    off = not f.get(path)
                    rows.append([label, "Off" if off else "On", off])
                    if off:
                        short.append(label.lower() + " off")
            if short:
                said = ", ".join(short[:3]) + (" +%d" % (len(short) - 3) if len(short) > 3 else "")
                self.check_stats = rows
                event("shipcheck", text="CHECK SHIP: " + said, word="CHECK SHIP", value=said, sub="Leaving the armistice zone")

        # ---- industry: hauling drop-off and refinery orders (game.industry, from the log)
        industry = _dict(_dict(snap.get("game")).get("industry")) if connected else {}
        haul = {str(d["dest"]): d for d in map(_dict, industry.get("haul") or []) if d.get("dest") and (_num(d, "left", 0) or 0) > 0}
        where = place.chain(f)
        arrived = []
        for dest in haul:
            if any(at_destination(name, dest) for name in where):
                if now - self.here.get(dest, -HAUL_AWAY) >= HAUL_AWAY:
                    arrived.append(dest)
                self.here[dest] = now
        if arrived:
            self.haul_dest = arrived[0]
            event("haul")
        if self._transient("haul", now, HAUL_SECONDS) is not None:
            if self.haul_dest in haul:                                   # what is left is read anew: a part delivery shows at once
                d = haul[self.haul_dest]
                items = [i for i in map(_dict, d.get("items") or []) if i.get("what")]
                todo = [(int((_num(i, "total", 0) or 0) - (_num(i, "done", 0) or 0)), str(i["what"])) for i in items]
                todo = ["%d SCU %s" % (n, what) for n, what in todo if n > 0]
                said = ", ".join(todo[:2]) + (" +%d" % (len(todo) - 2) if len(todo) > 2 else "")
                said = said or "%d SCU" % d["left"]
                st["haul"] = _state(1, "DELIVER HERE: " + said, "DELIVER HERE", "%d SCU" % d["left"], self.haul_dest, show=True)
                st["haul"]["stats"] = [[str(i["what"]), "%d/%d SCU" % (_num(i, "done", 0) or 0, _num(i, "total", 0) or 0), False]
                                       for i in items][:6]
            elif industry:
                self.events.pop("haul", None)                            # delivered or dropped

        refinery = _dict(_dict(_dict(snap.get("game")).get("industry")).get("refinery"))     # read with the game closed too
        if refinery:
            ready = None                                                 # the place or name of what has just become ready
            seq = _num(refinery, "completed_seq", 0)
            if self.refinery_seq is not None and seq > self.refinery_seq:
                ready = str(_dict(refinery.get("completed")).get("place") or "")
            self.refinery_seq = seq
            for o in map(_dict, refinery.get("orders") or []):
                due = _num(o, "due")
                key = (o.get("id"), due)
                if due is None or key in self.refinery_told:
                    continue
                if due <= now:
                    self.refinery_told.add(key)
                    if due >= self.started and ready is None:
                        ready = str(o.get("place") or o.get("name") or "")
                elif o.get("done"):                                      # the game said so first: its timer is no second news
                    self.refinery_told.add(key)
            if ready is not None:
                said = "REFINERY READY" + (": " + ready if ready else "")
                event("refinery", text=said, word="REFINERY READY", value=ready or "READY", sub="Refinery order")
        e = self._transient("refinery", now, REFINERY_SECONDS)
        if e:
            st["refinery"] = _state(1, show=True, **e)

        # ---- transient events over the standing state
        e = self.events.get("target")
        if e and now - e[0] < (LOST_SECONDS if e[1]["level"] == 2 else TARGET_SECONDS):
            st["target"] = _state(show=True, **e[1])
        for ident, seconds, rows in (("shipcheck", SHIPCHECK_SECONDS, self.check_stats), ("debrief", DEBRIEF_SECONDS, self.debrief_stats)):
            e = self._transient(ident, now, seconds)
            if e:
                st[ident] = _state(1, show=True, **e)
                st[ident]["stats"] = rows
        if ship:                                                    # what the HUD's ship combat line needs (hud.ship_combat_line)
            sh, cm = cfg["shields"], cfg["countermeasures"]
            st["debrief"]["line"] = dict({k: sh[k] for k in ("shield_warn", "shield_crit", "hull_warn", "hull_crit")},
                                         decoys=cm["decoys"], noise=cm["noise"], fighting=fighting)
        for ident in ("quantum", "zones", "money", "playtime"):
            e = self._transient(ident, now)
            if e:
                st[ident] = _state(1, **e)
                st[ident]["show"] = True
        for ident, seconds in (("kitcheck", KITCHECK_SECONDS), ("trespass", EVENT_SECONDS)):
            e = self._transient(ident, now, seconds)
            if e:
                st[ident] = _state(1, show=True, **e)
                if ident == "kitcheck" and self.kit_stats:
                    st[ident]["stats"] = self.kit_stats[:6]                                  # what the card has room for

        # ---- repair, rearm, refuel: once per landing, after an armistice zone
        if self.rrr is None:
            self.rrr = facts.RrrReminder()
        note = self.rrr.update(dict(snap, fields=f), now)
        if note:
            more = ["%s %s" % (name, _pc(_clamp01(x))) for name, x in (("hull", _num(f, "3.2.11")), ("fuel", _num(f, "3.2.8.3.2")))
                    if x is not None and x < .99]
            st["rrr"] = _state(1, note, "REPAIR, REARM, REFUEL", "RRR", " \u00b7 ".join(["Repair, rearm and refuel before you leave"] + more), show=True)

        # ---- on/off, the counters and what goes with every state
        for d in REGISTRY:
            ident, s, c = d["id"], st[d["id"]], cfg[d["id"]]
            raised = s["level"] and (c["on"] or ident == "threat")          # the lamp's overlay came up without its alerts too, as a plain readout
            if not c["on"] or (not connected and ident != "refinery"):
                s.update(level=0, text="", word="")
            if not c["power"] or (not connected and ident != "refinery") or (d["live"] and not raised and not c["always"]):
                s["show"] = False
            if s["level"] > self.levels[ident] and ident not in fresh:
                self.seqs[ident] += 1
            self.levels[ident] = s["level"]
            if s["level"] < (1 if ident == "altitude" else 2):
                self.muted.discard(ident)
            s["muted"] = ident in self.muted
            s.update(seq=self.seqs[ident], title=d["title"], cfg={k: c[k] for k in _CFG[ident]})
        return st


ENGINE = Engine()


def run(state, settings, labels, stop, check=None):
    """Keeps the engine following every frame (take-off rules, peaks, events), whether or not a page or an overlay is asking."""
    def feed(snap):
        every = settings.get()
        states = ENGINE.evaluate(snap, every, labels)
        if check is not None:                             # cockpit/checklog.py: what was shown, for checking after a session
            check.look(snap, states, every.get("hud"))
    follow(state, stop, feed, "alerts", timeout=1, always=True)

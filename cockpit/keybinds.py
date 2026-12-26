"""The keybinds, read-only (AGENTS.md rule 2: files on disk, never the game process).

Two sources, merged:
  * the player's `<game folder>/user/client/0/Profiles/default/actionmaps.xml`, which lists only what the player CHANGED;
  * the game's defaults, read once per build from `Data.p4k` by `keydefaults.py` (cached in our own data folder).
A kind (keyboard, joystick, gamepad, mouse) that the player has touched for an action replaces the default for that kind
(a blank bind means the player cleared it); every other kind keeps the default. Nothing is ever written to a game file.
"""
import logging
import os
import pathlib
import re
import threading
import xml.etree.ElementTree as ET

from . import errors, keydefaults

log = logging.getLogger(__name__)

MAX_BYTES = 8 * 1024 * 1024          # the real file is about 30 KB; anything far bigger is not an action map
REL = ("user", "client", "0", "Profiles", "default", "actionmaps.xml")

KINDS = {"kb": "keyboard", "js": "joystick", "gp": "gamepad", "mo": "mouse"}
PREFIX = {v: k for k, v in KINDS.items()}
ORDER = ("keyboard", "mouse", "joystick", "gamepad")
KEY_WORDS = {
    "lctrl": "Left Ctrl", "rctrl": "Right Ctrl", "lshift": "Left Shift", "rshift": "Right Shift", "lalt": "Left Alt", "ralt": "Right Alt",
    "lbracket": "[", "rbracket": "]", "semicolon": ";", "apostrophe": "'", "comma": ",", "period": ".", "slash": "/", "backslash": "\\",
    "minus": "-", "equals": "=", "grave": "`", "space": "Space", "enter": "Enter", "np_enter": "Numpad Enter", "escape": "Esc", "tab": "Tab",
    "backspace": "Backspace", "capslock": "Caps Lock", "insert": "Insert", "delete": "Delete", "home": "Home", "end": "End",
    "pgup": "Page Up", "pgdn": "Page Down", "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    "mwheel_up": "Wheel Up", "mwheel_down": "Wheel Down", "mouse1": "Mouse 1", "mouse2": "Mouse 2", "mouse3": "Mouse 3",
    "mouse4": "Mouse 4", "mouse5": "Mouse 5", "maxis_x": "Mouse X", "maxis_y": "Mouse Y",
    "shoulderl": "Left shoulder", "shoulderr": "Right shoulder", "triggerl_btn": "Left trigger", "triggerr_btn": "Right trigger",
    "triggerl": "Left trigger", "triggerr": "Right trigger", "thumbl": "Left thumb", "thumbr": "Right thumb",
}
AXES = {"x": "X axis", "y": "Y axis", "z": "Z axis", "rotx": "Rotate X", "roty": "Rotate Y", "rotz": "Rotate Z", "slider1": "Slider 1", "slider2": "Slider 2"}
NAME_WORDS = {"v": "", "fps": "", "ui": "UI", "eva": "EVA", "emp": "EMP", "hud": "HUD", "mfd": "MFD", "qt": "Quantum", "vtol": "VTOL", "ifcs": "IFCS", "atc": "ATC"}


def actionmaps_path(game_dir):
    """The default profile's actionmaps.xml for the game folder in use, or None."""
    if not game_dir:
        return None
    p = pathlib.Path(game_dir).joinpath(*REL)
    return p if p.is_file() else None


def pretty(name):
    """`v_close_all_doors` -> `Close all doors`; unknown words are left alone (we invent nothing)."""
    words = [w for w in re.split(r"[_\s]+", name or "") if w]
    out = []
    for w in words:
        k = w.lower()
        out.append(NAME_WORDS[k] if k in NAME_WORDS else w.lower())
    text = " ".join(x for x in out if x).strip() or (name or "")
    return text[:1].upper() + text[1:]


def pretty_token(token, kind=None):
    """One input without its device prefix (`rctrl+lbracket`, `button29`, `x`) -> readable text. Empty when unbound.
    A lone x/y/z/rotx... is an axis only on a joystick; on a keyboard it is the key."""
    parts = []
    single = len((token or "").split("+")) == 1
    for tok in (token or "").split("+"):
        t = tok.strip()
        low = t.lower()
        if not t:
            continue
        if low in KEY_WORDS:
            parts.append(KEY_WORDS[low])
        elif low in AXES and kind != "keyboard" and (single or kind == "joystick") and kind != "mouse":
            parts.append(AXES[low])
        elif low.startswith("button") and low[6:].isdigit():
            parts.append("Button " + low[6:])
        elif low.startswith("hat"):
            parts.append(t[:1].upper() + t[1:])
        elif len(t) == 1:
            parts.append(t.upper())
        elif re.match(r"^f\d+$", low):
            parts.append(t.upper())
        elif re.match(r"^np_\d$", low):
            parts.append("Numpad " + t[3:])
        elif low.startswith("dpad_"):
            parts.append("D-pad " + low[5:].replace("_", " "))
        elif "_" in t and "hat" not in low:
            s = t.replace("_", " ")
            parts.append(s[:1].upper() + s[1:])
        else:
            parts.append(t[:1].upper() + t[1:])
    return " + ".join(parts)


def pretty_input(raw):
    """`kb1_rctrl+lbracket` -> (`keyboard`, 1, `Right Ctrl + [`); a blank input after the device prefix means unbound."""
    m = re.match(r"^([a-z]{2})(\d+)_(.*)$", raw or "")
    if not m:
        return None, 0, (raw or "").strip()
    kind, inst = KINDS.get(m.group(1), m.group(1)), int(m.group(2))
    return kind, inst, pretty_token(m.group(3), kind)


def parse(text):
    """actionmaps.xml text -> {"devices": [...], "actions": [...]}. Raises ValueError for anything that is not an action map.
    Each action lists its readable `binds` and `touched`: every kind the player rebound, blank (cleared) ones included."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise errors.Refused("not a readable action map file") from e
    if root.tag != "ActionMaps":
        raise errors.Refused("not an action map file")
    names = {}          # (kind, instance) -> product name, from <options type= instance= Product=>
    for o in root.iter("options"):
        t, i = o.get("type"), o.get("instance")
        if t and i and i.isdigit():
            prod = re.sub(r"\s*\{[0-9A-Fa-f-]{36}\}\s*", "", o.get("Product") or "").strip()
            if prod:
                names[(t, int(i))] = prod
    devices = [{"kind": t, "instance": i, "name": prod} for (t, i), prod in sorted(names.items())]
    actions = []
    for amap in root.iter("actionmap"):
        mname = amap.get("name") or ""
        for act in amap.findall("action"):
            aname = act.get("name") or ""
            binds, touched = [], set()
            for rb in act.findall("rebind"):
                kind, inst, text_ = pretty_input(rb.get("input") or "")
                if kind:
                    touched.add(kind)
                if not text_:
                    continue                        # "js3_ " is the game's own way of saying "cleared", nothing to show
                binds.append({"kind": kind or "other", "instance": inst, "device": names.get((kind, inst), "") if kind else "", "input": text_, "source": "yours"})
            actions.append({"map": mname, "action": aname, "binds": binds, "touched": sorted(touched)})
    return {"devices": devices, "actions": actions}


def merge(player, defaults):
    """The full list: every default action with the player's changes applied. `player` and `defaults` may each be None.
    -> list of {map, map_label, action, label, activation, binds, unbound, changed}, sorted by group then name."""
    p_by = {}
    for a in (player or {}).get("actions", []):
        p_by[(a["map"], a["action"])] = a
    out, seen = [], set()
    for m in (defaults or {}).get("maps", []):
        mlabel = m.get("label") or pretty(m["name"])
        for d in m["actions"]:
            key = (m["name"], d["name"])
            seen.add(key)
            mine = p_by.get(key)
            touched = set(mine["touched"]) if mine else set()
            binds = []
            for kind in ORDER:
                if kind in touched:
                    binds += [b for b in mine["binds"] if b["kind"] == kind]
                else:
                    for tok in d["binds"].get(kind, []):
                        text = pretty_token(tok, kind)
                        if text:
                            binds.append({"kind": kind, "instance": 0, "device": "", "input": text, "source": "default"})
            out.append(_row(m["name"], mlabel, d["name"], d.get("label") or pretty(d["name"]), d.get("activation") or "", binds, bool(touched)))
    for key, a in p_by.items():                      # actions the player has that this build's defaults do not list
        if key in seen:
            continue
        out.append(_row(key[0], pretty(key[0]), key[1], pretty(key[1]), "", list(a["binds"]), bool(a["touched"])))
    out.sort(key=lambda r: (r["map_label"].lower(), r["label"].lower()))
    return out


def _row(mname, mlabel, aname, label, activation, binds, changed):
    return {"map": mname, "map_label": mlabel, "action": aname, "label": label, "activation": pretty(activation) if activation else "",
            "binds": binds, "unbound": not binds, "changed": changed}


class Keybinds:
    """Cached, read-only view of the keybinds. `snapshot()` rereads the player's file only when its size or time changed."""

    def __init__(self, get_game_dir, finder=actionmaps_path, data_dir=None, defaults=None):
        self.get_game_dir, self.finder = get_game_dir, finder
        self.defaults = defaults if defaults is not None else keydefaults.Defaults(get_game_dir, data_dir)
        self._lock = threading.Lock()
        self._key = None
        self._data = None
        self._merged = None

    def snapshot(self):
        with self._lock:
            path = self.finder(self.get_game_dir())
            player, err, mtime = None, None, None
            if path is not None:
                try:
                    st = os.stat(path)
                    key = (str(path), st.st_size, st.st_mtime_ns)
                    if key != self._key or self._data is None:
                        if st.st_size > MAX_BYTES:
                            raise errors.Refused("file is too large to be an action map")
                        with open(path, "rb") as f:                         # read-only; the game may be writing it, so a half file is just retried next time
                            raw = f.read(MAX_BYTES + 1)
                        self._data = parse(raw.decode("utf-8", "replace"))
                        self._data["mtime"] = int(st.st_mtime)
                        self._key, self._merged = key, None
                    player, mtime = self._data, self._data["mtime"]
                except (OSError, ValueError) as e:
                    log.exception("the keybind file could not be read")
                    err = errors.plain(e)
                    self._key = self._data = self._merged = None
            else:
                self._key = self._data = self._merged = None
            dflt, dstate = self.defaults.get()
            if self._merged is None or self._merged[0] is not dflt or self._merged[1] is not player:
                self._merged = (dflt, player, merge(player, dflt))
            rows = self._merged[2]
            devices = player["devices"] if player else []
            return {"found": path is not None, "error": err, "mtime": mtime, "devices": devices, "actions": rows,
                    "defaults": dstate, "total": len(rows), "count": sum(1 for r in rows if r["binds"]),
                    "changed": sum(1 for r in rows if r["changed"])}

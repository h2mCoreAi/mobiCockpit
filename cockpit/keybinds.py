"""The player's keybinds, read-only (AGENTS.md rule 2: a file on disk, never the game process).

Source: `<game folder>\\user\\client\\0\\Profiles\\default\\actionmaps.xml`, the file Star Citizen writes when the player
changes a binding. It lists only what the player CHANGED (plus their devices); the game's own defaults live inside
Data.p4k, which we never open. So this is "your bindings", not "every action in the game". Nothing is ever written.
"""
import os
import pathlib
import re
import threading
import xml.etree.ElementTree as ET

MAX_BYTES = 8 * 1024 * 1024          # the real file is about 30 KB; anything far bigger is not an action map
REL = ("user", "client", "0", "Profiles", "default", "actionmaps.xml")

KINDS = {"kb": "keyboard", "js": "joystick", "gp": "gamepad", "mo": "mouse"}
KEY_WORDS = {
    "lctrl": "Left Ctrl", "rctrl": "Right Ctrl", "lshift": "Left Shift", "rshift": "Right Shift", "lalt": "Left Alt", "ralt": "Right Alt",
    "lbracket": "[", "rbracket": "]", "semicolon": ";", "apostrophe": "'", "comma": ",", "period": ".", "slash": "/", "backslash": "\\",
    "minus": "-", "equals": "=", "grave": "`", "space": "Space", "enter": "Enter", "np_enter": "Numpad Enter", "escape": "Esc", "tab": "Tab",
    "backspace": "Backspace", "capslock": "Caps Lock", "insert": "Insert", "delete": "Delete", "home": "Home", "end": "End",
    "pgup": "Page Up", "pgdn": "Page Down", "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    "mwheel_up": "Wheel Up", "mwheel_down": "Wheel Down", "mouse1": "Mouse 1", "mouse2": "Mouse 2", "mouse3": "Mouse 3",
    "mouse4": "Mouse 4", "mouse5": "Mouse 5", "maxis_x": "Mouse X", "maxis_y": "Mouse Y",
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


def pretty_input(raw):
    """`kb1_rctrl+lbracket` -> (`keyboard`, 1, `Right Ctrl + [`); a blank input after the device prefix means unbound."""
    m = re.match(r"^([a-z]{2})(\d+)_(.*)$", raw or "")
    if not m:
        return None, 0, (raw or "").strip()
    kind, inst, rest = KINDS.get(m.group(1), m.group(1)), int(m.group(2)), m.group(3)
    if not rest.strip():
        return kind, inst, ""
    parts = []
    for tok in rest.split("+"):
        t = tok.strip()
        low = t.lower()
        if low in KEY_WORDS:
            parts.append(KEY_WORDS[low])
        elif low in AXES:
            parts.append(AXES[low])
        elif low.startswith("button"):
            parts.append("Button " + low[6:])
        elif low.startswith("hat"):
            parts.append(t[:1].upper() + t[1:])
        elif len(t) == 1:
            parts.append(t.upper())
        elif re.match(r"^f\d+$", low):
            parts.append(t.upper())
        elif re.match(r"^np_\d$", low):
            parts.append("Numpad " + t[3:])
        else:
            parts.append(t[:1].upper() + t[1:])
    return kind, inst, " + ".join(parts)


def parse(text):
    """actionmaps.xml text -> {"devices": [...], "actions": [...]}. Raises ValueError for anything that is not an action map."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise ValueError("not a readable action map file: %s" % e)
    if root.tag != "ActionMaps":
        raise ValueError("not an action map file")
    names = {}          # (kind, instance) -> product name, from <options type= instance= Product=>
    for o in root.iter("options"):
        t, i = o.get("type"), o.get("instance")
        if t and i and i.isdigit():
            prod = re.sub(r"\s*\{[0-9A-Fa-f-]{36}\}\s*", "", o.get("Product") or "").strip()
            if prod:
                names[(t, int(i))] = prod
    devices, seen = [], set()
    for (t, i), prod in sorted(names.items()):
        if (t, i) not in seen:
            seen.add((t, i)); devices.append({"kind": t, "instance": i, "name": prod})
    actions = []
    for amap in root.iter("actionmap"):
        mname = amap.get("name") or ""
        for act in amap.findall("action"):
            aname = act.get("name") or ""
            binds = []
            for rb in act.findall("rebind"):
                raw = rb.get("input") or ""
                kind, inst, text_ = pretty_input(raw)
                if not text_:
                    continue                        # "js3_ " is the game's own way of saying "cleared", nothing to show
                dev = names.get((kind, inst), "") if kind else ""
                binds.append({"kind": kind or "other", "instance": inst, "device": dev, "input": text_})
            actions.append({"map": mname, "map_label": pretty(mname), "action": aname, "label": pretty(aname), "binds": binds,
                            "cleared": not binds})
    actions.sort(key=lambda a: (a["map_label"].lower(), a["label"].lower()))
    return {"devices": devices, "actions": actions}


class Keybinds:
    """Cached, read-only view of the player's action map. `snapshot()` rereads only when the file's size or time changed."""

    def __init__(self, get_game_dir, finder=actionmaps_path):
        self.get_game_dir, self.finder = get_game_dir, finder
        self._lock = threading.Lock()
        self._key = None
        self._data = None

    def snapshot(self):
        with self._lock:
            path = self.finder(self.get_game_dir())
            if path is None:
                self._key = self._data = None
                return {"found": False, "error": None, "devices": [], "actions": [], "count": 0}
            try:
                st = os.stat(path)
                key = (str(path), st.st_size, st.st_mtime_ns)
                if key != self._key or self._data is None:
                    if st.st_size > MAX_BYTES:
                        raise ValueError("file is too large to be an action map")
                    with open(path, "rb") as f:                         # read-only; the game may be writing it, so a half file is just retried next time
                        raw = f.read(MAX_BYTES + 1)
                    data = parse(raw.decode("utf-8", "replace"))
                    data["mtime"] = int(st.st_mtime)
                    self._key, self._data = key, data
                d = self._data
            except (OSError, ValueError) as e:
                return {"found": True, "error": str(e), "devices": [], "actions": [], "count": 0}
            return {"found": True, "error": None, "mtime": d["mtime"], "devices": d["devices"], "actions": d["actions"],
                    "count": sum(1 for a in d["actions"] if a["binds"])}

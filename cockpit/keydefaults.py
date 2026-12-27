"""The game's default keybinds, read once per game build from the files on disk (AGENTS.md rule 2 / H1: files only, never the process).

Sources, both read-only:
  * `Data.p4k` entry `Data/Libs/Config/defaultProfile.xml` (CryXmlB): every action with its default keyboard / joystick / gamepad / mouse input.
  * the display names (`@ui_...` keys) from `Data/Localization/english/global.ini`: the file on disk when there is one (a text pack may have
    improved it), else the copy inside `Data.p4k`.
The result is cached as `keybind_defaults.json` next to `settings.json` (our own file, not a game file) and rebuilt when `Data.p4k` changes.
Nothing is ever written to the game folder.
"""
import logging
import os

from . import cryxml, p4k
from .gamecache import GLOBAL_INI, CachedBuild, ini_lines, ini_text, p4k_path

log = logging.getLogger(__name__)

PROFILE = "Data/Libs/Config/defaultProfile.xml"
KINDS = ("keyboard", "joystick", "gamepad", "mouse")
CACHE_NAME = "keybind_defaults.json"
VERSION = 2                                         # bump when the cached shape changes (also when gamesettings.py changes how it labels or groups, its cache uses this too)


def fingerprint(path):
    st = os.stat(path)
    return {"v": VERSION, "size": st.st_size, "mtime": st.st_mtime_ns}


def read_labels(game_dir, archive, entries, keys):
    """{lowercase key: text} for the wanted `@ui_` keys. The on-disk global.ini wins; the archive copy is the fallback."""
    text = ini_text(game_dir, archive, entries)
    out = {}
    if not text:
        return out
    for k, v in ini_lines(text):
        if k in keys:
            out[k] = v.strip().replace("\\n", " ")
    return out


def _key(ref):
    return (ref or "").lstrip("@").strip().lower()


def build(game_dir, archive=None):
    """Decode the default profile into {"maps": [{name, label, actions: [{name, label, activation, binds: {kind: [token, ...]}}]}]}."""
    archive = archive or p4k_path(game_dir)
    if archive is None:
        raise p4k.P4kError("Data.p4k not found")
    entries = p4k.find_entries(archive, [PROFILE, GLOBAL_INI])
    if PROFILE not in entries:
        raise p4k.P4kError("the default keybind profile is not in this build of the game")
    root = cryxml.parse(p4k.read_entry(archive, entries[PROFILE]))
    raw, keys = [], set()
    for am in root.iter("actionmap"):
        name = am.get("name") or ""
        keys.add(_key(am.get("UILabel")))
        acts = []
        for a in am.findall("action"):
            keys.add(_key(a.get("UILabel")))
            binds = {}
            for kind in KINDS:
                toks = []
                if a.get(kind) is not None:
                    toks.append(a.get(kind))
                toks += [c.get("input") for c in a.findall(kind) if c.get("input") is not None]     # extra binds with their own activation mode
                toks = [t.strip() for t in toks if t and t.strip()]
                if toks:
                    binds[kind] = list(dict.fromkeys(toks))
            acts.append({"name": a.get("name") or "", "ui": _key(a.get("UILabel")), "activation": a.get("activationMode") or "", "binds": binds})
        raw.append({"name": name, "ui": _key(am.get("UILabel")), "actions": acts})
    keys.discard("")
    labels = read_labels(game_dir, archive, entries, keys)
    maps = []
    for m in raw:
        acts = [{"name": a["name"], "label": labels.get(a["ui"], ""), "activation": a["activation"], "binds": a["binds"]} for a in m["actions"] if a["name"]]
        maps.append({"name": m["name"], "label": labels.get(m["ui"], ""), "actions": acts})
    return {"maps": maps, "labels_found": len(labels)}


class Defaults(CachedBuild):
    """Loads the cached defaults or builds them on a background thread (a few seconds). `get()` never blocks."""
    log = log
    failed = "the game's default keybinds or options could not be read"

    def __init__(self, get_game_dir, data_dir, builder=build, cache_name=CACHE_NAME, what="keybinds"):
        super().__init__(get_game_dir, data_dir, builder, cache_name)
        self.building = "Reading the game's default %s (a few seconds, once per game update)." % what

    def _fingerprint(self, game_dir, archive):
        return fingerprint(archive)

    def get(self):
        """(data or None, {"state": missing|building|ready|error, "message": str}); starts the build the first time it is needed."""
        return self._get()

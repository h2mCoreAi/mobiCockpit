"""The game's default keybinds, read once per game build from the files on disk (AGENTS.md rule 2 / H1: files only, never the process).

Sources, both read-only:
  * `Data.p4k` entry `Data/Libs/Config/defaultProfile.xml` (CryXmlB): every action with its default keyboard / joystick / gamepad / mouse input.
  * the display names (`@ui_...` keys) from `Data/Localization/english/global.ini`: the file on disk when there is one (a text pack may have
    improved it), else the copy inside `Data.p4k`.
The result is cached as `keybind_defaults.json` next to `settings.json` (our own file, not a game file) and rebuilt when `Data.p4k` changes.
Nothing is ever written to the game folder.
"""
import json
import logging
import os
import pathlib
import threading
import time

from . import cryxml, p4k

log = logging.getLogger(__name__)

PROFILE = "Data/Libs/Config/defaultProfile.xml"
GLOBAL_INI = "Data/Localization/english/global.ini"
KINDS = ("keyboard", "joystick", "gamepad", "mouse")
CACHE_NAME = "keybind_defaults.json"
VERSION = 2                                         # bump when the cached shape changes (also when gamesettings.py changes how it labels or groups, its cache uses this too)
RETRY_SECS = 60                                     # a failed read is tried again after this long (a file locked during a game patch is not permanent)


def p4k_path(game_dir):
    if not game_dir:
        return None
    p = pathlib.Path(game_dir) / "Data.p4k"
    return p if p.is_file() else None


def fingerprint(path):
    st = os.stat(path)
    return {"v": VERSION, "size": st.st_size, "mtime": st.st_mtime_ns}


def read_labels(game_dir, archive, entries, keys):
    """{lowercase key: text} for the wanted `@ui_` keys. The on-disk global.ini wins; the archive copy is the fallback."""
    text = None
    disk = pathlib.Path(game_dir) / "Data" / "Localization" / "english" / "global.ini"
    try:
        if disk.is_file() and disk.stat().st_size < 64 * 1024 * 1024:
            text = disk.read_bytes().decode("utf-8-sig", "replace")
    except OSError:
        text = None
    if text is None and GLOBAL_INI in entries:
        text = p4k.read_entry(archive, entries[GLOBAL_INI]).decode("utf-8-sig", "replace")
    out = {}
    if not text:
        return out
    for line in text.splitlines():
        k, sep, v = line.partition("=")
        if not sep:
            continue
        k = k.strip().lower()
        if k.endswith(",p"):
            k = k[:-2]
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


class Defaults:
    """Loads the cached defaults or builds them on a background thread (a few seconds). `state()` never blocks."""

    def __init__(self, get_game_dir, data_dir, builder=build, cache_name=CACHE_NAME, what="keybinds"):
        self.get_game_dir, self.builder, self.what = get_game_dir, builder, what
        self.cache = pathlib.Path(data_dir) / cache_name if data_dir else None
        self._lock = threading.Lock()
        self._data, self._fp, self._state, self._msg, self._thread = None, None, "idle", "", None
        self._err_t = 0.0

    def _load_cache(self, fp):
        if self.cache is None:
            return None
        try:
            d = json.loads(self.cache.read_text(encoding="utf-8"))
            return d["data"] if d.get("fp") == fp else None
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def _save_cache(self, fp, data):
        if self.cache is None:
            return
        try:
            tmp = self.cache.with_suffix(".tmp")
            tmp.write_text(json.dumps({"fp": fp, "data": data}), encoding="utf-8")
            os.replace(tmp, self.cache)
        except OSError:
            pass                                                     # a cache that cannot be written only costs a rebuild next time

    def _run(self, game_dir, archive, fp):
        try:
            data = self.builder(game_dir, archive)
            self._save_cache(fp, data)
            with self._lock:
                self._data, self._fp, self._state, self._msg = data, fp, "ready", ""
        except Exception as e:                                       # a damaged archive can raise zlib.error or struct.error: never leave the state on "building"
            log.exception("the game's default keybinds or options could not be read")
            with self._lock:
                self._failed(fp, e)

    def _failed(self, fp, e):
        """The caller holds the lock."""
        self._data, self._fp, self._state, self._msg, self._err_t = None, fp, "error", str(e) or e.__class__.__name__, time.monotonic()

    def get(self):
        """(data or None, {"state": missing|building|ready|error, "message": str}); starts the build the first time it is needed."""
        game_dir = self.get_game_dir()
        archive = p4k_path(game_dir)
        if archive is None:
            return None, {"state": "missing", "message": "Data.p4k was not found in the game folder."}
        try:
            fp = fingerprint(archive)
        except OSError:
            return None, {"state": "missing", "message": "Data.p4k could not be read."}
        with self._lock:
            if self._fp == fp and (self._state == "ready" or (self._state == "error" and time.monotonic() - self._err_t < RETRY_SECS)):
                return self._data, {"state": self._state, "message": self._msg}
            if self._state == "building" and self._fp == fp:
                return None, {"state": "building", "message": "Reading the game's default %s (a few seconds, once per game update)." % self.what}
            cached = self._load_cache(fp)
            if cached is not None:
                self._data, self._fp, self._state, self._msg = cached, fp, "ready", ""
                return cached, {"state": "ready", "message": ""}
            self._fp, self._state, self._msg = fp, "building", ""
            self._thread = threading.Thread(target=self._run, args=(game_dir, archive, fp), daemon=True)
            try:
                self._thread.start()
            except RuntimeError as e:                                 # Windows gave us no thread
                log.exception("the game's default keybinds or options could not be read")
                self._failed(fp, e)
                return None, {"state": "error", "message": self._msg}
        return None, {"state": "building", "message": "Reading the game's default %s (a few seconds, once per game update)." % self.what}

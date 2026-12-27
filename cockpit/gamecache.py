"""What the readers of the game's files share (AGENTS.md rule 2 / H1: files on disk only, never the process): the English text file, and a
loader that builds something once per game build on a background thread and keeps it as a file of our own.

Used by keydefaults.py, gamesettings.py, shipnames.py, mining.py, fpsitems.py and contractinfo.py. Not by armormesh.py (one file per shape, a
queue of requests) and not by textpack.py (it writes the text file again, so it keeps every byte of every line).
"""
import json
import os
import pathlib
import threading
import time

from . import errors, p4k

GLOBAL_INI = "Data/Localization/english/global.ini"
MAX_INI = 64 * 1024 * 1024                          # the real file is about 12 MB
RETRY_SECS = 60                                     # a failed read is tried again after this long (a file locked during a game patch is not permanent)


def p4k_path(game_dir):
    if not game_dir:
        return None
    p = pathlib.Path(game_dir) / "Data.p4k"
    return p if p.is_file() else None


def ini_path(game_dir):
    return pathlib.Path(game_dir) / "Data" / "Localization" / "english" / "global.ini" if game_dir else None


def ini_text(game_dir, archive, entries=None, limit=MAX_INI):
    """The English global.ini: the file on disk when it is a sane size (a text pack may have improved it), else the copy inside Data.p4k.
    None when neither exists. entries: what `p4k.find_entries` gave, when the caller has looked already."""
    disk = ini_path(game_dir)
    try:
        if disk and disk.is_file() and disk.stat().st_size < MAX_INI:
            return disk.read_bytes().decode("utf-8-sig", "replace")
    except OSError:
        pass
    if entries is None:
        entries = p4k.find_entries(archive, [GLOBAL_INI])
    if GLOBAL_INI in entries:
        return p4k.read_entry(archive, entries[GLOBAL_INI], limit=limit).decode("utf-8-sig", "replace")
    return None


def ini_lines(text):
    """(key, value) of every `key=value` line: the key in lowercase without its `,P` mark, the value as it stands."""
    for line in text.splitlines():
        k, sep, v = line.partition("=")
        if sep:
            k = k.strip().lower()
            yield k[:-2] if k.endswith(",p") else k, v


class CachedBuild:
    """Loads the cached result or builds it on a background thread. `_get()` never blocks. A subclass sets `log`, the two texts below and
    `_fingerprint`; a builder may put "retry": True in its result when it is usable but should be made again soon (then it is not cached)."""
    log = None
    failed = ""                                      # what errors.log says when the build fails
    building = ""                                    # what the page says while it runs
    thread_name = None

    def __init__(self, get_game_dir, data_dir, builder, cache_name):
        self.get_game_dir, self.builder = get_game_dir, builder
        self.cache = pathlib.Path(data_dir) / cache_name if data_dir else None
        self._lock = threading.Lock()
        self._data, self._fp, self._state, self._msg, self._thread = None, None, "idle", "", None
        self._err_t = 0.0

    def _fingerprint(self, game_dir, archive):
        raise NotImplementedError

    def _valid(self, data):
        return True

    def _load_cache(self, fp):
        if self.cache is None:
            return None
        try:
            d = json.loads(self.cache.read_text(encoding="utf-8"))
            return d["data"] if d.get("fp") == fp and self._valid(d["data"]) else None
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
            retry = bool(data.pop("retry", False))
            if not retry:
                self._save_cache(fp, data)
            with self._lock:
                self._data, self._fp, self._state, self._msg = data, fp, "ready", ""
                self._err_t = time.monotonic() if retry else 0.0
        except Exception as e:                                       # a damaged archive can raise zlib.error or struct.error: never leave the state on "building"
            self.log.exception(self.failed)
            with self._lock:
                self._fail(fp, e)

    def _fail(self, fp, e):
        """The caller holds the lock."""
        self._data, self._fp, self._state, self._msg, self._err_t = None, fp, "error", errors.plain(e), time.monotonic()

    def _get(self):
        """(data or None, {"state": missing|building|ready|error, "message": str}); starts the build the first time it is needed."""
        game_dir = self.get_game_dir()
        archive = p4k_path(game_dir)
        if archive is None:
            return None, {"state": "missing", "message": "Data.p4k was not found in the game folder."}
        try:
            fp = self._fingerprint(game_dir, archive)
        except OSError:
            return None, {"state": "missing", "message": "Data.p4k could not be read."}
        with self._lock:
            stale = self._state == "ready" and self._err_t and time.monotonic() - self._err_t > RETRY_SECS        # ready, but the builder asked for a retry
            if self._fp == fp and not stale and (self._state == "ready" or (self._state == "error" and time.monotonic() - self._err_t < RETRY_SECS)):
                return self._data, {"state": self._state, "message": self._msg}
            if self._state == "building" and self._fp == fp:
                return None, {"state": "building", "message": self.building}
            cached = self._load_cache(fp)
            if cached is not None:
                self._data, self._fp, self._state, self._msg, self._err_t = cached, fp, "ready", "", 0.0
                return cached, {"state": "ready", "message": ""}
            self._fp, self._state, self._msg = fp, "building", ""
            self._thread = threading.Thread(target=self._run, args=(game_dir, archive, fp), daemon=True, name=self.thread_name)
            try:
                self._thread.start()
            except RuntimeError as e:                                 # Windows gave us no thread
                self.log.exception(self.failed)
                self._fail(fp, e)
                return None, {"state": "error", "message": self._msg}
        return None, {"state": "building", "message": self.building}

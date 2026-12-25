r"""Puts our own text pack (`textpack.py`) into the game folder, and takes it out again (AGENTS.md rule 13a).

The one game text write: `Data\Localization\english\global.ini` under the LIVE / PTU folder, written only when the player presses Apply (or has ticked
"keep it current" and the game has been updated), never while StarCitizen.exe is running, with the file that was there backed up once
(`global.ini.mobicockpit-backup`). A small note next to it (`global.ini.mobicockpit-pack.json`: a hash of what we wrote, when, with which options) lets us tell
our file from anyone else's, so Restore only ever removes a file that is ours. `set_aside` (the player's "use the game's own text") renames whatever file is
there, ours or not, and deletes nothing. `user.cfg` gets the single `g_language = english` line if there is none. No network is used.
A file left by the old StarStrings updater (versions before 0.6.13, or another tool) is never kept as "the original" and never restored: it goes out of date with
every game update and shows broken text. It is renamed aside, not deleted.
Everything that touches the clock, the process list or the archive is injectable, so the tests need none of them.
"""
import hashlib
import json
import os
import pathlib
import shutil
import threading
import time

from . import gamefiles, keydefaults, textpack

NOTE_SUFFIX = ".mobicockpit-pack.json"
MAX_TEXT = 64 * 1024 * 1024
REMOVED_SUFFIX = ".mobicockpit-removed"
STARSTRINGS_MARKS = (b"StarStrings", b"MrKraken")        # both are in its login screen text; our own pack is built from Data.p4k and has neither


class TextPackError(Exception):
    pass


def ini_path(root):
    return pathlib.Path(root) / "Data" / "Localization" / "english" / "global.ini"


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def archive_stamp(archive):
    st = os.stat(archive)
    return "%d-%d" % (st.st_size, st.st_mtime_ns)


def _patiently(do, *args, tries=10, wait=0.1):
    """Windows refuses to delete or replace a file while something else (an antivirus scan of the file we just wrote) holds it: try again briefly."""
    for left in range(tries - 1, -1, -1):
        try:
            return do(*args)
        except PermissionError:
            if not left:
                raise
            time.sleep(wait)


def _aside_name(path, now):
    """A new name next to `path` for a file we move or copy out of the way; never one that already exists."""
    base = "global.ini" + REMOVED_SUFFIX + time.strftime("-%Y%m%d-%H%M%S", time.localtime(now()))
    kept, n = path.with_name(base), 1
    while kept.exists():
        n += 1
        kept = path.with_name("%s-%d" % (base, n))
    return kept


def is_starstrings(path):
    """True when the text file is a StarStrings one. An unreadable file raises: we do not guess before a write."""
    data = pathlib.Path(path).read_bytes()
    return any(mark in data for mark in STARSTRINGS_MARKS)


def write_pack(root, text, options, report, stamp, now=time.time):
    """Write the pack into `root`: backup once, temp file then swap, note beside it. Returns the note."""
    dest = ini_path(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8", "surrogateescape")          # the bytes textpack.build could not decode go back as they were
    if len(data) > MAX_TEXT:
        raise TextPackError("the generated text is unreasonably large")
    backup = dest.with_name(dest.name + gamefiles.BACKUP_SUFFIX)
    if backup.exists() and is_starstrings(backup):
        _patiently(os.rename, backup, _aside_name(dest, now))
    if file_state(root) == "other":                       # never back up our own earlier pack as if it were the original
        # the first file replaced is the backup; a later one that is not ours (another tool, or edited by hand) is kept too,
        # and a StarStrings file is only ever kept aside
        shutil.copy2(dest, _aside_name(dest, now) if backup.exists() or is_starstrings(dest) else backup)
    tmp = dest.with_name(dest.name + ".mobicockpit-tmp")
    try:
        tmp.write_bytes(data)
        _patiently(os.replace, tmp, dest)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    note = {"sha256": _sha(data), "at": now(), "stamp": stamp, "options": options, "report": report}
    note_path = dest.with_name(dest.name + NOTE_SUFFIX)
    ntmp = note_path.with_name(note_path.name + ".tmp")
    ntmp.write_text(json.dumps(note), encoding="utf-8")
    _patiently(os.replace, ntmp, note_path)
    return note


def read_note(root):
    try:
        n = json.loads(ini_path(root).with_name("global.ini" + NOTE_SUFFIX).read_text(encoding="utf-8"))
        return n if isinstance(n, dict) else None
    except (OSError, ValueError):
        return None


_hashes = {}          # path -> (size, mtime_ns, sha256): the page asks for the state every 1.5 s and the file is 11 MB


def file_state(root, cached=False):
    """'ours' (the file is the one we wrote), 'other' (a file we did not write), or 'none'. `cached` (status display only, never before a write or a
    delete) reuses the last hash while the file's size and time are unchanged."""
    dest = ini_path(root)
    if not dest.is_file():
        return "none"
    note = read_note(root)
    if not note:
        return "other"
    try:
        st = dest.stat()
        hit = _hashes.get(str(dest)) if cached else None
        if hit is None or hit[:2] != (st.st_size, st.st_mtime_ns):
            hit = _hashes[str(dest)] = (st.st_size, st.st_mtime_ns, _sha(dest.read_bytes()))
        return "ours" if hit[2] == note.get("sha256") else "other"
    except OSError:
        return "other"


def restore(root, now=time.time):
    """Take our pack out: put the backup back, or delete the file when there was none. Only when the file is ours. Returns a message."""
    dest = ini_path(root)
    state = file_state(root)
    if state == "none":
        return "nothing to restore"
    if state == "other":
        raise TextPackError("the text file in the game folder is not ours (another tool changed it); nothing was touched")
    backup = dest.with_name(dest.name + gamefiles.BACKUP_SUFFIX)
    old = backup.exists() and is_starstrings(backup)
    if old:
        _patiently(os.rename, backup, _aside_name(dest, now))
    if backup.exists():
        _patiently(os.replace, backup, dest)
        msg = "restored the file that was there before"
    else:
        _patiently(dest.unlink)
        msg = "removed our file; the game uses its own text again"
        if old:
            msg += " (the old StarStrings backup was set aside, not restored)"
    try:
        _patiently(dest.with_name(dest.name + NOTE_SUFFIX).unlink)
    except OSError:
        pass
    return msg


def set_aside(root, now=time.time):
    """The player wants the game's own text: rename whatever text file is there (ours or not) so the game no longer reads it. An older backup is
    renamed too, so a later Restore cannot bring it back. Nothing is deleted except our note."""
    dest = ini_path(root)
    if not dest.is_file():
        return "nothing to remove"
    kept = _aside_name(dest, now)
    _patiently(os.rename, dest, kept)
    backup = dest.with_name(dest.name + gamefiles.BACKUP_SUFFIX)
    if backup.exists():
        _patiently(os.rename, backup, _aside_name(dest, now))
    try:
        _patiently(dest.with_name(dest.name + NOTE_SUFFIX).unlink)
    except OSError:
        pass
    return "the game uses its own text now; the old file is kept as %s" % kept.name


def clean_store(raw):
    """The saved state made safe: 'keep' (rebuild after a game update), 'language' (add the user.cfg line), the rule ticks."""
    raw = raw if isinstance(raw, dict) else {}
    out = {"keep": raw.get("keep") is True, "language": raw.get("language") is not False, "options": clean_options(raw.get("options"))}
    return out


def clean_options(raw):
    raw = raw if isinstance(raw, dict) else {}
    return dict(textpack.clean_options(raw), contract_debug=raw.get("contract_debug") is True)


class TextPack:
    """Builds and applies the pack on a background thread and keeps the status the page reads. `store` is the dict the caller saves."""

    def __init__(self, get_game_dir, store, save, running=gamefiles.game_running_strict, builder=None):
        self.get_game_dir, self.store, self.save, self.running = get_game_dir, store, save, running
        self.builder = builder or textpack.build
        self.lock = threading.Lock()
        self.status = {"state": "idle", "message": "", "report": None, "at": None}

    def _roots(self):
        return gamefiles.channel_roots(self.get_game_dir())

    def snapshot(self):
        with self.lock:
            s = dict(self.status)
        s["game_running"] = bool(self.running())
        s["keep"], s["language"] = self.store.get("keep") is True, self.store.get("language") is not False
        s["options"] = dict(self.store.get("options") or {})
        ch = {}
        for name, root in self._roots():
            state, arch = file_state(root, cached=True), keydefaults.p4k_path(root)
            if arch is None and state == "none":
                continue                                        # a left-over channel folder with no game in it
            note = read_note(root) if state == "ours" else None
            stale = None
            try:
                stale = bool(note and arch and note.get("stamp") != archive_stamp(arch))
            except OSError:
                pass
            ch[name] = {"file": state, "stale": stale, "at": note.get("at") if note else None, "report": note.get("report") if note else None}
        s["channels"] = ch
        return s

    def _set(self, **kw):
        with self.lock:
            self.status.update(kw, at=time.time())
            return dict(self.status)

    def start(self, action, options=None, only_ours=False):
        """action: 'preview' (build, write nothing), 'apply', 'restore' or 'remove'. Returns the status (state 'running' or 'refused')."""
        with self.lock:
            if self.status["state"] == "running":
                return dict(self.status)
            self.status.update(state="running", message="Starting...", report=None, at=time.time())      # claimed under the lock: two requests cannot both start
        if options is not None:
            self.store["options"] = clean_options(options)
            self.save()
        if action != "preview" and self.running():
            return self._set(state="refused", message="Star Citizen is running, or that could not be checked. Close the game first: its files are in use.", report=None)
        roots = self._roots()
        if only_ours:
            roots = [(n, r) for n, r in roots if file_state(r) == "ours"]
        if not roots:
            return self._set(state="refused", message="Set the game folder first (General, Game folder).", report=None)
        self._set(state="running", message={"preview": "Building a preview...", "apply": "Building the text pack...", "restore": "Restoring...", "remove": "Removing..."}.get(action, "Working..."), report=None)
        threading.Thread(target=self._run, args=(action, roots), daemon=True, name="textpack").start()
        return self.snapshot()

    def _one(self, action, root, opts):
        """One channel. Returns what to show for it, or None when the folder holds no game."""
        if action == "restore":
            return restore(root)
        if action == "remove":
            return set_aside(root)
        arch = keydefaults.p4k_path(root)
        if arch is None:
            return None
        stamp = archive_stamp(arch)                            # before the build: a game update during it leaves the pack marked old
        text, report = self.builder(arch, opts)
        if action == "apply":
            if self.running():                                 # the game started while we were building: stop before touching a file
                raise TextPackError("Star Citizen started; nothing was changed")
            write_pack(root, text, opts, report, stamp)
            if self.store.get("language", True):
                gamefiles.ensure_language_line(root)
        return report

    def _run(self, action, roots):
        try:
            opts = dict(self.store.get("options") or {})
            done, failed = {}, {}
            for name, root in roots:                           # one channel's failure must not stop the other
                try:
                    got = self._one(action, root, opts)
                    if got is not None:
                        done[name] = got
                except Exception as e:
                    failed[name] = (str(e) or type(e).__name__)[:200]
            if not done and not failed:
                return self._set(state="error", message="Data.p4k was not found in the game folder.", report=None)
            problems = "; ".join("%s: %s" % kv for kv in failed.items())
            if action in ("restore", "remove"):
                msg, report = "; ".join("%s: %s" % kv for kv in list(done.items()) + list(failed.items())), None
            else:
                report = next(iter(done.values()), None)
                msg = ("Preview ready (nothing was written)." if action == "preview" else "Text pack written (%s). Start the game to see it." % ", ".join(done)) if done else ""
                if action == "apply":
                    for name, root in roots:
                        lang = gamefiles.language_of(root) if name in done else "english"
                        if lang != "english":
                            msg += " %s: user.cfg %s, so the game may not load it." % (name, "has no g_language = english line" if lang is None else "sets another language")
                if problems:
                    msg = (msg + " Failed: " + problems).strip()
            self._set(state="error" if failed else "done", message=msg, report=report)
        except Exception as e:                               # never leave the page waiting on a thread that died
            self._set(state="error", message=(str(e) or type(e).__name__)[:200], report=None)

    def refresh_if_stale(self):
        """At app start: rebuild when 'keep' is ticked and the game was updated since we wrote the pack (never while the game runs)."""
        if not self.store.get("keep") or self.running():
            return False
        for _, root in self._roots():
            note = read_note(root)
            arch = keydefaults.p4k_path(root)
            try:
                if note and file_state(root) == "ours" and arch and note.get("stamp") != archive_stamp(arch):
                    self.start("apply", only_ours=True)
                    return True
            except OSError:
                continue
        return False

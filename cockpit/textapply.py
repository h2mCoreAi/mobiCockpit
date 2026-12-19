r"""Puts our own text pack (`textpack.py`) into the game folder, and takes it out again (AGENTS.md rule 13a).

The one game-file write, the same narrow one rule 13 already allows for StarStrings: `Data\Localization\english\global.ini` under the LIVE / PTU folder,
written only when the player presses Apply (or has ticked "keep it current" and the game has been updated), never while StarCitizen.exe is running,
with the file that was there backed up once (`global.ini.mobicockpit-backup`, shared with the StarStrings updater so the first original is kept). A small
note next to it (`global.ini.mobicockpit-pack.json`: a hash of what we wrote, when, with which options) lets us tell our file from anyone else's, so Restore
only ever removes a file that is ours. `user.cfg` gets the single `g_language = english` line if there is none, as in rule 13. No network is used.
Everything that touches the clock, the process list or the archive is injectable, so the tests need none of them.
"""
import hashlib
import json
import os
import pathlib
import shutil
import threading
import time

from . import keydefaults, starstrings, textpack

NOTE_SUFFIX = ".mobicockpit-pack.json"
MAX_TEXT = 64 * 1024 * 1024


def ini_path(root):
    return pathlib.Path(root) / "Data" / "Localization" / "english" / "global.ini"


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def archive_stamp(archive):
    st = os.stat(archive)
    return "%d-%d" % (st.st_size, st.st_mtime_ns)


def write_pack(root, text, options, report, stamp, now=time.time):
    """Write the pack into `root`: backup once, temp file then swap, note beside it. Returns the note."""
    dest = ini_path(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    if len(data) > MAX_TEXT:
        raise starstrings.StarStringsError("the generated text is unreasonably large")
    backup = dest.with_name(dest.name + starstrings.BACKUP_SUFFIX)
    if dest.exists() and not backup.exists() and file_state(root) != "ours":      # never back up our own earlier pack as if it were the original
        shutil.copy2(dest, backup)
    tmp = dest.with_name(dest.name + ".mobicockpit-tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, dest)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    note = {"sha256": _sha(data), "at": now(), "stamp": stamp, "options": options, "report": report}
    note_path = dest.with_name(dest.name + NOTE_SUFFIX)
    ntmp = note_path.with_name(note_path.name + ".tmp")
    ntmp.write_text(json.dumps(note), encoding="utf-8")
    os.replace(ntmp, note_path)
    return note


def read_note(root):
    try:
        n = json.loads(ini_path(root).with_name("global.ini" + NOTE_SUFFIX).read_text(encoding="utf-8"))
        return n if isinstance(n, dict) else None
    except (OSError, ValueError):
        return None


def file_state(root):
    """'ours' (the file is the one we wrote), 'other' (a file we did not write), or 'none'."""
    dest = ini_path(root)
    if not dest.is_file():
        return "none"
    note = read_note(root)
    try:
        if note and _sha(dest.read_bytes()) == note.get("sha256"):
            return "ours"
    except OSError:
        pass
    return "other"


def restore(root):
    """Take our pack out: put the backup back, or delete the file when there was none. Only when the file is ours. Returns a message."""
    dest = ini_path(root)
    state = file_state(root)
    if state == "none":
        return "nothing to restore"
    if state == "other":
        raise starstrings.StarStringsError("the text file in the game folder is not ours (another tool changed it); nothing was touched")
    backup = dest.with_name(dest.name + starstrings.BACKUP_SUFFIX)
    if backup.exists():
        os.replace(backup, dest)
        msg = "restored the file that was there before"
    else:
        dest.unlink()
        msg = "removed our file; the game uses its own text again"
    try:
        dest.with_name(dest.name + NOTE_SUFFIX).unlink()
    except OSError:
        pass
    return msg


def clean_store(raw):
    """The saved state made safe: 'enabled' (own pack replaces the StarStrings updater), 'keep' (rebuild after a game update), the rule ticks."""
    raw = raw if isinstance(raw, dict) else {}
    out = {"enabled": raw.get("enabled") is True, "keep": raw.get("keep") is True, "language": raw.get("language") is not False,
           "options": textpack.clean_options(raw.get("options"))}
    out["options"]["contract_debug"] = isinstance(raw.get("options"), dict) and raw["options"].get("contract_debug") is True
    return out


class TextPack:
    """Builds and applies the pack on a background thread and keeps the status the page reads. `store` is the dict the caller saves."""

    def __init__(self, get_game_dir, store, save, running=starstrings.game_running, builder=None, other_busy=lambda: False):
        self.get_game_dir, self.store, self.save, self.running, self.other_busy = get_game_dir, store, save, running, other_busy
        self.builder = builder or textpack.build
        self.lock = threading.Lock()
        self.status = {"state": "idle", "message": "", "report": None, "at": None}

    def _roots(self):
        return starstrings.channel_roots(self.get_game_dir())

    def snapshot(self):
        with self.lock:
            s = dict(self.status)
        s["game_running"] = bool(self.running())
        s["enabled"], s["keep"], s["language"] = self.store.get("enabled") is True, self.store.get("keep") is True, self.store.get("language") is not False
        s["options"] = dict(self.store.get("options") or {})
        ch = {}
        for name, root in self._roots():
            note = read_note(root)
            arch = keydefaults.p4k_path(root)
            stale = None
            try:
                stale = bool(note and arch and note.get("stamp") != archive_stamp(arch))
            except OSError:
                pass
            ch[name] = {"file": file_state(root), "stale": stale, "at": note.get("at") if note else None, "report": note.get("report") if note else None}
        s["channels"] = ch
        return s

    def _set(self, **kw):
        with self.lock:
            self.status.update(kw, at=time.time())
            return dict(self.status)

    def start(self, action, options=None, only_ours=False):
        """action: 'preview' (build, write nothing), 'apply' or 'restore'. Returns the status (state 'running' or 'refused')."""
        with self.lock:
            if self.status["state"] == "running":
                return dict(self.status)
            self.status.update(state="running", message="Starting...", report=None, at=time.time())      # claimed under the lock: two requests cannot both start
        if options is not None:
            self.store["options"] = dict(textpack.clean_options(options), contract_debug=bool(isinstance(options, dict) and options.get("contract_debug") is True))
            self.save()
        if action in ("apply", "restore") and self.running():
            return self._set(state="refused", message="Star Citizen is running. Close it first: its files are in use.", report=None)
        if action == "apply" and self.other_busy():
            return self._set(state="refused", message="The StarStrings updater is working right now. Try again in a moment.", report=None)
        roots = self._roots()
        if only_ours:
            roots = [(n, r) for n, r in roots if file_state(r) == "ours"]
        if not roots:
            return self._set(state="refused", message="Set the game folder first (General, Game folder).", report=None)
        self._set(state="running", message={"preview": "Building a preview...", "apply": "Building the text pack...", "restore": "Restoring..."}.get(action, "Working..."), report=None)
        threading.Thread(target=self._run, args=(action, roots), daemon=True, name="textpack").start()
        return self.snapshot()

    def _run(self, action, roots):
        try:
            opts = dict(self.store.get("options") or {})
            reports = {}
            for name, root in roots:
                if action == "restore":
                    try:
                        reports[name] = restore(root)
                    except starstrings.StarStringsError as e:       # one channel's refusal must not stop the other
                        reports[name] = str(e)
                    continue
                arch = keydefaults.p4k_path(root)
                if arch is None:
                    raise starstrings.StarStringsError("Data.p4k was not found in the %s folder" % name)
                text, report = self.builder(arch, opts)
                if action == "apply":
                    if self.running():                       # the game started while we were building: stop before touching a file
                        raise starstrings.StarStringsError("Star Citizen started; nothing was changed")
                    write_pack(root, text, opts, report, archive_stamp(arch))
                    if self.store.get("language", True):
                        starstrings.ensure_language_line(root)
                reports[name] = report
            first = next(iter(reports.values()), None)
            msg = {"preview": "Preview ready (nothing was written).", "apply": "Text pack written. Start the game to see it.", "restore": "Restored."}[action]
            if action == "restore":
                msg = "; ".join("%s: %s" % kv for kv in reports.items())
            self._set(state="done", message=msg, report=first if action != "restore" else None)
        except Exception as e:                               # never leave the page waiting on a thread that died
            self._set(state="error", message=(str(e) or type(e).__name__)[:200], report=None)

    def refresh_if_stale(self):
        """At app start: rebuild when 'keep' is ticked and the game was updated since we wrote the pack (never while the game runs)."""
        if not (self.store.get("enabled") and self.store.get("keep")) or self.running():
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

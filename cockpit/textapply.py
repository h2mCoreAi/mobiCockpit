r"""Puts our own text pack (`textpack.py`) into the game folder, and takes it out again (AGENTS.md rule 13a).

The one game text write: `Data\Localization\english\global.ini` under the LIVE / PTU folder, written only when the player presses Apply (or has ticked
"keep it current" and the game has been updated), never while StarCitizen.exe is running, with the file that was there backed up once
(`global.ini.mobicockpit-backup`). A small note next to it (`global.ini.mobicockpit-pack.json`: a hash of what we wrote, when, with which options) lets us tell
our file from anyone else's, so Restore only ever removes a file that is ours. The note is written before the swap, so a crash at any point leaves a file we recognize. `set_aside` (the player's "use the game's own text") renames whatever file is
there, ours or not, and deletes nothing. `user.cfg` gets the single `g_language = english` line if there is none. The only network use is
`starstrings.py`, when StarStrings is ticked as the base.
A file left by the old StarStrings updater (versions before 0.6.13, or another tool) is never kept as "the original" and never restored: it goes out of date with
every game update and shows broken text. It is renamed aside, not deleted.
Everything that touches the clock, the process list or the archive is injectable, so the tests need none of them.
"""
import hashlib
import json
import logging
import os
import pathlib
import threading
import time

from . import errors, gamefiles, keydefaults, optionedit, store, textpack
from .store import patiently as _patiently

log = logging.getLogger(__name__)

NOTE_SUFFIX = ".mobicockpit-pack.json"
MAX_TEXT = 64 * 1024 * 1024
CHECK_EVERY = 6 * 3600                                    # seconds between looks for a newer StarStrings
REMOVED_SUFFIX = ".mobicockpit-removed"
STARSTRINGS_MARKS = (b"StarStrings", b"MrKraken")        # both are in its login screen text. A pack of ours based on it has them too: ask whose file it is (`_look`) first


class TextPackError(errors.OwnWords):
    pass


def ini_path(root):
    return pathlib.Path(root) / "Data" / "Localization" / "english" / "global.ini"


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def archive_stamp(archive):
    st = os.stat(archive)
    return "%d-%d" % (st.st_size, st.st_mtime_ns)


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


def game_build(root):
    """(branch, change number) of the installed game from its `build_manifest.id`, or None."""
    try:
        d = json.loads((pathlib.Path(root) / "build_manifest.id").read_text(encoding="utf-8"))["Data"]
        return str(d["Branch"]), str(d["RequestedP4ChangeNum"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write_pack(root, text, options, report, stamp, now=time.time, running=lambda: False, starstrings=None):
    """Write the pack into `root`: backup once, temp file, note, then the swap. Returns the note.

    A crash at any point leaves one of these, and each is recognized the next time: the old file with the old note; the old file with the new note (which
    also names our earlier pack by its hash, in `before`); the new file with the new note. A failure takes back the note and the copy it made."""
    dest = ini_path(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8", "surrogateescape")          # the bytes textpack.build could not decode go back as they were
    if len(data) > MAX_TEXT:
        raise TextPackError("the generated text is unreasonably large")
    if store.read_only(dest):
        raise TextPackError("global.ini is marked read-only, so it was left alone. Clear that mark in the file's Properties and try again")
    for left in dest.parent.glob("global.ini.mobicockpit-*.tmp"):          # half-written copies of a run that was cut off
        try:
            left.unlink()
        except OSError:
            pass
    state, sha, note_damaged = _look(root)
    backup = dest.with_name(dest.name + gamefiles.BACKUP_SUFFIX)
    if backup.exists() and is_starstrings(backup):
        _patiently(os.rename, backup, _aside_name(dest, now))
    copy = None
    if state == "other" and not (backup.exists() and _sha(_patiently(backup.read_bytes)) == sha):       # (an apply that was cut off has made the backup already)
        # never back up our own earlier pack as if it were the original. The first file replaced is the backup; a later one that is not ours
        # (another tool, or edited by hand) is kept too. A StarStrings file is only ever kept aside, and so is one beside a damaged note: it may be ours
        copy = _aside_name(dest, now) if backup.exists() or note_damaged or is_starstrings(dest) else backup
        store.copy_file(dest, copy)
    note_path = dest.with_name(dest.name + NOTE_SUFFIX)
    old_note = _patiently(note_path.read_bytes) if note_path.exists() else None
    note = {"sha256": _sha(data), "at": now(), "stamp": stamp, "options": options, "report": report, "starstrings": starstrings}

    def ready():                                          # the pack is safely on the disk beside the old file
        if running():
            raise TextPackError("Star Citizen started; nothing was changed")
        store.write_file(note_path, json.dumps(dict(note, pending=True, before=sha if state == "ours" else None)).encode("utf-8"))
    try:
        store.write_file(dest, data, ".mobicockpit-tmp", tries=10, before=ready)
    except BaseException:
        try:
            if old_note is not None:
                store.write_file(note_path, old_note)
            else:
                note_path.unlink(missing_ok=True)
            if copy is not None:
                copy.unlink(missing_ok=True)
        except OSError:                                   # harmless: the note knows both files, and the copy is a true one
            log.exception("the text pack could not be tidied up after a failed write")
        raise
    try:
        store.write_file(note_path, json.dumps(note).encode("utf-8"))
    except OSError:                                       # the pack is in and the note already names it; it only looks out of date
        log.exception("the text pack note could not be finished")
    return note


def read_note(root):
    try:
        n = json.loads(ini_path(root).with_name("global.ini" + NOTE_SUFFIX).read_text(encoding="utf-8"))
        return n if isinstance(n, dict) else None
    except (OSError, ValueError):
        return None


def _look(root):
    """(state, hash of the file or None, whether our note is damaged), for a decision before a write: raises when something cannot be read, never guesses."""
    dest = ini_path(root)
    try:
        sha = _sha(_patiently(dest.read_bytes))
    except FileNotFoundError:
        return "none", None, False
    try:
        raw = _patiently(dest.with_name(dest.name + NOTE_SUFFIX).read_bytes)
    except FileNotFoundError:
        return "other", sha, False
    try:
        note = json.loads(raw.decode("utf-8"))
    except ValueError:
        note = None
    if not isinstance(note, dict):
        return "other", sha, True
    return "ours" if _is_ours(note, sha) else "other", sha, False


def _is_ours(note, sha):
    """The pack the note is about, or the earlier one an apply was about to replace when it was cut off."""
    return sha in (note.get("sha256"), note.get("before"))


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
        return "ours" if _is_ours(note, hit[2]) else "other"
    except OSError:
        return "other"


def _old(note, archive):
    """The pack was made from another game build, or its apply was cut off (then the note may be about a pack that never got there)."""
    return bool(note.get("pending")) or note.get("stamp") != archive_stamp(archive)


def restore(root, now=time.time):
    """Take our pack out: put the backup back, or delete the file when there was none. Only when the file is ours. Returns a message."""
    dest = ini_path(root)
    state = _look(root)[0]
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
    """The saved state made safe: 'keep' (rebuild after a game update), 'language' (add the user.cfg line), 'starstrings' (use it as the base), the rule ticks.
    StarStrings is ticked at first (nothing is fetched before Apply or Preview), except for a player whose pack was already kept current without it: the app
    must not start downloading for them unasked."""
    raw = raw if isinstance(raw, dict) else {}
    out = {"keep": raw.get("keep") is True, "language": raw.get("language") is not False, "options": clean_options(raw.get("options"))}
    out["starstrings"] = raw["starstrings"] is True if "starstrings" in raw else not out["keep"]
    return out


def clean_options(raw):
    raw = raw if isinstance(raw, dict) else {}
    return dict(textpack.clean_options(raw), contract_debug=raw.get("contract_debug") is True)


class TextPack:
    """Builds and applies the pack on a background thread and keeps the status the page reads. `store` is the dict the caller saves."""

    def __init__(self, get_game_dir, store, save, running=gamefiles.game_running_strict, builder=None, source=None, now=time.time):
        self.get_game_dir, self.store, self.save, self.running = get_game_dir, store, save, running
        self.builder = builder or textpack.build
        self.source, self.now, self.looked, self.tried = source, now, None, None              # source: starstrings.StarStrings, or None for no StarStrings at all
        self.lock = threading.Lock()
        self.status = {"state": "idle", "message": "", "report": None, "at": None}

    def _roots(self):
        return gamefiles.channel_roots(self.get_game_dir())

    def snapshot(self):
        with self.lock:
            s = dict(self.status)
        s["game_running"] = gamefiles.running_shown(self.running)
        s["keep"], s["language"] = self.store.get("keep") is True, self.store.get("language") is not False
        s["options"], s["starstrings"] = dict(self.store.get("options") or {}), self._wants_starstrings()
        ch = {}
        for name, root in self._roots():
            state, arch = file_state(root, cached=True), keydefaults.p4k_path(root)
            if arch is None and state == "none":
                continue                                        # a left-over channel folder with no game in it
            note = read_note(root) if state == "ours" else None
            stale = None
            try:
                stale = bool(note and arch and _old(note, arch))
            except OSError:
                pass
            ch[name] = {"file": state, "stale": stale, "at": note.get("at") if note else None, "report": note.get("report") if note else None}
        s["channels"] = ch
        return s

    def _wants_starstrings(self):
        return self.source is not None and self.store.get("starstrings") is True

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
        try:
            refused = self._begin(action, options, only_ours)
        except Exception as e:                                 # or the page would show "running" until a restart
            log.exception("the text pack job could not start")
            return self._set(state="error", message=errors.plain(e), report=None)
        return refused or self.snapshot()

    def _begin(self, action, options, only_ours):
        """Start the job, or return the status that says why not."""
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
        threading.Thread(target=self._run, args=(action, roots, only_ours), daemon=True, name="textpack").start()
        return None

    def _still_closed(self):
        """Looked at again right before each write: the game may have started since the button was pressed."""
        if self.running():
            raise TextPackError("Star Citizen started; nothing was changed")

    def _one(self, action, name, root, opts, only_ours=False):
        """One channel. Returns what to show for it, or None when the folder holds no game."""
        if action == "restore":
            self._still_closed()
            return restore(root)
        if action == "remove":
            self._still_closed()
            return set_aside(root)
        arch = keydefaults.p4k_path(root)
        if arch is None:
            return None
        stamp = archive_stamp(arch)                            # before the build: a game update during it leaves the pack marked old
        extra, version, note = {}, None, ""
        if self._wants_starstrings():
            base, version, note = self.source.get(name)
            if base is None and only_ours and (read_note(root) or {}).get("starstrings"):      # nobody asked for this run: keep the fuller pack that is there
                raise TextPackError("StarStrings could not be downloaded; the text pack was left as it is")
            if base is not None:
                extra = {"base": base, "game_build": game_build(root)}
        text, report = self.builder(arch, opts, **extra)
        if extra and not report.get("starstrings"):
            note = "The StarStrings file does not fit this game version, so only mobiCockpit's own changes are in."
        elif extra and not report.get("same_build"):
            note = (note + " StarStrings is for another game version: only its texts that still fit were used.").strip()
        if note:
            report["note"] = note
        if action == "apply":
            self._still_closed()                               # the build takes a while
            write_pack(root, text, opts, report, stamp, running=self.running, starstrings=version)
            if self.store.get("language", True):
                try:
                    optionedit.ensure_language_line(root, self.running)
                except (OSError, optionedit.EditError):                                # the pack is in; the message says that the line is missing
                    log.exception("the language line could not be added to user.cfg")
        return report

    def _run(self, action, roots, only_ours=False):
        try:
            opts = dict(self.store.get("options") or {})
            done, failed = {}, {}
            for name, root in roots:                           # one channel's failure must not stop the other
                try:
                    got = self._one(action, name, root, opts, only_ours)
                    if got is not None:
                        done[name] = got
                except Exception as e:
                    if not isinstance(e, TextPackError):       # those are our own refusals, shown to the player
                        log.exception("the text pack job failed for one game folder")
                    failed[name] = errors.plain(e)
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
                for n, r in done.items():
                    if r.get("note"):
                        msg += " %s: %s" % (n, r["note"])
                if problems:
                    msg = (msg + " Failed: " + problems).strip()
            self._set(state="error" if failed else "done", message=msg, report=report)
        except Exception as e:                               # never leave the page waiting on a thread that died
            log.exception("the text pack job failed")
            self._set(state="error", message=errors.plain(e), report=None)

    def _newer(self, name, note):
        """StarStrings has another file than the one the pack was made from. No answer from GitHub means no."""
        try:
            have = note.get("starstrings")
            if self.source.newest(name)["version"] == have:
                return False
            return self.source.get(name)[1] not in (None, have)          # fetched now, so that a download that fails does not rebuild the same pack again
        except Exception:
            log.exception("StarStrings could not be checked for a newer version")
            return False

    def refresh_if_stale(self):
        """At app start and every half hour: rebuild when 'keep' is ticked and the game was updated since we wrote the pack, or (looked up at most every
        six hours) StarStrings has a newer file than the one in it. Never while the game runs."""
        if not self.store.get("keep") or self.running():
            return False
        if self.status["state"] == "error" and self.tried is not None and self.now() - self.tried < CHECK_EVERY:
            return False                                       # the last rebuild failed: not again every half hour
        look = self._wants_starstrings() and (self.looked is None or self.now() - self.looked >= CHECK_EVERY)
        if look:
            self.looked = self.now()
        for name, root in self._roots():
            note = read_note(root)
            arch = keydefaults.p4k_path(root)
            try:
                if note and arch and file_state(root) == "ours" and (_old(note, arch) or (look and self._newer(name, note))):
                    self.tried = self.now()
                    self.start("apply", only_ours=True)
                    return True
            except OSError:
                continue
        return False

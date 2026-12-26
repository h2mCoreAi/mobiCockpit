r"""Editing the game's options (owner, 2026-12-21; AGENTS.md rule 2, update 2026-12-21). The ONE writer of the player's own `attributes.xml` and `user.cfg`.

Required by the rule, all of it here: off by default (setting `options_edit`); loopback only (web.py); refused while StarCitizen.exe is in the process list (a read-only look,
checked again right before the write); only the one entry the player just changed, never any other line; a timestamped backup next to the file before every write, and a
restore; the file read back and checked to differ from the old one in that entry only, before and after; a temp file then an atomic swap; every change logged (names and
values, never a secret). A name that looks like a secret is refused. Nothing but the two files is written (and our own `.bak` copies next to them).
Nothing here opens the game process (H1): the process list is only read.
"""
import logging
import math
import os
import pathlib
import re
import stat
import threading
import time
from xml.sax.saxutils import quoteattr

from . import errors, gamefiles, gamesettings as gs, optionlist, store

log = logging.getLogger(__name__)

KEEP = 30                                          # backups kept per file; older ones of OURS are removed
MAX_VALUE = 200
TMP = ".mobicockpit.tmp"
FILES = {"attributes": lambda gd: gs.attributes_file(gd), "cfg": lambda gd: (pathlib.Path(gd) / "user.cfg") if gd else None}
_CVAR = re.compile(r"^[A-Za-z0-9_.]{1,100}$")
_NAME = re.compile(r"^[A-Za-z0-9_ ./-]{1,100}$")
_BAK = re.compile(r"^(attributes\.xml|user\.cfg)\.mobicockpit-(\d{8}-\d{6})(?:-(\d+))?\.bak$")
LOG_BYTES = 1024 * 1024                            # then options.log moves to options.log.1
SHOWN = 10                                         # backups the page gets


WRITE_LOCK = threading.Lock()                      # one for the whole app: the text pack adds its line to the same user.cfg


class EditError(errors.OwnWords):
    pass


def _age(name):
    """Sorts the names of our backups from old to new: the time in the name, then the number added within the same second."""
    m = _BAK.match(name)
    return m.group(2), int(m.group(3) or 0), name


def read_text(path):
    """(text, bom) of a file that is strictly UTF-8; anything else is refused so the rest of the file is never rewritten differently."""
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        return raw[3:].decode("utf-8") if bom else raw.decode("utf-8"), bom
    except UnicodeDecodeError:
        raise EditError("The file is not plain UTF-8 text, so it is left alone.")


def _bad_value(v):
    return not isinstance(v, str) or len(v) > MAX_VALUE or any(ord(c) < 32 or ord(c) == 127 for c in v)


def _number(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def edit_attributes(text, name, value):
    """attributes.xml text with ONE entry set. Returns (new text, old value or None). Only that tag is touched."""
    tags = [m for m in re.finditer(r"""<Attr\b(?:"[^"]*"|'[^']*'|[^>"'])*>""", text) if re.search(r'\bname=("|\')%s\1' % re.escape(name), m.group(0))]
    if len(tags) > 1:
        raise EditError("the file lists this option more than once")
    q = quoteattr(value)
    if tags:
        m = tags[0]
        old = re.search(r'\bvalue=("|\')(.*?)\1', m.group(0))
        tag = m.group(0)
        new_tag = re.sub(r'\bvalue=("|\').*?\1', lambda _: "value=" + q, tag, count=1) if old else re.sub(r"\s*/?>$", lambda x: " value=%s%s" % (q, x.group(0).lstrip()), tag, count=1)
        return text[:m.start()] + new_tag + text[m.end():], (old.group(2) if old else None)
    end = text.rfind("</Attributes>")
    if end < 0:
        raise EditError("this is not an attributes file")
    nl = "\r\n" if "\r\n" in text else "\n"
    return text[:end] + " <Attr name=%s value=%s/>%s" % (quoteattr(name), q, nl) + text[end:], None


def edit_cfg(text, name, value):
    """user.cfg text with ONE cvar set (the first line that sets it, else a new last line). Returns (new text, old value or None)."""
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split("\n")
    for i, line in enumerate(lines):
        t = line.strip()
        if not t or t.startswith(("--", ";", "//", "#")):
            continue
        k, sep, v = t.partition("=")
        if sep and k.strip().lower() == name.lower():
            cr = "\r" if line.endswith("\r") else ""
            lead = line[:len(line) - len(line.lstrip())]
            lines[i] = "%s%s = %s%s" % (lead, k.strip(), value, cr)
            return "\n".join(lines), v.strip()
    body = text if not text or text.endswith("\n") else text + nl
    return body + "%s = %s%s" % (name, value, nl), None


class OptionEditor:
    def __init__(self, get_game_dir, get, put, rows, log_path=None, running=gamefiles.game_running_strict, clock=time.time):
        self.get_game_dir, self.get, self.put, self.rows, self.log_path, self.running, self.clock = get_game_dir, get, put, rows, log_path, running, clock
        self.lock = WRITE_LOCK

    # ---- what the page may show
    def enabled(self):
        return bool(self.get("options_edit"))

    def backups(self, gd=None):
        gd = gd or self.get_game_dir()
        out = []
        for tag, finder in FILES.items():
            p = finder(gd) if gd else None
            if not p:
                continue
            try:
                for f in p.parent.iterdir():
                    m = _BAK.match(f.name)
                    if m and f.name.startswith(p.name + "."):
                        out.append({"file": tag, "name": f.name, "when": m.group(2)})
            except OSError:
                pass
        out.sort(key=lambda b: _age(b["name"]), reverse=True)
        return out

    def _shown(self):
        """The newest backups, and always the newest one of each file: many of one file must not hide the other's."""
        every = self.backups()
        first = [next((b for b in every if b["file"] == tag), None) for tag in FILES]
        return [b for i, b in enumerate(every) if i < SHOWN or b in first]

    def view(self):
        run = gamefiles.running_shown(self.running)
        return {"on": self.enabled(), "running": run, "can_edit": self.enabled() and not run, "backups": self._shown()}

    # ---- the one write path
    def _log(self, line):
        if self.log_path:
            store.append(self.log_path, "%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line), LOG_BYTES)

    def _check_ready(self):
        if not self.enabled():
            raise EditError("Editing options is switched off. Tick it in Settings first.")
        gd = self.get_game_dir()
        if not gd:
            raise EditError("The game folder is not set.")
        if self.running():
            raise EditError("Star Citizen is running. Close it first; the game rewrites these files when it exits.")
        return gd

    def _backup(self, path):
        if not path.exists():
            return None
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(self.clock()))
        dest, n = path.with_name("%s.mobicockpit-%s.bak" % (path.name, stamp)), 0
        while dest.exists():
            n += 1
            dest = path.with_name("%s.mobicockpit-%s-%d.bak" % (path.name, stamp, n))
        store.copy_file(path, dest)
        return dest

    def _prune(self, path):
        """Keep the newest KEEP backups of one file. Only after a write that worked: tries that failed must not push out the real ones."""
        try:
            mine = sorted([f for f in path.parent.iterdir() if f.name.startswith(path.name + ".mobicockpit-") and _BAK.match(f.name)], key=lambda f: _age(f.name))
        except OSError:
            return
        for old in mine[:-KEEP]:
            try:
                os.chmod(old, stat.S_IREAD | stat.S_IWRITE)                      # versions up to 0.7.6 copied a read-only mark along
                old.unlink()
            except OSError:
                pass

    def _write(self, path, text, bom=False):
        return self._write_bytes(path, (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))

    def _write_bytes(self, path, data):
        """Backup, swap, and read back. Returns the backup (None when there was no file). Raises EditError that says what really happened; a write that
        did not happen leaves the file, and the backups, as they were."""
        if store.read_only(path):
            raise EditError("%s is marked read-only, so nothing was changed. Clear that mark in the file's Properties if the app may change it." % path.name)
        bak = None

        def ready():                                                             # the new content is safely on the disk beside the old file
            nonlocal bak
            if self.running():                                                   # checked again right before the swap
                raise EditError("Star Citizen started while this was being saved. Nothing was changed.")
            bak = self._backup(path)
        try:
            store.write_file(path, data, TMP, before=ready)
        except BaseException as e:
            if bak is not None:                                                  # a copy of a file that did not change
                try:
                    bak.unlink()
                except OSError:
                    log.exception("a backup that is not needed could not be removed")
            if not isinstance(e, OSError):
                raise
            log.exception("a game options file could not be saved")
            raise EditError("Could not save: %s. Nothing was changed." % store.why(e))
        try:
            same = store.patiently(path.read_bytes) == data
        except OSError:
            log.exception("a saved game options file could not be read back")
            same = False
        if not same:
            raise EditError(self._undo(path, bak))
        self._prune(path)
        return bak

    def _undo(self, path, bak):
        """The swap happened, but the file does not hold what was written: put THIS write's backup back. Returns what to tell the player."""
        said = "Could not save: %s did not read back as it was written. " % path.name
        kept = "Your file from before is kept as %s." % bak.name if bak else "There was no such file before; delete it if the game has trouble with it."
        if self.running():                                                       # never while the game runs, not even to undo
            return said + "Star Citizen has started, so it was left as it is now. " + kept
        try:
            if bak is None:
                path.unlink(missing_ok=True)
                return said + "There was no such file before, so it was removed again."
            old = bak.read_bytes()
            store.write_file(path, old, TMP)
            if store.patiently(path.read_bytes) != old:
                raise OSError("the old file did not read back either")
            return said + "The old file was put back. " + kept
        except OSError:
            log.exception("a game options file could not be put back")
            return said + "The old file could NOT be put back. " + kept + (" Restore it here before you start the game." if bak else "")

    @staticmethod
    def _check_request(tag, name, value):
        if tag not in FILES or not isinstance(name, str) or _bad_value(value):
            raise EditError("That value cannot be used.")
        if gs.secret_name(name) or gs.noise_name(name):
            raise EditError("Secrets are never shown or edited here.")
        if not (_CVAR if tag == "cfg" else _NAME).match(name):
            raise EditError("That name cannot be used.")

    def _check_allowed(self, tag, name, value):
        """Only what the game lists, and only a value it can use."""
        known = {r["name"]: r for r in self.rows()}
        if tag == "attributes":
            row = known.get(name)
            if not row or row.get("masked") or row["source"] == "user.cfg":
                raise EditError("The game does not list that option.")
            if row.get("my"):                                                       # one of the owner's list: the real rules (on/off, the choices, the slider's range)
                why = optionlist.check(dict(row["my"]), value)
                if why:
                    raise EditError(why)
            elif row.get("default") not in ("", None) and _number(row["default"]) is not None and _number(value) is None:
                raise EditError("That option takes a number.")
        else:
            if name.lower() not in {r["cvar"].lower() for r in known.values() if r.get("cvar")} | {k.lower() for k in known}:
                raise EditError("The game does not list that console variable.")
            if not value.strip():
                raise EditError("That value cannot be empty.")

    @staticmethod
    def _edited(tag, text, name, value):
        """(new text, old value), read again to prove that only this one entry differs."""
        if tag == "attributes":
            new, old = edit_attributes(text, name, value)
            try:
                before, after = gs.parse_attributes(text), gs.parse_attributes(new)
            except ValueError:
                raise EditError("The file could not be read as an options file, so it was not saved.")
            want = dict(before); want[name] = value
            if after != want:
                raise EditError("The edit would change more than the one option, so it was not saved.")
        else:
            new, old = edit_cfg(text, name, value)
            before, after = gs.parse_cfg(text), gs.parse_cfg(new)
            want = dict(before); want[name.lower()] = (before.get(name.lower(), (name,))[0], value)
            if {k: v[1] for k, v in after.items()} != {k: v[1] for k, v in want.items()}:
                raise EditError("The edit would change more than the one setting, so it was not saved.")
        return new, old

    def change(self, tag, name, value):
        self._check_request(tag, name, value)
        with self.lock:
            gd = self._check_ready()
            self._check_allowed(tag, name, value)
            path = FILES[tag](gd)
            if tag == "attributes" and not path.is_file():
                raise EditError("Your options file does not exist. Start the game once so it writes it%s." % (", or restore a backup" if any(b["file"] == tag for b in self.backups(gd)) else ""))
            try:
                text, bom = read_text(path) if path.exists() else ("", False)
            except OSError as e:
                log.exception("a game options file could not be read")
                raise EditError("Could not read the file: %s." % store.why(e))
            if len(text) > gs.MAX_BYTES:
                raise EditError("The file is too large.")
            new, old = self._edited(tag, text, name, value)
            if old == value:
                return dict(self.view(), ok=True, changed=False, note="That is already the value.")
            bak = self._write(path, new, bom)
            self._log("%s %s: %s -> %s (backup %s)" % (tag, name, old if old is not None else "(unset)", value, bak.name if bak else "none"))
        return dict(self.view(), ok=True, changed=True, note="Saved. The game reads it the next time it starts.")

    def restore(self, tag, backup=None):
        if tag not in FILES:
            raise EditError("Unknown file.")
        with self.lock:
            gd = self._check_ready()
            path = FILES[tag](gd)
            choices = [b for b in self.backups(gd) if b["file"] == tag]
            pick = next((b for b in choices if b["name"] == backup), None) if backup else (choices[0] if choices else None)
            if not pick:
                raise EditError("There is no backup to restore.")
            src = path.with_name(pick["name"])
            try:
                text, bom = read_text(src)
                (gs.parse_attributes if tag == "attributes" else gs.parse_cfg)(text)
            except (OSError, ValueError, EditError) as e:
                log.exception("a backup of a game options file could not be read")
                raise EditError("That backup cannot be read: %s" % errors.plain(e))
            cur = self._write(path, text, bom)                                         # restoring is itself undoable: the file it replaces is backed up first
            self._log("%s restored from %s (the file before was kept as %s)" % (tag, pick["name"], cur.name if cur else "none"))
        return dict(self.view(), ok=True, changed=True, note="Restored. The file as it was just before is kept as a backup too." if cur else "Restored.")

    def act(self, want):
        """The /api/optionedit hook. GET (None): the view. POST: {"set": {"options_edit": bool}} | {"change": {file, name, value}} | {"restore": {file, backup?}}."""
        if want is None:
            return self.view()
        try:
            if "set" in want:
                self.put({"options_edit": bool(want["set"]["options_edit"])})
                return self.view()
            if "change" in want:
                c = want["change"]
                return self.change(c.get("file"), c.get("name"), c.get("value"))
            r = want["restore"]
            return self.restore(r.get("file"), r.get("backup"))
        except EditError as e:
            return dict(self.view(), ok=False, error=str(e))


def ensure_language_line(root, running=gamefiles.game_running_strict):
    """The one line the text pack needs (rule 13a): add `g_language = english` at the end of user.cfg when no line names a language, with the same backup,
    swap and checks as every other edit. The bytes before it stay as they are. Returns True if it added the line; raises EditError or OSError when it could not."""
    path = pathlib.Path(root) / "user.cfg"
    with WRITE_LOCK:
        if gamefiles.language_of(root) is not None:
            return False
        try:
            raw = store.patiently(path.read_bytes)
        except FileNotFoundError:
            raw = b""
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise EditError("user.cfg is not plain text, so it is left alone.")
        gap = b"" if not raw or raw.endswith((b"\n", b"\r")) else b"\r\n"
        OptionEditor(lambda: root, dict().get, None, list, running=running)._write_bytes(path, raw + gap + gamefiles.LANG_LINE.encode("ascii") + b"\r\n")
        return True

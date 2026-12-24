r"""Editing the game's options (owner, 2026-12-21; AGENTS.md rule 2, update 2026-12-21). The ONE writer of the player's own `attributes.xml` and `user.cfg`.

Required by the rule, all of it here: off by default (setting `options_edit`); loopback only (web.py); refused while StarCitizen.exe is in the process list (a read-only look,
checked again right before the write); only the one entry the player just changed, never any other line; a timestamped backup next to the file before every write, and a
restore; the file read back and checked to differ from the old one in that entry only, before and after; a temp file then an atomic swap; every change logged (names and
values, never a secret). A name that looks like a secret is refused. Nothing but the two files is written (and our own `.bak` copies next to them).
Nothing here opens the game process (H1): the process list is only read.
"""
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import threading
import time
from xml.sax.saxutils import quoteattr

from . import gamefiles, gamesettings as gs, optionlist

KEEP = 30                                          # backups kept per file; older ones of OURS are removed
MAX_VALUE = 200
FILES = {"attributes": lambda gd: gs.attributes_path(gd), "cfg": lambda gd: (pathlib.Path(gd) / "user.cfg") if gd else None}
_CVAR = re.compile(r"^[A-Za-z0-9_.]{1,100}$")
_NAME = re.compile(r"^[A-Za-z0-9_ ./-]{1,100}$")
_BAK = re.compile(r"^(attributes\.xml|user\.cfg)\.mobicockpit-(\d{8}-\d{6})(?:-\d+)?\.bak$")


class EditError(Exception):
    pass


class _SwapFailed(OSError):
    def __init__(self, bak):
        super().__init__("the file could not be replaced")
        self.bak = bak


def game_running_strict():
    """Like gamefiles.game_running, but when the process list cannot be read it says True (refuse), never False: a write must not slip through a failed look."""
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq StarCitizen.exe", "/NH", "/FO", "CSV"], capture_output=True, text=True, errors="replace", timeout=10, creationflags=0x08000000)
        return out.returncode != 0 or "starcitizen.exe" in out.stdout.lower()
    except (OSError, subprocess.SubprocessError):
        return True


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
    def __init__(self, get_game_dir, get, put, rows, log_path=None, running=game_running_strict, clock=time.time):
        self.get_game_dir, self.get, self.put, self.rows, self.log_path, self.running, self.clock = get_game_dir, get, put, rows, log_path, running, clock
        self.lock = threading.Lock()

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
        out.sort(key=lambda b: b["name"], reverse=True)
        return out

    def view(self):
        run = bool(self.running())
        return {"on": self.enabled(), "running": run, "can_edit": self.enabled() and not run, "backups": self.backups()[:10]}

    # ---- the one write path
    def _log(self, line):
        if not self.log_path:
            return
        try:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line))
        except OSError:
            pass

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
        shutil.copy2(path, dest)
        mine = sorted([f for f in path.parent.iterdir() if f.name.startswith(path.name + ".mobicockpit-") and _BAK.match(f.name)], key=lambda f: f.name)
        for old in mine[:-KEEP]:
            try:
                old.unlink()
            except OSError:
                pass
        return dest

    def _swap(self, path, text, bom=False):
        """Returns (backup or None, swapped). The temp file is always removed; nothing is rolled back here."""
        tmp = path.with_name(path.name + ".mobicockpit.tmp")
        try:
            tmp.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))
            if self.running():                                                   # checked again right before the swap
                raise EditError("Star Citizen started while this was being saved. Nothing was changed.")
            bak = self._backup(path)                                             # the backup is made only when the swap is certain to go ahead
            try:
                os.replace(tmp, path)
            except OSError:
                raise _SwapFailed(bak)
            return bak
        finally:
            try:
                tmp.unlink()
            except OSError:
                pass

    def change(self, tag, name, value):
        if tag not in FILES or not isinstance(name, str) or _bad_value(value):
            raise EditError("That value cannot be used.")
        if gs.secret_name(name) or gs.noise_name(name):
            raise EditError("Secrets are never shown or edited here.")
        if not (_CVAR if tag == "cfg" else _NAME).match(name):
            raise EditError("That name cannot be used.")
        with self.lock:
            gd = self._check_ready()
            known = {r["name"]: r for r in self.rows()}
            row = known.get(name)
            if tag == "attributes":
                if not row or row.get("masked") or row["source"] == "user.cfg":
                    raise EditError("The game does not list that option.")
                if row.get("my"):                                                   # one of the owner's list: the real rules (on/off, the choices, the slider's range)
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
            path = FILES[tag](gd)
            if tag == "attributes" and not path:
                raise EditError("Your options file does not exist yet. Start the game once so it writes it.")
            try:
                text, bom = read_text(path) if path.exists() else ("", False)
            except OSError as e:
                raise EditError("Could not read the file: %s" % (e.strerror or e))
            if len(text) > gs.MAX_BYTES:
                raise EditError("The file is too large.")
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
            if old == value:
                return dict(self.view(), ok=True, changed=False, note="That is already the value.")
            bak = None
            try:
                bak = self._swap(path, new, bom)
            except _SwapFailed:                                                   # the old file is still in place: nothing to undo
                raise EditError("Could not save: the file is locked or the disk is full. The old file was kept.")
            except OSError as e:
                raise EditError("Could not save: %s. The old file was kept." % (e.strerror or e))
            try:                                                                  # the swap happened: read it back; if it is not what we wrote, put THIS call's backup back
                again = read_text(path)[0]
                (gs.parse_attributes if tag == "attributes" else gs.parse_cfg)(again)
                if again != new:
                    raise ValueError("the saved file differs from what was written")
            except (OSError, ValueError, EditError) as e:
                if bak:
                    try:
                        shutil.copy2(bak, path)
                    except OSError:
                        pass
                raise EditError("Could not save (%s). The old file was put back." % e)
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
                raise EditError("That backup cannot be read: %s" % e)
            try:
                cur = self._swap(path, text, bom)                                      # restoring is itself undoable: the file it replaces is backed up first
            except _SwapFailed:
                raise EditError("Could not restore: the file is locked or the disk is full. Nothing was changed.")
            except OSError as e:
                raise EditError("Could not restore: %s" % (e.strerror or e))
            self._log("%s restored from %s (the file before was kept as %s)" % (tag, pick["name"], cur.name if cur else "none"))
        return dict(self.view(), ok=True, changed=True, note="Restored. The file as it was just before is kept as a backup too.")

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

"""The game's telemetry passphrase (CIG's Telemetry API: every call sends `authorization: Bearer <passphrase>`).

Where it comes from, in this order:
  1. a `server.game.telemetry.passphrase = ...` line in the game's user.cfg (read only, rule 2): the game uses it, so it is the truth;
  2. the one the player typed into the app, kept in `telemetry.json` beside settings.json (never in settings.json, which the page can read,
     and never sent to the page: /api/state only says whether one is needed).
When user.cfg has none, the game makes one itself and shows it in Options, Comms, FOIP, VR & Head Tracking; the player copies it here.
"""
import pathlib
import re
import threading

from . import errors, store

MAX_LEN = 128                                           # the game's limit: up to 128 printable ASCII characters
_LINE = re.compile(r"^\s*server\.game\.telemetry\.passphrase\s*(?:=|\s)\s*(.*?)\s*$", re.I)


def valid(text):
    return isinstance(text, str) and len(text) <= MAX_LEN and all(32 <= ord(c) < 127 for c in text)


def from_cfg(root):
    """The passphrase set in <root>/user.cfg (the last such line wins), or ''. Reads the file only."""
    try:
        lines = (pathlib.Path(root) / "user.cfg").read_text(encoding="utf-8", errors="replace").splitlines()
    except (OSError, TypeError):
        return ""
    found = ""
    for ln in lines:
        if ln.lstrip().startswith((";", "--", "#", "//")):
            continue
        m = _LINE.match(ln)
        if m:
            found = m.group(1).strip().strip('"') if valid(m.group(1).strip().strip('"')) else ""
    return found


def _read(d):
    if not valid(d["passphrase"]):
        raise ValueError("not a passphrase")
    return d["passphrase"]


class Passphrase:
    def __init__(self, path, game_dir=lambda: None):
        self.path, self.game_dir, self.lock = pathlib.Path(path), game_dir, threading.Lock()
        self.saved = ""
        self.changed = threading.Event()                # set when the player types a new one: the client retries at once
        self.file = store.JsonFile(self.path, _read)
        self.saved = self.file.load(store.READ_TRIES) or ""

    def get(self):
        """The passphrase to send ('' when there is none yet)."""
        if self.file.due():
            with self.lock:
                if self.file.blocked:
                    self.saved = self.file.load() or ""
        return from_cfg(self.game_dir() or "") or self.saved

    def source(self):
        return "user.cfg" if from_cfg(self.game_dir() or "") else ("typed" if self.saved else "")

    def set(self, text):
        """Keep the typed passphrase ('' forgets it). Raises ValueError when the game would not accept it."""
        text = text.strip() if isinstance(text, str) else text
        if not valid(text):
            raise errors.Refused("a passphrase is up to %d printable ASCII characters" % MAX_LEN)
        with self.lock:
            if self.file.blocked:                       # the new one replaces all there is, but only once the old file is readable again
                self.file.load()
            self.file.save({"passphrase": text})
            self.saved = text
            for old in self.path.parent.glob(self.path.name + ".bad*"):       # a damaged copy may still hold the old secret
                try:
                    old.unlink()
                except OSError:
                    pass
            self.changed.set()

    def act(self, changes):
        """POST /api/passphrase {"passphrase": text}: the answer never contains the passphrase."""
        self.set(changes["passphrase"])
        return {"ok": True, "source": self.source()}

"""How the app saves a file, in one place (audit 2-04 and 2-05).

`write_file` replaces a file in one step: the new content goes into a temporary file beside it, is flushed to the disk, and only then takes the old
one's place. A crash or a power cut leaves the old file or the new one, never half of one.

`JsonFile` is one of our own small JSON files in the settings folder. Reading it tells three things apart:
  * missing: there is nothing yet, start empty;
  * unreadable (another program holds it, or Windows refuses): `blocked` is set, and nothing is written over it or moved until it could be read;
  * damaged (not JSON, or not the shape we write): it is renamed to `<name>.bad` (an older .bad is never overwritten), then start empty.

Not thread safe by itself: whoever owns a JsonFile calls it under their own lock.
"""
import json
import logging
import os
import pathlib
import stat
import time

from .errors import OwnWords, why  # noqa: F401  (why: the file writers use it as store.why)

log = logging.getLogger(__name__)

READ_TRIES, WAIT = 10, 0.1         # a virus scanner or a backup holds a file for a moment: at the start, wait up to about a second
RETRY_SECS = 2.0                   # an unreadable file is tried again this often


class Unreadable(OwnWords, OSError):
    """The file on disk could not be read, so it must not be replaced."""

    def __init__(self):
        super().__init__("the saved file cannot be read right now, so it was left alone; try again in a moment")


def patiently(do, *args, tries=10, wait=WAIT):
    """Windows refuses to read, delete or replace a file while something else (an antivirus scan of the file we just wrote) holds it: try again briefly."""
    for _ in range(tries - 1):
        try:
            return do(*args)
        except PermissionError:
            time.sleep(wait)
    return do(*args)


def read_only(path):
    """True when the file has Windows' read-only mark: replacing it can only fail."""
    try:
        return not os.stat(path).st_mode & stat.S_IWRITE
    except OSError:
        return False


def copy_file(src, dest, suffix=".tmp"):
    """Copy a file under a new name in one step (never a half-written `dest`), with its time but not its read-only mark. Raises OSError."""
    when = os.stat(src)
    write_file(dest, patiently(pathlib.Path(src).read_bytes), suffix)
    try:
        os.utime(dest, ns=(when.st_atime_ns, when.st_mtime_ns))
    except OSError:
        pass


def write_file(path, data, suffix=".tmp", tries=4, before=None):
    """Replace `path` with `data` (bytes) in one step, on the disk before the old file goes. Raises OSError; the old file is then untouched.
    before: called when the new content is safely on the disk, right before the swap; an error it raises stops the swap."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + suffix)
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if before is not None:
            before()
        patiently(os.replace, tmp, path, tries=tries)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def append(path, text, limit):
    """Add text to a log. Over `limit` bytes the file first moves to `<name>.1` (one old copy is kept). A log that cannot be written must never stop
    the app, so errors are ignored; a file that cannot be moved right now is simply written to."""
    path = pathlib.Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if path.stat().st_size > limit:
                os.replace(path, path.with_name(path.name + ".1"))
        except OSError:
            pass
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass


class JsonFile:
    """parse: makes our data from the decoded JSON and raises for a shape we do not write (the file then counts as damaged)."""

    def __init__(self, path, parse=None, indent=None):
        self.path, self.parse, self.indent = pathlib.Path(path), parse or (lambda d: d), indent
        self.blocked = False           # the last read failed: do not write
        self.on_open = None            # called with the content when a blocked file could be read after all, before `blocked` is cleared
        self._next = 0.0

    def load(self, tries=1):
        """The parsed content, or None when there is none to use (missing, damaged, or `blocked`)."""
        what = self.path.name                      # `blocked` changes only once the outcome is known: other threads look at it without the lock
        try:
            raw = patiently(self.path.read_bytes, tries=tries)
        except FileNotFoundError:
            return self._open(None)
        except (OSError, MemoryError):
            log.exception("a saved file could not be read and is left alone: %s", what)
            return self._block()
        try:
            return self._open(self.parse(json.loads(raw.decode("utf-8"))))
        except MemoryError:
            log.exception("a saved file could not be read and is left alone: %s", what)
            return self._block()
        except Exception:                          # whatever a damaged file makes the parser raise
            log.exception("a saved file is damaged, a copy is kept: %s", what)
        try:
            patiently(os.rename, self.path, self._bad_name(), tries=tries)
        except OSError:
            log.exception("a damaged file could not be set aside and is left alone: %s", what)
            return self._block()
        return self._open(None)

    def _open(self, got):
        if self.blocked and self.on_open:
            self.on_open(got)
        self.blocked = False
        return got

    def _block(self):
        self.blocked, self._next = True, time.monotonic() + RETRY_SECS

    def _bad_name(self):
        bad, n = self.path.with_name(self.path.name + ".bad"), 1
        while bad.exists():
            n += 1
            bad = self.path.with_name("%s.bad-%d" % (self.path.name, n))
        return bad

    def due(self):
        """True when an unreadable file should be tried again (cheap: ask as often as you like)."""
        return self.blocked and time.monotonic() >= self._next

    def save(self, data):
        """Write it, durably. Raises Unreadable while the file on disk could not be read, and OSError when the write fails."""
        if self.blocked:
            raise Unreadable()
        write_file(self.path, json.dumps(data, indent=self.indent).encode("utf-8"))

    def remove(self):
        if self.blocked:
            raise Unreadable()
        self.path.unlink(missing_ok=True)

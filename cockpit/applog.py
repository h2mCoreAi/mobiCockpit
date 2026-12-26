"""The application error log: `errors.log` in the logs folder, for failures nobody would otherwise see (the packaged app has no console).

Any module: `log = logging.getLogger(__name__)`, then `log.exception("fixed words")` in the handler. On this PC only, never sent anywhere.

What an entry holds: the time, the version, the module, our own fixed words, the TYPE of the error (and its Windows or errno number) and the
file, line and function of each step. The error's own message is left out on purpose: it can quote what was being read (a player handle, an item
id, a balance, a Game.log line, a folder with the user's name). So never put a value from the game or the player in the words;
tests/test_applog.py checks every call.

An error that comes back every frame is written once, then at most every REPEAT_SECS with a count of the ones in between.
"""
import logging
import logging.handlers
import pathlib
import sys
import threading
import time

from . import __version__

NAME = "errors.log"
MAX_BYTES = 500_000                    # then the file moves to errors.log.1 (one old file is kept)
REPEAT_SECS = 600.0                    # the same error at the same place is written again after this long at the earliest
MAX_KINDS = 200                        # different errors remembered for that
MAX_STEPS, MAX_CAUSES = 12, 4          # innermost steps of one error; errors that led to it

log = logging.getLogger(__name__)
_root = logging.getLogger(__package__)            # every module of the app, and no library
_root.addHandler(logging.NullHandler())           # no file (--no-log): quiet, instead of Python printing every error to the console
_handler = None


def describe(exc):
    """An error without its message: ["ValueError", "  state.py:101 _fill_fuel", ...], then what caused it."""
    out, seen = [], set()
    while exc is not None and id(exc) not in seen and len(seen) < MAX_CAUSES:
        head = type(exc).__name__
        if isinstance(exc, OSError):
            number = getattr(exc, "winerror", None) or exc.errno
            if isinstance(number, int):
                head += " (error %d)" % number
        out.append(("caused by " if seen else "") + head)
        seen.add(id(exc))
        steps, tb = [], exc.__traceback__
        while tb is not None:
            code = tb.tb_frame.f_code
            steps.append("  %s:%s %s" % (pathlib.PureWindowsPath(code.co_filename).name, tb.tb_lineno, code.co_name))      # never the folder
            tb = tb.tb_next
        out += steps[-MAX_STEPS:]
        exc = exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)
    return out


class _Format(logging.Formatter):
    def format(self, record):
        """Written out in full here, so that the standard traceback, which ends in the error's message, is never made."""
        words = " ".join(record.getMessage().split())
        more = getattr(record, "repeats", 0)
        head = "%s %s %s %s: %s%s" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(record.created)), __version__, record.levelname, record.name,
                                      words, " (%d more since the last entry)" % more if more else "")
        return "\n    ".join([head] + _error(record))


def _error(record):
    return describe(record.exc_info[1]) if record.exc_info else []


class _File(logging.handlers.RotatingFileHandler):
    def __init__(self, path):
        super().__init__(path, maxBytes=MAX_BYTES, backupCount=1, encoding="utf-8", delay=True, errors="replace")      # no file until something fails
        self.setFormatter(_Format())
        self.kinds = {}                            # (module, level, words, error) -> [when written, how many since]

    def emit(self, record):                        # under the handler's lock
        try:
            key, now = (record.name, record.levelname, record.getMessage(), "\n".join(_error(record))), time.monotonic()
            was = self.kinds.get(key)
            if was and now - was[0] < REPEAT_SECS:
                was[1] += 1
                return
            record.repeats = was[1] if was else 0
            if was is None and len(self.kinds) >= MAX_KINDS:
                del self.kinds[min(self.kinds, key=lambda k: self.kinds[k][0])]
            self.kinds[key] = [now, 0]
        except Exception:                          # logging must never be the thing that fails
            return
        super().emit(record)

    def handleError(self, record):                 # a full disk or a locked file: stay quiet, like the app's other logs
        pass

    def settle(self):
        """Write the counts still waiting and let go of the file. The next error opens it again."""
        self.acquire()
        try:
            for (name, level, words, error), was in self.kinds.items():
                if was[1]:
                    kind = " [%s]" % error.partition("\n")[0] if error else ""
                    super().emit(logging.makeLogRecord({"name": name, "levelname": level, "msg": words + kind, "repeats": was[1]}))
                    was[1] = 0
            if self.stream:
                self.stream.close()
                self.stream = None
        finally:
            self.release()

    def close(self):
        self.settle()
        super().close()


def setup(folder):
    """Send the app's errors to `folder`/errors.log; None (--no-log) keeps no file. Asking again for the same folder changes nothing."""
    global _handler
    path = pathlib.Path(folder).absolute() / NAME if folder else None
    if _handler is not None:
        if path is not None and pathlib.Path(_handler.baseFilename) == path:
            return
        _root.removeHandler(_handler)
        _handler.close()
        _handler = None
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:                                # an unwritable log folder must not stop the app
        pass
    _handler = _File(path)
    _root.addHandler(_handler)


def settle():
    """The app is closing: write what is waiting and close the file."""
    if _handler is not None:
        _handler.settle()


def catch_unhandled():
    """Also log what nothing else catches: the main thread, any other thread, and callbacks Windows makes into Python (a window procedure).
    What Python does by itself with such an error still happens."""
    def note(exc):
        try:
            if isinstance(exc, Exception):         # not SystemExit or Ctrl+C
                log.error("an error nothing handled", exc_info=(type(exc), exc, exc.__traceback__))
        except Exception:
            pass
    old_main, old_thread, old_callback = sys.excepthook, threading.excepthook, sys.unraisablehook

    def main(kind, exc, tb):
        note(exc)
        old_main(kind, exc, tb)

    def thread(args):
        note(args.exc_value)
        old_thread(args)

    def callback(args):
        note(args.exc_value)
        old_callback(args)
    sys.excepthook, threading.excepthook, sys.unraisablehook = main, thread, callback

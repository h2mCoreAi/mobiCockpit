"""The error log (cockpit/applog.py) and the threads that must outlive an error (plain asserts). Run: .venv\\Scripts\\python tests\\test_applog.py"""
import ast
import logging
import pathlib
import sys
import tempfile
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cockpit import alerts, applog, deaths, hangar, hudwin, joy, logger, shards  # noqa: E402
from cockpit.state import State, follow  # noqa: E402

SECRET = "SecretHandle_1234567890"
log = logging.getLogger("cockpit.test")


class Log:
    """`with Log() as read:` sends errors to a scratch folder; read() is what the file holds."""

    def __enter__(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.dir.name) / "logs" / applog.NAME
        applog.setup(self.path.parent)
        return lambda: self.path.read_text(encoding="utf-8") if self.path.exists() else ""

    def __exit__(self, *a):
        applog.setup(None)                     # closes the file, or Windows keeps the folder
        self.dir.cleanup()


def fail(text=SECRET):
    raise ValueError(text)


def until(ready, seconds=8):
    end = time.monotonic() + seconds
    while not ready() and time.monotonic() < end:
        time.sleep(0.02)
    return ready()


def test_an_entry_says_where_and_never_what_the_error_said():
    with Log() as read:
        assert read() == ""                    # no error, no file
        try:
            try:
                fail()
            except ValueError as e:
                raise PermissionError(13, "denied for " + SECRET, "C:/Users/" + SECRET) from e
        except OSError:
            log.exception("it failed")
        text = read()
        assert "ERROR cockpit.test: it failed" in text and "PermissionError (error 13)" in text and "caused by ValueError" in text
        assert "test_applog.py:" in text and " fail" in text
        assert SECRET not in text and "Users" not in text and str(ROOT) not in text


def test_a_repeating_error_is_written_once_and_counted():
    with Log() as read:
        for i in range(500):
            try:
                fail(SECRET + str(i))          # another message each time: still the same error
            except ValueError:
                log.exception("every frame")
        assert read().count("every frame") == 1
        try:
            {}["x"]
        except KeyError:
            log.exception("every frame")       # a different error at once
        assert read().count("every frame") == 2
        for was in applog._handler.kinds.values():
            was[0] -= applog.REPEAT_SECS       # ten minutes later
        try:
            fail()
        except ValueError:
            log.exception("every frame")
        assert "every frame" in read() and "more since" not in read().splitlines()[0]


def test_the_count_is_written_with_the_next_entry_and_when_the_app_closes():
    def again():
        try:
            fail()
        except ValueError:
            log.exception("again")
    with Log() as read:
        for _ in range(4):
            again()
        for was in applog._handler.kinds.values():
            was[0] -= applog.REPEAT_SECS
        again()
        assert "again (3 more since the last entry)" in read()
        again()
        again()
        applog.settle()
        assert "again [ValueError] (2 more since the last entry)" in read()
        n = len(read())
        applog.settle()
        assert len(read()) == n
        log.error("after closing")             # the file opens again
        assert "after closing" in read()


def test_the_file_is_limited_in_size():
    real, applog.MAX_BYTES = applog.MAX_BYTES, 3000
    try:
        with Log() as read:
            for i in range(400):
                log.error("kind %s", i)
            files = sorted(p.name for p in pathlib.Path(applog._handler.baseFilename).parent.iterdir())
            assert files == [applog.NAME, applog.NAME + ".1"] and len(read()) <= 3000
            assert len(applog._handler.kinds) <= applog.MAX_KINDS
    finally:
        applog.MAX_BYTES = real


def test_a_log_that_cannot_be_written_stops_nothing():
    with tempfile.TemporaryDirectory() as d:
        blocked = pathlib.Path(d) / "file"
        blocked.write_text("x")
        applog.setup(blocked / "logs")         # a folder that cannot be made
        log.error("nowhere to go")
        applog.settle()
        applog.setup(None)


def test_errors_nothing_catches_are_logged():
    saved = sys.excepthook, threading.excepthook, sys.unraisablehook
    sys.excepthook = threading.excepthook = sys.unraisablehook = lambda *a: None          # keep the test's output quiet
    try:
        applog.catch_unhandled()
        with Log() as read:
            t = threading.Thread(target=fail)
            t.start()
            t.join()
            assert "an error nothing handled" in read() and "ValueError" in read() and SECRET not in read()
            n = len(read())
            sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
            assert len(read()) == n
            if sys.platform == "win32":        # a callback from Windows, like a window procedure
                import ctypes

                def callback():
                    raise LookupError(SECRET)
                ctypes.WINFUNCTYPE(ctypes.c_int)(callback)()
                assert "LookupError" in read() and SECRET not in read()
    finally:
        sys.excepthook, threading.excepthook, sys.unraisablehook = saved


def test_a_crash_of_the_packaged_app_is_logged():
    import runpy
    from unittest import mock
    fake = type(sys)("cockpit.app")
    fake.main, fake.log = fail, logging.getLogger("cockpit.app")
    import cockpit
    with Log() as read, mock.patch.dict(sys.modules, {"cockpit.app": fake, "velopack": None}), mock.patch.object(cockpit, "app", fake, create=True), \
            mock.patch.object(sys, "argv", ["mobiCockpit.exe"]):
        try:
            runpy.run_path(str(ROOT / "mobicockpit_window.py"))
            raise AssertionError("the crash must still be seen")
        except ValueError:
            pass
        assert "the app stopped" in read() and "ValueError" in read() and SECRET not in read()


def test_without_a_file_nothing_is_printed():
    import contextlib
    import io
    out = io.StringIO()
    with contextlib.redirect_stderr(out):
        applog.setup(None)
        log.error("no file")
    assert out.getvalue() == ""


def test_every_log_call_uses_fixed_words():
    """Only the thread's name and the overlay's id, both from our own lists, may be filled in: anything else could be player data."""
    calls = 0
    for path in sorted((ROOT / "cockpit").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "log"
                    and node.func.attr in ("debug", "info", "warning", "error", "exception", "critical", "log")):
                continue
            calls += 1
            where = "%s:%d" % (path.name, node.lineno)
            assert node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str), where
            assert all(isinstance(a, ast.Name) and a.id in ("what", "aid") for a in node.args[1:]), where
            assert all(k.arg == "exc_info" for k in node.keywords), where
    assert calls > 20
    for name in ("app", "__main__"):               # started with -m, their own name is __main__, which is outside the app's log
        assert "getLogger(__name__)" not in (ROOT / "cockpit" / (name + ".py")).read_text(encoding="utf-8")


def survives(run, broken, what):
    """`run(state, stop)` in a thread: `broken` fails once on the first frame, and the thread must still take the next one."""
    state, stop = State(), threading.Event()
    with Log() as read:
        t = threading.Thread(target=run, args=(state, stop), daemon=True)
        t.start()
        try:
            state.set_status(True, "streaming")
            state.update({"3.2.2": "A"})
            assert until(lambda: broken["calls"] >= 1)
            assert until(lambda: state.update({"3.2.2": "B"}) or broken["calls"] >= 3), what + " ended"
            assert t.is_alive() and what in read() and "RuntimeError" in read() and SECRET not in read()
        finally:
            stop.set()
            state.set_status(False, "stopped")
            t.join(5)
        assert not t.is_alive()


def breaking():
    calls = {"calls": 0}

    def feed(*a, **kw):
        calls["calls"] += 1
        if calls["calls"] == 1:
            raise RuntimeError(SECRET)
    return feed, calls


def test_the_logger_hangar_and_deaths_threads_survive_an_error():
    with tempfile.TemporaryDirectory() as d:
        feed, calls = breaking()
        change = logger.ChangeLogger(pathlib.Path(d) / "telemetry.log")
        change.feed = feed
        survives(lambda state, stop: logger.run(state, change, stop), calls, "telemetry log")

        feed, calls = breaking()
        ships = hangar.Hangar(pathlib.Path(d) / "hangar.json")
        ships.frame = feed
        survives(lambda state, stop: hangar.run(state, ships, stop), calls, "hangar")

        feed, calls = breaking()
        died = deaths.DeathLog(pathlib.Path(d) / "deaths.json")
        died.feed = feed
        survives(lambda state, stop: deaths.run(state, died, stop), calls, "death log")


def test_a_failed_hangar_history_does_not_stop_the_live_part():
    with tempfile.TemporaryDirectory() as d:
        ships, seen, state, stop = hangar.Hangar(pathlib.Path(d) / "hangar.json"), [], State(), threading.Event()
        ships.rebuild, ships.frame = lambda paths: fail(), lambda f, now: seen.append(f)
        state.set_status(True, "streaming")
        with Log() as read:
            t = threading.Thread(target=hangar.run, args=(state, ships, stop, pathlib.Path(d) / "telemetry.log"), daemon=True)
            t.start()
            ok = until(lambda: seen)
            stop.set()
            state.set_status(False, "stopped")
            t.join(5)
            assert ok and "history could not be rebuilt" in read()


def test_the_alerts_still_run_when_nothing_changes():
    state, stop, calls = State(), threading.Event(), []
    t = threading.Thread(target=follow, args=(state, stop, calls.append, "test"), kwargs={"timeout": 0.02, "always": True}, daemon=True)
    t.start()
    ok = until(lambda: len(calls) > 3)
    stop.set()
    t.join(5)
    assert ok
    calls.clear()
    stop.clear()
    t = threading.Thread(target=follow, args=(state, stop, calls.append, "test"), kwargs={"timeout": 0.02}, daemon=True)
    t.start()
    time.sleep(0.3)
    stop.set()
    t.join(5)
    assert len(calls) == 1                     # the others only follow changes
    assert alerts.follow is follow


def test_one_odd_line_does_not_end_the_reading_of_an_old_log():
    handled, real = [], shards.gamelog.parse_line

    class Tracker:
        def handle(self, ev, hist):
            handled.append(ev)

    def parse(line):
        return fail(line) if "odd" in line else {"kind": "join"}
    shards.gamelog.parse_line = parse
    try:
        with Log() as read:
            shards._feed([b"<Join PU> odd " + SECRET.encode(), b"<Join PU> fine"], Tracker())
            assert handled == [{"kind": "join"}] and "old game log" in read() and SECRET not in read()
    finally:
        shards.gamelog.parse_line = real


def test_controller_and_hud_failures_are_logged():
    class Bad:
        def list(self):
            raise RuntimeError(SECRET)
    with Log() as read:
        svc = joy.Service(lambda: dict(joy.clean_config({}), enabled=True), lambda s: None, backend=Bad())
        svc.start()
        try:
            assert until(lambda: svc.error and "the throttle hit an error" in read())
        finally:
            svc.stop()
        h = hudwin.Hud(lambda: {}, lambda: {}, lambda d: None)
        real, hudwin._load = hudwin._load, fail                                    # the windows cannot be made
        try:
            h._run()
        finally:
            hudwin._load = real
        assert "the HUD stopped" in read() and h.info["error"] and not h.info["running"]
        assert SECRET not in read()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

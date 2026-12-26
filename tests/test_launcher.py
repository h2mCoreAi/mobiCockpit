"""Launch Game (rule 15): finding the RSI Launcher, never starting while the game runs, the click cooldown, and the loopback-only endpoint.
Nothing real is started: the process check, the file test and the opener are fakes."""
import json
import os
import sys
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import launcher  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402

GAME = r"C:\Program Files\Roberts Space Industries\StarCitizen\LIVE"
EXE = r"C:\Program Files\Roberts Space Industries\RSI Launcher\RSI Launcher.exe"


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def make(running=False, files=(EXE,), clock=None):
    opened, runs = [], [0]

    def check():
        runs[0] += 1
        return running if not callable(running) else running()
    ln = launcher.Launcher(lambda: GAME, running=check, find=lambda g: next(iter(files), None) if files else None, opener=opened.append, clock=clock or Clock(), admin=lambda: False)
    return ln, opened, runs


def test_find_launcher_next_to_the_game_then_program_files():
    have = {EXE.lower()}
    isfile = lambda p: p.lower() in have
    assert launcher.find_launcher(GAME, env={}, isfile=isfile) == EXE                                   # <root>\StarCitizen\LIVE -> <root>\RSI Launcher
    assert launcher.find_launcher(None, env={"ProgramFiles": r"C:\Program Files"}, isfile=isfile) == EXE   # no game folder: the default location
    assert launcher.find_launcher(r"D:\Games\StarCitizen\LIVE", env={}, isfile=isfile) is None             # nothing there, no env: not found
    other = r"D:\Games\RSI Launcher\RSI Launcher.exe"
    have.add(other.lower())
    assert launcher.find_launcher(r"D:\Games\StarCitizen\LIVE", env={"ProgramFiles": r"C:\Program Files"}, isfile=isfile) == other


def test_launch_starts_the_launcher_once_and_only_when_the_game_is_not_running():
    ln, opened, _ = make()
    snap = ln.snapshot()
    assert snap == {"running": False, "available": True, "launching": False}, snap
    r = ln.launch()
    assert r["ok"] and opened == [EXE] and r["launching"] is True
    assert ln.launch()["ok"] and opened == [EXE]                                                         # a second click right after starts nothing more
    ln2, opened2, _ = make(running=True)
    r = ln2.launch()
    assert not r["ok"] and "already running" in r["error"] and opened2 == []                              # never while Star Citizen runs
    ln3, opened3, _ = make(files=())
    r = ln3.launch()
    assert not r["ok"] and "not found" in r["error"] and opened3 == [] and ln3.snapshot()["available"] is False


def test_cooldown_ends_and_a_failed_start_is_reported():
    clock = Clock()
    ln, opened, _ = make(clock=clock)
    ln.launch()
    clock.t += launcher.COOLDOWN + 1
    assert ln.snapshot()["launching"] is False
    ln.launch()
    assert opened == [EXE, EXE]
    bad = launcher.Launcher(lambda: GAME, running=lambda: False, find=lambda g: EXE, opener=lambda p: (_ for _ in ()).throw(OSError(2, "gone")), clock=Clock(), admin=lambda: False)
    r = bad.launch()
    assert not r["ok"] and "Could not start" in r["error"] and r["launching"] is False


def test_running_answer_is_cached_but_a_click_checks_fresh():
    clock = Clock()
    state = {"running": False}
    ln, opened, runs = make(running=lambda: state["running"], clock=clock)
    ln.snapshot(); ln.snapshot(); ln.snapshot()
    assert runs[0] == 1                                                                                    # the process list is not read on every poll
    clock.t += launcher.RUNNING_TTL + 1
    state["running"] = True
    assert ln.snapshot()["running"] is True and runs[0] == 2
    state["running"] = False
    assert ln.snapshot()["running"] is True                                                                # still cached ...
    assert ln.launch()["ok"] and opened == [EXE]                                                           # ... but a click looks again, so a stale "running" cannot block it


def _req(url, body=None, host=None):
    h = {"Content-Type": "application/json"}
    if host:
        h["Host"] = host
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_nothing_is_started_while_this_app_runs_as_administrator():
    opened = []
    admin = [True]
    la = launcher.Launcher(lambda: GAME, running=lambda: False, find=lambda g: EXE, opener=opened.append, clock=Clock(), admin=lambda: admin[0])
    assert la.snapshot()["available"] is False
    got = la.launch()
    assert got["ok"] is False and "administrator" in got["error"] and not opened
    admin[0] = False
    assert la.snapshot()["available"] is True and la.launch()["ok"] is True and opened == [EXE]


def test_endpoint_is_loopback_json_and_strict():
    ln, opened, _ = make()
    srv = make_server("127.0.0.1", 8782, State(), hooks={"launch": lambda want: ln.launch() if want and want.get("action") == "launch" else ln.snapshot()})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        u = "http://127.0.0.1:8782/api/launch"
        code, body = _req(u)
        assert code == 200 and json.loads(body)["available"] is True
        assert json.loads(_req("http://127.0.0.1:8782/api/app")[1])["launch"] is True
        for bad in ({}, {"action": "run"}, {"action": "launch", "path": "x"}, ["launch"], "launch"):
            assert _req(u, bad)[0] == 400, bad                                                              # exactly one thing can be asked
        assert opened == []
        code, body = _req(u, {"action": "launch"})
        assert code == 200 and json.loads(body)["ok"] and opened == [EXE]
        req = urllib.request.Request(u, data=b'{"action": "launch"}', headers={"Content-Type": "application/json", "Origin": "http://evil.example"})
        try:
            urllib.request.urlopen(req, timeout=5)
            raise AssertionError("cross-origin write accepted")
        except urllib.error.HTTPError as e:
            assert e.code == 403
    finally:
        srv.shutdown()
        srv.server_close()
    srv2 = make_server("127.0.0.1", 8783, State(), hooks={})
    threading.Thread(target=srv2.serve_forever, daemon=True).start()
    try:
        assert _req("http://127.0.0.1:8783/api/launch", {"action": "launch"})[0] == 404                  # not offered without the hook (browser mode)
        assert json.loads(_req("http://127.0.0.1:8783/api/app")[1])["launch"] is False
    finally:
        srv2.shutdown()
        srv2.server_close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

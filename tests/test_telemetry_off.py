"""The page's telWatch: when the game runs but its telemetry is switched off, say so; never while data arrives (plain asserts).
Run: .venv\\Scripts\\python tests\\test_telemetry_off.py

The status texts are the ones cockpit/client.py really sent on 2026-12-27 to stand-ins for a game with telemetry off. Needs Node; skipped without it.
"""
import json
import pathlib
import re
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = (ROOT / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
SHUT = "no telemetry server at 127.0.0.1:2942, 127.0.0.1:50051 (game not running or API off)"


def watch(steps):
    """steps: (second, game runs, status, connected, fps, auth state) -> telOff after each"""
    code = re.search(r"^function telWatch\(.*?^}", PAGE, re.S | re.M).group(0)
    js = """let telSince = 0, telOff = false, launchInfo = null;
%s
console.log(JSON.stringify(%s.map(([t, run, status, connected, fps, auth]) => {
  launchInfo = { running: run }; telWatch({ status, connected, fps, auth: { state: auth } }, 1000 + t * 1000); return telOff; })));""" % (code, json.dumps(steps))
    r = subprocess.run([shutil.which("node"), "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_when_the_banner_shows():
    if not shutil.which("node"):
        print("skipped: Node is not installed")
        return
    closed = [(t, True, SHUT, False, 0, "") for t in range(0, 70, 5)]
    assert watch(closed)[-1] and not any(watch(closed)[:12]), "a closed port: after a minute, not before"
    turns = [("connecting to 127.0.0.1:50051", False), (SHUT, False), ("streaming", True), ("stream ended: UNIMPLEMENTED", False)]
    flap = [(t, True, *turns[t % 4], 0, "") for t in range(0, 70)]
    assert watch(flap)[-1], "a port that answers and ends every call: 'connected' for a moment is no data"
    assert watch([(t, True, "stream closed by the game", False, 0, "") for t in range(0, 70, 5)])[-1]
    quiet = [(t, True, "no new frames from the game for 8 s (paused, loading or frozen)", False, 0, "") for t in range(0, 130, 5)]
    assert watch(quiet)[-1] and not any(watch(quiet)[:24]), "an open but silent stream gets two minutes: it may be a loading screen"


def test_when_it_does_not():
    if not shutil.which("node"):
        return
    assert not any(watch([(t, True, "streaming", True, 20, "") for t in range(0, 300, 10)])), "data arrives"
    assert not any(watch([(t, False, SHUT, False, 0, "") for t in range(0, 300, 10)])), "the game is closed"
    on = [(0, True, SHUT, False, 0, ""), (65, True, SHUT, False, 0, "")]
    assert watch(on + [(66, True, "streaming", True, 20, "")]) == [False, True, False], "switched on: gone at once"
    assert watch(on + [(66, True, "x", False, 0, "needed")])[-1] is False, "the passphrase banner takes over"
    assert watch(on + [(66, False, SHUT, False, 0, "")])[-1] is False, "the game was closed"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

r"""First-run schema setup tests (plain asserts, synthetic exe). Run: .venv\Scripts\python tests\test_schema.py"""
import json
import pathlib
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import schema  # noqa: E402
from cockpit.settings import Settings  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402


def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def ld(f, data):                      # length-delimited field
    data = data.encode() if isinstance(data, str) else data
    return varint(f << 3 | 2) + varint(len(data)) + data


def vf(f, n):                         # varint field
    return varint(f << 3) + varint(n)


def descriptor(extra_field=False):
    """A tiny FileDescriptorProto shaped like the one embedded in the game: Response{speed, state{gear}}."""
    state = ld(1, "State") + ld(2, ld(1, "gear") + vf(3, 1) + vf(4, 1) + vf(5, 8))
    resp = ld(1, "Response") + ld(2, ld(1, "speed") + vf(3, 1) + vf(4, 1) + vf(5, 2)) \
        + ld(2, ld(1, "state") + vf(3, 2) + vf(4, 1) + vf(5, 11) + ld(6, ".sc.game.telemetry.v1.State"))
    if extra_field:
        resp += ld(2, ld(1, "extra") + vf(3, 3) + vf(4, 1) + vf(5, 8))
    svc = ld(1, "Svc") + ld(2, ld(1, "TelemetryStream") + ld(2, ".sc.game.telemetry.v1.Empty")
                            + ld(3, ".sc.game.telemetry.v1.Response") + vf(6, 1))
    return ld(1, "sc/game/telemetry/v1/test.proto") + ld(2, "sc.game.telemetry.v1") + ld(4, state) + ld(4, resp) + ld(6, svc)


def fake_game(root, version="4.10.1", extra=False, with_schema=True):
    root = pathlib.Path(root)
    (root / "Bin64").mkdir(parents=True, exist_ok=True)
    blob = b"\x00" * 5000 + (descriptor(extra) if with_schema else b"no schema here") + b"\x07" * 3000
    (root / "Bin64" / "StarCitizen.exe").write_bytes(blob)
    (root / "build_manifest.id").write_text(json.dumps({"Data": {"Version": version}}), encoding="utf-8")
    return root


def wait_for(state, want, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        if state.snapshot()["setup"].get("state") == want:
            return True
        time.sleep(0.05)
    return False


def make(data, static=None):
    st, labels, types = State(), {}, {}
    return st, labels, types, schema.Setup(st, data, labels, types, static_labels=static)


def test_extract_labels_from_synthetic_exe():
    with tempfile.TemporaryDirectory() as d:
        game = fake_game(pathlib.Path(d) / "LIVE")
        files = schema.scan(schema.exe_for(game))
        roots, labels = schema.build_labels(files)
        assert roots == [".sc.game.telemetry.v1.Response"], roots
        assert labels["1"]["name"] == "speed" and labels["1"]["type"] == "float"
        assert labels["2.1"]["name"] == "state.gear" and labels["2.1"]["type"] == "bool"


def test_first_run_then_unchanged_then_patch():
    with tempfile.TemporaryDirectory() as d:
        game = fake_game(pathlib.Path(d) / "LIVE")
        data = pathlib.Path(d) / "data"
        st, labels, types, su = make(data)
        su.start(game)
        assert wait_for(st, "ok"), st.snapshot()["setup"]
        assert labels["1"]["name"] == "speed" and types["1"] == "float" and types["2.1"] == "bool"
        assert (data / "labels.json").exists() and (data / "labels.meta.json").exists()
        # next start with the same build: no extraction, immediately ok
        st2, labels2, types2, su2 = make(data)
        su2.start(game)
        s = st2.snapshot()["setup"]
        assert s["state"] == "ok" and "matches" in s["message"] and labels2 and not su2.running, s
        # a patch changes the exe: stale labels are usable at once, then refreshed
        fake_game(game, version="4.10.2", extra=True)
        st3, labels3, types3, su3 = make(data)
        su3.start(game)
        assert labels3 and st3.snapshot()["setup"]["state"] == "running"
        assert wait_for(st3, "ok") and labels3["3"]["name"] == "extra", labels3
        assert json.loads((data / "labels.meta.json").read_text())["fp"]["version"] == "4.10.2"


def test_missing_folder_and_bad_exe():
    with tempfile.TemporaryDirectory() as d:
        data = pathlib.Path(d) / "data"
        st, labels, types, su = make(data)
        su.start(None)
        assert st.snapshot()["setup"]["state"] == "missing" and not labels
        ok, msg = su.set_game_dir(str(pathlib.Path(d) / "nowhere"))
        assert not ok and "StarCitizen.exe" in msg
        bad = fake_game(pathlib.Path(d) / "BAD", with_schema=False)
        ok, _ = su.set_game_dir(str(bad))
        assert ok and wait_for(st, "error") and not labels, st.snapshot()["setup"]
        su.running = False
        good = fake_game(pathlib.Path(d) / "LIVE")
        ok, _ = su.set_game_dir('"%s"' % good)                   # quotes pasted from Explorer are tolerated
        assert ok and wait_for(st, "ok") and labels
        assert pathlib.Path(su.game_dir) == good                 # the Game.log reader follows this


def test_development_labels_used_when_present():
    with tempfile.TemporaryDirectory() as d:
        static = pathlib.Path(d) / "labels.json"
        static.write_text(json.dumps({"1": {"name": "speed", "type": "float", "repeated": False}}), encoding="utf-8")
        st, labels, types, su = make(pathlib.Path(d) / "data", static)
        su.start(None)
        assert st.snapshot()["setup"]["state"] == "ok" and types == {"1": "float"}


def _post(url, body, headers=None):
    r = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=3) as f:
            return f.status
    except urllib.error.HTTPError as e:
        return e.code


def test_http_setup_endpoint():
    with tempfile.TemporaryDirectory() as d:
        game = fake_game(pathlib.Path(d) / "LIVE")
        st, labels, types, su = make(pathlib.Path(d) / "data")
        settings = Settings(pathlib.Path(d) / "set")
        srv = make_server("127.0.0.1", 8765, st, settings, su)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            u = "http://127.0.0.1:8765/api/setup"
            assert _post(u, {"game_dir": "C:/definitely/not/here"}) == 400
            assert _post(u, {"nope": 1}) == 400
            assert _post(u, {"game_dir": str(game)}, {"Origin": "http://evil.example"}) == 403
            assert _post(u, {"game_dir": str(game)}) == 200
            assert wait_for(st, "ok")
            assert settings.get()["game_dir"] == str(game)
            got = json.loads(urllib.request.urlopen("http://127.0.0.1:8765/labels.json", timeout=3).read())
            assert got["1"]["name"] == "speed", got                      # served from the player's own copy
        finally:
            srv.shutdown()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

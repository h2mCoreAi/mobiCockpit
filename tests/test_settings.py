r"""Settings API tests (plain asserts). Run: .venv\Scripts\python tests\test_settings.py"""
import json
import pathlib
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit.settings import Settings  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402


def test_store_roundtrip_and_delete():
    with tempfile.TemporaryDirectory() as d:
        s = Settings(d)
        assert s.get() == {}
        s.update({"pins": ["a"], "layout-foot": {"_W": 1200, "p-ring": {"x": 0, "y": 0, "w": 100, "h": 100, "o": .5}}})
        assert Settings(d).get()["layout-foot"]["p-ring"]["o"] == .5          # survives a restart
        s.update({"pins": None})
        assert "pins" not in Settings(d).get() and "layout-foot" in Settings(d).get()
        assert not list(pathlib.Path(d).glob("*.tmp"))


def test_rejects_bad_keys_and_shapes():
    with tempfile.TemporaryDirectory() as d:
        s = Settings(d)
        for bad in ({"../evil": 1}, {"layout-" + "x" * 200: 1}, {"other": 1}, ["pins"], "text"):
            try:
                s.update(bad)
                raise AssertionError("accepted %r" % (bad,))
            except ValueError:
                pass
        assert s.get() == {}
        try:
            s.update({"labels": "x" * (1024 * 1024 + 10)})
            raise AssertionError("size cap")
        except ValueError:
            pass


def test_corrupt_file_ignored():
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / "settings.json").write_text("{not json", encoding="utf-8")
        assert Settings(d).get() == {}
        (pathlib.Path(d) / "settings.json").write_text(json.dumps({"pins": [1], "junk": 2}), encoding="utf-8")
        assert Settings(d).get() == {"pins": [1]}


def _req(url, body=None, headers=None):
    r = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(), headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=3) as f:
            return f.status, f.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_http_api():
    with tempfile.TemporaryDirectory() as d:
        srv = make_server("127.0.0.1", 8763, State(), Settings(d))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            u = "http://127.0.0.1:8763/api/settings"
            assert _req(u) == (200, b"{}")
            assert _req(u, {"sound": False, "layout-ship:AEGS_Gladius": {"_W": 900}})[0] == 200
            got = json.loads(_req(u)[1])
            assert got == {"sound": False, "layout-ship:AEGS_Gladius": {"_W": 900}}, got
            assert _req(u, {"nope": 1})[0] == 400
            assert _req(u, ["x"])[0] == 400
            assert _req(u, {"pins": []}, {"Origin": "http://evil.example"})[0] == 403         # another website
            assert _req(u, {"pins": []}, {"Origin": "http://127.0.0.1:8763"})[0] == 200        # the page itself
            assert _req("http://127.0.0.1:8763/api/other", {"a": 1})[0] == 404
        finally:
            srv.shutdown()


def test_no_settings_object_means_no_api():
    srv = make_server("127.0.0.1", 8764, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert _req("http://127.0.0.1:8764/api/settings")[0] == 404
        assert _req("http://127.0.0.1:8764/api/settings", {"pins": []})[0] == 404
    finally:
        srv.shutdown()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

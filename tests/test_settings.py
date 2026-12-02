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
from cockpit.web import allowed_client, make_server  # noqa: E402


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


def test_app_only_keys_cannot_be_set_by_the_page():
    with tempfile.TemporaryDirectory() as d:
        s = Settings(d)
        for k in ("lan", "game_dir"):
            try:
                s.update({k: True})
                raise AssertionError("page could set " + k)
            except ValueError:
                pass
        s.update({"lan": True, "game_dir": "C:/x"}, trusted=True)          # the app itself (tray menu, setup form)
        assert Settings(d).get() == {"lan": True, "game_dir": "C:/x"}


def test_only_non_public_clients_are_served():
    for ip in ("127.0.0.1", "192.168.1.20", "10.0.0.5", "172.16.4.4", "169.254.1.1", "100.100.1.1", "::1", "::ffff:192.168.1.9"):
        assert allowed_client(ip), ip
    for ip in ("8.8.8.8", "93.184.216.34", "2606:4700::1111", "::ffff:8.8.8.8", "not-an-ip", ""):
        assert not allowed_client(ip), ip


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


def test_lan_url_prefers_the_router_facing_address():
    from cockpit import runner
    names = ["172.29.224.1", "172.30.208.1", "192.168.1.40", "127.0.0.1", "8.8.8.8"]
    orig = (runner.socket.gethostbyname_ex, runner._primary_ip)
    try:
        runner.socket.gethostbyname_ex = lambda h: (h, [], names)
        runner._primary_ip = lambda: "192.168.1.40"
        assert runner.lan_urls(8750) == ["http://192.168.1.40:8750/"]          # virtual adapters hidden
        runner._primary_ip = lambda: None                                      # unknown route: show every private one
        assert runner.lan_urls(8750) == ["http://172.29.224.1:8750/", "http://172.30.208.1:8750/", "http://192.168.1.40:8750/"]
    finally:
        runner.socket.gethostbyname_ex, runner._primary_ip = orig


def test_page_served_with_query_string():
    srv = make_server("127.0.0.1", 8766, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for q in ("/", "/?tab=missions&bare=1", "/index.html?x=1"):
            code, body = _req("http://127.0.0.1:8766" + q)
            assert code == 200 and b"mobiCockpit" in body, (q, code)
    finally:
        srv.shutdown()


def test_default_log_dir_source_vs_frozen():
    from cockpit import runner
    from cockpit.settings import default_dir
    root = pathlib.Path(__file__).resolve().parents[1]
    assert not getattr(sys, "frozen", False)
    assert runner.default_log_dir() == root / "logs"
    sys.frozen = True
    try:
        assert runner.default_log_dir() == default_dir() / "logs"
        assert runner.make_parser().parse_args([]).log_dir == str(default_dir() / "logs")
    finally:
        del sys.frozen


def test_version_in_state_and_events_api():
    from cockpit import __version__
    assert __version__.count(".") == 2
    srv = make_server("127.0.0.1", 8767, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        code, body = _req("http://127.0.0.1:8767/api/state")
        assert code == 200 and json.loads(body)["version"] == __version__
    finally:
        srv.shutdown()


def test_wordmark_font_served():
    srv = make_server("127.0.0.1", 8768, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        code, body = _req("http://127.0.0.1:8768/fonts/Orbitron-Bold.ttf")
        assert code == 200 and len(body) > 10000      # the font file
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

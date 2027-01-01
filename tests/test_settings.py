r"""Settings API tests (plain asserts). Run: .venv\Scripts\python tests\test_settings.py"""
import json
import pathlib
import shutil
import subprocess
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
        s.update({"pins": ["a"], "labels": {"6.1.7": "HR"}})
        assert Settings(d).get()["labels"]["6.1.7"] == "HR"          # survives a restart
        s.update({"pins": None})
        assert "pins" not in Settings(d).get() and "labels" in Settings(d).get()
        assert not list(pathlib.Path(d).glob("*.tmp"))


def test_rejects_bad_keys_and_shapes():
    with tempfile.TemporaryDirectory() as d:
        s = Settings(d)
        for bad in ({"../evil": 1}, {"labels" + "x" * 200: 1}, {"other": 1}, ["pins"], "text"):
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


V076 = {"_imported": True, "ui": 2, "pins": ["6.1.7", "3.2.13.1[0]"], "labels": {"6.1.7": "HR"}, "sound": False, "setup": 1, "lan": False, "game_dir": "D:/Games/LIVE",
        "actions_on": True, "actions_lan": False, "keys_on": True, "keys_lan": False, "deck_on": True, "options_edit": True, "altitude": {"on": True, "warn": 300}, "altitude_spot": {"x": 5, "y": -6, "scr": [0, 0, 10, 10]},
        "altitude_size": 1.5, "alerts": {"fuel": {"on": True, "warn": 20}, "from_a_newer_version": {"on": False}}, "breakers": {"all": True, "flight": False}, "hud_groups": {"g1": {"name": "Mining", "ids": ["fuel", "drawer"]}, "g2": {}}, "overlay_spots": {"fuel": {"x": 1, "y": 2, "s": 1.0}}}
WRONG = {"pins": (5, "x", {}, [1], [None], [["a"]], ["a"] * 1001), "labels": (5, [], "x", {"a": 1}, {"a": {}}), "sound": (0, 1, "yes", []), "ui": ("2", True, [], float("nan")),
         "setup": ("1", [], float("inf")), "_imported": (1, "x"), "altitude": (5, [], "x", {"warn": float("nan")}), "alerts": (5, [], {"fuel": 5}, {"fuel": {"warn": float("inf")}}),
         "breakers": (5, [], {"all": 1}, {"all": None}), "hud_groups": (5, [], {"g1": 1}, {"g1": {"ids": "fuel"}}, {"g1": {"ids": [1]}}, {"g1": {"name": 5}}, {"g1": {"name": "x" * 25}}, {"g1": {"x": float("nan")}}), "lan": (1, "true"), "actions_on": (1,), "keys_on": (1, "true"), "keys_lan": (0, "false"), "deck_on": (1, "yes"), "actions_lan": ("x",), "options_edit": (1,), "game_dir": (5, []), "altitude_spot": (5, []), "altitude_size": ("2", True), "overlay_spots": ([], {"a": 5})}


def test_every_setting_has_its_kind():
    from cockpit import settings as st
    assert set(WRONG) == set(st.KINDS) == set(V076)
    with tempfile.TemporaryDirectory() as d:
        s = Settings(d)
        s.update(V076, trusted=True)
        assert s.get() == Settings(d).get() == V076                         # a file of v0.7.6 loads as it is
        raw = s.path.read_bytes()
        for k, values in WRONG.items():
            for v in values:
                try:
                    s.update({"sound": True, k: v}, trusted=True)
                    raise AssertionError("accepted %s %r" % (k, v))
                except ValueError as e:
                    assert k in str(e) and s.get() == V076, k               # and nothing else of that change either
        assert s.path.read_bytes() == raw


def test_a_wrong_value_in_the_file_is_ignored_and_the_rest_stays():
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "settings.json"
        for k, values in WRONG.items():
            for v in values:
                p.write_text(json.dumps(dict(V076, hit_split=True, **{k: v})), encoding="utf-8")
                got = Settings(d).get()
                assert {a: b for a, b in got.items() if a != k} == {a: b for a, b in V076.items() if a != k}, (k, v)
                assert k not in got or (got[k] != v and type(got[k]) is type(V076[k])), (k, v)
                json.dumps(got, allow_nan=False)
        p.write_text(json.dumps({"hit_split": True, "pins": ["a", 5, "b"], "alerts": {"fuel": 5, "oxygen": {"on": True}}}), encoding="utf-8")
        assert Settings(d).get() == {"pins": ["a", "b"], "alerts": {"oxygen": {"on": True}}}      # only the odd entry goes


def test_an_odd_value_in_the_file_does_not_block_other_alert_changes():
    from cockpit import alerts
    stored = {"alerts": {"fuel": {"on": "yes", "warn": 30}}, "altitude": {"warn": "x"}}
    got = alerts.apply_post(stored, {"alerts": {"fuel": {"on": "yes", "warn": 30}, "oxygen": {"on": False}}, "altitude": {"warn": "x", "on": False}}, True)     # the page posts all it holds
    assert got["alerts"]["oxygen"]["power"] is False and got["altitude"]["power"] is False
    assert isinstance(got["alerts"]["fuel"]["on"], bool) and got["alerts"]["fuel"]["warn"] == 30 and not isinstance(got["altitude"]["warn"], str)      # and the odd one is put right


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
        (pathlib.Path(d) / "settings.json").write_text(json.dumps({"pins": ["1"], "junk": 2, "hit_split": True}), encoding="utf-8")
        assert Settings(d).get() == {"pins": ["1"]}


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
            assert _req(u, {"sound": False, "labels": {"6.1.7": "HR"}})[0] == 200
            got = json.loads(_req(u)[1])
            assert got == {"sound": False, "labels": {"6.1.7": "HR"}}, got
            assert _req(u, {"nope": 1})[0] == 400
            assert _req(u, ["x"])[0] == 400
            for bad in ({"pins": 5}, {"labels": []}, {"sound": "x"}, {"alerts": 5}, {"alerts": {"fuel": 5}}, {"alerts": {"fuel": {"on": 1}}}, {"alerts": {"fuel": {"warn": "20"}}},
                        {"alerts": {"fuel": {"ships": {"A": 1}}}}, {"altitude": {"warn": []}}, {"altitude": {"sound": 1}}):
                assert _req(u, bad)[0] == 400 and json.loads(_req(u)[1]) == got, bad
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


def test_damaged_settings_file_is_kept_as_a_copy():
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / "settings.json").write_text("{not json", encoding="utf-8")
        s = Settings(d)
        assert (pathlib.Path(d) / "settings.json.bad").read_text(encoding="utf-8") == "{not json"
        s.update({"pins": ["a"]})
        assert Settings(d).get() == {"pins": ["a"]}


def test_window_geometry_is_made_safe():
    from cockpit.runner import clean_window
    desk = (0, 0, 3840, 1080)
    assert clean_window({"x": 2000, "y": 40, "w": 1280, "h": 720, "top": 1}, desk) == {"x": 2000, "y": 40, "w": 1280, "h": 720, "top": True, "opacity": 1.0}
    assert clean_window({"x": -32000, "y": -32000, "w": 160, "h": 28}, desk) == {"top": False, "w": 1300, "h": 850, "opacity": 1.0}   # minimised
    for v in (-25600, -16000):                                  # the same, as reported at 125 % and 200 % scaling
        assert "x" not in clean_window({"x": v, "y": v, "w": 1000, "h": 700})
    assert "x" not in clean_window({"x": 5000, "y": 100, "w": 1000, "h": 700}, desk)             # monitor unplugged
    assert "x" not in clean_window({"x": 100, "y": 5000, "w": 1000, "h": 700}, desk)
    assert clean_window({"x": -800, "y": 10, "w": 1000, "h": 700}, desk)["x"] == -800            # partly off the left edge is fine
    assert clean_window({"x": "a", "y": None, "w": "wide", "h": True}) == {"top": False, "w": 1300, "h": 850, "opacity": 1.0}
    assert clean_window(["not", "a", "dict"]) == {"top": False, "w": 1300, "h": 850, "opacity": 1.0}
    assert clean_window({"x": 10, "y": 10})["x"] == 10                                            # no desktop size known


def test_host_header_must_be_this_pc():
    from cockpit.web import allowed_host, is_loopback
    for h in ("127.0.0.1:8750", "localhost:8750", "192.168.1.40:8750", "[::1]:8750", "LOCALHOST", None, ""):
        assert allowed_host(h), h
    for h in ("evil.example:8750", "evil.example", "8.8.8.8:8750", "127.0.0.1.evil.example"):
        assert not allowed_host(h), h
    assert is_loopback("127.0.0.1") and is_loopback("::1") and is_loopback("::ffff:127.0.0.1")
    assert not is_loopback("192.168.1.40") and not is_loopback("x")
    srv = make_server("127.0.0.1", 8769, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert _req("http://127.0.0.1:8769/api/state", headers={"Host": "evil.example:8769"})[0] == 403   # DNS rebinding
        assert _req("http://127.0.0.1:8769/api/state")[0] == 200
    finally:
        srv.shutdown()


def test_second_copy_is_detected_and_can_ask_the_first_to_show():
    from cockpit import __version__, runner
    assert runner.running_instance(8770) is None                # nothing there
    shown = []
    srv = make_server("127.0.0.1", 8770, State(), hooks={"show": lambda: shown.append(1)})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert runner.running_instance(8770) == __version__
        assert runner.ask_to_show(8770) and shown == [1]
        assert _req("http://127.0.0.1:8770/api/show", {}, {"Origin": "http://evil.example"})[0] == 403 and shown == [1]
        if sys.platform == "win32":                             # a twin must not be able to share the port
            try:
                make_server("127.0.0.1", 8770, State()).server_close()
                raise AssertionError("second bind on the same port succeeded")
            except OSError:
                pass
    finally:
        srv.shutdown()
        srv.server_close()
    srv = make_server("127.0.0.1", 8770, State())               # no window to show (browser mode, older build)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert not runner.ask_to_show(8770)
    finally:
        srv.shutdown()
        srv.server_close()


def test_a_refused_post_is_read_before_it_is_answered():
    """Answering and closing while the body is still on its way makes Windows drop the connection, and the client sees no answer."""
    import socket
    import time
    from cockpit import web
    srv = make_server("127.0.0.1", 8795, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def open_post(path, size, *extra):
        s = socket.create_connection(("127.0.0.1", 8795), timeout=10)
        s.sendall("\r\n".join(["POST %s HTTP/1.1" % path, "Host: 127.0.0.1:8795", "Content-Length: %s" % size, *extra, "", ""]).encode())
        return s

    def answer(s):
        out = b""
        while part := s.recv(4096):
            out += part
        return out.split(b" ", 2)[1]
    keep = web.DRAIN_SECONDS
    try:
        for path, extra, want in (("/api/launch", (), b"404"), ("/api/silence", ("Origin: http://evil.example",), b"403"),
                                  ("/api/silence", (), b"200")):
            with open_post(path, 20, *extra) as s:
                s.settimeout(0.3)
                try:
                    early = s.recv(1)
                except TimeoutError:
                    early = None
                assert early is None, "%s was answered before its body arrived" % path
                s.settimeout(10)
                s.sendall(b"x" * 20)
                got = answer(s)
                assert got == want, (path, got)
        web.DRAIN_SECONDS = 0.3
        t0 = time.monotonic()
        with open_post("/api/launch", 20) as s:                  # a client that never sends its body is answered all the same
            assert answer(s) == b"404"
        for size in ("-5", "x", "1e3", "9" * 5000):       # no usable length: nothing to wait for
            with open_post("/api/launch", size) as s:
                assert answer(s) == b"404", size
        assert time.monotonic() - t0 < 5
    finally:
        web.DRAIN_SECONDS = keep
        srv.shutdown()
        srv.server_close()


def test_port_is_never_shared_with_another_program():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    other = ThreadingHTTPServer(("127.0.0.1", 8771), BaseHTTPRequestHandler)      # binds loosely, as most tools do
    try:
        try:
            make_server("127.0.0.1", 8771, State()).server_close()
            raise AssertionError("bound a port another program holds")
        except OSError:
            pass
    finally:
        other.server_close()
    ours = make_server("127.0.0.1", 8771, State())
    try:
        # (Windows still lets a program bind the port on *all* interfaces; our own address keeps answering as ours.)
        try:
            ThreadingHTTPServer(("127.0.0.1", 8771), BaseHTTPRequestHandler).server_close()
            raise AssertionError("another program could share our address and port")
        except OSError:
            pass
        try:
            make_server("0.0.0.0", 8771, State()).server_close()
            raise AssertionError("a second copy in tablet mode could start beside the first")
        except OSError:
            pass
    finally:
        ours.server_close()
    make_server("0.0.0.0", 8771, State()).server_close()                          # and it is free again at once (LAN toggle)


def test_popout_geometry_is_made_safe():
    from cockpit.runner import POP_MIN, POP_SIZE, clean_popouts
    desk = (0, 0, 3840, 1080)
    assert clean_popouts(None) == {"pop": {}, "pop_open": [], "pop_top": True}             # first run
    got = clean_popouts({"pop": {"flight": {"x": 2000, "y": 50, "w": 480, "h": 600, "opacity": 0.6},
                                 "missions": {"x": -32000, "y": -32000, "w": 160, "h": 28},  # closed while minimised
                                 "debug": {"x": 1, "y": 1}, "evil": "x"},
                         "pop_open": ["missions", "nope", "flight", "flight"], "pop_top": False}, desk)
    assert got["pop"]["flight"] == {"top": False, "x": 2000, "y": 50, "w": 480, "h": 600, "opacity": 0.6}
    assert got["pop"]["missions"] == {"top": False, "w": POP_SIZE[0], "h": POP_SIZE[1], "opacity": 1.0}       # no position: the OS places it
    assert set(got["pop"]) == {"flight", "missions"} and got["pop_open"] == ["flight", "missions"] and not got["pop_top"]
    small = clean_popouts({"pop": {"foot": {"w": POP_MIN[0], "h": POP_MIN[1]}}})["pop"]["foot"]
    assert (small["w"], small["h"]) == POP_MIN                                                 # pop-outs may be small
    assert clean_popouts({"pop": "junk", "pop_open": "flight"}) == {"pop": {}, "pop_open": [], "pop_top": True}


def test_app_info_and_popout_endpoint():
    opened = []
    srv = make_server("127.0.0.1", 8772, State(), hooks={"popout": lambda t: opened.append(t) or True,
                                                         "lan_on": lambda: True, "lan_urls": lambda: ["http://192.168.1.40:8772/"]})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        code, body = _req("http://127.0.0.1:8772/api/app")
        info = json.loads(body)
        assert code == 200 and info["local"] and info["popout"] and info["lan"] and info["lan_urls"] == ["http://192.168.1.40:8772/"]
        assert _req("http://127.0.0.1:8772/api/popout", {"tab": "missions"})[0] == 200 and opened == ["missions"]
        for bad in ({"tab": "debug"}, {"tab": "../x"}, {"x": 1}, ["flight"]):
            assert _req("http://127.0.0.1:8772/api/popout", bad)[0] == 400, bad
        assert _req("http://127.0.0.1:8772/api/popout", {"tab": "flight"}, {"Origin": "http://evil.example"})[0] == 403
        assert opened == ["missions"]
    finally:
        srv.shutdown()
        srv.server_close()
    srv = make_server("127.0.0.1", 8773, State())                       # no window host: nothing to pop out
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        info = json.loads(_req("http://127.0.0.1:8773/api/app")[1])
        assert not info["popout"] and info["lan"] is None and info["lan_urls"] == []
        assert _req("http://127.0.0.1:8773/api/popout", {"tab": "flight"})[0] == 404
    finally:
        srv.shutdown()
        srv.server_close()


def test_mfd_windows_settings_and_layout():
    """MFD windows (docs/MFD_PLAN.md): panel lists are made safe, geometry uses the MFD size limits, the tile layout fills the screen without overlap."""
    from cockpit import runner
    assert runner.clean_panels(["cm", "bogus", "power", "power"]) == ["power", "cm"]                 # known names only, in the tab's order
    assert runner.clean_panels("power") == list(runner.MFD_PANELS) and runner.clean_panels(None) == list(runner.MFD_PANELS) and runner.clean_panels([]) == list(runner.MFD_PANELS)
    assert runner.clean_mfd({"mfd": {"mfd2": ["gear"], "mfd9": ["power"], "mfd1": "junk"}}) == {"mfd2": ["gear"], "mfd1": list(runner.MFD_PANELS)}
    assert runner.clean_mfd({"mfd": [1]}) == {} and runner.clean_mfd(None) == {} and runner.MFD_MAX == 4
    got = runner.clean_popouts({"pop": {"mfd1": {"x": 100, "y": 100, "w": 300, "h": 200}, "mfd2": {"w": 10, "h": 10}, "mfd5": {"w": 400, "h": 300}},
                                "pop_open": ["mfd2", "mfd1", "mfd5"]}, (0, 0, 3840, 1080))
    assert got["pop"]["mfd1"]["w"] == 300 and got["pop"]["mfd2"]["w"] == runner.MFD_SIZE[0] and "mfd5" not in got["pop"]      # too small: the default; unknown id: dropped
    assert got["pop_open"] == ["mfd1", "mfd2"] and runner.pop_size("mfd3") == (runner.MFD_SIZE, runner.MFD_MIN) and runner.pop_size("flight") == (runner.POP_SIZE, runner.POP_MIN)
    for area in ((0, 0, 1920, 1040), (0, 0, 2560, 1400), (0, 0, 3440, 1040), (0, 0, 1080, 1900)):
        for n in (1, 2, 3, 4):
            for layout in ("auto", "grid", "row", "column"):
                rs = runner.tile_rects(area, n, layout)
                assert len(rs) == n, (area, n, layout)
                assert sum(w * h for _, _, w, h in rs) == (area[2] - area[0]) * (area[3] - area[1]), (area, n, layout)        # covers the whole work area
                for i, (x, y, w, h) in enumerate(rs):
                    assert w > 0 and h > 0 and x >= area[0] and y >= area[1] and x + w <= area[2] and y + h <= area[3]
                    for (x2, y2, w2, h2) in rs[i + 1:]:
                        assert x + w <= x2 or x2 + w2 <= x or y + h <= y2 or y2 + h2 <= y, ("overlap", area, n, layout)
    assert runner.tile_rects((0, 0, 3440, 1040), 4) == [(0, 0, 860, 1040), (860, 0, 860, 1040), (1720, 0, 860, 1040), (2580, 0, 860, 1040)]      # ultrawide: a row
    assert len(runner.tile_rects((0, 0, 1920, 1040), 4)) == 4 and runner.tile_rects((0, 0, 1920, 1040), 0) == []


def test_mfd_endpoint_and_page_wiring():
    calls = []
    hooks = {"popout": lambda t, p=None: calls.append(("popout", t, p)) or True, "mfd_set": lambda i, p: calls.append(("set", i, p)) or True,
             "mfd_tile": lambda: calls.append(("tile",)) or 3, "window": lambda w, want: {"opacity": 1.0, "top": False, "min": 0.3, "click_through": False}}
    srv = make_server("127.0.0.1", 8786, State(), hooks=hooks)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        u = "http://127.0.0.1:8786/api/popout"
        assert _req(u, {"tab": "mfd", "panels": ["power", "cm"]})[0] == 200 and calls[-1] == ("popout", "mfd", ["power", "cm"])
        assert _req(u, {"tab": "mfd", "inst": "mfd2", "panels": ["gear"]})[0] == 200 and calls[-1] == ("set", "mfd2", ["gear"])
        code, body = _req(u, {"tab": "mfd", "action": "tile"})
        assert code == 200 and json.loads(body) == {"ok": True, "placed": 3} and calls[-1] == ("tile",)
        n = len(calls)
        for bad in ({"tab": "mfd"}, {"tab": "mfd", "panels": []}, {"tab": "mfd", "panels": ["power", "x"]}, {"tab": "mfd", "panels": "power"},
                    {"tab": "mfd", "panels": ["power"] * 8}, {"tab": "mfd", "inst": "mfd9", "panels": ["power"]}, {"tab": "mfd", "inst": "../x", "panels": ["power"]},
                    {"tab": "mfd", "action": "format"}, {"tab": "mfd", "action": "tile", "panels": ["power"]}, {"tab": "mfd", "panels": ["power"], "extra": 1},
                    {"tab": "flight", "panels": ["power"]}):
            assert _req(u, bad)[0] == 400, bad
        assert _req(u, {"tab": "mfd", "panels": ["power"]}, {"Origin": "http://evil.example"})[0] == 403 and len(calls) == n          # nothing ran for a bad or foreign request
        assert _req("http://127.0.0.1:8786/api/window", {"win": "mfd3", "opacity": 0.8})[0] == 200                                         # MFD windows have opacity and Pin
        assert _req("http://127.0.0.1:8786/api/window", {"win": "mfd5", "opacity": 0.8})[0] == 400
    finally:
        srv.shutdown()
        srv.server_close()
    # the page and the app agree on the panel names, and the MFD tab is wired in
    import re
    from cockpit import runner
    html = (pathlib.Path(__file__).resolve().parents[1] / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    m = re.search(r"const MFD_PANELS = \[(.*?)\];", html)
    assert m and re.findall(r'\["(\w+)", "', m.group(1)) == list(runner.MFD_PANELS), "MFD_PANELS in index.html differs from runner.MFD_PANELS"
    assert '["mfd", "MFD"]' in html and 'data-view="mfd"' in html and "updateMfd()" in html


def test_window_endpoint_opacity_and_pin():
    got = {}

    def hook(wid, want):
        if wid == "flight" and want is not None:
            got.update(want)
        return {"opacity": got.get("opacity", 1.0), "top": got.get("top", False), "min": 0.3, "click_through": False} if wid != "foot" else None
    srv = make_server("127.0.0.1", 8774, State(), hooks={"window": hook})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:8774"
    try:
        assert json.loads(_req(base + "/api/app")[1])["window"] is True
        code, body = _req(base + "/api/window?win=main")
        assert code == 200 and json.loads(body)["opacity"] == 1.0
        assert _req(base + "/api/window?win=foot")[0] == 404 and _req(base + "/api/window?win=evil")[0] == 404
        code, body = _req(base + "/api/window", {"win": "flight", "opacity": 0.55, "top": True})
        assert code == 200 and got == {"opacity": 0.55, "top": True} and json.loads(body)["opacity"] == 0.55
        for bad in ({"win": "debug", "opacity": 0.5}, {"opacity": 0.5}, {"win": "flight", "opacity": "half"},
                    {"win": "flight", "opacity": True}, {"win": "flight", "top": "yes"}, ["flight"]):
            assert _req(base + "/api/window", bad)[0] == 400, bad
        assert _req(base + "/api/window", {"win": "flight", "opacity": 0.4}, {"Origin": "http://evil.example"})[0] == 403
        assert got["opacity"] == 0.55
    finally:
        srv.shutdown()
        srv.server_close()
    srv = make_server("127.0.0.1", 8775, State())                      # no window host
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert json.loads(_req("http://127.0.0.1:8775/api/app")[1])["window"] is False
        assert _req("http://127.0.0.1:8775/api/window?win=main")[0] == 404
        assert _req("http://127.0.0.1:8775/api/window", {"win": "main", "opacity": 0.5})[0] == 404
    finally:
        srv.shutdown()
        srv.server_close()


def test_elevated_restart_command():
    from cockpit.runner import relaunch_command
    exe = r"C:\Program Files\mobiCockpit\mobiCockpit.exe"
    assert relaunch_command(["--port", "8750"], True, exe) == (exe, "--port 8750 --after-restart")
    assert relaunch_command([], True, exe) == (exe, "--after-restart")
    assert relaunch_command(["--after-restart", "--lan"], True, exe) == (exe, "--lan --after-restart")       # never twice
    prog, params = relaunch_command(["--settings-dir", r"C:\My Folder\data"], False, r"C:\Py\python.exe")
    assert prog == r"C:\Py\python.exe" and params.startswith("-m cockpit.app --settings-dir")
    assert r'"C:\My Folder\data"' in params                                                                  # a path with a space stays one argument
    assert params.endswith("--after-restart")


def test_wait_until_port_free():
    import time
    from cockpit.runner import wait_until_port_free
    t0 = time.monotonic()
    assert wait_until_port_free(8778, seconds=2.0) is True and time.monotonic() - t0 < 1.0                   # nothing there: no waiting
    srv = make_server("127.0.0.1", 8778, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Timer(0.8, lambda: (srv.shutdown(), srv.server_close())).start()
    t0 = time.monotonic()
    assert wait_until_port_free(8778, seconds=5.0) is True and 0.5 < time.monotonic() - t0 < 4.0             # waits for the old copy to go
    srv2 = make_server("127.0.0.1", 8779, State())
    threading.Thread(target=srv2.serve_forever, daemon=True).start()
    try:
        assert wait_until_port_free(8779, seconds=1.0) is False                                              # gives up, never hangs
    finally:
        srv2.shutdown()
        srv2.server_close()


def test_no_settings_object_means_no_api():
    srv = make_server("127.0.0.1", 8764, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert _req("http://127.0.0.1:8764/api/settings")[0] == 404
        assert _req("http://127.0.0.1:8764/api/settings", {"pins": []})[0] == 404
    finally:
        srv.shutdown()


def test_the_page_keeps_a_change_until_it_is_saved():
    """The page's own sending code, run in Node against a made-up server: a failed save is sent again, newest value first, and never lost."""
    node = shutil.which("node")
    if not node:
        print("skipped: Node is not installed")
        return
    page = (pathlib.Path(__file__).resolve().parents[1] / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    code = page[page.index("let pend = {}, pendT"):page.index("// what each setting has to be;")]
    js = code + """
const said = [], got = [], answers = [0, 500, 200, 400, 200]; let hold = null;
const logAdd = t => said.push(t), real = setTimeout; globalThis.setTimeout = (f, ms) => real(f, ms > 9000 ? ms : 1);
globalThis.fetch = async (u, o) => { got.push(o.body); if (hold) await hold; const s = answers.shift(); if (!s) throw new TypeError("down"); return { status: s }; };
const rest = ms => new Promise(r => real(r, ms)), eq = (a, b) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(JSON.stringify(a) + " is not " + JSON.stringify(b)); };
(async () => {
  let go; hold = new Promise(r => { go = r; });
  push("pins", ["a"]); push("sound", true); await rest(30);
  push("sound", false); eq([unsaved("pins"), unsaved("sound"), unsaved("ui")], [true, true, false]);
  await rest(30); eq(got.length, 1); hold = null; go(); await rest(100);
  eq(got.slice(1).map(x => JSON.parse(x)), [{ pins: ["a"], sound: false }, { pins: ["a"], sound: false }]);
  eq([unsaved("pins"), said.length], [false, 2]);
  push("ui", 9); await rest(60); eq([got.length, unsaved("ui"), said.length], [4, false, 3]);      // refused: not sent for ever
  process.exit(0);
})().catch(e => { console.error(e.message); process.exit(1); });
"""
    r = subprocess.run([node, "-"], input=js, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-800:]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

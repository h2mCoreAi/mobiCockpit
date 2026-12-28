"""Pairing tablets (cockpit/pairing.py and its place in cockpit/web.py). This PC only, on free ports, with a request made to look as if it came from a tablet."""
import json
import pathlib
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cockpit import errors, pairing, store, web  # noqa: E402
from cockpit.settings import Settings  # noqa: E402
from cockpit.state import State  # noqa: E402

FOLDER = r"C:\Users\somebody\StarCitizen\LIVE"


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def refused(fn, *a):
    try:
        fn(*a)
    except errors.Refused as e:
        return str(e)
    raise AssertionError("not refused")


def wrong(code):
    return "%08d" % ((int(code) + 1) % 10 ** 8)


def test_a_code_works_once_and_only_for_a_while():
    clock = Clock()
    p = pairing.Pairing(clock=clock)
    assert "no code" in refused(p.pair, "12345678", "a")
    code, left = p.show()
    assert len(code) == 8 and code.isdigit() and left == 600 and p.show()[0] == code
    token = p.pair(" %s-%s " % (code[:4], code[4:]), "a", "Mozilla/5.0 (Linux; Android 13; SM-T870)")
    assert p.knows(token) and not p.knows("") and not p.knows(None) and not p.knows(token + "x")
    assert p.listed()[0]["name"] == "Android device" and set(p.listed()[0]) == {"id", "name", "added", "seen"}
    refused(p.pair, code, "b")                                                 # used up
    code, _ = p.show()
    clock.t += 601
    assert "no code" in refused(p.pair, code, "b")
    assert p.show()[1] == 600


def test_guessing_is_limited():
    clock = Clock()
    p = pairing.Pairing(clock=clock)
    code, _ = p.show()
    for _ in range(pairing.TRIES_EACH):
        assert "not the code" in refused(p.pair, wrong(code), "a")
    assert "Wait a minute" in refused(p.pair, code, "a")                       # even the right one
    clock.t += 61
    assert p.knows(p.pair(code, "a"))
    code, _ = p.show()
    for n in range(pairing.TRIES_ALL):                                         # from many addresses: the code itself goes
        refused(p.pair, wrong(code), "h%d" % n)
    assert "no code" in refused(p.pair, code, "z")
    for odd in ("", "x" * 32, "\ud800", "１２３４５６７８"):
        p.show()
        refused(p.pair, odd, "o" + odd[:1])


def test_the_list_is_kept_without_the_key_and_a_device_can_be_forgotten():
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "paired.json"
        p = pairing.Pairing(path)
        one, two = p.pair(p.show()[0], "a", "iPad"), p.pair(p.show()[0], "b", "<b>odd</b>")
        assert one not in path.read_text() and two not in path.read_text() and "odd" not in path.read_text()
        q = pairing.Pairing(path, today=lambda: "2030-01-02")
        assert q.knows(one) and q.knows(two)
        q.seen(one)
        assert [d["seen"] for d in pairing.Pairing(path).listed()].count("2030-01-02") == 1
        q.forget(q.listed()[0]["id"])
        assert not q.knows(one) and q.knows(two) and not pairing.Pairing(path).knows(one)
        q.forget("all")
        assert pairing.Pairing(path).listed() == []
        path.write_text('{"devices": [{"id": 5}]}')
        assert pairing.Pairing(path).listed() == [] and (pathlib.Path(tmp) / "paired.json.bad").exists()


def test_a_locked_list_lets_nobody_in_and_is_not_overwritten():
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "paired.json"
        p = pairing.Pairing(path)
        token = p.pair(p.show()[0], "a")
        before, real, tries = path.read_bytes(), pathlib.Path.read_bytes, store.READ_TRIES

        def locked(self):
            if self.name == "paired.json":
                raise PermissionError(13, "held")
            return real(self)
        pathlib.Path.read_bytes, store.READ_TRIES = locked, 1
        try:
            p = pairing.Pairing(path)
            assert not p.knows(token)
            for do in (lambda: p.pair(p.show()[0], "b"), lambda: p.forget("all")):
                try:
                    do()
                    raise AssertionError("written over a file that could not be read")
                except store.Unreadable:
                    pass
        finally:
            pathlib.Path.read_bytes, store.READ_TRIES = real, tries
        assert path.read_bytes() == before
        p.file._next = 0
        assert p.knows(token)                                                  # readable again: the tablet is back by itself


def test_the_oldest_device_makes_room():
    p = pairing.Pairing()
    tokens = []
    for n in range(pairing.MAX_DEVICES + 1):
        p.today = lambda n=n: "2026-01-%02d" % (n + 1) if n < 31 else "2026-02-%02d" % (n - 30)
        tokens.append(p.pair(p.show()[0], "a"))
    assert len(p.listed()) == pairing.MAX_DEVICES and not p.knows(tokens[0]) and all(map(p.knows, tokens[1:]))


class Net:
    """A server, asked as the PC or as a device on the network."""

    def __init__(self, tmp):
        self.state, self.settings, self.pairs = State(), Settings(tmp), pairing.Pairing(pathlib.Path(tmp) / "paired.json")
        self.settings.update({"game_dir": FOLDER}, trusted=True)
        self.state.set_setup({"state": "ok", "message": "", "game_dir": FOLDER})
        self.state.set_game({"path": FOLDER + r"\Game.log", "status": "reading"})
        self.on = True
        self.hooks = {"pairing": self.pairs, "lan_on": lambda: self.on, "lan_urls": lambda: ["http://192.168.1.40:8750/"]}
        self.srv = web.make_server("127.0.0.1", 0, self.state, self.settings, hooks=self.hooks)
        self.base, self.real = "http://127.0.0.1:%d" % self.srv.server_address[1], web.is_loopback
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        web.is_loopback = self.real
        self.srv.shutdown()
        self.srv.server_close()

    def open(self, path, body=None, cookie=None, lan=True, **headers):
        web.is_loopback = (lambda ip: False) if lan else self.real
        if cookie:
            headers["Cookie"] = cookie
        r = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(), headers=headers)
        return urllib.request.urlopen(r, timeout=5)

    def ask(self, path, body=None, cookie=None, lan=True, **headers):
        try:
            with self.open(path, body, cookie, lan, **headers) as r:
                return r.status, r.read().decode("utf-8", "replace"), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), e.headers

    def pair(self):
        code = json.loads(self.ask("/api/pair", lan=False)[1])["code"]
        got = self.ask("/api/pair", {"code": code})
        assert got[0] == 200, got
        return got[2]["Set-Cookie"].split(";")[0]


def test_only_the_pc_switches_tablet_access():
    with tempfile.TemporaryDirectory() as tmp, Net(tmp) as net:
        assert net.ask("/api/pair", {"on": False}, lan=False)[0] == 400                                  # started without the window host: no switch
        assert json.loads(net.ask("/api/app", lan=False)[1])["lan_switch"] is False
    with tempfile.TemporaryDirectory() as tmp, Net(tmp) as net:
        asked = []
        net.hooks["lan_set"] = asked.append
        cookie = net.pair()
        for lan in (True, False):
            assert json.loads(net.ask("/api/app", cookie=cookie, lan=lan)[1])["lan_switch"] is not lan
        assert net.ask("/api/pair", {"on": False})[0] in (400, 403) and net.ask("/api/pair", {"on": False}, cookie=cookie)[0] == 400       # a device, paired or not
        assert net.ask("/api/pair", {"on": False}, lan=False, Origin="http://evil.example")[0] == 403      # another website on this PC
        for bad in ({"on": 1}, {"on": "yes"}, {"on": True, "forget": "x"}):
            assert net.ask("/api/pair", bad, lan=False)[0] == 400, bad
        assert asked == []
        code, said, _ = net.ask("/api/pair", {"on": False}, lan=False)
        assert code == 200 and asked == [False] and json.loads(said)["error"] is None
        assert net.ask("/api/settings", {"lan": True}, cookie=cookie)[0] == 400                            # and not through the settings either


def test_an_unpaired_device_sees_only_the_pairing_page():
    with tempfile.TemporaryDirectory() as tmp, Net(tmp) as net:
        source = (ROOT / "cockpit" / "web.py").read_text(encoding="utf-8")
        import re
        paths = set(re.findall(r'self\.path == "(/[^"]*)"', source)) - {"/"}
        assert len(paths) > 20
        for path in sorted(paths):
            for body in (None, {}):
                if path == "/api/pair" and body is not None:
                    continue
                code, said, _ = net.ask(path, body)
                assert code == 403 and said == "This device is not paired with mobiCockpit.", (path, code, said[:80])
        for path in ("/", "/?tab=flight&bare=1"):
            code, page, headers = net.ask(path)
            assert code == 200 and "Code from the PC" in page and "EventSource" not in page
            assert "sha256-" in headers["Content-Security-Policy"] and "Set-Cookie" not in headers
        for cookie in ("mobicockpit_1=x", "%s=" % "mobicockpit_%d" % net.srv.server_address[1], "mobicockpit_%d=guess" % net.srv.server_address[1]):
            assert net.ask("/api/state", cookie=cookie)[0] == 403
        assert net.ask("/api/state", lan=False)[0] == 200                      # the PC itself needs nothing


def test_a_device_pairs_once_and_then_works_without_the_folders():
    with tempfile.TemporaryDirectory() as tmp, Net(tmp) as net:
        shown = json.loads(net.ask("/api/pair", lan=False)[1])
        assert shown["url"] == "http://192.168.1.40:8750/" and shown["qr"] and shown["devices"] == []
        assert net.ask("/api/pair", {"code": wrong(shown["code"])})[0] == 400
        assert net.ask("/api/pair", {"code": shown["code"]}, Origin="http://evil.example")[0] == 403
        for bad in ({"forget": "all"}, {"code": 5}, {"code": "1" * 40}, [], {"code": shown["code"], "x": 1}):
            assert net.ask("/api/pair", bad)[0] == 400, bad
        code, _, headers = net.ask("/api/pair", {"code": shown["code"]})
        cookie = headers["Set-Cookie"]
        assert code == 200 and "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Max-Age=" in cookie
        cookie = cookie.split(";")[0]
        code, page, headers = net.ask("/", cookie="other=1; " + cookie)
        assert code == 200 and "EventSource" in page and headers["Set-Cookie"].startswith(cookie)
        for path in ("/api/settings", "/api/state", "/api/app"):
            code, said, _ = net.ask(path, cookie=cookie)
            assert code == 200 and "somebody" not in said, path
        with net.open("/events", cookie=cookie) as r:
            assert "somebody" not in r.readline().decode()
        assert "somebody" in net.ask("/api/settings", lan=False)[1] and "somebody" in net.ask("/api/state", lan=False)[1]
        assert net.ask("/api/pair", cookie=cookie)[0] == 404                   # the code and the list stay on the PC
        assert "Set-Cookie" not in net.ask("/", lan=False)[2]


def test_a_forgotten_device_is_out_at_once_also_from_an_open_stream():
    with tempfile.TemporaryDirectory() as tmp, Net(tmp) as net:
        cookie = net.pair()
        with net.open("/events", cookie=cookie) as r:
            r.readline()
            r.readline()
            ident = json.loads(net.ask("/api/pair", lan=False)[1])["devices"][0]["id"]
            left = json.loads(net.ask("/api/pair", {"forget": ident}, lan=False)[1])
            assert left["devices"] == []
            web.is_loopback = lambda ip: False
            net.state.set_status(True, "connected")                            # the next update is not sent any more
            t0 = time.monotonic()
            assert r.read() == b"" and time.monotonic() - t0 < 4
        assert net.ask("/api/state", cookie=cookie)[0] == 403


def test_no_code_while_tablet_access_is_off():
    with tempfile.TemporaryDirectory() as tmp, Net(tmp) as net:
        net.on = False
        got = json.loads(net.ask("/api/pair", lan=False)[1])
        assert got == {"on": False, "code": None, "left": 0, "url": None, "qr": None, "devices": [], "error": None} and net.pairs.code is None


def test_an_open_stream_ends_when_tablet_access_is_switched_off():
    with tempfile.TemporaryDirectory() as tmp, Net(tmp) as net:
        cookie = net.pair()
        with net.open("/events", cookie=cookie) as r:
            r.readline()
            r.readline()
            net.srv.shutdown()
            net.srv.server_close()
            net.state.nudge()
            t0 = time.monotonic()
            assert r.read() == b"" and time.monotonic() - t0 < 4


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

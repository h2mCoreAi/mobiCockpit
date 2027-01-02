"""The web server itself (cockpit/web.py): the headers of every answer, slow and stuck clients, the limits, and what an error may say.
Everything runs on this PC only, on free ports, with made-up data."""
import base64
import hashlib
import json
import pathlib
import re
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cockpit import applog, errors, store, web  # noqa: E402
from cockpit.settings import Settings  # noqa: E402
from cockpit.state import State  # noqa: E402

SECRET = r"C:\Users\somebody\secret.json"


class Server:
    """A server on a free port, with some of web's limits changed for the test."""

    def __init__(self, hooks=None, settings=None, **limits):
        self.state, self.keep = State(), {k: getattr(web, k) for k in limits}
        for k, v in limits.items():
            setattr(web, k, v)
        self.srv = web.make_server("127.0.0.1", 0, self.state, settings, hooks=hooks)
        self.port = self.srv.server_address[1]
        self.url = "http://127.0.0.1:%d" % self.port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.srv.shutdown()
        self.srv.server_close()
        for k, v in self.keep.items():
            setattr(web, k, v)

    def ask(self, path, body=None, **headers):
        r = urllib.request.Request(self.url + path, data=None if body is None else json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(r, timeout=5) as a:
                return a.status, a.headers, a.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def raw(self, data):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        s.sendall(data)
        return s


def everything(s):
    out = b""
    try:
        while part := s.recv(65536):
            out += part
    except OSError:
        pass
    return out


def until(ok, secs=5):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if ok():
            return True
        time.sleep(0.01)
    return False


def test_every_answer_carries_the_security_headers():
    def boom():
        raise RuntimeError("x")
    with Server({"gamesettings": boom, "launch": lambda w: {}}) as s:
        answers = {p: s.ask(p) for p in ("/", "/labels.json", "/api/state", "/fonts/Orbitron-Bold.ttf", "/nothing", "/api/gamesettings")}
        answers["refused"] = s.ask("/api/launch", {"action": "launch"}, Origin="http://evil.example")
        answers["other name"] = s.ask("/", Host="evil.example")
        with urllib.request.urlopen(s.url + "/events", timeout=5) as r:
            answers["/events"] = (r.status, r.headers, b"")
        assert [answers[k][0] for k in ("/", "/nothing", "/api/gamesettings", "refused", "other name", "/events")] == [200, 404, 500, 403, 403, 200]
        for name, (_, h, _) in answers.items():
            assert h["X-Frame-Options"] == "DENY" and h["X-Content-Type-Options"] == "nosniff" and h["Referrer-Policy"] == "same-origin", name
            assert h["Cross-Origin-Resource-Policy"] == "same-origin" and len(h.get_all("Content-Security-Policy")) == 1, name
            csp = h["Content-Security-Policy"]
            assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp and ("script-src" in csp) == (name == "/"), name
        with s.raw(b"BREW /tea HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n") as c:           # an answer Python makes by itself
            assert b"X-Frame-Options: DENY" in everything(c)


def test_the_page_may_run_its_own_script_and_nothing_else():
    html = (web.STATIC / "index.html").read_bytes()
    text = html.decode("utf-8")
    assert text.count("<script") == text.count("</script") == 1                   # another one would need its own hash
    assert not re.search(r"<[a-z][^>]*\son[a-z]+\s*=\s*[\"']", text) and "javascript:" not in text      # these would not run
    assert not re.search(r"\beval\(|new Function\(", text)
    own = text.replace("\r\n", "\n").split("<script>")[1].split("</script>")[0]      # browsers hash the text with plain line ends
    want = "script-src 'sha256-%s';" % base64.b64encode(hashlib.sha256(own.encode("utf-8")).digest()).decode()
    lf = html.replace(b"\r\n", b"\n")
    for page in (lf, lf.replace(b"\n", b"\r\n")):
        csp = web.page_csp(page)
        assert want in csp and "connect-src 'self' https://feedback.h2mcore.ai" in csp and "unsafe-eval" not in csp, csp
        assert "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]


def test_a_client_that_stops_halfway_does_not_keep_a_thread():
    with Server({"fps": lambda c: None}, REQUEST_SECONDS=0.6) as s:
        t0 = time.monotonic()
        half = [s.raw(b""), s.raw(b"GET / HT"), s.raw(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nX-A: ")]
        body = s.raw(b"POST /api/fps HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 50\r\n\r\n{\"cl")
        assert until(lambda: s.srv.links.held)
        said = everything(body)
        assert b" 400 " in said and b"did not arrive completely" in said, said
        assert all(everything(c) == b"" for c in half)
        assert until(lambda: not s.srv.links.held) and time.monotonic() - t0 < 4
        for c in half + [body]:
            c.close()


def test_a_client_that_sends_a_byte_now_and_then_is_cut_off_too():
    with Server(REQUEST_SECONDS=0.6) as s:
        c, t0 = s.raw(b"GET / HTTP/1.1\r\nX-A: "), time.monotonic()
        try:
            while time.monotonic() - t0 < 5:
                c.sendall(b"a")
                time.sleep(0.1)
            raise AssertionError("still connected")
        except OSError:
            pass
        finally:
            c.close()
        assert until(lambda: not s.srv.links.held)


def test_a_client_that_does_not_read_is_cut_off():
    big = b"x" * 40_000_000
    with Server({"mesh": lambda cls: ("ready", big)}, SEND_SECONDS=0.5) as s:
        with s.raw(b"GET /api/mesh?c=demo_arms HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n") as c:
            assert until(lambda: s.srv.links.held)
            assert until(lambda: not s.srv.links.held)                             # its thread is free although the client is still there
            assert len(everything(c)) < len(big)
        assert s.ask("/api/mesh?c=demo_arms")[2] == big                            # who reads gets all of it


def test_open_streams_have_a_limit_and_a_closed_one_makes_room():
    with Server(MAX_STREAMS_HERE=3) as s:
        streams = [urllib.request.urlopen(s.url + "/events", timeout=5) for _ in range(3)]
        assert all(r.readline().startswith(b"data: {") for r in streams)
        code, _, said = s.ask("/events")
        assert code == 503 and b"Close one" in said
        assert s.ask("/api/state")[0] == 200                                       # everything else goes on
        streams.pop().close()

        def room():
            s.state.set_status(False, str(time.monotonic()))                       # a new frame: the server notices who left
            return s.srv.streams.held.get("127.0.0.1", 0) < 3
        assert until(room)
        streams.append(urllib.request.urlopen(s.url + "/events", timeout=5))
        assert streams[-1].readline().startswith(b"data: {")
        for r in streams:
            r.close()


def test_the_limits_leave_room_for_normal_use_and_for_this_pc():
    p = web._Places(web.MAX_STREAMS, web.MAX_STREAMS_HERE)
    assert all(p.take("127.0.0.1") for _ in range(8 + 2 * 6))                      # every window the app can open and two full browsers
    assert all(p.take("192.168.1.20") for _ in range(2 * 6))                       # a tablet with two full browsers
    while p.take("192.168.1.20"):
        pass
    assert p.held["192.168.1.20"] == web.MAX_STREAMS[0] and p.take("192.168.1.21")      # another tablet still can
    for i in range(30, 60):
        while p.take("192.168.1.%d" % i):
            pass
    assert sum(n for a, n in p.held.items() if a != "127.0.0.1") == web.MAX_STREAMS[1] and p.take("127.0.0.1")      # the network cannot use up this PC's
    before = p.held["192.168.1.20"]
    p.give("192.168.1.20")
    assert p.held["192.168.1.20"] == before - 1 and p.take("192.168.1.99")
    links = web._Places(web.MAX_LINKS)
    assert all(links.take("127.0.0.1") for _ in range(500))                        # this PC has no limit on connections


def test_an_error_gets_a_proper_answer_without_a_path_and_goes_to_the_log():
    errs = [OSError(5, "Input/output error", SECRET), PermissionError(13, "Permission denied", SECRET), ValueError("bad text in " + SECRET), KeyError(SECRET)]
    said, d = [], tempfile.mkdtemp()

    def fail(*a, **k):
        raise errs[len(said) % len(errs)]
    applog.setup(d)
    try:
        with Server({"gamesettings": fail, "keybinds": fail, "hangar": fail, "industry": fail}) as s:
            for ask in (lambda: s.ask("/api/gamesettings"), lambda: s.ask("/api/keybinds"), lambda: s.ask("/api/hangar", {"remove": "A"}), lambda: s.ask("/api/industry", {})) * 4:
                code, _, body = ask()
                said.append((code, body.decode()))
    finally:
        applog.setup(None)
    assert {c for c, _ in said} == {500}
    log = (pathlib.Path(d) / "errors.log").read_text(encoding="utf-8")
    assert "a request from the page failed" in log and "ValueError" in log and "KeyError" in log and "PermissionError" in log
    for text in [t for _, t in said] + [log]:
        assert "somebody" not in text and "secret" not in text and "output error" not in text, text
    assert any("locked by another program" in t for _, t in said) and all(t for _, t in said)


def test_messages_that_help_stay():
    def closed(want):
        raise errors.Refused("Close the game first.")
    with tempfile.TemporaryDirectory() as d, Server({"industry": closed}, Settings(d)) as s:
        assert s.ask("/api/industry", {})[::2] == (400, b"Close the game first.")
        code, _, said = s.ask("/api/settings", {"pins": 5})
        assert code == 400 and said == b"wrong kind of value for pins"
        with s.raw(b"POST /api/settings HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 5\r\n\r\n{\"pin") as c:
            assert b"the request is not valid JSON" in everything(c)
        deep = b"[" * 200000
        with s.raw(b"POST /api/settings HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: %d\r\n\r\n" % len(deep) + deep) as c:
            assert b" 400 " in everything(c)
    assert errors.plain(store.Unreadable()).startswith("the saved file cannot be read")
    assert "disk is full" in errors.plain(OSError(28, "No space left on device", SECRET)) and "errors.log" in errors.plain(TypeError(SECRET))


def test_as_administrator_the_server_stays_on_this_pc():
    from cockpit import elevated, runner
    asked, real, real_admin = [], runner.make_server, elevated.is_admin

    def refuse(host, *a):
        asked.append(host)
        raise OSError("stop here: nothing has been started")
    runner.make_server = refuse
    try:
        with tempfile.TemporaryDirectory() as tmp:
            Settings(tmp).update({"lan": True}, trusted=True)
            a = runner.make_parser().parse_args(["--settings-dir", tmp, "--no-log", "--no-gamelog", "--mock"])
            for admin in (True, False):
                elevated.is_admin = lambda admin=admin: admin
                try:
                    runner.start(a)
                except OSError:
                    pass
            assert asked == ["127.0.0.1", "0.0.0.0"], asked
            assert Settings(tmp).get()["lan"] is True                    # the choice is kept
    finally:
        runner.make_server, elevated.is_admin = real, real_admin


def test_the_deck_s_files_are_part_of_the_page_and_of_its_security_policy():
    from cockpit import web
    raw, page = (web.STATIC / "index.html").read_bytes(), web.dashboard()
    assert raw.count(b"<!--deck.css-->") == raw.count(b"<!--deck.js-->") == 1 and b"<!--deck." not in page
    js = (web.STATIC / "deck.js").read_bytes()
    assert js in page and b"</script" not in js and b"</style" not in (web.STATIC / "deck.css").read_bytes()
    scripts = len(web._SCRIPT.findall(page))
    assert scripts == len(web._SCRIPT.findall(raw)) + 1 and web.page_csp(page).count("'sha256-") == scripts      # the deck's script runs, and by its own hash


def test_what_moves_to_the_top_of_the_deck():
    """Runs deck.js's own SLOTS and arrange in node: the order in a place, the gap between two keys, and nothing new under a finger."""
    import re
    import shutil
    import subprocess
    from cockpit import web
    js = (web.STATIC / "deck.js").read_text(encoding="utf-8")
    part = js[js.index("  const SLOTS = ["):js.index("  // ---- may a tap go out")]
    ids = re.findall(r'\["(\w+)", \w+\]', part)
    assert len(ids) == len(set(ids)) == 7 and all('{ id: "%s"' % i in js for i in ids), ids      # an id without a key would stop the whole Deck
    assert "press(" not in part
    node = shutil.which("node")
    if not node:
        print("skipped: no Node on this PC, the Deck's top places not checked")
        return
    script = """
let now = 10000; Date.now = () => now; const window = { matchMedia: () => ({ matches: true }) }, fingers = new Set(), on = {};
const SWAP_MS = 600, gearWarn = () => on.gear, linedUp = () => on.qt, powerOff = () => on.power, shieldsWrong = () => on.off, shieldHelp = () => on.low, missile = () => on.missile;
%s
const see = (want, why) => { arrange(); const got = SLOTS.map(s => s.id).join(); if (got !== want) { console.error(why + ": " + got); process.exit(1); } };
see(",,,", "calm");
on.missile = 1; see(",,decoy,noise", "a missile, at once"); on.missile = 0; see(",,,", "over");
now += 50; on.missile = 1; see(",,decoy,noise", "the next missile, at once"); on.missile = 0;
on.qt = 1; see("v_toggle_qdrive_engagement,,,", "lined up");
fingers.add(1); on.gear = 1; see("v_toggle_qdrive_engagement,,,", "a finger is down"); fingers.clear();
see(",,,", "the gap"); now += 599; see(",,,", "still the gap"); now += 1; see("v_toggle_landing_system,,,", "gear first");
on.gear = on.qt = 0; on.off = 1; see(",v_power_toggle_shields,,", "shields off");
on.off = 0; on.low = 1; see(",,,", "the gap"); now += 600; see(",power_shields,,", "shields low");
""" % part
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stderr

if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

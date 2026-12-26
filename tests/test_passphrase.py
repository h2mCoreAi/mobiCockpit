"""The telemetry passphrase (game 5.0.205+ refuses a stream without it): user.cfg reading, saving, the client's metadata and status, the API."""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from concurrent import futures

import grpc

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import client, mock, passphrase  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402


def _cfg(text):
    d = tempfile.mkdtemp()
    with open(os.path.join(d, "user.cfg"), "w", encoding="utf-8") as f:
        f.write(text)
    return d


def test_user_cfg_is_read_only_and_the_last_line_wins():
    assert passphrase.from_cfg(_cfg("server.game.telemetry.enabled = 1\nserver.game.telemetry.passphrase = MySecret123\n")) == "MySecret123"
    assert passphrase.from_cfg(_cfg("server.game.telemetry.passphrase=a\nserver.game.telemetry.passphrase = b b\n")) == "b b"        # spaces inside are kept
    assert passphrase.from_cfg(_cfg("server.game.telemetry.passphrase = \"quoted\"\r\n")) == "quoted"
    assert passphrase.from_cfg(_cfg("-- server.game.telemetry.passphrase = no\n; server.game.telemetry.passphrase = no\n")) == ""      # commented out
    assert passphrase.from_cfg(_cfg("g_language = english\n")) == "" and passphrase.from_cfg(_cfg("server.game.telemetry.passphrase =\n")) == ""
    assert passphrase.from_cfg(_cfg("server.game.telemetry.passphrase = caf\u00e9\n")) == ""                                         # not printable ASCII: the game would not use it
    assert passphrase.from_cfg(tempfile.mkdtemp()) == "" and passphrase.from_cfg(None) == "" and passphrase.from_cfg("Z:/no/such/folder") == ""
    d = _cfg("server.game.telemetry.passphrase = x\n")
    before = open(os.path.join(d, "user.cfg"), "rb").read()
    passphrase.Passphrase(os.path.join(d, "t.json"), lambda: d).get()
    assert open(os.path.join(d, "user.cfg"), "rb").read() == before                                                                   # never written


def test_typed_passphrase_is_kept_and_user_cfg_wins():
    d = tempfile.mkdtemp()
    path = os.path.join(d, "telemetry.json")
    p = passphrase.Passphrase(path, lambda: None)
    assert p.get() == "" and p.source() == ""
    p.set("  abc DEF 123  ")
    assert p.get() == "abc DEF 123" and p.source() == "typed"
    assert passphrase.Passphrase(path).get() == "abc DEF 123"                                                                         # survives a restart
    for bad in ("x" * 129, "tab\there", "caf\u00e9", 5, None):
        try:
            p.set(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    assert p.get() == "abc DEF 123"
    cfg = _cfg("server.game.telemetry.passphrase = fromcfg\n")
    q = passphrase.Passphrase(path, lambda: cfg)
    assert q.get() == "fromcfg" and q.source() == "user.cfg"                                                                          # the game uses user.cfg, so it wins
    p.set("")
    assert p.get() == "" and passphrase.Passphrase(path).get() == ""
    open(path, "w").write("{damaged")
    assert passphrase.Passphrase(path).get() == ""
    open(path, "w").write(json.dumps({"passphrase": "bad\u00e9"}))
    assert passphrase.Passphrase(path).get() == ""


def _run(port, secret, pp):
    server, _ = mock.serve("127.0.0.1:%d" % port, passphrase=secret)
    st, stop = State(), threading.Event()
    threading.Thread(target=client.run, args=("127.0.0.1:%d" % port, st, stop), kwargs={"passphrase": pp}, daemon=True).start()
    return server, st, stop


def _wait(st, cond, secs=12):
    end = time.time() + secs
    while time.time() < end:
        if cond(st.snapshot()):
            return True
        time.sleep(0.1)
    return False


def test_the_client_sends_the_passphrase_and_says_what_is_wrong():
    # a game that wants one, and the app has none
    p = passphrase.Passphrase(os.path.join(tempfile.mkdtemp(), "t.json"), lambda: None)
    server, st, stop = _run(2961, "game-secret", p)
    try:
        assert _wait(st, lambda s: s["auth"]["state"] == "needed")
        s = st.snapshot()
        assert not s["connected"] and "needs the telemetry passphrase" in s["status"] and s["auth"]["source"] == ""
        p.set("wrong")                                                                                                                  # a wrong one
        assert _wait(st, lambda s: s["auth"] == {"state": "refused", "source": "typed"})
        assert "refused" in st.snapshot()["status"]
        p.set("game-secret")                                                                                                            # the right one, typed while the app runs
        assert _wait(st, lambda s: s["connected"] and s["fps"] >= 0 and s["fields"] and s["auth"]["state"] == ""), st.snapshot()["status"]
        assert "game-secret" not in json.dumps(st.snapshot())                                                                           # never in what the page gets
    finally:
        stop.set()
        server.stop(0)
    # a game that wants none still works without one
    server, st, stop = _run(2962, None, None)
    try:
        assert _wait(st, lambda s: s["connected"] and s["fields"])
        assert st.snapshot()["auth"]["state"] == ""
    finally:
        stop.set()
        server.stop(0)
    # user.cfg is the source
    cfg = _cfg("server.game.telemetry.passphrase = cfg-secret\n")
    server, st, stop = _run(2963, "cfg-secret", passphrase.Passphrase(os.path.join(tempfile.mkdtemp(), "t.json"), lambda: cfg))
    try:
        assert _wait(st, lambda s: s["connected"] and s["auth"] == {"state": "", "source": "user.cfg"})
    finally:
        stop.set()
        server.stop(0)


def test_the_api_sets_it_on_the_pc_and_never_returns_it():
    d = tempfile.mkdtemp()
    p = passphrase.Passphrase(os.path.join(d, "t.json"), lambda: None)
    st = State()
    srv = make_server("127.0.0.1", 8788, st, hooks={"passphrase": p.act})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def post(body, origin=None):
            req = urllib.request.Request("http://127.0.0.1:8788/api/passphrase", data=body, headers={"Content-Type": "application/json", **({"Origin": origin} if origin else {})})
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as e:
                return e.code, None
        code, body = post(b'{"passphrase": "topsecret"}')
        assert code == 200 and "topsecret" not in body and json.loads(body) == {"ok": True, "source": "typed"} and p.get() == "topsecret"
        assert post(b'{"passphrase": 5}')[0] == 400 and post(b'{"other": "x"}')[0] == 400 and post(b'[]')[0] == 400
        assert post(json.dumps({"passphrase": "x" * 129}).encode())[0] == 400 and post(b'{"passphrase": "bad\\u00e9"}')[0] == 400
        assert post(b'{"passphrase": "a", "x": 1}')[0] == 400
        assert post(b'{"passphrase": "evil"}', "http://evil.example")[0] == 403 and p.get() == "topsecret"
        with urllib.request.urlopen("http://127.0.0.1:8788/api/state", timeout=5) as r:
            assert "topsecret" not in r.read().decode()
        assert post(b'{"passphrase": ""}')[0] == 200 and p.get() == ""
    finally:
        srv.shutdown()
        srv.server_close()


def test_a_port_that_answers_with_an_error_does_not_hide_the_next_one():
    wrong = grpc.server(futures.ThreadPoolExecutor(2))                                      # another program: it has no such service
    a = wrong.add_insecure_port("127.0.0.1:0")
    wrong.start()
    server, _ = mock.serve("127.0.0.1:2964")
    st, stop = State(), threading.Event()
    threading.Thread(target=client.run, args=("127.0.0.1:%d,127.0.0.1:2964" % a, st, stop), daemon=True).start()
    try:
        assert _wait(st, lambda s: s["connected"] and s["fields"]), st.snapshot()["status"]
    finally:
        stop.set()
        server.stop(0)
        wrong.stop(0)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

import json
import pathlib
import sys
import threading
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from cockpit import client, mock
from cockpit.state import State
from cockpit.web import make_server
from cockpit.wire import encode, flatten


def test_roundtrip():
    msg = {1: {1: 12.5, 2: {1: 3.0, 2: 6.0}}, 2: True, 3: "NORMAL", 4: [1.0, 2.0], 5: 70}
    flat = flatten(encode(msg))
    assert flat["1.1"] == 12.5, flat
    assert flat["1.2.2"] == 6.0
    assert flat["2"] == 1
    assert flat["3"] == "NORMAL"
    assert flat["4[0]"] == 1.0 and flat["4[1]"] == 2.0
    assert flat["5"] == 70


def test_garbage_does_not_crash():
    for blob in (b"\xff\xff\xff", b"\x0a\x05ab", b"\x00"):
        try:
            flatten(blob)
        except ValueError:
            pass


def test_events_captured_once():
    s = State()
    s.update({"6.1.1.1": 100.0})
    s.update({"5.1.1": 3})
    s.update({"5.1.1": 3})                       # same event still in the next frame: not a new one
    s.update({"6.1.1.1": 100.0})
    s.update({"5.1[0].1": 2, "5.1[1].1": 6})
    types = [e["type"] for e in s.snapshot()["events"]]
    assert types == [3, 2, 6], types


def test_change_log(tmp_path=None):
    import tempfile
    from cockpit.logger import ChangeLogger
    d = pathlib.Path(tempfile.mkdtemp()) / "t.log"
    labels = {"3.2.9.2": {"name": "vehicle.state.power.engines", "type": "bool"},
              "3.2.8.3.1": {"name": "vehicle.state.flight.instruments.speed", "type": "float"},
              "3.2.7.6": {"name": "vehicle.state.annunciators.qdrv", "type": "enum",
                          "enum": {"1": "ANN_NOMINAL", "2": "ANN_OFF"}}}
    lg = ChangeLogger(d, labels)
    snap = lambda f, ev=(): {"connected": True, "status": "streaming", "fields": f, "events": list(ev)}
    lg.feed(snap({"3.2.9.2": 1, "3.2.8.3.1": 0.0, "3.2.7.6": 2}))
    lg.feed(snap({"3.2.9.2": 0, "3.2.8.3.1": 0.5, "3.2.7.6": 1}))           # engines off, qdrv nominal, speed jitter
    lg.feed(snap({"3.2.9.2": 0, "3.2.8.3.1": 80.0, "3.2.7.6": 1}, [{"t": time.time(), "type": 3}]))
    text = d.read_text(encoding="utf-8")
    assert "vehicle.state.power.engines | on -> off" in text, text
    assert "annunciators.qdrv | off -> nominal" in text, text
    assert "instruments.speed | 0 -> 80" in text, text
    assert "speed | 0 -> 0.5" not in text, text          # jitter inside the dead-band is not logged
    assert "| EVENT |" in text, text


def test_end_to_end_mock():
    server, _ = mock.serve("127.0.0.1:2953")
    state, stop = State(), threading.Event()
    threading.Thread(target=client.run, args=("127.0.0.1:2953", state, stop), daemon=True).start()
    web = make_server("127.0.0.1", 8761, state)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    try:
        for _ in range(50):
            if state.snapshot()["fields"]:
                break
            time.sleep(0.1)
        snap = json.load(urllib.request.urlopen("http://127.0.0.1:8761/api/state", timeout=3))
        assert snap["connected"] and "1.1" in snap["fields"], snap
        assert b"mobiCockpit" in urllib.request.urlopen("http://127.0.0.1:8761/").read()
    finally:
        stop.set()
        web.shutdown()
        server.stop(0)


def test_offline_status():
    state, stop = State(), threading.Event()
    threading.Thread(target=client.run, args=("127.0.0.1:2999", state, stop), daemon=True).start()
    time.sleep(4.5)
    stop.set()
    s = state.snapshot()
    assert not s["connected"] and "no telemetry server" in s["status"], s


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

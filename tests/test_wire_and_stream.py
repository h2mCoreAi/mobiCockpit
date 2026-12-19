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


def test_schema_string_is_never_read_as_a_nested_message():
    blob = encode({3: {2: {1: "A12345678"}}})                         # 'A' = field 8 fixed64 + 8 bytes: also a valid message
    assert flatten(blob) == {"3.2.1.8": 4050765991979987505}           # without the schema it is ambiguous
    assert flatten(blob, types={"3.2.1": "string"}) == {"3.2.1": "A12345678"}
    assert flatten(encode({1: "\x01\x02"}), types={"1": "string"}) == {"1": "0102"}       # not printable: shown as hex
    assert flatten(encode({1: ""}), types={"1": "string"}) == {"1": ""}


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
        assert snap["connected"] and "6.1.1.1" in snap["fields"], snap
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


def test_packed_repeated_floats_are_decoded_one_per_item():
    import struct

    def v(n):
        out = b""
        while True:
            b = n & 0x7F
            n >>= 7
            out += bytes([b | (0x80 if n else 0)])
            if not n:
                return out

    def ld(f, payload):
        return v((f << 3) | 2) + v(len(payload)) + payload
    types = {"3.2.10.2": "float", "3.2.10.1": "float"}
    packed = lambda xs: ld(3, ld(2, ld(10, ld(2, struct.pack("<%df" % len(xs), *xs)))))                    # noqa: E731
    f = flatten(packed([1.0, 0.5, 0.25, 0.0]), types=types)                                                # the shield faces: front, back, left, right
    assert f == {"3.2.10.2[0]": 1.0, "3.2.10.2[1]": 0.5, "3.2.10.2[2]": 0.25, "3.2.10.2[3]": 0.0}, f
    assert flatten(packed([0.5]), types=types) == {"3.2.10.2": 0.5}                                        # one face: same key as the unpacked form
    assert flatten(packed([1.0, 2.0]), types=types) == {"3.2.10.2[0]": 1.0, "3.2.10.2[1]": 2.0}
    nan = float("nan")
    assert flatten(packed([nan, 1.0]), types=types) == {"3.2.10.2[0]": None, "3.2.10.2[1]": 1.0}           # "no value" stays None
    assert flatten(packed([1.0, 0.5]), types=None)["3.2.10.2"] == struct.pack("<2f", 1.0, 0.5).hex()        # without the schema it is still the old hex string
    unpacked = ld(3, ld(2, ld(10, b"".join(v((2 << 3) | 5) + struct.pack("<f", x) for x in (1.0, 0.5)))))
    assert flatten(unpacked, types=types) == {"3.2.10.2[0]": 1.0, "3.2.10.2[1]": 0.5}                      # the unpacked form agrees


def test_mock_scenes_are_shaped_like_the_game():
    f = flatten(mock.frame(5.0, "foot"))
    assert f["6.2.1"] == 1 and "3.2.2" not in f and f["6.3.3"] == 1                 # on foot, breathable
    f = flatten(mock.frame(5.0, "flight"))
    assert f["6.2.1"] == 3 and f["6.2.2"] == 1 and f["3.2.2"].startswith("AEGS_") and "4.4[0].1" in f
    f = flatten(mock.frame(5.0, "alerts"))
    assert f["3.2.7.10"] == 5 and f["3.2.7.9"] == 3                              # missile major flashing, hit minor
    assert f["6.1.2.1"] / f["6.1.2.2"] < 0.15 and "6.3.3" not in f               # critical oxygen, no air (false is omitted)
    f = flatten(mock.frame(30.0, "alerts"))
    assert f["6.2.1"] == 2 and "3.2.2" not in f and "6.3.3" not in f              # EVA without air: the banner case
    assert "3.2.2" not in flatten(mock.frame(5.0, "demo")) and "3.2.2" in flatten(mock.frame(30.0, "demo"))
    assert all(v not in (0, False, "") for v in flatten(mock.frame(30.0, "demo")).values())   # zero values are not sent


def test_events_in_one_frame_get_distinct_times():
    s = State()
    s.update({"5.1[0].1": 3, "5.1[1].1": 4})                   # two events on the same frame
    ts = [e["t"] for e in s.snapshot()["events"]]
    assert len(ts) == 2 and ts[0] < ts[1], ts                  # readers de-duplicate by time


def test_logger_uses_labels_that_arrive_later_and_survives_a_bad_folder():
    import tempfile
    from cockpit.logger import ChangeLogger
    with tempfile.TemporaryDirectory() as d:
        labels = {}                                            # empty at start: the first run fills it afterwards
        lg = ChangeLogger(pathlib.Path(d) / "t.log", labels)
        labels["1"] = {"name": "speed", "type": "float"}
        assert lg._meta("1")[0] == "speed"
        blocker = pathlib.Path(d) / "file"
        blocker.write_text("x", encoding="utf-8")
        bad = ChangeLogger(blocker / "sub" / "t.log")          # the folder cannot be created
        bad.feed({"connected": True, "status": "streaming", "fields": {"1": 1.0}, "events": []})


def test_reader_thread_survives_an_unexpected_error():
    state, stop = State(), threading.Event()
    real, calls = client.grpc.insecure_channel, []

    def boom(target):
        calls.append(target)
        raise RuntimeError("surprise")

    client.grpc.insecure_channel = boom
    try:
        th = threading.Thread(target=client.run, args=("127.0.0.1:2998", state, stop), daemon=True)
        th.start()
        time.sleep(0.3)
        assert th.is_alive() and calls and "telemetry error" in state.snapshot()["status"]
    finally:
        stop.set()
        client.grpc.insecure_channel = real


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

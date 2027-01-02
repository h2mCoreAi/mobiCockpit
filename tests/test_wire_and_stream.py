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


def _stream_state():
    import time

    class Counting(State):
        def __init__(self):
            super().__init__()
            self.seen = []

        def update(self, frame):
            self.seen.append(frame.get("1.1"))
            super().update(frame)
    return Counting(), time


def test_a_resent_frame_counts_once():
    st, time = _stream_state()
    server, _ = mock.serve("127.0.0.1:2964", header=True, repeat=3)
    stop = threading.Event()
    threading.Thread(target=client.run, args=("127.0.0.1:2964", st, stop), daemon=True).start()
    try:
        time.sleep(2.0)
    finally:
        stop.set()
        server.stop(0)
    assert len(st.seen) >= 5 and len(set(st.seen)) == len(st.seen), st.seen          # each frame number once, though every frame arrived three times
    assert st.seen == sorted(st.seen)


def test_frames_without_a_number_are_all_taken():                                       # game 4.10 had no header: nothing to compare, nothing skipped
    st, time = _stream_state()
    server, _ = mock.serve("127.0.0.1:2965")
    stop = threading.Event()
    threading.Thread(target=client.run, args=("127.0.0.1:2965", st, stop), daemon=True).start()
    try:
        time.sleep(1.5)
    finally:
        stop.set()
        server.stop(0)
    assert len(st.seen) >= 5 and set(st.seen) == {None}


def test_a_stream_that_stops_counting_is_reported_frozen_and_recovers_by_itself():
    st, time = _stream_state()
    old = client.FREEZE_SECS
    client.FREEZE_SECS = 1.5
    server, _ = mock.serve("127.0.0.1:2966", header=True, stall_after=5)
    stop = threading.Event()
    threading.Thread(target=client.run, args=("127.0.0.1:2966", st, stop), daemon=True).start()
    try:
        end = time.time() + 10
        while time.time() < end and "no new frames" not in st.snapshot()["status"]:
            time.sleep(0.1)
        s = st.snapshot()
        assert "no new frames" in s["status"] and not s["connected"], s["status"]       # open, but the numbers stopped rising
        assert len(st.seen) == 5                                                        # the resent last frame was not counted again
    finally:
        client.FREEZE_SECS = old
        stop.set()
        server.stop(0)
    # a stream that keeps counting is never called frozen, and a frozen one that moves again is connected again
    st2, time = _stream_state()
    server, _ = mock.serve("127.0.0.1:2967", header=True)
    stop = threading.Event()
    client.FREEZE_SECS = 1.5
    threading.Thread(target=client.run, args=("127.0.0.1:2967", st2, stop), daemon=True).start()
    try:
        time.sleep(3.5)
        s = st2.snapshot()
        assert s["connected"] and "no new frames" not in s["status"]
    finally:
        client.FREEZE_SECS = old
        stop.set()
        server.stop(0)


def test_retry_delay_doubles_to_ten_seconds_with_a_little_jitter():
    for attempt, base in [(0, 1), (1, 2), (2, 4), (3, 8), (4, 10), (9, 10), (50, 10)]:
        for _ in range(50):
            d = client.backoff(attempt)
            assert base * 0.8 - 1e-9 <= d <= base * 1.2 + 1e-9, (attempt, d)
    assert len({round(client.backoff(2), 6) for _ in range(20)}) > 1                    # not always the same


def test_a_newly_typed_passphrase_is_tried_at_once():
    import os
    import tempfile
    import time
    from cockpit import passphrase
    p = passphrase.Passphrase(os.path.join(tempfile.mkdtemp(), "t.json"), lambda: None)
    st = State()
    server, _ = mock.serve("127.0.0.1:2968", passphrase="open-sesame")
    stop = threading.Event()
    threading.Thread(target=client.run, args=("127.0.0.1:2968", st, stop), kwargs={"passphrase": p}, daemon=True).start()
    try:
        end = time.time() + 10
        while time.time() < end and st.snapshot()["auth"]["state"] != "needed":
            time.sleep(0.05)
        time.sleep(0.5)                                                                 # now the client is pausing before its next try
        t0 = time.time()
        p.set("open-sesame")
        while time.time() < t0 + 2.4 and not st.snapshot()["connected"]:
            time.sleep(0.05)
        assert st.snapshot()["connected"], "still waiting after %.1f s" % (time.time() - t0)   # not after the full 3 s pause
    finally:
        stop.set()
        server.stop(0)


def test_the_ground_scene_has_a_seat_and_weapons_but_no_vehicle_block():
    f = flatten(mock.frame(30.0, "ground"))
    assert f["6.2.3"].startswith("TMBL_Nova_SCItem_Seat") and f["4.4.1"].startswith("HRST_Nova") and not any(k.startswith("3.") for k in f)


def test_the_tracked_contract_is_kept_between_frames():
    st = State()
    actor = {"6.1.1.1": 100.0}
    st.update({**actor, "6.2.7.1": 1, "6.2.7.2.1": "c-1", "6.2.7.2.2": "Cargo run", "6.2.7.2.3": "Covalex", "6.2.7.2.4.1": "Deliver 1/5", "6.2.7.2.5": 1, "6.2.7.2.6": 5, "6.2.7.2.7": 1800000000000})
    c = st.snapshot()["contract"]
    assert c["title"] == "Cargo run" and c["giver"] == "Covalex" and c["objective"] == "Deliver 1/5" and c["done"] == 1 and c["total"] == 5 and c["revision"] == 1 and c["details"]
    st.update({**actor, "6.2.7.1": 1})                                                  # later frames of the same revision carry no details: keep them
    assert st.snapshot()["contract"]["title"] == "Cargo run"
    st.update({"9.1": 3})                                                               # no actor (menu, loading): says nothing, clears nothing
    assert st.snapshot()["contract"]["title"] == "Cargo run"
    st.update({**actor, "6.2.7.1": 2})                                                  # a new revision: the old details are stale until the new ones come
    c = st.snapshot()["contract"]
    assert c["revision"] == 2 and c["title"] == "" and not c["details"]
    st.update({**actor, "6.2.7.1": 2, "6.2.7.2.2": "Cargo run", "6.2.7.2.5": 2, "6.2.7.2.6": 5})
    c = st.snapshot()["contract"]
    assert c["title"] == "Cargo run" and c["done"] == 2 and c["giver"] == "" and c["ends_ms"] is None      # fields the game left out are empty
    st.update({**actor})                                                                # an actor and no tracked contract: none is tracked
    assert st.snapshot()["contract"] == {}
    st.update({**actor, "6.2.7.2.2": "Details before the revision"})                    # revision 0 is not sent (proto3), the details are
    assert st.snapshot()["contract"]["title"] == "Details before the revision"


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
    f = flatten(mock.frame(5.0, "fight"))                                         # the On foot visor's scene: on foot and healthy at first
    assert f["6.2.1"] == 1 and f["6.1.1.1"] == 100 and "3.2.2" not in f and "6.2.8" not in f
    f = flatten(mock.frame(13.0, "fight"))
    assert 40 < f["6.1.1.1"] < 50 and f["6.2.8"] == 2 and "5.1.1" not in f        # after a burst of hits, wanted, no event yet
    f = flatten(mock.frame(40.1, "fight"))
    assert "6.1.1.1" not in f and f["6.1.1.2"] == 100 and f["5.1.1"] == 6         # health at zero is left out (proto3) while the max stays; ACTOR_DOWNED
    assert flatten(mock.frame(54.1, "fight"))["5.1.1"] == 5 and flatten(mock.frame(54.1, "fight"))["6.1.1.1"] == 100     # ACTOR_RESPAWN, full health
    assert "6.3.3" not in flatten(mock.frame(62.0, "fight")) and "6.3.3" in flatten(mock.frame(5.0, "fight"))        # the air turns bad for a few seconds
    assert flatten(mock.frame(76.0, "fight"))["9.2"] == 1 and flatten(mock.frame(68.0, "fight"))["6.1.10"] == 3      # menu open, overdosed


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
        until = time.monotonic() + 10                          # a slow build machine needs more than a fixed 0.3 s (stopped the first build of v0.7.19)
        while "telemetry error" not in state.snapshot()["status"] and time.monotonic() < until:
            time.sleep(0.02)
        assert th.is_alive() and calls and "telemetry error" in state.snapshot()["status"]
    finally:
        stop.set()
        client.grpc.insecure_channel = real


def test_a_hydrogen_level_of_no_value_does_not_break_later_frames():
    ship, fuel = "AEGS_Gladius_1", "3.2.8.3.2"
    state = State()
    state.update({"3.2.2": ship, "3.2.8.3.1": 90.0, fuel: None})          # the game's "no value" (cockpit/wire.py gives None)
    state.update({"3.2.2": ship, "3.2.8.3.1": 91.0})                      # raised TypeError before
    snap = state.snapshot()
    assert snap["seq"] == 2 and snap["fields"]["3.2.8.3.1"] == 91.0 and fuel not in snap["fields"]        # unknown, never "empty"
    state.update({"3.2.2": ship, "3.2.8.3.1": 92.0, fuel: 0.01})
    state.update({"3.2.2": ship, "3.2.8.3.1": 93.0, fuel: None})
    state.update({"3.2.2": ship, "3.2.8.3.1": 94.0})
    assert state.snapshot()["fields"][fuel] == 0.0                         # the last real level was nearly empty: a missing one is still 0


def test_the_passphrase_goes_to_this_pc_only():
    from cockpit import client
    for t in ("127.0.0.1:2942", "localhost:50051", "[::1]:2942", "127.0.0.2:1"):
        assert client.is_local(t), t
    for t in ("192.168.1.5:2942", "example.org:2942", "127.0.0.1.example.org:2942", "localhost.example.org:1", "0.0.0.0:2942", ""):
        assert not client.is_local(t), t


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

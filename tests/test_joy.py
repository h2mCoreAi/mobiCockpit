r"""Controller reading and the throttle logic (cockpit/joy.py). Plain asserts; the device layer is faked, plus one read-only smoke test of the
real winmm layer that passes with or without a stick plugged in. Run: .venv\Scripts\python tests\test_joy.py"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import joy  # noqa: E402


def test_normalise_and_shape():
    assert joy.normalise(0, 0, 65535) == -1.0 and joy.normalise(65535, 0, 65535) == 1.0
    assert abs(joy.normalise(32767.5, 0, 65535)) < 1e-9
    assert joy.normalise(70000, 0, 65535) == 1.0 and joy.normalise(-5, 0, 65535) == -1.0          # out of range is clamped
    assert joy.normalise(5, 10, 10) == 0.0 and joy.normalise(5, 10, 3) == 0.0                         # a broken range reads as centre
    assert joy.shape(0.5) == 0.5 and joy.shape(0.5, reverse=True) == -0.5
    assert joy.shape(0.01, deadzone=0.02) == 0.0 and joy.shape(-0.03, deadzone=0.02) == -0.03


def test_detent_crossing():
    assert joy.detent_crossed(-0.2, 0.2, 0.0) and joy.detent_crossed(0.2, -0.2, 0.0)
    assert joy.detent_crossed(0.1, 0.5, 0.5) and not joy.detent_crossed(0.5, 0.6, 0.5)               # onto it counts going up, leaving does not
    assert not joy.detent_crossed(0.3, 0.3, 0.3) and not joy.detent_crossed(0.1, 0.2, 0.9)


def test_pick_axis_prefers_the_throttle_over_a_sprung_stick_axis():
    ranges = {("a", "X"): (-1.0, 1.0), ("a", "Z"): (-1.0, 0.8), ("a", "Y"): (-0.01, 0.01)}
    ends = {("a", "X"): (0.0, 0.01), ("a", "Z"): (-1.0, 0.8), ("a", "Y"): (0.0, 0.0)}               # X swept wide but sprang back
    assert joy.pick_axis(ranges, ends=ends) == ("a", "Z")
    assert joy.pick_axis(ranges) == ("a", "X")                                                       # without end info the widest sweep wins
    assert joy.pick_axis({("a", "X"): (0.0, 0.1)}) is None                                           # too little travel
    still = {("a", "X"): (-1.0, 1.0)}
    assert joy.pick_axis(still, ends={("a", "X"): (0.0, 0.0)}) == ("a", "X")                         # all sprang back: falls back to the sweep


def test_detector_collects_samples():
    d = joy.Detector()
    assert d.result() is None
    for i in range(20):
        d.feed({("s", "X"): 0.0 if i % 2 else 0.4, ("s", "Z"): -1.0 + i * 0.1, ("s", "Y"): 0.0})
    assert d.result() == ("s", "Z") and d.samples == 20


def test_axis_stats_hint_and_deadzone():
    s = joy.AxisStats()
    assert "Move the throttle" in s.hint() and s.suggested_deadzone() == joy.MIN_DEADZONE
    for _ in range(10):
        s.add(0.9)
    assert "Hold the throttle still" in s.hint()
    for i in range(joy.REST_WINDOW):
        s.add(0.9 + (0.01 if i % 2 else 0.0))
    assert s.rest_jitter is not None and "far end" in s.hint() and "near end" in s.hint(reverse=True)
    assert s.suggested_deadzone() >= 0.02 and s.lo == 0.9 and s.hi == 0.91
    s.reset()
    assert s.raw is None and s.rest_value is None


def test_device_identity_survives_a_new_plug_order():
    a, b = joy.device_key(0x231D, 0x0201, 0), joy.device_key(0x231D, 0x0201, 1)
    assert a == "231d:0201#0" and b == "231d:0201#1" and a != b
    old = [{"id": 0, "key": a, "name": "Stick"}, {"id": 1, "key": b, "name": "Stick"}]
    new = [{"id": 5, "key": b, "name": "Stick"}, {"id": 6, "key": a, "name": "Stick"}]                # ids changed, keys did not
    assert joy.find_device(new, key=b)["id"] == 5 and joy.find_device(new, key=a)["id"] == 6
    assert joy.find_device(new, key="dead:beef#0", name="Stick")["id"] == 5                          # an unknown key falls back to the name
    assert joy.find_device(new, key="dead:beef#0", name="Other") is None and joy.find_device([], key=a) is None


class FakeWinmm(joy.Winmm):
    """Same read() maths as the real one but over a dict, so the unplug path is tested without hardware."""

    def __init__(self, devices):
        self.devices, self.ok = devices, True

    def list(self):
        return [d["info"] for d in self.devices.values()]

    def read(self, did, device):
        d = self.devices.get(did)
        if d is None or d.get("gone"):
            raise joy.DeviceGone("gone")
        return {a: joy.normalise(d["raw"][a], *device["ranges"][a]) for a in device["axes"]}


def test_fake_layer_reads_and_reports_unplug():
    info = {"id": 3, "key": "1:2#0", "name": "Fake", "axes": ["X", "Z"], "ranges": {"X": (0, 100), "Z": (0, 100)}}
    layer = FakeWinmm({3: {"info": info, "raw": {"X": 50, "Z": 100}}})
    got = layer.read(3, info)
    assert abs(got["X"]) < 0.03 and got["Z"] == 1.0
    layer.devices[3]["gone"] = True
    try:
        layer.read(3, info)
        raise AssertionError("expected DeviceGone")
    except joy.DeviceGone:
        pass


def test_real_winmm_layer_is_read_only_and_safe_with_any_hardware():
    layer = joy.Winmm()
    devs = layer.list()
    assert isinstance(devs, list)
    for d in devs:
        assert d["axes"][:2] == ["X", "Y"] and d["name"] and len(d["key"]) == 11 and set(d["ranges"]) == set(d["axes"])
        for _ in range(3):
            vals = layer.read(d["id"], d)
            assert set(vals) == set(d["axes"]) and all(-1.0 <= v <= 1.0 for v in vals.values())
    ids = {d["id"] for d in devs}
    if layer.ok and 15 not in ids:
        try:
            layer.read(15, {"axes": ["X"], "ranges": {"X": (0, 65535)}})    # an id with no device
            raise AssertionError("expected DeviceGone")
        except joy.DeviceGone:
            pass


def _fake(raw=None, key="1:2#0", axes=("X", "Y", "Z")):
    info = {"id": 3, "key": key, "name": "Fake Stick", "axes": list(axes), "ranges": {a: (0, 100) for a in axes}}
    return FakeWinmm({3: {"info": info, "raw": dict(raw or {"X": 50, "Y": 50, "Z": 0})}}), info


def test_config_is_made_safe():
    d = joy.clean_config({})
    assert d == joy.DEFAULTS and d["enabled"] is False and d["axis"] == "Z"
    c = joy.clean_config({"enabled": 1, "axis": "Q", "deadzone": 9, "reverse": "yes", "device": "x" * 500, "detents": [5, "a", 0.3],
                          "evil": True})
    assert c["enabled"] is False and c["reverse"] is False and c["axis"] == "Z" and c["deadzone"] == joy.DEADZONE_RANGE[1]
    assert len(c["device"]) == 80 and c["detents"] == [1.0, None] and "evil" not in c
    assert joy.clean_config("junk") == joy.clean_config(None) == joy.DEFAULTS
    assert joy.clean_config({"deadzone": float("nan")})["deadzone"] == 0.0 and joy.clean_config({"deadzone": True})["deadzone"] == 0.0
    assert joy.clean_config(joy.clean_config({"axis": "V", "enabled": True})) == joy.clean_config({"axis": "V", "enabled": True})
    assert joy.merge_config({"enabled": True, "axis": "R"}, {"reverse": True, "nope": 1})["axis"] == "R"


def test_bar_and_position_settings_are_made_safe():
    d = joy.clean_config({})
    assert (d["orientation"], d["bar_w"], d["bar_h"], d["bg_opacity"], d["line_opacity"]) == ("vertical", 60, 260, 0.85, 1.0)
    assert d["bar_visible"] is True and d["click_through"] is True and d["centre_zero"] is False                  # safe defaults
    c = joy.clean_config({"orientation": "diagonal", "bar_w": 5, "bar_h": 99999, "bg_opacity": 7, "line_opacity": -1, "bar_visible": False,
                          "click_through": False, "x": 10, "y": 20, "monitor": 3, "pos1": {"x": 1, "y": 2, "monitor": 1}, "pos2": {"x": "a"},
                          "pos_active": 2})
    assert c["orientation"] == "vertical" and c["bar_w"] == joy.BAR_SIZE_RANGE[0] and c["bar_h"] == joy.BAR_SIZE_RANGE[1]
    assert c["bg_opacity"] == 1.0 and c["line_opacity"] == 0.1 and c["bar_visible"] is False and c["click_through"] is False
    assert (c["monitor"], c["x"], c["y"]) == (3, 10, 20) and c["pos1"] == {"monitor": 1, "x": 1, "y": 2} and c["pos2"] is None
    assert c["pos_active"] == 0                                                                                   # slot 2 is empty: not active
    assert joy.clean_config({"bar_visible": 0})["bar_visible"] is True and joy.clean_config({"x": 5})["x"] is None and joy.clean_config({"pos1": {"x": 1, "y": 2}, "pos_active": 1})["pos_active"] == 1
    assert joy.clean_config({"x": float("nan"), "y": 1})["x"] is None and joy.clean_config({"bar_w": float("nan")})["bar_w"] == 60
    assert joy.clean_config(joy.clean_config(c)) == joy.clean_config(c)


def test_home_flash_starts_when_the_value_comes_home():
    layer, info = _fake({"X": 100, "Y": 50, "Z": 50})
    e = joy.Engine(layer, {"enabled": True, "device": "1:2#0", "axis": "X"})
    e.tick(0.0)
    assert not e.home_entered and e.flash_until == 0.0
    layer.devices[3]["raw"]["X"] = 50
    e.tick(1.0)
    assert e.home_entered and abs(e.flash_until - (1.0 + joy.HOME_FLASH_SECONDS)) < 1e-9
    e.tick(1.1)
    assert not e.home_entered                                                                                   # only on the tick it arrives
    layer.devices[3]["raw"]["X"] = 100
    e.tick(2.0)
    layer.devices[3]["raw"]["X"] = 50
    e.tick(3.0)
    assert e.home_entered and e.flash_until > 3.0


def test_engine_off_reads_nothing_and_on_follows_the_axis():
    layer, info = _fake({"X": 50, "Y": 50, "Z": 100})
    e = joy.Engine(layer, {"enabled": False, "device": "1:2#0", "axis": "Z"})
    reads = []
    real = layer.read
    layer.read = lambda *a: (reads.append(1), real(*a))[1]
    e.tick(0.0)
    assert not reads and e.connected is False                                       # off: not a single read
    e.configure({"enabled": True, "device": "1:2#0", "axis": "Z"})
    assert e.tick(1.0) is True and e.connected and e.value == 1.0 and e.snapshot()["device"] == "Fake Stick"
    layer.devices[3]["raw"]["Z"] = 0
    assert e.tick(1.03) and e.value == -1.0
    assert e.tick(1.06) is False                                                    # no change, nothing to publish
    e.configure({"enabled": True, "device": "1:2#0", "axis": "Z", "reverse": True, "deadzone": 0.1})
    e.tick(1.1)
    assert e.value == 1.0 and e.raw == -1.0
    e.configure({"enabled": False, "device": "1:2#0", "axis": "Z"})
    e.tick(2.0)
    assert e.connected is False


def test_engine_survives_unplug_and_finds_the_device_again():
    layer, info = _fake()
    e = joy.Engine(layer, {"enabled": True, "device": "1:2#0", "axis": "X"})
    assert e.tick(0.0) and e.connected
    layer.devices[3]["gone"] = True
    assert e.tick(0.1) and e.connected is False and e.device is None               # unplugged: the handle is dropped, nothing raises
    layer.read = lambda *a: (_ for _ in ()).throw(AssertionError("must not read a device that is gone"))
    for i in range(10):
        e.tick(0.2 + i * 0.1)                                                      # inside the rescan window: no reads, no listing
    layer.devices[3]["gone"] = False
    layer.read = FakeWinmm.read.__get__(layer)
    assert e.tick(0.1 + joy.RESCAN_SECONDS + 0.1) is True                          # after the rescan interval it is found and read at once
    assert e.connected is True and e.device["key"] == "1:2#0"


def test_engine_wrong_device_or_axis_is_not_connected_and_does_not_guess():
    layer, info = _fake(axes=("X", "Y"))
    e = joy.Engine(layer, {"enabled": True, "device": "9:9#0", "axis": "X"})
    e.tick(0.0)
    assert e.connected is False and e.device is None                                # a saved device that is absent is not swapped for another
    e = joy.Engine(layer, {"enabled": True, "device": "1:2#0", "axis": "V"})
    e.tick(0.0)
    assert e.connected is False                                                     # the device has no axis V
    e = joy.Engine(layer, {"enabled": True, "axis": "Y"})                           # nothing saved yet: the first device is used
    e.tick(0.0)
    assert e.connected is True and e.device["key"] == "1:2#0"
    assert joy.Engine(FakeWinmm({}), {"enabled": True}).tick(0.0) is False         # no devices at all


def test_engine_detents_and_detect():
    layer, info = _fake({"X": 0, "Y": 50, "Z": 0})
    e = joy.Engine(layer, {"enabled": True, "device": "1:2#0", "axis": "X", "detents": [0.0, None]})
    e.tick(0.0)
    layer.devices[3]["raw"]["X"] = 100
    e.tick(0.1)
    assert e.crossed == [0]                                                         # -1 -> 1 crossed the detent at 0
    e.tick(0.2)
    assert e.crossed == []
    e.start_detect()
    raw = layer.devices[3]["raw"]
    for i in range(int(joy.DETECT_SECONDS * 30) + 3):
        raw["Z"] = min(100, i * 2)                                                  # Z sweeps and stays; X (the stick) sprang back
        raw["X"] = 50 + (30 if i % 2 else 0)
        e.tick(1.0 + i / 30.0)
    assert e.detected == ("1:2#0", "Z") and e.detector is None


def test_settings_page_asks_scan_preview_detect_and_off_reads_nothing_otherwise():
    layer, info = _fake({"X": 0, "Y": 0, "Z": 100})
    reads = []
    orig = layer.read
    layer.read = lambda did, d: (reads.append(did), orig(did, d))[1]
    e = joy.Engine(layer, {"enabled": False, "device": "1:2#0", "axis": "Z"})
    assert not e.active(0.0)
    e.tick(0.0)
    assert reads == [] and e.devices == []                                          # off and not asked: nothing is read, nothing listed
    e.ask("scan", 1.0)
    assert e.active(1.0)
    e.tick(1.0)
    assert [d["key"] for d in e.devices] == ["1:2#0"] and reads == [] and not e.want_scan   # a scan lists; it does not read
    e.ask("preview", 2.0)
    e.tick(2.0)
    d = e.detail()
    assert reads and e.connected and d["axes"]["Z"] == 1.0 and d["devices"][0]["axes"] == ["X", "Y", "Z"] and d["device_key"] == "1:2#0"
    assert e.active(2.0 + joy.PREVIEW_SECONDS - 0.1) and not e.active(2.0 + joy.PREVIEW_SECONDS + 0.1)
    n = len(reads)
    e.tick(2.0 + joy.PREVIEW_SECONDS + 1)                                           # the page went away: reading stops by itself
    assert len(reads) == n and not e.connected and e.detail()["axes"] == {}
    e.ask("bogus", 3.0)
    assert not e.active(3.0 + joy.PREVIEW_SECONDS + 1)
    e.ask("detect", 10.0)
    for i in range(int(joy.DETECT_SECONDS * 30) + 3):
        layer.devices[3]["raw"]["Z"] = min(100, i * 2)
        e.tick(10.0 + i / 30.0)
    out = e.detail()["detected"]
    assert out["axis"] == "Z" and out["device"] == "1:2#0" and out["device_name"] == "Fake Stick"


def test_chirp_sounds_are_valid_wavs_and_play_in_short_threads():
    import io
    import wave
    from cockpit import chirp
    for kind, (hz, ms) in chirp.KINDS.items():
        w = wave.open(io.BytesIO(chirp.wav_for(kind)))
        assert w.getnchannels() == 1 and w.getframerate() == 22050 and abs(w.getnframes() - 22050 * ms // 1000) <= 1
    assert chirp.KINDS["lost"][0] < chirp.KINDS["home"][0] and chirp.KINDS["lost"][1] > chirp.KINDS["home"][1]   # the alert sounds different
    played = []
    t = chirp.play("home", 3, play_once=lambda d: played.append(len(d)))
    t.join(2)
    assert len(played) == 3 and not t.is_alive()                                    # nothing stays running afterwards
    assert chirp.play("nope", 1) is None and chirp.play("home", 0) is None and chirp.play("home", "x") is None
    chirp.play("home", 99, play_once=lambda d: played.append(1)).join(5)
    assert len(played) == 13                                                        # capped at 10
    boom = chirp.play("lost", 1, play_once=lambda d: 1 / 0)
    boom.join(2)
    assert not boom.is_alive()                                                      # a failing sound is silent


def test_chirp_plan_cooldown_off_and_preview_are_quiet():
    from cockpit import chirp
    layer, info = _fake({"X": 0, "Y": 0, "Z": 0})
    cfg = joy.clean_config({"enabled": True, "device": "1:2#0", "axis": "X", "detents": [0.5, None], "chirp_detent": [True, False], "chirp_count": 3})
    e, last = joy.Engine(layer, cfg), {}
    raw = layer.devices[3]["raw"]
    e.tick(0.0)
    assert chirp.plan(e, e.cfg, 0.0, last) == []                                    # the first read is not "came home" and not a crossing
    raw["X"] = 100
    e.tick(0.1)
    assert chirp.plan(e, e.cfg, 0.1, last) == [("detent", 1)]                       # crossed 0.5 on the way up
    raw["X"] = 50                                                                   # raw 50 of 0..100 is the centre: home
    e.tick(0.2)
    got = chirp.plan(e, e.cfg, 0.2, last)
    assert ("home", 3) in got and ("detent", 1) in got                              # came home, and crossed the 0.5 detent on the way down
    raw["X"] = 100
    e.tick(0.3)
    raw["X"] = 50
    e.tick(0.4)
    assert [k for k, n in chirp.plan(e, e.cfg, 0.4, last) if k == "home"] == []     # inside the cooldown (2 s): no second tick
    raw["X"] = 100
    e.tick(3.0)
    raw["X"] = 50
    e.tick(3.1)
    assert ("home", 3) in chirp.plan(e, e.cfg, 3.1, last)                           # after it: again
    layer.devices[3]["gone"] = True
    e.tick(3.2)
    assert e.lost and chirp.plan(e, e.cfg, 3.2, last) == [("lost", 1)]
    e.tick(3.3)
    assert not e.lost                                                               # once, not on every tick
    layer.devices[3]["gone"] = False
    e.tick(9.0)                                                                     # found again, at home: no stale chirp or crossing
    assert e.connected and not e.home_entered and e.crossed == [] and not e.lost
    off = dict(e.cfg, enabled=False)
    e.lost = e.home_entered = True
    e.crossed = [0]
    assert chirp.plan(e, off, 99.0, {}) == []                                       # feature off (the page only previewing): silent
    quiet = dict(e.cfg, chirp_home=False, chirp_lost=False, chirp_detent=[False, False])
    assert chirp.plan(e, quiet, 99.0, {}) == []


def test_chirp_settings_are_clamped_and_the_service_plays():
    import time
    c = joy.clean_config({"chirp_count": 99, "chirp_cooldown": 0, "chirp_detent": [1, True, True], "chirp_home": "x", "chirp_lost": 0})
    assert c["chirp_count"] == 10 and c["chirp_cooldown"] == 0.5 and c["chirp_detent"] == [False, True]
    assert c["chirp_home"] is True and c["chirp_lost"] is True                      # only an explicit false turns them off
    assert joy.clean_config({"chirp_count": True, "chirp_cooldown": float("nan")})["chirp_count"] == 1
    layer, info = _fake({"X": 100, "Y": 0, "Z": 0})
    cfg = {"enabled": True, "device": "1:2#0", "axis": "X", "chirp_cooldown": 0.5}
    heard = []
    svc = joy.Service(lambda: cfg, lambda s: None, layer, sound=lambda k, n: heard.append((k, n)))
    svc.start()
    time.sleep(0.3)
    layer.devices[3]["raw"]["X"] = 50
    time.sleep(0.4)
    layer.devices[3]["gone"] = True
    time.sleep(0.4)
    svc.stop()
    assert ("home", 1) in heard and ("lost", 1) in heard and svc.error is None


def test_service_publishes_changes_at_a_limited_rate_and_stops():
    import threading
    import time
    layer, info = _fake({"X": 0, "Y": 0, "Z": 0})
    cfg = {"enabled": False, "device": "1:2#0", "axis": "Z"}
    got = []
    svc = joy.Service(lambda: cfg, got.append, layer)
    svc.start()
    time.sleep(0.7)
    assert got == [] or all(g["enabled"] is False for g in got)                     # off: at most one "I am off" message
    n0 = len(got)
    cfg["enabled"] = True
    for i in range(30):
        layer.devices[3]["raw"]["Z"] = i * 3
        time.sleep(0.02)
    time.sleep(0.4)
    assert got and got[-1]["connected"] and got[-1]["value"] > 0.7                  # the last change was published, not dropped
    assert len(got) - n0 <= joy.PUBLISH_HZ * 2 + 3                                  # about 0.6 s of motion: rate limited
    cfg["enabled"] = False
    time.sleep(0.8)
    assert got[-1]["enabled"] is False and got[-1]["connected"] is False
    svc.stop()
    assert not any(t.name == "throttle" for t in threading.enumerate())
    assert svc.error is None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

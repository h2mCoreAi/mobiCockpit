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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

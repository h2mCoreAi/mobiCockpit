r"""Altitude warning tests: settings, the rule, the HUD alert, the overlay's picture and window. Plain asserts; the one window test uses
a stand-in window, so nothing is shown. Run: .venv\Scripts\python tests\test_altitude.py"""
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import altitude, hud, hudwin  # noqa: E402
import paired  # noqa: E402  (tests/paired.py)
from cockpit.settings import Settings  # noqa: E402

LABELS = {"3.2.8.1.2": {"enum": {"0": "G_UNSPECIFIED", "1": "G_RETRACTED", "2": "G_DEPLOYING", "3": "G_DEPLOYED", "4": "G_RETRACTING"}},
          "3.2.13.1": {"enum": {"0": "Q_UNSPECIFIED", "1": "Q_OFF", "2": "Q_IDLE", "3": "Q_ALIGNING", "4": "Q_TRAVELING", "5": "Q_COOLDOWN"}}}
ON = altitude.clean({"hud": True, "overlay": True})


def snap(radar=100.0, connected=True, ship=True, **more):
    f = {"3.2.2": "AEGS_Gladius"} if ship else {}
    if radar is not None:
        f["3.2.8.3.7"] = radar
    f.update({k.replace("_", "."): v for k, v in more.items()})
    return {"connected": connected, "fields": f, "game": {}}


def test_settings_are_made_safe():
    d = altitude.DEFAULTS
    for bad in (None, 1, "x", [], {}, {"on": "false", "warn": "200", "emergency": True, "junk": 1}, {"warn": float("nan")}):
        assert altitude.clean(bad) == d, bad
    c = altitude.clean({"on": False, "hud": True, "overlay": True, "warn": 200.6, "emergency": 3})
    assert c == {"on": False, "hud": True, "overlay": True, "warn": 201, "emergency": 10, "opacity": 100}
    assert altitude.clean({"warn": float("inf"), "emergency": 10 ** 400})["emergency"] == 5000
    assert altitude.clean({"warn": 40, "emergency": 90})["emergency"] == 40          # never above the warning
    assert altitude.clean_spot({"x": -1900, "y": 20.5}) == (-1900, 20)
    for bad in (None, {}, {"x": 1}, {"x": "1", "y": 2}, {"x": float("inf"), "y": 2}, {"x": True, "y": 2}):
        assert altitude.clean_spot(bad) is None, bad


def test_levels():
    def lv(s, cfg=ON):
        altitude._ARM.armed = True                                      # these cases are about a ship already flying
        return hud.altitude_level(s, cfg, LABELS)
    assert lv(snap(200)) == (0, 200) and lv(snap(150)) == (0, 150) and lv(snap(149)) == (1, 149)
    assert lv(snap(50)) == (1, 50) and lv(snap(49)) == (2, 49)
    for radar in (None, 0, -3, "12", True, 5.75e10, 250001):           # no reading, including the live sentinel
        assert lv(snap(radar)) == (0, None), radar
    assert altitude.radar_metres(250000) == 250000
    cleaned = altitude.clean_fields({"3.2.8.3.7": 5.75e10, "3.2.8.3.1": 20})
    assert cleaned["3.2.8.3.7"] is None and cleaned["3.2.8.3.1"] == 20
    assert lv(snap(20), dict(ON, on=False)) == (0, 20)
    assert lv(snap(20, connected=False))[0] == 0 and lv(snap(20, ship=False))[0] == 0
    assert lv(snap(20, **{"3_2_8_1_1": True}))[0] == 0                                  # landed
    for gear, want in ((0, 2), (1, 2), (2, 0), (3, 0), (4, 2)):
        assert lv(snap(20, **{"3_2_8_1_2": gear}))[0] == want, gear
    for qt, want in ((0, 2), (1, 2), (2, 2), (3, 0), (4, 0), (5, 0)):
        assert lv(snap(20, **{"3_2_13_1": qt}))[0] == want, qt
    altitude._ARM.armed = True
    assert hud.altitude_level(snap(20, **{"3_2_13_1": 2}), ON, {})[0] == 2              # no labels yet: it warns


def state(level=0, show=True, overlay=True, **more):
    cfg = dict({"on": True, "hud": False, "overlay": overlay, "opacity": 100}, **more.pop("cfg", {}))
    return dict({"level": level, "show": show, "cfg": cfg, "title": "Altitude", "text": "", "word": "", "value": None}, **more)


def test_hud_alert_strip():
    def cfg(**states):
        return dict(hud.clean_config({}), alerts=states)
    pull = state(2, cfg={"hud": True}, text="PULL UP  -  42 m")
    missile = state(1, cfg={"hud": True}, text="MISSILE WARNING")
    low = state(1, cfg={"hud": True}, text="LOW ALTITUDE  -  120 m")
    assert hud.alerts(snap(42), cfg(altitude=pull)) == [(2, "PULL UP  -  42 m")]
    assert hud.alerts(snap(120), cfg(threat=missile, altitude=low))[0][1].startswith("LOW ALTITUDE")   # first among its level
    assert hud.alerts(snap(120), cfg(altitude=low, threat=dict(missile, level=2)))[0][1] == "MISSILE WARNING"      # red before amber
    assert hud.alerts(snap(42), cfg(altitude=state(2, text="PULL UP"))) == []                          # its HUD toggle is off
    assert hud.alerts(snap(42), cfg(altitude=dict(pull, level=0))) == []
    assert hud.alerts(snap(42), hud.clean_config({})) == [] and hud.alerts(snap(42)) == []
    a = hud.render_main(snap(42), cfg(altitude=pull), 1.0, 0.0, 1.0, LABELS)
    b = hud.render_main(snap(42), hud.clean_config({}), 1.0, 0.0, 1.0, LABELS)
    assert a.tobytes() != b.tobytes()


def test_overlay_picture():
    def pic(level, metres, cfg=ON, t=0.0, k=1.0):
        return hud.render_altitude(snap(metres), level, metres, cfg, k, t)
    assert pic(0, None).size == hud.altitude_size(1.0) and pic(0, None, k=1.5).size == hud.altitude_size(1.5)
    assert pic(2, 42, t=0.0).tobytes() != pic(2, 42, t=0.4).tobytes()                   # red flashes
    assert pic(1, 120, t=0.0).tobytes() == pic(1, 120, t=0.4).tobytes()                 # amber is steady
    seen = {pic(0, 300).tobytes(), pic(0, 300, dict(ON, on=False)).tobytes(), pic(0, 300, dict(ON, move=True)).tobytes(), pic(0, None).tobytes()}
    assert len(seen) == 4


def test_overlay_position():
    mons, size = [(0, 0, 1920, 1080), (1920, 0, 3840, 1080)], (190, 104)
    assert hudwin.overlay_position(None, mons, (865, 156), size) == (865, 156)
    assert hudwin.overlay_position((2500, 300), mons, (0, 0), size) == (2500, 300)
    assert hudwin.overlay_position((-50, 10), mons, (0, 0), size) == (-50, 10)           # partly off, still on a monitor
    assert hudwin.overlay_position((9000, 5000), mons, (0, 0), size) == (3650, 976)      # its monitor is gone
    assert hudwin.overlay_position((-9000, -20), mons, (0, 0), size) == (0, 0)


def test_default_places_do_not_overlap():
    for work, k in (((0, 0, 1920, 1040), 1.0), ((0, 0, 1920, 1040), 1.5), ((0, 0, 2560, 1400), 1.25), ((-1920, 0, 0, 1040), 1.0)):
        places = hudwin.default_places(work, k, ["extra"])
        assert set(places) == set(hudwin.PLACE_ORDER) | {"extra"}
        rects = []
        for aid, (x, y) in places.items():
            if aid == "altitude":
                w, h = hud.altitude_size(k)
            elif aid in ("threat", "hit"):
                w, h = hud.card_size({"big": True}, k)
            else:
                w, h = int(190 * k), int(hudwin.PLACE_HEIGHT.get(aid, 130) * k)
            assert work[0] <= x and x + w <= work[2] and work[1] <= y and y + h <= work[3], (aid, work, k)
            for other, r in rects:
                if aid in ("drugs", "recap", "target", "shipcheck", "debrief", "haul", "refinery", "extra") and k == 1.5:     # full screen: the last cards (overlays are off by default) stack in the corner
                    break
                assert not (x < r[2] and x + w > r[0] and y < r[3] and y + h > r[1]), (aid, other, work, k)
            rects.append((aid, (x, y, x + w, y + h)))
    assert hudwin.default_places((0, 0, 1920, 1040), 1.0)["altitude"] == (865, 156)       # where it always was
    faces = [["FRONT", .5], ["BACK", 1.0], ["LEFT", 0], ["RIGHT", None], ["HULL", .2]]
    assert hud.card_size({"ring": True, "bars": faces}, 1.0)[1] <= hudwin.PLACE_HEIGHT["shields"]


def test_generic_card():
    def pic(s, move=False, t=0.0, k=1.0):
        img = hud.render_card(s, move, k, t)
        assert img.size == hud.card_size(s, k)
        return img.tobytes()
    s = state(0, title="Fuel", value="64%", frac=.64)
    assert pic(s) != pic(s, move=True) and pic(s) != pic(dict(s, cfg={"on": False}))
    red, amber = dict(s, level=2, word="CRITICAL"), dict(s, level=1, word="LOW")
    assert pic(red, t=0.0) != pic(red, t=0.4) and pic(amber, t=0.0) == pic(amber, t=0.4)
    faces = [["FRONT", .5], ["BACK", 1.0], ["HULL", .2]]
    ring = state(0, title="Shields", value="50%", bars=faces, ring=True)
    assert pic(ring) != pic(dict(ring, ring=False))
    assert hud.card_size(state(big=True), 1.0)[0] > hud.card_size(s, 1.0)[0]
    pic(state(2, big=True, word="MISSILE"), k=1.5)
    for odd in ({}, state(value=""), state(1, value="Deliver the package to the far side of the station " * 3),
                state(bars=[["X", None]], frac=None), state(value=12, sub=None, frac=7.0)):
        pic(odd)


class Window:
    shown, drag, through, at, sizing, wide, alpha, box = False, False, None, "none", None, 0, 0, (300, 400, 490, 504)

    def click_through(self, on):
        self.through = on

    def present(self, img, x=None, y=None, alpha=255):
        self.shown, self.at, self.wide, self.alpha = True, None if x is None else (x, y), img.size[0], alpha

    def hide(self):
        self.shown = False

    def rect(self):
        return self.box


def rig(box, spots=None):
    store = Settings(tempfile.mkdtemp())
    spots = spots or hudwin.Spots(MemorySettings(store))
    made = {}
    h = hudwin.Hud(lambda: box["snap"], lambda: None, lambda d: None, get_alerts=lambda: box["states"], get_spot=spots.get,
                   set_spot=spots.set, reset_spots=spots.reset)
    h._new_overlay = lambda aid: made.setdefault(aid, Window())
    cfg, mons = hud.clean_config({"game_only": True}), [(0, 0, 1920, 1080)]             # the HUD off and game_only: neither matters here

    def frame():
        h._lock_expired()
        h._overlay_frame(cfg, 0.0, mons, 1.0, box["states"])
        assert h.info.get("alerts_error") is None, h.info["alerts_error"]
    return h, made, spots, frame


class MemorySettings:
    """Settings without the key whitelist: settings.py belongs to the engine's side."""

    def __init__(self, store):
        self.data = {}

    def ready(self):
        return True

    def get(self):
        return dict(self.data)

    def update(self, changes, trusted=False):
        assert trusted
        for k, v in changes.items():
            if v is None:
                self.data.pop(k, None)
            else:
                self.data[k] = v


def test_one_window_per_alert_and_when_it_shows():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    box = {"snap": snap(300), "states": {"altitude": state(overlay=False), "fuel": state(show=False, title="Fuel")}}
    h, made, _, frame = rig(box)
    frame()
    assert not made                                                                     # nothing is made before it is needed
    box["states"] = {"altitude": state(), "fuel": state(show=True, title="Fuel", cfg={"opacity": 50})}
    frame()
    alt, fuel = made["altitude"], made["fuel"]
    assert alt.shown and fuel.shown and alt.through is True and fuel.through is True and alt.drag is False
    assert alt.alpha == 255 and fuel.alpha == round(50 * 2.55) and alt.at != fuel.at
    box["states"]["fuel"]["show"] = False
    frame()
    assert alt.shown and not fuel.shown
    box["states"] = {}                                                                  # the engine gave nothing
    frame()
    assert not alt.shown


def test_the_lease_for_one_and_for_all():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    box = {"snap": snap(300), "states": {"altitude": state(show=False), "fuel": state(show=False, title="Fuel"),
                                         "money": state(show=False, overlay=False, title="aUEC")}}
    h, made, _, frame = rig(box)
    h.place_overlay("fuel")                                                             # its dialog is open: also outside its seat
    frame()
    assert list(made) == ["fuel"] and made["fuel"].shown and made["fuel"].drag is True and made["fuel"].through is False
    frame()
    assert made["fuel"].at is None                                                      # not repositioned while it can be dragged
    h.place_overlay("*")
    frame()
    assert set(made) == {"fuel", "altitude"} and made["altitude"].through is False      # one with its overlay off stays away
    h.place_overlay(False)
    frame()
    assert not made["fuel"].shown and made["fuel"].through is True and made["altitude"].drag is False
    box["states"]["fuel"]["show"] = True
    h.place_overlay("*")
    frame()
    h.leases = {k: v - hudwin.MOVE_LEASE - 1 for k, v in h.leases.items()}              # the page stopped asking
    h._lock_expired()
    assert made["fuel"].through is True and made["fuel"].drag is False
    frame()
    assert made["fuel"].shown and made["fuel"].through is True
    h.place_overlay("money")
    frame()
    assert "money" not in made
    h.place_overlay("fuel")
    frame()
    box["states"] = {"fuel": {"cfg": {"overlay": True}, "show": True, "bars": 5}}       # a broken state is hidden and locked
    h._overlay_frame(hud.clean_config({}), 0.0, [(0, 0, 1920, 1080)], 1.0, box["states"])
    assert h.info["alerts_error"] and not made["fuel"].shown and made["fuel"].through is True


def test_drag_resize_and_reset_are_saved():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    for aid in ("altitude", "fuel"):
        box = {"snap": snap(300), "states": {aid: state()}}
        h, made, spots, frame = rig(box)
        h.place_overlay(aid)
        frame()
        w = made[aid]
        normal, home = w.wide, w.at
        h._overlay_moved(aid)
        assert spots.get(aid) == ((300, 400), 1.0)
        h._overlay_sizing(aid, normal * 2)                                              # the corner dragged out
        frame()
        assert w.wide == normal * 2 and spots.get(aid)[1] == 1.0
        h._overlay_sized(aid)
        assert spots.get(aid) == ((300, 400), 2.0)
        h._overlay_sizing(aid, 10)                                                      # never too small to find
        assert h._sizing[aid] == altitude.SIZE_RANGE[0]
        h._sizing = {}
        h.place_overlay(False)
        frame()
        assert w.at == (300, 400) and w.wide == normal * 2
        h.place_overlay(aid)
        frame()
        h.reset_overlay("*" if aid == "fuel" else aid)                                  # also while it can be dragged
        frame()
        assert spots.get(aid) == (None, 1.0) and w.wide == normal and w.at == home


def test_saved_keys():
    with tempfile.TemporaryDirectory() as d:
        s = Settings(d)
        s.update({"altitude": {"overlay": True, "warn": 300}})            # the page may write this one
        try:
            s.update({"altitude_spot": {"x": 1, "y": 2}})
            raise AssertionError("the page could set the spot")
        except ValueError:
            pass
        s.update({"altitude_spot": {"x": 1, "y": 2}}, trusted=True)
        assert hudwin.Spots(Settings(d)).get("altitude") == ((1, 2), 1.0)
        hudwin.Spots(s).reset("altitude")
        assert "altitude_spot" not in Settings(d).get()


def test_a_take_off_is_quiet_until_the_ship_has_been_up_to_the_warning_altitude():
    cfg = {"warn": 150, "emergency": 50}

    def at(radar, vs=None, **more):
        f = dict({"3.2.1": 1, "6.2.1": 3, "3.2.8.3.7": radar}, **more)
        if vs is not None:
            f["3.2.8.3.8"] = vs
        return altitude.level({"connected": True, "fields": f}, cfg, "retracted")[0]
    altitude._ARM = altitude.Arming()
    assert at(2, **{"3.2.8.1.1": True}) == 0 and at(8, 5) == 0 and at(40, 20) == 0 and at(120, 20) == 0      # climbing out
    assert at(100, -6) == 0                                                              # a low hop, coming down gently
    assert at(200) == 0 and at(120) == 1 and at(30) == 2                                 # armed: both lines work
    assert at(2, **{"3.2.8.1.1": True}) == 0 and at(30) == 0                             # landing starts over
    assert at(40, -20) == 2 and at(40) == 2                                              # about to hit before ever getting high: speaks, and stays
    altitude._ARM = altitude.Arming()
    assert at(200) == 0 and altitude.level({"connected": True, "fields": {"6.2.1": 1}}, cfg, "")[0] == 0 and at(30) == 0      # left the ship


def test_a_tablet_may_change_what_shows_over_the_game():
    import json
    import tempfile
    import threading
    import urllib.request
    from cockpit import web
    from cockpit.settings import Settings
    from cockpit.state import State
    store = Settings(tempfile.mkdtemp())
    store.update({"altitude": altitude.clean({"overlay": True})})
    srv = web.make_server("127.0.0.1", 0, State(), store, hooks={"pairing": paired.everyone()})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    real = web.is_loopback

    def post(cfg):
        r = urllib.request.Request("http://127.0.0.1:%d/api/settings" % srv.server_address[1], data=json.dumps({"altitude": cfg}).encode())
        urllib.request.urlopen(r, timeout=3).read()
        return store.get()["altitude"]
    try:
        web.is_loopback = lambda host: False                             # as a device on the network would be seen
        got = post({"warn": 300, "overlay": False, "hud": True, "on": False, "opacity": 25})
        assert got["warn"] == 300 and got["power"] is False and got["overlay"] is False and got["hud"] is True and got["opacity"] == 25   # allowed since 2026-12-23
        web.is_loopback = real
        assert post({"overlay": False})["overlay"] is False     # the PC itself may
    finally:
        web.is_loopback = real
        srv.shutdown()
        srv.server_close()


def test_overlay_opacity_is_kept_in_range():
    assert altitude.clean({})["opacity"] == 100 and altitude.clean({"opacity": "50"})["opacity"] == 100
    assert altitude.clean({"opacity": 3})["opacity"] == 25 and altitude.clean({"opacity": 300})["opacity"] == 100
    assert altitude.clean({"opacity": 62.6})["opacity"] == 63


def test_the_page_script_parses():
    """One slip in index.html leaves the whole dashboard blank, and nothing else here runs the script."""
    import re
    import shutil
    import subprocess
    import tempfile
    node = shutil.which("node")
    if not node:
        print("skipped: no Node on this PC, page script not checked")
        return
    page = (pathlib.Path(__file__).resolve().parent.parent / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", page, re.S)
    assert scripts
    for js in scripts:
        f = pathlib.Path(tempfile.mkdtemp()) / "page.js"
        f.write_text('"use strict";' + js, encoding="utf-8")            # the stricter grammar finds more slips; same line numbers
        r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-800:]


def test_a_jumping_radar_does_not_flicker_the_warning():
    s = altitude.Steady()
    assert s.update(2, 200, 10.0, False) == (2, 200)
    assert s.update(1, 1580, 10.5, False) == (2, 200)                     # the higher reading is only just gone
    assert s.update(2, 240, 11.0, False) == (2, 240)                      # back again: the newest reading
    assert s.update(0, 1600, 13.9, False) == (2, 240)
    assert s.update(1, 1580, 14.0, False) == (1, 1580)                    # gone for STEADY_SECONDS: step down
    assert s.update(2, 40, 14.2, False) == (2, 40)                        # rising is never delayed
    assert s.update(0, 40, 14.3, True) == (0, 40)                         # gear down or landed ends it at once
    assert s.update(0, 1600, 14.4, False) == (0, 1600)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

r"""Altitude warning tests: settings, the rule, the HUD alert, the overlay's picture and window. Plain asserts; the one window test uses
a stand-in window, so nothing is shown. Run: .venv\Scripts\python tests\test_altitude.py"""
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import altitude, hud  # noqa: E402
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
    for radar in (None, 0, -3, "12", True):                            # no reading
        assert lv(snap(radar)) == (0, None), radar
    assert lv(snap(20), dict(ON, on=False)) == (0, 20)
    assert lv(snap(20, connected=False))[0] == 0 and lv(snap(20, ship=False))[0] == 0
    assert lv(snap(20, **{"3_2_8_1_1": True}))[0] == 0                                  # landed
    for gear, want in ((0, 2), (1, 2), (2, 0), (3, 0), (4, 2)):
        assert lv(snap(20, **{"3_2_8_1_2": gear}))[0] == want, gear
    for qt, want in ((0, 2), (1, 2), (2, 2), (3, 0), (4, 0), (5, 0)):
        assert lv(snap(20, **{"3_2_13_1": qt}))[0] == want, qt
    altitude._ARM.armed = True
    assert hud.altitude_level(snap(20, **{"3_2_13_1": 2}), ON, {})[0] == 2              # no labels yet: it warns


def test_hud_alert_strip():
    altitude._ARM.armed = True
    cfg = dict(hud.clean_config({}), altitude=ON, labels=LABELS)
    assert hud.alerts(snap(42), cfg) == [(2, "PULL UP  -  42 m")]
    assert hud.alerts(snap(120), cfg) == [(1, "LOW ALTITUDE  -  120 m")]
    assert hud.alerts(snap(42, **{"3_2_7_10": 5}), cfg)[0][1].startswith("PULL UP")     # first among the flashing ones
    assert hud.alerts(snap(120, **{"3_2_7_10": 5}), cfg)[0][1] == "MISSILE WARNING"     # an amber one never goes before red
    assert hud.alerts(snap(42), dict(cfg, altitude=dict(ON, hud=False))) == []
    assert hud.alerts(snap(42), hud.clean_config({})) == [] and hud.alerts(snap(42)) == []
    a = hud.render_main(snap(42), cfg, 1.0, 0.0, 1.0, LABELS)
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
    if sys.platform != "win32":
        return
    from cockpit import hudwin
    mons, work, size = [(0, 0, 1920, 1080), (1920, 0, 3840, 1080)], [(0, 0, 1920, 1040), (1920, 0, 3840, 1040)], (190, 104)
    assert hudwin.altitude_position(None, mons, work, size) == (865, 156)
    assert hudwin.altitude_position((2500, 300), mons, work, size) == (2500, 300)
    assert hudwin.altitude_position((-50, 10), mons, work, size) == (-50, 10)           # partly off, still on a monitor
    assert hudwin.altitude_position((9000, 5000), mons, work, size) == (3650, 976)      # its monitor is gone
    assert hudwin.altitude_position((-9000, -20), mons, work, size) == (0, 0)


class Window:
    shown, drag, through, at, sizing, wide = False, False, None, "none", None, 0

    def click_through(self, on):
        self.through = on

    def present(self, img, x=None, y=None, alpha=255):
        self.shown, self.at, self.wide = True, None if x is None else (x, y), img.size[0]

    def hide(self):
        self.shown = False

    def rect(self):
        return 300, 400, 490, 504


def test_overlay_window_follows_the_settings():
    if sys.platform != "win32":
        return
    from cockpit import hudwin
    box = {"snap": snap(300), "alt": None, "spot": None, "size": None}

    def set_spot(x, y):
        box["spot"] = (x, y)

    h = hudwin.Hud(lambda: box["snap"], lambda: None, lambda d: None, get_altitude=lambda: box["alt"], get_spot=lambda: box["spot"], set_spot=set_spot,
                   get_size=lambda: box["size"], set_size=lambda v: box.update(size=v))
    h.alt = w = Window()
    cfg, mons = hud.clean_config({"game_only": True}), [(0, 0, 1920, 1080)]             # the HUD off and game_only: neither matters here
    frame = lambda: h._altitude_frame(cfg, 0.0, mons, 1.0)          # noqa: E731
    frame()
    assert not w.shown                                                                  # off by default
    box["alt"] = {"overlay": True}
    frame()
    assert w.shown and w.through is True and w.drag is False and w.at != "none"
    for s in (snap(300, ship=False), snap(300, connected=False)):
        box["snap"] = s
        frame()
        assert not w.shown
    box["alt"] = {"overlay": True}
    h.place_altitude(True)                                                              # the dialog is open: place it, also outside a ship
    frame()
    assert w.shown and w.drag is True and w.through is False and w.at is not None
    frame()
    assert w.at is None                                                                 # not repositioned while it can be dragged
    h._alt_moved()
    assert box["spot"] == (300, 400)
    normal = w.wide
    h._alt_sizing(normal * 2)                                                           # the corner dragged out
    frame()
    assert w.wide == normal * 2 and box["size"] is None
    h._alt_sized()
    assert box["size"] == 2.0 and box["spot"] == (300, 400)
    h._alt_sizing(10)                                                                   # never too small to find
    assert h._alt_size == altitude.SIZE_RANGE[0]
    h._alt_size = None
    h.place_altitude(False)
    box["snap"] = snap(300)
    frame()
    assert w.at == (300, 400) and w.through is True and w.drag is False and w.wide == normal * 2
    h.place_altitude(True)
    h.move_until -= altitude.MOVE_LEASE + 1                                             # the page stopped asking
    frame()
    assert w.through is True
    box["alt"] = {"overlay": False}
    h.place_altitude(True)
    frame()
    assert not w.shown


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
        again = Settings(d)


def test_the_page_stays_quiet_in_the_same_quantum_states():
    page = (pathlib.Path(__file__).resolve().parent.parent / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    assert "ra >= c.warn || (vs < -12 && ra / -vs < 4)" in page and (altitude.SINK_SPEED, altitude.SINK_SECONDS) == (12.0, 4.0)      # same take-off rule
    assert '["aligning", "traveling", "cooldown"].includes(qt)' in page and altitude.IN_QUANTUM == ("aligning", "traveling", "cooldown")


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


def test_a_tablet_cannot_change_what_shows_over_the_game():
    import json
    import tempfile
    import threading
    import urllib.request
    from cockpit import web
    from cockpit.settings import Settings
    from cockpit.state import State
    store = Settings(tempfile.mkdtemp())
    store.update({"altitude": altitude.clean({"overlay": True})})
    srv = web.make_server("127.0.0.1", 0, State(), store)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    real = web.is_loopback

    def post(cfg):
        r = urllib.request.Request("http://127.0.0.1:%d/api/settings" % srv.server_address[1], data=json.dumps({"altitude": cfg}).encode())
        urllib.request.urlopen(r, timeout=3).read()
        return store.get()["altitude"]
    try:
        web.is_loopback = lambda host: False                             # as a device on the network would be seen
        got = post({"warn": 300, "overlay": False, "hud": True, "on": False, "opacity": 25})
        assert got["warn"] == 300 and got["on"] is False and got["overlay"] is True and got["hud"] is False and got["opacity"] == 100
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
        print("   (node not found: page script not checked)")
        return
    page = (pathlib.Path(__file__).resolve().parent.parent / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", page, re.S)
    assert scripts
    for js in scripts:
        f = pathlib.Path(tempfile.mkdtemp()) / "page.js"
        f.write_text(js, encoding="utf-8")
        r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-800:]


def test_the_page_reads_the_same_settings_as_the_app():
    """The page's altCfg() runs for real: a slip there silently lost the warning altitude once."""
    import json
    import re
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        print("   (node not found: page settings not checked)")
        return
    page = (pathlib.Path(__file__).resolve().parent.parent / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    fn = re.search(r"const altCfg = .*?\n};\n", page, re.S).group(0)
    for stored in ({}, {"warn": 2500, "emergency": 150, "opacity": 55, "hud": True}, {"warn": 40, "emergency": 90, "opacity": 3, "on": False}):
        js = "const load = () => (%s);\n%sconsole.log(JSON.stringify(altCfg()))" % (json.dumps(stored), fn)
        r = subprocess.run([node, "-e", js], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-500:]
        assert json.loads(r.stdout) == altitude.clean(stored), stored



if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

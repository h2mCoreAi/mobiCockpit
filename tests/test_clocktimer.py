"""The clock window's alarm and timer (cockpit/clocktimer.py), and how the HUD draws and sounds them. No window is made. Run: python tests/test_clocktimer.py"""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import alerts, clocktimer as ct, hud, hudwin                # noqa: E402

NOON = datetime.datetime(2026, 12, 6, 12, 0, 0).timestamp()
CFG = hud.clean_config({})


def test_settings_are_made_safe():
    assert ct.clean({}) == ct.DEFAULTS and {k: CFG[k] for k in ct.DEFAULTS} == ct.DEFAULTS
    odd = ct.clean({"alarm_time": "25:00", "alarm_at": "x", "timer_at": float("nan"), "timer_min": 99999, "alarm_note": "  a\n\tb  ", "timer_note": "x" * 99, "clock_sound": "boom"})
    assert odd == dict(ct.DEFAULTS, timer_min=1440, alarm_note="a b", timer_note="x" * ct.NOTE_MAX)
    assert ct.clean({"timer_min": 0})["timer_min"] == 1 and ct.clean({"timer_min": True})["timer_min"] == 60 and ct.clean({"alarm_time": "9:00"})["alarm_time"] == "21:00"
    assert ct.clean({"alarm_at": -5})["alarm_at"] == 0 and ct.clean({"alarm_at": float("inf")})["alarm_at"] == 0
    assert ct.SOUNDS == alerts.SOUNDS
    c = hud.clean_config({"alarm_at": 123, "timer_note": "tea"})
    assert hud.clean_config(c) == c and c["alarm_at"] == 123                # what is saved comes back after a restart


def test_the_next_time():
    at = lambda text: datetime.datetime.fromtimestamp(ct.next_time(text, NOON + 5))           # noqa: E731
    assert at("12:01") == datetime.datetime(2026, 12, 6, 12, 1) and at("12:00") == datetime.datetime(2026, 12, 7, 12, 0) and at("00:00") == datetime.datetime(2026, 12, 7)


def test_on_and_off_come_from_the_page_the_moment_does_not():
    import time
    now = time.time()
    c = hud.merge_config(CFG, {"timer_min": 30, "timer_on": True})
    assert abs(c["timer_at"] - now - 1800) < 5 and c["alarm_at"] == 0 and "timer_on" not in c
    assert hud.merge_config(c, {"scale": 1.2})["timer_at"] == c["timer_at"]  # another change leaves it running
    assert hud.merge_config(c, {"timer_at": 5})["timer_at"] == c["timer_at"]
    c = hud.merge_config(c, {"alarm_time": "07:30", "alarm_on": True})
    assert 0 < c["alarm_at"] - now <= 25 * 3600 and datetime.datetime.fromtimestamp(c["alarm_at"]).strftime("%H:%M") == "07:30" and c["timer_at"]
    c = hud.merge_config(c, {"timer_on": False})
    assert c["timer_at"] == 0 and c["alarm_at"] and hud.merge_config(CFG, {"timer_on": "yes"})["timer_at"] == 0


def test_what_the_clock_window_says():
    line = lambda now, **kw: ct.window_line(dict(CFG, **kw), now, lambda d: hud.clock_text(d, True))              # noqa: E731
    a, t = NOON + 3600, NOON + 600
    assert line(NOON) == ("LOCAL TIME", False)
    assert line(NOON, alarm_at=a) == ("ALARM 13:00", False) and line(NOON, alarm_at=a, timer_at=t) == ("TIMER 10:00", False)     # the next one
    assert line(NOON, timer_at=NOON + 5025) == ("TIMER 1:23:45", False)
    assert line(t, timer_at=t, alarm_at=a) == ("TIMER DONE", True) and line(t + 59, timer_at=t, timer_note="Tea") == ("TEA", True)
    assert line(t + 60, timer_at=t, alarm_at=a) == ("ALARM 13:00", False) and line(t + 60, timer_at=t) == ("LOCAL TIME", False)


def test_the_line_above_the_hud():
    c = dict(CFG, timer_at=NOON, alarm_at=NOON + 1, alarm_note="Go to bed")
    assert hud.alerts({}, c, NOON - 1) == [] and hud.alerts({}, c, NOON) == [(1, "TIMER DONE")]
    assert hud.alerts({}, c, NOON + 2) == [(1, "ALARM: GO TO BED"), (1, "TIMER DONE")] and hud.alerts({}, c, NOON + 90) == []
    assert hud.alerts({}, dict(c, clock=False), NOON + 2) == []              # the clock window's switch is off
    states = {"threat": {"level": 2, "text": "MISSILE", "cfg": {"hud": True}}, "fuel": {"level": 1, "text": "FUEL", "cfg": {"hud": True}}}
    assert [x[1] for x in hud.alerts({}, dict(c, alerts=states), NOON)] == ["MISSILE", "TIMER DONE", "FUEL"]


def test_the_sound():
    heard = []
    h = hudwin.Hud(lambda: {}, lambda: {}, lambda d: None, ring=heard.append)
    c = dict(CFG, timer_at=NOON)
    for i in range(-20, 900):                                               # at 10 looks a second
        h._clock_sound(c, NOON + i / 10)
        if i == -1:
            assert heard == []
    assert heard == ["triple"] * ct.RINGS
    h._clock_sound(dict(c, timer_at=NOON + 200), NOON + 200)                # a new one rings again
    assert len(heard) == ct.RINGS + 1
    for quiet in ({"clock": False}, {"clock_sound": "none"}):
        h._clock_sound(dict(c, timer_at=NOON + 300, **quiet), NOON + 300)
    assert len(heard) == ct.RINGS + 1
    b = ct.Bell()
    both = dict(CFG, timer_at=NOON, alarm_at=NOON)
    assert b.due(both, NOON) and not b.due(both, NOON + 1)                  # two at once make one sound
    assert not ct.Bell().due(c, NOON + 3600)                                # missed while the app was closed: quiet


def test_the_sound_needs_no_hud_on_screen():
    import time
    from unittest import mock
    heard, cfg = [], dict(CFG, enabled=False, timer_at=int(time.time()))
    h = hudwin.Hud(lambda: {}, lambda: cfg, lambda d: None, ring=heard.append)
    h.main = h.clk = h.loc = h.drawer = h.thr = mock.MagicMock()
    with mock.patch.object(hudwin, "monitors", lambda work=False: [(0, 0, 1920, 1080)]), mock.patch.object(hudwin, "_load") as load:
        load.return_value.__getitem__.return_value.GetDpiForSystem.return_value = 96
        h._frame(1.0, 0.1)
    assert heard == ["triple"] and h.info["visible"] is False


def test_drawing():
    at = datetime.datetime.fromtimestamp
    same = lambda a, b: a.tobytes() == b.tobytes()                          # noqa: E731
    for ctx in ("flight", "foot"):
        for k in (0.7, 1.0, 1.8):
            draw = lambda now, **kw: hud.render_clock(at(now), dict(CFG, **kw), k, 1.0, ctx)      # noqa: E731
            plain, runs = draw(NOON), draw(NOON, timer_at=NOON + 86400, clock24=False)
            on, off = draw(NOON, timer_at=NOON, timer_note="W" * 32), draw(NOON + 0.5, timer_at=NOON, timer_note="W" * 32)
            assert plain.size == runs.size == on.size == hud.clock_size(ctx, k)
            assert not same(plain, runs) and not same(on, off) and not same(plain, on)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

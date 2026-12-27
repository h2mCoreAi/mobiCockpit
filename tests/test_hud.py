r"""HUD tests: settings, context and alert logic, the layer renderers, the Win32 window wrapper and the /api/hud endpoint.
Plain asserts; no window is shown. Run: .venv\Scripts\python tests\test_hud.py"""
import json
import pathlib
import sys
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import hud, mock  # noqa: E402
import paired  # noqa: E402  (tests/paired.py)
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402
from cockpit.wire import flatten  # noqa: E402

LABELS = {"3.2.8.1.2": {"enum": {"0": "X_UNSPECIFIED", "1": "X_RETRACTED", "3": "X_DEPLOYED"}}}
CFG = hud.clean_config({})


def snap(scene, t=5.0, game=None):
    return {"connected": True, "fields": flatten(mock.frame(t, scene)), "game": game or {}}


MISSIONS = {"missions": [
    {"status": "active", "title": "Combat Gauntlet", "rep": "100 Rep", "objectives": [
        {"text": "Go to the base", "state": "inprogress"}, {"text": "Go to the base", "state": "completed"},
        {"text": "Return", "state": "completed"}, {"text": "secret", "state": "inprogress", "hidden": True}]},
    {"status": "completed", "title": "Old", "objectives": []},
    {"status": "active", "title": "Courier", "objectives": [{"text": "Deliver", "state": "inprogress"}]}]}


def test_the_drawer_shows_the_place_the_game_reports():
    s = {"fields": {"6.2.6.1[0].2": "Stanton System", "6.2.6.1[1].2": "microTech", "6.2.6.1[2].2": "New Babbage", "6.2.6.1[0].1": "A", "6.2.6.1[1].1": "B", "6.2.6.1[2].1": "C"}, "game": {}}
    assert hud.place_line(s) == "New Babbage, microTech" and hud.place_line({"fields": {}}) == ""
    a, _ = hud.render_drawer({"fields": {}, "game": {}}, hud.merge(hud.DEFAULTS, {}) if hasattr(hud, "merge") else {}, 1.0, 1.0)
    b, _ = hud.render_drawer(s, hud.merge(hud.DEFAULTS, {}) if hasattr(hud, "merge") else {}, 1.0, 1.0)
    assert b.size[1] >= a.size[1] and b.tobytes() != a.tobytes()                                    # the location line is drawn


def test_the_drawer_shows_the_games_own_ping_and_fps():
    f = {"9.5.7.1": 30.7496, "9.5.8.1": 14.47, "9.5.1": 98.02}
    assert hud.live_line({"fields": f}) == "Ping: 31 ms | Server: 14 fps | Client: 98 fps"
    assert hud.live_line({"fields": {"9.5.8.1": 14.47}}) == "Server: 14 fps" and hud.live_line({"fields": {}}) == ""     # only what the game sends (Debug Info off: nothing)


def test_the_bar_dividers_use_the_secondary_colour():
    s = snap("flight")
    def magenta():
        im = hud.render_main(s, CFG, 1.0, 0.0, 1.0, LABELS)
        return sum(1 for r, g, b, a in im.getdata() if a > 80 and r > 100 and b > 100 and g < 80)    # solid enough to be a line, not a frame blend
    base = magenta()
    real = hud.accent2_for
    try:
        hud.accent2_for = lambda sn: (255, 0, 255)                                                    # a secondary nothing else on the bar uses
        assert magenta() > base + 50                                                                  # the divider lines are drawn in it
    finally:
        hud.accent2_for = real


def test_the_page_and_the_hud_share_one_manufacturer_table():
    import re
    from cockpit import makers
    assert hud.MFR_COLORS is makers.COLORS and len(makers.MAKERS) >= 19
    assert all(re.fullmatch(r"#[0-9A-Fa-f]{6}", c) for v in makers.MAKERS.values() for c in v[1:]) and all(v[0] for v in makers.MAKERS.values())
    assert hud.accent_for({"fields": {"3.2.2": "TMBL_Cyclone_1234567"}}) == hud._rgb(makers.MAKERS["TMBL"][1])
    assert hud.accent_for({"fields": {"3.2.2": "AOPOA_Nox_1234567"}}) == hud._rgb(makers.MAKERS["AOPOA"][1])          # the Aopoa key is AOPOA
    srv = make_server("127.0.0.1", 8789, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        code, body = _req("http://127.0.0.1:8789/api/makers")
        assert code == 200 and json.loads(body) == makers.as_json()                                                    # the page gets exactly this table
        page = _req("http://127.0.0.1:8789/")[1].decode("utf-8")
        assert "let MFR = {};" in page and "#e77b4a" not in page.lower()                                              # no second copy of the table in the page
    finally:
        srv.shutdown()
        srv.server_close()


def test_config_is_made_safe():
    d = hud.clean_config({})
    assert d["enabled"] is False and d["locked"] is True and d["edit"] is False and not d["drawer"] and d["mode"] == "auto"
    c = hud.clean_config({"enabled": 1, "edit": True, "mode": "evil", "drawer_edge": "top", "scale": 99, "idle": 0,
                          "drawer_y": 5, "smonitor": -2, "sx": 10, "sy": None,
                          "layers": {"panel": 7, "frame": -1, "labels": "x", "values": 0.0, "bogus": 1}})
    assert c["edit"] is False and c["mode"] == "auto" and c["drawer_edge"] == "right"            # runtime flag never kept
    assert c["scale"] == hud.SCALE_RANGE[1] and c["idle"] == hud.IDLE_RANGE[0] and c["drawer_y"] == 0.9
    assert c["smonitor"] == 0 and c["sx"] is None and c["sy"] is None                                # a half position is dropped
    assert c["layers"] == {"panel": 1.0, "frame": 0.0, "labels": hud.DEFAULTS["layers"]["labels"], "values": hud.VALUES_FLOOR}
    assert hud.clean_config("junk") == hud.clean_config(None) == hud.clean_config([])
    assert hud.clean_config({"sx": 40, "sy": 60})["sx"] == 40 and hud.clean_config({"sx": float("nan"), "sy": 1})["sx"] is None
    assert hud.clean_config(hud.clean_config({"scale": 1.3, "layers": {"panel": .2}})) == hud.clean_config({"scale": 1.3, "layers": {"panel": .2}})


def test_merge_keeps_what_was_not_changed():
    cur = hud.clean_config({"layers": {"panel": .4, "frame": .5}, "scale": 1.2})
    new = hud.merge_config(cur, {"layers": {"labels": .1}, "idle": .5, "nonsense": 3})
    assert new["layers"]["panel"] == .4 and new["layers"]["frame"] == .5 and new["layers"]["labels"] == .1
    assert new["scale"] == 1.2 and new["idle"] == .5 and "nonsense" not in new
    assert hud.merge_config(cur, {"edit": True})["edit"] is True                                   # a runtime flag can be set...
    assert hud.merge_config(hud.merge_config(cur, {"edit": True}), {"scale": 1.0})["edit"] is True  # ...and survives other edits
    assert hud.merge_config(cur, {"layers": {"values": 0.0}})["layers"]["values"] == hud.VALUES_FLOOR
    assert hud.merge_config(cur, "junk") == cur


def test_hud_is_one_line_of_icons_and_values():
    small = CFG
    assert "collapsed" not in CFG
    for scene, ctx, n in (("foot", "foot", 6), ("flight", "flight", 7)):
        img = hud.render_main(snap(scene), small, 1.0, 0.0, 1.0, LABELS)
        assert img.size == hud.main_size(ctx, 1.0) and img.size == (hud.SMALL_SIZE[ctx][0], hud.SMALL_SIZE[ctx][1] + hud.ALERT_H)
        assert len(hud.small_cells(snap(scene), ctx)) == n
        assert img.getbbox() is not None
    assert [c[0] for c in hud.small_cells(snap("foot"), "foot")] == ["health", "oxygen", "food", "water", "heart", "temp"]
    assert all(c[1].endswith("%") for c in hud.small_cells(snap("foot"), "foot")[:4])
    assert all(len(hud.small_cells(snap(sc), c)) == len(hud.SMALL_CELL_W[c]) for sc, c in (("foot", "foot"), ("flight", "flight")))
    assert hud.small_cells({"connected": False, "fields": {}}, "foot")[0][1] == "--"
    assert [c[0] for c in hud.small_chips(snap("flight"), LABELS)] == ["inflight", "gear", "decoupled"] or len(hud.small_chips(snap("flight"), LABELS)) == 3
    assert hud.small_chips(snap("foot")) == []
    hud.render_main({"connected": False, "fields": {}}, small, 1.5, 0.0, 1.0)                       # waiting for the game
    hud.render_main(snap("alerts"), hud.merge_config(small, {"edit": True}), 1.0, 0.0, 1.0)         # alerts and edit outline


def test_context_follows_the_telemetry_or_the_pin():
    assert hud.context(snap("foot"), CFG) == "foot" and hud.context(snap("flight"), CFG) == "flight"
    assert hud.context(snap("foot"), hud.merge_config(CFG, {"mode": "flight"})) == "flight"
    assert hud.context(snap("flight"), hud.merge_config(CFG, {"mode": "foot"})) == "foot"
    assert hud.context({"fields": {}}, CFG) == "foot" and hud.context({}, CFG) == "foot"


def test_rrr_reminder_above_the_hud():
    r = hud.RrrReminder()
    ship = lambda landed, arm: {"fields": {"3.2.1": 1, "3.2.8.1.1": landed}, "game": {"zone": {"armistice": arm}}}      # noqa: E731
    assert r.update(ship(False, True), 0) is None                       # in an armistice zone, flying: arms it
    assert r.update(ship(True, False), 100) is None                      # just landed: wait 1 s
    assert r.update(ship(True, False), 100.5) is None
    assert r.update(ship(True, False), 101) == "RRR REMINDER: REPAIR, REARM, REFUEL"
    assert r.update(ship(True, False), 115) is not None and r.update(ship(True, False), 117) is None      # about 15 s, then done
    assert r.update(ship(True, False), 130) is None                      # once per landing
    r.update(ship(False, False), 140)
    b = hud.RrrReminder(); b.update(ship(False, True), 0); b.update(ship(True, False), 10)
    assert b.update(ship(True, False), 12) and b.update(ship(False, False), 13) and b.update(ship(True, False), 14)     # a bounce keeps it up
    assert b.update(ship(False, False), 30) is None and b.update(ship(True, False), 31) is None                           # and after it, not again at once
    r.update(ship(True, False), 800)                                     # next landing: the armistice was seen over 10 minutes ago, so no reminder
    assert r.update(ship(True, False), 810) is None
    f = {"fields": {"3.2.1": 1, "3.2.8.1.1": True, "6.2.6.1.2": "Area18", "6.2.6.3": True}}   # the game's own zone fields win over the log
    r2 = hud.RrrReminder(); r2.update(f, 0)
    assert r2.update(f, 10) == "RRR REMINDER: REPAIR, REARM, REFUEL"
    assert "rrr" not in hud.clean_config({"rrr": False})                  # its switches live with the other alerts (HUD Manager)
    st = {"rrr": {"level": 1, "text": hud.RRR_TEXT, "cfg": {"hud": True}}}
    assert hud.alerts(ship(True, False), {"alerts": st}) == [(1, hud.RRR_TEXT)]
    assert hud.render_main(ship(True, False), dict(hud.clean_config({}), alerts=st), 1.0).size[0] > 0      # the strip draws it
    assert hud.alerts(ship(True, False), {"alerts": {"rrr": dict(st["rrr"], cfg={"hud": False})}}) == []


def test_alerts():
    assert hud.alerts(snap("foot")) == [] and hud.alerts(snap("flight")) == []
    assert hud.alerts(snap("alerts", 5.0)) == []                                                  # missile, hit and vitals are the engine's now
    eva = hud.alerts(snap("alerts", 30.0))                                                        # EVA without air
    assert eva == [(2, "NO BREATHABLE AIR")]
    one = lambda level, text: {"level": level, "text": text, "cfg": {"hud": True}}                # noqa: E731
    cfg = {"alerts": {"fuel": one(1, "LOW FUEL 9%"), "oxygen": one(2, "OXYGEN CRITICAL 9%"), "water": one(0, "x")}}
    a = hud.alerts(snap("alerts", 30.0), cfg)                                                     # worst first
    assert a == [(2, "NO BREATHABLE AIR"), (2, "OXYGEN CRITICAL 9%"), (1, "LOW FUEL 9%")]
    assert hud.alerts({"fields": {"6.2.1": 1, "6.3.3": True, "6.1.1.1": 90.0, "6.1.1.2": 100.0}}) == []
    assert hud.alerts({}) == [] and hud.alerts({"fields": None}) == []


def test_contracts_for_the_drawer():
    c = hud.contracts({"game": MISSIONS})
    assert [x["title"] for x in c] == ["Combat Gauntlet", "Courier"]
    g = c[0]
    assert g["open"] == ["Go to the base"] and g["done"] == 1 and g["total"] == 2     # duplicates count once, open if any copy is open; hidden ones never show
    assert c[1]["open"] == ["Deliver"] and c[1]["done"] == 0
    assert hud.contracts({}) == [] and hud.contracts({"game": {}}) == []


def test_formatting_helpers():
    assert hud.fmt_alt(None) == ("--", "m") and hud.fmt_alt(4481) == ("4,481", "m") and hud.fmt_alt(12300) == ("12.3", "km")
    assert hud.card8(0) == "N" and hud.card8(271) == "W" and hud.card8(-10) == "N" and hud.card8(359) == "N"
    assert hud.enum_name(LABELS, "3.2.8.1.2", 3) == "deployed" and hud.enum_name(LABELS, "3.2.8.1.2", 9) == "9" and hud.enum_name({}, "x", 1) == "1"
    assert hud.vital_frac({"a": 5, "b": 10}, "a", "b") == .5 and hud.vital_frac({}, "a", "b") is None and hud.vital_frac({"a": 1, "b": 0}, "a", "b") is None


def test_hud_takes_the_ship_manufacturers_colour():
    def ship(cls, extra=None):
        return {"connected": True, "fields": {"3.2.2": cls, **(extra or {})}}
    from cockpit import makers
    prim = lambda code: hud._rgb(makers.MAKERS[code][1])                                              # noqa: E731  (the table is the one source: colours may change)
    assert hud.accent_for(ship("DRAK_Cutlass_Black_123456789")) == prim("DRAK")                      # the same table as the dashboard
    assert hud.accent_for(ship("AEGS_Gladius_967467874913")) == prim("AEGS") and hud.accent_for(ship("rsi_polaris")) == prim("RSI")
    assert hud.accent_for(ship("TMBL_Cyclone")) == (231, 123, 74) and hud.accent2_for(ship("TMBL_Cyclone")) == (124, 236, 253) and hud.accent2_for(snap("foot")) == hud.ACCENT2 and hud.accent_for(ship("ZZZZ_Unknown")) == hud.ACCENT   # no distinct colour: the default
    assert hud.accent_for(snap("foot")) == hud.ACCENT and hud.accent_for({}) == hud.ACCENT and hud.accent_for(None) == hud.ACCENT
    cyc = {"connected": True, "fields": {"6.2.1": 3, "6.2.2": 1, "6.2.3": "TMBL_Cyclone_SCItem_Seat_Driver_983224208827"}}                # a ground vehicle: no 3.2.x
    assert hud.accent_for(cyc) == (231, 123, 74) and hud.accent2_for(cyc) == (124, 236, 253)                 # the seat name gives the maker colours
    assert not hud.in_ship(cyc["fields"]) and hud.context(cyc, {}) == "foot"                                 # but it is still not "in a ship": the layout stays on foot
    assert hud.accent_for({"fields": {"6.2.3": "no seat marker"}}) == hud.ACCENT and hud.accent_for({"fields": {"6.2.3": 5}}) == hud.ACCENT
    assert hud.frame_color((100, 100, 100), (200, 0, 100)) == (200, 0, 100) and hud.frame_color((9, 9, 9), None) == (9, 9, 9)   # the full secondary
    drak, aegs = ship("DRAK_Cutlass_Black_123456789"), ship("AEGS_Gladius_967467874913")
    for fn in (lambda sn: hud.render_main(sn, CFG, 1.0, 0.0, 1.0, LABELS),
               lambda sn: hud.render_drawer(sn, CFG, 1.0, 1.0, 1.0, 0.0)[0]):
        a, b = fn(drak), fn(aegs)
        assert a.size == b.size and a.tobytes() != b.tobytes()                                      # the colour really changes the picture
    c1 = hud.render_clock(__import__("datetime").datetime(2026, 12, 6, 9, 0), CFG, 1.0, 1.0, "flight", (255, 138, 42))
    c2 = hud.render_clock(__import__("datetime").datetime(2026, 12, 6, 9, 0), CFG, 1.0, 1.0, "flight")
    assert c1.tobytes() != c2.tobytes()


def test_clock_window():
    import datetime
    d = hud.clean_config({})
    assert d["clock"] is True and d["clock24"] is True and hud.clean_config({"clock": False, "clock24": False})["clock24"] is False
    t = lambda h, m: datetime.datetime(2026, 12, 6, h, m)                                # noqa: E731
    assert [hud.clock_text(t(*x), True) for x in ((0, 5), (9, 7), (21, 47))] == ["00:05", "09:07", "21:47"]
    assert [hud.clock_text(t(*x), False) for x in ((0, 5), (9, 7), (12, 0), (13, 30), (21, 47))] == ["12:05 AM", "9:07 AM", "12:00 PM", "1:30 PM", "9:47 PM"]
    for ctx in ("flight", "foot"):
        for k in (0.7, 1.0, 1.8):
            for h24 in (True, False):
                img = hud.render_clock(t(21, 47), hud.merge_config(CFG, {"clock24": h24}), k, 1.0, ctx)
                assert img.size == hud.clock_size(ctx, k) and img.size[1] == hud.main_size(ctx, k)[1] and img.getbbox() is not None


def test_location_window():
    assert hud.clean_config({})["place"] is True and hud.clean_config({"place": False})["place"] is False
    fields = {"6.2.6.1[0].2": "Stanton", "6.2.6.1[1].2": "Crusader", "6.2.6.1[2].2": "Seraphim Station"}
    assert hud.place_name({"fields": fields}) == "Seraphim Station" and hud.place_name({"fields": {}}) == "--"
    for name in ("Area18", "Seraphim Station", "A very long place name that could never fit in the box at all"):
        text, size = hud.fit_text(name, "num", 12, 150, 1.0)
        assert hud._font("num", size).getlength(text) <= 150 and 6 <= size <= 12
        for ctx in ("flight", "foot"):
            for k in (0.7, 1.0, 1.8):
                img = hud.render_place(name, CFG, k, 1.0, ctx)
                assert img.size == hud.place_size(ctx, k) and img.size[1] == hud.main_size(ctx, k)[1] and img.getbbox() is not None


def _alpha(img, x, y):
    return img.getpixel((x, y))[3]


def test_layers_fade_independently():
    s = snap("flight")
    full = hud.render_main(s, hud.merge_config(CFG, {"layers": {"panel": 1.0, "frame": 1.0, "labels": 1.0, "values": 1.0}}), 1.0, 0.0, 1.0, LABELS)
    assert full.mode == "RGBA" and full.size == hud.main_size("flight", 1.0)
    top = hud.ALERT_H
    px, py = 200, top + 6                                                    # inside the panel, away from text and the outline
    assert _alpha(full, px, py) in (255, 254)                                # solid backdrop
    half = hud.render_main(s, hud.merge_config(CFG, {"layers": {"panel": .5}}), 1.0, 0.0, 1.0, LABELS)
    assert abs(_alpha(half, px, py) - 127) <= 3
    none = hud.render_main(s, hud.merge_config(CFG, {"layers": {"panel": 0.0}}), 1.0, 0.0, 1.0, LABELS)
    assert _alpha(none, px, py) <= 1                                        # no backdrop at all: see-through
    txt = [im for im in (full, none) if max(im.getpixel((x, y))[3] for x in range(16, 90) for y in range(top + 8, top + 38)) > 200]
    assert len(txt) == 2, "values must stay solid with the backdrop gone"
    quiet = hud.render_main(s, hud.merge_config(CFG, {"layers": {"panel": 0.0, "frame": 0.0, "labels": 0.0}}), 1.0, 0.0, 1.0, LABELS)
    assert max(quiet.getpixel((x, y))[3] for x in range(16, 90) for y in range(top + 8, top + 38)) > 200       # only values left, still readable
    assert sum(quiet.getchannel('A').getdata()) < sum(full.getchannel('A').getdata()) // 2   # backdrop, outline and labels are gone
    faded = hud.render_main(s, CFG, 1.0, 0.0, 0.2, LABELS)                          # calm fade scales the layers
    assert _alpha(faded, px, py) < _alpha(hud.render_main(s, CFG, 1.0, 0.0, 1.0, LABELS), px, py)


def test_alerts_are_never_faded():
    a = snap("alerts", 5.0)
    off = hud.merge_config(CFG, {"layers": {"panel": 0.0, "frame": 0.0, "labels": 0.0, "values": 0.3}, "idle": 0.15})
    red = {"fuel": {"level": 2, "text": "FUEL CRITICAL 9%", "cfg": {"hud": True}}}
    img = hud.render_main(a, dict(off, alerts=red), 1.0, 0.0, 0.1, LABELS)          # t=0: flash is in its "on" half
    assert _alpha(img, 40, 8) == 235 or _alpha(img, 40, 8) > 200                    # the red strip is at full strength
    calm = hud.render_main(snap("flight"), off, 1.0, 0.0, 0.1, LABELS)
    assert _alpha(calm, 40, 8) == 0                                                 # and absent when nothing is wrong
    edit = hud.render_main(snap("flight"), hud.merge_config(CFG, {"edit": True}), 1.0, 0.0, 0.1, LABELS)
    assert max(edit.getpixel((x, hud.main_size("flight", 1.0)[1] - 1))[3] for x in range(100, 300)) > 100   # edit hint shows


def test_render_handles_odd_data_and_scales():
    for sc in ({"connected": False, "fields": {}, "game": {}}, {}, {"connected": True, "fields": {"3.2.2": "AEGS_Gladius_1"}},
               {"fields": {"6.1.1.1": "bad", "6.1.1.2": None}}):
        for mode in ("auto", "flight", "foot"):
            for k in (0.5, 1.0, 2.2):
                hud.render_main(sc, hud.merge_config(CFG, {"mode": mode, "scale": 1.0}), k, 1.0, 1.0, LABELS)
    big = hud.render_main(snap("foot"), CFG, 2.0, 0.0, 1.0)
    assert big.size == hud.main_size("foot", 2.0) and big.size[0] == 2 * hud.main_size("foot", 1.0)[0]
    t0 = time.perf_counter()
    for i in range(10):
        hud.render_main(snap("flight", 5 + i), CFG, 1.25, i * .1, 1.0, LABELS)
    assert (time.perf_counter() - t0) / 10 < 0.1                                    # well inside the 15 fps budget


def test_drawer_handle_and_expansion():
    s = {"connected": True, "fields": {}, "game": MISSIONS}
    shut, hw = hud.render_drawer(s, CFG, 1.0, 0.0)
    assert shut.size[0] == hw == hud.HANDLE_W
    out, _ = hud.render_drawer(s, CFG, 1.0, 1.0)
    assert out.size[0] > shut.size[0] + 300 and out.size[1] >= shut.size[1]
    mid, _ = hud.render_drawer(s, CFG, 1.0, 0.5)
    assert shut.size[0] < mid.size[0] < out.size[0]
    left = hud.merge_config(CFG, {"drawer_edge": "left"})
    lo, _ = hud.render_drawer(s, left, 1.0, 1.0)
    # the handle sits on the screen-edge side: its caption/badge pixels are at the right edge for "right", at the left for "left"
    def ink(im, x0, x1):
        return sum(im.getpixel((x, y))[3] > 0 for x in range(x0, x1) for y in range(0, 60))
    assert ink(out, out.size[0] - hw, out.size[0]) > 0 and ink(lo, 0, hw) > 0
    none, _ = hud.render_drawer({"connected": True, "fields": {}, "game": {}}, CFG, 1.0, 1.0)
    assert none.size[0] > hw
    many = {"game": {"missions": [{"status": "active", "title": "Contract %d with a rather long title that has to wrap" % i,
                                   "objectives": [{"text": "Objective one is long enough to need a second line to fit", "state": "inprogress"}] * 4}
                                  for i in range(12)]}}
    big, _ = hud.render_drawer(many, CFG, 1.0, 1.0)
    assert big.size[1] <= 520 + 2                                                   # capped; the rest is "+N more"


def test_drawer_layout_fits_its_cap_and_counts_what_it_hides():
    items = [{"title": "Contract %d with a rather long title that has to wrap" % i, "rep": "+10 Rep", "done": 1, "total": 3,
              "open": ["Objective one is long enough to need a second line to fit"] * 4} for i in range(9)]
    ops, h, cards = hud._drawer_plan(items, 1.0, hud.DRAWER_W, hud.ACCENT, "Somewhere", ("Europe West (EUW1B)", "connected 3 min"), "", None)
    assert h <= hud.DRAWER_MAX_H and 0 < len(cards) < 9                                   # as many cards as fit under the cap
    texts = [o[4] for o in ops if o[0] == "text"]
    assert "+%d more in the dashboard" % (9 - len(cards)) in texts and "LOCATION" in texts and "SERVER" in texts
    assert any(o[0] == "bar" and o[5:7] == (1, 3) for o in ops) and "+10 Rep" in texts    # the progress bar and the reputation tag
    assert all(c[3] <= h for c in cards)
    one, h1, c1 = hud._drawer_plan(items[:1], 2.0, int(hud.DRAWER_W * 2), hud.ACCENT, "", None, "", None)
    assert len(c1) == 1 and h1 > 0


def test_server_lines_in_the_drawer():
    sv = {"connected": True, "shard": "pub_euw1b_1_440", "region_code": "euw1", "zone": "b", "region_name": "Europe West", "number": 440, "joined_at": 1000.0}
    snap = {"game": {"missions": MISSIONS["missions"], "server": sv}}
    assert hud.server_lines(snap, 1000.0 + 2400) == ("Europe West (EUW1B)  -  shard 440", "connected 40 min")
    assert hud.server_lines({"game": {"server": dict(sv, connected=False)}}) is None and hud.server_lines({}) is None and hud.server_lines({"game": None}) is None
    assert hud.server_lines({"game": {"server": dict(sv, shard=None)}}) is None
    unk = hud.server_lines({"game": {"server": dict(sv, region_name=None)}}, 1050.0)
    assert unk[0] == "EUW1B  -  shard 440" and unk[1] == "connected under 2 min"                          # an unknown region shows its code
    assert hud.server_lines({"game": {"server": dict(sv, region_code=None, zone=None, region_name=None, number=None, joined_at=None)}}) == ("server", "connected")
    assert [hud.fmt_dur(x) for x in (0, 89, 90, 3599, 3600, 4500, 7190, 7260)] == ["under 2 min", "under 2 min", "2 min", "1 h 0 min", "1 h 0 min", "1 h 15 min", "2 h 0 min", "2 h 1 min"]
    assert hud.fmt_dur(None) == hud.fmt_dur(-5) == hud.fmt_dur(float("nan")) == "--"
    with_srv, _ = hud.render_drawer(snap, CFG, 1.0, 1.0, 1.0, 1000.0 + 600)
    without, _ = hud.render_drawer({"game": {"missions": MISSIONS["missions"]}}, CFG, 1.0, 1.0, 1.0)
    assert with_srv.size[1] > without.size[1]                                                           # the drawer grows to hold the server lines
    shut, hw = hud.render_drawer(snap, CFG, 1.0, 0.0)
    assert shut.size[0] == hw                                                                           # folded: still just the handle


def test_drop_line_and_drawer_height():
    ld = {"shard": "pub_euw1b_1_440", "region_code": "euw1", "zone": "b", "number": 440}
    sv = {"connected": True, "shard": "pub_euw1b_1_217", "region_code": "euw1", "zone": "b", "region_name": "Europe West", "number": 217, "joined_at": 1000.0}
    snap = lambda m, last=ld: {"game": {"missions": MISSIONS["missions"], "server": sv, "shards": {"last_drop": last, "match": m}}}      # noqa: E731
    assert hud.drop_line(snap("different")) == ("Not your last drop server (EUW1B 440)", "warn")
    assert hud.drop_line(snap("same")) == ("Same server as your last drop", "ok")
    assert hud.drop_line(snap(None)) is None and hud.drop_line(snap("same", None)) is None and hud.drop_line({}) is None and hud.drop_line({"game": None}) is None
    assert hud.drop_line(snap("different", {"shard": "x"}))[0] == "Not your last drop server (x)"                      # an undecodable shard shows as is
    with_drop, _ = hud.render_drawer(snap("different"), CFG, 1.0, 1.0, 1.0, 1600.0)
    plain, _ = hud.render_drawer(snap(None), CFG, 1.0, 1.0, 1.0, 1600.0)
    assert with_drop.size[1] > plain.size[1]                                                                             # room for the extra line


def test_overlay_window_wrapper():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    from PIL import Image
    from cockpit import hudwin
    o = hudwin.Overlay().create()
    try:
        assert o.hwnd and not o.shown
        assert o.is_click_through() is False
        o.click_through(True)
        assert o.is_click_through() is True
        o.click_through(False)
        assert o.is_click_through() is False
        o.present(Image.new("RGBA", (40, 30), (255, 0, 0, 128)), 10, 10)               # layered window with per-pixel alpha
        assert o.shown and o.size == (40, 30)
        l, t, r, b = o.rect()
        assert (r - l, b - t) == (40, 30)
        o.hide()
        assert not o.shown
    finally:
        o.destroy()
    assert o.hwnd is None
    mons = hudwin.monitors()
    assert mons and all(m[2] > m[0] and m[3] > m[1] for m in mons)
    assert isinstance(hudwin.foreground_title(), str) and isinstance(hudwin.game_window_exists(), bool)
    assert hud.clean_config({})["game_running"] is False and hud.clean_config({"game_running": True})["game_running"] is True


def test_strip_position():
    from cockpit import hudwin
    small = hud.merge_config(CFG, {"sx": 30, "sy": 40, "smonitor": 0})
    assert hud.position_of(small) == {"monitor": 0, "x": 30, "y": 40}
    moved = hud.merge_config(small, hud.position_patch(small, 1, 500, 60))
    assert hud.position_of(moved) == {"monitor": 1, "x": 500, "y": 60}
    assert hud.position_of(CFG)["x"] is None                                                   # nothing saved yet: top centre
    assert hud.clean_config({"sx": 5})["sx"] is None and hud.clean_config({"sx": 5, "sy": 6})["sy"] == 6   # a half position is dropped
    mon = (0, 0, 1920, 1080)
    assert hudwin.placement(hud.position_of(small), mon, (400, 80), 1.0) == (30, 40)


def test_the_throttle_bar_needs_a_vehicle_seat():
    seat = lambda connected=True, **f: hud.in_vehicle_seat({"connected": connected, "fields": {k.replace("f", "").replace("_", "."): v for k, v in f.items()}})
    assert seat(f3_2_1="AEGS_Gladius", f6_2_1=3) and seat(f3_2_2="AEGS_Gladius_123456789")          # seated in a ship; no actor block is not "standing"
    assert seat(f6_2_1=3, f6_2_3="TMBL_Cyclone_SCItem_Seat_Driver_983224208827")                     # a ground vehicle
    assert not seat(f3_2_1="AEGS_Gladius", f6_2_1=1) and not seat(f6_2_1=3) and not seat()           # walking aboard, sitting on a chair, on foot
    assert not seat(connected=False, f3_2_1="AEGS_Gladius", f6_2_1=3)


def test_throttle_settings_live_in_the_hud_config_and_state_carries_the_picture():
    from cockpit.state import State
    assert CFG["throttle"]["enabled"] is False and CFG["throttle"]["axis"] == "Z"                  # off by default
    c = hud.merge_config(CFG, {"throttle": {"enabled": True, "axis": "R", "deadzone": 5, "bogus": 1}, "scale": 1.2})
    assert c["throttle"]["enabled"] is True and c["throttle"]["axis"] == "R" and c["throttle"]["deadzone"] == 0.3 and "bogus" not in c["throttle"]
    assert hud.merge_config(c, {"throttle": {"reverse": True}})["throttle"]["axis"] == "R"          # a partial change keeps the rest
    assert hud.merge_config(c, {"throttle": "junk"})["throttle"] == c["throttle"]
    assert hud.clean_config({"throttle": {"axis": "nope"}})["throttle"]["axis"] == "Z"
    assert hud.DEFAULTS["throttle"]["enabled"] is False and hud.clean_config(hud.clean_config(c)) == hud.clean_config(c)
    s = State()
    assert s.snapshot()["throttle"] == {}
    before = s.snapshot()["seq"]
    s.set_throttle({"enabled": True, "value": 0.5})
    snap = s.snapshot()
    assert snap["throttle"]["value"] == 0.5 and snap["seq"] == before + 1


def test_throttle_bar_and_readouts():
    v = hud.render_throttle(0.5)
    assert v.size == (60, 260) == hud.throttle_size({}) and v.mode == "RGBA"
    h = hud.render_throttle(0.5, {"orientation": "horizontal"})
    assert h.size == (260, 60) and hud.throttle_size({"w": 100, "h": 30, "orientation": "vertical"}, 2.0) == (60, 200)
    assert hud.render_throttle(0.5, k=1.5).size == (90, 390)
    for bad in (float("nan"), None, "x", 9, -9, True):                                # never raises, always the same size
        assert hud.render_throttle(bad).size == (60, 260)
    px = lambda im, x, y: im.getpixel((x, y))
    lo, hi = hud.render_throttle(-1.0), hud.render_throttle(1.0)
    assert px(lo, 30, 4)[3] > 100 and px(hi, 30, 255)[3] > 100 and px(lo, 30, 255) != px(hi, 30, 255)   # the knob moves end to end
    assert hud.indicator_color(0.5, hud.ACCENT, True) == hud.FORWARD_COLOR and hud.indicator_color(-0.5, hud.ACCENT, True) == hud.REVERSE_COLOR
    assert hud.indicator_color(0.0, hud.ACCENT, True) == hud.ACCENT and hud.indicator_color(1.0, hud.ACCENT, False) == hud.AMBER
    assert hud.render_throttle(0.0, {"bg_opacity": 0.0}).getpixel((2, 2))[3] == 0                  # a transparent panel
    assert hud.render_throttle(0.3, connected=False).tobytes() != hud.render_throttle(0.3).tobytes()
    on = hud.merge_config(CFG, {"throttle": {"enabled": True}})
    s = snap("flight")
    s["throttle"] = {"enabled": True, "connected": True, "value": 0.62}
    assert hud.throttle_text(s) == "+62%" and hud.throttle_text(snap("flight")) == "--"
    s["throttle"]["value"] = -0.4
    assert hud.throttle_text(s) == "-40%"
    assert hud.throttle_on(on, "flight") and not hud.throttle_on(on, "foot") and not hud.throttle_on(CFG, "flight")
    assert hud.main_size("flight", 1.0, True)[0] == hud.main_size("flight", 1.0)[0] + hud.THR_CELL_W and hud.main_size("foot", 1.0, True) == hud.main_size("foot", 1.0)
    for cfg in (on,):                                  # sizes follow the setting, and nothing raises
        for sn in (s, snap("flight"), {"connected": False, "fields": {}}):
            img = hud.render_main(sn, cfg, 1.0, 0.0, 1.0, LABELS)
            assert img.size == hud.main_size(hud.context(sn, cfg), 1.0, hud.throttle_on(cfg, hud.context(sn, cfg)))
    assert hud.small_cells(s, "flight", None, True)[4] == ("throttle", "-40%", hud.WHITE, "THR") and len(hud.small_cells(s, "flight")) == 7
    assert len(hud.small_cells(s, "flight", None, True)) == 8 == len(hud.SMALL_CELL_W["flight"]) + 1


def test_throttle_bar_window_follows_the_settings():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    from cockpit import hudwin, joy

    class Eng:
        value, connected, flash_until = 0.4, True, 0.0

    box = {"cfg": hud.merge_config(CFG, {"throttle": {"enabled": True, "detents": [0.0, None]}})}

    def set_cfg(patch):
        box["cfg"] = hud.merge_config(box["cfg"], patch)

    h = hudwin.Hud(lambda: {}, lambda: box["cfg"], set_cfg, get_throttle=lambda: Eng)
    h.thr = hudwin.Overlay(on_moved=h._thr_moved).create()
    try:
        mons = hudwin.monitors()
        k = 1.0
        h._throttle_frame(box["cfg"], 0.0, mons, k)
        assert not h.thr.shown                                                                                  # not in a vehicle seat
        set_cfg({"edit": True})
        h._throttle_frame(box["cfg"], 0.0, mons, k)
        assert h.thr.shown                                                                                      # arranging the HUD: shown, to be placed
        set_cfg({"edit": False})
        h._seated = True
        h._throttle_frame(box["cfg"], 0.0, mons, k)
        assert h.thr.shown and h.thr.size == hud.throttle_size({}, k) and h.thr.is_click_through() is True      # on, default size, click-through
        l, t, r, b = h.thr.rect()
        mon = mons[1] if len(mons) > 1 else mons[0]
        assert (l, t) == (mon[0] + 100, mon[1] + 100)                                                           # default spot: second monitor if any
        set_cfg({"throttle": {"click_through": False, "bar_w": 100, "bar_h": 40, "orientation": "horizontal", "x": 300, "y": 200, "monitor": 0}})
        h._throttle_frame(box["cfg"], 0.1, mons, k)
        assert h.thr.is_click_through() is False and h.thr.size == hud.throttle_size({"w": 100, "h": 40, "orientation": "horizontal"}, k) == (100, 40)
        assert h.thr.rect()[:2] == (mons[0][0] + 300, mons[0][1] + 200)                                          # the saved spot wins
        set_cfg({"edit": True})
        h._throttle_frame(box["cfg"], 0.2, mons, k)
        assert h.thr.drag is True and h.thr.is_click_through() is False                                         # Edit mode: draggable
        set_cfg({"edit": False, "throttle": {"click_through": True}})
        Eng.connected = False
        h._throttle_frame(box["cfg"], 0.3, mons, k)                                                             # unplugged: still shown, greyed
        assert h.thr.shown and h.thr.is_click_through() is True
        set_cfg({"throttle": {"bar_visible": False}})
        h._throttle_frame(box["cfg"], 0.4, mons, k)
        assert not h.thr.shown
        set_cfg({"throttle": {"bar_visible": True, "enabled": False}})
        h._throttle_frame(box["cfg"], 0.5, mons, k)
        assert not h.thr.shown                                                                                  # feature off: no window
        set_cfg({"throttle": {"enabled": True}})
        h._throttle_frame(box["cfg"], 0.6, mons, k)
        assert h.thr.shown
        h.get_throttle = lambda: None                                                                           # no engine: nothing shown, no error
        h._throttle_frame(box["cfg"], 0.7, mons, k)
        assert not h.thr.shown
        h.get_throttle = lambda: Eng
        h._throttle_frame(box["cfg"], 0.8, mons, k)
        # smoothness: between the 15 fps HUD frames the bar redraws the moment the value changes, and only then
        Eng.connected = True
        h._thr_ctx = (mons, k)
        h._throttle_frame(box["cfg"], 0.85, mons, k)
        sig, draws = h._thr_sig, []
        real = h.thr.present
        h.thr.present = lambda *a, **kw: (draws.append(1), real(*a, **kw))[1]
        h._thr_fast(0.86)
        assert draws == [] and h._thr_sig == sig                                                                  # nothing moved: nothing drawn
        Eng.value = 0.55
        h._thr_fast(0.87)
        assert len(draws) == 1 and h._thr_sig[0] == 0.55                                                          # moved: drawn at once
        h._thr_fast(0.88)
        assert len(draws) == 1
        h.thr.present = real
        h._thr_ctx = None
        Eng.value = 0.9
        h._thr_fast(0.9)                                                                                          # before the first full frame: no error, no draw
        assert h._thr_sig[0] == 0.55
        Eng.value = 0.4
        # saved spots: save the current one as 1, move, save as 2, then jump between them
        h._thr_commands(box["cfg"], "thr_save", 1)
        assert box["cfg"]["throttle"]["pos1"] is not None and box["cfg"]["throttle"]["pos_active"] == 1
        set_cfg({"throttle": {"monitor": 0, "x": 640, "y": 480}})
        h._throttle_frame(box["cfg"], 0.9, mons, k)                                                             # the window moves; saving reads it
        h._thr_commands(box["cfg"], "thr_save", 2)
        assert box["cfg"]["throttle"]["pos2"]["x"] == 640 and box["cfg"]["throttle"]["pos_active"] == 2
        h._thr_commands(box["cfg"], "thr_goto", None)                                                           # the other one
        assert box["cfg"]["throttle"]["pos_active"] == 1 and box["cfg"]["throttle"]["x"] == box["cfg"]["throttle"]["pos1"]["x"]
        h._thr_commands(box["cfg"], "thr_goto", 2)
        assert box["cfg"]["throttle"]["pos_active"] == 2
        h._thr_commands(hud.merge_config(CFG, {}), "thr_goto", None)                                            # nothing saved: no change, no error
    finally:
        h.thr.destroy()
        assert h.thr.hwnd is None
    assert joy.HOME_BAND > 0


def test_placement():
    from cockpit import hudwin
    mon = (0, 0, 2560, 1440)
    x, y = hudwin.placement(hud.position_of(CFG), mon, (500, 180), 1.0)
    assert x == (2560 - 500) // 2 and 0 <= y < 40                                  # default: top centre
    assert hudwin.placement({"x": 100, "y": 200}, mon, (500, 180), 1.0) == (100, 200)
    far = hudwin.placement({"x": 90000, "y": 90000}, mon, (500, 180), 1.0)
    assert far[0] < 2560 and far[1] < 1440                                         # a stale position never leaves the monitor
    second = (2560, 0, 4480, 1080)
    assert hudwin.placement({"x": 10, "y": 10}, second, (500, 180), 1.0) == (2570, 10)
    assert hudwin.drawer_position(CFG, mon, (380, 235)) == (2560 - 380, int(0.3 * 1440))
    assert hudwin.drawer_position(hud.merge_config(CFG, {"drawer_edge": "left", "drawer_y": 0.9}), mon, (30, 235))[0] == 0
    assert hudwin.drawer_position(hud.merge_config(CFG, {"drawer_y": 0.9}), mon, (30, 700))[1] <= 1440 - 700


def test_hud_snaps_to_the_bottom_middle_whatever_its_size():
    from cockpit import hudwin
    assert hud.clean_config({})["snap_bottom"] is True and hud.clean_config({"snap_bottom": False})["snap_bottom"] is False
    assert hud.clean_config({"snap_bottom": 0})["snap_bottom"] is True                      # only an explicit false switches it off
    work = (0, 0, 2560, 1400)                                                               # 40 px taskbar at the bottom of a 2560x1440 screen
    for size in ((822, 46), (438, 34), (700, 260), (1200, 400)):                            # flight strip, foot strip, odd sizes
        x, y = hudwin.bottom_middle(work, size, 1.0)
        assert x == (2560 - size[0]) // 2 and y + size[1] == 1400 - 6, size                 # centred, just above the taskbar
        assert x >= 0 and y >= 0 and x + size[0] <= 2560 and y + size[1] <= 1400            # fully visible
    assert hudwin.bottom_middle(work, (3000, 2000), 1.0) == (0, 0)                          # bigger than the screen: pinned to the corner, never off it
    second = (2560, 0, 4480, 1040)
    x, y = hudwin.bottom_middle(second, (800, 100), 2.0)
    assert x == 2560 + (1920 - 800) // 2 and y == 1040 - 100 - 12                           # another monitor, scaled margin
    if sys.platform == "win32":
        mons, works = hudwin.monitors(), hudwin.monitors(work=True)
        assert len(mons) == len(works) and all(w[2] - w[0] <= m[2] - m[0] and w[3] - w[1] <= m[3] - m[1] for m, w in zip(mons, works))
        o = hudwin.Overlay().create()
        try:
            from PIL import Image
            img = Image.new("RGBA", (500, 120), (0, 0, 0, 200))
            o.present(img, *hudwin.bottom_middle(works[0], img.size, 1.0))
            l, t, r, b = o.rect()
            wl, wt, wr, wb = works[0]
            assert abs((l + r) // 2 - (wl + wr) // 2) <= 1 and b <= wb and wb - b < 20      # the real window sits at the bottom middle of the work area
        finally:
            o.destroy()


def test_hotkey_parsing_and_config():
    ok = {"Ctrl+Alt+C": (3, 0x43, "Ctrl+Alt+C"), "ctrl+shift+f5": (6, 0x74, "Ctrl+Shift+F5"), "F13": (0, 0x7C, "F13"),
          "alt+Num5": (1, 0x65, "Alt+Num5"), "shift+space": (4, 0x20, "Shift+Space"), "Shift+Ctrl+Left": (6, 0x25, "Ctrl+Shift+Left"),
          " Ctrl + 7 ": (2, 0x37, "Ctrl+7")}
    for text, want in ok.items():
        assert hud.parse_hotkey(text) == want, text
    for bad in ("F5", "C", "Space", "Ctrl", "Ctrl+Ctrl+C", "Ctrl+A+B", "Ctrl+Alt+Bogus", "Ctrl+Alt+Delete", "+", "Ctrl+", "", "  ", None, 5,
                ["Ctrl+C"], "Ctrl+Alt+C" * 10):
        assert hud.parse_hotkey(bad) is None, bad
    assert hud.clean_config({"hotkey": "alt+ctrl+c"})["hotkey"] == "Ctrl+Alt+C"
    assert hud.clean_config({"hotkey": "C"})["hotkey"] == "" and hud.clean_config({})["hotkey"] == ""
    assert hud.merge_config(hud.clean_config({"hotkey": "Ctrl+Alt+C"}), {"scale": 1.2})["hotkey"] == "Ctrl+Alt+C"
    assert hud.merge_config(hud.clean_config({"hotkey": "Ctrl+Alt+C"}), {"hotkey": ""})["hotkey"] == ""
    assert hud.merge_config(hud.clean_config({"hotkey": "Ctrl+Alt+C"}), {"hotkey": "junk"})["hotkey"] == ""      # a bad value clears, never keeps


def test_hotkey_registration_on_a_real_window():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    import ctypes
    from cockpit import hudwin
    combo = hud.parse_hotkey("Ctrl+Alt+Shift+F9")
    fired = []
    o = hudwin.Overlay(on_hotkey=lambda: fired.append(1)).create()
    u = ctypes.WinDLL("user32")
    u.RegisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
    u.UnregisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    try:
        assert o.register_hotkey(combo[0], combo[1]) == (True, None) and o.hotkey == (combo[0], combo[1])
        assert o.register_hotkey(combo[0], combo[1]) == (True, None)             # re-registering the same one is fine
        u.PostMessageW(o.hwnd, hudwin.WM_HOTKEY, hudwin.HOTKEY_ID, 0)                # what Windows sends; no key is pressed
        from ctypes import wintypes as w
        msg = w.MSG()
        for _ in range(20):
            while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                u.TranslateMessage(ctypes.byref(msg))
                u.DispatchMessageW(ctypes.byref(msg))
            if fired:
                break
            time.sleep(0.02)
        assert fired == [1]
        o.unregister_hotkey()
        assert o.hotkey is None
        assert u.RegisterHotKey(None, 77, combo[0], combo[1])                          # another program takes it
        try:
            ok, err = o.register_hotkey(combo[0], combo[1])
            assert ok is False and "already uses" in err and o.hotkey is None
        finally:
            u.UnregisterHotKey(None, 77)
        assert o.register_hotkey(combo[0], combo[1])[0] is True                        # free again
    finally:
        o.destroy()
    assert u.RegisterHotKey(None, 78, combo[0], combo[1])                              # destroy released it
    u.UnregisterHotKey(None, 78)


def test_plain_keys_only_for_the_compatibility_method():
    for text in ("F10", "f1", "Insert", "Delete", "Home", "End", "PageUp", "PageDown", "Num5", "F24"):
        assert hud.parse_hotkey(text) is None or text in ("F24",), text                       # the standard method: no (F13+ excepted)
        assert hud.parse_hotkey(text, bare=True)[0] == 0, text
    for text in ("C", "7", "Space", "Left", "Up", "Tab", "Backquote", "Enter"):
        assert hud.parse_hotkey(text, bare=True) is None, text                                # typing and movement keys never
    assert hud.parse_hotkey("Ctrl+C", bare=True)[2] == "Ctrl+C"
    assert hud.clean_config({"hotkey": "F10"})["hotkey"] == "F10"                              # kept; the standard method refuses it later
    assert hud.clean_config({"hotkey": "C"})["hotkey"] == ""
    assert hud.system_ok(hud.parse_hotkey("Ctrl+F10")) and not hud.system_ok(hud.parse_hotkey("F10", bare=True)) and hud.system_ok(hud.parse_hotkey("F13"))


def test_hotkey_mode_setting():
    assert hud.clean_config({})["hotkey_mode"] == "poll" and hud.clean_config({"hotkey_mode": "system"})["hotkey_mode"] == "system"
    assert hud.clean_config({"hotkey_mode": "hook"})["hotkey_mode"] == "poll"                    # nothing but the two known methods
    assert hud.merge_config(hud.clean_config({"hotkey": "Ctrl+F10"}), {"hotkey_mode": "poll"})["hotkey"] == "Ctrl+F10"


def test_key_state_poller_for_games_that_hide_hotkeys():
    from cockpit import hudwin
    down = set()
    ks = lambda vk: 0x8000 if vk in down else 0                                                  # noqa: E731
    mods, vk, _ = hud.parse_hotkey("Ctrl+F10")
    p = hudwin.HotkeyPoller(mods, vk, ks)
    assert p.update() is False
    down.add(0x11)
    assert p.update() is False                                                                   # modifier alone: nothing
    down.add(0x79)                                                                               # F10
    assert p.update() is True                                                                    # pressed
    assert p.update() is False and p.update() is False                                           # held: once only
    down.discard(0x79)
    assert p.update() is False
    down.add(0x79)
    assert p.update() is True                                                                    # a second press fires again
    down.add(0x10)                                                                               # Ctrl+Shift+F10 is another combination
    down.discard(0x79)
    p.update()
    down.add(0x79)
    assert p.update() is False
    down.clear()
    p.update()
    down.update({0x79})
    assert p.update() is False                                                                   # F10 without Ctrl
    w = hudwin.HotkeyPoller(*hud.parse_hotkey("Win+Alt+F10")[:2], ks)
    down.clear()
    down.update({0x5C, 0x12, 0x79})                                                              # right Windows key counts too
    assert w.update() is True


def test_a_key_still_held_from_recording_is_not_a_press():
    from cockpit import hudwin
    held = {"on": True}
    w = hudwin.HotkeyPoller(0, 0x78, keystate=lambda v: 0x8000 if held["on"] and v == 0x78 else 0)
    assert w.update() is False
    held["on"] = False
    assert w.update() is False
    held["on"] = True
    assert w.update() is True


def test_press_diagnostics_and_admin_flag():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    from cockpit import hudwin
    assert isinstance(hudwin.is_admin(), bool)
    h = hudwin.Hud(lambda: {}, lambda: CFG, lambda d: None)
    assert h.info["hotkey_presses"] == 0 and h.info["hotkey_last"] is None and h.info["admin"] == hudwin.is_admin()
    h._hotkey_fired()
    h._hotkey_fired()
    assert h.info["hotkey_presses"] == 2 and h.info["hotkey_last"]["at"] > 0 and isinstance(h.info["hotkey_last"]["front"], str)
    assert [c for c, _ in h._cmd] == ["hotkey", "hotkey"]


def test_hotkey_follows_the_hud_state():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    from cockpit import hudwin
    h = hudwin.Hud(lambda: {}, lambda: CFG, lambda d: None)
    h.main = hudwin.Overlay().create()
    try:
        on = hud.merge_config(CFG, {"hotkey": "Ctrl+Alt+Shift+F9", "drawer": True, "enabled": True, "hotkey_mode": "system"})
        h._sync_hotkey(on)
        assert h.main.hotkey and h.info["hotkey_active"] and h.info["hotkey_error"] is None
        h._sync_hotkey(None)                                                           # HUD hidden or recording: let go of it
        assert h.main.hotkey is None and h.info["hotkey_active"] is False
        h._sync_hotkey(hud.merge_config(on, {"hotkey": "Ctrl+Alt+Shift+F8"}))
        assert h.main.hotkey and h.main.hotkey[1] == 0x77                              # a changed combination is re-registered
        h._sync_hotkey(hud.merge_config(on, {"hotkey": ""}))
        assert h.main.hotkey is None and h.info["hotkey_error"] is None
        bare = hud.merge_config(on, {"hotkey": "F10"})
        h._sync_hotkey(bare)                                                               # standard method + plain key: refused, explained
        assert h.main.hotkey is None and h.info["hotkey_active"] is False and "Compatibility" in h.info["hotkey_error"]
        h._sync_hotkey(hud.merge_config(bare, {"hotkey_mode": "poll"}))                     # compatibility: a plain F10 is fine
        assert h.poller is not None and h.poller.mods == 0 and h.poller.vk == 0x79 and h.info["hotkey_active"] is True
        h._sync_hotkey(hud.merge_config(on, {"hotkey_mode": "poll"}))                       # compatibility: nothing registered
        assert h.main.hotkey is None and h.poller is not None and h.info["hotkey_active"] is True
        h._sync_hotkey(on)
        assert h.poller is None and h.main.hotkey is not None                              # and back
        h._sync_hotkey(hud.merge_config(on, {"hotkey_mode": "poll"}))
        h._sync_hotkey(None)
        assert h.poller is None and h.main.hotkey is None and h.info["hotkey_active"] is False
    finally:
        h.main.destroy()


from cockpit import web


def _req(url, body=None, headers=None):
    r = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(), headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=3) as x:
            return x.status, x.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_throttle_hotkeys_follow_the_feature_and_act():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    from cockpit import hudwin
    c = hud.merge_config(CFG, {"throttle": {"hotkey_toggle": "ctrl+alt+shift+f6", "hotkey_spot": "F7 ", "enabled": True}, "hotkey_mode": "system"})
    assert c["throttle"]["hotkey_toggle"] == "Ctrl+Alt+Shift+F6" and c["throttle"]["hotkey_spot"] == "F7"          # normalised; a plain key is kept
    assert hud.merge_config(c, {"throttle": {"hotkey_spot": "Q"}})["throttle"]["hotkey_spot"] == ""                # letters alone are never a hotkey
    assert hud.merge_config(c, {"throttle": {"hotkey_spot": 5}})["throttle"]["hotkey_spot"] == ""
    box = {"cfg": c}
    h = hudwin.Hud(lambda: {}, lambda: box["cfg"], lambda p: box.update(cfg=hud.merge_config(box["cfg"], p)))
    h.thr = hudwin.Overlay().create()
    try:
        h._sync_thr_hotkeys(c)
        ids = hudwin.THR_HOTKEY_IDS
        assert ids["hotkey_toggle"] in h.thr.extra and ids["hotkey_spot"] not in h.thr.extra                       # standard method: the combination is registered, a plain F7 is refused
        assert h.info["thr_hotkeys"]["hotkey_toggle"]["active"] and "Ctrl, Alt or Shift" in h.info["thr_hotkeys"]["hotkey_spot"]["error"]
        h._sync_thr_hotkeys(hud.merge_config(c, {"throttle": {"enabled": False}}))                                # feature off: let go of everything
        assert not h.thr.extra and not h.thr_pollers and not h.info["thr_hotkeys"]["hotkey_toggle"]["active"]
        h.hotkey_paused = True
        h._sync_thr_hotkeys(c)                                                                                    # the page is recording: let go too
        assert not h.thr.extra
        h.hotkey_paused = False
        poll = hud.merge_config(c, {"hotkey_mode": "poll"})
        h._sync_thr_hotkeys(poll)                                                                                 # compatibility: nothing registered, both watched
        assert not h.thr.extra and set(h.thr_pollers) == {"hotkey_toggle", "hotkey_spot"} and h.info["thr_hotkeys"]["hotkey_spot"]["active"]
        pl = h.thr_pollers["hotkey_spot"]
        down = {"v": False}
        pl.keystate = lambda v: 0x8000 if (down["v"] and v == 0x76) else 0                                        # F7 only
        assert pl.update() is False
        down["v"] = True
        assert pl.update() is True and pl.update() is False                                                       # once per press
        h._thr_key_fired("hotkey_spot")
        h._thr_key_fired("hotkey_toggle")
        assert h._cmd == [("thr_goto", None), ("thr_toggle", None)] and h.info["thr_hotkeys"]["hotkey_toggle"]["presses"] == 1
        h._thr_commands(box["cfg"], "thr_toggle", None)
        assert box["cfg"]["throttle"]["bar_visible"] is False
        h._thr_commands(box["cfg"], "thr_toggle", None)
        assert box["cfg"]["throttle"]["bar_visible"] is True
        h._sync_thr_hotkeys(poll)
        h._sync_thr_hotkeys(hud.merge_config(poll, {"throttle": {"hotkey_toggle": "", "hotkey_spot": ""}}))
        assert not h.thr_pollers                                                                                  # cleared: nothing watched
    finally:
        h.thr.destroy()
        assert not h.thr.extra


def test_the_drawer_from_before_it_stood_alone_looks_the_same():
    was = lambda **raw: hud.clean_config(raw)["drawer"]                                             # noqa: E731
    assert was(enabled=True) and was(enabled=True, drawer=True) and not was(enabled=True, drawer=False)
    assert not was(enabled=False, drawer=True) and not was()                                        # it was "on" but never seen: no tab out of nowhere
    now = hud.merge_config(hud.clean_config({}), {"drawer": True})
    assert now["drawer"] and not now["enabled"] and hud.clean_config(now)["drawer"]                 # its own switch from here on


def test_the_drawer_shows_and_opens_with_the_hud_off():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    import time
    from cockpit import alerts, hudwin
    mine = hud.merge_config(CFG, {"enabled": False, "drawer": True, "hotkey": "F9"})
    groups = {"hud_groups": {"g1": {"ids": ["enabled"]}, "g2": {"ids": ["drawer"]}}}
    box = {"cfg": mine}
    h = hudwin.Hud(lambda: {}, lambda: box["cfg"], lambda p: None)

    def until(check):
        end = time.monotonic() + 5
        while not check() and time.monotonic() < end:
            time.sleep(0.02)
        assert check(), h.info
    h.start()
    try:
        until(lambda: h.info["running"] and h.drawer.shown and h.info["hotkey_active"])
        assert not h.main.shown and not h.info["visible"]
        h._hotkey_fired()
        until(lambda: h.info.get("drawer_open") and h.openness > 0.99)
        box["cfg"] = alerts.cut_config(dict(mine, enabled=True), dict(groups, breakers={"g1": False}))      # a group without it hides the HUD only
        time.sleep(0.3)
        assert h.drawer.shown and h.drawer_open and not h.main.shown
        box["cfg"] = alerts.cut_config(mine, dict(groups, breakers={"g2": False}))                          # its own group hides it
        until(lambda: not h.drawer.shown and not h.info["hotkey_active"])
        assert h.info["error"] is None
    finally:
        h.stop()


def test_group_hotkeys_work_while_nothing_shows():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    from cockpit import hudwin
    c = hud.merge_config(CFG, {"enabled": False, "hotkey_g1": "ctrl+alt+shift+f6", "hotkey_g2": "F7", "hotkey_g3": "Q", "hotkey_mode": "system"})
    assert (c["hotkey_g1"], c["hotkey_g2"], c["hotkey_g3"]) == ("Ctrl+Alt+Shift+F6", "F7", "")
    flipped = []
    h = hudwin.Hud(lambda: {}, lambda: c, lambda p: None, flip_group=flipped.append)
    h.main = hudwin.Overlay().create()
    try:
        h._sync_group_hotkeys(c)
        assert set(h.main.extra) == {hudwin.GROUP_HOTKEY_IDS["hotkey_g1"]} and "Compatibility" in h.info["group_hotkeys"]["hotkey_g2"]["error"]
        poll = dict(c, hotkey_mode="poll")
        h._sync_group_hotkeys(poll)
        assert not h.main.extra and set(h.group_pollers) == {"hotkey_g1", "hotkey_g2"} and not h._nothing_on(poll, {})       # watched, so the loop stays quick
        h._group_key_fired("hotkey_g2")
        assert h._cmd == [("group", "g2")] and h.info["group_hotkeys"]["hotkey_g2"]["presses"] == 1
        h.hotkey_paused = True
        h._sync_group_hotkeys(poll)
        assert not h.group_pollers
    finally:
        h.main.destroy()


def test_the_drawer_lets_every_click_through_and_opens_by_command_only():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    import time
    from cockpit import hudwin
    flipped, box = [], {"cfg": dict(CFG, enabled=False)}
    h = hudwin.Hud(lambda: {}, lambda: box["cfg"], lambda p: None, flip_group=flipped.append)
    h.start()
    try:
        end = time.monotonic() + 5
        while not (h.drawer and h.info["running"]) and time.monotonic() < end:
            time.sleep(0.02)
        assert h.drawer.is_click_through() and not hasattr(h.drawer, "on_click")
        h._group_key_fired("hotkey_g3")
        while not flipped and time.monotonic() < end:
            time.sleep(0.02)
        assert flipped == ["g3"] and h.info["error"] is None
    finally:
        h.stop()


def test_throttle_settings_page_is_wired_to_the_hooks():
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    html = (root / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    app = (root / "cockpit" / "host.py").read_text(encoding="utf-8")
    for needle in ('id="setthrsec"', 'id="setthr"', 'id="thrdlg"', "buildThrottleSettings", "openThrGuide"):
        assert needle in html, needle
    for kind in ("preview", "scan", "detect"):                                 # every request the page makes is one the app accepts
        assert 'thrAsk("%s")' % kind in html and '"%s"' % kind in app
    assert html.count("function thrSlider") == 1 and "throttle_ask" in html and "throttle_ask" in app
    import re
    names = re.findall(r"^function (\w+)\(", html, re.M)
    assert len(names) == len(set(names)), [n for n in set(names) if names.count(n) > 1]        # a second function of the same name silently replaces the first
    for needle in ('id="huddlg"', 'id="thrsetdlg"', 'id="tpdlg"', 'id="sethelp"', "function group(", "function openHudDlg("):
        assert needle in html, needle
    assert html.count('class="hudhint help"') >= 2 and ".help { display:none; }" in html           # explanations are hidden until asked for
    cfg = hud.merge_config(hud.clean_config({}), {"throttle": {"enabled": True}})                # a partial post keeps the other settings
    cfg = hud.merge_config(cfg, {"throttle": {"axis": "V"}})
    assert cfg["throttle"]["enabled"] is True and cfg["throttle"]["axis"] == "V"


def test_hud_endpoint():
    cur = {"v": hud.clean_config({})}

    def hook(want):
        if want:
            cur["v"] = hud.merge_config(cur["v"], {k: v for k, v in want.items() if k != "drawer_open"})
        return dict(cur["v"], running=True, monitors=2)
    srv = make_server("127.0.0.1", 8776, State(), hooks={"hud": hook, "pairing": paired.everyone()})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:8776"
    try:
        assert json.loads(_req(base + "/api/app")[1])["hud"] is True
        code, body = _req(base + "/api/hud")
        assert code == 200 and json.loads(body)["enabled"] is False and json.loads(body)["monitors"] == 2
        code, body = _req(base + "/api/hud", {"enabled": True, "layers": {"panel": 0.25, "values": 0.0}, "scale": 50})
        got = json.loads(body)
        assert code == 200 and got["enabled"] and got["layers"]["panel"] == 0.25 and got["layers"]["values"] == hud.VALUES_FLOOR
        assert got["scale"] == hud.SCALE_RANGE[1]                                                  # clamped by the merge, not trusted
        assert _req(base + "/api/hud", ["x"])[0] == 400 and _req(base + "/api/hud", "text")[0] == 400
        assert _req(base + "/api/hud", {"enabled": False}, {"Origin": "http://evil.example"})[0] == 403 and cur["v"]["enabled"] is True
        real = web.is_loopback
        web.is_loopback = lambda ip: False                                                          # as a tablet on the network
        try:
            assert json.loads(_req(base + "/api/app")[1])["hud"] is True and _req(base + "/api/hud")[0] == 200
            assert _req(base + "/api/hud", {"clock": False})[0] == 200 and cur["v"]["clock"] is False
            for key in sorted(web.HUD_PC_ONLY):
                assert _req(base + "/api/hud", {key: True, "enabled": False})[0] == 403 and cur["v"]["enabled"] is True, key
            for key in sorted(web.THROTTLE_PC_ONLY):
                assert _req(base + "/api/hud", {"throttle": {key: "Ctrl+C"}})[0] == 403, key
            assert "hotkey_last" not in web.hud_for_lan({"hotkey_last": {"front": "a window"}, "clock": True})
        finally:
            web.is_loopback = real
    finally:
        srv.shutdown()
        srv.server_close()
    srv = make_server("127.0.0.1", 8777, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert json.loads(_req("http://127.0.0.1:8777/api/app")[1])["hud"] is False
        assert _req("http://127.0.0.1:8777/api/hud")[0] == 404 and _req("http://127.0.0.1:8777/api/hud", {"enabled": True})[0] == 404
    finally:
        srv.shutdown()
        srv.server_close()


def test_overlays_scale_with_the_screen():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    import tempfile
    from cockpit import hudwin
    from cockpit.settings import Settings
    hd, qhd, uhd = (0, 0, 1920, 1080), (0, 0, 2560, 1440), (0, 0, 3840, 2160)
    assert hudwin.overlay_scale(1.0, hd) == 1.0 and hudwin.overlay_scale(1.0, qhd) == 1.0          # as it always looked up to 1440
    assert hudwin.overlay_scale(1.0, uhd) == 1.5 and hudwin.overlay_scale(1.5, uhd) == 1.5 and hudwin.overlay_scale(2.0, uhd) == 2.0
    screens = [qhd]
    with tempfile.TemporaryDirectory() as d:
        spots = hudwin.Spots(Settings(d), screens=lambda: screens)
        for aid in ("altitude", "fuel"):
            spots.set(aid, 1280, 720, 1.5)
            assert spots.get(aid) == ((1280, 720), 1.5)
            screens = [hd]
            assert spots.get(aid) == ((960, 540), 1.5)                                          # same relative place
            screens = [hd, qhd]
            screens = [qhd]
    for w, h in ((1280, 720), (1920, 1080), (3840, 2160)):                                       # default places are on screen
        k = hudwin.overlay_scale(1.0, (0, 0, w, h))
        for aid, (x, y) in hudwin.default_places((0, 0, w, h - 40), k).items():
            assert 0 <= x < w and 0 <= y < h, (w, h, aid)



def test_the_rrr_reminder_blinks_and_sounds_once():
    from cockpit import alerts, chirp, hudwin
    r = hud.RrrReminder()
    r.landed_at = 100.0 - r.DELAY_S
    assert [r.lit(100.0 + t) for t in (0.1, 0.5, 0.9, 1.3, 1.7, 2.5, 3.0)] == [True, False, True, False, True, True, True]
    for name in ("tap", "tapfail") + alerts.SOUNDS[1:]:
        assert chirp.wav_for(name)[:4] == b"RIFF" and chirp.play(name, start=False) is not None
    heard = []
    h = hudwin.Hud(lambda: {}, lambda: {}, lambda d: None, ring=heard.append)
    on = {"rrr": {"level": 1, "cfg": {"sound": "chirp"}}}
    h._rrr_sound(on); h._rrr_sound(on)
    assert heard == ["chirp"]                                             # once, when it appears
    h._rrr_sound({}); h._rrr_sound({"rrr": {"level": 1, "cfg": {"sound": "none"}}})
    assert heard == ["chirp"]


def test_the_tables_fit_long_names():
    rows = [["An Extraordinarily Long Weapon Name %d" % i, "12 mags", i == 0] for i in range(8)]
    state = {"title": "Combat kit", "stats": rows, "cfg": {"on": True}}
    assert hud.render_card(state).size == (hud.CARD_SIZE[0], hud.STATS_TOP + 8 * hud.STATS_ROW + 36)
    font = hud._font("semi", 11)
    cut = hud._clip(rows[0][0], font, 100)
    assert cut.endswith("...") and font.getlength(cut) <= 100 and hud._clip("P4-AR", font, 100) == "P4-AR"
    wrap = {"title": "Combat contract", "value": "1 / 3", "sub": "Eliminate all hostiles " * 6, "wrap": True, "level": 1, "word": "OBJECTIVE"}
    assert hud.render_card(wrap).size[1] == hud.CARD_SIZE[1] + hud.WRAP_H


def test_combat_line():
    assert CFG["combat_line"] is True and hud.clean_config({"combat_line": False})["combat_line"] is False
    out = {"6.1.1.1": 80.0, "6.1.1.2": 100.0, "6.1.2.1": 100.0, "6.1.2.2": 100.0, "6.1.7": 92, "6.2.6.1[0].2": "Stanton"}
    kit = {"known": True, "medpens": 0, "grenades": 1, "weapons": [{"name": "P4-AR", "spare": 4}]}
    s = {"connected": True, "fields": out, "game": {"fps": {"kit": kit}}}
    assert hud.combat_line(s, CFG, "foot")
    assert [(c[0], c[1], c[2]) for c in hud.combat_cells(s)][1:] == [("heart", "92", hud.WHITE), ("medpen", "0", hud.RED),
                                                                      ("grenade", "1", hud.AMBER), ("mag", "4", hud.WHITE)]
    low = dict(s, fields=dict(out, **{"6.1.2.1": 50.0, "6.1.10": 2}), game={})
    assert [c[0] for c in hud.combat_cells(low)] == ["health", "oxygen", "heart", "medpen", "grenade", "mag", "drug"]
    assert [c[1] for c in hud.combat_cells(low)][3:6] == ["--", "--", "--"]
    # unchanged: in an armistice zone, unknown zone, flight, switched off, disconnected
    assert not hud.combat_line(dict(s, fields=dict(out, **{"6.2.6.3": True})), CFG, "foot")
    bare = {"6.1.1.1": 80.0, "6.1.1.2": 100.0}
    assert not hud.combat_line(dict(s, fields=bare), CFG, "foot")
    assert hud.combat_line(dict(s, fields=bare, game={"zone": {"armistice": False}}), CFG, "foot")
    assert not hud.combat_line(dict(s, fields=bare, game={"zone": {"armistice": True}}), CFG, "foot")
    assert not hud.combat_line(s, CFG, "flight") and not hud.combat_line(s, hud.clean_config({"combat_line": False}), "foot")
    assert not hud.combat_line(dict(s, connected=False), CFG, "foot")
    for k in (0.7, 1.0, 1.8):
        for snapshot in (s, low):
            img = hud.render_main(snapshot, CFG, k, 0.0, 1.0)
            assert img.size == hud.main_size("foot", k) and img.getbbox() is not None


def test_ship_combat_line():
    assert CFG["ship_combat_line"] is True and hud.clean_config({"ship_combat_line": False})["ship_combat_line"] is False
    f = {"3.2.2": "AEGS_Gladius_1", "3.2.8.3.1": 214.0, "3.2.8.3.5.3": 0.62, "3.2.9.3": True, "3.2.9.8": True, "3.2.11": 0.45,
         "3.2.12.1": 2, "4.5[0].1": 1, "4.5[0].2": 6, "4.5[1].1": 2, "6.2.6.2.2": "x"}
    f.update({"3.2.10.2[%d]" % i: v for i, v in enumerate((0.9, 0.8, 0.8, 0.4))})
    s = {"connected": True, "fields": f, "game": {"fight": {"kills": 3}}}
    assert hud.ship_combat_line(s, CFG, "flight")
    got = [(c[0], c[1], c[2]) for c in hud.ship_cells(s, CFG)]
    assert got == [("hull", "45%", hud.AMBER), ("shield", "R 40%", hud.WHITE), ("decoy", "6", hud.WHITE), ("noise", "0", hud.RED),
                   ("boost", "62%", hud.ACCENT if hud.accent_for(s) == hud.ACCENT else hud.accent_for(s)), ("speed", "214", hud.WHITE),
                   ("kills", "3", hud.WHITE)]
    # the alert settings give the thresholds
    mine = dict(CFG, alerts={"debrief": {"line": {"shield_warn": 50, "shield_crit": 45, "hull_warn": 40, "hull_crit": 10, "decoys": 8, "noise": 4}}})
    assert [c[2] for c in hud.ship_cells(s, mine)][:3] == [hud.WHITE, hud.RED, hud.AMBER]
    empty = {"connected": True, "fields": {"3.2.2": "AEGS_Gladius_1"}, "game": {}}
    assert [c[1] for c in hud.ship_cells(empty, CFG)] == ["--"] * 7
    assert hud.ship_cells(dict(s, fields=dict(f, **{"3.2.9.8": False})), CFG)[1][1] == "OFF"
    # not: NAV, weapons off, in armistice, zone unknown, on foot view, switched off, disconnected, not in a ship
    for change in ({"3.2.12.1": 1}, {"3.2.9.3": False}, {"6.2.6.3": True}):
        assert not hud.ship_combat_line(dict(s, fields=dict(f, **change)), CFG, "flight"), change
    unknown = dict(s, fields={k: v for k, v in f.items() if not k.startswith("6.")})
    assert not hud.ship_combat_line(unknown, CFG, "flight")
    assert hud.ship_combat_line(dict(unknown, game={"zone": {"armistice": False}}), CFG, "flight")
    assert not hud.ship_combat_line(s, CFG, "foot") and not hud.ship_combat_line(s, hud.clean_config({"ship_combat_line": False}), "flight")
    assert not hud.ship_combat_line(dict(s, connected=False), CFG, "flight")
    assert not hud.ship_combat_line(dict(s, fields={"6.1.1.1": 1.0}), CFG, "flight")
    # in a fight it shows whatever the mode and zone, and goes when the fight does
    nav = dict(s, fields=dict(f, **{"3.2.12.1": 1, "6.2.6.3": True}))
    assert hud.ship_combat_line(nav, dict(CFG, alerts={"debrief": {"line": {"fighting": True}}}), "flight")
    assert not hud.ship_combat_line(nav, dict(CFG, alerts={"debrief": {"line": {"fighting": False}}}), "flight")
    for k in (0.7, 1.0, 1.8):
        for cfg in (CFG, dict(CFG, throttle=dict(CFG["throttle"], enabled=True))):
            img = hud.render_main(s, cfg, k, 0.0, 1.0)
            assert img.size == hud.main_size("flight", k, cfg is not CFG) and img.getbbox() is not None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

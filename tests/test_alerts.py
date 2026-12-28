r"""Alert engine tests (cockpit/alerts.py): every rule, the settings, per-ship values, transient events and what a device on the network
may save. Plain asserts. Run: .venv\Scripts\python tests\test_alerts.py"""
import subprocess
import copy
import json
import pathlib
import sys
import tempfile
import threading
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import alerts, altitude, mock, web, wire  # noqa: E402,F401
import paired  # noqa: E402  (tests/paired.py)
from cockpit.settings import Settings  # noqa: E402
from cockpit.state import State  # noqa: E402

LABELS = {"3.2.8.1.2": {"enum": {"0": "G_UNSPECIFIED", "1": "G_RETRACTED", "2": "G_DEPLOYING", "3": "G_DEPLOYED", "4": "G_RETRACTING"}},
          "3.2.13.1": {"enum": {"0": "Q_UNSPECIFIED", "1": "Q_OFF", "2": "Q_IDLE", "3": "Q_ALIGNING", "4": "Q_TRAVELING", "5": "Q_COOLDOWN"}}}
IDS = ["altitude", "gearup", "fuel", "shields", "countermeasures", "threat", "hit", "oxygen", "health", "food", "water", "surroundings", "gload",
       "link", "quantum", "zones", "contract", "money", "playtime", "rrr",
       "damage", "injury", "kit", "kitcheck", "trespass", "armor", "combat", "recap", "drugs",
       "target", "shipcheck", "debrief", "haul", "refinery"]
ALWAYS = {"power": True, "on": True, "always": True}                     # overlays that stay up: "show" then says whether there is something to show
ALL_ON = {"alerts": {i: dict(ALWAYS) for i in IDS}, "altitude": dict(ALWAYS)}


def ship(**more):
    f = {"3.2.2": "AEGS_Gladius_1234567890", "3.2.8.3.2": 0.8, "3.2.8.3.1": 90.0}
    f.update({k.lstrip("_").replace("_", "."): v for k, v in more.items()})
    return f


def actor(**more):
    f = {"6.1.1.1": 100.0, "6.1.1.2": 100.0, "6.2.1": 1}
    f.update({k.lstrip("_").replace("_", "."): v for k, v in more.items()})
    return f


def run(fields, settings=ALL_ON, engine=None, now=1000.0, connected=True, **snap):
    altitude._ARM = altitude.Arming()
    s = dict({"connected": connected, "fields": fields, "game": {}}, **snap)
    return (engine or alerts.Engine()).evaluate(s, settings, LABELS, now=now)


def test_shapes_and_defaults():
    assert [d["id"] for d in alerts.REGISTRY] == IDS
    json.dumps(alerts.REGISTRY)
    for d in alerts.REGISTRY:
        assert set(d) == {"id", "title", "group", "note", "params", "defaults", "live"} and d["group"] in ("ship", "suit", "info")
        assert d["defaults"]["sound"] in alerts.SOUNDS and d["defaults"]["overlay"] is (d["id"] in alerts.CARDS) and d["defaults"]["on"] and not d["defaults"]["always"] and d["defaults"]["opacity"] == 100
        assert d["defaults"]["hud"] is (d["id"] in ("threat", "hit", "oxygen", "health", "food", "water", "rrr",
                                                    "damage", "injury", "kitcheck", "trespass", "armor", "combat", "drugs",
                                                    "target", "shipcheck", "haul", "refinery"))
        assert d["defaults"]["power"] is (d["id"] not in ("hit", "surroundings", "gload", "quantum", "zones", "contract", "money", "playtime", "kit"))
        for p in d["params"]:
            assert set(p) == {"key", "label", "unit", "min", "max", "step", "default"}
    for fields, connected in (({}, True), (ship(), True), (ship(), False)):
        got = run(fields, connected=connected)
        assert list(got) == IDS
        for ident, s in got.items():
            assert set(s) - {"line"} == {"level", "text", "word", "value", "sub", "frac", "bars", "ring", "big", "show", "seq", "cfg", "title", "muted"}
            assert set(s["cfg"]) == {"power", "on", "hud", "overlay", "always", "opacity", "sound"} | {p["key"] for p in alerts.DEFS[ident]["params"]}
        json.dumps(got)
    off = run(ship(_3_2_8_3_2=0.01, _3_2_7_10=5, _6_1_2_2=100), connected=False)
    assert all(s["level"] == 0 and not s["show"] for s in off.values())


def test_altitude():
    e = alerts.Engine()
    altitude._ARM = altitude.Arming()

    def at(radar):
        return e.evaluate({"connected": True, "fields": ship(_3_2_8_3_7=radar)}, {}, LABELS)["altitude"]
    assert at(200)["level"] == 0
    a = at(120)
    assert a["level"] == 1 and a["word"] == "LOW ALTITUDE" and a["text"] == "LOW ALTITUDE  -  120 m" and a["value"] == "120 m" and a["show"]
    b = at(40)
    assert b["level"] == 2 and b["word"] == "PULL UP" and b["seq"] == a["seq"] + 1
    assert at(40)["seq"] == b["seq"] and at(120)["seq"] == b["seq"]


def test_gear_up():
    def seq(last, **kw):
        e = alerts.Engine()
        run(ship(_3_2_8_3_7=300, _3_2_8_1_2=1), engine=e)
        return run(ship(_3_2_8_3_7=last, _3_2_8_1_2=kw.get("gear", 1), _3_2_8_3_8=kw.get("vs", -3.0), _3_2_8_3_1=kw.get("speed", 50.0)), engine=e)["gearup"]
    assert seq(80)["level"] == 1 and seq(80)["text"] == "GEAR UP"
    for got in (seq(120), seq(80, gear=3), seq(80, vs=2.0), seq(80, speed=200.0)):
        assert got["level"] == 0
    assert run(ship(_3_2_8_3_7=80, _3_2_8_1_2=1, _3_2_8_3_8=-3.0))["gearup"]["level"] == 0       # not armed: just took off


def test_fuel_shields_and_countermeasures():
    assert run(ship(_3_2_8_3_2=0.5))["fuel"]["level"] == 0
    a = run(ship(_3_2_8_3_2=0.2))["fuel"]
    assert a["level"] == 1 and a["text"] == "LOW FUEL 20%" and a["frac"] == 0.2
    assert run(ship(_3_2_8_3_2=0.09))["fuel"]["level"] == 2
    empty = ship()
    del empty["3.2.8.3.2"]
    assert run(empty)["fuel"]["level"] == 0 and run(empty)["fuel"]["show"] is False          # no level sent: unknown, never "empty"
    assert run(ship(_3_2_8_3_2=0.0))["fuel"]["value"] == "0%" and run(actor())["fuel"]["show"] is False
    from cockpit.state import State
    st, bare = State(), {"3.2.2": "DRAK_Cutlass_Red", "3.2.8.3.1": 0.0}
    st.update(bare)
    assert "3.2.8.3.2" not in st.snapshot()["fields"]                                       # never sent for this ship: stays unknown
    st.update(dict(bare, **{"3.2.8.3.2": 0.8})); st.update(bare)
    assert "3.2.8.3.2" not in st.snapshot()["fields"]                                       # it was far from empty: a gap is not a zero
    st.update(dict(bare, **{"3.2.8.3.2": 0.02})); st.update(bare)
    assert st.snapshot()["fields"]["3.2.8.3.2"] == 0.0                                      # nearly out, then left out: a real zero
    st.update(dict(bare, **{"3.2.2": "AEGS_Gladius", "3.2.8.3.2": 0.5})); st.update(bare)   # another ship in between
    assert st.snapshot()["fields"]["3.2.8.3.2"] == 0.0
    st.update(dict(bare, **{"3.2.2": "ANVL_Arrow"}))
    assert "3.2.8.3.2" not in st.snapshot()["fields"]
    f = ship(_3_2_10_1=0.9, _3_2_9_8=True, _3_2_11=0.87)
    f.update({"3.2.10.2[%d]" % i: v for i, v in enumerate((0.9, 0.2, 0.8, 0.7))})
    a = run(f)["shields"]
    assert a["level"] == 1 and a["ring"] and [b[0] for b in a["bars"]] == ["FRONT", "BACK", "LEFT", "RIGHT", "HULL"] and a["text"] == "REAR SHIELD 20% - SHOW FRONT"
    assert run(dict(f, **{"3.2.11": 0.2}))["shields"]["text"] == "HULL CRITICAL 20%"
    assert run(dict(f, **{"3.2.9.8": False}))["shields"]["level"] == 0                    # switched off is not low
    a = run(ship())["shields"]
    assert a["level"] == 0 and a["value"] == "--" and a["bars"] is None and not a["ring"] and not a["show"]
    cm = {"4.5[0].1": 1, "4.5[0].2": 3, "4.5[1].1": 2, "4.5[1].2": 18}
    a = run(dict(ship(), **cm))["countermeasures"]
    assert a["level"] == 1 and a["text"] == "LOW DECOYS 3" and a["value"] == "3 / 18"
    assert run(dict(ship(), **{"4.5[0].1": 2}))["countermeasures"]["text"] == "LOW NOISE 0"        # zero is left out; decoys are not reported
    assert run(ship())["countermeasures"]["show"] is False


def test_shields_stay_quiet_while_charging_after_boarding():
    f = ship(_3_2_10_1=0.05, _3_2_9_8=True)
    assert run(f)["shields"]["level"] == 0


def test_threat():
    a = run(ship())["threat"]
    assert a["level"] == 0 and a["value"] == "CLEAR" and a["show"] and not run(ship(), {})["threat"]["show"] and not run(actor())["threat"]["show"]
    got = run(ship(_3_2_7_9=3, _3_2_7_10=5))
    for ident, lv, text in (("threat", 2, "MISSILE WARNING"), ("hit", 1, "HIT WARNING")):
        a = got[ident]
        assert a["level"] == lv and a["text"] == text and a["big"] and a["show"] and a["cfg"]["hud"]
    got = run(ship(_3_2_7_9=5))
    assert got["hit"]["level"] == 2 and got["threat"]["level"] == 0 and got["threat"]["value"] == "CLEAR"
    assert run(actor(_3_2_7_10=5, _3_2_7_9=5))["threat"]["level"] == 0 and run(actor(_3_2_7_9=5))["hit"]["level"] == 0


def test_the_hit_warning_goes_off_without_the_missile_warning():
    off = {"alerts": {"hit": dict(ALWAYS, power=False)}}
    e = alerts.Engine()
    a = run(ship(_3_2_7_9=5), off, e, 1.0)
    assert a["hit"]["level"] == 0 and not a["hit"]["show"] and a["threat"]["seq"] == 0
    b = run(ship(_3_2_7_9=5, _3_2_7_10=5), off, e, 2.0)                                              # a missile while being hit is news
    assert b["threat"]["level"] == 2 and b["threat"]["seq"] == 1 and b["hit"]["level"] == 0


def test_settings_of_the_joint_missile_and_hit_alert_go_to_both():
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "settings.json"
        p.write_text(json.dumps({"alerts": {"threat": {"power": False, "sound": "low"}}, "hud_groups": {"g1": {"name": "A", "ids": ["threat", "fuel"]}}}))
        s = Settings(d)
        got = s.get()
        assert got["alerts"]["hit"] == dict(got["alerts"]["threat"], on=True) and got["hud_groups"]["g1"]["ids"] == ["threat", "fuel", "hit"]
        s.update({"alerts": {"threat": {"sound": "high"}}, "hud_groups": {"g1": {"name": "A", "ids": ["threat"]}}})
        got = Settings(d).get()                                                                      # once only: later choices stay
        assert "hit" not in got["alerts"] and got["hud_groups"]["g1"]["ids"] == ["threat"] and "hit_split" not in got


def test_only_new_players_start_with_the_hit_warning_off():
    power = lambda s: alerts.settings_for(s.get(), "hit")["power"]                                   # noqa: E731
    with tempfile.TemporaryDirectory() as d:
        s = Settings(d)
        assert not power(s) and alerts.settings_for(s.get(), "threat")["power"]
        s.update({"sound": True})
        assert not power(Settings(d))                                                                # and after a restart
        for old in ({"sound": True}, {"alerts": {"threat": {"sound": "low"}}}, {"alerts": {"threat": {"power": True}}}):
            s.path.write_text(json.dumps(old))
            assert power(Settings(d)), old
        s.path.write_text(json.dumps({"alerts": {"threat": {"on": False}}}))                         # it was off: it stays off
        assert not power(Settings(d))


def test_suit_gauges():
    for ident, n in (("health", 1), ("oxygen", 2), ("food", 3), ("water", 4)):
        for cur, want in ((80.0, 0), (30.0, 1), (10.0, 2), (None, 2)):
            f = {"6.1.%d.2" % n: 100.0}
            if cur is not None:
                f["6.1.%d.1" % n] = cur
            a = run(f)[ident]
            if ident == "health" and cur is None:          # at death the game leaves health out: no alarm from that
                assert a["level"] == 0 and not a["show"]
                continue
            assert a["level"] == want and a["show"], (ident, cur)
        assert run({})[ident]["value"] == "--"


def test_link_card_lists_every_reading_and_marks_the_causes():
    a = run({"9.5.7.1": 29.0, "9.5.7.2": 0.0, "9.5.8.1": 4.0, "9.5.7.3": 250000.0})["link"]
    assert [x[0] for x in a["stats"]] == ["Ping", "Packet loss", "Server FPS", "Server hitches", "Data in", "Data out"]
    assert [x[0] for x in a["stats"] if x[2]] == ["Server FPS"] and a["text"] == "LINK UNSTABLE: server 4 fps"
    assert a["stats"][4][1] == "250.0 kbit/s" and a["stats"][5][1] == "--"


def test_surroundings_gload_and_link():
    assert run(actor(_6_3_1=20))["surroundings"]["level"] == 0
    assert run(actor(_6_3_1=20, _6_3_2=0.2))["surroundings"]["word"] == "RADIATION"
    assert run(actor(_6_3_1=-180))["surroundings"]["word"] == "EXTREME COLD"
    a = run(actor(_6_3_1=-180), {})["surroundings"]
    assert a["level"] == 0 and a["value"] == "-180 \u00b0C"                          # off by default, the card still shows the value
    e = alerts.Engine()
    assert run(ship(_3_2_8_3_4_1=7.0), engine=e)["gload"]["level"] == 1
    a = run(ship(_3_2_8_3_4_1=2.0), engine=e)["gload"]
    assert a["level"] == 0 and a["sub"] == "Peak 7.0 G"
    run(actor(), engine=e)
    assert run(ship(), engine=e)["gload"]["sub"] == "Peak 0.0 G"                    # boarding again
    assert run(actor())["link"]["show"] is False
    for f, want in (({"9.5.7.1": 30}, 0), ({"9.5.7.1": 300}, 1), ({"9.5.7.2": 8.0}, 1), ({"9.5.8.1": 5.0}, 1), ({"9.5.8.1": 30.0}, 0)):
        assert run(f)["link"]["level"] == want, f


def test_quantum_and_contract():
    e = alerts.Engine()
    a = run(ship(_3_2_13_1=4, _3_2_13_2=0.5), engine=e, now=10)["quantum"]
    assert a["frac"] == 0.5 and a["show"] and a["level"] == 0
    b = run(ship(_3_2_13_1=5), engine=e, now=11)["quantum"]
    assert b["level"] == 1 and b["text"] == "ARRIVED" and b["seq"] == a["seq"] + 1 and b["show"]
    assert run(ship(_3_2_13_1=2), engine=e, now=16)["quantum"]["seq"] == b["seq"]
    c = run(ship(_3_2_13_1=2), engine=e, now=18)["quantum"]
    assert c["level"] == 0 and not c["show"]
    a = run(actor(), contract={"title": "Cargo", "objective": "Deliver", "done": 2, "total": 6})["contract"]
    assert a["value"] == "2 / 6" and a["sub"] == "Deliver" and a["level"] == 0 and a["show"]


def test_zones_money_and_playtime():
    e = alerts.Engine()
    safe = actor(_6_2_6_3=True, _6_2_4=1000)
    z = {"zone": {"monitored": True}}
    first = run(safe, engine=e, now=0, game=z)
    assert first["zones"]["level"] == 0 and first["money"]["level"] == 0 and first["money"]["show"]                             # always: the balance
    got = run(actor(_6_2_6_1="x", _6_2_4=13500), engine=e, now=1, game=z)
    assert got["zones"]["text"] == "LEFT ARMISTICE" and got["zones"]["level"] == 1 and got["money"]["value"] == "+12,500"
    again = run(actor(_6_2_6_1="x", _6_2_4=13500), engine=e, now=2, game=z)
    assert again["money"]["seq"] == got["money"]["seq"]                              # the same reading is no new event
    got = run(actor(_6_2_6_1="x", _6_2_4=13400), engine=e, now=10, game={"zone": {"monitored": False}})
    assert got["zones"]["text"] == "UNMONITORED SPACE" and got["money"]["level"] == 0      # expired, and 100 is under the minimum
    assert run(actor(_6_2_8=2, _6_2_6_1="x"), engine=e, now=20)["zones"]["text"] == "CRIMESTAT 2"
    e = alerts.Engine()
    assert run(actor(), engine=e, now=0)["playtime"]["value"] == "0:00"
    assert run(actor(), engine=e, now=3599)["playtime"]["level"] == 0
    a = run(actor(), engine=e, now=3601)["playtime"]
    assert a["level"] == 1 and a["value"] == "1:00" and a["seq"] == 1
    assert run(actor(), engine=e, now=3700)["playtime"]["level"] == 0
    run(actor(), engine=e, now=3800, connected=False)
    assert run(actor(), engine=e, now=3900)["playtime"]["value"] == "0:00"
    quiet = run(actor(_6_2_4=99999), {}, engine=e, now=4000)
    assert quiet["money"]["level"] == 0 and quiet["zones"]["level"] == 0


def test_an_older_frame_does_not_replay_an_event():
    e = alerts.Engine()
    run(actor(_6_2_4=1000), engine=e, seq=5)
    a = run(actor(_6_2_4=5000), engine=e, seq=6)["money"]["seq"]
    assert run(actor(_6_2_4=1000), engine=e, seq=5)["money"]["seq"] == a
    assert run(actor(_6_2_4=5000), engine=e, seq=7)["money"]["seq"] == a


def test_settings_cleaning():
    for bad in (None, 1, [], {"alerts": 1}, {"alerts": {"fuel": "x"}}):
        c = alerts.settings_for(bad, "fuel")
        assert c == {"power": True, "on": True, "hud": False, "overlay": False, "always": False, "opacity": 100, "sound": "soft", "warn": 25, "critical": 10, "ships": {}}, bad
    c = alerts.settings_for({"alerts": {"fuel": {"on": "no", "warn": 500, "critical": float("nan"), "opacity": 1, "sound": "loud", "junk": 1}}}, "fuel")
    assert c == {"power": True, "on": True, "hud": False, "overlay": False, "always": False, "opacity": 25, "sound": "soft", "warn": 100, "critical": 10, "ships": {}}
    assert alerts.clean("fuel", {"warn": 5, "critical": 50})["critical"] == 5
    assert alerts.clean("oxygen", {"ships": {"A": {"warn": 1}}})["ships"] == {}
    assert alerts.settings_for({"altitude": {"warn": 300, "hud": True}}, "altitude")["warn"] == 300
    assert alerts.settings_for({"alerts": {"altitude": {"warn": 300}}}, "altitude")["warn"] == 150


def test_per_ship_values():
    s = {"alerts": {"fuel": {"ships": {"AEGS_Gladius": {"warn": 90}, "bad key!": {"warn": 1}, "X": "y"}}},
         "altitude": {"ships": {"AEGS_Gladius": {"warn": 400}}}}
    assert list(alerts.settings_for(s, "fuel")["ships"]) == ["AEGS_Gladius"]
    assert alerts.settings_for(s, "fuel")["warn"] == 25 and alerts.settings_for(s, "fuel", "AEGS_Gladius")["warn"] == 90
    assert run(ship(), s)["fuel"]["level"] == 1
    assert run(dict(ship(), **{"3.2.2": "ANVL_Arrow"}), s)["fuel"]["level"] == 0
    assert alerts.settings_for(s, "altitude", "AEGS_Gladius")["warn"] == 400


def test_a_device_on_the_network_is_restricted():
    store = Settings(tempfile.mkdtemp())
    store.update({"alerts": {"fuel": {"overlay": True, "opacity": 60}, "gload": {"on": True}}})
    state = State()
    state.update({"3.2.2": "AEGS_Gladius_1234567890", "3.2.8.3.2": 0.05})
    state.set_status(True, "connected")
    alerts.ENGINE = alerts.Engine()
    srv = web.make_server("127.0.0.1", 0, state, store, hooks={"pairing": paired.everyone()})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_address[1]
    real = web.is_loopback

    def post(body):
        urllib.request.urlopen(urllib.request.Request(base + "/api/settings", data=json.dumps(body).encode()), timeout=3).read()
        return store.get()

    def get(path):
        return json.loads(urllib.request.urlopen(base + path, timeout=3).read())
    try:
        assert get("/api/state")["alerts"]["fuel"]["level"] == 2
        web.is_loopback = lambda host: False
        got = post({"alerts": {"fuel": {"hud": True, "overlay": False, "opacity": 25, "warn": 40, "sound": "low"}, "threat": {"hud": False}, "nope": {}}})
        f = got["alerts"]["fuel"]
        assert (f["hud"], f["overlay"], f["opacity"], f["warn"], f["sound"]) == (True, False, 25, 40, "low")                     # a tablet may set these (owner, 2026-12-23)
        assert got["alerts"]["threat"]["hud"] is False and got["alerts"]["gload"] == {"on": True} and "nope" not in got["alerts"]
        got = post({"alerts": None, "altitude": None})
        assert got["alerts"]["fuel"]["warn"] == 40
        got = post({"alerts": {"altitude": {"overlay": True, "warn": 200}}})
        assert got["altitude"]["warn"] == 200 and got["altitude"]["overlay"] is True and "altitude" not in got["alerts"]
        web.is_loopback = real
        got = post({"alerts": {"fuel": {"overlay": False, "ships": {"AEGS_Gladius": {"warn": 50}}}}})
        assert got["alerts"]["fuel"]["overlay"] is False and got["alerts"]["fuel"]["warn"] == 40
        assert post({"alerts": {"fuel": {"ships": {}}}})["alerts"]["fuel"]["ships"] == {}
        a = get("/api/alerts")
        assert a["ship"] == "AEGS_Gladius" and [d["id"] for d in a["defs"]] == IDS and a["settings"]["fuel"]["sound"] == "low"
        post({"alerts": {"fuel": {"on": False}}})
        assert get("/api/state")["alerts"]["fuel"]["level"] == 0                     # a settings change shows without a new frame
    finally:
        web.is_loopback = real
        srv.shutdown()
        srv.server_close()


def test_the_mock_alert_scene_raises_alerts():
    fields = wire.flatten(mock.frame(5.0, "alerts"))
    got = run(fields)
    for ident in ("fuel", "shields", "countermeasures", "threat", "hit", "oxygen"):
        assert got[ident]["level"] > 0, ident


def test_the_rrr_reminder_is_an_alert_like_the_others():
    e = alerts.Engine()
    f = {"3.2.1": 1, "3.2.8.1.1": True, "6.2.6.3": True, "6.2.6.1.2": "Area18", "6.1.1.1": 1}
    assert run(f, engine=e, now=0)["rrr"]["level"] == 0                                     # just landed: wait 5 s
    a = run(f, engine=e, now=6)["rrr"]
    assert a["level"] == 1 and a["show"] and a["word"].startswith("REPAIR") and a["cfg"]["hud"] and a["cfg"]["sound"] == "chirp"
    assert run(f, engine=e, now=30)["rrr"]["level"] == 0                                    # once per landing


def test_silencing_quiets_the_current_alarm_only():
    e = alerts.Engine()
    low = ship(_3_2_8_3_2=0.05)
    a = run(low, engine=e, now=0)["fuel"]
    assert a["level"] == 2 and a["muted"] is False
    e.silence()
    assert run(low, engine=e, now=1)["fuel"]["muted"] is True
    assert run(ship(_3_2_8_3_2=0.9), engine=e, now=2)["fuel"]["muted"] is False             # over: the next one sounds again
    assert run(low, engine=e, now=3)["fuel"]["muted"] is False


def test_a_silenced_pull_up_stays_quiet_until_the_warning_is_over():
    e = alerts.Engine()
    altitude._ARM = altitude.Arming()
    clock = iter(range(0, 100, 5))                                                          # past altitude.STEADY_SECONDS each step
    step = lambda radar: e.evaluate({"connected": True, "fields": ship(_3_2_8_3_7=radar)}, ALL_ON, LABELS, now=next(clock))["altitude"]      # noqa: E731
    step(900.0)                                                                             # climbed out: armed
    assert step(20.0)["level"] == 2
    e.silence()
    a = step(100.0)
    assert a["level"] == 1 and a["muted"] is True                                           # hovering up to LOW ALTITUDE keeps it quiet
    assert step(20.0)["muted"] is True
    assert step(900.0)["muted"] is False and step(20.0)["muted"] is False


def test_the_engine_steadies_the_altitude_warning_and_ends_it_when_there_is_nothing_to_warn_about():
    def warned():
        e = alerts.Engine()
        altitude._ARM = altitude.Arming()
        def at(now, radar, settings=ALL_ON, connected=True, **more):
            return e.evaluate({"connected": connected, "fields": ship(_3_2_8_3_7=radar, **more)}, settings, LABELS, now=now)["altitude"]["level"]
        at(0, 900.0)
        assert at(1, 20.0) == 2
        return e, at
    e, at = warned()
    assert at(1.5, 1580.0) == 2 and at(2.0, 20.0) == 2 and at(6.0, 1580.0) == 0
    off = {"altitude": dict(altitude.DEFAULTS, on=False)}
    for gone in ({"_3_2_8_1_1": True}, {"_3_2_8_1_2": "deployed"}, {"_3_2_13_1": "traveling"}, {"settings": off}, {"connected": False}):
        e, at = warned()
        assert at(1.5, 20.0, **gone) == 0, gone
    e, at = warned()
    at(1.5, 20.0, connected=False)
    assert at(2.0, 1580.0) == 0                                                             # nothing held over a reconnect


GUN = {"cls": "behr_rifle", "name": "P4-AR", "fire": ["Rapid", "Single"], "rpm": 810, "mag": 40, "spare": 5}
KIT = {"known": True, "hand": None, "weapons": [GUN], "medpens": 4, "oxypens": 1, "grenades": 2}


def game(**fps):
    return {"fps": fps}


def test_damage():
    e = alerts.Engine()
    hp = lambda v, now: run(actor(_6_1_1_1=v), engine=e, now=now)["damage"]               # noqa: E731
    assert hp(100.0, 0)["level"] == 0 and hp(93.0, 1)["level"] == 0                       # 7 is under the 8
    a = hp(92.0, 2)
    assert a["level"] == 1 and a["show"] and a["word"] == "TAKING DAMAGE" and a["text"] == "TAKING DAMAGE - health 92%" and a["value"] == "92%"
    assert hp(92.0, 2)["seq"] == a["seq"] and hp(92.0, 7.9)["level"] == 1                 # the same frame twice; holds 6 s
    b = hp(92.0, 8.1)
    assert b["level"] == 0 and not b["show"]
    assert hp(91.0, 9)["level"] == 0
    assert hp(75.0, 10)["level"] == 2                                                     # twice the drop
    assert hp(74.0, 15)["level"] == 2 and hp(74.0, 20.5)["level"] == 2                    # a further fall holds it longer
    assert hp(74.0, 21.5)["level"] == 0
    e = alerts.Engine()
    hp(40.0, 0)
    assert hp(30.0, 1)["level"] == 2                                                      # under the critical health
    assert run({"6.1.1.2": 100.0, "6.2.1": 1}, engine=e, now=2)["damage"]["level"] == 0     # no health sent (death): over
    assert hp(100.0, 3)["level"] == 0
    e = alerts.Engine()
    for t in range(8):                                                                    # slow loss never adds up to 8 in 5 s
        assert hp(100.0 - t, t)["level"] == 0


def test_injuries():
    e = alerts.Engine()
    two = [{"part": "Right leg", "severity": "Minor", "tier": 3, "t": 5}, {"part": "Left arm", "severity": "Severe", "tier": 1, "t": 1}]
    a = run(actor(), engine=e, game=game(injuries=two))["injury"]
    assert a["level"] == 1 and a["show"] and a["word"] == "INJURED" and a["text"] == "INJURED: Left arm T1 +1"
    assert a["stats"] == [["Left arm", "Tier 1", True], ["Right leg", "Tier 3", False]]
    assert run(actor(), engine=e, game=game(injuries=two))["injury"]["seq"] == a["seq"]
    for g in (game(injuries=[]), game(), {}):
        b = run(actor(), engine=e, game=g)["injury"]
        assert b["level"] == 0 and not b["show"] and "stats" not in b
    assert run(actor(), connected=False, game=game(injuries=two))["injury"]["level"] == 0


def test_kit_card():
    a = run(actor(), game=game(kit=KIT))["kit"]
    assert a["level"] == 0 and a["show"] and a["value"] == "P4-AR"
    assert a["stats"][0] == ["P4-AR", "5 mags", False] and ["Med pens", "4", False] in a["stats"] and len(a["stats"]) <= 8
    three = dict(KIT, weapons=[GUN, dict(GUN, name="B"), dict(GUN, name="C", spare=1)], hand=dict(GUN, name="C"))
    a = run(actor(), game=game(kit=three))["kit"]
    assert len(a["stats"]) == 8 and a["value"] == "C" and a["stats"][2] == ["C", "1 mag", True]
    bare = run(actor(), game=game(kit={"known": True}))["kit"]
    assert bare["value"] == "--" and bare["show"]
    assert not run(ship(), game=game(kit=KIT))["kit"]["show"]
    for g in (game(kit={"known": False}), game(), {}):
        assert not run(actor(), game=g)["kit"]["show"]


def test_kit_check():
    inside, outside = actor(_6_2_6_3=True), actor(_6_2_6_1="x")
    short = game(kit=dict(KIT, medpens=1, weapons=[dict(GUN, spare=2)]))
    e = alerts.Engine()
    assert run(inside, engine=e, now=0, game=short)["kitcheck"]["level"] == 0
    a = run(outside, engine=e, now=1, game=short)["kitcheck"]
    assert a["level"] == 1 and a["show"] and a["word"] == "CHECK YOUR KIT" and a["text"] == "CHECK YOUR KIT: 1 med pen, 2 magazines"
    b = run(outside, engine=e, now=15, game=short)["kitcheck"]
    assert b["level"] == 1 and b["seq"] == a["seq"]
    assert run(outside, engine=e, now=16.5, game=short)["kitcheck"]["level"] == 0
    for g in (game(kit=KIT), game(kit=dict(short["fps"]["kit"], known=False)), {}):
        e = alerts.Engine()
        run(inside, engine=e, now=0, game=g)
        got = run(outside, engine=e, now=1, game=g)["kitcheck"]
        assert got["level"] == 0 and not got["show"]
    e = alerts.Engine()
    run(inside, engine=e, now=0, game=short)
    run(outside, engine=e, now=1, game=short)
    assert run(inside, engine=e, now=2, game=short)["kitcheck"]["level"] == 0             # back inside: over


def test_trespass():
    e = alerts.Engine()
    area = game(area={"state": "private", "text": "Private Property - x", "seq": 1, "t": 1})
    a = run(actor(), engine=e, now=100, game=area)["trespass"]
    assert a["level"] == 1 and a["show"] and a["text"] == "PRIVATE PROPERTY"
    assert run(actor(), engine=e, game=game(area={"state": "restricted"}))["trespass"]["text"] == "RESTRICTED AREA"
    for g in (game(area={"state": ""}), game(), {}):
        got = run(actor(), engine=e, game=g)["trespass"]
        assert got["level"] == 0 and not got["show"]
    crime = game(crime={"text": "Crime Committed: Trespassing", "seq": 1, "t": 199})
    e = alerts.Engine()
    a = run(actor(), engine=e, now=200, game=crime)["trespass"]
    assert a["level"] == 1 and a["text"] == "Crime Committed: Trespassing"
    assert run(actor(), engine=e, now=205, game=crime)["trespass"]["seq"] == a["seq"]
    assert run(actor(), engine=e, now=207, game=crime)["trespass"]["level"] == 0
    b = run(actor(), engine=e, now=300, game=game(crime={"text": "Crime Committed: Murder", "seq": 2, "t": 300}))["trespass"]
    assert b["level"] == 1 and b["seq"] == a["seq"] + 1
    assert run(actor(), now=5000, game=crime)["trespass"]["level"] == 0                   # an old line is no news


def at(*names):
    """An actor whose location chain is Stanton, then `names`."""
    f = actor()
    for i, n in enumerate(("Stanton",) + names):
        f["6.2.6.1[%d].2" % i] = n
    return f


def industry(haul=(), orders=(), seq=0, where=""):
    return {"industry": {"haul": list(haul), "refinery": {"orders": list(orders), "completed_seq": seq,
                                                          "completed": {"count": 1, "place": where, "t": 1}}}}


def test_hauling_drop_off():
    match = alerts.at_destination
    assert match("Port Tressler", "Port Tressler above microTech") and match("New Babbage", "Shubin depot at New Babbage")
    assert not match("microTech", "Port Tressler above microTech") and not match("Hurston", "Hurston")
    assert not match("Stanton", "Stanton Gateway") and not match("HUR-L1", "HUR-L10 Depot")
    drop = {"dest": "Port Tressler above microTech", "left": 11, "items": [{"what": "Pressurized Ice", "done": 0, "total": 11}]}
    g, there = industry([drop]), at("microTech", "Port Tressler")
    e = alerts.Engine()
    assert run(at("microTech"), engine=e, now=0, game=g)["haul"]["level"] == 0
    a = run(there, engine=e, now=1, game=g)["haul"]
    assert a["level"] == 1 and a["show"] and a["text"] == "DELIVER HERE: 11 SCU Pressurized Ice"
    assert a["stats"] == [["Pressurized Ice", "0/11 SCU", False]]
    assert run(there, engine=e, now=20, game=g)["haul"]["seq"] == a["seq"]
    assert run(there, engine=e, now=22, game=g)["haul"]["level"] == 0                     # 20 s
    assert run(at("microTech"), engine=e, now=30, game=g)["haul"]["level"] == 0
    assert run(there, engine=e, now=60, game=g)["haul"]["level"] == 0                     # a short gap: the same visit
    assert run(there, engine=e, now=400, game=g)["haul"]["seq"] == a["seq"] + 1           # back after a while: again
    assert run(there, engine=e, now=401, game=industry())["haul"]["level"] == 0           # delivered
    for game_ in ({}, {"industry": None}, industry([dict(drop, left=0)])):
        assert run(there, game=game_)["haul"]["level"] == 0


def test_refinery_ready():
    e = alerts.Engine()
    assert run(actor(), engine=e, now=0, game=industry(seq=2, where="CRU-L1"))["refinery"]["level"] == 0      # already so at the start
    a = run(actor(), engine=e, now=1, game=industry(seq=3, where="CRU-L1"))["refinery"]
    assert a["level"] == 1 and a["text"] == "REFINERY READY: CRU-L1"
    assert run(actor(), engine=e, now=22, game=industry(seq=3, where="CRU-L1"))["refinery"]["level"] == 0
    old = {"id": 1, "name": "Old", "place": "", "due": 50, "done": True}
    new = {"id": 2, "name": "Quantanium", "place": "", "due": 200, "done": False}
    e = alerts.Engine()
    assert run(actor(), engine=e, now=100, game=industry(orders=[old, new]))["refinery"]["level"] == 0
    a = run(actor(), engine=e, now=201, game=industry(orders=[old, dict(new, done=True)]))["refinery"]
    assert a["level"] == 1 and a["text"] == "REFINERY READY: Quantanium"
    assert run(actor(), engine=e, now=230, game=industry(orders=[old, dict(new, done=True)]))["refinery"]["level"] == 0
    e = alerts.Engine()                                                                   # done by the game's notice before its timer
    run(actor(), engine=e, now=0, game=industry(orders=[new]))
    run(actor(), engine=e, now=1, game=industry(orders=[dict(new, done=True)], seq=1, where="CRU-L1"))
    assert run(actor(), engine=e, now=201, game=industry(orders=[dict(new, done=True)], seq=1))["refinery"]["level"] == 0


def test_armor_and_weather():
    suit = game(armor={"weight": "Medium", "reduction": 0.3, "tmin": -70, "tmax": 100})
    hot = run(actor(_6_3_1=101.0), game=suit)["armor"]
    assert hot["level"] == 1 and hot["text"] == "TOO HOT FOR ARMOR" and hot["value"] == "Medium" and hot["show"]
    assert hot["stats"][0] == ["Protection", "30%", False] and hot["stats"][1][1] == "-70 to 100 \u00b0C"
    assert run(actor(_6_3_1=-90.0), game=suit)["armor"]["text"] == "TOO COLD FOR ARMOR"
    ok = run(actor(_6_3_1=100.0), game=suit)["armor"]
    assert ok["level"] == 0 and ok["show"]
    wide = dict(ALL_ON["alerts"], armor={"margin": 20})
    assert run(actor(_6_3_1=110.0), {"alerts": wide}, game=suit)["armor"]["level"] == 0
    aboard = run(ship(_6_3_1=500.0, _6_1_1_1=1.0), game=suit)["armor"]
    assert aboard["level"] == 0 and not aboard["show"]
    open_ = run(actor(_6_3_1=500.0), game=game(armor={"weight": "", "reduction": 0.1, "tmin": None, "tmax": None}))["armor"]
    assert open_["level"] == 0 and open_["value"] == "--"
    assert not run(actor(), game=game(armor=None))["armor"]["show"] and not run(actor())["armor"]["show"]


def test_combat_contract():
    ct = {"revision": 1, "title": "Bounty", "objective": "Eliminate the hostiles", "done": 1, "total": 3}
    a = run(actor(), contract=ct)["combat"]
    assert a["level"] == 1 and a["show"] and a["word"] == "OBJECTIVE" and a["value"] == "1 / 3"
    assert a["text"] == a["sub"] == "Eliminate the hostiles"
    assert run(actor(), contract=dict(ct, objective="Neutralize Hostiles", total=0))["combat"]["value"] == "--"
    for fields, c in ((actor(), dict(ct, objective="Deliver the box")), (ship(), ct), (actor(), {})):
        got = run(fields, contract=c)["combat"]
        assert got["level"] == 0 and not got["show"]


def test_the_new_alerts_can_be_switched_off():
    e = alerts.Engine()
    off = {"alerts": {i: {"on": False} for i in IDS}}
    g = game(injuries=[{"part": "Head", "tier": 1}], area={"state": "private"})
    run(actor(), off, engine=e, now=0, game=g)
    got = run(actor(_6_1_1_1=50.0), off, engine=e, now=1, game=g)
    assert all(got[i]["level"] == 0 for i in IDS[-11:])
    assert not got["damage"]["show"] and not got["trespass"]["show"]


def test_a_further_injury_sounds_again_and_the_temperature_does_not_chatter():
    e = alerts.Engine()
    hurt = lambda *parts: {"fps": {"injuries": [{"part": p, "tier": 2, "t": 1} for p in parts]}}       # noqa: E731
    first = run(actor(), engine=e, game=hurt("Left arm"))["injury"]["seq"]
    assert run(actor(), engine=e, game=hurt("Left arm"))["injury"]["seq"] == first
    assert run(actor(), engine=e, game=hurt("Left arm", "Torso"))["injury"]["seq"] == first + 1
    armor = {"fps": {"armor": {"weight": "Medium", "reduction": 0.3, "tmin": -70, "tmax": 100}}}
    at = lambda t: run(actor(_6_3_1=t), engine=e, game=armor)["armor"]["level"]             # noqa: E731
    assert [at(t) for t in (99, 101, 99.5, 101, 97)] == [0, 1, 1, 1, 0]


STANDARD = {"weapons": [{"cls": "x", "name": "P4-AR", "mags": 5}], "medpens": 4, "oxypens": 1, "grenades": 2, "t": 1}
MISSING = [{"what": "Med pens", "have": 1, "want": 4}, {"what": "P4-AR magazines", "have": 3, "want": 5}]


def loadout(missing, **more):
    return game(kit=KIT, standard=STANDARD, missing=missing, **more)


def test_the_saved_loadout_decides_the_kit_check():
    inside, outside = actor(_6_2_6_3=True), actor(_6_2_6_1="x")
    e = alerts.Engine()
    run(inside, engine=e, now=0, game=loadout(MISSING))
    a = run(outside, engine=e, now=1, game=loadout(MISSING))["kitcheck"]
    assert a["level"] == 1 and a["word"] == "CHECK YOUR KIT" and a["text"] == "MISSING: 3 Med pens, P4-AR magazines x2"
    assert a["stats"] == [["Med pens", "1/4", True], ["P4-AR magazines", "3/5", True]]
    assert run(outside, engine=e, now=16.5, game=loadout(MISSING))["kitcheck"]["level"] == 0
    many = MISSING + [{"what": "F55", "have": 0, "want": 1}, {"what": "Grenades", "have": 1, "want": 2}]
    e = alerts.Engine()
    run(inside, engine=e, now=0, game=loadout(many))
    assert run(outside, engine=e, now=1, game=loadout(many))["kitcheck"]["text"] == "MISSING: 3 Med pens, P4-AR magazines x2, F55 +1"
    # complete, or the kit not known: quiet, even under the old thresholds
    low = dict(KIT, medpens=0)
    for g in (game(kit=low, standard=STANDARD, missing=[]), game(kit=low, standard=STANDARD)):
        e = alerts.Engine()
        run(inside, engine=e, now=0, game=g)
        assert run(outside, engine=e, now=1, game=g)["kitcheck"]["level"] == 0


def test_the_kit_card_against_the_saved_loadout():
    a = run(actor(), game=loadout(MISSING))["kit"]
    assert a["value"] == "P4-AR" and a["stats"][:2] == [["Med pens", "1/4", True], ["P4-AR magazines", "3/5", True]] and len(a["stats"]) <= 8
    assert not any(r[2] for r in a["stats"][2:])
    b = run(actor(), game=loadout([]))["kit"]
    assert b["value"] == "READY" and not any(r[2] for r in b["stats"])
    assert run(actor(), game=game(kit=KIT))["kit"]["value"] == "P4-AR"


def test_kit_check_after_a_respawn():
    inside = actor(_6_2_6_3=True)
    e = alerts.Engine()
    at = lambda now, g: run(inside, engine=e, now=now, game=g)["kitcheck"]                  # noqa: E731
    assert at(0, loadout(MISSING, spawn_seq=1))["level"] == 0 and at(10, loadout(MISSING, spawn_seq=1))["level"] == 0   # history
    assert at(20, game(kit={"known": False}, standard=STANDARD, spawn_seq=2))["level"] == 0                             # not there yet
    assert at(22, loadout(MISSING, spawn_seq=2))["level"] == 0                                                          # settling
    a = at(25.5, loadout(MISSING, spawn_seq=2))
    assert a["level"] == 1 and a["sub"] == "After respawn" and a["text"].startswith("MISSING: ")
    assert at(41, loadout(MISSING, spawn_seq=2))["level"] == 0
    at(50, loadout([], spawn_seq=3))
    assert at(54, loadout([], spawn_seq=3))["level"] == 0 and at(60, loadout(MISSING, spawn_seq=3))["level"] == 0      # it came complete


def hurt(engine, now, health, events=(), **more):
    f = actor(_6_1_1_1=health) if health else {"6.1.1.2": 100.0, "6.2.1": 1}
    f.update({"6.2.6.1[0].2": "Stanton", "6.2.6.1[1].2": "Lorville"})
    f.update(more)
    return run(f, engine=engine, now=now, events=list(events))["recap"]


def test_death_recap():
    e = alerts.Engine()
    assert hurt(e, 0, 100.0)["level"] == 0
    hurt(e, 1, 90.0)                                   # an earlier run: more than 5 s before the next
    hurt(e, 10, 70.0)
    hurt(e, 11, 25.0)
    hurt(e, 12, 25.0)
    assert hurt(e, 11.5, 15.0)["level"] == 0
    a = hurt(e, 12.3, 0)
    assert a["level"] == 1 and a["show"] and a["word"] == "DEATH RECAP" and a["value"] == "2.3 s" and a["sub"] == "Lorville"
    assert a["text"] == "DOWN IN 2.3 s - 4 hits"
    assert [r[1] for r in a["stats"]] == ["2.3 s", "Lorville", "4", "45%", "--", "1"]
    assert hurt(e, 12.3, 0)["seq"] == a["seq"] and hurt(e, 100, 0)["level"] == 1
    hurt(e, 110, 100.0)                                # back
    assert hurt(e, 169, 100.0)["level"] == 1
    assert hurt(e, 171, 100.0)["level"] == 0
    hurt(e, 200, 50.0)                                 # the next life: alive time and the death count
    b = hurt(e, 201, 0, [{"t": 5.0, "type": 2}])
    assert b["level"] == 1 and b["stats"][4][1] == "1:31" and b["stats"][5][1] == "2"
    assert hurt(e, 380, 0, [{"t": 5.0, "type": 2}])["level"] == 1
    assert hurt(e, 382, 0, [{"t": 5.0, "type": 2}])["level"] == 0                         # three minutes at most


def test_death_recap_on_events_and_not_without_a_death():
    e = alerts.Engine()
    hurt(e, 0, 100.0, [{"t": 1.0, "type": 2}])                                             # an old event is history
    assert hurt(e, 1, 100.0, [{"t": 1.0, "type": 2}])["level"] == 0
    hurt(e, 2, 40.0)
    a = hurt(e, 3, 40.0, [{"t": 3.0, "type": 6}])
    assert a["level"] == 1 and a["text"] == "DOWN IN 1.0 s - 1 hit" and a["stats"][5][1] == "0"       # downed is no death yet
    b = hurt(e, 4, 0, [{"t": 3.0, "type": 6}, {"t": 4.0, "type": 2}])
    assert b["seq"] == a["seq"] and b["stats"][5][1] == "1"
    c = hurt(e, 5, 100.0, [{"t": 5.0, "type": 5}])
    assert c["level"] == 1 and hurt(e, 66, 100.0)["level"] == 0
    # the gauge lost altogether: a menu (no recap), or a death whose event comes a moment later
    gone = lambda now, events=(): run({"6.2.1": 1}, engine=e, now=now, events=list(events))["recap"]     # noqa: E731
    hurt(e, 100, 60.0)
    assert gone(101)["level"] == 0 and gone(110)["level"] == 0
    assert hurt(e, 111, 100.0)["level"] == 0
    hurt(e, 112, 60.0)
    assert gone(113)["level"] == 0
    assert gone(114, [{"t": 114.0, "type": 2}])["level"] == 1
    e = alerts.Engine()
    hurt(e, 0, 50.0)
    assert run(actor(), engine=e, now=1, connected=False)["recap"]["level"] == 0
    assert hurt(e, 2, 0)["level"] == 0


def test_drug_level():
    for level in (None, 0, 1):
        got = run(actor() if level is None else actor(_6_1_10=level))["drugs"]
        assert got["level"] == 0 and got["text"] == "" and got["show"] is (level == 1)
    e = alerts.Engine()
    a = run(actor(_6_1_10=2), engine=e)["drugs"]
    assert a["level"] == 1 and a["text"] == "DRUG LEVEL HIGH - next pen may overdose" and a["value"] == "2 / 3"
    b = run(actor(_6_1_10=3), engine=e)["drugs"]
    assert b["level"] == 2 and b["text"] == "OVERDOSE" and b["seq"] == a["seq"] + 1
    c = run(actor(), engine=e)["drugs"]
    assert c["level"] == 0 and not c["show"]


FACES = {"3.2.10.2[%d]" % i: v for i, v in enumerate((0.9, 0.8, 0.8, 0.7))}


def combat(seated=True, faces=None, **more):
    """A powered ship in SCM, outside armistice."""
    f = ship(_3_2_10_1=0.9, _3_2_9_3=True, _3_2_9_8=True, _3_2_11=1.0, _3_2_12_1=2, _3_2_12_2=True, _6_1_1_1=100.0, _6_1_1_2=100.0, _6_2_6_2_2="x")
    f.update(FACES)
    f.update({"3.2.10.2[%d]" % i: v for i, v in (faces or {}).items()})
    f.update({"4.5[0].1": 1, "4.5[0].2": 20, "4.5[1].1": 2, "4.5[1].2": 8})
    f.update({k.lstrip("_").replace("_", "."): v for k, v in more.items()})
    if not seated:
        f = {k: v for k, v in f.items() if k.startswith("6.")}
    return f


class Flight:
    def __init__(self):
        self.e, self.fight = alerts.Engine(), {"kills": 0, "pvp_kills": 0, "disabled": 0, "losses": 0}

    def at(self, now, fields=None, **last):
        if last:
            kind = last["kind"]
            self.fight = dict(self.fight, last=dict({"seq": self.fight.get("last", {}).get("seq", 0) + 1, "t": now, "ship": "Gladius",
                                                     "npc": True, "by": "", "reason": "Combat"}, **last))
            key = {"kill": "kills", "disabled": "disabled", "loss": "losses"}[kind]
            self.fight[key] += 1
        return run(combat() if fields is None else fields, engine=self.e, now=now, game={"fight": dict(self.fight)})

    def fighting(self, now, fields=None, **last):
        return self.at(now, fields, **last)["debrief"].get("line", {}).get("fighting", False)


def test_what_starts_and_ends_a_ship_fight():
    for sign in ({"_3_2_7_9": 3}, {"_3_2_7_10": 5}, {"_3_2_11": 0.97}, {"faces": {1: 0.7}}):
        g = Flight()
        assert not g.fighting(0)
        assert g.fighting(1, combat(**sign)), sign
        quiet = combat(**{k: v for k, v in sign.items() if not k.startswith("_3_2_7")})
        assert g.fighting(30, quiet) and not g.fighting(31.5, quiet), sign
    g = Flight()
    g.at(0)
    assert g.fighting(1, kind="kill")                                   # a new game.fight event is a sign too
    g = Flight()                                                        # less than 2 points is not
    g.at(0)
    assert not g.fighting(1, combat(_3_2_11=0.99, faces={1: 0.79}, _3_2_7_9=2))
    g = Flight()                                                        # a slow fall adds up
    g.at(0)
    assert not g.fighting(1, combat(_3_2_11=0.99)) and g.fighting(2, combat(_3_2_11=0.98))


def test_nothing_but_damage_starts_a_ship_fight():
    down = {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.0}
    for off in ({"_3_2_9_8": False}, {"_3_2_12_1": 1}, {"_3_2_12_2": False}, {"_3_2_13_1": 3}, {"_3_2_13_1": 4}):
        g = Flight()
        g.at(0)
        assert not g.fighting(1, combat(faces=down, **off)), off
        assert not g.fighting(2, combat(faces={0: 0.1, 1: 0.1, 2: 0.1, 3: 0.1}))       # back on and charging
        assert not g.fighting(3)
    g = Flight()
    g.at(0)
    assert not g.fighting(1, combat(seated=False))                                        # leaving the seat
    low = combat(faces={0: 0.2}, _3_2_11=0.5)
    assert not g.fighting(2, low)                                                         # and getting into a damaged ship
    assert not g.fighting(3, combat(_3_2_2="ANVL_Arrow_2", faces={0: 0.1}, _3_2_11=0.3))  # changing ship
    g = Flight()
    g.at(0)
    assert not g.fighting(1, combat(seated=False, _3_2_7_10=5), kind="kill")              # not in a ship
    g = Flight()
    g.at(0)
    assert g.fighting(1, combat(_3_2_7_9=3)) and not g.fighting(2, combat(_3_2_2="ANVL_Arrow_2"))


def test_target_down_and_ship_lost():
    g = Flight()
    assert g.at(0)["target"]["level"] == 0
    a = g.at(1, kind="kill")["target"]
    assert (a["level"], a["word"], a["text"], a["value"], a["sub"], a["show"]) == (1, "TARGET DOWN", "TARGET DOWN: Gladius (1)", "Gladius", "NPC", True)
    assert g.at(8.5)["target"]["level"] == 1 and g.at(9.5)["target"]["level"] == 0
    b = g.at(10, kind="disabled", npc=False)["target"]
    assert (b["word"], b["sub"], b["seq"]) == ("TARGET DISABLED", "PLAYER", a["seq"] + 1)
    c = g.at(11, combat(seated=False), kind="loss", by="Someone")["target"]
    assert (c["level"], c["word"], c["text"], c["seq"]) == (2, "SHIP LOST", "SHIP LOST to Someone", b["seq"] + 1)
    assert g.at(25)["target"]["level"] == 2 and g.at(26.5)["target"]["level"] == 0
    assert g.at(30, kind="loss", reason="Collision")["target"]["text"] == "SHIP LOST: Collision"
    old = Flight()                                                      # what is there at the first look is history
    old.at(0, kind="kill")
    old.e = alerts.Engine()
    assert old.at(1)["target"]["level"] == 0


def test_moving_shield_strength_between_faces_is_no_fight():
    g = Flight()
    g.at(0)
    faces = lambda a, b: combat(faces={0: a, 1: b})                                # noqa: E731
    g = Flight()
    g.at(1, faces(0.5, 0.5))
    moved = g.at(2, faces(0.8, 0.2))
    assert not moved["debrief"]["line"]["fighting"]
    hit = g.at(3, faces(0.6, 0.2))
    assert hit["debrief"]["line"]["fighting"]


def test_fight_debrief():
    g = Flight()
    g.at(0)
    for now, fields, last in ((10, combat(_3_2_7_10=5, _3_2_11=0.9), None), (11, combat(_3_2_7_10=5, _3_2_11=0.9), None),
                              (35, combat(_3_2_11=0.8, faces={1: 0.3}), "kill"), (60, combat(_3_2_11=0.8, _3_2_7_10=5), "kill"),
                              (85, combat(_3_2_11=0.8, _3_2_7_9=3), None), (112, combat(_3_2_11=0.8, _3_2_7_9=3), None)):
        if fields is not None:
            fields["4.5[0].2"] = 20 if now < 35 else 14
        g.at(now, fields, **({"kind": last} if last else {}))
    rest = combat(_3_2_11=0.8)
    rest["4.5[0].2"] = 14
    assert g.at(141, rest)["debrief"]["level"] == 0
    a = g.at(142.5, rest)["debrief"]
    assert (a["level"], a["value"], a["text"], a["show"]) == (1, "1:42", "FIGHT 1:42 - 2 kills", True)
    assert [r[:2] for r in a["stats"]] == [["Kills", "2"], ["Hull lost", "20%"], ["Lowest shield", "30%"], ["Missile warnings", "2"],
                                           ["Decoys used", "6"]]
    assert g.at(202, rest)["debrief"]["level"] == 1 and g.at(203, rest)["debrief"]["level"] == 0
    g = Flight()                                                        # under ten seconds: nothing to tell
    g.at(0)
    g.at(1, combat(_3_2_7_9=3))
    g.at(9, combat(_3_2_7_9=3))
    assert g.at(40)["debrief"]["level"] == 0
    g = Flight()                                                        # the ship lost: at once, however short
    g.at(0)
    g.at(1, combat(_3_2_7_9=3))
    a = g.at(4, combat(seated=False), kind="loss")["debrief"]
    assert a["level"] == 1 and a["value"] == "0:00" and a["text"] == "FIGHT 0:00 - 0 kills"
    g = Flight()                                                        # changing ship ends it
    g.at(0)
    g.at(1, combat(_3_2_7_9=3))
    g.at(15, combat(_3_2_7_9=3))
    assert g.at(16, combat(_3_2_2="ANVL_Arrow_2"))["debrief"]["value"] == "0:14"


def test_shield_face_callout():
    def said(faces, **more):
        return run(combat(faces=faces, **more))["shields"]
    e = alerts.Engine()
    run(combat(), engine=e, now=0)
    a = run(combat(faces={1: 0.12}), engine=e, now=1)["shields"]
    assert a["level"] == 2 and a["word"] == "SHIELDS CRITICAL" and a["text"] == "REAR SHIELD 12% - SHOW FRONT"
    assert said({2: 0.2})["text"] == "LEFT SHIELD 20% - SHOW FRONT"
    assert said({0: 0.2, 1: 0.2, 2: 0.2, 3: 0.2})["text"] == "FRONT SHIELD 20%"       # none is better
    assert said({1: 0.12}, _3_2_11=0.2)["text"] == "HULL CRITICAL 20%"
    assert said({})["level"] == 0 and said({1: 0.12}, _3_2_9_8=False)["level"] == 0
    one = ship(_3_2_10_1=0.9, _3_2_9_8=True)
    e = alerts.Engine()
    run(one, engine=e, now=0)
    assert run(dict(one, **{"3.2.10.1": 0.1}), engine=e, now=1)["shields"]["text"] == "SHIELDS CRITICAL 10%"


def test_missile_warning_says_the_decoys_left():
    assert run(combat(_3_2_7_10=5))["threat"]["sub"] == "missile warning lamp, 20 decoys"
    assert run(combat(_3_2_7_9=3))["hit"]["sub"] == "hit warning lamp"
    assert run(ship(_3_2_7_10=5))["threat"]["sub"] == "missile warning lamp"


def test_ship_check_on_leaving_armistice():
    inside = lambda **m: combat(_6_2_6_3=True, **m)                                      # noqa: E731
    bad = dict(_3_2_11=0.72, _3_2_8_3_2=0.3, _3_2_9_8=False, _3_2_9_3=False)

    def leave(**m):
        e = alerts.Engine()
        assert run(inside(**m), engine=e, now=0)["shipcheck"]["level"] == 0
        return e, run(combat(**m), engine=e, now=1)["shipcheck"]
    few = {"4_5[0]_2": 6}
    e, a = leave(_3_2_11=0.72, **few)
    assert (a["level"], a["text"], a["word"], a["show"]) == (1, "CHECK SHIP: 6 decoys, hull 72%", "CHECK SHIP", True)
    assert [r[0] for r in a["stats"]] == ["Decoys", "Noise", "Hull", "Fuel", "Shields", "Weapons"]
    assert run(combat(), engine=e, now=15)["shipcheck"]["level"] == 1 and run(combat(), engine=e, now=16.5)["shipcheck"]["level"] == 0
    assert leave(**dict(bad, **few))[1]["text"] == "CHECK SHIP: 6 decoys, hull 72%, fuel 30% +2"
    assert leave(_3_2_9_8=False, _3_2_9_3=False, _3_2_12_1=1)[1]["text"] == "CHECK SHIP: shields off, weapons off"
    assert leave(_3_2_12_1=1)[1]["level"] == 0                          # NAV alone, and a ship in order
    e = leave(**few)[0]                                                 # back inside ends it
    assert run(inside(), engine=e, now=2)["shipcheck"]["level"] == 0
    e = alerts.Engine()                                                 # on foot, and boarding out there
    run(combat(seated=False, _6_2_6_3=True), engine=e, now=0)
    assert run(combat(seated=False), engine=e, now=1)["shipcheck"]["level"] == 0
    assert run(combat(_3_2_11=0.1), engine=e, now=2)["shipcheck"]["level"] == 0
    e = alerts.Engine()                                                 # first seen outside
    assert run(combat(_3_2_11=0.1), engine=e, now=0)["shipcheck"]["level"] == 0
    own = {"alerts": {"shipcheck": {"decoys": 30}}}
    e = alerts.Engine()
    run(inside(), own, engine=e, now=0)
    assert run(combat(), own, engine=e, now=1)["shipcheck"]["text"] == "CHECK SHIP: 20 decoys"


def test_a_refinery_timer_runs_out_with_the_game_closed():
    e = alerts.Engine()
    order = lambda: {"industry": {"refinery": {"orders": [{"id": 1, "name": "Gold", "place": "Somewhere", "due": 105.0, "done": False}], "completed_seq": 0}}}     # noqa: E731
    shut = lambda now: e.evaluate({"connected": False, "fields": {}, "game": order()}, {}, LABELS, now=now)["refinery"]    # noqa: E731
    assert shut(100.0)["level"] == 0
    assert shut(106.0)["level"] == 1 and shut(108.0)["level"] == 1
    assert shut(140.0)["level"] == 0


def test_every_alert_has_a_hud_manager_category():
    import pathlib
    import re
    page = (pathlib.Path(__file__).resolve().parents[1] / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    cats = page[page.index("const HM_CATS = "):page.index("const hmCat = ")]
    listed = [x for block in re.findall(r'\["[a-z]+", "[^"]+", \[([^\]]*)\]\]', cats) for x in re.findall(r'"([a-z]+)"', block)]
    assert sorted(listed) == sorted(d["id"] for d in alerts.REGISTRY), set(listed) ^ {d["id"] for d in alerts.REGISTRY}
    groups = re.findall(r'\["([a-z]+)", "([^"]+)", \[([^\]]*)\]\]', cats)                    # the page shows the groups the app cuts by
    assert [(a, b, tuple(re.findall(r'"([a-z]+)"', c))) for a, b, c in groups] == list(alerts.CATS)
    parts = page[page.index("const HM_PARTS = "):page.index("let hmTab")]
    assert dict(re.findall(r'\["([a-z_]+)", "[^"]+", "[^"]+", "([a-z]+)"', parts)) == alerts.PARTS


def test_settings_from_before_the_switch_do_what_they_did():
    get = lambda i, raw: {k: v for k, v in alerts.clean(i, raw).items() if k in ("power", "on", "overlay", "always")}      # noqa: E731
    want = lambda *v: dict(zip(("power", "on", "overlay", "always"), v))                                                   # noqa: E731
    assert get("fuel", {"on": True, "overlay": False}) == want(True, True, False, False)
    assert get("fuel", {"on": True, "overlay": True}) == want(True, True, True, True)               # it was always up
    assert get("fuel", {"on": False, "overlay": True}) == want(True, False, True, True)
    assert get("money", {"on": True, "overlay": True}) == want(True, True, True, False)             # it came with a change only
    assert get("fuel", {"on": False}) == want(False, True, False, False)                            # off, and the switch gives the alerts back
    assert get("gload", {}) == want(False, True, False, False) and get("gload", {"overlay": True}) == want(True, False, True, True)
    assert get("kit", {"on": True, "overlay": False}) == want(False, True, True, False)
    assert get("contract", {"on": False, "overlay": True}) == want(True, True, True, False)
    new = {"power": True, "on": False, "overlay": True, "always": True, "hud": True}
    assert get("fuel", new) == want(True, False, True, True) and get("target", new)["always"] is False


def test_only_on_alerts_or_always():
    one = lambda i, **c: {"alerts": {i: dict({"power": True, "overlay": True}, **c)}}               # noqa: E731
    low, full = ship(_3_2_8_3_2=0.05), ship(_3_2_8_3_2=0.8)
    assert not run(full, one("fuel"))["fuel"]["show"] and run(low, one("fuel"))["fuel"]["show"]
    got = run(low, one("fuel", always=True, on=False))["fuel"]                                      # a plain readout: no warning
    assert got["show"] and got["value"] == "5%" and got["level"] == 0 and not got["text"]
    assert not run(actor(), one("fuel", always=True))["fuel"]["show"]                                # a ship's gauge, on foot
    assert not run(full, one("fuel", always=True), connected=False)["fuel"]["show"]
    e, s = alerts.Engine(), one("money", always=True, minimum=1000)
    paid = lambda n, now, s=s: run(actor(_6_2_4=n), s, e, now)["money"]                              # noqa: E731
    a, b, c = paid(5000, 1.0), paid(9000, 2.0), paid(9000, 9.0)
    assert (a["value"], a["show"], a["level"]) == ("5,000", True, 0) and (b["value"], b["level"]) == ("+4,000", 1)
    assert (c["value"], c["show"], c["level"]) == ("9,000", True, 0)
    assert not run(actor(_6_2_4=1), one("money"))["money"]["show"]
    old = {"alerts": {"threat": {"on": False, "overlay": True}}}                                     # 0.7.10: the lamp without its alert
    a = run(ship(_3_2_7_10=5), old)["threat"]
    assert a["show"] and a["level"] == 0 and not run(ship(), old)["threat"]["show"]
    assert not run(low, one("fuel", on=False))["fuel"]["show"]


def test_the_switches_cut_everything_and_give_it_back():
    low = dict(ship(_3_2_8_3_2=0.05), **actor(_6_1_2_1=1.0, _6_1_2_2=100.0))
    own = {"fuel": dict(ALWAYS, overlay=True, hud=True), "oxygen": dict(ALWAYS, overlay=True, hud=True)}
    sees = lambda s, i: (lambda a: (a["level"] > 0, a["show"], a["cfg"]["hud"], a["cfg"]["overlay"], a["text"] != ""))(e.evaluate(     # noqa: E731
        {"connected": True, "fields": low, "game": {}}, s, LABELS, now=1000.0)[i])
    e, yes, no = alerts.Engine(), (True,) * 5, (False,) * 5
    assert sees({"alerts": own}, "fuel") == yes and sees({"alerts": own}, "oxygen") == yes
    assert sees({"alerts": own, "breakers": {"flight": False}}, "fuel") == no and sees({"alerts": own, "breakers": {"flight": False}}, "oxygen") == yes
    assert sees({"alerts": own, "breakers": {"all": False}}, "oxygen") == no                         # critical warnings too
    assert sees({"alerts": own, "breakers": {"all": True}}, "fuel") == yes
    assert sees({"alerts": dict(own, fuel=dict(own["fuel"], power=False))}, "fuel") == no


def test_the_main_switches_cut_the_hud_pieces_without_changing_them():
    from cockpit import hud
    mine = hud.merge_config(hud.clean_config({}), {"enabled": True, "drawer": True, "throttle": {"enabled": True}})
    was = copy.deepcopy(mine)
    assert set(alerts.PARTS) <= set(mine) and alerts.cut_config(mine, {}) == mine
    a = alerts.cut_config(mine, {"breakers": {"flight": False}})
    assert a["enabled"] and not a["throttle"]["enabled"]
    b = alerts.cut_config(mine, {"breakers": {"all": False}})
    assert not any(b[k] for k in alerts.PARTS if k != "throttle") and not b["throttle"]["enabled"] and mine == was
    air = {"connected": True, "fields": actor()}
    assert hud.alerts(air, {}) and not hud.alerts(air, {"alerts": {"oxygen": {"cfg": {"power": False}}}})


def test_a_hotkey_group_hides_its_huds_and_gives_them_back():
    from cockpit import hud
    low = ship(_3_2_8_3_2=0.05)
    s = {"alerts": {"fuel": dict(ALWAYS, overlay=True, hud=True)}, "hud_groups": {"g1": {"name": " Mining ", "ids": ["fuel", "drawer", "throttle", "nope"]}, "g2": {"ids": ["fuel"]}}}
    assert alerts.hud_groups(s)["g1"] == {"name": "Mining", "ids": ["fuel", "drawer", "throttle"]} and alerts.hud_groups(s)["g3"] == {"name": "Group 3", "ids": []}
    assert alerts.group_cut(s) == set() and alerts.group_cut({"hud_groups": 5}) == alerts.group_cut(None) == set()
    mine = hud.merge_config(hud.clean_config({}), {"enabled": True, "drawer": True, "throttle": {"enabled": True}})
    e = alerts.Engine()
    assert run(low, s, e)["fuel"]["show"]
    off = dict(s, **alerts.flip_group(s, "g1"))
    assert off["breakers"] == {"g1": False} and alerts.group_cut(off) == {"drawer", "throttle"}             # fuel is in g2 too, which is on
    c = alerts.cut_config(mine, off)
    assert c["enabled"] and not c["drawer"] and not c["throttle"]["enabled"] and run(low, off, e)["fuel"]["show"]
    both = dict(off, **alerts.flip_group(off, "g2"))
    a = run(low, both, e)["fuel"]
    assert not a["show"] and a["level"] == 0 and a["cfg"]["power"] is False
    back = dict(both, **alerts.flip_group(both, "g1"))
    assert run(low, back, e)["fuel"]["show"] and alerts.cut_config(mine, back) == mine
    empty = dict(both, hud_groups={})                                                                      # taken out of a hidden group: it shows again
    assert run(low, empty, e)["fuel"]["show"] and alerts.cut_config(mine, empty) == mine


def test_the_engine_works_without_the_drawing_code():
    code = "import sys; import cockpit.alerts, cockpit.altitude; sys.exit('cockpit.hud' in sys.modules or 'PIL' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], cwd=pathlib.Path(__file__).resolve().parents[1]).returncode == 0


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all tests passed")

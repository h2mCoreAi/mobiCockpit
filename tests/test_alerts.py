r"""Alert engine tests (cockpit/alerts.py): every rule, the settings, per-ship values, transient events and what a device on the network
may save. Plain asserts. Run: .venv\Scripts\python tests\test_alerts.py"""
import json
import pathlib
import sys
import tempfile
import threading
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import alerts, altitude, mock, web, wire  # noqa: E402,F401
from cockpit.settings import Settings  # noqa: E402
from cockpit.state import State  # noqa: E402

LABELS = {"3.2.8.1.2": {"enum": {"0": "G_UNSPECIFIED", "1": "G_RETRACTED", "2": "G_DEPLOYING", "3": "G_DEPLOYED", "4": "G_RETRACTING"}},
          "3.2.13.1": {"enum": {"0": "Q_UNSPECIFIED", "1": "Q_OFF", "2": "Q_IDLE", "3": "Q_ALIGNING", "4": "Q_TRAVELING", "5": "Q_COOLDOWN"}}}
IDS = ["altitude", "gearup", "fuel", "shields", "countermeasures", "threat", "oxygen", "health", "food", "water", "surroundings", "gload",
       "link", "quantum", "zones", "contract", "money", "playtime", "rrr"]
ALL_ON = {"alerts": {i: {"on": True} for i in IDS}}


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
        assert set(d) == {"id", "title", "group", "note", "params", "defaults"} and d["group"] in ("ship", "suit", "info")
        assert d["defaults"]["sound"] in alerts.SOUNDS and d["defaults"]["overlay"] is False and d["defaults"]["opacity"] == 100
        assert d["defaults"]["hud"] is (d["id"] in ("threat", "oxygen", "health", "food", "water", "rrr"))
        assert d["defaults"]["on"] is (d["id"] not in ("surroundings", "gload", "quantum", "zones", "contract", "money", "playtime"))
        for p in d["params"]:
            assert set(p) == {"key", "label", "unit", "min", "max", "step", "default"}
    for fields, connected in (({}, True), (ship(), True), (ship(), False)):
        got = run(fields, connected=connected)
        assert list(got) == IDS
        for s in got.values():
            assert set(s) == {"level", "text", "word", "value", "sub", "frac", "bars", "ring", "big", "show", "seq", "cfg", "title", "muted"}
            assert set(s["cfg"]) == {"on", "hud", "overlay", "opacity", "sound"}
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
    assert a["level"] == 1 and a["ring"] and [b[0] for b in a["bars"]] == ["FRONT", "BACK", "LEFT", "RIGHT", "HULL"] and a["text"] == "LOW SHIELDS 20%"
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
    assert run(ship())["threat"]["level"] == 0 and not run(ship())["threat"]["show"]
    a = run(ship(_3_2_7_9=3, _3_2_7_10=5))["threat"]
    assert a["level"] == 2 and a["text"] == "MISSILE + HIT WARNING" and a["big"] and a["show"] and a["cfg"]["hud"]
    assert run(ship(_3_2_7_9=4))["threat"]["text"] == "HIT WARNING"
    assert run(ship(_3_2_7_9=5, _3_2_7_10=3))["threat"]["text"] == "HIT + MISSILE WARNING"
    assert run(actor(_3_2_7_10=5))["threat"]["level"] == 0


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
    assert first["zones"]["level"] == 0 and first["money"]["level"] == 0 and not first["money"]["show"]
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
        assert c == {"on": True, "hud": False, "overlay": False, "opacity": 100, "sound": "soft", "warn": 25, "critical": 10, "ships": {}}, bad
    c = alerts.settings_for({"alerts": {"fuel": {"on": "no", "warn": 500, "critical": float("nan"), "opacity": 1, "sound": "loud", "junk": 1}}}, "fuel")
    assert c == {"on": True, "hud": False, "overlay": False, "opacity": 25, "sound": "soft", "warn": 100, "critical": 10, "ships": {}}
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
    srv = web.make_server("127.0.0.1", 0, state, store)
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
        assert (f["hud"], f["overlay"], f["opacity"], f["warn"], f["sound"]) == (False, True, 60, 40, "low")
        assert got["alerts"]["threat"]["hud"] is True and got["alerts"]["gload"] == {"on": True} and "nope" not in got["alerts"]
        got = post({"alerts": None, "altitude": None})
        assert got["alerts"]["fuel"]["warn"] == 40
        got = post({"alerts": {"altitude": {"overlay": True, "warn": 200}}})
        assert got["altitude"]["warn"] == 200 and got["altitude"]["overlay"] is False and "altitude" not in got["alerts"]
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
    for ident in ("fuel", "shields", "countermeasures", "threat", "oxygen"):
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
    step = lambda radar: e.evaluate({"connected": True, "fields": ship(_3_2_8_3_7=radar)}, ALL_ON, LABELS)["altitude"]      # noqa: E731
    step(900.0)                                                                             # climbed out: armed
    assert step(20.0)["level"] == 2
    e.silence()
    a = step(100.0)
    assert a["level"] == 1 and a["muted"] is True                                           # hovering up to LOW ALTITUDE keeps it quiet
    assert step(20.0)["muted"] is True
    assert step(900.0)["muted"] is False and step(20.0)["muted"] is False


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all tests passed")

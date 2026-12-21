"""Death log tests (plain asserts). Run: .venv\\Scripts\\python tests\\test_deaths.py"""
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import deaths  # noqa: E402
from cockpit.state import State  # noqa: E402


def snap(hp=100.0, events=(), ship=None, **extra):
    f = {"6.1.1.2": 100.0, "6.1.2.1": 1.0, "6.1.2.2": 1.0, "6.1.3.1": 90.0, "6.3.3": True}
    if hp:
        f["6.1.1.1"] = hp                      # the game omits a zero health value
    if ship:
        f.update({"3.2.2": ship, "3.2.8.3.1": 250.0, "3.2.8.3.4.1": 7.5})
    f.update(extra)
    return {"fields": f, "events": list(events), "game": {"zone": {"armistice": False, "jurisdiction": "Stanton"}, "server": {}}}


def ev(t, type_):
    return {"t": t, "type": type_}


def test_a_death_with_events_records_the_frame_before():
    log = deaths.DeathLog()
    assert not log.feed(snap(100, ship="AEGS_Sabre"), now=100)
    assert log.feed(snap(0, [ev(101, 6), ev(101.001, 2)]), now=101)            # downed and dead on one frame, as seen on 2026-12-08
    v = log.view()
    assert v["count"] == 1 and v["recent"][0]["kind"] == "died"
    b = v["recent"][0]["before"]
    assert b["ship"] == "AEGS_Sabre" and b["speed"] == 250.0 and b["g"] == 7.5 and b["oxygen"] == 1.0 and b["area"] == "Stanton"
    assert v["recent"][0]["back_at"] is None


def test_health_reaching_zero_counts_even_when_the_game_sends_no_event():
    log = deaths.DeathLog()
    log.feed(snap(100), now=10)
    assert log.feed(snap(0), now=20)                       # 2026-12-13: health simply vanished
    assert log.view()["recent"][0]["kind"] == "health zero"
    assert not log.feed(snap(0), now=21)                   # still down: no second entry
    assert log.view()["count"] == 1


def test_an_event_after_the_health_reading_upgrades_the_same_entry_and_respawn_closes_it():
    log = deaths.DeathLog()
    log.feed(snap(100), now=10)
    log.feed(snap(0), now=20)
    assert log.feed(snap(0, [ev(21, 6)]), now=21)          # downed arrives late
    assert log.view()["recent"][0]["kind"] == "downed"
    assert log.feed(snap(0, [ev(40, 2)]), now=40)          # died after bleeding out
    assert log.view()["recent"][0]["kind"] == "died" and log.view()["count"] == 1
    assert log.feed(snap(100, [ev(60, 5)]), now=60)
    r = log.view()["recent"][0]
    assert r["respawned"] is True and r["back_at"] == 60


def test_getting_back_up_without_a_respawn_is_recorded_as_not_a_respawn():
    log = deaths.DeathLog()
    log.feed(snap(100), now=10)
    log.feed(snap(0, [ev(20, 6)]), now=20)
    assert log.feed(snap(30), now=50)
    r = log.view()["recent"][0]
    assert r["kind"] == "downed" and r["respawned"] is False and r["back_at"] == 50


def test_no_player_data_is_not_a_death():
    log = deaths.DeathLog()
    log.feed(snap(100), now=10)
    assert not log.feed({"fields": {}, "events": [], "game": {}}, now=20)          # a menu or a lost connection
    assert log.view()["count"] == 0


def test_old_events_are_not_counted_twice():
    log = deaths.DeathLog()
    s = snap(0, [ev(5, 2)])
    log.feed(snap(100), now=1)
    assert log.feed(s, now=5)
    log.feed(snap(100, [ev(6, 5)]), now=6)
    assert not log.feed(snap(100, [ev(5, 2), ev(6, 5)]), now=7)                    # the same events still in the deque
    assert log.view()["count"] == 1


def test_saved_file_round_trip_cap_and_damage():
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "deaths.json"
        log = deaths.DeathLog(p)
        log.feed(snap(100, ship="X"), now=10)
        log.feed(snap(0, [ev(11, 2)]), now=11)
        again = deaths.DeathLog(p)
        assert again.view()["count"] == 1 and again.view()["recent"][0]["before"]["ship"] == "X"
        text = p.read_text(encoding="utf-8")
        assert "handle" not in text and "http" not in text
        p.write_text("{not json", encoding="utf-8")
        assert deaths.DeathLog(p).view()["count"] == 0 and p.with_suffix(".json.bad").exists()
        p.write_text(json.dumps({"deaths": [{"t": "x"}, {"t": 5, "kind": "nope"}, {"t": 5, "kind": "died", "before": {"ship": 3, "speed": 9, "junk": 1}}]}), encoding="utf-8")
        v = deaths.DeathLog(p).view()
        assert v["count"] == 1 and v["recent"][0]["before"] == {"speed": 9}
    log = deaths.DeathLog()
    for i in range(deaths.CAP + 5):
        log.feed(snap(100), now=i * 10)
        log.feed(snap(0, [ev(i * 10 + 1, 2)]), now=i * 10 + 1)
        log.feed(snap(100, [ev(i * 10 + 2, 5)]), now=i * 10 + 2)
    assert log.view()["count"] == deaths.CAP


def test_a_death_keeps_the_games_own_place_with_the_star_left_out():
    log = deaths.DeathLog()
    where = {"6.2.6.1[0].1": "StantonSolarSystem", "6.2.6.1[0].2": "Stanton System", "6.2.6.1[1].1": "StantonStar", "6.2.6.1[1].2": "Stanton",
             "6.2.6.1[2].1": "Stanton4", "6.2.6.1[2].2": "microTech", "6.2.6.1[3].1": "Stanton4_NewBabbage", "6.2.6.1[3].2": "New Babbage"}
    log.feed(snap(100, **where), now=100)
    log.feed(snap(0, [ev(101, 2)], **where), now=101)
    assert log.view()["recent"][0]["before"]["place"] == "Stanton System \u203a microTech \u203a New Babbage"
    from cockpit import place
    assert place.now(where)[0] == "New Babbage, microTech" and place.now({}) == ("", "")
    assert place.short(["Stanton System"]) == "Stanton System"
    assert place.chain({"6.2.6.1.2": "Only one"}) == ["Only one"]                                      # a single entry has no [0]


def test_the_view_reaches_the_state_snapshot():
    st = State()
    st.set_deaths({"recent": [], "count": 0})
    assert st.snapshot()["deaths"] == {"recent": [], "count": 0}


def test_clear_forgets_every_death_and_a_death_in_progress():
    d = pathlib.Path(tempfile.mkdtemp()) / "deaths.json"
    log = deaths.DeathLog(d)
    log.feed(snap(100), now=10)
    log.feed(snap(0, [ev(20, 2)]), now=20)
    assert log.view()["count"] == 1 and log.open
    v = log.clear()
    assert v["count"] == 0 and v["recent"] == [] and log.open is None
    assert json.loads(d.read_text(encoding="utf-8"))["deaths"] == []                          # saved empty, so a restart does not bring them back
    assert deaths.DeathLog(d).view()["count"] == 0


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

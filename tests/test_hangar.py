"""Hangar: ships the player piloted (pilot seat only), from the telemetry; dedupe, remove, persistence, rebuild from the telemetry log, the API."""
import json
import os
import pathlib
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import hangar  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402


def fr(cls=None, role=None, num="967467874913"):
    f = {}
    if cls:
        f["3.2.2"] = "%s_%s" % (cls, num)
    if role is not None:
        f["6.2.2"] = role
    return f


def test_only_the_pilot_seat_counts_and_the_class_loses_its_entity_id():
    h = hangar.Hangar()
    assert not h.frame(fr("AEGS_Gladius", 2), 1000.0) and not h.frame(fr("AEGS_Gladius", 3), 1001.0) and not h.frame(fr(None, 1), 1002.0)   # gunner, crew, no ship
    assert not h.frame(fr("AEGS_Gladius", True), 1003.0) and h.view()["count"] == 0
    assert h.frame(fr("AEGS_Gladius", 1), 2000.0)
    v = h.view()["ships"][0]
    assert v["cls"] == "AEGS_Gladius" and v["count"] == 1 and v["first"] == v["last"] == 2000.0


def test_a_ground_vehicle_counts_from_its_seat_name_when_the_pilot_drives():
    h = hangar.Hangar()
    seat = lambda role, kind="Driver": {"6.2.1": 3, "6.2.2": role, "6.2.3": "TMBL_Cyclone_SCItem_Seat_%s_983224208827" % kind}      # noqa: E731
    h.frame(seat(2, "Turret"), 1000.0)
    assert h.view()["count"] == 0                                                                           # a gunner seat is not piloting
    h.frame(seat(1), 2000.0)
    for i in range(1, 4):
        h.frame(seat(1), 2000.0 + i)
    h.frame({}, 2004.0)
    s = h.view()["ships"][0]
    assert s["cls"] == "TMBL_Cyclone" and s["count"] == 1 and round(s["secs"]) == 4 and h.last_pilot()[0] == "TMBL_Cyclone"
    h.frame(dict(fr("AEGS_Gladius", 1), **{"6.2.3": "AEGS_Gladius_SCItem_Seat_Pilot_1"}), 3000.0)           # a ship keeps its own class (3.2.2) first
    assert {x["cls"] for x in h.view()["ships"]} == {"TMBL_Cyclone", "AEGS_Gladius"}


def test_a_sitting_counts_once_and_ends_with_the_last_time_piloted():
    h = hangar.Hangar()
    h.frame(fr("DRAK_Cutlass_Black", 1), 1000.0)
    assert not h.frame(fr("DRAK_Cutlass_Black", 1), 1100.0)                                       # still the same sitting
    assert h.frame(fr("DRAK_Cutlass_Black", 2), 1500.0)                                           # moved to a turret: the sitting ended
    s = h.view()["ships"][0]
    assert s["count"] == 1 and s["first"] == 1000.0 and s["last"] == 1500.0
    h.frame({}, 1600.0)
    assert h.frame(fr("DRAK_Cutlass_Black", 1), 9000.0) and h.view()["ships"][0]["count"] == 2


def test_an_app_restart_in_the_middle_of_a_sitting_is_not_a_new_one():
    h = hangar.Hangar()
    h.frame(fr("AEGS_Gladius", 1), 1000.0)
    h.frame({}, 1200.0)
    again = hangar.Hangar()
    again.ships = {k: dict(v) for k, v in h.ships.items()}
    again.frame(fr("AEGS_Gladius", 1), 1300.0)
    assert again.view()["ships"][0]["count"] == 1 and again.view()["now"] == "AEGS_Gladius"        # first frame after the start, flown minutes ago
    later = hangar.Hangar()
    later.ships = {k: dict(v) for k, v in h.ships.items()}
    assert later.frame(fr("AEGS_Gladius", 1), 99999.0) and later.view()["ships"][0]["count"] == 2


def test_a_start_within_seconds_of_a_known_one_is_the_same_start():
    h = hangar.Hangar()
    assert h.feed(1000.0, "DRAK_Cutlass_Black") and not h.feed(1003.0, "DRAK_Cutlass_Black") and not h.feed(997.0, "DRAK_Cutlass_Black")
    assert h.feed(1100.0, "DRAK_Cutlass_Black") and h.feed(1001.0, "AEGS_Gladius") and h.feed(500.0, "DRAK_Cutlass_Black")        # other times and ships count
    s = {x["cls"]: x for x in h.view()["ships"]}["DRAK_Cutlass_Black"]
    assert s["count"] == 3 and s["first"] == 500.0 and s["last"] == 1100.0


def test_last_pilot_is_the_ship_flown_now_or_last_and_none_before_any():
    h = hangar.Hangar()
    assert h.last_pilot() == (None, None)
    h.frame(fr("AEGS_Gladius", 2), 1000.0)                                                        # a gunner seat is not piloting
    assert h.last_pilot() == (None, None)
    h.frame(fr("AEGS_Gladius", 1), 2000.0)
    cls, t = h.last_pilot()
    assert cls == "AEGS_Gladius" and t > 1e9                                                      # still piloting: the time is now
    h.frame({}, 3000.0)
    assert h.last_pilot() == ("AEGS_Gladius", 3000.0)                                             # stopped: when the sitting ended
    h.frame(fr("ORIG_m80", 1), 4000.0)
    assert h.last_pilot()[0] == "ORIG_m80"


def test_time_and_records_are_added_while_piloting_and_saved_about_every_minute():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "hangar.json")
        h = hangar.Hangar(p)
        f = lambda t, v, g: dict(fr("AEGS_Gladius", 1), **{"3.2.8.3.1": v, "3.2.8.3.4.1": g})            # noqa: E731
        h.frame(f(0, 10.0, 1.0), 1000.0)
        for i in range(1, 11):
            h.frame(f(0, 10.0 + i * 20, 1.0 + (i % 3)), 1000.0 + i)                                    # ten seconds, speed rising to 210, peak G 3
        s = h.view()["ships"][0]
        assert round(s["secs"]) == 10 and round(s["longest"]) == 10 and s["vmax"] == 210.0 and s["gmax"] == 3.0 and s["since"] == 1000.0
        h.frame(f(0, 5.0, -4.0), 1011.0)
        assert h.view()["ships"][0]["gmax"] == 4.0                                                       # the size of a negative G counts
        h.frame({}, 1012.0)                                                                              # stood up: saved now
        on_disk = json.load(open(p))["ships"]["AEGS_Gladius"]
        assert round(on_disk["secs"]) == 12 and on_disk["vmax"] == 210.0
        h.frame(fr("AEGS_Gladius", 1), 5000.0)                                                           # a second sitting after a long pause: the pause is not counted
        h.frame(fr("AEGS_Gladius", 1), 5003.0)
        h.frame(fr("AEGS_Gladius", 1), 9000.0)                                                           # a gap longer than GAP (a lost connection) adds nothing
        s = h.view()["ships"][0]
        assert round(s["secs"]) == 15 and round(s["longest"]) == 12 and s["count"] == 2
        assert hangar.Hangar(p).view()["ships"][0]["vmax"] == 210.0 and h.view()["total_secs"] == s["secs"]


def test_favourites_float_to_the_top_and_notes_are_clean_and_saved():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "hangar.json")
        h = hangar.Hangar(p)
        h.feed(100.0, "AEGS_Gladius")
        h.feed(900.0, "RSI_Polaris")
        assert [s["cls"] for s in h.view()["ships"]] == ["RSI_Polaris", "AEGS_Gladius"]
        assert h.star("AEGS_Gladius", True) and not h.star("AEGS_Gladius", True) and not h.star("NOPE_ship", True)
        assert [s["cls"] for s in h.view()["ships"]] == ["AEGS_Gladius", "RSI_Polaris"]
        assert h.note("AEGS_Gladius", "  bounty\nhunting\x07 ship " + "x" * 100) and not h.note("NOPE_ship", "a")
        n = h.view()["ships"][0]["note"]
        assert len(n) == 60 and "\n" not in n and "\x07" not in n and n.startswith("bounty hunting")
        again = hangar.Hangar(p)
        assert again.view()["ships"][0]["fav"] is True and again.view()["ships"][0]["note"] == n
        assert h.note("AEGS_Gladius", "") and "note" not in h.view()["ships"][0] and h.star("AEGS_Gladius", False)
        assert h.act({"fav": "RSI_Polaris", "on": True})["ships"][0]["cls"] == "RSI_Polaris" and h.act({"note": "RSI_Polaris", "text": "hi"})["ships"][0]["note"] == "hi"
        assert h.act({"remove": "RSI_Polaris"})["count"] == 1 and h.act(None)["count"] == 1 and h.act({"fav": 5})["count"] == 1


def test_a_file_from_the_first_version_is_rebuilt_but_keeps_what_was_removed():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "hangar.json")
        with open(p, "w") as f:
            json.dump({"version": 2, "ships": {"AEGS_Gladius": {"first": 1.0, "last": 2.0, "count": 5}}, "removed": {"RSI_Polaris": 5.0}, "seen": ["1|AEGS_Gladius"]}, f)
        h = hangar.Hangar(p)
        assert h.view()["count"] == 0 and h.removed == {"RSI_Polaris": 5.0}                              # the list starts again from the telemetry log


def test_newest_first_and_bad_input_is_ignored():
    h = hangar.Hangar()
    h.feed(100.0, "RSI_Aurora_ES")
    h.feed(900.0, "AEGS_Gladius")
    assert [s["cls"] for s in h.view()["ships"]] == ["AEGS_Gladius", "RSI_Aurora_ES"]
    for t, cls in ((None, "AEGS_Gladius"), (True, "AEGS_Gladius"), (5.0, ""), (5.0, None), (5.0, "bad name!"), (5.0, "x")):
        assert not h.feed(t, cls)
    assert h.view()["count"] == 2


def test_remove_keeps_it_removed_until_it_is_piloted_again_later():
    h = hangar.Hangar()
    h.feed(100.0, "AEGS_Gladius")
    assert h.remove("AEGS_Gladius") and not h.remove("AEGS_Gladius") and h.view()["count"] == 0
    assert h.feed(50.0, "AEGS_Gladius") is True and h.view()["count"] == 0          # an event from before the removal stays removed
    assert h.feed(__import__("time").time() + 60, "AEGS_Gladius") and h.view()["count"] == 1


def test_it_is_saved_and_a_damaged_file_is_set_aside():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "hangar.json")
        h = hangar.Hangar(p)
        h.feed(100.0, "MISC_Freelancer")
        h.feed(200.0, "ANVL_Hornet_F7A")
        h.remove("ANVL_Hornet_F7A")
        again = hangar.Hangar(p)
        assert [s["cls"] for s in again.view()["ships"]] == ["MISC_Freelancer"] and not again.feed(100.0, "MISC_Freelancer")
        with open(p, "w") as f:
            f.write("{not json")
        bad = hangar.Hangar(p)
        assert bad.view()["count"] == 0 and os.path.exists(p + ".bad") or os.path.exists(p[:-5] + ".json.bad")
        with open(p, "w") as f:
            json.dump({"version": 3, "ships": {"AEGS_Gladius": {"first": "x", "last": 1, "count": 1}, "ok_ship": {"first": 1, "last": 2, "count": 0}, "bad name": {"first": 1, "last": 2, "count": 1}}}, f)
        odd = hangar.Hangar(p)
        assert [s["cls"] for s in odd.view()["ships"]] == ["ok_ship"] and odd.view()["ships"][0]["count"] == 1


def test_history_is_rebuilt_from_the_telemetry_log_once_and_ignores_other_seats():
    with tempfile.TemporaryDirectory() as d:
        log = os.path.join(d, "telemetry.log")
        L = ["2026-12-13 16:00:00.000 | # offline: connecting to 127.0.0.1:50051",
             "2026-12-13 16:36:52.428 | vehicle.state.class_name | (none) -> AEGS_Vanguard_Sentinel",
             "2026-12-13 16:36:52.610 | actor.state.crew_role | (none) -> pilot",
             "2026-12-13 16:51:49.633 | actor.state.crew_role | pilot -> (none)",
             "2026-12-13 16:51:49.633 | vehicle.state.class_name | AEGS_Vanguard_Sentinel -> (none)",
             "2026-12-13 17:10:00.000 | vehicle.state.class_name | (none) -> MISC_Freelancer_MIS_AI_Super_Crim",
             "2026-12-13 17:10:01.000 | actor.state.crew_role | (none) -> gunner",
             "2026-12-13 17:20:00.000 | actor.state.crew_role | gunner -> (none)",
             "2026-12-13 17:20:00.500 | vehicle.state.class_name | MISC_Freelancer_MIS_AI_Super_Crim -> (none)",
             "2026-12-13 18:00:00.000 | vehicle.state.class_name | (none) -> AEGS_Vanguard_Sentinel",
             "2026-12-13 18:00:00.100 | actor.state.crew_role | (none) -> pilot",
             "2026-12-13 18:30:00.000 | fuel | 5 -> 4",
             "2026-12-13 19:00:00.000 | # offline: no telemetry server"]
        with open(log, "w") as f:
            f.write("\n".join(L) + "\n")
        h = hangar.Hangar(os.path.join(d, "hangar.json"))
        assert h.rebuild([log]) == 2
        v = {s["cls"]: s for s in h.view()["ships"]}
        assert list(v) == ["AEGS_Vanguard_Sentinel"] and v["AEGS_Vanguard_Sentinel"]["count"] == 2
        assert round(v["AEGS_Vanguard_Sentinel"]["secs"]) == 897 and round(v["AEGS_Vanguard_Sentinel"]["longest"]) == 897      # 16:36:52.6 to 16:51:49.6; the second sitting has no end line
        assert h.rebuild([log]) == 0 and h.rebuild([os.path.join(d, "missing.log")]) == 0              # repeating changes nothing; a missing file is skipped
        assert hangar.Hangar(os.path.join(d, "hangar.json")).rebuild([log]) == 0                       # and not after a restart either
        t = h.view()["ships"][0]["last"]
        h.frame(fr("AEGS_Vanguard_Sentinel", 1), t + 2)                                                 # the live thread's start of the same sitting
        assert h.view()["ships"][0]["count"] == 2


def test_the_view_reaches_the_page_through_the_state_and_remove_is_loopback_only_json():
    st = State()
    h = hangar.Hangar(None, lambda: st.set_hangar(h.view()))
    h.feed(100.0, "AEGS_Gladius")
    assert st.snapshot()["hangar"]["ships"][0]["cls"] == "AEGS_Gladius"
    srv = make_server("127.0.0.1", 8787, st, hooks={"hangar": h.act})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def post(body, origin=None):
            req = urllib.request.Request("http://127.0.0.1:8787/api/hangar", data=body, headers={"Content-Type": "application/json", **({"Origin": origin} if origin else {})})
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, None
        assert post(b'{"remove": 5}')[0] == 400 and post(b'{"other": "x"}')[0] == 400 and post(b'[]')[0] == 400
        assert post(b'{"remove": "AEGS_Gladius"}', "http://evil.example")[0] == 403 and h.view()["count"] == 1
        assert post(b'{"fav": "AEGS_Gladius"}')[0] == 400 and post(b'{"fav": "AEGS_Gladius", "on": "yes"}')[0] == 400 and post(b'{"note": "AEGS_Gladius"}')[0] == 400
        assert post(b'{"note": "AEGS_Gladius", "text": 5}')[0] == 400 and post(json.dumps({"note": "AEGS_Gladius", "text": "x" * 201}).encode())[0] == 400
        assert post(b'{"remove": "AEGS_Gladius", "fav": "x"}')[0] == 400
        code, view = post(b'{"fav": "AEGS_Gladius", "on": true}')
        assert code == 200 and view["ships"][0]["fav"] is True
        code, view = post(b'{"note": "AEGS_Gladius", "text": "mine"}')
        assert code == 200 and view["ships"][0]["note"] == "mine"
        code, view = post(b'{"remove": "AEGS_Gladius"}')
        assert code == 200 and view["count"] == 0 and st.snapshot()["hangar"]["count"] == 0
    finally:
        srv.shutdown()
        srv.server_close()
    srv2 = make_server("127.0.0.1", 8787, State(), hooks={})
    threading.Thread(target=srv2.serve_forever, daemon=True).start()
    try:
        req = urllib.request.Request("http://127.0.0.1:8787/api/hangar", data=b'{"remove": "x"}', headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=5)
            raise AssertionError("offered without the hook")
        except urllib.error.HTTPError as e:
            assert e.code == 404
    finally:
        srv2.shutdown()
        srv2.server_close()


def test_the_hour_that_comes_twice_is_read_by_its_offset():
    p = os.path.join(tempfile.mkdtemp(), "telemetry.log")
    pathlib.Path(p).write_text("2026-10-25 02:30:00.000 +0200 | vehicle.state.class_name | (none) -> AEGS_Gladius\n"
                 "2026-10-25 02:30:00.000 +0200 | actor.state.crew_role | none -> pilot\n"
                 "2026-10-25 02:10:00.000 +0100 | actor.state.crew_role | pilot -> none\n", encoding="utf-8")
    (start, end, _), = hangar._read(p)
    assert end - start == 40 * 60


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

"""Game.log reader tests (plain asserts). Run: .venv\\Scripts\\python tests\\test_gamelog.py"""
import pathlib
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import gamelog  # noqa: E402
from cockpit.gamelog import GameTracker, LogTail, parse_line  # noqa: E402
from cockpit.state import State  # noqa: E402

FIX = pathlib.Path(__file__).parent / "fixtures" / "gamelog_missions.log"
M_DONE = "2cf0cd34-ecce-6807-6fb1-012eb7aec081"
M_ABANDON = "1973c6d2-f1a2-2b33-7f98-dc791c0ac9f1"
M_ABANDON2 = "5a49a247-afbc-66dc-9fdf-93f2870700db"
M_LOGOUT = "6c12ac37-eadd-f9bb-c1cd-c95fe0b0c0b0"
M_FAIL = "e91afc38-080b-c514-f0f1-d6506f028c5c"
HDR = "<2026-12-02T00:47:48.204Z> BackupNameAttachment=\"x\"\n<2026-12-02T00:47:48.204Z> Log started on Wed Dec  2 00:47:48 2026\n"


def replay(text_or_path, upto=None):
    """Feed a whole file through tail + parser + tracker; returns (tracker, side-effect lines)."""
    p = pathlib.Path(text_or_path)
    tail, tr, lines = LogTail(p), GameTracker(), []
    entries, _ = tail.poll()
    for e in entries[:upto]:
        ev = parse_line(e)
        if ev:
            lines += tr.handle(ev)
    return tr, lines


def by_id(tr):
    return {m["id"]: m for m in tr.snapshot()["missions"]}


def test_fixture_end_types():
    tr, lines = replay(FIX)
    m = by_id(tr)
    assert m[M_DONE]["status"] == "completed" and m[M_DONE]["title"].startswith("Terrorist Jabbar"), m[M_DONE]
    assert m[M_DONE]["rep"] == "100 Rep" and m[M_DONE]["flags"] == ["BP"]
    assert m[M_ABANDON]["status"] == "abandoned" and m[M_ABANDON2]["status"] == "abandoned"
    assert m[M_FAIL]["status"] == "failed" and m[M_FAIL]["end_raw"]["completion"] == "Fail"
    assert not [x for x in lines if x[0] == "unknown"], lines
    assert any(x[0] == "missions" and x[2].startswith("END " + M_FAIL) for x in lines)


def test_fixture_logout_clears():
    tr, _ = replay(FIX)
    m = by_id(tr)[M_LOGOUT]
    assert m["status"] == "cleared_by_logout" and m["end_raw"] is None, m
    assert not [x for x in tr.snapshot()["missions"] if x["status"] == "active"]
    assert tr.session == "game"


def test_duplicate_accept_and_objectives():
    tr, _ = replay(FIX)
    assert len([x for x in tr.snapshot()["missions"] if x["id"] == M_ABANDON2]) == 1     # accepted twice
    objs = {o["text"]: o for o in by_id(tr)[M_DONE]["objectives"] if o["text"]}
    assert objs["Go to Asteroid Mining Base"]["state"] == "completed", objs
    assert objs["Neutralize Target"]["state"] == "inprogress"
    hidden = [o for o in by_id(tr)[M_DONE]["objectives"] if o["hidden"]]
    assert any(o["id"].startswith("phase_") for o in hidden)


def test_multiline_notification_joined():
    ev = [parse_line(e) for e in LogTail(FIX).poll()[0]]
    done = [e for e in ev if e and e["kind"] == "objective_done"]
    assert done and done[0]["text"] == "Go to Asteroid Mining Base" and done[0]["objective_id"], done
    notes = [e for e in ev if e and e["kind"] == "notice" and "joined channel" in e["text"]]
    assert notes, "multi-line non-mission notification should parse as a notice"


def test_noise_ignored():
    for line in ('<2026-12-02T00:00:00.000Z> [Notice] <GenerateLocationProperty> x [Team_A][Missions]',
                 '<2026-12-02T00:00:00.000Z> [Notice] <AddToPlayerDataBank> x [Team_A][Missions]',
                 '<2026-12-02T00:00:00.000Z> [Notice] <ATC_Reset_Foo> x [Team_A][Missions]',
                 '<2026-12-02T00:00:00.000Z> [Notice] <Subsumption> x',
                 '<2026-12-02T00:00:00.000Z> [Notice] <UpdateNotificationItem> Notification "x" [1], Action: Next [Missions]',
                 '<2026-12-02T00:00:00.000Z> [Error] <SpawnParamsValidationFailed> nope',
                 'Components:'):
        assert parse_line(line) is None, line


def test_unknown_completion_type():
    tr = GameTracker()
    t = "2026-12-02T01:00:00.000Z"
    mid = "aaaaaaaa-0000-0000-0000-000000000001"
    for e in ('<%s> [Notice] <SHUDEvent_OnNotification> Added notification "Contract Accepted:  Odd Job: " [1] to queue. '
              'New queue size: 1, MissionId: [%s], ObjectiveId: [] [Team_X][Missions][Comms]' % (t, mid),
              '<%s> [Notice] <EndMission> Ending mission for player. MissionId[%s] Player[TestPilot] PlayerId[1] '
              'CompletionType[Timeout] Reason[Expired] [Team_MissionFeatures][Missions]' % (t, mid),
              '<%s> [Notice] <NewMissionThing> something [Team_X][Missions]' % t):
        lines = tr.handle(parse_line(e))
        if "NewMissionThing" in e:
            assert lines and lines[0][0] == "unknown" and "NewMissionThing" in lines[0][2], lines
    m = by_id(tr)[mid]
    assert m["status"] == "ended_unverified" and m["end_raw"] == {"completion": "Timeout", "reason": "Expired"}, m


def test_partial_line_buffered():
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "Game.log"
        p.write_bytes((HDR + "<2026-12-02T00:48:01.814Z> Requesting game mode Frontend_Main/SC_Fro").encode())
        tail = LogTail(p)
        ents, reset = tail.poll()
        assert not reset and not any("Requesting" in e for e in ents), ents
        with open(p, "ab") as f:
            f.write(b"ntend\n")
        ents, _ = tail.poll()
        assert any(e.endswith("SC_Frontend") for e in ents), ents


def test_truncated_file_resets():
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "Game.log"
        p.write_text(HDR + "<2026-12-02T00:48:01.814Z> Requesting game mode Frontend_Main/SC_Frontend\n" * 5)
        tail = LogTail(p)
        tail.poll()
        # new, shorter log with a different header
        p.write_text("<2026-12-03T10:00:00.000Z> BackupNameAttachment=\"y\"\n<2026-12-03T10:00:00.000Z> Log started on Thu\n")
        ents, reset = tail.poll()
        assert reset and any("Log started" in e for e in ents), (ents, reset)
        tr = GameTracker()
        tr.handle({"kind": "accepted", "t": 1.0, "mission_id": "m1", "title": "T", "rep": None, "flags": []})
        tr.handle({"kind": "log_reset", "t": 2.0})
        assert by_id(tr)["m1"]["status"] == "cleared_by_logout"


def test_new_log_same_size_detected_by_header():
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "Game.log"
        a = HDR + "<2026-12-02T00:48:01.814Z> filler line xx\n"
        p.write_text(a)
        tail = LogTail(p)
        tail.poll()
        p.write_text(a.replace("2026-12-02T00:47:48", "2026-12-04T09:00:00") + "<2026-12-04T09:00:01.000Z> more\n")
        _, reset = tail.poll()
        assert reset


def test_replay_marked_historical_and_state():
    with tempfile.TemporaryDirectory() as d:
        log = pathlib.Path(d) / "Game.log"
        log.write_bytes(FIX.read_bytes())
        state, stop = State(), threading.Event()
        th = threading.Thread(target=gamelog.run, args=(str(log), state, stop, d), daemon=True)
        th.start()
        for _ in range(40):
            g = state.snapshot()["game"]
            if g.get("missions"):
                break
            time.sleep(0.1)
        g = state.snapshot()["game"]
        assert g["status"].startswith("reading") and len(g["missions"]) == 5, g
        assert all(f.get("hist") for f in g["feed"] if f["kind"] != "cleared"), g["feed"]
        # live: append a new mission, it must not be historical and must reach missions.log
        with open(log, "ab") as f:
            f.write(('<2026-12-02T02:00:00.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "Contract Accepted:  '
                     'Live One: " [70] to queue. New queue size: 1, MissionId: [bbbbbbbb-0000-0000-0000-000000000002], '
                     'ObjectiveId: [] [Team_X][Missions][Comms]\n').encode())
        for _ in range(40):
            g = state.snapshot()["game"]
            if any(m["title"] == "Live One" for m in g["missions"]):
                break
            time.sleep(0.1)
        stop.set()
        th.join(3)
        assert any(m["title"] == "Live One" and m["status"] == "active" for m in g["missions"]), g
        assert g["feed"][-1]["hist"] is False
        txt = (pathlib.Path(d) / "missions.log").read_text(encoding="utf-8")
        assert "ACCEPTED bbbbbbbb" in txt and "END " not in txt, txt     # replayed history is not re-logged


def test_missing_file_status():
    state, stop = State(), threading.Event()
    th = threading.Thread(target=gamelog.run, args=("Z:/nope/Game.log", state, stop, None), daemon=True)
    th.start()
    time.sleep(0.5)
    stop.set()
    assert "not found" in state.snapshot()["game"]["status"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

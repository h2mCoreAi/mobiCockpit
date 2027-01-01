"""Game.log reader tests (plain asserts). Run: .venv\\Scripts\\python tests\\test_gamelog.py"""
import json
import pathlib
import sys
import tempfile
import queue
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import gamelog, mock  # noqa: E402
from cockpit.gamelog import GameTracker, LogTail, parse_line  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402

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


def _marker(mid, ident, space=""):
    return ('<2026-12-02T00:00:00.000Z> [Notice] <CLocalMissionPhaseMarker::CreateMarker> Creating objective marker: missionId [%s], generator name '
            '[Demo_Generator], contract [Demo1], contractDefinitionId%s[%s], objectiveId [o1], markerEntityId [1], [Team_X][Missions]' % (mid, space, ident))


def _accept(mid):
    return ('<2026-12-02T00:00:00.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "Contract Accepted:  Demo Run: " [1] to queue. '
            'New queue size: 1, MissionId: [%s], ObjectiveId: [] [Team_X][Missions][Comms]' % mid)


def test_marker_sets_the_definition_id_before_and_after_the_accept_line():
    mid, ident, other = "aaaaaaaa-0000-4000-8000-000000000001", "BBBBBBBB-0000-4000-8000-000000000002", "cccccccc-0000-4000-8000-000000000003"
    for order in (("marker", "accept"), ("accept", "marker")):
        tr, out = GameTracker(), []
        for what in order:
            out += tr.handle(parse_line(_marker(mid, ident) if what == "marker" else _accept(mid)))
            if what == "marker" and order[0] == "marker":
                assert not tr.missions and not tr.feed                          # a marker alone makes nothing visible
        assert tr.missions[mid]["def"] == ident.lower() and len(tr.feed) == 1
        assert len(out) == 1 and "ACCEPTED" in out[0][2]                          # nothing logged for the marker
        before = repr(tr.snapshot())
        for line in (_marker(mid, ident), _marker(mid, other, " ")):              # repeats, and a later different id
            assert tr.handle(parse_line(line), hist=True) == []
        assert repr(tr.snapshot()) == before
    tr = GameTracker()
    tr.handle(parse_line(_accept(mid)))
    assert tr.missions[mid]["def"] is None and parse_line(_marker(mid, gamelog.ZERO_ID)) is None
    assert parse_line(_marker(mid, other, " "))["def"] == other
    for n in range(gamelog.KEEP_DEFS + 5):
        tr.handle(parse_line(_marker("dddddddd-0000-4000-8000-%012d" % n, ident)))
    assert len(tr.defs) == gamelog.KEEP_DEFS and list(tr.missions) == [mid]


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

LOAD = pathlib.Path(__file__).parent / "fixtures" / "gamelog_loadout.log"


def replay_to(path, stop_after):
    """Replay entries until the first one containing stop_after (inclusive); returns the tracker."""
    tr = GameTracker()
    for e in LogTail(path).poll()[0]:
        ev = parse_line(e)
        if ev:
            tr.handle(ev)
        if stop_after in e:
            break
    return tr


def worn(tr):
    return {r["port"]: r["cls"] for r in tr.loadout()}


def test_loadout_login_burst():
    tr = replay_to(LOAD, "T00:48:03.642Z> [Notice] <AttachmentReceived> Player[TestPilot] Attachment[PersonalMobiGlas")
    w = worn(tr)
    assert w["Armor_Undersuit"] == "rsi_odyssey_undersuit_01_01_01" and w["Armor_Helmet"] == "rsi_odyssey_undersuit_helmet_01_01_01"
    assert w["wep_sidearm"] == "klwe_pistol_energy_01"
    assert not any(p.startswith(("Head", "Hair", "mobiglas", "Eye")) for p in w), w      # cosmetics are hidden
    assert tr.player == "TestPilot"


def test_loadout_swap_replaces_and_ignores_local():
    tr = replay_to(LOAD, "Status[local] Port[Armor_Helmet]")           # provisional placeholder only
    assert worn(tr)["Armor_Helmet"] == "rsi_odyssey_undersuit_helmet_01_01_01", worn(tr)
    tr = replay_to(LOAD, "cds_combat_light_helmet_02_02_01, 200000")
    assert worn(tr)["Armor_Helmet"] == "cds_combat_light_helmet_02_02_01", worn(tr)
    tr = replay_to(LOAD, "rrs_specialist_heavy_helmet_02_01_01, 200000")
    assert worn(tr)["Armor_Helmet"] == "rrs_specialist_heavy_helmet_02_01_01"
    assert len([r for r in tr.loadout() if r["port"] == "Armor_Helmet"]) == 1


def test_loadout_lists_a_tool_held_in_the_hand():
    tr = GameTracker()
    tr.handle({"kind": "game", "t": 1.0, "player": "Me"})
    for t, port in ((3.0, "utility_attach_1"), (20.0, "weapon_attach_hand_right")):
        tr.handle({"kind": "attach", "t": t, "player": "Me", "cls": "grin_multitool_01", "id": "7", "status": "persistent", "port": port})
    assert worn(tr) == {"utility_attach_1": "grin_multitool_01"}


def test_loadout_respawn_burst_resyncs_and_store_removes():
    tr = replay_to(LOAD, "<StoreItem>")
    w = worn(tr)
    assert w["Armor_Torso"].startswith("rrs_specialist_heavy_core") and "Armor_Arms" not in w, w   # arms were stored
    assert w["Armor_Legs"].startswith("rrs_specialist_heavy_legs") and w["backpack"].startswith("rrs_combat_heavy_backpack")
    assert w["Armor_Undersuit"] == "hdtc_undersuit_01_01_03", w      # respawn burst replaced the login undersuit
    tr = replay_to(LOAD, "PU_Head_Eyes_White_CharacterCustomizer, 2000000000")          # stop inside the respawn burst, before the store
    assert "Armor_Arms" in worn(tr)


def test_loadout_ignores_other_players_and_clears_on_menu():
    tr = GameTracker()
    tr.handle({"kind": "game", "t": 1.0, "player": "Me"})
    tr.handle({"kind": "attach", "t": 2.0, "player": "Someone", "cls": "x_helmet", "id": "1", "status": "persistent", "port": "Armor_Helmet"})
    assert not tr.loadout()
    tr.handle({"kind": "attach", "t": 3.0, "player": "Me", "cls": "my_helmet", "id": "2", "status": "persistent", "port": "Armor_Helmet"})
    assert worn(tr) == {"Armor_Helmet": "my_helmet"}
    tr.handle({"kind": "menu", "t": 4.0})
    assert not tr.loadout()
    assert "Me" not in repr(tr.snapshot()), "the player name must never be published"


def test_zone_from_notifications():
    tr, _ = replay(FIX)
    assert tr.zone == {"monitored": True, "armistice": True, "jurisdiction": "microTech"}, tr.zone
    zf = [f for f in tr.feed if f["kind"] == "zone"]
    assert zf and zf[-1]["text"] == "Entered microTech Jurisdiction" and zf[-1]["hist"] is False
    tr2 = GameTracker()
    for text, what, val in (("Entered People's Alliance Jurisdiction", "jurisdiction", "People's Alliance"),
                            ("Entered Ungoverned Jurisdiction", "jurisdiction", "Ungoverned"),
                            ("Exited Monitored Space", "monitored", False)):
        ev = parse_line('<2026-12-02T00:00:00.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "%s: " [1] to queue. '
                        'New queue size: 1, MissionId: [00000000-0000-0000-0000-000000000000], ObjectiveId: [] [Team_X][Missions][Comms]' % text)
        assert ev["kind"] == "zone" and ev["what"] == what and ev["value"] == val, ev
        tr2.handle(ev)
    assert tr2.zone == {"jurisdiction": "Ungoverned", "monitored": False}
    tr2.handle({"kind": "game", "t": 1.0})
    tr2.handle({"kind": "menu", "t": 2.0})
    assert tr2.zone == {}, "logout makes the zone unknown again"
    other = parse_line('<2026-12-02T00:00:00.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "Hangar Request Completed: " [1] '
                       'to queue. New queue size: 1, MissionId: [00000000-0000-0000-0000-000000000000], ObjectiveId: [] [Team_X][Missions][Comms]')
    assert other["kind"] == "notice"


def test_session_summary():
    tr, _ = replay(FIX)
    s = tr.snapshot()["summary"]
    assert (s["completed"], s["failed"], s["abandoned"]) == (0, 1, 0), s      # only the failure is after the last login
    assert s["since"] and tr.snapshot()["zone"]


def test_missing_file_status():
    state, stop = State(), threading.Event()
    th = threading.Thread(target=gamelog.run, args=("Z:/nope/Game.log", state, stop, None), daemon=True)
    th.start()
    time.sleep(0.5)
    stop.set()
    assert "not found" in state.snapshot()["game"]["status"]


def _ev(kind, t, mid, **kw):
    return dict({"kind": kind, "t": t, "mission_id": mid, "title": "T", "rep": None, "flags": []}, **kw)


def test_logout_with_many_finished_missions_does_not_crash():
    tr = GameTracker()
    for i in range(gamelog.KEEP_FINISHED + 5):                 # more finished contracts than are kept
        tr.handle(_ev("accepted", 100.0 + i, "m%03d" % i))
        tr.handle(_ev("end", 100.5 + i, "m%03d" % i, completion="Complete", reason="x", raw="r"))
    for i in range(3):
        tr.handle(_ev("accepted", 900.0 + i, "a%d" % i))
    tr.handle({"kind": "menu", "t": 1000.0})                   # clearing the active ones drops old ones mid-loop
    ms = tr.snapshot()["missions"]
    assert not [m for m in ms if m["status"] == "active"] and len(ms) <= gamelog.KEEP_FINISHED


def test_attachment_without_a_timestamp_is_harmless():
    tr = GameTracker()
    for t in (None, 5.0, None):
        tr.handle({"kind": "attach", "t": t, "player": "p", "cls": "c", "id": "1", "status": "persistent", "port": "backpack"})
    assert len(tr.loadout()) == 1


def test_unclosed_notification_does_not_swallow_the_log():
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "Game.log"
        body = HDR + '<2026-12-02T00:48:01.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "never closed\n'
        body += "".join("<2026-12-02T00:48:02.000Z> filler %d %s\n" % (i, "x" * 100) for i in range(200))
        body += "<2026-12-02T00:49:00.000Z> Requesting game mode Frontend_Main/SC_Frontend\n"
        p.write_bytes(body.encode())
        ents, _ = LogTail(p).poll()
        assert any(e.endswith("SC_Frontend") for e in ents) and max(len(e) for e in ents) < gamelog.MAX_NOTIF + 300


def test_large_log_is_read_in_pieces():
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "Game.log"
        lines = ["<2026-12-02T00:48:%02d.000Z> line number %d" % (i % 60, i) for i in range(500)]
        p.write_bytes((HDR + "\n".join(lines) + "\n").encode())
        old, gamelog.READ_MAX = gamelog.READ_MAX, 1000
        try:
            tail, got, polls = LogTail(p), [], 0
            while True:
                ents, _ = tail.poll()
                got += ents
                polls += 1
                if not tail.more:
                    break
        finally:
            gamelog.READ_MAX = old
        assert polls > 5 and [e for e in got if "line number" in e] == lines


def test_reader_follows_the_game_folder_and_survives_a_bad_line():
    with tempfile.TemporaryDirectory() as d:
        a, b = pathlib.Path(d) / "A", pathlib.Path(d) / "B"
        a.mkdir()
        b.mkdir()
        (b / "Game.log").write_bytes((HDR + "<2026-12-02T00:48:00.000Z> BOOM\n"
                                      "<2026-12-02T00:48:00.500Z> BOOM <Vehicle Destroyed> owner SecretName killer OtherName\n"
                                      "<2026-12-02T00:48:01.814Z> Requesting game mode Frontend_Main/SC_Frontend\n").encode())
        cur, state, stop = {"d": a}, State(), threading.Event()
        saved = gamelog.find_game_log, gamelog.POLL_MISSING, gamelog.parse_line

        def parse(entry):
            if "BOOM" in entry:
                raise RuntimeError("odd line")
            return saved[2](entry)

        gamelog.find_game_log, gamelog.POLL_MISSING, gamelog.parse_line = (lambda explicit=None: None), 0.1, parse
        try:
            threading.Thread(target=gamelog.run, args=(None, state, stop, d), kwargs={"game_dir": lambda: cur["d"]}, daemon=True).start()
            time.sleep(0.4)
            assert "not found" in state.snapshot()["game"]["status"]
            cur["d"] = b                                          # the setup form picked the real folder
            time.sleep(1.2)
            g = state.snapshot()["game"]
            assert g["session"] == "menu" and g["path"].endswith("Game.log") and "B" in g["path"], g
            logged = (pathlib.Path(d) / "unknown_events.log").read_text(encoding="utf-8")
            assert "PARSER ERROR RuntimeError" in logged
            assert "line not kept" in logged and "SecretName" not in logged and "OtherName" not in logged
        finally:
            stop.set()
            gamelog.find_game_log, gamelog.POLL_MISSING, gamelog.parse_line = saved


# ---- server / connection facts (synthetic lines: documentation address 203.0.113.x, nickname TestPilot)
SRV_HEADER = [
    '<2026-12-03T02:38:23.050Z> BackupNameAttachment=" Build(13220821) 02 Dec 26 (21 38 19)"  -- used by backup system',
    "<2026-12-03T02:38:23.050Z> Log started on Thu Dec  3 02:38:23 2026",
    "<2026-12-03T02:38:23.050Z> Built on Nov 18 2026 13:20:14",
    "<2026-12-03T02:38:23.050Z> [Trace] Environment:   PUB",
    "<2026-12-03T02:38:23.050Z> [Trace] @env_session:  'pub-sc-alpha-4100-13165946'",
]
CH = ('map="megamap" gamerules="%s" hostType="%s" remoteAddr=<local>:16 localAddr=<local>:12300 connection={1, 0} session=abc node_id=def '
      'nickname="TestPilot" playerGEID=1 uptime_secs=%s [Team_Network][Network][Gateway]')


def _disc(gamerules, host, frames, up, t="02:39:05.725"):
    return ('<2026-12-03T%sZ> [Notice] <Channel Disconnected> cause=30010 reason="Nub destroyed" frame=%d isRemote=0 viewState=eCVS_InGame '
            % (t, frames)) + CH % (gamerules, host, up)


JOIN = "<2026-12-03T02:39:05.708Z> [Notice] <Join PU> address[203.0.113.7] port[64333] shard[pub_euw1b_13165946_440] locationId[1234567890] [Team_GameServices][GI]"
SHARD = "<2026-12-03T02:39:06.160Z> [Notice] <Update Shard Id> New Shard Id: pub_euw1b_13165946_440. Old Shard Id [Team_OnlineTech][Telemetry][Services]"


def _feed(lines, tr=None):
    tr = tr or GameTracker()
    for l in lines:
        if isinstance(l, tuple):                      # ("ship", class, time): the telemetry says the player piloted it (the log line is not trusted)
            tr.note_ship(l[1], l[2])
            continue
        ev = parse_line(l)
        if ev:
            tr.handle(ev)
    return tr


def test_shard_id_is_decoded():
    from cockpit.gamelog import parse_shard
    assert parse_shard("pub_euw1b_13165946_440") == {"env": "pub", "region_code": "euw1", "zone": "b", "build": "13165946", "number": 440,
                                                     "region_name": "Europe West"}
    assert parse_shard("pub_use1b_13165946_330")["region_name"] == "US East" and parse_shard("pub_apse2a_1_2")["region_name"] == "Asia Pacific South-East"
    assert parse_shard("pub_xyz9c_1_2")["region_name"] is None and parse_shard("pub_xyz9c_1_2")["region_code"] == "xyz9"      # unknown region: the code only
    for bad in ("", None, "local_shard", "pub_euw1b", "PUB_EUW1B_1_2", 5):
        assert parse_shard(bad) is None, bad


def test_server_facts_parsed_from_the_log():
    assert parse_line(SRV_HEADER[0]) == {"kind": "header", "t": parse_line(SRV_HEADER[0])["t"], "build": "13220821"}
    assert parse_line(SRV_HEADER[2])["built"] == "Nov 18 2026 13:20:14" and parse_line(SRV_HEADER[3])["environment"] == "PUB"
    assert parse_line(SRV_HEADER[4])["env_session"] == "pub-sc-alpha-4100-13165946"
    j = parse_line(JOIN)
    assert (j["kind"], j["address"], j["port"], j["shard"]) == ("join", "203.0.113.7", 64333, "pub_euw1b_13165946_440")
    assert parse_line(SHARD)["shard"] == "pub_euw1b_13165946_440"
    d = parse_line(_disc("SC_Default", "Replicant", 7200, "100.0"))
    assert (d["kind"], d["cause"], d["reason"], d["gamerules"], d["frames"], d["uptime"]) == ("disconnect", "30010", "Nub destroyed", "SC_Default", 7200, 100.0)
    assert parse_line(_disc("SC_Default", "GameClient", 7200, "100.0")) is None                   # the duplicate line of the same connection
    assert parse_line("<2026-12-03T02:38:23.050Z> [Trace] something else entirely") is None       # other Trace lines are still ignored


def test_server_state_follows_join_disconnect_and_menu():
    tr = _feed(SRV_HEADER)
    v = tr.snapshot()["server"]
    assert (v["build"], v["environment"], v["env_session"], v["connected"], v["shard"]) == ("13220821", "PUB", "pub-sc-alpha-4100-13165946", False, None)
    _feed([_disc("SC_Frontend", "Replicant", 1938, "27.333269"), JOIN, SHARD], tr)
    v = tr.snapshot()["server"]
    assert v["connected"] and v["address"] == "203.0.113.7" and v["port"] == 64333 and v["joined_at"] > 0
    assert (v["region_code"], v["zone"], v["number"], v["region_name"]) == ("euw1", "b", 440, "Europe West")
    assert v["disconnects"][0]["avg_fps"] == 70.9 and v["disconnects"][0]["gamerules"] == "SC_Frontend"        # 1938 frames in 27.3 s
    _feed([_disc("SC_Default", "Replicant", 90000, "1000.0", "03:39:05.000")], tr)                           # leaving the server
    v = tr.snapshot()["server"]
    assert v["connected"] is False and v["disconnects"][-1]["avg_fps"] == 90.0 and v["shard"] == "pub_euw1b_13165946_440"
    _feed([JOIN], tr)
    assert tr.snapshot()["server"]["connected"] is True
    tr.handle({"kind": "menu", "t": 1.0})                                                                     # back to the menu: not on a server
    assert tr.snapshot()["server"]["connected"] is False


def test_server_state_survives_log_started_but_not_a_new_log():
    tr = _feed(SRV_HEADER[:1] + [JOIN, SHARD])                                                                # build line, then the join
    tr.handle({"kind": "log_started", "t": 5.0})                                                              # the build line arrives just before this
    v = tr.snapshot()["server"]
    assert v["build"] == "13220821" and v["shard"] is None and v["connected"] is False                       # build kept, connection forgotten
    tr = _feed(SRV_HEADER + [JOIN, SHARD])
    tr.handle({"kind": "log_reset", "t": None})
    v = tr.snapshot()["server"]
    assert v["build"] is None and v["shard"] is None and v["disconnects"] == [] and v["region_name"] is None
    assert GameTracker().snapshot()["server"]["connected"] is False                                           # a fresh tracker is quiet


def test_disconnect_history_is_bounded_and_odd_values_are_safe():
    tr = GameTracker()
    for i in range(gamelog.MAX_DISCONNECTS + 4):
        _feed([_disc("SC_Default", "Replicant", 10 * (i + 1), "10.0", "03:%02d:00.000" % i)], tr)
    assert len(tr.snapshot()["server"]["disconnects"]) == gamelog.MAX_DISCONNECTS
    ev = parse_line('<2026-12-03T02:39:05.725Z> [Notice] <Channel Disconnected> hostType="Replicant" [Team_Network]')
    tr.handle(ev)                                                                                             # no frame/uptime: no crash, no fps
    assert tr.snapshot()["server"]["disconnects"][-1]["avg_fps"] is None
    short = parse_line(_disc("SC_Default", "Replicant", 5, "0.4"))
    tr.handle(short)
    assert tr.snapshot()["server"]["disconnects"][-1]["avg_fps"] is None                                      # under a second: not a meaningful average


# ---- shard history: which server each connection was on and how it ended (all fake data, documentation address 203.0.113.7)
def _join(shard, t, addr="203.0.113.7"):
    return ("<2026-12-03T%sZ> [Notice] <Join PU> address[%s] port[64333] shard[%s] locationId[1] [Team_GameServices][GI]" % (t, addr, shard))


def _gone(cause, reason, t, rules="SC_Default"):
    return ('<2026-12-03T%sZ> [Notice] <Channel Disconnected> cause=%s reason="%s" frame=9000 isRemote=0 viewState=eCVS_InGame ' % (t, cause, reason)) + CH % (rules, "Replicant", "100.0")


def _ship(cls, t):
    return ("ship", cls, gamelog._epoch("2026-12-03T%s" % t))


def _cleardriver(cls, t):
    return ("<2026-12-03T%sZ> [Notice] <Vehicle Control Flow> CVehicleMovementBase::ClearDriver: Local client node [261415852690] releasing control token for '%s_967467874913' [967467874913] [Team_CGP4][Vehicle]" % (t, cls))


S440, S217 = "pub_euw1b_13165946_440", "pub_euw1b_13165946_217"


def test_connection_records_kind_ship_and_no_address():
    tr = _feed([_join(S440, "03:00:00.000"), _ship("AEGS_Gladius", "03:10:00.000"), _gone("30016", "Remote Disconnect - Player requested disconnect", "03:20:00.000"),
                _join(S217, "04:00:00.000"), _ship("ORIG_m80", "04:05:00.000"), _gone("30028", "Remote Disconnect - player inactive", "04:30:00.000")])
    a, b = tr.drain_closed()
    assert (a["shard"], a["kind"], a["cause"], a["ship"]) == (S440, "normal", "30016", "AEGS_Gladius")
    assert (b["shard"], b["kind"], b["cause"], b["ship"], b["reason"]) == (S217, "dropped", "30028", "ORIG_m80", "Remote Disconnect - player inactive")
    assert b["left_at"] > b["joined_at"] and b["avg_fps"] == 90.0 and tr.drain_closed() == []
    assert "203.0.113.7" not in repr([a, b])                                                          # the address is never kept
    assert gamelog.ship_class("AEGS_Gladius_967467874913") == "AEGS_Gladius" and gamelog.ship_class(None) is None


def test_menu_connection_is_not_a_server_connection_and_ship_must_be_from_this_connection():
    tr = _feed([_ship("OLD_ship", "02:00:00.000"), _gone("30010", "Nub destroyed", "02:30:00.000", "SC_Frontend"),
                _join(S440, "03:00:00.000"), _gone("30010", "Nub destroyed", "03:30:00.000")])
    (r,) = tr.drain_closed()
    assert r["kind"] == "dropped" and r["ship"] is None                                               # the ship was flown before this connection


def test_a_ground_vehicle_class_comes_from_the_seat_name():
    sv = gamelog.seat_vehicle
    assert sv({"6.2.3": "TMBL_Cyclone_SCItem_Seat_Driver_983224208827"}) == "TMBL_Cyclone"
    assert sv({"6.2.3": "RSI_Ursa_Rover_SCItem_Seat_Pilot_1"}) == "RSI_Ursa_Rover" and sv({"6.2.3": "AEGS_Gladius_SCItem_Seat_Pilot_9"}) == "AEGS_Gladius"
    for bad in ({}, None, {"6.2.3": ""}, {"6.2.3": 7}, {"6.2.3": "Seat_Driver"}, {"6.2.3": "_SCItem_Seat_x"}, {"6.2.3": "TMBL_Cyclone"}):
        assert sv(bad) is None


def test_the_clear_driver_log_line_no_longer_names_the_last_ship():
    tr = _feed([_join(S440, "03:00:00.000"), _cleardriver("MISC_Freelancer_MIS_AI_Super_Crim", "03:10:00.000"), _gone("30016", "Remote Disconnect - Player requested disconnect", "03:20:00.000")])
    (r,) = tr.drain_closed()
    assert r["ship"] is None                                                                          # an NPC ship's line says nothing about the player
    tr.note_ship(None, 5.0); tr.note_ship("X", None)
    assert tr.last_ship is None


def test_a_dropped_connection_remembers_where_the_telemetry_last_put_the_player():
    tr = _feed([_join(S440, "03:00:00.000")])
    joined = tr.conn["joined_at"]
    tr.note_place("", joined + 5)                                                                     # a menu frame has no place: nothing noted
    assert tr.last_place is None
    tr.note_place("Stanton System \u203a microTech \u203a New Babbage", joined + 10)
    tr.note_place("", joined + 20)                                                                    # a frame without a location keeps the last one
    for l in [_gone("30016", "Remote Disconnect - Player requested disconnect", "03:20:00.000")]:
        tr.handle(parse_line(l))
    (r,) = tr.drain_closed()
    assert r["place"] == "Stanton System \u203a microTech \u203a New Babbage"
    tr2 = _feed([_join(S440, "03:00:00.000")])
    tr2.note_place("Old place", tr2.conn["joined_at"] - 100)                                           # noted before this join: it belongs to the earlier server
    tr2.handle(parse_line(_gone("30016", "Remote Disconnect - Player requested disconnect", "03:20:00.000")))
    assert tr2.drain_closed()[0]["place"] is None


def test_the_shard_history_forgets_ships_stored_by_the_old_version():
    from cockpit import shards
    d = pathlib.Path(tempfile.mkdtemp())
    rec = {"id": "%s@1" % S440, "shard": S440, "joined_at": 1.0, "left_at": 2.0, "kind": "lost", "ship": "MISC_Freelancer_MIS_AI_Super_Crim", "area": "Area18"}
    (d / "shards.json").write_text(json.dumps({"version": 1, "connections": [rec], "done": []}), encoding="utf-8")
    h = shards.ShardHistory(d / "shards.json")
    assert h.recs[0]["ship"] is None and h.recs[0]["area"] == "Area18"
    assert json.loads((d / "shards.json").read_text(encoding="utf-8"))["version"] == 2
    h.merge([dict(rec, id="%s@5" % S440, joined_at=5.0, ship="AEGS_Gladius")], [])
    assert shards.ShardHistory(d / "shards.json").recs[-1]["ship"] == "AEGS_Gladius"                  # a version 2 file keeps its ships


def test_connection_without_a_disconnect_line_is_lost():
    tr = _feed([_join(S440, "03:00:00.000"), _ship("AEGS_Gladius", "03:10:00.000")])
    assert tr.drain_closed() == []                                                                    # still open
    tr.handle({"kind": "log_started", "t": 9e9})                                                      # the next log begins: the game died or was closed
    (r,) = tr.drain_closed()
    assert (r["kind"], r["cause"], r["reason"], r["ship"]) == ("lost", None, None, "AEGS_Gladius") and r["left_at"] < 9e9
    tr = _feed([_join(S440, "03:00:00.000"), _join(S217, "03:40:00.000")])                            # a new join with no disconnect before it
    (r,) = tr.drain_closed()
    assert r["shard"] == S440 and r["kind"] == "lost"
    tr = _feed([_join(S440, "03:00:00.000")]); tr.finish()                                            # end of an old file
    assert tr.drain_closed()[0]["kind"] == "lost"
    tr = _feed([_join(S440, "03:00:00.000"), _ship("AEGS_Gladius", "03:10:00.000")])                 # sent to the menu (a kick?), no disconnect line
    menu_t = tr.last_t + 60
    tr.handle({"kind": "menu", "t": menu_t})
    tr.handle({"kind": "notice", "t": menu_t + 600, "text": "later"})
    tr.finish()
    (r,) = tr.drain_closed()
    assert r["kind"] == "lost" and r["menu"] is True and r["left_at"] == menu_t and r["ship"] == "AEGS_Gladius"   # left when the menu came


def test_history_store_merge_dedupe_damaged_file_and_last_drop_match():
    from cockpit import shards
    d = pathlib.Path(tempfile.mkdtemp())
    f = d / "shards.json"
    h = shards.ShardHistory(f)
    tr = _feed([_join(S440, "03:00:00.000"), _gone("30016", "x", "03:20:00.000"), _join(S217, "04:00:00.000"),
                _gone("30028", "Remote Disconnect - player inactive", "04:30:00.000")])
    recs = tr.drain_closed()
    assert h.merge(recs) and not h.merge(recs)                                                        # a second merge adds nothing
    assert len(shards.ShardHistory(f).recs) == 2                                                      # survives a restart
    on = lambda sh: {"connected": True, "shard": sh}                                                  # noqa: E731
    soon = recs[-1]["left_at"] + 600                                                                  # ten minutes after the drop
    v = h.view(on(S217), soon)
    assert v["last_drop"]["shard"] == S217 and v["match"] == "same" and v["last_drop"]["number"] == 217 and v["last_drop"]["current"] is True
    assert v["last_drop"]["recent"] is True
    assert h.view(on(S440), soon)["match"] == "different" and h.view({"connected": False}, soon)["match"] is None and h.view(None, soon)["match"] is None
    old = h.view(on(S440), soon + shards.DROP_WINDOW)                                                 # a day later the drop no longer drives the check
    assert old["match"] is None and old["last_drop"]["recent"] is False and old["last_drop"]["shard"] == S217
    assert [r["shard"] for r in v["recent"]] == [S217, S440]                                          # newest first
    assert shards.ShardHistory(None).view(on(S440)) == {"recent": [], "last_drop": None, "match": None, "count": 0, "error": None}
    only_normal = shards.ShardHistory(None); only_normal.merge(recs[:1])
    assert only_normal.view(on(S440), soon)["last_drop"] is None                                           # a logout is not a drop
    f.write_text("{not json", encoding="utf-8")
    assert shards.ShardHistory(f).recs == [] and (d / "shards.json.bad").exists()                    # damaged: kept aside, starts clean
    f.write_text('{"connections": [{"id": 5, "shard": "x"}, {"id": "a", "shard": "s", "kind": "weird", "joined_at": "no"}]}', encoding="utf-8")
    r = shards.ShardHistory(f).recs
    assert len(r) == 1 and r[0]["kind"] == "dropped" and r[0]["joined_at"] is None                    # odd values are cleaned


def test_backfill_reads_old_logs_once_and_the_reader_publishes_shards():
    from cockpit import shards
    d = pathlib.Path(tempfile.mkdtemp())
    back = d / "logbackups"; back.mkdir()
    old = ["<2026-12-02T01:00:00.000Z> Log started on Wed", "<2026-12-02T01:00:01.000Z> unrelated line"] + [
        _join(S440, "01:00:02.000").replace("2026-12-03", "2026-12-02"), _cleardriver("AEGS_Gladius", "01:10:00.000").replace("2026-12-03", "2026-12-02")]
    (back / "Game Build(1) 02 Dec.log").write_text("\n".join(old) + "\n", encoding="utf-8")                # ends with the connection open
    h = shards.ShardHistory(d / "shards.json")
    assert shards.backfill(back, h) == 1 and h.recs[0]["kind"] == "lost" and h.recs[0]["ship"] is None      # ClearDriver is not trusted (NPC ships)
    assert shards.backfill(back, h) == 0 and len(h.done) == 1                                         # each file is read once
    # the live reader: a Game.log whose last connection dropped; the snapshot carries the shard view
    log = d / "Game.log"
    import datetime as dt
    at = lambda mins: (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=mins)).strftime("%Y-%m-%dT%H:%M:%S.000")      # noqa: E731
    lines = ["<2026-12-03T00:59:00.000Z> Log started on Thu", _join(S217, "01:00:00.000"), _gone("30028", "Remote Disconnect - player inactive", "01:30:00.000"),
             _join(S440, "02:00:00.000")]
    for old_t, mins in (("00:59", 60), ("01:00", 50), ("01:30", 20), ("02:00", 5)):                  # move it to just now: inside the drop window
        lines = [l.replace("2026-12-03T%s:00.000" % old_t, at(mins)) for l in lines]
    log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    st, stop = State(), threading.Event()
    th = threading.Thread(target=gamelog.run, args=(str(log), st, stop, None), kwargs={"history": h}, daemon=True)
    th.start()
    for _ in range(100):
        sh = (st.snapshot().get("game") or {}).get("shards")
        if sh and sh["last_drop"]:
            break
        time.sleep(0.05)
    stop.set(); th.join(3)
    assert sh["last_drop"]["shard"] == S217 and sh["match"] == "different"                            # dropped on 217, now on 440


def test_helmet_state_follows_its_port():
    tr = GameTracker()
    tr.handle({"kind": "game", "t": 1.0, "player": "Me"})
    assert tr.helmet() is None
    at = lambda t, port, i="2": tr.handle({"kind": "attach", "t": t, "player": "Me", "cls": "my_helmet", "id": i, "status": "persistent", "port": port})
    at(3.0, "Armor_Helmet"); assert tr.helmet() == "on" and tr.snapshot()["helmet"] == "on"
    at(10.0, "weapon_attach_hand_left"); assert tr.helmet() == "off"      # taken off: the game moves it to the hand
    at(20.0, "Armor_Helmet"); assert tr.helmet() == "on"
    tr.handle({"kind": "menu", "t": 30.0}); assert tr.helmet() is None


def _note(text, t=1):
    return parse_line('<2026-12-02T00:00:%02d.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "%s: " [7] to queue. New queue size: 1, '
                      'MissionId: [00000000-0000-0000-0000-000000000000], ObjectiveId: [] [Team_X][Missions]' % (t, text))


def _medbed(actor, **healed):
    parts = " ".join("%s: %s" % (k, "true" if healed.get(k) else "false") for k in ("head", "torso", "leftArm", "rightArm", "leftLeg", "rightLeg"))
    return parse_line("<2026-12-02T00:01:00.000Z> [Notice] <MED BED HEAL> Actor: %s (x) | -> Perform surgery event Success, med bed name: b, %s" % (actor, parts))


def _regen(i):
    return parse_line("<2026-12-02T00:02:00.000Z> [Notice] <Adding non kept item [CSCActorCorpseUtils::PopulateItemPortForItemRecoveryEntitlement]> "
                      "Item 'body_x_%s - Class(body_x)', Recorded data is: Port Name 'Body_ItemPort', Class GUID: 'x', KeptId: '%s' [Team_X]" % (i, i))


def _wear(tr, port, cls, i, t=5.0):
    tr.handle({"kind": "attach", "t": t, "player": "Me", "cls": cls, "id": i, "status": "persistent", "port": port})


def test_fps_injuries_heal_regeneration():
    tr = GameTracker()
    tr.handle({"kind": "game", "t": 1.0, "player": "Me"})
    tr.handle(_note("Minor Injury Detected - Left arm - Tier 3 Treatment Required"))
    tr.handle(_note("Severe Injury Detected - Left arm - Tier 1 Treatment Required", 2))
    tr.handle(_note("Moderate Injury Detected - Head - Tier 2 Treatment Required", 3))
    got = {i["part"]: (i["severity"], i["tier"]) for i in tr.fps()["injuries"]}
    assert got == {"Left arm": ("Severe", 1), "Head": ("Moderate", 2)}, got
    tr.handle(_medbed("Other", head=True))
    assert len(tr.fps()["injuries"]) == 2
    tr.handle(_medbed("Me", head=True))
    assert [i["part"] for i in tr.fps()["injuries"]] == ["Left arm"]
    _wear(tr, "Body_ItemPort", "body_x", "1000001")
    tr.handle(_regen("9999999"))                              # somebody else's body
    assert tr.fps()["injuries"]
    tr.handle(_regen("1000001"))
    assert not tr.fps()["injuries"]
    tr.handle(_note("Severe Injury Detected - Torso - Tier 1 Treatment Required", 4))
    tr.clear_injuries()
    assert not tr.fps()["injuries"]


def test_fps_area_and_crime():
    tr = GameTracker()
    assert "area" not in tr.fps() and "crime" not in tr.fps()
    tr.handle(_note("Entering Private Property", 1))
    assert tr.fps()["area"]["state"] == "private"
    tr.handle(_note("Restricted Area - Vehicles Will Be Impounded", 2))
    a = tr.fps()["area"]
    assert a["state"] == "restricted" and a["text"].startswith("Restricted Area - ") and a["seq"] == 2
    tr.handle(_note("Leaving Restricted Area", 3))
    assert tr.fps()["area"]["state"] == "private"
    tr.handle(_note("Leaving Private Property", 4))
    assert tr.fps()["area"]["state"] == "" and tr.fps()["area"]["seq"] == 4
    from cockpit import gamelog
    said = lambda text: gamelog.parse_line("<2026-12-23T03:24:46.000Z> [Notice] <SHUDEvent_OnNotification> Added notification \"%s: \" [1] to queue. New queue size: 1, MissionId: [0], ObjectiveId: []" % text)      # noqa: E731
    assert said("Restricted Area - Vehicles Will Be Impounded")["entered"] is True
    for text in ("Restricted Area\n<2026-12-23T03:24:46.000Z> For your safety, you've been relocated.",
                 "Restricted Area\n<2026-12-23T03:24:46.000Z> The grace period has expired and you've been relocated."):
        assert said(text)["entered"] is False
    tr.handle(_note("Crime Committed: Trespassing", 5))
    assert tr.fps()["crime"] == {"text": "Crime Committed: Trespassing", "seq": 1, "t": tr.last_t}
    tr.handle({"kind": "log_reset", "t": None})
    assert "crime" not in tr.fps()


def test_fps_kit_weapons_magazines_hand_and_armor():
    tr = GameTracker()
    tr.handle({"kind": "game", "t": 1.0, "player": "Me"})
    assert tr.fps()["kit"] == {"known": False, "hand": None, "weapons": [], "medpens": 0, "oxypens": 0, "grenades": 0}
    for n, (port, cls) in enumerate((("Body_ItemPort", "body_x"), ("Armor_Torso", "x_core"), ("wep_sidearm", "aa_pistol_energy_01_gold01"),
                                     ("wep_stocked_2", "bb_rifle_ballistic_01"), ("utility_attach_1", "grin_multitool_01"),
                                     ("magazine_attach_1", "aa_pistol_energy_01_mag"), ("magazine_attach_2", "bb_rifle_ballistic_01_mag"),
                                     ("magazine_attach_3", "bb_rifle_ballistic_01_mag"), ("magazine_attach", "bb_rifle_ballistic_01_mag"),
                                     ("medPen_attach_1", "x_consumable_healing_01"), ("oxyPen_attach_1", "x_consumable_healing_01"),
                                     ("oxyPen_attach_2", "x_consumable_oxygen_01"), ("grenade_attach_1", "x_gren_frag_01"))):
        _wear(tr, port, cls, str(n))
    kit = tr.fps()["kit"]                                      # without item facts: class names
    assert [w["cls"] for w in kit["weapons"]] == ["bb_rifle_ballistic_01", "aa_pistol_energy_01_gold01"]
    assert [w["spare"] for w in kit["weapons"]] == [2, 1] and "rpm" not in kit["weapons"][0]
    assert (kit["known"], kit["medpens"], kit["oxypens"], kit["grenades"]) == (True, 2, 1, 1)
    assert tr.fps()["armor"] is None
    facts = {"bb_rifle_ballistic_01": {"type": "WeaponPersonal", "gun": True, "name": "Rifle", "fire": ["Rapid"], "rpm": 810, "mag": 40,
                                       "magcls": "bb_rifle_ballistic_01_mag"},
             "x_core": {"type": "Char_Armor_Torso", "sub": "Medium", "reduction": 0.3, "tmin": -70, "tmax": 100}}
    f = tr.snapshot(facts)["fps"]
    assert f["kit"]["weapons"][0] == {"cls": "bb_rifle_ballistic_01", "name": "Rifle", "fire": ["Rapid"], "rpm": 810, "mag": 40, "spare": 2}
    assert f["armor"] == {"weight": "Medium", "reduction": 0.3, "tmin": -70, "tmax": 100}
    _wear(tr, "weapon_attach_hand_right", "bb_rifle_ballistic_01", "3", 20.0)        # drawn: still carried, and in hand
    kit = tr.fps(facts)["kit"]
    assert kit["hand"]["name"] == "Rifle" and kit["weapons"][0]["name"] == "Rifle"
    _wear(tr, "wep_stocked_2", "bb_rifle_ballistic_01", "3", 30.0)
    assert tr.fps(facts)["kit"]["hand"] is None
    tr.handle({"kind": "store", "t": 40.0, "id": "1", "player": "Me"})                # the torso piece stored: its magazines go too
    assert tr.fps(facts)["armor"] is None and tr.fps(facts)["kit"]["weapons"][0]["spare"] == 0
    tr.handle({"kind": "menu", "t": 50.0})
    assert tr.fps(facts)["kit"]["known"] is False


def test_fps_clear_event_and_fake_block_in_the_reader():
    with tempfile.TemporaryDirectory() as d:
        log = pathlib.Path(d) / "Game.log"
        log.write_text(HDR + '<2026-12-02T00:48:00.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "Severe Injury Detected - Torso - '
                       'Tier 1 Treatment Required : " [7] to queue. New queue size: 1, MissionId: [00000000-0000-0000-0000-000000000000], '
                       'ObjectiveId: [] [Team_X]\n', encoding="utf-8")
        state, stop, clear = State(), threading.Event(), threading.Event()
        th = threading.Thread(target=gamelog.run, args=(str(log), state, stop), kwargs={"facts": dict, "clear": clear}, daemon=True)
        th.start()
        def wait(n):
            end = time.monotonic() + 5
            while time.monotonic() < end:
                fps = state.snapshot()["game"].get("fps")
                if fps is not None and len(fps["injuries"]) == n:
                    return True
                time.sleep(0.05)
        assert wait(1)
        clear.set()
        assert wait(0)
        stop.set()
        th.join(3)


def _spawn(tr, t, medpens=2, grenades=1, rifle=True, mags=2, hist=False, body=True):
    """One loadout burst as a spawn sends it: the body, undersuit, a pistol, maybe a rifle, their magazines, pens and grenades."""
    rows = [("Body_ItemPort", "body_x")] * body + [("Armor_Undersuit", "x_suit"), ("wep_sidearm", "aa_pistol_energy_01")]
    rows += [("wep_stocked_2", "bb_rifle_ballistic_01")] * rifle
    rows += [("magazine_attach_%d" % (n + 1), "bb_rifle_ballistic_01_mag") for n in range(mags)]
    rows += [("medPen_attach_%d" % (n + 1), "x_consumable_healing_01") for n in range(medpens)]
    rows += [("grenade_attach_%d" % (n + 1), "x_gren_frag_01") for n in range(grenades)]
    rows += [("hair_%d" % n, "x_hair") for n in range(gamelog.RESYNC_MIN)]
    for n, (port, cls) in enumerate(rows):
        tr.handle({"kind": "attach", "t": t, "player": "Me", "cls": cls, "id": str(1000000 + n), "status": "persistent", "port": port}, hist=hist)


def test_fps_standard_loadout_and_missing():
    tr = GameTracker()
    tr.handle({"kind": "game", "t": 1.0, "player": "Me"})
    assert not tr.save_loadout() and "standard" not in tr.fps() and "missing" not in tr.fps()      # no known kit: nothing is saved
    _spawn(tr, 5.0)
    facts = {"bb_rifle_ballistic_01": {"type": "WeaponPersonal", "gun": True, "name": "Rifle", "magcls": "bb_rifle_ballistic_01_mag"}}
    assert tr.save_loadout(facts) and tr.fps(facts)["missing"] == []
    std = tr.fps(facts)["standard"]
    assert set(std) == {"weapons", "medpens", "oxypens", "grenades", "t"} and (std["medpens"], std["oxypens"], std["grenades"]) == (2, 0, 1)
    assert std["weapons"] == [{"cls": "bb_rifle_ballistic_01", "name": "Rifle", "mags": 2}, {"cls": "aa_pistol_energy_01", "name": "aa_pistol_energy_01", "mags": 0}]
    _spawn(tr, 20.0, medpens=5, grenades=3, mags=4)                       # more than the standard: not listed
    assert tr.fps(facts)["missing"] == []
    _spawn(tr, 30.0, medpens=0, grenades=0, mags=1)
    assert tr.fps(facts)["missing"] == [{"what": "Med pens", "have": 0, "want": 2}, {"what": "Grenades", "have": 0, "want": 1},
                                        {"what": "Rifle magazines", "have": 1, "want": 2}]
    _spawn(tr, 40.0, rifle=False)                                         # the name survives without the item facts
    assert tr.fps()["missing"] == [{"what": "Rifle", "have": 0, "want": 1}]
    tr.handle({"kind": "menu", "t": 50.0})
    assert "missing" not in tr.fps() and tr.fps()["standard"]["medpens"] == 2


def test_fps_spawn_seq_rises_once_per_respawn():
    tr = GameTracker()
    tr.handle({"kind": "game", "t": 1.0, "player": "Me"})
    _spawn(tr, 5.0)
    _spawn(tr, 10.0)                                                      # joining or re-dressing is not a respawn
    _wear(tr, "wep_stocked_3", "bb_rifle_ballistic_01", "77", 15.0)
    assert tr.fps()["spawn_seq"] == 0
    tr.handle(_regen("1000000")); tr.handle(_regen("1000000"))            # the game writes several lines
    _spawn(tr, 20.0, body=False)                                          # the early burst without the body
    assert tr.fps()["spawn_seq"] == 0
    _spawn(tr, 40.0)
    assert tr.fps()["spawn_seq"] == 1
    _spawn(tr, 60.0)
    assert tr.fps()["spawn_seq"] == 1
    tr.handle(_regen("1000000"), hist=True)
    _spawn(tr, 80.0, hist=True)                                           # replayed at app start
    _spawn(tr, 90.0)
    assert tr.fps()["spawn_seq"] == 1


def test_fps_standard_loadout_is_saved_and_cleared_by_the_reader():
    with tempfile.TemporaryDirectory() as d:
        log, saved = pathlib.Path(d) / "Game.log", pathlib.Path(d) / "loadout.json"
        log.write_text(HDR, encoding="utf-8")
        std = {"weapons": [], "medpens": 2, "oxypens": 0, "grenades": 1, "t": 5.0}
        gamelog.write_standard(gamelog.standard_file(saved), std)
        assert gamelog.standard_file(saved).load() == std                        # what a restart reads
        state, stop, requests = State(), threading.Event(), queue.SimpleQueue()
        th = threading.Thread(target=gamelog.run, args=(str(log), state, stop), kwargs={"loadout": requests, "loadout_file": saved}, daemon=True)
        th.start()
        def wait(ok):
            end = time.monotonic() + 5
            while time.monotonic() < end:
                fps = state.snapshot()["game"].get("fps")
                if fps is not None and ok(fps):
                    return True
                time.sleep(0.05)
        assert wait(lambda f: f.get("standard") == std)
        requests.put("save")                                              # no known kit: the saved one stays
        requests.put("clear")
        assert wait(lambda f: "standard" not in f) and not saved.exists()
        stop.set()
        th.join(3)
        saved.write_text("{broken", encoding="utf-8")
        assert gamelog.standard_file(saved).load() is None and (pathlib.Path(d) / "loadout.json.bad").exists()


def test_fps_loadout_endpoint_and_mock():
    fake = mock.FakeFps()
    assert fake.view()["missing"] == [{"what": "Med pens", "have": 1, "want": 3}]
    seen = []
    srv = make_server("127.0.0.1", 0, State(), hooks={"fps": seen.append})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    def post(body):
        url = "http://127.0.0.1:%d/api/fps" % srv.server_address[1]
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), method="POST"), timeout=3) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        assert post({"save": "loadout"}) == 200 and post({"clear": "loadout"}) == 200
        assert post({"save": "injuries"}) == 400 and post({"save": "loadout", "clear": "loadout"}) == 400
        assert seen == [{"save": "loadout"}, {"clear": "loadout"}]
    finally:
        srv.shutdown()
        srv.server_close()
    fake.forget()
    assert "standard" not in fake.view() and "missing" not in fake.view()
    fake.save()
    assert fake.view()["missing"] == [] and fake.view()["standard"]["medpens"] == 1


def _destroyed(vid, cls="ANVL_Arrow_PU_AI_CRIM", owner="player", level=(0, 2), killer="Tester", reason="Combat", driver="[0]"):
    return ("<2026-01-01T10:00:00.000Z> [Notice] <Vehicle Destroyed> Vehicle '%s_%s' [%s] class '%s' (owner %s [200000000001], driver %s) "
            "destroyed: reason [%s] level [%d] -> [%d] flags [4066] killer '%s' [200000000002] authority [0] [Team_CGP4][Vehicle]"
            % (cls, vid, vid, cls, owner, driver, reason, level[0], level[1], killer))


def _fight(tr, *args, hist=False, **kw):
    tr.handle(parse_line(_destroyed(*args, **kw)), hist=hist)
    return tr.fight()


def _pilot():
    tr = GameTracker()
    tr.handle({"kind": "game", "t": 1.0, "player": "Tester"})
    return tr


def test_fight_npc_and_player_kills():
    tr = _pilot()
    assert tr.snapshot()["fight"] == {"kills": 0, "pvp_kills": 0, "disabled": 0, "losses": 0}
    got = _fight(tr, "1000001", "AEGS_Gladius_PU_AI_CRIM_IK")
    last = got.pop("last")
    assert got == {"kills": 1, "pvp_kills": 0, "disabled": 0, "losses": 0}
    assert last == {"seq": 1, "t": parse_line(_destroyed("1"))["t"], "kind": "kill", "ship": "Gladius", "npc": True, "by": "", "reason": "Combat"}
    got = _fight(tr, "1000002", "DRAK_Cutlass_Black")
    assert (got["kills"], got["pvp_kills"], got["last"]["npc"], got["last"]["ship"], got["last"]["seq"]) == (2, 1, False, "Cutlass Black", 2)
    assert _fight(tr, "1000002", "DRAK_Cutlass_Black")["kills"] == 2             # one vehicle counts once
    named = tr.fight(lambda c: {"names": {"DRAK_Cutlass_Black": {"name": "Drake Cutlass Black", "approx": False}}})
    assert named["last"]["ship"] == "Drake Cutlass Black"
    assert _fight(tr, "1000003", "AEGS_Gladius_AI_Super_CRIM")["last"]["ship"] == "Gladius"


def test_fight_disabled_then_killed():
    tr = _pilot()
    got = _fight(tr, "1000001", level=(0, 1))
    assert (got["kills"], got["disabled"], got["last"]["kind"]) == (0, 1, "disabled")
    assert _fight(tr, "1000001", level=(0, 1))["disabled"] == 1
    got = _fight(tr, "1000001", level=(1, 2))
    assert (got["kills"], got["disabled"], got["last"]["kind"], got["last"]["seq"]) == (1, 0, "kill", 2)


def test_fight_own_loss_by_the_ship_i_was_piloting():
    tr = GameTracker()
    tr.handle({"kind": "game", "t": 1.0, "player": "Tester"})
    tr.note_vehicle({"3.2.1": "AEGS_Sabre_7000001", "6.2.2": 2})          # a gunner seat is not my ship
    tr.note_vehicle({"3.2.1": "AEGS_Gladius_7000002", "6.2.2": 1})
    assert _fight(tr, "7000001", killer="SomeRival")["losses"] == 0
    got = _fight(tr, "7000002", killer="SomeRival")
    assert got["losses"] == 1 and got["last"]["by"] == "SomeRival"
    tr.note_vehicle({"3.2.1": "AEGS_Gladius_7000003", "6.2.2": 1})
    tr.note_vehicle({"3.2.1": "AEGS_Gladius_7000004", "6.2.2": 1})
    assert _fight(tr, "7000003")["losses"] == 1                            # a ship I left for another is not reported


def test_fight_own_loss():
    tr = _pilot()
    got = _fight(tr, "1000001", "AEGS_Gladius", owner="Tester", killer="SomeRival")
    assert (got["kills"], got["losses"]) == (0, 1)
    assert (got["last"]["kind"], got["last"]["by"], got["last"]["npc"]) == ("loss", "SomeRival", False)
    got = _fight(tr, "1000002", "AEGS_Gladius", driver="Tester", killer="PU_Pilot_Criminal_200000000009")
    assert (got["losses"], got["last"]["by"], got["last"]["npc"]) == (2, "", True)
    got = _fight(tr, "1000003", "AEGS_Gladius", owner="Tester", reason="SelfDestruct")      # my own doing: no name, not a kill
    assert (got["kills"], got["losses"], got["last"]["by"], got["last"]["reason"]) == (0, 3, "", "SelfDestruct")
    got = _fight(tr, "1000004", "AEGS_Gladius", owner="Tester", level=(0, 1))                # my ship disabled: nothing
    assert (got["disabled"], got["losses"]) == (0, 3)


def test_fight_others_are_ignored():
    tr = _pilot()
    assert "last" not in _fight(tr, "1000001", killer="SomeRival")
    assert _fight(tr, "1000002", level=(0, 1), killer="SomeRival") == {"kills": 0, "pvp_kills": 0, "disabled": 0, "losses": 0}
    assert _fight(GameTracker(), "1000003")["kills"] == 0                                    # who "me" is not known yet
    assert parse_line("<2026-01-01T10:00:00.000Z> [Notice] <Vehicle Destroyed> something else") is None


def test_fight_replay_does_not_raise_seq_and_reset():
    tr = _pilot()
    got = _fight(tr, "1000001", hist=True)
    assert got["kills"] == 1 and "last" not in got and tr.fight_seq == 0
    assert _fight(tr, "1000002")["last"]["seq"] == 1
    for kind in ("log_reset", "log_started"):
        _fight(tr, "1000003")
        tr.handle({"kind": kind, "t": None})
        assert tr.fight() == {"kills": 0, "pvp_kills": 0, "disabled": 0, "losses": 0}
    before = tr.fight_seq
    assert _fight(tr, "1000001")["last"]["seq"] == before + 1                                # seq never goes back


def test_fight_mock():
    fake = mock.FakeFight("flight")
    assert "last" not in fake.view(fake.t0)
    got = fake.view(fake.t0 + 60)
    assert (got["kills"], got["disabled"], got["last"]["kind"], got["last"]["seq"]) == (2, 1, "disabled", 3)
    assert fake.view(fake.t0 + 600)["pvp_kills"] == 1
    assert "last" not in mock.FakeFight("foot").view(fake.t0 + 600)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

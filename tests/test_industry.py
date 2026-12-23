"""Hauling, the aUEC ledger, refinery orders and their endpoints (plain asserts, invented lines). Run: .venv\\Scripts\\python tests\\test_industry.py"""
import json
import pathlib
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import gamelog, industry, mock  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402

M1, M2 = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def stamp(t):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(t, timezone.utc).strftime("<%Y-%m-%dT%H:%M:%S.000Z>")


def note(t, text, mid=gamelog.ZERO_ID, oid=""):
    return ('%s [Notice] <SHUDEvent_OnNotification> Added notification "%s: " [3] to queue. New queue size: 1, MissionId: [%s], '
            'ObjectiveId: [%s] [Team_CoreGameplayFeatures][Missions][Comms]') % (stamp(t), text, mid, oid)


def feed(tracker, line, hist=False):
    ev = gamelog.parse_line(line)
    assert ev, line
    tracker.handle(ev, hist)


def tracker_with(clock, path=None):
    tr = gamelog.GameTracker()
    tr.industry = industry.Industry(path, clock)
    return tr


def test_haul_progress_grouping_and_end():
    clock = Clock()
    tr, t = tracker_with(clock), clock.t
    feed(tr, note(t, "New Objective: Deliver 0/11 SCU of Test Ice to AAA-L1 Test Station", M1, "dropoff_x_0"))
    feed(tr, note(t, "New Objective: Deliver 0/5 SCU of Test Food to AAA-L1 Test Station", M1, "dropoff_x_1"))
    feed(tr, note(t, "New Objective: Deliver 0/7 SCU of Test Ice to Test Harbor", M2, "dropoff_y_0"))
    feed(tr, note(t, "New Objective: Deliver Test Box To Test Harbor", M2, "dropoff_y_1"))
    feed(tr, note(t, "New Objective: Deliver 4/11 SCU of Test Ice to AAA-L1 Test Station", M1, "dropoff_x_0"))
    haul = tr.snapshot()["industry"]["haul"]
    assert [(d["dest"], d["left"]) for d in haul] == [("AAA-L1 Test Station", 12), ("Test Harbor", 7)]
    assert haul[0]["items"][0] == {"what": "Test Ice", "done": 4, "total": 11}
    feed(tr, "%s [Notice] <ObjectiveUpserted> Received ObjectiveUpserted push message for: mission_id %s - objective_id dropoff_x_1 - "
             "state MISSION_OBJECTIVE_STATE_COMPLETED - created 0 - flags=ShowInLog| [x]" % (stamp(t), M1))
    assert tr.industry.view()["haul"][0]["left"] == 7
    feed(tr, "%s [Notice] <EndMission> Ending mission for player. MissionId[%s] Player[x] PlayerId[1] CompletionType[Abandon] Reason[x] [x]" % (stamp(t), M1))
    assert [d["dest"] for d in tr.industry.view()["haul"]] == ["Test Harbor"]
    feed(tr, note(t, "Contract Failed: A haul", M2))
    assert tr.industry.view()["haul"] == []


def test_haul_hidden_after_logout_until_announced_again():
    clock = Clock()
    tr = tracker_with(clock)
    tr.handle({"kind": "game", "t": clock.t})
    feed(tr, note(clock.t, "New Objective: Deliver 2/9 SCU of Test Ice to Test Harbor", M1, "dropoff_x_0"))
    tr.handle({"kind": "menu", "t": clock.t})
    assert tr.industry.view()["haul"] == []
    feed(tr, note(clock.t, "Contract Accepted: A haul", M1))
    assert tr.industry.view()["haul"][0]["left"] == 7


def test_money_lines_drop_ids():
    t = 1_800_000_000
    buy = gamelog.parse_line("%s [Notice] <CEntityComponentShopUIProvider::SendShopBuyRequest> Sending SShopBuyRequest - playerId[999999999] shopId[5] "
                             "shopName[SCShop_test] kioskId[7] client_price[100.0] itemClassGUID[x] itemName[abcd_test_item] quantity[3] [x]" % stamp(t))
    assert buy == {"kind": "shop_buy", "t": t, "item": "abcd_test_item", "quantity": 3}
    resp = "%s [Notice] <CEntityComponentShopUIProvider::RmShopFlowResponse> Received ShopFlowResponse - playerId[999999999] result[%s] type[Buying] [x]"
    assert gamelog.parse_line(resp % (stamp(t), "Success")) is None
    assert gamelog.parse_line(resp % (stamp(t), "Failure")) == {"kind": "shop_failed", "t": t}
    for name, kind in (("Sell", "sold"), ("Buy", "bought")):
        line = "%s [Notice] <CEntityComponentCommodityUIProvider::SendCommodity%sRequest> Sending x - playerId[999999999] quantity[32] [x]" % (stamp(t), name)
        assert gamelog.parse_line(line) == {"kind": kind, "t": t}


def test_ledger_names_and_guards():
    clock = Clock()
    tr = tracker_with(clock)
    ind = tr.industry
    money = lambda v, server=1: ind.sample({"6.2.1": 3, "6.2.4": v}, True, server)     # noqa: E731
    money(1000)
    clock.t += 5
    money(1500)                                      # still settling after the first connect
    assert ind.view()["ledger"]["rows"] == []
    clock.t += 20
    feed(tr, note(clock.t - 2, "Awarded 500 aUEC"))  # the line comes first
    money(2000)
    clock.t += 30
    money(1900)                                      # the change comes first
    feed(tr, note(clock.t + 1, "Fined 100 UEC"))
    clock.t += 30
    ind.handle({"kind": "shop_buy", "t": clock.t, "item": "abcd_test_item", "quantity": 3})
    money(1600)
    clock.t += 30
    ind.handle({"kind": "sold", "t": clock.t - 20})  # too long ago
    money(1700)
    clock.t += 30
    ind.handle({"kind": "bought", "t": clock.t})
    money(1650)
    rows = ind.view()["ledger"]["rows"]
    assert [(r["kind"], r["amount"], r["what"]) for r in rows] == [
        ("bought", -50, "commodity"), ("other", 100, ""), ("shop", -300, "test item x3"), ("fine", -100, "Fine"), ("contract", 500, "Contract payment")]
    named = lambda classes, items: {"names": {"abcd_test_item": {"name": "Test Thing"}}}     # noqa: E731
    assert ind.view(named)["ledger"]["rows"][2]["what"] == "Test Thing x3"
    assert ind.view()["ledger"]["net"] == 150 and ind.view()["ledger"]["per_hour"] is None

    clock.t += 30
    money(9000, server=2)                            # a server change: a jump, not a transaction
    clock.t += 30
    ind.sample({}, False)
    money(50, server=2)                              # and a reconnect
    assert ind.view()["ledger"]["net"] == 150
    clock.t += 30
    ind.sample({"6.2.1": 3}, True, 2)                # zero is left out of the stream
    assert ind.view()["ledger"]["rows"][0]["amount"] == -50
    for _ in range(200):
        clock.t += 4
        ind.sample({"6.2.1": 3}, True, 2)
    led = ind.view()["ledger"]
    assert led["per_hour"] == round(led["net"] * 3600 / ind.online_s)
    assert ind.act({"reset": "ledger"}) == {"ok": True}
    assert ind.view()["ledger"] == {"since": clock.t, "net": 0, "per_hour": None, "rows": []}


def test_refinery_orders_and_notices():
    clock = Clock()
    with tempfile.TemporaryDirectory() as d:
        path = pathlib.Path(d) / "refinery.json"
        tr = tracker_with(clock, path)
        ind = tr.industry
        assert ind.act({"add_order": {"name": "Ore", "place": "AAA-L1 Test Station", "minutes": 10}}) == {"ok": True}
        assert ind.act({"add_order": {"name": "", "place": "Other Place", "minutes": 0}}) == {"ok": True}
        a, b = ind.view()["refinery"]["orders"]
        assert a["due"] == clock.t + 600 and b["due"] is None and not a["done"]
        feed(tr, note(clock.t - 60, "A Refinery Work Order has been Completed at Other Place"), hist=True)    # older than the order
        assert ind.view()["refinery"]["completed_seq"] == 0 and not ind.view()["refinery"]["orders"][1]["done"]
        feed(tr, note(clock.t + 1, "2 Refinery Work Orders have been Completed at Other Place"))
        ref = ind.view()["refinery"]
        assert ref["completed_seq"] == 1 and ref["completed"]["count"] == 2 and [o["done"] for o in ref["orders"]] == [False, True]
        clock.t += 601
        assert ind.view()["refinery"]["orders"][0]["done"]
        again = industry.Industry(path, clock)
        assert [o["done"] for o in again.view()["refinery"]["orders"]] == [True, True]
        assert again.act({"remove_order": a["id"]}) == {"ok": True} and again.act({"remove_order": a["id"]}) == {"ok": False}
        for _ in range(19):
            assert again.act({"add_order": {"name": "x", "place": "", "minutes": 1}})["ok"]
        assert not again.act({"add_order": {"name": "x", "place": "", "minutes": 1}})["ok"]
        for bad in ({}, {"reset": "all"}, {"remove_order": True}, {"add_order": {"name": "x" * 41, "place": "", "minutes": 1}},
                    {"add_order": {"name": "x", "place": "", "minutes": 10001}}, {"add_order": {"name": "x", "place": "", "minutes": True}}):
            try:
                again.act(bad)
                raise AssertionError(bad)
            except ValueError:
                pass


def test_reader_publishes_industry_and_replay_is_quiet():
    with tempfile.TemporaryDirectory() as d:
        log = pathlib.Path(d) / "Game.log"
        log.write_text(note(1_800_000_000, "New Objective: Deliver 0/3 SCU of Test Ice to Test Harbor", M1, "dropoff_x_0") + "\n"
                       + note(1_800_000_000, "A Refinery Work Order has been Completed at Test Harbor") + "\n", encoding="utf-8")
        state, stop = State(), threading.Event()
        th = threading.Thread(target=gamelog.run, args=(log, state, stop), kwargs={"industry": industry.Industry(None)}, daemon=True)
        th.start()
        try:
            for _ in range(100):
                if state.snapshot()["game"].get("industry"):
                    break
                stop.wait(0.05)
            got = state.snapshot()["game"]["industry"]
            assert got["haul"][0]["left"] == 3 and got["refinery"]["completed_seq"] == 0 and got["refinery"]["completed"]["count"] == 1
        finally:
            stop.set()
            th.join(3)


def test_mock_sample_and_endpoints():
    fake = mock.fake_industry()
    fake.sample({"6.2.4": 5}, True)
    fake.handle({"kind": "objective_done", "mission_id": "mock-1", "objective_id": "a"})
    v = fake.view()
    assert fake.path is None and len(v["haul"]) == 2 and v["ledger"]["rows"] and v["ledger"]["per_hour"] and len(v["refinery"]["orders"]) == 1
    srv = make_server("127.0.0.1", 0, State(), hooks={"industry": fake.act, "mining": mock.mining_view})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_address[1]

    def post(body, headers=None):
        try:
            with urllib.request.urlopen(urllib.request.Request(base + "/api/industry", data=json.dumps(body).encode(), method="POST", headers=headers or {}), timeout=3) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    try:
        assert post({"reset": "all"}) == 400 and fake.view()["ledger"]["rows"]
        assert post({"reset": "ledger"}, {"Origin": "http://elsewhere.example"}) == 403 and fake.view()["ledger"]["rows"]
        assert post({"reset": "ledger"}) == 200 and fake.view()["ledger"]["rows"] == []
        with urllib.request.urlopen(base + "/api/mining", timeout=3) as r:
            assert json.load(r)["state"] == "ready"
    finally:
        srv.shutdown()
        srv.server_close()
    srv = make_server("127.0.0.1", 0, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/mining" % srv.server_address[1], timeout=3) as r:
            assert json.load(r)["state"] == "unavailable"
    finally:
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

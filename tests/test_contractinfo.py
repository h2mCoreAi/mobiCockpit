"""Contract ranges for the Missions tab (cockpit/contractinfo.py): title normalising, the per-title summary, exact and pattern matching, and the cached
background loader. Synthetic contracts and a synthetic Data.p4k; no game data."""
import json
import os
import pathlib
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import contractinfo as ci, textpack  # noqa: E402

INI = "Faction_One=Covalex Hauling\r\nRank_Jr=Jr. Contractor\r\n"


def con(amount, cool=None, bp=False, rank=None):
    return {"title": "@t", "desc": "@d", "debug": "x", "nfr": False, "cooldown": cool, "rank": rank, "pools": [("P", [("@n", "X")])] if bp else [],
            "rep": [{"faction": "FactionReputation.One", "faction_text": "@Faction_One", "scope": "SReputationScopeParams.ReputationScope_Hauling", "scope_text": "@s", "amount": amount}]}


def test_normalize_drops_tags_flags_and_case():
    assert ci.normalize("Haul  <EM4>[100 Rep]</EM4> [BP]:\\n") == "haul"
    assert ci.normalize("  Cargo Run: ") == "cargo run"


def test_summary_is_a_range_over_the_contracts_that_share_a_title():
    ini = textpack.IniText(INI)
    s = ci.summarise([con(100, 15, True, "@Rank_Jr"), con(300, 2880), con(200)], ini)
    assert s["n"] == 3 and s["rep"] == [100, 300] and s["reps"] == 3 and s["cool"] == [15, 2880] and s["bp"] == 1
    assert s["rank"] == ["Jr. Contractor"] and s["factions"] == ["Covalex Hauling"]
    k = con(None)
    k["rewards"], k["calc"] = [("@Faction_One", 16)], True
    r = ci.summarise([k, dict(k, rewards=[("@Faction_One", 20)])], ini)
    assert r["items"] == [["Covalex Hauling", 16, 20]] and r["calc"] == 2                              # item rewards (a currency, say) and a server-side payout are reported
    one = ci.summarise([con(50)], ini)
    assert one["rep"] == [50, 50] and one["cool"] is None and one["bp"] == 0
    assert ci.summarise([{"rep": [], "pools": [], "cooldown": None, "rank": None}], ini)["rep"] is None


def test_find_matches_exact_titles_and_unique_patterns_only():
    s1, s2, s3 = {"n": 1}, {"n": 2}, {"n": 3}
    data = {"exact": {"cargo run": s1}, "patterns": [["^deliver to .+?$", s2], ["^deliver to .+? urgently$", s3], ["^survey .+? ridge$", {"n": 4}]]}
    assert ci.find(data, "Cargo Run <EM4>[10 Rep]</EM4>") is s1
    assert ci.find(data, "Survey Alpha Ridge")["n"] == 4
    assert ci.find(data, "Deliver to Port Tressler") is s2
    assert ci.find(data, "Deliver to Port Tressler urgently") is None                                  # two patterns fit: not guessed
    assert ci.find(data, "Something else") is None and ci.find(data, "") is None


def test_matching_is_bounded_and_a_damaged_cache_is_ignored():
    d = {"exact": {}, "patterns": [["^a[^~]{1,60}b[^~]{1,60}c$", {"n": 1}]]}
    assert ci.find(d, "a" + "x" * 200 + "b" + "y" * 200 + "c") is None                                 # too long to be a title: not even tried
    assert ci.find(d, "a one b two c")["n"] == 1
    assert ci.find({"exact": {}}, "anything") is None                                                    # no "patterns" key must not raise
    root = pathlib.Path(tempfile.mkdtemp())
    with zipfile.ZipFile(root / "Data.p4k", "w") as z:
        z.writestr("x", b"x")
    arch = str(root / "Data.p4k")
    (root / "contractinfo.json").write_text(json.dumps({"fp": ci.fingerprint(arch), "data": {"exact": {}}}), encoding="utf-8")
    c = ci.ContractInfo(lambda: str(root), str(root), lambda g, a: {"exact": {}, "patterns": []})
    assert c.lookup(["t"])["state"] == "building"                                                        # the half-valid cache was rejected and rebuilt


def one(ident, title, amount=100, **kw):
    d = {"id": ident, "title": title, "mode": None, "rep": con(amount)["rep"], "pools": [], "cooldown": None, "rank": None, "rank_rep": None, "rewards": [],
         "calc": False, "orders": [], "illegal": False, "share": None, "grants": [], "needs": [], "hidden": False}
    return dict(d, **kw)


def test_facts_by_id_chance_orders_and_chain():
    ini = textpack.IniText(INI + "t_first=Scout the Site <EM4>[5 Rep]</EM4>\r\nt_next=Clear the Site\r\nt_place=Go to ~mission(Location)\r\nn_item=Cooler\r\n"
                           + "".join("n_%d=Part %d\r\n" % (i, i) for i in range(14)) + "r_food=Food\r\n")
    pool = ["@n_%d" % i for i in range(14)] + ["@missing"]
    ids = ["%08d-0000-4000-8000-000000000000" % n for n in range(4)]
    first = one(ids[0], "@t_first", grants=["g1"], pools=[(0.25, pool), (1.0, ["@n_item"]), (1.0, ["@missing"])])
    second = one(ids[1], "@t_next", needs=[(["g1"], True), (["nobody"], False), (["g1"], True)], grants=["g2"], pools=[(0.25, pool)], illegal=True, share=False, rank="@Rank_Jr", rank_rep=500,
                 orders=[("@r_food", 4, 8, "SCU"), ("@n_item", None, 2, "")])
    third = one(ids[2], "@t_place", needs=[(["g2"], False)], grants=["g1"])
    data = ci.index_by_id([first, second, third, one(ids[3], "@t_next", needs=[(["g1"], False)], hidden=True)], ini)
    a, b = ci.exact(data, ids[0]), ci.exact(data, ids[1])
    assert a["n"] == 1 and a["rep"] == [100, 100] and a["blueprints"][0] == {"chance": 0.25, "items": ["Part %d" % i for i in range(12)], "more": 2}
    assert a["blueprints"][1] == {"chance": 1.0, "items": ["Cooler"], "more": 0} and len(a["blueprints"]) == 2 and a["bp"] == 1
    assert a["unlocks"] == {"titles": ["Clear the Site"], "more": 0} and a["after"] == []                          # a title with a place left unresolved is left out
    assert b["after"] == [{"titles": ["Scout the Site"], "more": 0, "repeat": True}] and b["unlocks"]["titles"] == []
    assert b["orders"] == [{"name": "Food", "min": 4, "max": 8, "unit": "SCU"}, {"name": "Cooler", "min": None, "max": 2, "unit": ""}]
    assert (b["illegal"], b["share"], b["rank_rep"], b["rank"]) == (True, False, 500, ["Jr. Contractor"])
    assert len(data["pools"]) == 2 and ci.exact(data, "f" * 8) is None                     # the shared pool is kept once


def test_lookup_by_id_drops_bad_ids_and_keeps_the_title_answer():
    root = pathlib.Path(tempfile.mkdtemp())
    with zipfile.ZipFile(root / "Data.p4k", "w") as z:
        z.writestr("x", b"x")
    ident = "abcdef00-0000-4000-8000-000000000000"
    data = dict(ci.index_by_id([one(ident, None)], textpack.IniText(INI)), exact={"cargo run": {"n": 2}}, patterns=[])
    c = ci.ContractInfo(lambda: str(root), None, lambda g, a: data)
    for _ in range(100):
        r = c.lookup(["Cargo Run"])
        if r["state"] == "ready":
            break
        time.sleep(0.05)
    assert r["info"] == {"Cargo Run": {"n": 2}} and r["exact"] == {}
    r = c.lookup([], ["junk", 7, ident + "x", ident.upper(), "0" * 8 + ident[8:]])
    assert list(r["exact"]) == [ident] and r["info"] == {}
    many = ["%08d-0000-4000-8000-000000000000" % n for n in range(ci.MAX_ASK)]
    assert c.lookup([], many + [ident])["exact"] == {} and c.lookup([], ["x"] * 30 + [ident])["exact"]
    with zipfile.ZipFile(root / "old.zip", "w") as z:
        z.writestr("x", b"x")
    (root / "contractinfo.json").write_text(json.dumps({"fp": ci.fingerprint(str(root / "Data.p4k")), "data": {"exact": {}, "patterns": []}}), encoding="utf-8")
    old = ci.ContractInfo(lambda: str(root), str(root), lambda g, a: data)
    assert old.lookup(["t"])["state"] == "building"                                        # the shape without ids is rebuilt


def test_loader_builds_once_caches_and_answers_without_blocking():
    root = pathlib.Path(tempfile.mkdtemp())
    game, data = root / "game", root / "data"
    game.mkdir(), data.mkdir()
    with zipfile.ZipFile(game / "Data.p4k", "w") as z:
        z.writestr("x", b"x")
    calls = []

    def builder(g, a):
        calls.append(a)
        time.sleep(0.15)
        return {"exact": {"cargo run": {"n": 1, "rep": [5, 5]}}, "patterns": [], "ids": {}, "facts": [], "pools": []}
    c = ci.ContractInfo(lambda: str(game), str(data), builder)
    first = c.lookup(["Cargo Run"])
    assert first["state"] == "building" and first["info"] == {}
    for _ in range(100):
        r = c.lookup(["Cargo Run", "Nope", 7, "x" * 500])
        if r["state"] == "ready":
            break
        time.sleep(0.05)
    assert r["state"] == "ready" and list(r["info"]) == ["Cargo Run"] and r["info"]["Cargo Run"]["rep"] == [5, 5]
    again = ci.ContractInfo(lambda: str(game), str(data), builder)                                     # a fresh start reads the cache file
    assert again.lookup(["Cargo Run"])["state"] == "ready" and len(calls) == 1
    assert json.loads((data / "contractinfo.json").read_text(encoding="utf-8"))["data"]["exact"]
    with zipfile.ZipFile(game / "Data.p4k", "a") as z:                                                 # a game update changes the archive: rebuilt
        z.writestr("y", b"yy")
    assert again.lookup(["Cargo Run"])["state"] == "building"
    nogame = ci.ContractInfo(lambda: None, None, builder)
    assert nogame.lookup(["x"])["state"] == "missing"


def test_a_failing_build_reports_the_error_and_does_not_loop():
    root = pathlib.Path(tempfile.mkdtemp())
    with zipfile.ZipFile(root / "Data.p4k", "w") as z:
        z.writestr("x", b"x")
    n = []

    def boom(g, a):
        n.append(1)
        raise ci.dcb.DcbError("unknown database version")
    c = ci.ContractInfo(lambda: str(root), None, boom)
    c.lookup(["a"])
    for _ in range(100):
        r = c.lookup(["a"])
        if r["state"] == "error":
            break
        time.sleep(0.05)
    assert r["state"] == "error" and "unknown database" in r["message"]
    c.lookup(["a"]), c.lookup(["a"])
    assert len(n) == 1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

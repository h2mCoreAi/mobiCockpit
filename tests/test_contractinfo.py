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
        return {"exact": {"cargo run": {"n": 1, "rep": [5, 5]}}, "patterns": []}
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

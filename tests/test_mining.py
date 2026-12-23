"""cockpit/mining.py on a small made-up database (no game data): place and ore names, deposit shares, refining words, the cache."""
import pathlib
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import mining

NIL = ("ref", 0, "none")


class Db:
    """A stand-in for dcb.DataCore: records are (struct, name, properties); a pointer carries its struct and properties."""

    def __init__(self):
        self.recs = []

    def add(self, struct, name, **props):
        self.recs.append((struct, struct + "." + name, props))
        return ("ref", 0, struct + "." + name)

    def struct_index(self, name):
        return name

    def record_structs(self):
        return [r[0] for r in self.recs]

    def record(self, i):
        return {"struct": self.recs[i][0], "name": self.recs[i][1], "inst": i}

    def guid_index(self):
        return {r[1]: i for i, r in enumerate(self.recs)}

    def inst_off(self, si, ii):
        return ii

    def read(self, si, o):
        return self.recs[o][2]

    def field(self, si, o, name):
        return self.recs[o][2].get(name)

    def pointed(self, ptr):
        return ptr[1]

    def follow(self, ptr):
        return ptr[1], ptr[2]


def ptr(kind, **props):
    return ("ptr", kind, props)


def made_up():
    db = Db()

    def element(cls, key, instability, resistance):
        res = db.add("ResourceType", cls, displayName="@" + key)
        return db.add("MineableElement", cls, resourceType=res, elementInstability=instability, elementResistance=resistance)

    def rock(cls, *parts):
        comp = db.add("MineableComposition", cls, compositionArray=[ptr("Part", mineableElement=e, probability=p) for e, p in parts])
        entity = db.add("EntityClassDefinition", cls, Components=[ptr("MineableParams", composition=comp)])
        return db.add("HarvestablePreset", cls, entityClass=entity)

    iron = element("iron", "res_iron", 50.0, -0.4)
    gold = element("gold", "res_gold", 550.0, 0.5)
    gem = element("gem", "res_gem", 0.0, 0.0)
    junk = element("junk", "res_junk", 1.0, 1.0)
    a = rock("a", (iron, 1.0), (iron, 1.0), (gold, 0.5))
    b = rock("b", (gold, 1.0))
    c = rock("c", (gem, 1.0), (junk, 1.0))

    def entry(preset, weight):
        return ptr("Element", harvestable=preset, harvestableEntityClass=NIL, relativeProbability=weight)

    def provider(name, *groups):
        db.add("HarvestableProviderPreset", name, harvestableGroups=[ptr("Group", groupName=g, groupProbability=6.0, harvestables=list(e))
                                                                     for g, e in groups])

    provider("HPP_Stanton9a", ("SpaceShip_Mineables", [entry(a, 60.0), entry(b, 20.0), entry(NIL, 20.0)]),
             ("FPS_Mineables", [entry(c, 1.0)]), ("Salvage_Wrecks", [entry(b, 1.0)]))
    provider("HPP_Pyro9b", ("SpaceShip_Mineables", [entry(b, 1.0)]))
    provider("HPP_Lagrange_Z", ("SpaceShip_Mineables", [entry(b, 1.0)]))
    db.add("RefiningProcess", "one", processName="@method_one", processDetail="@method_one_details")
    return db


TEXTS = {"res_iron": "Iron (Ore)", "res_gold": "Raw Gold", "res_gem": "Gem", "res_junk": "<= PLACEHOLDER =>", "stanton9a": "Testmoon\xa0",
         "pyro9b_wisp": "Wisp", "pyro9b_wisp_desc": "A moon.", "method_one": "Test Method",
         "method_one_details": "Low Yield // Moderate Cost // Very Fast\\n"}


def test_names():
    assert mining.ore_name("Aluminum (Ore)") == "Aluminum" and mining.ore_name("Raw Ice") == "Ice"
    assert mining.ore_name("Hephaestanite (R)") == "Hephaestanite" and mining.ore_name("Carinite (Pure)") == "Carinite (Pure)"
    assert mining.place_name("X.HPP_Stanton9a", TEXTS) == "Testmoon"
    assert mining.place_name("X.HPP_Pyro9b", TEXTS) == "Wisp"
    assert mining.place_name("X.HPP_Stanton9a_Belt", TEXTS) == "Testmoon belt"
    assert mining.place_name("X.HPP_AaronHalo", {"aaronhalo": "Aaron Halo"}) == "Aaron Halo"
    assert mining.place_name("X.HPP_Lagrange_A", TEXTS) is None and mining.place_name("X.HPP_Stanton8", TEXTS) is None


def test_extract():
    out = mining.extract(made_up(), TEXTS)
    assert [p["place"] for p in out["places"]] == ["Testmoon", "Wisp"]
    here = {(o["name"], o["kind"]): o["chance"] for o in out["places"][0]["ores"]}
    # iron: 60 of 100; gold: 60 * 0.5 + 20; the unreadable deposit still counts; salvage groups and placeholder names are left out
    assert here == {("Iron", "ship"): 0.6, ("Gold", "ship"): 0.5, ("Gem", "fps"): 1.0}
    gold = next(o for o in out["ores"] if o["name"] == "Gold")
    assert gold["instability"] == 550.0 and gold["resistance"] == 0.5
    assert [(p["place"], p["chance"]) for p in gold["places"]] == [("Wisp", 1.0), ("Testmoon", 0.5)]
    assert out["refining"] == [{"name": "Test Method", "speed": "Very Fast", "cost": "Moderate", "yield": "Low"}]
    assert mining.extract(made_up(), dict(TEXTS, method_one_details="Something else"))["refining"] == []


def test_loader():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        game, data = tmp / "game", tmp / "data"
        game.mkdir()
        data.mkdir()
        assert mining.MiningData(lambda: None, data).view() == {"state": "unavailable", "ores": [], "places": [], "refining": []}
        (game / "Data.p4k").write_bytes(b"not a real archive")
        calls = []

        def builder(game_dir, archive):
            calls.append(1)
            return dict(mining.extract(made_up(), TEXTS), v=mining.VERSION, names={})

        def ready(m):
            end = time.time() + 5
            while m.view()["state"] == "loading" and time.time() < end:
                time.sleep(0.01)
            return m.view()

        first = ready(mining.MiningData(lambda: game, data, builder))
        assert first["state"] == "ready" and first["places"] and len(calls) == 1
        assert ready(mining.MiningData(lambda: game, data, builder)) == first and len(calls) == 1        # from the cache
        assert (data / mining.CACHE_NAME).is_file() and [p.name for p in game.iterdir()] == ["Data.p4k"]
        broken = ready(mining.MiningData(lambda: game, None))                                            # the real builder on a damaged archive
        assert broken["state"] == "unavailable" and broken["ores"] == []


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

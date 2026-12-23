"""FPS item facts, the mock's fps block and /api/fps (plain asserts). Run: .venv\\Scripts\\python tests\\test_fpsitems.py"""
import json
import pathlib
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import fpsitems, mock  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402


class Core:
    """A stand-in for dcb.DataCore: a pointer is ("ptr", key), a reference ("ref", 0, guid)."""

    def __init__(self, entities, others):
        self.recs = [{"name": "EntityClassDefinition." + n, "struct": 0, "inst": i} for i, n in enumerate(entities)]
        self.comps = [list(c) for c in entities.values()]
        self.data = {k: v for c in entities.values() for k, v in c.items()}
        self.objs = {("ptr", "%d/%s" % (i, k)): (k, v) for i, c in enumerate(entities.values()) for k, v in c.items()}
        self.others = others                                             # {record name: instance}

    def struct_index(self, name):
        return 0

    def record_structs(self):
        return [0] * len(self.recs) + [1] * len(self.others)

    def record(self, i):
        return self.recs[i] if i < len(self.recs) else {"name": list(self.others)[i - len(self.recs)], "struct": 1, "inst": i - len(self.recs)}

    def guid_index(self):
        return {self.record(i)["name"]: i for i in range(len(self.recs) + len(self.others))}

    def inst_off(self, si, ii):
        return ii

    def field(self, si, o, name):
        return [("ptr", "%d/%s" % (o, k)) for k in self.comps[o]]

    def pointed(self, ptr):
        return ptr[1].split("/")[1]

    def follow(self, ptr):
        return self.objs.get(ptr) if ptr and ptr[0] == "ptr" else None

    def read(self, si, o):
        return list(self.others.values())[o]


def _attach(typ, sub):
    return {"AttachDef": {"Type": "enum:" + typ, "SubType": "enum:" + sub, "Localization": {"Name": "@item_Namex"}}}


def _core():
    ref = lambda n: ("ref", 0, n)                                        # noqa: E731
    core = Core({
        "AA_Rifle": {"SAttachableComponentParams": _attach("WeaponPersonal", "Medium"),
                     "SCItemWeaponComponentParams": {"ammoContainerRecord": ref("EntityClassDefinition.AA_Rifle_mag"),
                                                     "fireActions": [("ptr", "a1"), ("ptr", "a2")]}},
        "AA_Rifle_mag": {"SAttachableComponentParams": _attach("WeaponAttachment", "Magazine"), "SAmmoContainerComponentParams": {"maxAmmoCount": 40}},
        "medgun": {"SAttachableComponentParams": _attach("WeaponPersonal", "Small"), "SCItemWeaponComponentParams": {"fireActions": [("ptr", "h")]}},
        "core": {"SAttachableComponentParams": _attach("Char_Armor_Torso", "Heavy"),
                 "SCItemSuitArmorParams": {"damageResistance": ref("DamageResistanceMacro.Heavy")},
                 "SCItemClothingParams": {"TemperatureResistance": {"MinResistance": -70.0, "MaxResistance": 100.0}}},
        "hat": {"SAttachableComponentParams": _attach("Char_Clothing_Hat", "x")},
    }, {"DamageResistanceMacro.Heavy": {"damageResistance": {"PhysicalResistance": {"Multiplier": 0.6}}}})
    core.objs.update({("ptr", "a1"): ("SWeaponActionFireRapidParams", {"name": "Rapid", "fireRate": 810}),
                      ("ptr", "a2"): ("SWeaponActionFireChargedParams", {"name": "Charge", "weaponAction": ("ptr", "a1")}),
                      ("ptr", "h"): ("SWeaponActionFireHealingBeamParams", {"name": "Heal"})})
    return core


def test_item_facts():
    f = fpsitems.item_facts(_core())
    r = f["aa_rifle"]
    assert (r["fire"], r["rpm"], r["mag"], r["magcls"], r["gun"]) == (["Rapid", "Charge"], 810, 40, "aa_rifle_mag", True), r
    assert f["medgun"]["gun"] is False
    assert (f["core"]["reduction"], f["core"]["tmin"], f["core"]["tmax"], f["core"]["sub"]) == (0.4, -70, 100, "Heavy"), f["core"]
    assert "hat" not in f and "aa_rifle_mag" not in f


def test_loader_never_blocks_and_caches_per_build():
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        (d / "Data.p4k").write_bytes(b"x")
        calls, go = [], threading.Event()

        def builder(game_dir, archive):
            go.wait(5)
            calls.append(1)
            return {"v": fpsitems.VERSION, "names": {}, "items": {"a": {"name": "A"}}}

        one = fpsitems.FpsItems(lambda: d, data_dir=d, builder=builder)
        assert one.facts() == {}                                        # still building
        go.set()
        one._thread.join(5)
        assert one.facts() == {"a": {"name": "A"}} and (d / fpsitems.CACHE_NAME).exists()
        assert fpsitems.FpsItems(lambda: d, data_dir=d, builder=builder).facts() == {"a": {"name": "A"}} and len(calls) == 1
        assert fpsitems.FpsItems(lambda: None, data_dir=d, builder=builder).facts() == {}


def test_mock_block_and_endpoint():
    fake = mock.FakeFps()
    v = fake.view()
    assert v["injuries"] and v["kit"]["known"] and v["kit"]["weapons"] and v["armor"]["reduction"]
    srv = make_server("127.0.0.1", 0, State(), hooks={"fps": lambda changes: fake.clear()})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/api/fps" % srv.server_address[1]

    def post(body, headers=None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers=headers or {}), timeout=3) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    try:
        assert post({"clear": "all"}) == 400 and fake.view()["injuries"]
        assert post({"clear": "injuries"}, {"Origin": "http://elsewhere.example"}) == 403 and fake.view()["injuries"]
        assert post({"clear": "injuries"}) == 200 and fake.view()["injuries"] == []
    finally:
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

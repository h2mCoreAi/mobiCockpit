"""The DataCore reader (cockpit/dcb.py) on a small synthetic file built here (no game file is touched, nothing of CIG's is in the repo):
the layout checks, a ship record read through pointers and inheritance, the refusals (wrong version, truncated, inconsistent tables, loops),
and ship_facts -> shipnames (exact keys, role, career; a missing or unreadable database falls back to the text lookups)."""
import os
import pathlib
import struct
import sys
import tempfile
import threading
import time
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import dcb, gamecache, shipnames  # noqa: E402

STR, STRONG, CLASS, U32 = 0xA, 0x110, 0x10, 8


class Pool:
    def __init__(self):
        self.b, self.at = b"", {}

    def add(self, s):
        if s not in self.at:
            self.at[s] = len(self.b)
            self.b += s.encode("utf-8") + b"\0"
        return self.at[s]


def build_dcb(version=8, loop=False, skew=0):
    """Structs: 0 VehicleComponentParams(4 strings), 1 EntityClassDefinition(parent 3; Components = array of strong pointers), 2 SAttachableComponentParams
    (AttachDef -> 4 SAttachDef -> Localization 5 SLoc(Name)), 3 BaseDef(Flag u32)."""
    A, B = Pool(), Pool()
    n = B.add
    structs = [  # (name, parent, [(prop name, struct, type, conv)])
        ("VehicleComponentParams", -1, [("vehicleName", 0, STR, 0), ("vehicleDescription", 0, STR, 0), ("vehicleRole", 0, STR, 0), ("vehicleCareer", 0, STR, 0)]),
        ("EntityClassDefinition", 3, [("Components", 0, STRONG, 1)]),
        ("SAttachableComponentParams", -1, [("AttachDef", 4, CLASS, 0)]),
        ("BaseDef", 1 if loop else -1, [("Flag", 0, U32, 0)]),
        ("SAttachDef", -1, [("Localization", 5, CLASS, 0)]),
        ("SLoc", -1, [("Name", 0, STR, 0)]),
    ]
    st, pr = b"", b""
    for name, parent, props in structs:
        st += struct.pack("<IiHHI", n(name), parent, len(props), len(pr) // 12, 0)
        for pn, ps, dt, conv in props:
            pr += struct.pack("<IHHHH", n(pn), ps, dt, conv, 0)
    counts = [1, 2, 1, 1, 0, 0]                                                       # instances per struct (4 and 5 only ever live inline)
    maps = b"".join(struct.pack("<II", c, i) for i, c in enumerate(counts))
    veh = struct.pack("<4I", A.add("@vehicle_NameTEST_One"), A.add("@vehicle_DescTEST_One"), A.add("@vehicle_class_light"), A.add("@vehicle_focus_combat"))
    ecd = struct.pack("<III", 7, 1, 0) + struct.pack("<III", 8, 1, 1)                  # Flag (the parent's), then Components (count, first): One -> strong[0]; Vessel -> strong[1]
    att = struct.pack("<I", A.add("@vehicle_NameTEST_Vessel"))                         # AttachDef -> Localization -> Name, all inline
    blob = veh + ecd + att + struct.pack("<I", 9)                                      # then struct 3 (BaseDef): Flag
    strong = struct.pack("<II", 0, 0) + struct.pack("<II", 2, 0)
    recs = b""
    for name, si, inst in (("EntityClassDefinition.TEST_One", 1, 0), ("EntityClassDefinition.TEST_Vessel", 1, 1), ("BaseDef.Other", 3, 0)):
        recs += struct.pack("<IIII16sI", B.add(name), A.add("libs/foundry/records/" + name.lower() + ".xml"), B.add("Tag"), si, bytes(range(16)), inst)
    order = ["bool", "i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64", "f32", "f64", "guid", "str", "loc", "enum", "strong", "weak", "ref", "eopt"]
    cnts = [2 if k == "strong" else 0 for k in order]
    hdr = struct.pack("<30I", 0, version, 0, 0, len(structs), sum(len(s[2]) for s in structs), 0, len(structs), 3, *cnts, len(A.b), len(B.b))
    return hdr + st + pr + maps + recs + strong + A.b + B.b + blob


def test_the_layout_checks_catch_a_wrong_file():
    good = build_dcb()
    dc = dcb.DataCore(good)
    assert dc.version == 8 and dc.n_struct == 6 and dc.n_rec == 3
    for label, bad, why in (("version", build_dcb(version=9), "not supported"), ("truncated", good[:-3], "does not match"), ("short", good[:50], "not a DataCore"),
                            ("loop", build_dcb(loop=True), "inherits from itself")):
        try:
            dcb.DataCore(bad)
            raise AssertionError(label + " was accepted")
        except dcb.DcbError as e:
            assert why in str(e), (label, str(e))
    try:
        dcb.DataCore(good + b"\0")                                                         # trailing bytes: the instance data would not add up
        raise AssertionError("trailing bytes were accepted")
    except dcb.DcbError:
        pass


def test_records_and_values_are_read_through_pointers_and_inheritance():
    dc = dcb.DataCore(build_dcb())
    assert dc.struct_index("EntityClassDefinition") == 1 and dc.struct_index("Nope") is None
    assert dc.record_structs() == [1, 1, 3]
    r = dc.record(0)
    assert r["name"] == "EntityClassDefinition.TEST_One" and r["tag"] == "Tag" and r["struct"] == 1 and r["inst"] == 0
    assert r["guid"] == "07060504-0302-0100-0f0e-0d0c0b0a0908"
    root = dc.read(1, dc.inst_off(1, 0))
    assert root["Flag"] == 7 and list(root) == ["Flag", "Components"]                       # the parent's property comes first
    kind, props = dc.follow(root["Components"][0])
    assert kind == "VehicleComponentParams" and props["vehicleName"] == "@vehicle_NameTEST_One"
    assert dc.follow(("ptr", 99, 0)) is None and dc.follow(("ptr", 0, 5)) is None and dc.follow(None) is None      # bad pointers are empty, not an error
    try:
        dc.inst_off(0, 5)
        raise AssertionError("an instance past its table was reached")
    except dcb.DcbError:
        pass


def test_one_property_can_be_read_without_decoding_the_rest():
    dc = dcb.DataCore(build_dcb())
    o = dc.inst_off(1, 0)
    ptrs = dc.field(1, o, "Components")
    assert dc.field(1, o, "Flag") == 7 and ptrs == dc.read(1, o)["Components"] and dc.field(1, o, "Nope") is None
    assert dc.pointed(ptrs[0]) == "VehicleComponentParams" and dc.pointed(("ptr", 99, 0)) is None and dc.pointed(None) is None


def test_ship_facts_gives_text_keys_for_vehicles_only():
    facts = dcb.ship_facts(dcb.DataCore(build_dcb()))
    assert facts["TEST_One"] == {"name": "@vehicle_NameTEST_One", "desc": "@vehicle_DescTEST_One", "role": "@vehicle_class_light", "career": "@vehicle_focus_combat"}
    assert "Other" not in facts                                                              # not an EntityClassDefinition


INI = "vehicle_NameTEST_One=Test One\nvehicle_NameTEST_One_Mk2=Test One Mk II\nvehicle_class_light=Light Fighter\nvehicle_focus_combat=Combat\nvehicle_class_x=\n"


def game_with_dcb(dcb_bytes):
    root = pathlib.Path(tempfile.mkdtemp())
    with zipfile.ZipFile(root / "Data.p4k", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Data/Localization/english/global.ini", INI.encode("utf-8"))
        if dcb_bytes is not None:
            z.writestr("Data/Game2.dcb", dcb_bytes)
    return root


def test_shipnames_uses_the_database_for_exact_names_and_falls_back_without_it():
    data = shipnames.build(str(game_with_dcb(build_dcb())))
    assert data["ships"]["TEST_One"] == {"name": "Test One", "role": "Light Fighter", "career": "Combat"}
    assert shipnames.resolve(data["names"], "TEST_One", data["ships"]) == {"name": "Test One", "role": "Light Fighter", "career": "Combat", "approx": False}
    assert "TEST_Vessel" not in data["ships"]                                                # its name text does not exist: left out, not invented
    for label, blob in (("no database", None), ("unsupported version", build_dcb(version=9)), ("garbage", b"x" * 500)):
        d = shipnames.build(str(game_with_dcb(blob)))
        assert d["ships"] == {} and d["names"]["test_one"] == "Test One", label                # the text lookups still work
        assert shipnames.resolve(d["names"], "TEST_One_Mk2_Special", d["ships"]) == {"name": "Test One Mk II", "approx": True}


def test_hostile_values_are_refused_not_followed():
    good = build_dcb()
    dc = dcb.DataCore(good)
    dc.tl_b = 3                                                                        # a string pool that ends before the string does: cut there, not at the file's end
    assert len(dc.str_b(dc.structs[0][0])) <= 3
    try:
        dc._array(0, dcb.MAX_ARRAY + 1, 0)
        raise AssertionError("a huge array was read")
    except dcb.DcbError:
        pass


def test_only_one_build_reads_the_database_at_a_time():
    now, most, inner = [], [], dcb.one_at_a_time(lambda: "in")

    @dcb.one_at_a_time
    def build():
        now.append(1)
        most.append(len(now))
        time.sleep(.02)
        now.pop()
        return inner()                                       # a build inside a build does not wait for itself
    out = []
    ts = [threading.Thread(target=lambda: out.append(build())) for _ in range(5)]
    [t.start() for t in ts]
    [t.join(10) for t in ts]
    assert out == ["in"] * 5 and max(most) == 1
    from cockpit import armormesh, contractinfo, fpsitems, mining, textpack
    for f in (armormesh.build_index, contractinfo.build, fpsitems.build, mining.build, shipnames.build, textpack.build):
        assert hasattr(f, "__wrapped__"), f


def test_a_failed_database_read_is_retried_but_an_unknown_one_is_cached():
    root = game_with_dcb(build_dcb())
    real = shipnames._exact

    def boom(*a):
        raise MemoryError("no room")
    shipnames._exact = boom
    try:
        d = shipnames.build(str(root))
    finally:
        shipnames._exact = real
    assert d.get("retry") is True and d["ships"] == {} and d["names"]["test_one"] == "Test One"
    assert "retry" not in shipnames.build(str(game_with_dcb(build_dcb(version=9))))                # an unknown version will not change: cached
    data = pathlib.Path(tempfile.mkdtemp())
    calls = []

    def once(g, a):
        calls.append(1)
        return {"names": {"test_one": "Test One"}, "ships": {}, "retry": len(calls) == 1}
    sn = shipnames.ShipNames(lambda: str(root), data, once)
    sn.lookup(["TEST_One"])
    for _ in range(100):
        if sn.lookup(["TEST_One"])["state"] == "ready":
            break
        time.sleep(0.05)
    assert not (data / shipnames.CACHE_NAME).exists()                                          # not cached after a failed read
    assert sn.lookup(["TEST_One"])["names"]["TEST_One"]["approx"] is False and len(calls) == 1    # still answering from the text lookup
    sn._err_t -= gamecache.RETRY_SECS + 1
    sn.lookup(["TEST_One"])
    for _ in range(100):
        if len(calls) == 2 and sn._state == "ready":
            break
        time.sleep(0.05)
    assert len(calls) == 2 and (data / shipnames.CACHE_NAME).exists()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

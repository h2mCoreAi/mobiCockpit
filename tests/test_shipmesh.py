"""cockpit/shipmesh.py on small made-up files (no game data)."""
import json
import pathlib
import struct
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from cockpit import armormesh, p4k, shipmesh

I = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)


def ivo(chunks):
    head = struct.pack("<4sIII", b"#ivo", 0x900, len(chunks), 16)
    at, table, body = 16 + 16 * len(chunks), b"", b""
    for cid, data in chunks:
        table += struct.pack("<IIQ", cid, 0x900, at + len(body))
        body += data
    return head + table + body


def cga(nodes):
    text = b"".join(n.encode() + b"\0" for n, _, _ in nodes)
    data = struct.pack("<8i", 32, len(nodes), len(nodes), 0, 0, len(text), 0, 0)
    for _, parent, m in nodes:
        rec = bytearray(208)
        struct.pack_into("<12f", rec, 80, *m)
        struct.pack_into("<H", rec, 148, parent)
        data += bytes(rec)
    return ivo([(shipmesh.NODE_CHUNK, data + bytes(32) + text)])


def cgam(parts):
    """parts: [(node, [(x, y, z) in -1..1 units of 10 m])], one triangle per three points."""
    points, subs, index = [], b"", []
    for node, pts in parts:
        first_point, first = len(points), len(index)
        points += pts
        index += list(range(len(pts)))
        subs += struct.pack("<HHIIIIIf3fII", 0, node, first, len(pts), first_point, first_point, len(pts), 0, 0, 0, 0, 0, 0)
    head = bytearray(168)
    struct.pack_into("<IIII", head, 4, 0, len(points), len(index), len(parts))
    struct.pack_into("<6f", head, 48, -10, -10, -10, 10, 10, 10)

    def stream(tag, size, data):
        return struct.pack("<II", tag, size) + data + bytes(-len(data) % 8)

    body = stream(shipmesh.INDEX, 2, struct.pack("<%dH" % len(index), *index))
    body += stream(shipmesh.SHORT, 16, b"".join(struct.pack("<3h10x", *(round(v * 32767) for v in p)) for p in points))
    return ivo([(armormesh.MESH_CHUNK, bytes(head) + subs + body)])


TRI = [(0, 0, 0), (0.5, 0, 0), (0, 0.5, 0)]
TREE = cga([("body", 0xFFFF, I), ("wing", 0, (1, 0, 0, 4, 0, 1, 0, 0, 0, 0, 1, 0)), ("tip", 1, (1, 0, 0, 1, 0, 1, 0, 0, 0, 0, 1, 0)),
            ("cargo_interior", 0, I)])


def test_parts_are_placed_by_their_nodes_and_interior_is_left_out():
    tris = shipmesh.triangles(TREE, cgam([(0, TRI), (2, TRI), (3, TRI)]))
    assert len(tris) == 2, tris
    assert round(tris[0][1][0], 2) == 5.0 and round(tris[1][0][0], 2) == 5.0, tris        # the tip: 4 m from its parent plus 1 m of its own


def test_convert_gives_a_small_mesh():
    blob = shipmesh.convert(TREE, cgam([(0, TRI), (1, TRI)]))
    assert armormesh._valid(blob)
    nv, ni = struct.unpack_from("<II", blob, 4)
    assert nv == 6 and ni == 6
    many = [((i % 200) / 200, (i // 200) / 200, 0) for i in range(3 * 4000)]
    points, index = shipmesh.simplify(shipmesh.triangles(TREE, cgam([(0, many)])), target=500)
    assert 0 < len(points) <= 500 and len(index) % 3 == 0


def test_bad_input_raises_value_error():
    good = cgam([(0, TRI)])
    for a, b in ((b"junk", good), (TREE, b"junk"), (TREE, good[:200]), (TREE, cgam([(3, TRI)])), (ivo([]), good)):
        try:
            shipmesh.convert(a, b)
        except (ValueError, struct.error):
            continue
        raise AssertionError("accepted")


def test_a_ship_goes_from_the_index_to_the_cache_and_armor_goes_first():
    files = {"Data/s.cga": TREE, "Data/s.cgam": cgam([(0, TRI)])}
    assert armormesh.pick_hull(["Objects\\Ships\\s.cga"]) == ("Data/Objects/Ships/s.cga", "ship")
    assert armormesh.mock_lookup("AEGS_Gladius")[0] == "ready"
    real = p4k.find_entries, p4k.read_entry
    p4k.find_entries = lambda path, names: {n: {"name": n, "usize": len(files[n])} for n in names if n in files}
    p4k.read_entry = lambda path, e, limit=0: files[e["name"]]
    try:
        m = armormesh.ArmorMesh(lambda: None, None)
        index = {"ship": ["Data/s.cga", "ship"], "other": ["Data/none.cga", "ship"]}
        m._fp, m._pending = [1], {"ship": 1, "other": 1, "unknown": 1}
        m._make([1], None, index, list(m._pending))
        assert armormesh._valid(m._mem["ship"]) and list(m._pending) == ["other"], m._pending      # one ship a pass
        m._make([1], None, index, list(m._pending))
        assert m._mem["other"] == b"" and not m._pending
    finally:
        p4k.find_entries, p4k.read_entry = real


def at(x=0, y=0, z=0):
    return (1, 0, 0, x, 0, 1, 0, y, 0, 0, 1, z)


HULL = cga([("body", 0xFFFF, I), ("hardpoint_left", 0, at(-4)), ("hardpoint_right", 0, at(4)), ("hardpoint_far", 0, at(500))])
POD = cga([("pod", 0xFFFF, I), ("nozzle", 0, at(0, -2))])


def chr_file(bones):
    """bones: [(name, position)], unrotated."""
    data = struct.pack("<I", len(bones))
    for _, pos in bones:
        data += bytes(12) + struct.pack("<7f", 0, 0, 0, 1, 0, 0, 0) + struct.pack("<7f", 0, 0, 0, 1, *pos)
    return ivo([(shipmesh.BONE_CHUNK, data + b"".join(n.encode() + b"\0" for n, _ in bones))])


def placed(parts, models):
    hull = shipmesh.triangles(HULL, cgam([(0, TRI)]))
    return shipmesh.add_parts(HULL, hull, parts, models.get)[len(hull):]


def test_parts_sit_on_the_node_of_their_port_and_items_on_their_parents():
    models = {"pod": (POD, cgam([(0, TRI)])), "nozzle": (POD, cgam([(0, TRI)])),
              "arm": (chr_file([("BONE_Tip", (0, 3, 0))]), cgam([(3, TRI)]))}      # a skinned mesh: its part numbers are not nodes
    none = [0, 0, 0]
    got = placed([["hardpoint_left", "hardpoint_left", none, "pod", [["nose", "nozzle", [0, 0, 1], "nozzle", []]]],
                  ["hardpoint_right", "hardpoint_right", none, "arm", [["bit", "bone_tip", none, "nozzle", []]]]], models)
    starts = [tuple(round(c, 2) for c in t[0]) for t in got]
    assert starts == [(-4, 0, 0), (-4, -2, 1), (4, 0, 0), (4, 3, 0)], starts


def test_a_part_that_cannot_be_placed_or_read_is_left_out_with_what_is_on_it():
    models = {"pod": (POD, cgam([(0, TRI)])), "junk": (b"junk", b"junk")}
    child = [["x", "nozzle", [0, 0, 0], "pod", []]]
    none = [0, 0, 0]
    for port, path, inside in (("hardpoint_nowhere", "pod", child), ("hardpoint_far", "pod", child), ("hardpoint_left", "junk", child),
                               ("hardpoint_left", "missing", child)):
        assert placed([[port, port, none, path, inside]], models) == [], (port, path)
    assert len(placed([["hardpoint_left", "hardpoint_left", none, "pod", [["x", "gone", none, "pod", []]]]], models)) == 1
    deep = []
    for _ in range(50):                                          # deeper than anything real: stops
        deep = [["x", "nozzle", none, "pod", deep]]
    assert len(placed([["hardpoint_left", "hardpoint_left", none, "pod", deep]], models)) == shipmesh.MAX_DEPTH + 1
    assert len(placed([["hardpoint_left", "hardpoint_left", none, "pod", []]] * 1000, models)) == shipmesh.MAX_PARTS


class Core:
    """Just enough of `dcb.DataCore` for `loadout_parts`: a pointer is ("ptr", struct name, properties)."""

    def __init__(self, records):
        self.records = records

    def record_structs(self):
        return [0] * len(self.records)

    def record(self, i):
        return {"name": "EntityClassDefinition." + self.records[i][0], "struct": 0, "inst": i}

    def inst_off(self, si, i):
        return i

    def field(self, si, i, name):
        return self.records[i][1]

    def pointed(self, p):
        return p[1]

    def follow(self, p):
        return (p[1], p[2]) if isinstance(p, tuple) else None


def ptr(kind, **props):
    return ("ptr", kind, props)


def loadout(*entries):
    return ptr("Manual", entries=[ptr("Entry", itemPortName=port, entityClassName=cls, loadout=inside) for port, cls, inside in entries])


def item(kind, path="", sides=()):
    def geo(p, tags=""):
        return {"Geometry": {"Geometry": {"path": p}}, "Tags": tags}
    g = dict(geo(path), SubGeometry=[ptr("Geo", **geo(p, side)) for side, p in sides])
    return [ptr("SAttachableComponentParams", AttachDef={"Type": "enum:" + kind}), ptr("SGeometryResourceParams", Geometry=g)]


def test_the_loadout_gives_the_outside_items_with_the_side_of_their_port():
    ship = [ptr("SEntityComponentDefaultLoadoutParams", loadout=loadout(
        ("Hardpoint_Thruster_Right", "Thruster", None), ("hardpoint_seat", "Seat", None), ("hardpoint_arm", "Arm", None),
        ("hardpoint_pod_1", "Cargo_Mining_Pod", None), ("hardpoint_stored_pod_1", "Cargo_Mining_Pod_Collapsed", None)))]
    arm = item("ToolArm", "a\\arm.cdf")
    arm.append(ptr("SEntityComponentDefaultLoadoutParams", loadout=loadout(("tool", "Head", None))))        # the item's own default
    arm.append(ptr("SItemPortContainerComponentParams", Ports=[ptr("Port", Name="Tool", AttachmentImplementation=ptr("Bone", Helper={"Helper": {"Name": "BONE_Bit"}}))]))
    records = [("Ship", ship), ("Thruster", item("MainThruster", "t/a.cga", (("left", "t/l.cga"), ("right", "t/r.cga")))), ("Seat", item("Seat", "s.cga")),
               ("Arm", arm), ("Head", item("WeaponMining", "h.cga")), ("Cargo_Mining_Pod", item("Container", "p.cga")),
               ("Cargo_Mining_Pod_Collapsed", item("Container", "c.cga"))]
    got = shipmesh.loadout_parts(shipmesh._Items(Core(records), 0), 0)
    assert [(p[0], p[3]) for p in got] == [("hardpoint_thruster_right", "Data/t/r.cga"), ("hardpoint_arm", "Data/a/arm.cdf"), ("hardpoint_pod_1", "Data/p.cga")], got
    assert got[1][4] == [["tool", "bone_bit", [0.0, 0.0, 0.0], "Data/h.cga", []]], got
    assert shipmesh.part_paths(got) == ["Data/t/r.cga", "Data/a/arm.cdf", "Data/h.cga", "Data/p.cga"]


def test_a_ship_with_parts_reads_their_models_from_the_archive():
    files = {"Data/s.cga": HULL, "Data/s.cgam": cgam([(0, TRI)]), "Data/p.cga": POD, "Data/p.cgam": cgam([(0, TRI)]),
             "Data/a.cdf": b'<CharacterDefinition><Model File="a.chr"/><AttachmentList><Attachment Type="CA_SKIN" Binding="a.skin"/></AttachmentList></CharacterDefinition>',
             "Data/a.chr": chr_file([("root", (0, 0, 0))]), "Data/a.skinm": cgam([(0, TRI)])}
    none = [0, 0, 0]
    parts = [["hardpoint_left", "hardpoint_left", none, "Data/p.cga", []], ["hardpoint_right", "hardpoint_right", none, "Data/a.cdf", []]]
    real = p4k.find_entries, p4k.read_entry
    p4k.find_entries = lambda path, names: {n: {"name": n, "usize": len(files[n])} for n in names if n in files}
    p4k.read_entry = lambda path, e, limit=0: files[e["name"]]
    try:
        m = armormesh.ArmorMesh(lambda: None, None)
        m._fp, m._pending = [1], {"ship": 1}
        m._make([1], None, {"ship": ["Data/s.cga", "ship", parts]}, ["ship"])
        nv, ni = struct.unpack_from("<II", m._mem["ship"], 4)
        assert ni == 9, ni                                       # the hull, the pod and the skinned arm
    finally:
        p4k.find_entries, p4k.read_entry = real


def test_a_weapon_goes_from_the_database_to_a_mesh_with_its_own_bones():
    def port(name, helper, own=""):
        return ptr("Port", Name=name, AttachmentImplementation=ptr("Bone", Helper={"Helper": {"Name": helper, "ItemOffsetHelperName": own}}))
    gun = item("WeaponPersonal", "g.cdf")
    gun.append(ptr("SItemPortContainerComponentParams", Ports=[port("magazine_attach", "MagAttach", "Clip"), port("optics", "sight")]))
    gun.append(ptr("SEntityComponentDefaultLoadoutParams", loadout=loadout(("magazine_attach", "Mag", None), ("optics", "Sight", None), ("nowhere", "Mag", None))))
    legs = item("Char_Armor_Legs")
    legs.append(ptr("SAttachable", model="h/male_v7/legs.skin"))
    legs.append(ptr("SItemPortContainerComponentParams", Ports=[port("wep_sidearm", "wep_sidearm_attach_override", "attach_offset_left_01"), port("medPen_attach_1", "x")]))
    core = Core([("Gun", gun), ("Mag", item("WeaponAttachment", "mag.cgf")), ("Sight", item("WeaponAttachment", "gone.cgf")), ("Legs", legs)])
    core.struct_index = lambda name: 0
    index = json.loads(json.dumps(armormesh.model_index(core)))                      # as it comes back from the saved file
    assert index["gun"] == ["Data/g.cdf", "gun", [["magattach", [0.0, 0.0, 0.0], "clip", "Data/mag.cgf"], ["sight", [0.0, 0.0, 0.0], "", "Data/gone.cgf"]]], index["gun"]
    assert index["legs"][2] == {"wep_sidearm": ["wep_sidearm_attach_override", [0.0, 0.0, 0.0], "attach_offset_left_01"]}, index["legs"]
    listed = """<CharacterDefinition><Model File="%s"/><AttachmentList><Attachment Type="CA_SKIN" Binding="parts.skin"/>
        <Attachment Type="CA_BONE" Binding="body.cgf" BoneName="Root"/><Attachment Type="CA_BONE" Binding="broken.cgf" BoneName="Root"/>
        <Attachment Type="CA_BONE" Binding="x/ammo/b.cgf" BoneName="Root"/></AttachmentList></CharacterDefinition>"""
    small = [(0, 0, 0), (0.02, 0, 0), (0, 0.02, 0)]                                      # in units of 10 m
    bones = [("root", (0, 1, 0)), ("magattach", (0, 0, 2)), ("attach_offset_left_01", (0.1, 0, 0)), ("sight", (0, 0, 0))]
    files = {"Data/g.cdf": (listed % "g.chr").encode(), "Data/g.chr": chr_file(bones), "Data/parts.skinm": cgam([(0, small)]),
             "Data/body.cgf": cga([("bracket", 0xFFFF, I)]), "Data/body.cgfm": cgam([(0, small)]), "Data/broken.cgf": b"junk", "Data/broken.cgfm": b"junk",
             "Data/mag.cgf": cga([("mag", 0xFFFF, I), ("clip", 0, at(0, 0, 0.5))]), "Data/mag.cgfm": cgam([(0, small)]),
             "Data/h.cdf": (listed % "h.cga").encode(), "Data/h.cga": cga([("root", 0xFFFF, at(0, 0, 3))]), "Data/h.cgam": cgam([(0, small)])}
    asked, real = [], (p4k.find_entries, p4k.read_entry)

    def find(path, names):
        asked.extend(names)
        return {n: {"name": n, "usize": len(files[n])} for n in names if n in files}
    p4k.find_entries, p4k.read_entry = find, lambda path, e, limit=0: files[e["name"]]
    try:
        m = armormesh.ArmorMesh(lambda: None, None)
        m._fp, m._pending = [1], {"gun": 1, "body_gun": 1, "lost": 1}
        m._make([1], None, {**index, "body_gun": ["Data/h.cdf", "gun", []], "lost": ["Data/lost.cdf", "gun", []]}, list(m._pending))
    finally:
        p4k.find_entries, p4k.read_entry = real
    assert "Data/g.chrm" not in asked                                                    # there is none, and looking for it reads the whole list
    assert m._mem["lost"] == b"" and not m._pending

    def lows(blob):
        assert armormesh._valid(blob)
        nv, ni = struct.unpack_from("<II", blob, 4)
        points = [struct.unpack_from("<3f", blob, 12 + 12 * i) for i in range(nv)]
        return ni // 3, {(round(y), round(z, 1)) for _, y, z in points}, json.loads(blob[12 + 13 * nv + 2 * ni:])
    count, places, extra = lows(m._mem["gun"])
    assert count == 3 and places == {(0, 0.0), (1, 0.0), (0, 1.5)}, places            # the skin, the body on its bone, the magazine by its own bone (2 - 0.5)
    assert extra == {"at": {}, "own": {"attach_offset_left_01": [1, 0, 0, 0.1, 0, 1, 0, 0, 0, 0, 1, 0]}}, extra
    assert lows(m._mem["body_gun"])[1] == {(0, 0.0), (0, 3.0)}                            # a body with nodes in place of a skeleton is drawn itself


def test_parent_loop_does_not_hang():
    assert len(shipmesh.world([("a", 1, I), ("b", 0, I)])) == 2


for name, fn in list(globals().items()):
    if name.startswith("test_"):
        fn()
print("ok")

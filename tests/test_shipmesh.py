"""cockpit/shipmesh.py on small made-up files (no game data)."""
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


def test_parent_loop_does_not_hang():
    assert len(shipmesh.world([("a", 1, I), ("b", 0, I)])) == 2


for name, fn in list(globals().items()):
    if name.startswith("test_"):
        fn()
print("ok")

"""Armor meshes (docs/ARMOR3D_CONTRACT.md; rule 2, H1: files on disk only): reading made-up `#ivo` skin and backpack files, where the backpack goes,
bad input, the model choice, the cached background loader, the --mock solids and the GET-only endpoint. No game data is used: every byte is made here."""
import json
import math
import os
import pathlib
import struct
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import armormesh, mock, shipmesh, wornmesh  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402

PTS = [(0.0, 0.1, 1.7), (-0.1, 0.0, 1.6), (0.1, 0.0, 1.6)]
BOX = (-0.2, -0.3, 0.0, 0.2, 0.3, 0.2)                       # centre (0, 0, 0.1)


TURN = (0.0, 0.0, 0.0, 1.0)


def bone_file(bones):
    """A `.skin`'s bone list: (name, parent, position), none of them turned."""
    body = struct.pack("<I", len(bones)) + b"".join(struct.pack("<IIi7f7f", 0, 0, up, *TURN, 0, 0, 0, *TURN, *at) for _, up, at in bones)
    body += b"\0".join(name.encode() for name, _, _ in bones) + b"\0"
    return b"#ivo" + struct.pack("<III", 0x900, 1, 16) + struct.pack("<IIQ", shipmesh.BONE_CHUNK, 0x900, 32) + body


def node_file(nodes):
    """A `.cga`'s node list: (name, position), all without a parent, none turned."""
    names = b"\0".join(n.encode() for n, _ in nodes) + b"\0"
    body = struct.pack("<6i8x", 32, len(nodes), 0, 0, 0, len(names))
    for _, (x, y, z) in nodes:
        body += bytes(80) + struct.pack("<12f", 1, 0, 0, x, 0, 1, 0, y, 0, 0, 1, z) + bytes(20) + struct.pack("<H", 0xFFFF) + bytes(58)
    return b"#ivo" + struct.pack("<III", 0x900, 1, 16) + struct.pack("<IIQ", shipmesh.NODE_CHUNK, 0x900, 32) + body + bytes(32) + names


SKIN = bone_file([("world", -1, (0, 0, 0)), ("head", 0, (0, 0, 1.6)), ("leftarm", 0, wornmesh.SHOULDER), ("leftforearm", 2, wornmesh.ELBOW),
                  ("LeftHand", 3, wornmesh.WRIST), ("wep_sidearm_attach_override", 0, (0.2, 0.0, 0.9)), ("mobiglas_attach", 4, wornmesh.WRIST)])
PACK = node_file([("root", (0, 0, 0)), ("backpack_attach_1_loc", (0, 0, 0.1)), ("wep_stocked_attach_2_override", (0.1, 0.2, 0.3))])


def ivo(kind="skin", pts=PTS, idx=(0, 1, 2), box=BOX, version=0x900, chunk=armormesh.MESH_CHUNK, nv=None, ni=None, hung=1):
    """A small #ivo file: header, a chunk table with one mesh chunk, its counts and boxes, then the index and point streams."""
    nv, ni = len(pts) if nv is None else nv, len(idx) if ni is None else ni
    mesh = struct.pack("<IIIIII", 0, 4, nv, ni, 1, 0) + struct.pack("<6f", -9, -9, -9, 9, 9, 9) + struct.pack("<6f", *box)
    mesh += struct.pack("<II", *armormesh.INDEX_STREAM) + struct.pack("<%dH" % len(idx), *idx)
    if kind == "skin":
        mesh += struct.pack("<II", *armormesh.SKIN_STREAM) + b"".join(struct.pack("<3f8x", *p) for p in pts)
        mesh += struct.pack("<II", 0x677C7B23, 12) + struct.pack("<4H4B", hung, 0, 0, 0, 255, 0, 0, 0) * len(pts)
    else:
        mesh += struct.pack("<II", *armormesh.CGA_STREAM) + b"".join(struct.pack("<4h8x", *p, 32767) for p in pts)
    head = b"#ivo" + struct.pack("<III", version, 1, 16)
    return head + struct.pack("<IIQ", chunk, 0x900, 32) + mesh


def read_mesh(blob):
    assert armormesh._valid(blob) and blob[:4] == b"MCM2"
    nv, ni = struct.unpack_from("<II", blob, 4)
    pos = [struct.unpack_from("<3f", blob, 12 + 12 * i) for i in range(nv)]
    return pos, list(struct.unpack_from("<%dH" % ni, blob, 12 + 12 * nv))


def extra(blob):
    """(the body part of each point, the places)"""
    nv, ni = struct.unpack_from("<II", blob, 4)
    end = 12 + 12 * nv + 2 * ni
    return list(blob[end:end + nv]), json.loads(blob[end + nv:])


def convert(data, kind="skin", ports=None):
    return armormesh.convert(data, kind, PACK if kind == "cga" else SKIN, ports)


def close(a, b):
    return all(abs(x - y) < 1e-4 for p, q in zip(a, b) for x, y in zip(p, q)) and len(a) == len(b)


def refused(data, kind="skin"):
    try:
        convert(data, kind)
    except (ValueError, struct.error):
        return True
    return False


def test_a_skin_file_keeps_its_points_and_triangles():
    pos, idx = read_mesh(convert(ivo()))
    assert close(pos, PTS) and idx == [0, 1, 2]


def test_the_arms_hang_down_and_what_hangs_on_them_follows():
    pos, _ = read_mesh(convert(ivo(pts=[wornmesh.SHOULDER, wornmesh.ELBOW, wornmesh.WRIST], hung=4)))
    parts, _ = extra(convert(ivo(pts=[wornmesh.SHOULDER, wornmesh.ELBOW, wornmesh.WRIST], hung=4)))
    assert parts == [2, 2, 2]                                                             # the left arm, also below the hips
    hand = pos[2]
    assert hand[2] < 1.0 and -0.35 < hand[0] < -0.2                                       # beside the hip; the model holds it at 1.24, 0.6 out
    for m in wornmesh.ARMS.values():                                                      # a turn, never a stretch
        assert all(abs(sum(m[4 * r + a] * m[4 * r + b] for r in range(3)) - (a == b)) < 1e-6 for a in range(3) for b in range(3))
    left, right = wornmesh.ARMS["leftforearm"], wornmesh.ARMS["rightforearm"]
    a, b = wornmesh._apply(left, wornmesh.WRIST), wornmesh._apply(right, (-wornmesh.WRIST[0], *wornmesh.WRIST[1:]))
    assert close([a], [(-b[0], b[1], b[2])])                                              # both sides alike
    elbow = wornmesh._apply(left, wornmesh.ELBOW), wornmesh._apply(wornmesh.ARMS["leftarm"], wornmesh.ELBOW)
    assert close([elbow[0]], [elbow[1]])                                                  # the arm does not come apart at the elbow
    assert extra(convert(ivo(hung=0)))[0] == [1, 1, 1] and extra(convert(ivo()))[0] == [0, 0, 0]
    assert refused(ivo(hung=7))                                                           # a bone the file does not have


def test_a_piece_says_where_things_are_carried():
    ports = {"wep_sidearm": ("wep_sidearm_attach_override", [0, 0, 0.1], "attach_offset_left_01"), "wep_stocked_2": ("not_there", [0, 0, 0], "")}
    at = extra(convert(ivo(), ports=ports))[1]["at"]
    assert at == {"wep_sidearm": ["attach_offset_left_01", [1, 0, 0, 0.2, 0, 1, 0, 0, 0, 0, 1, 1.0]]}
    got = extra(convert(ivo("cga", pts=[(0, 0, 0)] * 3), "cga", {"wep_stocked_2": ("wep_stocked_attach_2_override", [0, 0, 0], "")}))[1]
    assert got["at"]["wep_stocked_2"][1][3::4] == [0.1, 0.2, 0.3] and list(got["own"]) == ["backpack_attach_1_loc"]
    m = (0, -1, 0, 0.3, 1, 0, 0, -0.2, 0, 0, 1, 0.5)
    assert close([wornmesh._apply(wornmesh._inverse(m), wornmesh._apply(m, (1, 2, 3)))], [(1, 2, 3)])


def test_the_backpack_is_an_offset_from_the_second_box_in_its_own_space():
    q = [(0, 0, 0), (3277, 6553, -1638), (-3277, 0, 0)]                                  # metres * 32767 from the box centre
    pos, _ = read_mesh(convert(ivo("cga", pts=q), "cga"))
    local = [(x / 32767, y / 32767, 0.1 + z / 32767) for x, y, z in q]
    assert close(pos, local)


def test_bad_input_is_refused_not_crashed_on():
    good = ivo()
    for bad in (b"", b"#ivo", b"junk" + good[4:], ivo(version=0x901), ivo(chunk=1), ivo(idx=(0, 1, 3)), ivo(idx=(0, 1)),
                ivo(nv=0), ivo(nv=70000), ivo(nv=4000), ivo(ni=3000000), ivo(ni=300), ivo(pts=[(math.nan, 0, 0)] + PTS[1:]),
                ivo(pts=[(500.0, 0, 0)] + PTS[1:]), good[:8] + struct.pack("<II", 1000000, 16) + good[16:]):
        assert refused(bad), bad[:40]
    for n in range(len(good) - 8):                                                    # cut anywhere before the last point's data
        assert refused(good[:n]), n
    cga = ivo("cga", pts=[(0, 0, 0)] * 3)
    assert not refused(cga, "cga")
    assert refused(ivo("cga", pts=[(0, 0, 0)] * 3, box=(math.inf, 0, 0, 1, 1, 1)), "cga")
    assert refused(ivo("cga", pts=[(0, 0, 0)] * 3, box=(1, 0, 0, -1, 1, 1)), "cga")
    assert refused(good, "cga") and refused(cga, "skin") and refused(good, "other")


def test_the_male_skin_is_chosen_else_the_cga():
    skin = "Objects/h/female_v2/f_x.skin", "Objects/h/male_v7/m_x.skin"
    assert armormesh.pick_model(skin) == ("Data/Objects/h/male_v7/m_x.skinm", "skin")
    assert armormesh.pick_model(["Objects\\pack\\x_prop.cga", "Objects/crate/x.cga", "Objects\\pack\\x.cga"]) == ("Data/Objects/pack/x.cgam", "cga")
    assert armormesh.pick_model(["Objects/h/female_v2/f_x.skin", "a.mtl"]) is None
    assert armormesh.mock_lookup("_head")[0] == armormesh.mock_lookup("_body")[0] == "ready"      # shown without a helmet, without an undersuit
    assert armormesh.pick_model(["Objects/h/female_v7/f_x.skin"]) is None                 # "male_v7" is inside "female_v7": not a match


def game(files):
    root = pathlib.Path(tempfile.mkdtemp())
    with zipfile.ZipFile(root / "Data.p4k", "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return root


FILES = {"Data/m/a.skin": SKIN, "Data/m/bad.skin": SKIN, "Data/m/b.cga": PACK, "Data/m/a.skinm": ivo(), "Data/m/bad.skinm": b"#ivo broken", "Data/m/b.cgam": ivo("cga", pts=[(0, 0, 0)] * 3)}
INDEX = {"helm_a": ["Data/m/a.skinm", "skin"], "helm_bad": ["Data/m/bad.skinm", "skin"], "helm_gone": ["Data/m/gone.skinm", "skin"], "pack_b": ["Data/m/b.cgam", "cga"]}


def wait(mesh, cls):
    for _ in range(200):
        got = mesh.lookup(cls)
        if got[0] != "building":
            return got
        time.sleep(0.02)
    raise AssertionError("never finished")


def test_meshes_and_misses_are_cached_and_made_again_when_the_archive_changes():
    root, data, calls = game(FILES), pathlib.Path(tempfile.mkdtemp()), []

    def indexer(archive):
        calls.append(1)
        return dict(INDEX)

    m = armormesh.ArmorMesh(lambda: root, data_dir=data, indexer=indexer)
    assert m.lookup("Helm_A")[0] == "building"
    state, blob = wait(m, "Helm_A")
    assert state == "ready" and close(read_mesh(blob)[0], PTS)
    assert wait(m, "pack_b")[0] == "ready"
    for miss in ("helm_bad", "helm_gone", "not_in_the_game"):
        assert wait(m, miss) == ("none", None), miss
    kept = data / "meshes"
    assert (kept / "helm_a.bin").read_bytes() == blob and (kept / "helm_bad.bin").read_bytes() == b""
    assert not (kept / "not_in_the_game.bin").exists()                                  # names the game does not know leave nothing behind
    assert sorted(p.name for p in root.iterdir()) == ["Data.p4k"]                        # nothing written to the game folder
    again = armormesh.ArmorMesh(lambda: root, data_dir=data, indexer=indexer)
    assert again.lookup("helm_a") == ("ready", blob) and again.lookup("helm_bad") == ("none", None) and len(calls) == 1
    assert "_body" not in INDEX and again._index["_body"] == armormesh.BODY_MODEL         # an index saved by an older version learns the bare body without a rebuild
    (kept / "helm_a.bin").write_bytes(blob[:20])                                         # a cut cache file is made again
    assert wait(again, "helm_a") == ("ready", blob)
    st = os.stat(root / "Data.p4k")
    os.utime(root / "Data.p4k", ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
    assert again.lookup("helm_a")[0] == "building"
    assert wait(again, "helm_a") == ("ready", blob) and len(calls) == 2 and not (kept / "helm_bad.bin").exists()


def test_no_game_bad_names_and_failures_answer_none_and_nothing_is_raised():
    assert armormesh.ArmorMesh(lambda: None).lookup("helm_a") == ("none", None)
    assert armormesh.ArmorMesh(lambda: 1 / 0).lookup("helm_a") == ("none", None)
    root, calls = game(FILES), []

    def broken(archive):
        calls.append(1)
        raise MemoryError()

    m = armormesh.ArmorMesh(lambda: root, data_dir=tempfile.mkdtemp(), indexer=broken)
    for bad in (None, 5, "", "a b", "../x", "helm_a\n", "x" * 97):
        assert m.lookup(bad) == ("none", None), bad
    assert wait(m, "helm_a") == ("none", None) and m.lookup("pack_b") == ("none", None) and len(calls) == 1      # not asked again at once
    nodir = armormesh.ArmorMesh(lambda: root, indexer=lambda a: dict(INDEX))             # no folder: kept in memory
    assert wait(nodir, "helm_a")[0] == "ready" and wait(nodir, "helm_bad") == ("none", None)


def test_the_mock_loadout_has_solids_in_the_right_places():
    found = {}
    for row in mock.FakeFps().loadout():
        state, blob = armormesh.mock_lookup(row["cls"])
        assert state == "ready", row
        pos, idx = read_mesh(blob)
        assert max(idx) < len(pos)
        found[row["port"]] = [(min(p[k] for p in pos), max(p[k] for p in pos)) for k in range(3)]
    assert found["Armor_Helmet"][2][0] > 1.5 and found["Armor_Torso"][2][1] < 1.65
    assert found["Armor_Arms"][0][0] < -0.3 and found["Armor_Arms"][0][1] > 0.3         # both sides, for the left/right colours
    assert found["backpack"][1][1] < 0 and abs(found["Armor_Undersuit"][2][0]) < 0.1
    places = extra(armormesh.mock_lookup("demo_backpack_01")[1])[1]["at"]
    assert {"wep_stocked_2", "wep_stocked_3"} <= set(places) and {"wep_sidearm", "wep_stocked_2"} <= set(found)
    assert armormesh.mock_lookup("demo_legs_01")[0] == "ready"
    for other in ("rrs_specialist_heavy_core_01", "demo_thing", "demo_core\n", None):
        assert armormesh.mock_lookup(other) == ("none", None), other


def test_the_bare_figure_is_asked_for_until_it_is_there():
    asked, stop = [], threading.Event()

    def lookup(cls):
        asked.append(cls)
        return ("ready", b"x") if asked.count(cls) > (1 if cls == "_head" else 2) else ("none", None)
    armormesh.warm(lookup, stop, pause=0.001)
    assert asked.count("_head") == 2 and asked.count("_body") == 3
    stop.set()
    asked.clear()
    armormesh.warm(lambda c: asked.append(c) or ("none", None), stop)
    assert len(asked) == 2                                                               # the app is closing: no second round


def test_the_page_has_no_drawn_figure():
    page = (pathlib.Path(__file__).resolve().parents[1] / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    code = page[page.index("const FIG_PARTS"):page.index("function footFps")]
    assert "<svg" not in code and "<polygon" not in code, "owner, 2026-12-24: the drawn figure never comes back"


def test_the_bare_scene_wears_and_carries_nothing_but_is_known():
    bare = mock.FakeFps("bare")
    assert bare.loadout() == [] and bare.view()["kit"]["known"] and not bare.view()["kit"]["weapons"] and "missing" not in bare.view()


def get(port, path, method="GET"):
    try:
        with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), method=method, data=b"{}" if method == "POST" else None), timeout=5) as r:
            return r.status, r.headers["Content-Type"], r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers["Content-Type"], e.read()


def serve(port, hooks):
    srv = make_server("127.0.0.1", port, State(), hooks=hooks)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_the_endpoint_answers_as_the_contract_says():
    states = {"ready_one": ("ready", b"MCM1xyz"), "slow_one": ("building", None), "no_one": ("none", None)}
    srv = serve(8793, {"mesh": states.__getitem__})
    try:
        assert get(8793, "/api/mesh?c=ready_one") == (200, "application/octet-stream", b"MCM1xyz")
        for cls, code, state in (("slow_one", 202, "building"), ("no_one", 404, "none"), ("..%2Fx", 404, "none"), ("x%0A", 404, "none"), ("", 404, "none")):
            got = get(8793, "/api/mesh?c=" + cls)
            assert (got[0], json.loads(got[2])) == (code, {"state": state}), cls
        assert get(8793, "/api/mesh?c=ready_one", "POST")[0] == 404                        # read-only
    finally:
        srv.shutdown()
        srv.server_close()
    srv = serve(8794, {})                                                                # no game to read
    try:
        got = get(8794, "/api/mesh?c=ready_one")
        assert (got[0], json.loads(got[2])) == (404, {"state": "none"})
    finally:
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all tests passed")

"""A ship's hull from the player's own `Data.p4k`, for the Flight tab (docs/ARMOR3D_CONTRACT.md, "Ships"). Same rules as `armormesh`.

A hull is one big mesh in `<ship>.cgam` whose parts (submeshes) hang on the node tree in `<ship>.cga`: a part's points are int16 in one box, placed by its
node's matrix and its parents'. The big outside items (engines, thrusters, guns, turrets, mining arm, pods) are separate models: the ship's default loadout in
the database names them and the port each sits in, and each goes on the node of that name (`loadout_parts`, `add_parts`). Interior fittings are left out, and
the points are merged on a grid until the mesh is small enough to send.
"""
import struct

from . import armormesh as am

NODE_CHUNK = 0x70697FDA
BONE_CHUNK = 0xC2011111                       # the skeleton of a `.chr`
INDEX, SHORT, FLOATS = 0xEECDC168, 0xB3A70D5E, 0x91329AE9
STREAMS = {INDEX, SHORT, FLOATS, 0x9CF3F615, 0x38A581FE, 0xB95E9A1B, 0xEE057252, 0x677C7B23, 0x6ECA3708, 0xD9EED421}
# Every stream id seen in the game's own meshes; only the three named ones are used, the others are stepped over. An id that a patch adds ends the walk
# there: if a named stream comes after it, _mesh says "a stream is missing" and the id has to be added here.
INSIDE = ("interior", "rack", "cage", "button", "piston", "pinventory", "jumpdrive", "shieldgen", "cooler", "ladder")      # part names never seen from outside
MAX_VERTS, MAX_TRIS, MAX_NODES, MAX_SUBS = 3_000_000, 3_000_000, 4096, 8192
TARGET = 30000                                # points sent at most
MAX_SIZE = 2000.0                             # metres
ONE = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)

# item types that are seen from outside (AttachDef.Type); a `Container` counts only when it is a cargo or mining pod
EXTERNAL = {"mainthruster", "manneuverthruster", "turret", "turretbase", "utilityturret", "weapongun", "weaponmining", "weaponmount", "toolarm",
            "missilelauncher", "groundvehiclemissilelauncher", "missile", "bomblauncher", "salvagehead", "tractorbeam", "towingbeam", "externalfueltank",
            "attachedpart", "module"}
MAX_PARTS = 200                               # items on one ship
MAX_DEPTH = 5                                 # items inside items
MAX_PART_BYTES = 160 * 1024 * 1024            # all of one ship's part models together
MARGIN = 4.0                                  # metres an item's mounting point may lie outside what is already there


def _mul(q, m):
    """3x4 matrix `q` applied after `m`."""
    return tuple(sum(q[4 * r + k] * m[4 * k + c] for k in range(3)) + (q[4 * r + 3] if c == 3 else 0) for r in range(3) for c in range(4))


def _chunks(data):
    n = len(data)
    if n < 16 or data[:4] != b"#ivo":
        raise ValueError("not an #ivo file")
    version, count, table = struct.unpack_from("<III", data, 4)
    if version != 0x900 or not 0 < count <= am.MAX_CHUNKS or table + 16 * count > n:
        raise ValueError("unknown #ivo version or bad chunk table")
    return {struct.unpack_from("<I", data, table + 16 * k)[0]: struct.unpack_from("<Q", data, table + 16 * k + 8)[0] for k in range(count)}


def nodes(data):
    """[(name, parent, 3x4 matrix)] of a `.cga`."""
    at = _chunks(data).get(NODE_CHUNK)
    if at is None or at + 32 > len(data):
        raise ValueError("no node chunk")
    _, count, _, unknown, materials, size = struct.unpack_from("<6i", data, at)
    if not (0 < count <= MAX_NODES and 0 <= unknown <= 1 << 20 and 0 <= materials <= 1 << 20 and 0 <= size <= 1 << 22):
        raise ValueError("implausible node table")
    text = at + 32 + 208 * count + 32 + 2 * unknown + 2 * materials
    if text + size > len(data):
        raise ValueError("node table runs past the end")
    names = data[text:text + size].split(b"\0")
    out = []
    for i in range(count):
        o = at + 32 + 208 * i
        m = struct.unpack_from("<12f", data, o + 80)
        name = names[i].split(b"\n")[0].decode("utf-8", "replace").lower() if i < len(names) else ""
        out.append((name, struct.unpack_from("<H", data, o + 148)[0], m if any(m) else ONE))
    return out


def bones(data):
    """[(name, no parent, 3x4 matrix in model space)] of a `.chr`: a count, 68 bytes per bone (12 of ids, then its place relative to the parent and in the
    model, each a quaternion x y z w and a position), then the names."""
    at = _chunks(data).get(BONE_CHUNK)
    if at is None or at + 4 > len(data):
        raise ValueError("no bone chunk")
    count = struct.unpack_from("<I", data, at)[0]
    text = at + 4 + 68 * count
    if not 0 < count <= MAX_NODES or text > len(data):
        raise ValueError("implausible bone table")
    names = data[text:text + 128 * count].split(b"\0")
    out = []
    for i in range(count):
        x, y, z, w, a, b, c = struct.unpack_from("<7f", data, at + 4 + 68 * i + 40)
        if not all(abs(v) <= MAX_SIZE for v in (x, y, z, w, a, b, c)):
            raise ValueError("a bone is not a sensible position")
        m = (1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), a,
             2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), b,
             2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y), c)
        out.append((names[i].decode("utf-8", "replace").lower() if i < len(names) else "", 0xFFFF, m))
    return out


def world(tree):
    """Each node's matrix with all its parents applied (a parent loop stops where it closes)."""
    done = {}
    for start in range(len(tree)):
        chain, i = [], start
        while 0 <= i < len(tree) and i not in done and i not in chain:
            chain.append(i)
            i = tree[i][1]
        q = done.get(i)
        for i in reversed(chain):
            m = tree[i][2]
            q = m if q is None else _mul(q, m)
            done[i] = q
    return [done[i] for i in range(len(tree))]


def triangles(cga, cgam):
    """The outside of the hull as [(p, p, p)]."""
    return _mesh(nodes(cga), cgam)


def _mesh(tree, cgam, inside=INSIDE):
    """One mesh file's outside as [(p, p, p)], placed by `tree` (empty for a skinned model: its points are already in place)."""
    mats = world(tree)
    base = _chunks(cgam).get(am.MESH_CHUNK)
    if base is None or base + 168 > len(cgam):
        raise ValueError("no mesh chunk")
    nv, ni, ns = struct.unpack_from("<III", cgam, base + 8)
    extra = struct.unpack_from("<I", cgam, base + 80)[0]
    if not (0 < nv <= MAX_VERTS and 0 < ni <= 3 * MAX_TRIS and 0 < ns <= MAX_SUBS and extra <= 1 << 20):
        raise ValueError("implausible point, index or part count")
    box = struct.unpack_from("<6f", cgam, base + 48)
    if not all(abs(v) <= MAX_SIZE for v in box):
        raise ValueError("bad bounding box")
    mid = [(box[k] + box[k + 3]) / 2 for k in range(3)]
    half = [max(1.0, (box[k + 3] - box[k]) / 2) for k in range(3)]
    at, found = base + 168 + 48 * ns + 4 * extra, {}
    while at + 8 <= len(cgam):
        tag, size = struct.unpack_from("<II", cgam, at)
        if tag == 0:
            at += 4
            continue
        if tag not in STREAMS or not 0 < size <= 64:
            break
        total = size * (ni if tag == INDEX else nv)
        if at + 8 + total > len(cgam):
            raise ValueError("a stream runs past the end")
        found[tag] = (at + 8, size)
        at += 8 + total + (-total) % 8
    if INDEX not in found or (SHORT not in found and FLOATS not in found):
        raise ValueError("a stream is missing")
    start, isize = found[INDEX]
    if isize not in (2, 4):
        raise ValueError("unknown index size")
    index = memoryview(cgam)[start:start + isize * ni].cast("H" if isize == 2 else "I")
    start, psize = found.get(SHORT) or found[FLOATS]
    short = SHORT in found or psize == 16
    out, seen = [], {}
    for s in range(ns):
        _, node, first, count, first_point, page, _ = struct.unpack_from("<HHIIIII", cgam, base + 168 + 48 * s)
        if first + count > ni or count % 3:
            raise ValueError("a part points outside the mesh")
        if node < len(tree) and any(w in tree[node][0] for w in inside):
            continue
        m = mats[node] if node < len(mats) else ONE
        cache = seen.setdefault(node, {})
        corner = []
        for i in index[first:first + count]:
            v = i + page                                          # u16 indices are relative to the part's page
            p = cache.get(v)
            if p is None:
                if v >= nv:
                    raise ValueError("an index points past the last point")
                if short:
                    q = struct.unpack_from("<3h", cgam, start + psize * v)
                    x, y, z = (mid[k] + q[k] / 32767 * half[k] for k in range(3))
                else:
                    x, y, z = struct.unpack_from("<3f", cgam, start + psize * v)
                p = cache[v] = tuple(m[4 * r] * x + m[4 * r + 1] * y + m[4 * r + 2] * z + m[4 * r + 3] for r in range(3))
                if not all(abs(c) <= MAX_SIZE for c in p):
                    raise ValueError("a point is not a sensible position")
            corner.append(p)
            if len(out) > MAX_TRIS:
                raise ValueError("too many triangles")
        out.extend(zip(corner[0::3], corner[1::3], corner[2::3]))
    if not out:
        raise ValueError("nothing to draw")
    return out


def _model_path(core, geo, side):
    """The model of one item's geometry block, taking the left or right variant when the port's name says which."""
    for sub in (geo.get("SubGeometry") or ())[:64]:
        got = core.follow(sub)
        if got and side and side in str(got[1].get("Tags") or "").lower().split():
            geo = got[1]
            break
    path = (((geo.get("Geometry") or {}).get("Geometry") or {}).get("path")) or ""
    path = str(path).replace("\\", "/").lstrip("/")
    if not path.lower().endswith((".cga", ".cgf", ".cdf")):
        return ""
    return path if path.lower().startswith("data/") else "Data/" + path


class _Items:
    """What the assembly needs of the database's entities, each read once."""

    def __init__(self, core, ecd):
        self.core, self.ecd, self.seen = core, ecd, {}
        self.by_class, self.by_guid = {}, None
        for i, si in enumerate(core.record_structs()):
            if si == ecd:
                self.by_class[core.record(i)["name"].split(".", 1)[-1].lower()] = i

    def find(self, entry):
        """The record index a loadout entry names (by class or by reference), or None."""
        name, ref = entry.get("entityClassName"), entry.get("entityClassReference")
        if name:
            return self.by_class.get(str(name).lower())
        if isinstance(ref, tuple) and ref[:1] == ("ref",):
            if self.by_guid is None:
                self.by_guid = self.core.guid_index()
            i = self.by_guid.get(ref[2])
            if i is not None and self.core.record(i)["struct"] == self.ecd:
                return i
        return None

    def get(self, i):
        """{"cls", "type", "geo", "ports": {port: (helper, offset)}, "loadout": pointer} of record `i`."""
        item = self.seen.get(i)
        if item is None:
            core = self.core
            rec = core.record(i)
            item = self.seen[i] = {"cls": rec["name"].split(".", 1)[-1].lower(), "type": "", "geo": {}, "ports": {}, "loadout": None}
            for c in core.field(self.ecd, core.inst_off(self.ecd, rec["inst"]), "Components") or ():
                kind = core.pointed(c)
                if kind == "SEntityComponentDefaultLoadoutParams":
                    item["loadout"] = core.follow(c)[1].get("loadout")
                elif kind == "SAttachableComponentParams":
                    item["type"] = str((core.follow(c)[1].get("AttachDef") or {}).get("Type")).replace("enum:", "").lower()
                elif kind == "SGeometryResourceParams":
                    item["geo"] = core.follow(c)[1].get("Geometry") or {}
                elif kind == "SItemPortContainerComponentParams":
                    for port in (core.follow(c)[1].get("Ports") or ())[:128]:
                        got = core.follow(port)
                        how = got and core.follow(got[1].get("AttachmentImplementation"))
                        helper = how and ((how[1].get("Helper") or {}).get("Helper") or {})
                        if helper:
                            at = (helper.get("Offset") or {}).get("Position") or {}
                            item["ports"][str(got[1].get("Name")).lower()] = (str(helper.get("Name") or "").lower(), [float(at.get(k) or 0) for k in "xyz"])
        return item


def loadout_parts(items, i):
    """The outside items of ship record `i`'s default loadout: [[port, helper, offset, model path or "", parts inside it]]."""
    core, left = items.core, [MAX_PARTS]

    def walk(pointer, ports, depth):
        got = core.follow(pointer)
        out = []
        for raw in (got[1].get("entries") or ())[:256] if got else ():
            found = core.follow(raw)
            entry = found[1] if found else raw
            if not isinstance(entry, dict) or left[0] <= 0:
                continue
            j = items.find(entry)
            if j is None:
                continue
            item = items.get(j)
            kind, cls = item["type"], item["cls"]
            if not (kind in EXTERNAL or kind == "container" and cls.startswith("cargo_") and "pod" in cls and "collapsed" not in cls):
                continue
            left[0] -= 1
            port = str(entry.get("itemPortName") or "").lower()
            helper, offset = ports.get(port, ("", [0.0, 0.0, 0.0]))
            words = port.split("_")
            path = _model_path(core, item["geo"], "left" if "left" in words else "right" if "right" in words else "")
            inside = []
            if depth < MAX_DEPTH:
                own = core.follow(entry.get("loadout"))
                inside = walk(entry.get("loadout") if own and own[1].get("entries") else item["loadout"], item["ports"], depth + 1)
            if path or inside:
                out.append([port, helper or port, offset, path, inside])
        return out

    ship = items.get(i)
    return walk(ship["loadout"], ship["ports"], 0)


def part_paths(parts, depth=0):
    """Every model path named in a parts list (which comes from a saved file: bounded here too)."""
    out = []
    for p in parts[:MAX_PARTS] if depth <= MAX_DEPTH else ():
        if p[3]:
            out.append(p[3])
        out += part_paths(p[4], depth + 1)
    return out[:MAX_PARTS]


def _thin(tris, cell):
    """An item's points snapped to the first one in each `cell`-sized box, flat and doubled triangles dropped: items carry far more detail than the sent
    mesh can show, and keeping it all costs seconds and hits `MAX_TRIS`."""
    first, faces = {}, {}
    for t in tris:
        keys = tuple((int(p[0] // cell), int(p[1] // cell), int(p[2] // cell)) for p in t)
        if keys[0] != keys[1] != keys[2] != keys[0]:
            faces.setdefault(frozenset(keys), tuple(first.setdefault(k, p) for k, p in zip(keys, t)))
    return list(faces.values())


def add_parts(cga, tris, parts, load):
    """`tris` (the hull's) with every item of `parts` that can be placed added. `load(path)` gives (`.cga`, mesh) bytes, (`.chr`, mesh) for a skinned
    model, or None. An item sits on the node or bone named by its port's helper (or the port itself): the hull's for the ship's own ports, else its
    parent's. One that has no such node, lies far outside the ship or cannot be read is left out, with everything on it."""
    def named(tree, base):
        out = {}
        for (name, _, _), m in zip(tree, world(tree)):
            out.setdefault(name, _mul(base, m))
        return out

    hull = named(nodes(cga), ONE)
    lo = [min(p[k] for t in tris for p in t) for k in range(3)]
    hi = [max(p[k] for t in tris for p in t) for k in range(3)]
    out, cache, left, size = list(tris), {}, [MAX_PARTS], [0]
    cell = max(hi[k] - lo[k] for k in range(3)) / 250 or 0.01      # a little finer than `simplify`'s finest grid

    def read(path):
        if path not in cache:
            cache[path] = None
            try:
                got = load(path)
                if got:
                    size[0] += len(got[1])
                    if size[0] <= MAX_PART_BYTES:
                        skinned = BONE_CHUNK in _chunks(got[0])      # its points are already in model space; the bones only place what is on it
                        tree = bones(got[0]) if skinned else nodes(got[0])
                        cache[path] = (tree, _thin(_mesh([] if skinned else tree, got[1]), cell))
            except (ValueError, struct.error, TypeError, IndexError):
                pass
        return cache[path]

    def walk(parts, own, depth):
        for port, helper, offset, path, inside in parts[:MAX_PARTS] if depth <= MAX_DEPTH else ():
            if left[0] <= 0:
                return
            table = hull if own is None else own
            m = table.get(helper) or table.get(port)
            if m is None:
                continue
            m = _mul(m, (1, 0, 0, offset[0], 0, 1, 0, offset[1], 0, 0, 1, offset[2]))
            if not all(lo[k] - MARGIN <= m[4 * k + 3] <= hi[k] + MARGIN for k in range(3)):
                continue
            left[0] -= 1
            below = None                                     # an item without a model of its own: what is on it uses the hull's nodes
            if path:
                got = read(path)
                if got is None or len(out) + len(got[1]) > MAX_TRIS:
                    continue
                moved = [tuple(tuple(m[4 * r] * p[0] + m[4 * r + 1] * p[1] + m[4 * r + 2] * p[2] + m[4 * r + 3] for r in range(3)) for p in t) for t in got[1]]
                if not all(abs(c) <= MAX_SIZE for t in moved for p in t for c in p):
                    continue
                for t in moved:
                    for p in t:
                        for k in range(3):
                            lo[k], hi[k] = min(lo[k], p[k]), max(hi[k], p[k])
                out.extend(moved)
                below = named(got[0], m)
            walk(inside, below, depth + 1)

    walk(parts, None, 0)
    return out


def simplify(tris, target=TARGET):
    """Points on a grid merged into their average, finer to coarser until at most `target` points are left."""
    lo = [min(p[k] for t in tris for p in t) for k in range(3)]
    size = max(max(p[k] for t in tris for p in t) - lo[k] for k in range(3)) or 1.0
    steps = 220
    while True:
        cell = size / steps
        ids, sums, faces = {}, [], {}
        for t in tris:
            f = []
            for p in t:
                key = (int((p[0] - lo[0]) / cell), int((p[1] - lo[1]) / cell), int((p[2] - lo[2]) / cell))
                i = ids.get(key)
                if i is None:
                    i = ids[key] = len(sums)
                    sums.append([0.0, 0.0, 0.0, 0])
                s = sums[i]
                s[0] += p[0]; s[1] += p[1]; s[2] += p[2]; s[3] += 1
                f.append(i)
            if f[0] != f[1] and f[1] != f[2] and f[0] != f[2]:
                faces.setdefault(frozenset(f), f)
        if len(sums) <= target or steps <= 20:
            break
        steps = int(steps * 0.75)
    if len(sums) > am.MAX_POINTS or not faces:
        raise ValueError("the hull could not be made small enough")
    return [(s[0] / s[3], s[1] / s[3], s[2] / s[3]) for s in sums], [i for f in faces.values() for i in f]


def convert(cga, cgam, parts=(), load=None):
    """The mesh bytes (`MCM1`) of one hull and its outside items. ValueError for anything unexpected in the hull itself."""
    tris = triangles(cga, cgam)
    if parts:
        tris = add_parts(cga, tris, list(parts), load)
    return am.pack(*simplify(tris))

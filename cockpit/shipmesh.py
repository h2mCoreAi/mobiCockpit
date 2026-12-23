"""A ship's hull from the player's own `Data.p4k`, for the Flight tab (docs/ARMOR3D_CONTRACT.md, "Ships"). Same rules as `armormesh`.

A hull is one big mesh in `<ship>.cgam` whose parts (submeshes) hang on the node tree in `<ship>.cga`: a part's points are int16 in one box, placed by its
node's matrix and its parents'. Interior fittings are left out, and the points are merged on a grid until the mesh is small enough to send.
"""
import struct

from . import armormesh as am

NODE_CHUNK = 0x70697FDA
INDEX, SHORT, FLOATS = 0xEECDC168, 0xB3A70D5E, 0x91329AE9
STREAMS = {INDEX, SHORT, FLOATS, 0x9CF3F615, 0x38A581FE, 0xB95E9A1B, 0xEE057252, 0x677C7B23, 0x6ECA3708, 0xD9EED421}
INSIDE = ("interior", "rack", "cage", "button", "piston", "pinventory", "jumpdrive", "shieldgen", "cooler", "ladder")      # part names never seen from outside
MAX_VERTS, MAX_TRIS, MAX_NODES, MAX_SUBS = 1_500_000, 1_500_000, 4096, 8192
TARGET = 30000                                # points sent at most
MAX_SIZE = 2000.0                             # metres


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
        out.append((name, struct.unpack_from("<H", data, o + 148)[0], m if any(m) else (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)))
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
            q = m if q is None else tuple(sum(q[4 * r + k] * m[4 * k + c] for k in range(3)) + (q[4 * r + 3] if c == 3 else 0) for r in range(3) for c in range(4))
            done[i] = q
    return [done[i] for i in range(len(tree))]


def triangles(cga, cgam):
    """The outside of the hull as [(p, p, p)]."""
    tree = nodes(cga)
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
        if node < len(tree) and any(w in tree[node][0] for w in INSIDE):
            continue
        m = mats[node] if node < len(mats) else (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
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


def convert(cga, cgam):
    """The mesh bytes (`MCM1`) of one hull. ValueError for anything unexpected."""
    return am.pack(*simplify(triangles(cga, cgam)))

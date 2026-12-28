"""The On foot figure's relaxed arms and the weapons it carries (docs/ARMOR3D_CONTRACT.md, "Arms and weapons"). Same rules as `armormesh`: files on disk only.

A worn piece is modelled with the arms held out. Its `.skin` lists the bones it hangs on and its `.skinm` gives each point up to eight of them with weights, so
turning the arm joints turns the points (`pose`). The same bone list holds the places where things are carried (`wep_sidearm_attach_override`), and the
database says for each port which of these it uses and by which bone of its own the carried item hangs there (`ports`). The page puts the two together.
"""
import math
import struct
import xml.etree.ElementTree

from . import cryxml, p4k, shipmesh as sm

WEIGHTS = ((0x6ECA3708, 24, 8), (0x677C7B23, 12, 4))      # (stream id, bytes per point, bones per point): u16 bone numbers, then a u8 weight for each
GUN_TYPE = "weaponpersonal"                   # AttachDef.Type of guns, knives and hand tools
GUN_POINTS = 9000                             # points sent at most for one weapon
MAX_GUN_BYTES = 64 * 1024 * 1024              # all the model files of one weapon together
MAX_GUN_PARTS = 16
CARRY = ("wep_", "utility_attach", "backpack")            # the ports whose items are drawn

# The arms: joint, where it is on the game's standard skeleton (left side; the right one is its mirror image), and where the next bone shall point.
SHOULDER, ELBOW, WRIST = (-0.196, -0.021, 1.502), (-0.449, 0.011, 1.347), (-0.601, 0.229, 1.240)
UPPER, FORE = (-0.20, -0.03, -1.0), (-0.05, 0.20, -1.0)
PARTS = (("head", 0), ("neck", 0), ("leftshoulder", 1), ("rightshoulder", 1), ("leftarm", 2), ("rightarm", 3), ("leftupleg", 4), ("rightupleg", 5))


# ---- 3x4 matrices, rows first ----

def _apply(m, p):
    return tuple(m[4 * r] * p[0] + m[4 * r + 1] * p[1] + m[4 * r + 2] * p[2] + m[4 * r + 3] for r in range(3))


def _unit(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def _between(a, b):
    """The shortest turn that takes direction `a` to `b` (never opposite here), about the origin."""
    a, b = _unit(a), _unit(b)
    x, y, z = a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]
    c = sum(p * q for p, q in zip(a, b))
    k = 1 / (1 + c)
    return (c + k * x * x, k * x * y - z, k * x * z + y, 0, k * x * y + z, c + k * y * y, k * y * z - x, 0, k * x * z - y, k * y * z + x, c + k * z * z, 0)


def _about(m, p):
    """The turn `m` about the point `p` instead of the origin."""
    q = _apply(m, p)
    return tuple(m[i] + (p[i // 4] - q[i // 4] if i % 4 == 3 else 0) for i in range(12))


def _arms():
    """{joint name: the move of everything that hangs on it}."""
    out = {}
    for side, s in (("left", 1), ("right", -1)):
        flip = lambda v: (s * v[0], v[1], v[2])                                        # noqa: B023  (used at once)
        shoulder, elbow, wrist, upper, fore = (flip(v) for v in (SHOULDER, ELBOW, WRIST, UPPER, FORE))
        arm = _about(_between([b - a for a, b in zip(shoulder, elbow)], upper), shoulder)
        at, hand = _apply(arm, elbow), _apply(arm, wrist)
        out[side + "arm"] = arm
        out[side + "forearm"] = sm._mul(_about(_between([b - a for a, b in zip(at, hand)], fore), at), arm)
    return out


ARMS = _arms()


# ---- a worn piece ----

def bones(skin):
    """[(name, parent or -1, 3x4 matrix)] of a `.skin`; a parent always comes before its children."""
    at = sm._chunks(skin).get(sm.BONE_CHUNK)
    out = []
    for i, (name, _, m) in enumerate(sm.bones(skin)):
        up = struct.unpack_from("<i", skin, at + 4 + 68 * i + 8)[0]      # the first bone has -1 here
        out.append((name, up if 0 <= up < i else -1, m))
    return out


def _inherit(tree, own):
    """For every bone the value `own(name)` gives it, else its parent's, else None."""
    out = []
    for name, up, _ in tree:
        got = own(name)
        out.append(got if got is not None else out[up] if up >= 0 else None)
    return out


def _part(name):
    return next((n for word, n in PARTS if name == word), None)


def pose(data, base, positions, tree):
    """(points with the arms down, the body part 0 to 5 of each point). ValueError when the points have no weights we know."""
    n = len(positions)
    for sid, size, per in WEIGHTS:
        at = data.find(struct.pack("<II", sid, size), base)
        if at >= 0 and at + 8 + size * n <= len(data):
            break
    else:
        raise ValueError("no bone weights")
    moves, parts = _inherit(tree, ARMS.get), _inherit(tree, _part)
    read = struct.Struct("<%dH%dB" % (per, per)).unpack_from
    out, where = [], bytearray(n)
    for i, p in enumerate(positions):
        row = read(data, at + 8 + size * i)
        pairs = [(b, w) for b, w in zip(row[:per], row[per:]) if w]
        if not pairs or max(b for b, _ in pairs) >= len(tree):
            raise ValueError("a point hangs on a bone that does not exist")
        part = parts[max(pairs, key=lambda q: q[1])[0]]
        where[i] = 1 if part is None else part
        if any(moves[b] is not None for b, _ in pairs):
            total, x, y, z = 0, 0.0, 0.0, 0.0
            for b, w in pairs:
                q = _apply(moves[b], p) if moves[b] is not None else p
                x, y, z, total = x + w * q[0], y + w * q[1], z + w * q[2], total + w
            p = (x / total, y / total, z / total)
        out.append(p)
    return out, bytes(where)


def _rigid(m):
    return all(math.isfinite(v) and abs(v) <= 10 for v in m) and all(abs(sum(m[4 * r + c] ** 2 for r in range(3)) - 1) < 0.05 for c in range(3))


def mounts(named, ports):
    """{port: [the item's own bone, matrix]} for the ports whose place is in `named` ({name: matrix})."""
    out = {}
    for port, (helper, offset, own) in ports.items():
        m = named.get(helper)
        if m is not None and _rigid(m):
            out[port] = [own, [round(v, 5) for v in sm._mul(m, (1, 0, 0, offset[0], 0, 1, 0, offset[1], 0, 0, 1, offset[2]))]]
    return out


def skin_places(tree):
    """{bone: matrix} of a worn piece with the arms down."""
    return {name: sm._mul(move, m) if move is not None else m for (name, _, m), move in zip(tree, _inherit(tree, ARMS.get))}


def _nodes(cga):
    """The nodes of a `.cga` or `.cgf`; none when the table is left empty (one piece, already in place)."""
    at = sm._chunks(cga).get(sm.NODE_CHUNK)
    return [] if at is not None and cga[at:at + 24] == bytes(24) else sm.nodes(cga)


def node_places(cga):
    tree = _nodes(cga)
    out = {}
    for (name, _, _), m in zip(tree, sm.world(tree)):
        out.setdefault(name, m)
    return out


def own_places(named):
    """The bones by which an item hangs on a port: {name: matrix}."""
    return {k: [round(v, 5) for v in m] for k, m in named.items() if (k.startswith("attach_offset") or k == "backpack_attach_1_loc") and _rigid(m)}


# ---- what the database says ----

def ports(core, component, wanted=CARRY):
    """{port: (helper, offset, the item's own bone)} of an `SItemPortContainerComponentParams`."""
    out = {}
    for raw in (core.follow(component)[1].get("Ports") or ())[:128]:
        got = core.follow(raw)
        name = str(got[1].get("Name")).lower() if got else ""
        if not got or wanted and not name.startswith(wanted):
            continue
        how = core.follow(got[1].get("AttachmentImplementation"))
        helper = how and ((how[1].get("Helper") or {}).get("Helper") or {})
        if helper and helper.get("Name"):
            at = (helper.get("Offset") or {}).get("Position") or {}
            out[name] = (str(helper["Name"]).lower(), [float(at.get(k) or 0) for k in "xyz"], str(helper.get("ItemOffsetHelperName") or "").lower())
    return out


def gun_parts(items, i):
    """What a weapon carries as sold (magazine, sights): [[helper, offset, own bone, model path]]."""
    core, item, out = items.core, items.get(i), []
    rec, slots = core.record(i), {}
    for c in core.field(items.ecd, core.inst_off(items.ecd, rec["inst"]), "Components") or ():
        if core.pointed(c) == "SItemPortContainerComponentParams":
            slots = ports(core, c, None)
    got = core.follow(item["loadout"]) if item["loadout"] else None
    for raw in (got[1].get("entries") or ())[:MAX_GUN_PARTS] if got else ():
        found = core.follow(raw)
        entry = found[1] if found else raw
        j = items.find(entry) if isinstance(entry, dict) else None
        slot = slots.get(str(entry.get("itemPortName") or "").lower()) if j is not None else None
        path = sm._model_path(core, items.get(j)["geo"], "") if slot else ""
        if path:
            out.append([*slot, path])
    return out


# ---- a weapon ----

def _inverse(m):
    """Of a turn and a move."""
    r = (m[0], m[4], m[8], m[1], m[5], m[9], m[2], m[6], m[10])
    return tuple(v for k in range(3) for v in (*r[3 * k:3 * k + 3], -sum(r[3 * k + c] * m[4 * c + 3] for c in range(3))))


def _moved(tris, m):
    return [tuple(_apply(m, p) for p in t) for t in tris]


def gun(archive, path, parts=()):
    """(points, indices, {own bone: matrix}) of one weapon in its own space. ValueError when it cannot be read."""
    found, size = {}, [0]

    def find(names):
        names = [n for n in names if n not in found]
        if names:
            got = p4k.find_entries(archive, names)
            found.update({n: got.get(n) for n in names})

    def read(name):
        if not found.get(name):
            raise ValueError("a model file is missing")
        size[0] += found[name]["usize"]
        if size[0] > MAX_GUN_BYTES:
            raise ValueError("the weapon's models are too big")
        return p4k.read_entry(archive, found[name], limit=MAX_GUN_BYTES)

    def full(p):
        p = p.replace("\\", "/").lstrip("/")
        return p if p.lower().startswith("data/") else "Data/" + p

    parts = parts[:MAX_GUN_PARTS]
    models = [path] + [p[3] for p in parts]
    find([n for m in models for n in ((m,) if m.lower().endswith(".cdf") else (m, m + "m"))])
    lists = {}
    for m in models:
        if m.lower().endswith(".cdf") and m not in lists:
            try:
                root = cryxml.parse(read(m))
            except (cryxml.CryXmlError, xml.etree.ElementTree.ParseError, p4k.P4kError, struct.error, IndexError, ValueError):
                continue
            chr_ = next((x.get("File", "") for x in root.iter("Model")), "")
            hung = [(a.get("Type"), full(a.get("Binding", "")), a.get("BoneName", "").lower()) for a in root.iter("Attachment")]
            lists[m] = (full(chr_), [h for h in hung[:MAX_GUN_PARTS] if "/ammo/" not in h[1].lower()
                                     and (h[0] == "CA_SKIN" and h[1].lower().endswith(".skin") or h[0] == "CA_BONE" and h[1].lower().endswith((".cgf", ".cga")))])
    find([n for chr_, hung in lists.values() for n in ([chr_, chr_ + "m"] if chr_.lower().endswith(".cga") else [chr_]) + [x for kind, h, _ in hung for x in ((h + "m",) if kind == "CA_SKIN" else (h, h + "m"))]])

    def model(m):
        """(triangles, {bone or node: matrix})"""
        if not m.lower().endswith(".cdf"):
            cgf = read(m)
            return sm._mesh(_nodes(cgf), read(m + "m"), ()), node_places(cgf)
        if m not in lists:
            raise ValueError("no model list")
        chr_, hung = lists[m]
        named, tris = {}, []
        if chr_.lower().endswith(".cga"):                        # a body with moving parts instead of a skeleton: it is drawn itself
            tris, named = model(chr_)
        else:
            for name, _, at in sm.bones(read(chr_)):
                named.setdefault(name, at)
        for kind, h, bone in hung:
            try:
                if kind == "CA_SKIN":
                    tris += sm._mesh([], read(h + "m"))
                elif bone in named:
                    tris += _moved(sm._mesh(_nodes(read(h)), read(h + "m"), ()), named[bone])
            except (ValueError, struct.error, p4k.P4kError, IndexError):
                continue                                         # one odd part: the weapon without it
        return tris, named

    tris, named = model(path)
    for helper, offset, own, p in parts:
        at = named.get(helper)
        if at is None:
            continue
        try:
            more, theirs = model(p)
        except (ValueError, struct.error, p4k.P4kError, IndexError):
            continue                                             # the weapon without its sight is still the weapon
        m = sm._mul(at, (1, 0, 0, offset[0], 0, 1, 0, offset[1], 0, 0, 1, offset[2]))
        tris += _moved(more, sm._mul(m, _inverse(theirs[own])) if own in theirs else m)
    if not tris:
        raise ValueError("nothing to draw")
    if not all(abs(c) <= 5 for t in tris for p in t for c in p):
        raise ValueError("a point is not a sensible position")
    return (*sm.simplify(tris, GUN_POINTS), own_places(named))

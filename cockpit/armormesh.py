"""Meshes of the worn armor for the On foot figure (docs/ARMOR3D_CONTRACT.md), made from the player's own `Data.p4k`.

AGENTS.md rule 2 / H1: files on disk only, never the game process; nothing is written to the game folder. No CIG data is in the repo or the package: the
meshes are made on the player's PC and kept in `meshes/` next to settings.json (our own files; deleted and made again when `Data.p4k` changes).

`Data/Game2.dcb` names each armor item's model file; `meshes/index.json` keeps that list (class -> entry) so the database is read once per game update.
A model is a `#ivo` file: a chunk table, one mesh chunk (point count, index count, two bounding boxes) and streams found by their id and element size.
  * `.skinm` (worn on the body): points are floats already in body space;
  * `.cgam` (the backpack): points are int16 offsets from the bounding box's centre in the pack's own frame, so the page places it on the back.
The layout is not documented by CIG, so every offset and count is checked and anything unexpected gives "no mesh".

The answer (`MCM1`, u32 points, u32 indices, float32 positions, u16 indices) is body space in metres: z up, +y the way the character faces, -x its left.
One background thread converts, one model at a time; `lookup()` never blocks and never raises.
"""
import json
import math
import os
import pathlib
import re
import struct
import threading
import time
import xml.etree.ElementTree

from . import cryxml, dcb, keydefaults, p4k, shipnames

DIR_NAME = "meshes"
INDEX_NAME = "index.json"
VERSION = 6                                   # bump when the index or the mesh bytes change
MAGIC = b"MCM1"
MAGIC2 = b"MCM2"                              # MCM1 and then: a byte per point (its body part) and a JSON text (places to carry things)
MAX_EXTRA = 1 << 16
CLASS_RE = re.compile(r"[A-Za-z0-9_]{1,96}")     # always used with fullmatch: the class becomes a file name
TYPE_PREFIX = "Char_Armor_"                   # the worn armor pieces and the backpack
MAX_MODEL = 32 * 1024 * 1024
MAX_SHIP_NODES = 128 * 1024 * 1024           # a ship's .cga: 78 MB for a Polaris
MAX_HULL = 160 * 1024 * 1024                  # a ship's mesh file; a larger one gets no 3D (minutes of work and gigabytes of memory)
MAX_POINTS = 0xFFFF                           # indices are u16
MAX_INDICES = 1_500_000
MAX_CHUNKS = 256
MAX_COORD = 10.0                              # metres; a point further out is not a piece of armor
MAX_PENDING = 64
RETRY_SECS = 60
MESH_CHUNK = 0xB8757777
INDEX_STREAM = (0xEECDC168, 2)                # (stream id, bytes per element)
SKIN_STREAM = (0x91329AE9, 20)                # 3 floats first
CGA_STREAM = (0xB3A70D5E, 16)                 # int16 x, y, z, w
HEAD_CLASS = "_head"                          # not an item: the game's standard male head, drawn when no helmet is worn
HEAD_MODEL = ["Data/objects/characters/human/heads/male/npc/male01/male01_t2_head_lod1.skinm", "skin"]
BODY_CLASS = "_body"                          # nor is this: the game's standard male body (in shorts), drawn when no undersuit is worn
BODY_MODEL = ["Data/Objects/Characters/Human/male_v7/body/m_body_lod1.skinm", "skin"]
BUILT_IN = {HEAD_CLASS: HEAD_MODEL, BODY_CLASS: BODY_MODEL}


def pack(positions, indices):
    """The wire and cache form of one mesh: `positions` is a list of (x, y, z)."""
    flat = [v for p in positions for v in p]
    return MAGIC + struct.pack("<II", len(positions), len(indices)) + struct.pack("<%df" % len(flat), *flat) + struct.pack("<%dH" % len(indices), *indices)


def pack2(positions, indices, parts, at, own):
    """`pack` with what a worn or carried thing adds: the body part of each point, `at` {port: [own bone, matrix]} and `own` {own bone: matrix}."""
    return MAGIC2 + pack(positions, indices)[4:] + parts + json.dumps({"at": at, "own": own}, separators=(",", ":")).encode("utf-8")


def _valid(blob):
    if len(blob) < 12 or blob[:4] not in (MAGIC, MAGIC2):
        return False
    nv, ni = struct.unpack_from("<II", blob, 4)
    size = 12 + 12 * nv + 2 * ni
    if not (0 < nv <= MAX_POINTS and 0 < ni <= MAX_INDICES and ni % 3 == 0):
        return False
    return len(blob) == size if blob[:4] == MAGIC else size + nv < len(blob) <= size + nv + MAX_EXTRA


def _stream(data, base, stream, count):
    """The file offset of a stream's data; the data starts 8 bytes after the id."""
    sid, size = stream
    at = data.find(struct.pack("<II", sid, size), base)
    if at < 0 or at + 8 + size * count > len(data):
        raise ValueError("a stream is missing or runs past the end of the file")
    return at + 8


def convert(data, kind, frame, ports=None):
    """`#ivo` bytes of a `.skinm` (kind "skin") or `.cgam` (kind "cga") -> the mesh bytes. `frame`: the `.skin` or `.cga` beside it, which has the bones or
    nodes; `ports`: what can be carried on it (`wornmesh.ports`). ValueError for anything unexpected."""
    n = len(data)
    if n < 16 or data[:4] != b"#ivo":
        raise ValueError("not an #ivo file")
    version, chunks, table = struct.unpack_from("<III", data, 4)
    if version != 0x900 or not 0 < chunks <= MAX_CHUNKS or table + 16 * chunks > n:
        raise ValueError("unknown #ivo version or bad chunk table")
    base = None
    for k in range(chunks):
        cid, _, off = struct.unpack_from("<IIQ", data, table + 16 * k)
        if cid == MESH_CHUNK:
            base = off
            break
    if base is None or base + 72 > n:
        raise ValueError("no mesh chunk")
    nv, ni = struct.unpack_from("<II", data, base + 8)
    if not (0 < nv <= MAX_POINTS and 0 < ni <= MAX_INDICES and ni % 3 == 0):
        raise ValueError("implausible point or index count")
    idx = struct.unpack_from("<%dH" % ni, data, _stream(data, base, INDEX_STREAM, ni))
    if max(idx) >= nv:
        raise ValueError("an index points past the last point")
    if kind == "skin":
        at = _stream(data, base, SKIN_STREAM, nv)
        pos = [struct.unpack_from("<3f", data, at + SKIN_STREAM[1] * i) for i in range(nv)]
    elif kind == "cga":
        box = struct.unpack_from("<6f", data, base + 48)            # the second box: the one the int16 points are centred in
        if not all(math.isfinite(v) and abs(v) <= MAX_COORD for v in box) or any(box[k] > box[k + 3] for k in range(3)):
            raise ValueError("bad bounding box")
        mid = [(box[k] + box[k + 3]) / 2 for k in range(3)]
        at = _stream(data, base, CGA_STREAM, nv)
        pos = []
        for i in range(nv):
            q = struct.unpack_from("<3h", data, at + CGA_STREAM[1] * i)
            x, y, z = (mid[k] + q[k] / 32767 for k in range(3))              # an offset from the centre in metres, not scaled by the box
            pos.append((x, y, z))
    else:
        raise ValueError("unknown kind of model")
    if not all(math.isfinite(v) and abs(v) <= MAX_COORD for p in pos for v in p):
        raise ValueError("a point is not a sensible position")
    from . import wornmesh
    if kind == "skin":
        tree = wornmesh.bones(frame)
        pos, parts = wornmesh.pose(data, base, pos, tree)
        named, own = wornmesh.skin_places(tree), {}
    else:
        named = wornmesh.node_places(frame)
        parts, own = bytes([1]) * nv, wornmesh.own_places(named)
    return pack2(pos, idx, parts, wornmesh.mounts(named, ports or {}), own)


def pick_model(paths):
    """(archive entry, kind) from the model paths of one item: the male body's `.skin`, else the `.cga`; None when it has neither."""
    clean = sorted(p.replace("\\", "/") for p in paths if isinstance(p, str))
    for kind, want in (("skin", "/male_v7/"), ("cga", "")):
        for p in clean:
            low = "/" + p.lower()
            if low.endswith("." + kind) and want in low and "_prop" not in low and "crate" not in low:
                return ("Data/" + p.lstrip("/") + "m", kind)
    return None


def pick_hull(paths):
    """(archive entry, "ship") from a vehicle's own model paths: its `.cga`; the parts' data sits beside it as `.cgam`."""
    for p in sorted(p.replace("\\", "/") for p in paths if isinstance(p, str)):
        if p.lower().endswith(".cga") and "_prop" not in p.lower():
            return ("Data/" + p.lstrip("/"), "ship")
    return None


def _strings(core, v, out, depth=0):
    if isinstance(v, str):
        if v.lower().endswith((".skin", ".cga")):
            out.append(v)
    elif isinstance(v, dict):
        for x in v.values():
            _strings(core, x, out, depth)
    elif isinstance(v, list):
        for x in v:
            _strings(core, x, out, depth)
    elif isinstance(v, tuple) and v[:1] == ("ptr",) and depth < 6:
        got = core.follow(v)
        if got:
            _strings(core, got[1], out, depth + 1)


def model_index(core):
    """{lowercase class: [archive entry, kind]} for every armor item and ship of the database that has a model; a ship has a third element, its outside
    items (`shipmesh.loadout_parts`)."""
    ecd = core.struct_index("EntityClassDefinition")
    if ecd is None:
        raise dcb.DcbError("DataCore has no EntityClassDefinition")
    from . import shipmesh, wornmesh
    out = {k: list(v) for k, v in BUILT_IN.items()}
    items = None
    for i, si in enumerate(core.record_structs()):
        if si != ecd:
            continue
        rec = core.record(i)
        comps = core.field(ecd, core.inst_off(ecd, rec["inst"]), "Components") or ()
        armor = ship = gun = False
        ports = {}
        for c in comps:
            if core.pointed(c) == "VehicleComponentParams":
                ship = True
            if core.pointed(c) == "SAttachableComponentParams":
                got = core.follow(c)
                kind = str((got[1].get("AttachDef") or {}).get("Type")).replace("enum:", "") if got else ""
                armor, gun = kind.startswith(TYPE_PREFIX), kind.lower() == wornmesh.GUN_TYPE
        if not (armor or ship or gun):
            continue
        if gun:
            try:
                items = items or shipmesh._Items(core, ecd)
                path = shipmesh._model_path(core, items.get(i)["geo"], "")
                if path:
                    out[rec["name"].split(".", 1)[-1].lower()] = [path, "gun", wornmesh.gun_parts(items, i)]
            except Exception:
                pass                                             # an odd weapon: the figure without it
            continue
        paths = []
        for c in comps:
            kind = core.pointed(c) or ""
            if armor and kind == "SItemPortContainerComponentParams":
                try:
                    ports = wornmesh.ports(core, c)
                except Exception:
                    pass                                         # odd ports: the piece alone
            if "Geometry" in kind or "Attachable" in kind:
                _strings(core, c, paths)
        model = pick_hull(paths) if ship else pick_model(paths)
        if model and ports:
            model = (*model, ports)
        if model and ship:
            items = items or shipmesh._Items(core, ecd)
            try:
                model = (*model, shipmesh.loadout_parts(items, i))
            except Exception:
                pass                                             # an odd loadout: the hull alone
        if model:
            out[rec["name"].split(".", 1)[-1].lower()] = list(model)
    return out


@dcb.one_at_a_time
def build_index(archive):
    entries = p4k.find_entries(archive, [shipnames.DCB_ENTRY])
    if shipnames.DCB_ENTRY not in entries:
        raise p4k.P4kError("the game's database was not found")
    return model_index(dcb.DataCore(p4k.read_entry(archive, entries[shipnames.DCB_ENTRY], limit=dcb.MAX_FILE)))


class ArmorMesh:
    """`lookup(cls)` -> ("ready", bytes), ("building", None) or ("none", None). Cached per `Data.p4k` in `<data_dir>/meshes/`."""

    def __init__(self, get_game_dir, data_dir=None, indexer=build_index):
        self.get_game_dir, self.indexer = get_game_dir, indexer
        self.dir = pathlib.Path(data_dir) / DIR_NAME if data_dir else None
        self._lock = threading.Lock()
        self._fp, self._index, self._thread = None, None, None
        self._pending, self._mem, self._failed = {}, {}, {}      # classes waiting; results when there is no folder; class -> time of a failure worth retrying
        self._index_err = None

    def lookup(self, cls):
        try:
            if not (isinstance(cls, str) and CLASS_RE.fullmatch(cls)):
                return "none", None
            return self._lookup(cls.lower())
        except Exception:                                        # the web thread must get an answer
            return "none", None

    def _lookup(self, key):
        archive = keydefaults.p4k_path(self.get_game_dir())
        if archive is None:
            return "none", None
        st = os.stat(archive)
        fp = [VERSION, str(archive), st.st_size, st.st_mtime_ns]
        with self._lock:
            if fp != self._fp:
                self._open(fp)
            if self._index is not None:
                if key not in self._index:
                    return "none", None                          # nothing is kept for names the game does not know
                blob = self._cached(key)
                if blob is not None:
                    return ("ready", blob) if blob else ("none", None)
            elif self._index_err is not None and time.monotonic() - self._index_err < RETRY_SECS:
                return "none", None
            if time.monotonic() - self._failed.get(key, -RETRY_SECS * 2) < RETRY_SECS:
                return "none", None
            if len(self._pending) < MAX_PENDING:
                self._pending[key] = True
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, args=(archive,), daemon=True, name="armormesh")
                self._thread.start()
        return "building", None

    def _open(self, fp):
        """A new archive (or the first call): take the saved index if it was made from this one, else throw the old meshes away. Lock held."""
        self._fp, self._index, self._index_err = fp, None, None
        self._pending, self._mem, self._failed = {}, {}, {}
        if self.dir is None:
            return
        try:
            d = json.loads((self.dir / INDEX_NAME).read_text(encoding="utf-8"))
            if d["fp"] == fp and isinstance(d["models"], dict) and all(v is None or (isinstance(v, list) and len(v) in (2, 3) and all(isinstance(x, str) for x in v[:2])) for v in d["models"].values()):
                self._index = {**d["models"], **{k: list(v) for k, v in BUILT_IN.items()}}      # an index saved before one of these existed stays good
                return
        except (OSError, ValueError, KeyError, TypeError):
            pass
        try:
            for f in list(self.dir.glob("*.bin")) + [self.dir / INDEX_NAME]:
                f.unlink(missing_ok=True)
        except OSError:
            self.dir = None                                      # old meshes cannot be removed: keep results in memory rather than serve stale ones

    def _cached(self, key):
        """The mesh bytes, b"" for a known "no mesh", or None when it has not been made. Lock held."""
        if key in self._mem:
            return self._mem[key]
        if self.dir is None:
            return None
        try:
            blob = (self.dir / (key + ".bin")).read_bytes()
        except OSError:
            return None
        return blob if not blob or _valid(blob) else None

    def _write(self, name, data):
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self.dir / (name + ".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, self.dir / name)
            return True
        except OSError:
            return False

    def _keep(self, fp, key, blob):
        with self._lock:
            if fp != self._fp:
                return                                           # made from an archive that has since changed
            self._pending.pop(key, None)
            if self.dir is None or not self._write(key + ".bin", blob):
                self._mem[key] = blob

    def _later(self, fp, keys):
        with self._lock:
            if fp == self._fp:
                for key in keys:
                    self._pending.pop(key, None)
                    self._failed[key] = time.monotonic()

    def _work(self, archive):
        try:
            while True:
                with self._lock:
                    fp, index, keys = self._fp, self._index, list(self._pending)
                    if not keys:
                        self._thread = None
                        return
                archive = pathlib.Path(fp[1])
                if index is None:
                    self._make_index(fp, archive)
                else:
                    self._make(fp, archive, index, keys)
        except BaseException:                                    # never leave a dead worker behind
            with self._lock:
                self._thread, self._pending = None, {}

    def _make_index(self, fp, archive):
        try:
            models = self.indexer(archive)
        except Exception:                                        # a locked file, too little memory, an unknown database version
            with self._lock:
                if fp == self._fp:
                    self._index_err, self._pending = time.monotonic(), {}
            return
        with self._lock:
            if fp != self._fp:
                return
            self._index, self._index_err = models, None
            for key in [k for k in self._pending if k not in models or self._cached(k) is not None]:
                del self._pending[key]
            if self.dir is not None:
                self._write(INDEX_NAME, json.dumps({"fp": fp, "models": models}).encode("utf-8"))

    def _make(self, fp, archive, index, keys):
        from . import wornmesh
        # armor first, and one ship at a time: a hull takes seconds, and a change of armor must not wait behind several
        worn = sorted((k for k in keys if k in index and index[k][1] != "ship"), key=lambda k: index[k][1] == "gun")      # the weapons last: slower, and nothing without the armor
        want = {k: index[k] for k in (worn or [k for k in keys if k in index][:1])}
        with self._lock:
            for k in keys:
                if k not in index:
                    self._pending.pop(k, None)
        names = [n for m in want.values() if m[1] != "gun" for n in (m[0], m[0] + "m" if m[1] == "ship" else m[0][:-1])]
        try:
            found = p4k.find_entries(archive, names)     # one pass over the archive's list for all of them
        except Exception:
            return self._later(fp, want)
        for key, entry in want.items():
            name, kind = entry[:2]
            try:
                if kind == "gun":
                    pos, idx, own = wornmesh.gun(archive, name, entry[2] if len(entry) > 2 else [])
                    self._keep(fp, key, pack2(pos, idx, bytes([1]) * len(pos), {}, own))
                    continue
                parts = [n for n in (name, name + "m" if kind == "ship" else name[:-1]) if n in found]
                if any(found[n]["usize"] > ((MAX_HULL if n.endswith("m") else MAX_SHIP_NODES) if kind == "ship" else MAX_MODEL) for n in parts):
                    blob = b""                                   # too big: the same next time
                elif kind != "ship":
                    blob = convert(p4k.read_entry(archive, found[name], limit=MAX_MODEL), kind, p4k.read_entry(archive, found[name[:-1]], limit=MAX_MODEL),
                                   entry[2] if len(entry) > 2 else None) if len(parts) == 2 else b""
                elif name in found and name + "m" in found:
                    from . import shipmesh
                    parts = entry[2] if len(entry) > 2 else []
                    blob = shipmesh.convert(p4k.read_entry(archive, found[name], limit=MAX_SHIP_NODES), p4k.read_entry(archive, found[name + "m"], limit=MAX_HULL),
                                            parts, _part_loader(archive, shipmesh.part_paths(parts)) if parts else None)
                else:
                    blob = b""
            except (ValueError, struct.error, TypeError, MemoryError):      # a format we do not know, or too much for this PC: the same next time
                blob = b""
            except Exception:
                self._later(fp, [key])
                continue
            self._keep(fp, key, blob)


def warm(lookup, stop, tries=60, pause=2.0):
    """Ask for the bare head and body until both have an answer (the game folder may not be known yet), so the figure is there when the page wants it."""
    left = list(BUILT_IN)
    for _ in range(tries):
        left = [c for c in left if lookup(c)[0] != "ready"]
        if not left or stop.wait(pause):
            return


def _part_loader(archive, paths):
    """`load(path)` for `shipmesh.add_parts`: (node or bone file, mesh file) of an item's model. A `.cdf` is a list naming a skeleton and a skinned mesh.
    One pass over the archive's list finds the models, a second what the lists name."""
    found = p4k.find_entries(archive, [n for p in paths for n in ((p,) if p.lower().endswith(".cdf") else (p, p + "m"))])

    def read(name, limit=MAX_MODEL):
        return p4k.read_entry(archive, found[name], limit=limit)

    skins = {}
    for p in paths:
        if p.lower().endswith(".cdf") and p in found:
            try:
                root = cryxml.parse(read(p))
                chr_ = next((m.get("File", "") for m in root.iter("Model")), "").replace("\\", "/")
                for a in root.iter("Attachment"):
                    skin = a.get("Binding", "").replace("\\", "/")
                    if chr_.lower().endswith(".chr") and a.get("Type") == "CA_SKIN" and skin.lower().endswith(".skin"):
                        skins[p] = ("Data/" + chr_, "Data/" + skin + "m")
                        break
            except (cryxml.CryXmlError, xml.etree.ElementTree.ParseError, p4k.P4kError, ValueError, struct.error, IndexError):
                pass
    if skins:
        found.update(p4k.find_entries(archive, [n for pair in skins.values() for n in pair]))

    def load(path):
        try:
            if path in skins:
                return (read(skins[path][0]), read(skins[path][1])) if all(n in found for n in skins[path]) else None
            if path in found and path + "m" in found:
                return read(path), read(path + "m")
        except Exception:                                    # a damaged part (zlib, zstd, the disk): left out, the ship stays
            pass
        return None

    return load


# ---- --mock: simple solids in the right places, so the page can be checked without the game ----

def _box(x0, x1, y0, y1, z0, z1):
    pts = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    quads = ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5))      # seen from outside, counter-clockwise
    return pts, [i for a, b, c, d in quads for i in (a, b, c, a, c, d)]


MOCK_SOLIDS = {                                                  # (x0, x1, y0, y1, z0, z1); the first word found in the class wins
    "_head": ((-0.09, 0.09, -0.10, 0.10, 1.60, 1.84),),
    "_body": ((-0.16, 0.16, -0.07, 0.07, 0.90, 1.50), (-0.06, 0.06, -0.05, 0.05, 1.50, 1.60),
              (-0.32, -0.24, -0.04, 0.04, 0.80, 1.46), (0.24, 0.32, -0.04, 0.04, 0.80, 1.46),
              (-0.16, -0.05, -0.06, 0.06, 0.0, 0.90), (0.05, 0.16, -0.06, 0.06, 0.0, 0.90)),
    "ship": ((-1.2, 1.2, -7.0, 8.0, -0.8, 0.8), (-7.0, -1.2, -4.0, 0.0, -0.2, 0.2), (1.2, 7.0, -4.0, 0.0, -0.2, 0.2), (-0.6, 0.6, 8.0, 10.5, -0.4, 0.4)),
    "helmet": ((-0.13, 0.13, -0.14, 0.14, 1.62, 1.90),),
    "core": ((-0.23, 0.23, -0.12, 0.13, 1.02, 1.58),),
    "arms": ((-0.38, -0.25, -0.07, 0.07, 0.82, 1.52), (0.25, 0.38, -0.07, 0.07, 0.82, 1.52)),
    "legs": ((-0.20, -0.04, -0.09, 0.09, 0.0, 0.98), (0.04, 0.20, -0.09, 0.09, 0.0, 0.98)),
    "undersuit": ((-0.17, 0.17, -0.08, 0.08, 0.95, 1.55), (-0.07, 0.07, -0.06, 0.06, 1.55, 1.66),
                  (-0.34, -0.23, -0.05, 0.05, 0.78, 1.48), (0.23, 0.34, -0.05, 0.05, 0.78, 1.48),
                  (-0.17, -0.05, -0.07, 0.07, 0.02, 0.95), (0.05, 0.17, -0.07, 0.07, 0.02, 0.95)),
    "backpack": ((-0.17, 0.17, -0.38, -0.13, 1.05, 1.62),),
    "rifle": ((-0.03, 0.03, -0.06, 0.06, -0.45, 0.45), (-0.02, 0.02, -0.16, -0.06, 0.05, 0.13)),
    "pistol": ((-0.02, 0.02, -0.03, 0.03, -0.12, 0.10), (-0.02, 0.02, -0.12, -0.03, 0.04, 0.10)),
}
MOCK_PLACES = {                                                  # where the solids above carry things: {port: place}, no turn
    "core": {"backpack": (0, 0, 0), "wep_stocked_2": (-0.10, -0.20, 1.3), "wep_stocked_3": (0.10, -0.20, 1.3)},
    "backpack": {"wep_stocked_2": (-0.12, -0.46, 1.35), "wep_stocked_3": (0.12, -0.46, 1.35)},
    "undersuit": {"wep_sidearm": (0.21, 0.0, 0.70)},
}


def _mock_part(b):
    """The body part of a box, by where it is."""
    x, z = (b[0] + b[1]) / 2, (b[4] + b[5]) / 2
    return (2 if x < 0 else 3) if abs(x) > 0.22 else 0 if z > 1.57 else 1 if z > 0.95 else 4 if x < 0 else 5


MOCK_SHIPS = ("AEGS_", "ANVL_", "DRAK_", "MISC_", "ORIG_", "RSI_")


def mock_lookup(cls):
    """`lookup` for --mock: the `demo_` classes of `mock.FakeFps.loadout()` are solids, ship classes too (`MOCK_SHIPS`); everything else has no mesh."""
    if isinstance(cls, str) and CLASS_RE.fullmatch(cls) and (cls in BUILT_IN or cls.lower().startswith("demo_") or cls.upper().startswith(MOCK_SHIPS)):
        for word, boxes in MOCK_SOLIDS.items():
            if word in cls.lower() or word == "ship" and cls.upper().startswith(MOCK_SHIPS):
                pts, idx, parts = [], [], b""
                for b in boxes:
                    p, i = _box(*b)
                    idx += [len(pts) + k for k in i]
                    pts += p
                    parts += bytes([_mock_part(b)]) * len(p)
                if word == "ship":
                    return "ready", pack(pts, idx)
                at = {port: ["", [1, 0, 0, x, 0, 1, 0, y, 0, 0, 1, z]] for port, (x, y, z) in MOCK_PLACES.get(word, {}).items()}
                return "ready", pack2(pts, idx, parts, at, {})
    return "none", None

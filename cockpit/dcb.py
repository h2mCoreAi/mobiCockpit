"""A read-only reader for the game's database, `Data/Game2.dcb` (DataCore), taken from `Data.p4k` on disk.

AGENTS.md rule 2 / H1: files only, never the game process; nothing is written. The format is not documented by CIG: this layout was worked
out from the file and checked against a full export of the game's data (`docs/DCB_SPIKE.md`): the instance sizes of every struct add up to the
data section to the byte, and every ship's name key matched. It is version 8 today. A patch may change it, so:
  * `DataCore` refuses a version it was not written for, a file whose tables do not add up exactly, and any pointer or offset outside the file
    (`DcbError`); callers keep working without it (`shipnames.py` falls back to plain text lookups);
  * nothing here assumes more than the checks above allow.

File layout (little endian): a 120-byte header (30 u32: version at [1], then the counts of structs, properties, enums, data mappings, records,
the 19 value tables, and the sizes of the two string pools), then in order: struct definitions (16 bytes), property definitions (12), enum
definitions (8), data mappings (8: instance count, struct index; one per struct, in struct order), record definitions (36), the value tables, string pool A
(file names, string and locale values), string pool B (struct, property and enum names, record names, tags), and the instance data: the instances of
struct 0, then struct 1, and so on. A struct's size is the sum of its properties' sizes, parent properties first.
"""
import functools
import struct
import threading
import uuid

from .errors import OwnWords

SUPPORTED_VERSIONS = (8,)
MAX_FILE = 1 << 30                     # the real file is about 360 MB
MAX_COUNT = 50_000_000                 # a count beyond this is not this format
MAX_DEPTH = 6
MAX_ARRAY = 100_000                    # elements in one array property

_VALUES = (("bool", 1), ("i8", 1), ("i16", 2), ("i32", 4), ("i64", 8), ("u8", 1), ("u16", 2), ("u32", 4), ("u64", 8), ("f32", 4), ("f64", 8),
           ("guid", 16), ("str", 4), ("loc", 4), ("enum", 4), ("strong", 8), ("weak", 8), ("ref", 20), ("eopt", 4))
_PSIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 2, 8: 4, 9: 8, 0xA: 4, 0xB: 4, 0xC: 8, 0xD: 4, 0xE: 16, 0xF: 4, 0x110: 8, 0x210: 8, 0x310: 20}
_SCALAR = {1: "<B", 2: "<b", 3: "<h", 4: "<i", 5: "<q", 6: "<B", 7: "<H", 8: "<I", 9: "<Q", 0xB: "<f", 0xC: "<d"}
_TABLE = {1: "bool", 2: "i8", 3: "i16", 4: "i32", 5: "i64", 6: "u8", 7: "u16", 8: "u32", 9: "u64", 0xA: "str", 0xB: "f32", 0xC: "f64", 0xD: "loc",
          0xE: "guid", 0xF: "enum", 0x110: "strong", 0x210: "weak", 0x310: "ref"}
_SIZE = dict(_VALUES)
CLASS = 0x10


class DcbError(OwnWords):
    pass


_ONE = threading.RLock()


def one_at_a_time(build):
    """For every function that unpacks the whole database (about 360 MB) and reads it: after a game update several want to at once, and
    together they would fill the memory of a PC that is running the game. They wait for each other; a build inside a build does not."""
    @functools.wraps(build)
    def waits(*a, **k):
        with _ONE:
            return build(*a, **k)
    return waits


def _guid(b):
    return str(uuid.UUID(bytes=b[:8][::-1] + b[8:16][::-1]))


class DataCore:
    def __init__(self, data):
        d = self.d = data
        n = self.n = len(d)
        if n < 120 or n > MAX_FILE:
            raise DcbError("not a DataCore file")
        w = struct.unpack("<30I", d[:120])
        self.version = w[1]
        if self.version not in SUPPORTED_VERSIONS:
            raise DcbError("DataCore version %d is not supported (this reader knows %s)" % (self.version, ", ".join(map(str, SUPPORTED_VERSIONS))))
        self.n_struct, self.n_prop, self.n_enum, self.n_map, self.n_rec = w[4:9]
        counts = w[9:28]
        self.tl_a, self.tl_b = w[28], w[29]
        if max(w[4:30]) > MAX_COUNT or self.n_map != self.n_struct:
            raise DcbError("DataCore header is not plausible")
        o = 120
        self.o_struct = o; o += 16 * self.n_struct
        self.o_prop = o; o += 12 * self.n_prop
        self.o_enum = o; o += 8 * self.n_enum
        self.o_map = o; o += 8 * self.n_map
        self.o_rec = o; o += 36 * self.n_rec
        self.val = {}
        for (name, size), c in zip(_VALUES, counts):
            self.val[name] = (o, c); o += size * c
        self.pool_a = o; self.pool_b = o + self.tl_a; self.o_blob = self.pool_b + self.tl_b
        if self.o_blob > n:
            raise DcbError("DataCore tables run past the end of the file")
        self.structs = [struct.unpack_from("<IiHHI", d, self.o_struct + 16 * i) for i in range(self.n_struct)]
        self.props = [struct.unpack_from("<IHHHH", d, self.o_prop + 12 * i) for i in range(self.n_prop)]
        self.maps = [struct.unpack_from("<II", d, self.o_map + 8 * i) for i in range(self.n_map)]
        if any(m[1] != i for i, m in enumerate(self.maps)):
            raise DcbError("DataCore data mappings are not in struct order")
        for no, parent, ac, fa, nt in self.structs:
            if parent >= self.n_struct or fa + ac > self.n_prop or no >= self.tl_b:
                raise DcbError("DataCore struct table is not plausible")
        for no, si, dt, conv, pad in self.props:
            if si >= self.n_struct or no >= self.tl_b or (dt not in _PSIZE and dt != CLASS) or conv > 3:
                raise DcbError("DataCore property table is not plausible")
        self._chain, self._size = {}, {}
        self._cum = [0] * (self.n_struct + 1)
        try:
            for i, (cnt, si) in enumerate(self.maps):
                self._cum[i + 1] = self._cum[i] + cnt * self.size(si)
        except RecursionError:
            raise DcbError("DataCore structs nest too deeply")
        if self._cum[-1] != n - self.o_blob:
            raise DcbError("DataCore instance data does not match the tables (%d bytes expected, %d present)" % (self._cum[-1], n - self.o_blob))
        self._sname = {}
        self._pname = {}

    # strings and structure
    def _str(self, base, size, off):
        if off >= size:
            return ""
        s = base + off
        e = self.d.find(b"\0", s, base + size)
        return self.d[s:e if e >= 0 else base + size].decode("utf-8", "replace")

    def str_a(self, off):
        return self._str(self.pool_a, self.tl_a, off)

    def str_b(self, off):
        return self._str(self.pool_b, self.tl_b, off)

    def prop_name(self, pi):
        r = self._pname.get(pi)
        if r is None:
            r = self._pname[pi] = self.str_b(self.props[pi][0])
        return r

    def struct_name(self, si):
        r = self._sname.get(si)
        if r is None:
            r = self._sname[si] = self.str_b(self.structs[si][0])
        return r

    def struct_index(self, name):
        for i in range(self.n_struct):
            if self.struct_name(i) == name:
                return i
        return None

    def chain(self, si, _seen=()):
        """Property indexes of a struct, parents first."""
        r = self._chain.get(si)
        if r is None:
            if si in _seen:
                raise DcbError("DataCore struct inherits from itself")
            no, parent, ac, fa, nt = self.structs[si]
            r = self._chain[si] = (self.chain(parent, _seen + (si,)) if parent >= 0 else ()) + tuple(range(fa, fa + ac))
        return r

    def _psize(self, pi, _seen):
        no, si, dt, conv, pad = self.props[pi]
        if conv != 0:
            return 8
        if dt == CLASS:
            return self.size(si, _seen)
        return _PSIZE[dt]

    def size(self, si, _seen=()):
        r = self._size.get(si)
        if r is None:
            if si in _seen:
                raise DcbError("DataCore struct contains itself")
            r = self._size[si] = sum(self._psize(p, _seen + (si,)) for p in self.chain(si))
        return r

    def inst_off(self, si, ii):
        if si >= self.n_struct or ii >= self.maps[si][0]:
            raise DcbError("DataCore pointer outside its table")
        return self.o_blob + self._cum[si] + ii * self.size(si)

    # records
    def record(self, i):
        """{name, file, tag, struct, guid, inst} of record `i`."""
        no, fo, tag, si, g, w8 = struct.unpack_from("<IIII16sI", self.d, self.o_rec + 36 * i)
        return {"name": self.str_b(no), "file": self.str_a(fo), "tag": self.str_b(tag), "struct": si, "guid": _guid(g), "inst": w8 & 0xFFFF}

    def guid_index(self):
        """{guid: record index} for every record (a reference in the data names its target by GUID)."""
        return {_guid(self.d[self.o_rec + 36 * i + 16:self.o_rec + 36 * i + 32]): i for i in range(self.n_rec)}

    def record_structs(self):
        """The struct index of every record, in record order (cheap: no strings)."""
        return [struct.unpack_from("<I", self.d, self.o_rec + 36 * i + 12)[0] for i in range(self.n_rec)]

    # values
    def _scalar(self, dt, o):
        f = _SCALAR.get(dt)
        if f:
            return struct.unpack_from(f, self.d, o)[0]
        if dt in (0xA, 0xD):
            return self.str_a(struct.unpack_from("<I", self.d, o)[0])
        if dt == 0xF:
            return "enum:" + self.str_a(struct.unpack_from("<I", self.d, o)[0])
        if dt == 0xE:
            return _guid(self.d[o:o + 16])
        if dt in (0x110, 0x210):
            a, b = struct.unpack_from("<II", self.d, o)
            return ("ptr", a, b)
        a = struct.unpack_from("<I", self.d, o)[0]                                   # 0x310, a reference: instance and GUID
        return ("ref", a, _guid(self.d[o + 4:o + 20]))

    def _array(self, pi, cnt, first):
        no, si, dt, conv, pad = self.props[pi]
        if cnt > MAX_ARRAY:
            raise DcbError("DataCore array is too large")
        if dt == CLASS:
            if si >= self.n_struct or first + cnt > self.maps[si][0]:
                raise DcbError("DataCore array outside its table")
            return [("ptr", si, first + k) for k in range(cnt)]
        base, have = self.val[_TABLE[dt]]
        if first + cnt > have:
            raise DcbError("DataCore array outside its value table")
        sz = _SIZE[_TABLE[dt]]
        return [self._scalar(dt, base + (first + k) * sz) for k in range(cnt)]

    def read(self, si, o, depth=0):
        """{property name: value} of the instance of struct `si` at file offset `o`. A pointer is `("ptr", struct, instance)`, a reference
        `("ref", instance, guid)`; inline classes are nested dicts; arrays are lists."""
        if depth > MAX_DEPTH:
            raise DcbError("DataCore value nests too deeply")
        out = {}
        for pi in self.chain(si):
            out[self.prop_name(pi)] = self._value(pi, o, depth)
            o += self._psize(pi, ())
        return out

    def _value(self, pi, o, depth):
        no, psi, dt, conv, pad = self.props[pi]
        if conv != 0:
            cnt, first = struct.unpack_from("<II", self.d, o)
            return self._array(pi, cnt, first)
        if dt == CLASS:
            return self.read(psi, o, depth + 1)
        return self._scalar(dt, o)

    def field(self, si, o, name):
        """One property of the instance at `o`, without decoding the others; None when the struct has no such property."""
        for pi in self.chain(si):
            if self.prop_name(pi) == name:
                return self._value(pi, o, 0)
            o += self._psize(pi, ())
        return None

    def pointed(self, ptr):
        """The struct name a strong pointer points at (nothing is read), or None."""
        if not (isinstance(ptr, tuple) and ptr and ptr[0] == "ptr") or ptr[1] >= self.n_struct:
            return None
        return self.struct_name(ptr[1])

    def follow(self, ptr):
        """The properties of the instance a strong pointer points at, and its struct's name; None for an empty pointer."""
        if not (isinstance(ptr, tuple) and ptr and ptr[0] == "ptr") or ptr[1] >= self.n_struct or ptr[2] >= self.maps[ptr[1]][0]:
            return None
        return self.struct_name(ptr[1]), self.read(ptr[1], self.inst_off(ptr[1], ptr[2]))


def ship_facts(dc, items=None):
    """{class name: {"name": key, "desc": key, "role": key, "career": key}} for every ship (an entity with vehicle parameters, or an attachable
    named `@vehicle_...`), the values being the game's text keys (`@vehicle_NameAEGS_Gladius`), not text.
    When `items` is a dict it also gets {lowercase class: {"name": text key, "type", "sub"}} for every other entity that has an `@item_Name...` text (weapons, armor, gadgets)."""
    ecd = dc.struct_index("EntityClassDefinition")
    if ecd is None:
        raise DcbError("DataCore has no EntityClassDefinition")
    out = {}
    for i, si in enumerate(dc.record_structs()):
        if si != ecd:
            continue
        rec = dc.record(i)
        cls = rec["name"].split(".", 1)[-1]
        root = dc.read(ecd, dc.inst_off(ecd, rec["inst"]))
        facts, attach = None, None
        for c in root.get("Components", ()):
            got = dc.follow(c)
            if got is None:
                continue
            kind, props = got
            if kind == "VehicleComponentParams":
                facts = {"name": props.get("vehicleName"), "desc": props.get("vehicleDescription"), "role": props.get("vehicleRole"), "career": props.get("vehicleCareer")}
            elif kind == "SAttachableComponentParams":
                ad = props.get("AttachDef") or {}
                attach = (ad.get("Localization") or {}).get("Name")
                if items is not None and isinstance(attach, str) and attach.lower().startswith("@item_name"):
                    items[cls.lower()] = {"name": attach, "type": str(ad.get("Type") or "").replace("enum:", ""), "sub": str(ad.get("SubType") or "").replace("enum:", "")}
        if facts is not None and not facts["name"] and isinstance(attach, str) and attach.startswith("@vehicle_"):
            facts["name"] = attach
        elif facts is None and isinstance(attach, str) and attach.lower().startswith("@vehicle_name"):
            facts = {"name": attach, "desc": None, "role": None, "career": None}
        if facts and facts["name"]:
            out[cls] = {k: v for k, v in facts.items() if isinstance(v, str) and v.startswith("@")}
    return out

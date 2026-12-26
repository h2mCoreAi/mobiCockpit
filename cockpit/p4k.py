"""A tiny read-only reader for the game's Data.p4k (a ZIP64 archive; most entries are zstd-compressed).

AGENTS.md rule 2 / H1: this opens the archive FILE on disk, read-only and in pieces, the same way `schema.py` reads StarCitizen.exe.
It never touches the game process. It writes nothing. It only finds and unpacks the few small entries we need (the default
keybind profile and the text file with the action names); it is not a general extractor.
"""
import struct
import zlib

from .errors import OwnWords

EOCD = b"PK\x05\x06"
EOCD64_LOC = b"PK\x06\x07"
CHUNK = 4 * 1024 * 1024
OVERLAP = 3 * 65536 + 46                  # one whole record at its largest, so none is lost between two chunks
FFFF32 = 0xFFFFFFFF


class P4kError(OwnWords):
    pass


def _central_directory(f, size):
    """(offset, byte size, entry count) of the central directory, through the ZIP64 end record when there is one."""
    f.seek(max(0, size - 65536 - 22))
    tail = f.read()
    i = tail.rfind(EOCD)
    if i < 0:
        raise P4kError("not a zip archive")
    _, _, _, n_disk, n_total, cd_size, cd_off, _ = struct.unpack("<IHHHHIIH", tail[i:i + 22])
    j = tail.rfind(EOCD64_LOC, 0, i)
    if j >= 0 and (cd_off == FFFF32 or n_total == 0xFFFF or cd_size == FFFF32):
        off64 = struct.unpack("<IIQI", tail[j:j + 20])[2]
        f.seek(off64)
        rec = f.read(56)
        if rec[:4] != b"PK\x06\x06":
            raise P4kError("bad zip64 end record")
        _, _, _, _, _, _, _, n_total, cd_size, cd_off = struct.unpack("<IQHHIIQQQQ", rec)
    return cd_off, cd_size, n_total


def _entry(buf, pos):
    """Parse one central-directory record at buf[pos]; returns (entry dict, next position) or None when the buffer ends inside it."""
    if pos + 46 > len(buf):
        return None
    sig, _, _, flags, method, _, _, _, csz, usz, nl, el, cl, _, _, _, lho = struct.unpack("<IHHHHHHIIIHHHHHII", buf[pos:pos + 46])
    if sig != 0x02014B50:
        raise P4kError("corrupt central directory")
    end = pos + 46 + nl + el + cl
    if end > len(buf):
        return None
    name = buf[pos + 46:pos + 46 + nl].decode("utf-8", "replace")
    extra = buf[pos + 46 + nl:pos + 46 + nl + el]
    k = 0
    while k + 4 <= len(extra):                                   # ZIP64 extra field: only the fields that read 0xFFFFFFFF are present, in this order
        hid, hsz = struct.unpack("<HH", extra[k:k + 4])
        if hid == 1:
            vals = extra[k + 4:k + 4 + hsz]
            n = 0
            if usz == FFFF32 and n + 8 <= len(vals):
                usz = struct.unpack("<Q", vals[n:n + 8])[0]; n += 8
            if csz == FFFF32 and n + 8 <= len(vals):
                csz = struct.unpack("<Q", vals[n:n + 8])[0]; n += 8
            if lho == FFFF32 and n + 8 <= len(vals):
                lho = struct.unpack("<Q", vals[n:n + 8])[0]; n += 8
            break
        k += 4 + hsz
    return {"name": name, "method": method, "flags": flags, "csize": csz, "usize": usz, "offset": lho}, end


def find_entries(path, wanted):
    """Scan the central directory in chunks (it is about 450 MB on a real install; never held whole) for names in `wanted`
    (compared case-insensitively with `/` and `\\` treated alike). Stops early when every one is found. Returns {wanted name: entry}."""
    want = {w.replace("\\", "/").lower(): w for w in wanted}
    found = {}
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        cd_off, cd_size, _ = _central_directory(f, size)
        f.seek(cd_off)
        buf, left = b"", cd_size
        names = {k.encode("utf-8"): v for k, v in want.items()}
        while left and len(found) < len(want):
            more = f.read(min(CHUNK, left))
            if not more:
                break
            left -= len(more)
            buf += more
            # the index holds about 1.4 million records: search the bytes for the few wanted names instead of parsing every record
            low = buf.lower().replace(b"\\", b"/")
            for key, asked in names.items():
                if asked in found:
                    continue
                at = low.find(key, 46)
                while at >= 0:
                    head = at - 46
                    if buf[head:head + 4] == b"PK\x01\x02" and struct.unpack_from("<H", buf, head + 28)[0] == len(key):
                        got = _entry(buf, head)
                        if got is not None:                     # else it runs into the next chunk: found again there
                            found[asked] = got[0]
                        break
                    at = low.find(key, at + 1)
            buf = buf[-OVERLAP:]
    return found


def read_entry(path, entry, limit=64 * 1024 * 1024):
    """The unpacked bytes of one entry. Refuses anything encrypted, unknown, or larger than `limit`."""
    if entry["flags"] & 1:
        raise P4kError("entry is encrypted")
    if entry["usize"] > limit or entry["csize"] > limit:
        raise P4kError("entry is too large")
    with open(path, "rb") as f:
        f.seek(entry["offset"])
        h = f.read(30)
        if len(h) < 30:
            raise P4kError("the file ends inside a header")
        sig, _, _, _, _, _, _, _, _, nl, el = struct.unpack("<IHHHHHIIIHH", h)
        if sig != 0x04034B50:
            raise P4kError("bad local header")
        f.seek(nl + el, 1)
        blob = f.read(entry["csize"])
    m = entry["method"]
    if m == 0:
        out = blob
    elif m == 8:
        try:
            out = zlib.decompressobj(-15).decompress(blob, entry["usize"] + 1)          # never more than the index promised: the check below refuses it
        except zlib.error:
            raise P4kError("damaged data")
    elif m == 100:
        try:
            from compression import zstd              # Python 3.14+
        except ImportError:
            raise P4kError("zstd needs Python 3.14 or newer")
        out = b""
        try:
            while blob and len(out) <= entry["usize"]:            # an entry may be several frames
                d = zstd.ZstdDecompressor()
                out += d.decompress(blob, entry["usize"] + 1 - len(out))
                blob = d.unused_data if d.eof else b""
        except zstd.ZstdError:
            raise P4kError("damaged data")
    else:
        raise P4kError("unsupported compression method %d" % m)
    if len(out) != entry["usize"]:
        raise P4kError("size mismatch after unpacking")
    return out

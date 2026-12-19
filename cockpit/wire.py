"""Schema-less protobuf wire-format decoder/encoder.

The game's .proto is embedded in the exe and changes per patch, so the app
never needs it: frames are decoded into flat {"path": value} maps where a path
is the dotted field numbers, e.g. "2.1" or "3.4[1]" for repeated fields.
"""
import math
import re
import struct


class WireError(ValueError):
    pass


def _varint(buf, i):
    shift = result = 0
    while True:
        if i >= len(buf) or shift > 63:
            raise WireError("bad varint")
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, i
        shift += 7


def parse(buf):
    """Return [(field_no, wire_type, raw)] or raise WireError."""
    out, i = [], 0
    while i < len(buf):
        key, i = _varint(buf, i)
        field, wt = key >> 3, key & 7
        if field == 0:
            raise WireError("field 0")
        if wt == 0:
            v, i = _varint(buf, i)
        elif wt == 1:
            v, i = buf[i:i + 8], i + 8
        elif wt == 5:
            v, i = buf[i:i + 4], i + 4
        elif wt == 2:
            n, i = _varint(buf, i)
            v, i = buf[i:i + n], i + n
            if len(v) != n:
                raise WireError("truncated")
        else:
            raise WireError("wire type %d" % wt)
        if wt in (1, 5) and len(v) != (8 if wt == 1 else 4):
            raise WireError("truncated")
        out.append((field, wt, v))
    return out


def _f32(raw):
    f = struct.unpack("<f", raw)[0]
    if math.isfinite(f) and (f == 0 or 1e-6 <= abs(f) < 1e9):
        return round(f, 4)
    return struct.unpack("<I", raw)[0]


def _typed_f32(raw):
    f = struct.unpack("<f", raw)[0]
    # the game uses FLT_MAX / NaN as "no value" (e.g. altitude in a hangar)
    return round(f, 4) if math.isfinite(f) and abs(f) < 3e38 else None


def _typed_f64(raw):
    f = struct.unpack("<d", raw)[0]
    return round(f, 6) if math.isfinite(f) and abs(f) < 1e300 else None


def _f64(raw):
    f = struct.unpack("<d", raw)[0]
    if math.isfinite(f) and (f == 0 or 1e-9 <= abs(f) < 1e12):
        return round(f, 6)
    return struct.unpack("<Q", raw)[0]


def _text(raw):
    try:
        s = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return s if s and all(c.isprintable() for c in s) else None


_IDX = re.compile(r"\[\d+\]")


def flatten(buf, prefix="", depth=0, out=None, types=None):
    """types: optional {schema path: 'float'|'double'|...}; when the schema says
    a fixed32/fixed64 field is a float it is decoded as one, no guessing."""
    out = {} if out is None else out
    fields = parse(buf)
    counts = {}
    for f, _, _ in fields:
        counts[f] = counts.get(f, 0) + 1
    seen = {}
    for f, wt, raw in fields:
        idx = seen.get(f, 0)
        seen[f] = idx + 1
        path = "%s%d" % (prefix, f) + ("[%d]" % idx if counts[f] > 1 else "")
        if wt == 0:
            out[path] = raw
        elif wt == 5:
            t = types.get(_IDX.sub("", path)) if types else None
            out[path] = _typed_f32(raw) if t == "float" else _f32(raw)
        elif wt == 1:
            t = types.get(_IDX.sub("", path)) if types else None
            out[path] = _typed_f64(raw) if t == "double" else _f64(raw)
        else:
            t = types.get(_IDX.sub("", path)) if types else None
            if t in ("string", "bytes"):                 # the schema knows: a short name can also look like a valid nested message
                s = _text(raw) if t == "string" else None
                out[path] = s if s is not None else raw.hex() if raw else ""
                continue
            size = 4 if t == "float" else 8 if t == "double" else 0
            if size and raw and len(raw) % size == 0:     # a packed repeated float or double (proto3 packs them: e.g. 3.2.10.2, the shield faces): one value per item, like the unpacked form
                dec = _typed_f32 if size == 4 else _typed_f64
                vals = [dec(raw[i:i + size]) for i in range(0, len(raw), size)]
                if len(vals) == 1:
                    out[path] = vals[0]
                else:
                    for k, x in enumerate(vals):
                        out["%s[%d]" % (path, k)] = x
                continue
            sub = None
            if raw and depth < 8:
                try:
                    sub = {}
                    flatten(raw, path + ".", depth + 1, sub, types)
                except WireError:
                    sub = None
            txt = None if sub else _text(raw)
            if sub:
                out.update(sub)
            elif txt is not None:
                out[path] = txt
            elif raw:
                out[path] = raw.hex()
    return out


# -- encoder (used by the mock server and tests) ---------------------------

def _enc_varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def encode(msg):
    """msg: {field_no: value}; float->fixed32, int/bool->varint, str->bytes,
    dict->submessage, list->repeated."""
    out = bytearray()
    for f, v in msg.items():
        for item in (v if isinstance(v, list) else [v]):
            if isinstance(item, bool):
                out += _enc_varint(f << 3) + _enc_varint(int(item))
            elif isinstance(item, int):
                out += _enc_varint(f << 3) + _enc_varint(item)
            elif isinstance(item, float):
                out += _enc_varint(f << 3 | 5) + struct.pack("<f", item)
            else:
                data = encode(item) if isinstance(item, dict) else item.encode()
                out += _enc_varint(f << 3 | 2) + _enc_varint(len(data)) + data
    return bytes(out)

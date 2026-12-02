"""Extract the telemetry schema embedded in StarCitizen.exe and write a
path->name label map for the dashboard.

Reads the exe FILE on disk, read-only, in chunks. It never opens the running
process. Usage: python tools/extract_schema.py <path to StarCitizen.exe>
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from cockpit.wire import _varint

PREFIX = b"sc/game/telemetry/"
CHUNK = 64 << 20
OVERLAP = 1 << 20


def parse_prefix(buf, start, max_field=12, limit=2 << 20):
    """Parse top-level FileDescriptorProto fields from start; stop at first
    thing that isn't one. Returns [(field, wire, value)]."""
    out, i = [], start
    while i < len(buf) and i - start < limit:
        try:
            key, j = _varint(buf, i)
            f, wt = key >> 3, key & 7
            if not 1 <= f <= max_field or wt not in (0, 2):
                break
            if wt == 0:
                v, j = _varint(buf, j)
            else:
                n, j = _varint(buf, j)
                v = buf[j:j + n]
                if len(v) != n:
                    break
                j += n
        except Exception:
            break
        out.append((f, wt, v))
        i = j
    return out


def fields(buf):
    out, i = [], 0
    while i < len(buf):
        key, i = _varint(buf, i)
        f, wt = key >> 3, key & 7
        if wt == 0:
            v, i = _varint(buf, i)
        elif wt == 2:
            n, i = _varint(buf, i)
            v, i = buf[i:i + n], i + n
        elif wt == 1:
            v, i = buf[i:i + 8], i + 8
        elif wt == 5:
            v, i = buf[i:i + 4], i + 4
        else:
            raise ValueError("wt")
        out.append((f, wt, v))
    return out


TYPES = {1: "double", 2: "float", 3: "int64", 4: "uint64", 5: "int32", 6: "fixed64", 7: "fixed32",
         8: "bool", 9: "string", 11: "message", 12: "bytes", 13: "uint32", 14: "enum", 17: "sint32", 18: "sint64"}


def parse_message(raw):
    m = {"name": "", "fields": [], "nested": [], "enums": []}
    for f, wt, v in fields(raw):
        if f == 1:
            m["name"] = v.decode()
        elif f == 2:
            fd = {"name": "", "number": 0, "type": "", "type_name": "", "label": 1}
            for ff, _, vv in fields(v):
                if ff == 1:
                    fd["name"] = vv.decode()
                elif ff == 3:
                    fd["number"] = vv
                elif ff == 4:
                    fd["label"] = vv
                elif ff == 5:
                    fd["type"] = TYPES.get(vv, str(vv))
                elif ff == 6:
                    fd["type_name"] = vv.decode()
            m["fields"].append(fd)
        elif f == 3:
            m["nested"].append(parse_message(v))
        elif f == 4:
            m["enums"].append(parse_enum(v))
    return m


def parse_enum(raw):
    e = {"name": "", "values": {}}
    for ff, _, vv in fields(raw):
        if ff == 1:
            e["name"] = vv.decode()
        elif ff == 2:
            n, num = "", 0
            for f3, _, v3 in fields(vv):
                if f3 == 1:
                    n = v3.decode()
                elif f3 == 2:
                    num = v3
            e["values"][num] = n
    return e


def parse_file(entries):
    fd = {"name": "", "package": "", "messages": [], "enums": [], "services": []}
    for f, wt, v in entries:
        if f == 1:
            fd["name"] = v.decode()
        elif f == 2:
            fd["package"] = v.decode()
        elif f == 4:
            fd["messages"].append(parse_message(v))
        elif f == 5:
            fd["enums"].append(parse_enum(v))
        elif f == 6:
            svc = {"name": "", "methods": []}
            for ff, _, vv in fields(v):
                if ff == 1:
                    svc["name"] = vv.decode()
                elif ff == 2:
                    meth = {}
                    for f3, _, v3 in fields(vv):
                        if f3 == 1:
                            meth["name"] = v3.decode()
                        elif f3 == 2:
                            meth["input"] = v3.decode()
                        elif f3 == 3:
                            meth["output"] = v3.decode()
                        elif f3 == 6:
                            meth["server_streaming"] = bool(v3)
                    svc["methods"].append(meth)
            fd["services"].append(svc)
    return fd


def scan(path):
    found = {}
    size = pathlib.Path(path).stat().st_size
    with open(path, "rb") as fh:
        pos = 0
        while pos < size:
            fh.seek(pos)
            buf = fh.read(CHUNK + OVERLAP)
            i = 0
            while True:
                i = buf.find(PREFIX, i)
                if i < 0:
                    break
                if i >= 2 and buf[i - 2] == 0x0A and i < CHUNK:
                    n = buf[i - 1]
                    name = buf[i:i + n]
                    if name.endswith(b".proto") and len(name) == n:
                        entries = parse_prefix(buf, i - 2)
                        if any(f in (4, 6) for f, _, _ in entries):
                            try:
                                fd = parse_file(entries)
                                found[fd["name"]] = fd
                            except Exception as e:
                                print("skip", name, e)
                i += 1
            pos += CHUNK
    return found


def build_labels(files):
    msgs, enums = {}, {}

    def reg(prefix, m):
        full = "%s.%s" % (prefix, m["name"])
        msgs[full] = m
        for e in m["enums"]:
            enums["%s.%s" % (full, e["name"])] = e["values"]
        for n in m["nested"]:
            reg(full, n)

    for fd in files.values():
        for e in fd["enums"]:
            enums["." + fd["package"] + "." + e["name"]] = e["values"]
        for m in fd["messages"]:
            reg("." + fd["package"], m)
    roots = []
    for fd in files.values():
        for s in fd["services"]:
            for meth in s["methods"]:
                if meth["name"] == "TelemetryStream":
                    roots.append(meth["output"])
    labels = {}

    def walk(full, path, trail, depth=0):
        m = msgs.get(full)
        if not m or depth > 8:
            return
        for fd in m["fields"]:
            p = "%s%d" % (path, fd["number"])
            t = trail + [fd["name"]]
            labels[p] = {"name": ".".join(t), "type": fd["type"] if fd["type"] != "message" else fd["type_name"],
                         "repeated": fd["label"] == 3}
            if fd["type"] == "enum":
                labels[p]["enum"] = {str(k): v for k, v in enums.get(fd["type_name"], {}).items()}
            if fd["type"] == "message":
                walk(fd["type_name"], p + ".", t, depth + 1)
    for r in roots:
        walk(r, "", [])
    return roots, labels


if __name__ == "__main__":
    exe = sys.argv[1]
    files = scan(exe)
    print("descriptor files found:", list(files))
    out = pathlib.Path(__file__).resolve().parents[1]
    (out / "schema_dump.json").write_text(json.dumps(files, indent=1, default=str), encoding="utf-8")
    roots, labels = build_labels(files)
    print("TelemetryStream response type(s):", roots, " labelled paths:", len(labels))
    (out / "cockpit" / "static" / "labels.json").write_text(json.dumps(labels, indent=1), encoding="utf-8")

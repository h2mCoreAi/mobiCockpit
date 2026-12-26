"""Schema extraction and first-run setup.

The telemetry field names live in descriptors embedded in StarCitizen.exe. This module reads that FILE on
disk (read-only, in chunks; never the running process) and builds labels.json in the user's data folder.
Nothing derived from the game is shipped with the app: each player generates their own copy, on first start
and again whenever the game build changes. Also reads the small build_manifest.id next to the install.
"""
import json
import logging
import os
import pathlib
import threading

from .wire import _varint

log = logging.getLogger(__name__)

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
                            except Exception:
                                log.exception("a part of the game's field names could not be read")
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


# ------------------------------------------------------------------ setup manager
def exe_for(game_dir):
    return pathlib.Path(game_dir) / "Bin64" / "StarCitizen.exe"


def fingerprint(game_dir):
    """What identifies a game build: manifest version plus exe size and mtime. None if the exe is not there."""
    exe = exe_for(game_dir)
    try:
        st = exe.stat()
    except OSError:
        return None
    version = None
    try:
        version = json.loads((pathlib.Path(game_dir) / "build_manifest.id").read_text(encoding="utf-8"))["Data"]["Version"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"version": version, "size": st.st_size, "mtime": int(st.st_mtime)}


def _atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


class Setup:
    """Keeps `labels` / `types` (shared dicts, updated in place so running threads see changes) in step with
    the installed game, and publishes progress as state.setup."""

    def __init__(self, state, data_dir, labels, types, static_labels=None, find_dir=None):
        self.state, self.labels, self.types = state, labels, types
        self.data = pathlib.Path(data_dir)
        self.lpath, self.mpath = self.data / "labels.json", self.data / "labels.meta.json"
        self.static = pathlib.Path(static_labels) if static_labels else None
        self.find_dir = find_dir or (lambda: None)
        self.lock = threading.Lock()
        self.running = False
        self.game_dir = None            # the game folder in use; the Game.log reader follows it

    def _publish(self, st, msg, game_dir=None, **kw):
        self.state.set_setup(dict({"state": st, "message": msg, "game_dir": str(game_dir) if game_dir else None}, **kw))

    def _apply(self, labels):
        types = {p: v["type"] for p, v in labels.items()}
        for cur, new in ((self.labels, labels), (self.types, types)):   # never empty while other threads read them
            cur.update(new)
            for k in [k for k in cur if k not in new]:
                del cur[k]

    def _load(self, path):
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(d, dict) and d:
                self._apply(d)
                return True
        except (OSError, ValueError):
            pass
        return False

    def start(self, game_dir):
        """Decide what to do at launch. game_dir may be None (not found)."""
        self.game_dir = game_dir
        have = self._load(self.lpath)
        fp = fingerprint(game_dir) if game_dir else None
        meta = {}
        try:
            meta = json.loads(self.mpath.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        if have and fp and meta.get("fp") == fp:
            return self._publish("ok", "Schema matches the installed game.", game_dir, version=fp["version"])
        if have and fp:
            self._publish("running", "The game was updated; refreshing the field names from your game files.", game_dir)
            return self.extract_async(game_dir)
        if have:
            return self._publish("ok", "Game folder not found; using the saved schema.", game_dir)
        if self.static and self._load(self.static):
            return self._publish("ok", "Using development labels (cockpit/static/labels.json).", game_dir)
        if fp:
            self._publish("running", "First start: reading the field names from your game files (a few seconds).", game_dir)
            return self.extract_async(game_dir)
        self._publish("missing", "Star Citizen folder not found. Enter the LIVE folder (the one containing Bin64).", game_dir)

    def extract_async(self, game_dir):
        with self.lock:
            if self.running:
                return
            self.running = True
        threading.Thread(target=self._extract, args=(game_dir,), daemon=True).start()

    def _extract(self, game_dir):
        try:
            fp = fingerprint(game_dir)
            if not fp:
                raise ValueError("StarCitizen.exe not found under %s" % game_dir)
            files = scan(exe_for(game_dir))
            roots, labels = build_labels(files)
            if not labels:
                raise ValueError("no telemetry schema found in this StarCitizen.exe")
            _atomic_write(self.lpath, json.dumps(labels, indent=1))
            _atomic_write(self.mpath, json.dumps({"fp": fp, "game_dir": str(game_dir)}))
            self._apply(labels)
            self._publish("ok", "Schema ready (%d fields)." % len(labels), game_dir, version=fp["version"])
        except Exception as e:                       # shown to the user; never crash the app over this
            log.exception("the field names could not be read from the game")
            self._publish("error", "Could not read the schema: %s" % e, game_dir)
        finally:
            self.running = False
            if self.game_dir is not None and str(self.game_dir) != str(game_dir):   # the folder was changed while this ran: read the new one
                self.extract_async(self.game_dir)

    def set_game_dir(self, path):
        """From the setup form. Returns (ok, message)."""
        p = pathlib.Path(str(path).strip().strip('"'))
        if not exe_for(p).is_file():
            return False, "No Bin64/StarCitizen.exe in that folder."
        self.game_dir = p
        self._publish("running", "Reading the field names from your game files (a few seconds).", p)
        self.extract_async(p)
        return True, str(p)

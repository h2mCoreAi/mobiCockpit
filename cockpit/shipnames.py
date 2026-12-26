"""Ship names for the Hangar, from the game's own text file on this PC (AGENTS.md rule 2 / H1: files on disk only, never the process).

Source, read-only: the `vehicle_name...` lines of `Data/Localization/english/global.ini`: the file on disk when there is one (a text pack may have
improved it), else the copy inside `Data.p4k`. A ship's text key is its class name with `vehicle_name` in front (`AEGS_Gladius` ->
`vehicle_nameaegs_gladius`). That holds for most ships, but not for variants (Wikelo, Executive, Rescue...) whose key names something else, and
reading the real class -> key link would need the game's database, which we do not read. So a lookup tries the whole class first and then
shorter prefixes of it, and says which it did:
  * `approx` False: the whole class had a text of its own (checked against a full export of the game's data: right 249 of 252 times);
  * `approx` True: only a shorter class matched, so the name is the base ship's ("Aegis Sabre Firebird" for a Wikelo version of it), or the
    class has exactly one longer text (`ANVL_C8R_Pisces` -> the one `..._Pisces_Rescue` text); more than one longer text is not guessed.
When the game's database (`Data/Game2.dcb`, read by `dcb.py`) can be read, it gives each ship's real text keys, so the name is exact (`approx`
False), the Pisces gets its Rescue name, and the ship's role and career come with it. When it cannot (another game version, a damaged file) the
lookups above still work. Nothing matched -> no name, and the page keeps showing the class. The result is cached as `shipnames.json` next to `settings.json` (our own file,
never shipped, never uploaded: the game's texts must not leave the player's PC) and rebuilt when `Data.p4k` or the on-disk `global.ini` changes.
Nothing is ever written to the game folder.
"""
import json
import logging
import os
import pathlib
import re
import threading
import time

from . import dcb, errors, keydefaults, p4k

log = logging.getLogger(__name__)

CACHE_NAME = "shipnames.json"
VERSION = 3                                   # bump when the cached shape changes
PREFIX = "vehicle_name"
DCB_ENTRY = "Data/Game2.dcb"
EXTRA = ("vehicle_class_", "vehicle_focus_")      # role and career texts
ITEM = "item_name"                            # weapons, armor and gadgets: `item_NameBEHR_Rifle_Ballistic_01`
MAX_INI = 64 * 1024 * 1024                    # the real file is about 12 MB
_CLS = re.compile(r"^[A-Za-z0-9_]{3,80}$")
_TAGS = re.compile(r"<[^>]*>")
MAX_ASK = 80                                  # classes answered per request
RETRY_SECS = 60                               # a failed build is tried again after this long (a locked file during a patch is not permanent)


def ini_path(game_dir):
    return pathlib.Path(game_dir) / "Data" / "Localization" / "english" / "global.ini" if game_dir else None


def fingerprint(game_dir, archive):
    st = os.stat(archive)
    ini = None
    try:
        s2 = os.stat(ini_path(game_dir))
        ini = [s2.st_size, s2.st_mtime_ns]
    except (OSError, TypeError):
        pass
    return {"v": VERSION, "p4k": [st.st_size, st.st_mtime_ns], "ini": ini}


def _ini_text(game_dir, archive):
    """The English global.ini: the file on disk when it is a sane size, else the copy inside Data.p4k. None when neither exists."""
    disk = ini_path(game_dir)
    try:
        if disk and disk.is_file() and disk.stat().st_size < MAX_INI:
            return disk.read_bytes().decode("utf-8-sig", "replace")
    except OSError:
        pass
    entries = p4k.find_entries(archive, [keydefaults.GLOBAL_INI])
    if keydefaults.GLOBAL_INI in entries:
        return p4k.read_entry(archive, entries[keydefaults.GLOBAL_INI], limit=MAX_INI).decode("utf-8-sig", "replace")
    return None


@dcb.one_at_a_time
def build(game_dir, archive=None):
    """{"names": {class-like key (lowercase, `vehicle_name` removed): English text}} for every ship text line in the game's global.ini."""
    archive = archive or keydefaults.p4k_path(game_dir)
    if archive is None:
        raise p4k.P4kError("Data.p4k not found")
    text = _ini_text(game_dir, archive)
    if not text:
        raise p4k.P4kError("the game's English text file was not found")
    names, extra, inames = {}, {}, {}
    for line in text.splitlines():
        k, sep, v = line.partition("=")
        if not sep:
            continue
        k = k.strip().lower()
        if k.endswith(",p"):
            k = k[:-2]
        is_extra = k.startswith(EXTRA)
        is_item = k.startswith(ITEM)
        if not (k.startswith(PREFIX) or is_extra or is_item):
            continue
        v = _TAGS.sub("", v.replace("\\n", " ")).strip()
        if is_item:
            if v:
                inames[k] = v
            continue
        if v and is_extra:
            extra[k] = v
        elif v and len(k) > len(PREFIX):
            names[k[len(PREFIX):]] = v
    out = {"names": names, "ships": {}, "items": {}}
    try:
        out["ships"] = _exact(archive, names, extra, inames, out["items"])
    except dcb.DcbError:                                             # a database this reader does not know: the text lookups still work (cached, it will not change until the next update)
        pass
    except Exception:                                                # a failed read (memory, a locked file): same fallback now, but not cached, so it is tried again
        out["retry"] = True
    return out


def _key(ref):
    """`@vehicle_NameAEGS_Gladius` -> `vehicle_nameaegs_gladius` (how the text file spells it)."""
    return ref[1:].lower() if isinstance(ref, str) and ref.startswith("@") else None


def _exact(archive, names, extra, inames=None, items_out=None):
    """{class: {"name", "role"?, "career"?}} from the database's text keys and the English texts, for the ships whose name text exists."""
    entries = p4k.find_entries(archive, [DCB_ENTRY])
    if DCB_ENTRY not in entries:
        return {}
    core = dcb.DataCore(p4k.read_entry(archive, entries[DCB_ENTRY], limit=dcb.MAX_FILE))
    out, raw = {}, ({} if items_out is not None else None)
    ships = dcb.ship_facts(core, raw)
    for cls, f in (raw or {}).items():                                 # item class -> English name, type, subtype
        t = (inames or {}).get(_key(f["name"]) or "")
        if t:
            items_out[cls] = {"name": t, "type": f["type"], "sub": f["sub"]}
    for cls, f in ships.items():
        k = _key(f.get("name"))
        name = names.get(k[len(PREFIX):]) if k and k.startswith(PREFIX) else None
        if not name:
            continue
        r = {"name": name}
        for field in ("role", "career"):
            t = extra.get(_key(f.get(field)) or "")
            if t:
                r[field] = t
        out[cls] = r
    return out


def resolve(names, cls, ships=None):
    """{"name": text, "approx": bool} for a ship class, or None. The database's own answer first (`ships`), else tries the whole class, then shorter prefixes down to maker + one word,
    then the single longer text that starts with the class (never a choice between several)."""
    if not isinstance(cls, str) or not _CLS.match(cls):
        return None
    exact = (ships or {}).get(cls)
    if exact:
        return dict(exact, approx=False)
    parts = cls.split("_")
    for n in range(len(parts), 1, -1):
        hit = names.get("_".join(parts[:n]).lower())
        if hit:
            return {"name": hit, "approx": n < len(parts)}
    low = cls.lower() + "_"
    longer = [k for k in names if k.startswith(low) and not k.endswith("_short")]          # `_short` lines are the short display names, not other ships
    if len(longer) == 1:
        return {"name": names[longer[0]], "approx": True}
    return None


class ShipNames:
    """Loads the cached names or builds them on a background thread (a second, or a few when they come out of Data.p4k). `lookup()` never blocks."""

    def __init__(self, get_game_dir, data_dir=None, builder=build):
        self.get_game_dir, self.builder = get_game_dir, builder
        self.cache = pathlib.Path(data_dir) / CACHE_NAME if data_dir else None
        self._lock = threading.Lock()
        self._data, self._fp, self._state, self._msg, self._thread = None, None, "idle", "", None
        self._err_t = 0.0

    def _load_cache(self, fp):
        if self.cache is None:
            return None
        try:
            d = json.loads(self.cache.read_text(encoding="utf-8"))
            return d["data"] if d.get("fp") == fp and isinstance(d["data"].get("names"), dict) else None
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def _save_cache(self, fp, data):
        if self.cache is None:
            return
        try:
            tmp = self.cache.with_suffix(".tmp")
            tmp.write_text(json.dumps({"fp": fp, "data": data}), encoding="utf-8")
            os.replace(tmp, self.cache)
        except OSError:
            pass                                                     # a cache that cannot be written only costs a rebuild next time

    def _run(self, game_dir, archive, fp):
        try:
            data = self.builder(game_dir, archive)
            retry = bool(data.pop("retry", False))
            if not retry:
                self._save_cache(fp, data)
            with self._lock:
                self._data, self._fp, self._state, self._msg = data, fp, "ready", ""
                self._err_t = time.monotonic() if retry else 0.0
        except Exception as e:                                       # a damaged archive can raise zlib.error or struct.error: never leave the state on "building"
            log.exception("the ship names could not be read from the game")
            with self._lock:
                self._data, self._fp, self._state, self._msg = None, fp, "error", errors.plain(e)
                self._err_t = time.monotonic()

    def _get(self):
        game_dir = self.get_game_dir()
        archive = keydefaults.p4k_path(game_dir)
        if archive is None:
            return None, {"state": "missing", "message": "Data.p4k was not found in the game folder."}
        try:
            fp = fingerprint(game_dir, archive)
        except OSError:
            return None, {"state": "missing", "message": "Data.p4k could not be read."}
        with self._lock:
            stale = self._state == "ready" and self._err_t and time.monotonic() - self._err_t > RETRY_SECS        # ready without the database after a failed read
            if self._fp == fp and not stale and (self._state == "ready" or (self._state == "error" and time.monotonic() - self._err_t < RETRY_SECS)):
                return self._data, {"state": self._state, "message": self._msg}
            if self._state == "building" and self._fp == fp:
                return None, {"state": "building", "message": "Reading the ship names (once per game update)."}
            cached = self._load_cache(fp)
            if cached is not None:
                self._data, self._fp, self._state, self._msg = cached, fp, "ready", ""
                return cached, {"state": "ready", "message": ""}
            self._fp, self._state, self._msg = fp, "building", ""
            self._thread = threading.Thread(target=self._run, args=(game_dir, archive, fp), daemon=True)
            self._thread.start()
        return None, {"state": "building", "message": "Reading the ship names (once per game update)."}

    def lookup(self, classes, items=False):
        """GET /api/shipnames?c=A,B: {"state", "message", "names": {class: {"name", "approx"}}}; classes with no text are left out.
        `items=True` (`&k=item`, the Loadout) answers from the weapon, armor and gadget names only: an item class is never given a ship's name."""
        data, st = self._get()
        out = {}
        if data:
            known = data.get("items") or {}
            for c in list(classes or [])[:MAX_ASK]:
                it = known.get(c.lower()) if isinstance(c, str) else None
                r = dict(it, approx=False) if it else (None if items else resolve(data["names"], c, data.get("ships")))
                if r:
                    out[c] = r
        return {"state": st["state"], "message": st["message"], "names": out}

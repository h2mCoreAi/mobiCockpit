"""What an accepted contract can pay, for the Missions tab (AGENTS.md rule 2 / H1: files on disk only, never the process).

`Game.log` names an accepted contract only by its displayed title and a per-mission id, and the game's database holds many contracts under one title
(different difficulty, reward or blueprint pool). So the title leads to a *set* of contracts, and this module summarises that set as ranges:
reputation (the same per-faction amounts the text pack prints in a title), cooldown, how many of them carry blueprint rewards, the rank needed, and
which factions pay. Measured on one player's logs: about 7 accepted contracts in 10 match exactly one title pattern; for roughly 6 in 10 of those the
contracts behind the title differ in reputation, which is why the page shows a range, never one number. Titles with a place name in them are matched
by pattern (`~mission(Location)` -> any text); a title that matches no pattern or several is left unanswered.
Source: the vanilla English text and `Data/Game2.dcb` inside `Data.p4k`, built by `textpack.py`'s readers. The summary is cached as `contractinfo.json`
next to `settings.json` (our own file, never shipped or uploaded) and rebuilt when `Data.p4k` changes (a game update). Nothing is written to the game folder.
"""
import collections
import json
import logging
import os
import pathlib
import re
import threading
import time

from . import dcb, errors, keydefaults, p4k, textpack

log = logging.getLogger(__name__)

CACHE_NAME = "contractinfo.json"
VERSION = 3
DCB_ENTRY = "Data/Game2.dcb"
MAX_ASK = 20
MAX_TITLE = 120                                # longer than any real contract title; keeps pattern matching cheap
MIN_LITERAL = 8                                # a title pattern needs this much fixed text, or it would match nearly anything
RETRY_SECS = 60
_PLACE = re.compile(r"~\w+\([^)]*\)")
_TAGS = re.compile(r"<[^>]*>|\[[^\]]*\]")


def normalize(text):
    """A title as compared: tags and [..] flags gone, one-line, lowercase, no trailing colon."""
    t = _TAGS.sub("", str(text).replace("\\n", " "))
    return re.sub(r"\s+", " ", t).strip().rstrip(":").strip().lower()


def fingerprint(archive):
    st = os.stat(archive)
    return {"v": VERSION, "p4k": [st.st_size, st.st_mtime_ns]}


def summarise(group, ini):
    """One title's contracts -> ranges. `rep` is the sorted distinct primary amounts; `cool` (minutes), `bp` and `n` count what the set holds."""
    rep = textpack.title_amounts(group)
    cools = sorted({c["cooldown"] for c in group if c.get("cooldown")})
    ranks, factions = set(), set()
    for c in group:
        if c.get("rank"):
            k = ini.find(c["rank"])
            if k and ini.value(k):
                ranks.add(_TAGS.sub("", ini.value(k)).strip())
        for r in c["rep"]:
            if textpack._short(r["scope"]) not in textpack.SKIP_SCOPES and r["faction_text"]:
                k = ini.find(r["faction_text"])
                if k and ini.value(k):
                    factions.add(_TAGS.sub("", ini.value(k)).strip())
    items = {}
    for c in group:
        for ref, amount in c.get("rewards") or ():
            k = ini.find(ref)
            if k and ini.value(k) and isinstance(amount, (int, float)):
                lo, hi = items.get(_TAGS.sub("", ini.value(k)).strip(), (amount, amount))
                items[_TAGS.sub("", ini.value(k)).strip()] = (min(lo, amount), max(hi, amount))
    return {"mode": textpack.mode_label(group), "items": sorted([n, lo, hi] for n, (lo, hi) in items.items())[:3], "calc": sum(1 for c in group if c.get("calc")), "n": len(group), "rep": [rep[0], rep[-1]] if rep else None, "reps": len(rep), "cool": [cools[0], cools[-1]] if cools else None,
            "bp": sum(1 for c in group if c["pools"]), "rank": sorted(ranks), "factions": sorted(factions)[:4]}


@dcb.one_at_a_time
def build(game_dir, archive=None):
    """{"exact": {title: summary}, "patterns": [[regex, summary], ...]} for every contract title of the game."""
    archive = archive or keydefaults.p4k_path(game_dir)
    if archive is None:
        raise p4k.P4kError("Data.p4k not found")
    E = p4k.find_entries(archive, [keydefaults.GLOBAL_INI, DCB_ENTRY])
    if keydefaults.GLOBAL_INI not in E or DCB_ENTRY not in E:
        raise p4k.P4kError("the game's text or database was not found")
    ini = textpack.IniText(p4k.read_entry(archive, E[keydefaults.GLOBAL_INI], limit=64 * 1024 * 1024).decode("utf-8", "replace"))
    core = dcb.DataCore(p4k.read_entry(archive, E[DCB_ENTRY], limit=dcb.MAX_FILE))
    contracts = textpack.read_contracts(core, textpack.read_items(core))
    groups = collections.defaultdict(list)
    for c in contracts:
        k = ini.find(c["title"]) if c["title"] else None
        if k:
            groups[normalize(ini.value(k))].append(c)
    exact, patterns = {}, []
    for title, group in groups.items():
        s = summarise(group, ini)
        parts = _PLACE.split(title)
        if len(parts) == 1:
            exact[title] = s
        elif sum(map(len, parts)) >= MIN_LITERAL:
            patterns.append(["^" + "[^~]{1,60}".join(re.escape(p) for p in parts) + "$", s])           # a place name is short: bounded, so no runaway backtracking
    return {"exact": exact, "patterns": patterns}


_RX = {}


def _rx(source):
    r = _RX.get(source)
    if r is None:
        r = _RX[source] = re.compile(source)
    return r


def find(data, title):
    """The summary for a displayed title, or None (no match, or a pattern match that is not unique)."""
    t = normalize(title)
    if not t:
        return None
    if t in data["exact"]:
        return data["exact"][t]
    if len(t) > MAX_TITLE:
        return None
    hits = [s for rx, s in data.get("patterns", []) if _rx(rx).match(t)]
    return hits[0] if len(hits) == 1 else None


class ContractInfo:
    """Loads the cached summaries or builds them on a background thread (about 15 s, once per game update). `lookup()` never blocks."""

    def __init__(self, get_game_dir, data_dir=None, builder=build):
        self.get_game_dir, self.builder = get_game_dir, builder
        self.cache = pathlib.Path(data_dir) / CACHE_NAME if data_dir else None
        self._lock = threading.Lock()
        self._data, self._fp, self._state, self._msg, self._err_t = None, None, "idle", "", 0.0

    def _load(self, fp):
        try:
            d = json.loads(self.cache.read_text(encoding="utf-8"))
            return d["data"] if d.get("fp") == fp and isinstance(d["data"].get("exact"), dict) and isinstance(d["data"].get("patterns"), list) else None
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def _save(self, fp, data):
        if self.cache is None:
            return
        try:
            tmp = self.cache.with_suffix(".tmp")
            tmp.write_text(json.dumps({"fp": fp, "data": data}), encoding="utf-8")
            os.replace(tmp, self.cache)
        except OSError:
            pass

    def _run(self, game_dir, archive, fp):
        try:
            data = self.builder(game_dir, archive)
            self._save(fp, data)
            with self._lock:
                self._data, self._fp, self._state, self._msg = data, fp, "ready", ""
        except Exception as e:                                       # a changed database format or a locked file: say so, try again later
            log.exception("the contracts could not be read from the game")
            with self._lock:
                self._data, self._fp, self._state, self._msg, self._err_t = None, fp, "error", errors.plain(e), time.monotonic()

    def _get(self):
        game_dir = self.get_game_dir()
        archive = keydefaults.p4k_path(game_dir)
        if archive is None:
            return None, {"state": "missing", "message": "Data.p4k was not found in the game folder."}
        try:
            fp = fingerprint(archive)
        except OSError:
            return None, {"state": "missing", "message": "Data.p4k could not be read."}
        with self._lock:
            if self._fp == fp and (self._state == "ready" or (self._state == "error" and time.monotonic() - self._err_t < RETRY_SECS)):
                return self._data, {"state": self._state, "message": self._msg}
            if self._state == "building" and self._fp == fp:
                return None, {"state": "building", "message": "Reading the contracts (once per game update)."}
            cached = self._load(fp) if self.cache else None
            if cached is not None:
                self._data, self._fp, self._state, self._msg = cached, fp, "ready", ""
                return cached, {"state": "ready", "message": ""}
            self._fp, self._state, self._msg = fp, "building", ""
            threading.Thread(target=self._run, args=(game_dir, archive, fp), daemon=True, name="contractinfo").start()
        return None, {"state": "building", "message": "Reading the contracts (once per game update)."}

    def lookup(self, titles):
        """GET /api/contractinfo?t=A&t=B: {"state", "message", "info": {title: summary}}; titles with no unique match are left out."""
        data, st = self._get()
        out = {}
        if data:
            for t in list(titles or [])[:MAX_ASK]:
                if isinstance(t, str) and len(t) <= MAX_TITLE:
                    s = find(data, t)
                    if s:
                        out[t] = s
        return {"state": st["state"], "message": st["message"], "info": out}

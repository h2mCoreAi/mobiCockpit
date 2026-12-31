"""What an accepted contract can pay, for the Missions tab (AGENTS.md rule 2 / H1: files on disk only, never the process).

`Game.log` names an accepted contract only by its displayed title and a per-mission id, and the game's database holds many contracts under one title
(different difficulty, reward or blueprint pool). So the title leads to a *set* of contracts, and this module summarises that set as ranges:
reputation (the same per-faction amounts the text pack prints in a title), cooldown, how many of them carry blueprint rewards, the rank needed, and
which factions pay. Measured on one player's logs: about 7 accepted contracts in 10 match exactly one title pattern; for roughly 6 in 10 of those the
contracts behind the title differ in reputation, which is why the page shows a range, never one number. Titles with a place name in them are matched
by pattern (`~mission(Location)` -> any text); a title that matches no pattern or several is left unanswered.
Source: the vanilla English text and `Data/Game2.dcb` inside `Data.p4k`, built by `textpack.py`'s readers. The summary is cached as `contractinfo.json`
next to `settings.json` (our own file, never shipped or uploaded) and rebuilt when `Data.p4k` changes (a game update) or the text file in the game folder
does: a text pack can reword a title (StarStrings puts the route in hauling titles), and the log then has the new wording, so both wordings are known. Nothing is written to the game folder.
"""
import collections
import logging
import os
import re

from . import dcb, keydefaults, p4k, textapply, textpack
from .gamecache import CachedBuild

log = logging.getLogger(__name__)

CACHE_NAME = "contractinfo.json"
VERSION = 3
DCB_ENTRY = "Data/Game2.dcb"
MAX_ASK = 20
MAX_TITLE = 120                                # longer than any real contract title; keeps pattern matching cheap
MIN_LITERAL = 8                                # a title pattern needs this much fixed text, or it would match nearly anything
_PLACE = re.compile(r"~\w+\([^)]*\)")
_TAGS = re.compile(r"<[^>]*>|\[[^\]]*\]")


def normalize(text):
    """A title as compared: tags and [..] flags gone, one-line, lowercase, no trailing colon."""
    t = _TAGS.sub("", str(text).replace("\\n", " "))
    return re.sub(r"\s+", " ", t).strip().rstrip(":").strip().lower()


def fingerprint(archive, game_dir=None):
    st = os.stat(archive)
    fp = {"v": VERSION, "p4k": [st.st_size, st.st_mtime_ns]}
    try:
        t = os.stat(textapply.ini_path(game_dir)) if game_dir else None
        if t:
            fp["text"] = [t.st_size, t.st_mtime_ns]
    except OSError:                                          # no text file in the game folder
        pass
    return fp


def _installed_text(game_dir):
    """The text file in the game folder (a text pack), or None. Only its titles are used."""
    try:
        path = textapply.ini_path(game_dir)
        if path.stat().st_size > textapply.MAX_TEXT:
            return None
        return textpack.IniText(path.read_bytes().decode("utf-8", "replace"))
    except (OSError, TypeError):
        return None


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
    groups, installed = collections.defaultdict(list), _installed_text(game_dir)
    for c in contracts:
        k = ini.find(c["title"]) if c["title"] else None
        if k:
            for title in {normalize(ini.value(k)), normalize(installed.value(k) or "") if installed else ""} - {""}:
                groups[title].append(c)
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
    """The summary for a displayed title, or None (no match, or patterns that match with different summaries)."""
    t = normalize(title)
    if not t:
        return None
    if t in data["exact"]:
        return data["exact"][t]
    if len(t) > MAX_TITLE:
        return None
    hits = [s for rx, s in data.get("patterns", []) if _rx(rx).match(t)]
    return hits[0] if hits and all(s == hits[0] for s in hits) else None          # the game's wording and a text pack's can both match: the same contracts


class ContractInfo(CachedBuild):
    """Loads the cached summaries or builds them on a background thread (about 15 s, once per game update). `lookup()` never blocks."""
    log = log
    failed = "the contracts could not be read from the game"
    building = "Reading the contracts (once per game update)."
    thread_name = "contractinfo"

    def __init__(self, get_game_dir, data_dir=None, builder=build):
        super().__init__(get_game_dir, data_dir, builder, CACHE_NAME)

    def _fingerprint(self, game_dir, archive):
        return fingerprint(archive, game_dir)

    def _valid(self, data):
        return isinstance(data.get("exact"), dict) and isinstance(data.get("patterns"), list)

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

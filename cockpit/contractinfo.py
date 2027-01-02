"""What an accepted contract can pay, for the Missions tab (AGENTS.md rule 2 / H1: files on disk only, never the process).

`Game.log` names an accepted contract only by its displayed title and a per-mission id, and the game's database holds many contracts under one title
(different difficulty, reward or blueprint pool). So the title leads to a *set* of contracts, and this module summarises that set as ranges:
reputation (the same per-faction amounts the text pack prints in a title), cooldown, how many of them carry blueprint rewards, the rank needed, and
which factions pay. Measured on one player's logs: about 7 accepted contracts in 10 match exactly one title pattern; for roughly 6 in 10 of those the
contracts behind the title differ in reputation, which is why the page shows a range, never one number. Titles with a place name in them are matched
by pattern (`~mission(Location)` -> any text); a title that matches no pattern or several is left unanswered.
`Game.log` also carries the id of the accepted contract's definition, which names exactly one contract or subcontract of the database: its facts
(blueprint pools, hauling orders, chain ...) are kept by id beside the title summaries, which stay the fallback.
Source: the vanilla English text and `Data/Game2.dcb` inside `Data.p4k`, built by `textpack.py`'s readers. The summary is cached as `contractinfo.json`
next to `settings.json` (our own file, never shipped or uploaded) and rebuilt when `Data.p4k` changes (a game update) or the text file in the game folder
does: a text pack can reword a title (StarStrings puts the route in hauling titles), and the log then has the new wording, so both wordings are known. Nothing is written to the game folder.
"""
import collections
import json
import logging
import os
import re

from . import dcb, keydefaults, p4k, textapply, textpack
from .gamecache import CachedBuild

log = logging.getLogger(__name__)

CACHE_NAME = "contractinfo.json"
VERSION = 5
DCB_ENTRY = "Data/Game2.dcb"
MAX_ASK = 20
MAX_TITLE = 120                                # longer than any real contract title; keeps pattern matching cheap
MAX_ITEMS, MAX_ORDERS, MAX_CHAIN = 12, 6, 4      # per blueprint pool, per contract, per "after"/"unlocks"
_GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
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


def _text(ini, ref):
    """The English text of a database text key, without tags, on one line; None when there is none."""
    k = ini.find(ref) if ref else None
    t = _TAGS.sub("", (ini.value(k) or "").replace("\\n", " ")) if k else ""
    return re.sub(r"\s+", " ", t).strip().rstrip(":").strip() or None


def index_by_id(defs, ini):
    """`textpack.read_by_id` -> {"ids": {id: n}, "facts": [facts], "pools": [[names, count left out]]}. Equal facts and equal pools are kept once."""
    titles = [None if d["hidden"] else _text(ini, d["title"]) for d in defs]
    granted, needed = collections.defaultdict(set), collections.defaultdict(set)
    for d, title in zip(defs, titles):
        if title and "~" not in title:
            for tag in d["grants"]:
                granted[tag].add(title)
            for tags, _ in d["needs"]:
                for tag in tags:
                    needed[tag].add(title)
    ids, facts, pools, seen_facts, seen_pools = {}, [], [], {}, {}

    def keep(value, table, seen):
        key = json.dumps(value, sort_keys=True)
        if key not in seen:
            seen[key] = len(table)
            table.append(value)
        return seen[key]

    def chain(tags, table):
        names = sorted(set().union(*(table.get(t, ()) for t in tags)))
        return {"titles": names[:MAX_CHAIN], "more": max(0, len(names) - MAX_CHAIN)}

    for d in defs:
        f = summarise([d], ini)
        drops = []
        for chance, keys in d["pools"]:
            names = list(dict.fromkeys(filter(None, (_text(ini, k) for k in keys))))
            if names and isinstance(chance, (int, float)):
                drops.append([round(min(max(chance, 0), 1), 3), keep([names[:MAX_ITEMS], max(0, len(names) - MAX_ITEMS)], pools, seen_pools)])
        orders = [{"name": _text(ini, key), "min": lo, "max": hi, "unit": unit} for key, lo, hi, unit in d["orders"] if _text(ini, key)]
        after = []
        for tags, repeat in d["needs"]:
            g = dict(chain(tags, granted), repeat=repeat)
            if g["titles"] and g not in after:                # the handler, the contract and the subcontract often ask for the same
                after.append(g)
        f.update(blueprints=drops, orders=orders[:MAX_ORDERS], after=after,
                 unlocks=chain(d["grants"], needed),
                 illegal=d["illegal"], share=d["share"], rank_rep=d["rank_rep"])
        ids[d["id"]] = keep(f, facts, seen_facts)
    return {"ids": ids, "facts": facts, "pools": pools}


def exact(data, ident):
    """The facts of the contract with this id (lowercase), or None."""
    n = data["ids"].get(ident)
    if n is None:
        return None
    f = data["facts"][n]
    return dict(f, blueprints=[{"chance": chance, "items": data["pools"][p][0], "more": data["pools"][p][1]} for chance, p in f["blueprints"]])


@dcb.one_at_a_time
def build(game_dir, archive=None):
    """{"exact": {title: summary}, "patterns": [[regex, summary], ...]} for every contract title of the game, and `index_by_id` for every contract."""
    archive = archive or keydefaults.p4k_path(game_dir)
    if archive is None:
        raise p4k.P4kError("Data.p4k not found")
    E = p4k.find_entries(archive, [keydefaults.GLOBAL_INI, DCB_ENTRY])
    if keydefaults.GLOBAL_INI not in E or DCB_ENTRY not in E:
        raise p4k.P4kError("the game's text or database was not found")
    ini = textpack.IniText(p4k.read_entry(archive, E[keydefaults.GLOBAL_INI], limit=64 * 1024 * 1024).decode("utf-8", "replace"))
    core = dcb.DataCore(p4k.read_entry(archive, E[DCB_ENTRY], limit=dcb.MAX_FILE))
    items = textpack.read_items(core)
    contracts = textpack.read_contracts(core, items)
    groups, installed = collections.defaultdict(list), _installed_text(game_dir)
    for c in contracts:
        k = ini.find(c["title"]) if c["title"] else None
        if k:
            for title in {normalize(ini.value(k)), normalize(installed.value(k) or "") if installed else ""} - {""}:
                groups[title].append(c)
    by_title, patterns = {}, []
    for title, group in groups.items():
        s = summarise(group, ini)
        parts = _PLACE.split(title)
        if len(parts) == 1:
            by_title[title] = s
        elif sum(map(len, parts)) >= MIN_LITERAL:
            patterns.append(["^" + "[^~]{1,60}".join(re.escape(p) for p in parts) + "$", s])           # a place name is short: bounded, so no runaway backtracking
    return {"exact": by_title, "patterns": patterns, **index_by_id(textpack.read_by_id(core, items), ini)}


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
        return all(isinstance(data.get(k), t) for k, t in (("exact", dict), ("patterns", list), ("ids", dict), ("facts", list), ("pools", list)))

    def lookup(self, titles, ids=()):
        """GET /api/contractinfo?t=A&t=B&id=G: {"state", "message", "info": {title: summary}, "exact": {id: facts}}; a title with no unique
        match and an unknown id are left out."""
        data, st = self._get()
        out, by_id = {}, {}
        if data:
            for t in list(titles or [])[:MAX_ASK]:
                if isinstance(t, str) and len(t) <= MAX_TITLE:
                    s = find(data, t)
                    if s:
                        out[t] = s
            good = [g for g in (i.lower() for i in ids or () if isinstance(i, str)) if _GUID.fullmatch(g)]
            for g in good[:MAX_ASK]:
                f = exact(data, g)
                if f:
                    by_id[g] = f
        return {"state": st["state"], "message": st["message"], "info": out, "exact": by_id}

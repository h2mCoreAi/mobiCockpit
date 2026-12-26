"""Where to mine what, and the refining methods (docs/INDUSTRY_CONTRACT.md B), from the game's own files on this PC.

Read from the player's `Data.p4k` (the database through `dcb.py`, the names from the English text): files on disk only, never the game process
(AGENTS.md rule 2 / H1). Same caching as `shipnames.py`, whose loader this reuses: built once per game build on a background thread, kept as
`mining.json` in the app data folder, never in the repo, never uploaded. `view()` never blocks.

The chain: a location's provider preset (`HPP_Stanton1b`) lists deposit groups (ship, ground vehicle, hand) with a relative weight per deposit;
a deposit is a mineable entity whose rock composition lists the ores it may hold. An ore's `chance` is the weighted share of the location's
deposits of that kind that hold it. It is not what a scanner shows, and not how much of the rock the ore makes up.

A preset's record name is the only link to a place that we read (the placement is in the object containers), so a preset with no player-facing
name of its own (the Lagrange points, the generic Pyro clusters, events) is left out rather than named by guess.
"""
import pathlib
import re

from . import dcb, keydefaults, p4k, shipnames

CACHE_NAME = "mining.json"
VERSION = 1                                    # bump when the cached shape changes
KINDS = {"SpaceShip_Mineables": "ship", "GroundVehicle_Mineables": "vehicle", "FPS_Mineables": "fps"}
_ORDER = ("ship", "vehicle", "fps")
# presets whose text key is not their own name
_PLACE_KEYS = {"aaronhalo": "aaronhalo", "nyx_glaciemring": "nyx_asteroidbelt1", "nyx_keegerbelt": "nyx_asteroidbelt2",
               "pyro_akirocluster": "pyro_asteroidbelta"}
_BODY = re.compile(r"^(?:stanton|pyro|nyx)\d[a-z]?$")
_ORE_TAIL = re.compile(r"\s*\((?:ore|raw|r)\)\s*$", re.I)


def _text(texts, ref):
    """The English text behind a `@key`, or None for a missing, empty or placeholder one."""
    if not isinstance(ref, str) or not ref.startswith("@"):
        return None
    return _clean(texts.get(ref[1:].lower()))


def _clean(v):
    v = shipnames._TAGS.sub("", v or "").strip()
    return v if v and not v.startswith(("@", "<")) and "PLACEHOLDER" not in v else None


def ore_name(text):
    """`Aluminum (Ore)`, `Quantainium (Raw)`, `Raw Ice` -> `Aluminum`, `Quantainium`, `Ice`."""
    t = _ORE_TAIL.sub("", text)
    return (t[4:] if t.startswith("Raw ") else t).strip()


def place_name(preset, texts):
    """The player-facing name of a provider preset (`HPP_Stanton1b` -> `Aberdeen`), or None."""
    key = preset.split(".", 1)[-1].lower()
    if not key.startswith("hpp_"):
        return None
    key = key[4:]
    if key in _PLACE_KEYS:
        return _clean(texts.get(_PLACE_KEYS[key]))
    belt = key.endswith("_belt")
    if belt:
        key = key[:-5]
    if not _BODY.match(key):
        return None
    name = _clean(texts.get(key))
    if not name:                                                     # Pyro's moons: `pyro5a_ignis=Ignis`
        named = {v for k, v in texts.items() if k.startswith(key + "_") and v.strip().lower() == k[len(key) + 1:]}
        name = _clean(named.pop()) if len(named) == 1 else None
    return (name + " belt" if belt else name) if name else None


class _Db:
    """The few lookups needed, by record GUID, each decoded once."""

    def __init__(self, core):
        self.core, self.guids, self.memo = core, core.guid_index(), {}

    def ref(self, v):
        """The record a reference names, or None."""
        i = self.guids.get(v[2]) if isinstance(v, tuple) and v and v[0] == "ref" else None
        return None if i is None else self.core.record(i)

    def props(self, rec):
        return self.core.read(rec["struct"], self.core.inst_off(rec["struct"], rec["inst"]))

    def sub(self, ptr):
        got = self.core.follow(ptr)
        return got[1] if got else {}

    def once(self, fn, rec):
        key = (fn.__name__, rec["name"])
        if key not in self.memo:
            self.memo[key] = fn(rec)
        return self.memo[key]

    def element(self, texts):
        def element(rec):
            p = self.props(rec)
            res = self.ref(p.get("resourceType"))
            name = _text(texts, self.props(res).get("displayName")) if res else None
            if not name:
                return None
            num = lambda k: round(float(p[k]), 3) if isinstance(p.get(k), (int, float)) else None
            return {"name": ore_name(name), "instability": num("elementInstability"), "resistance": num("elementResistance")}
        return element

    def composition(self, rec):
        """[(element record, chance it is in the rock)] of the mineable entity `rec`."""
        comp = None
        for c in self.core.field(rec["struct"], self.core.inst_off(rec["struct"], rec["inst"]), "Components") or ():
            if self.core.pointed(c) == "MineableParams":
                comp = self.ref(self.sub(c).get("composition"))
        out = []
        for part in (self.props(comp).get("compositionArray") or ()) if comp else ():
            p = self.sub(part)
            el = self.ref(p.get("mineableElement"))
            if el:
                out.append((el, min(1.0, max(0.0, float(p.get("probability") or 0.0)))))
        return out

    def deposit(self, h):
        """The composition of one entry of a deposit group (through its harvestable preset, or the entity it names)."""
        preset = self.ref(h.get("harvestable"))
        entity = self.ref(self.props(preset).get("entityClass") if preset else h.get("harvestableEntityClass"))
        return self.once(self.composition, entity) if entity else []


def _refining(db, texts, records):
    """[{name, speed, cost, yield}] in the game's words; [] unless every method reads as `... Yield // ... Cost // ...`."""
    out = []
    for rec in records:
        p = db.props(rec)
        name, detail = _text(texts, p.get("processName")), _text(texts, p.get("processDetail"))
        row, rest = {"name": name}, []
        for part in (detail or "").replace("\\n", " ").split("//"):
            words = part.strip()
            for field in ("yield", "cost"):
                if words.lower().endswith(" " + field):
                    row[field] = words[:-len(field)].strip()
                    break
            else:
                rest.append(words)
        if not name or "yield" not in row or "cost" not in row or len(rest) != 1 or not rest[0]:
            return []
        row["speed"] = rest[0]
        out.append(row)
    return sorted(out, key=lambda r: r["name"])


def extract(core, texts):
    """{"ores", "places", "refining"} (the shapes of the contract) from a DataCore and {lowercase text key: English text}."""
    db = _Db(core)
    wanted = {core.struct_index(n): n for n in ("HarvestableProviderPreset", "RefiningProcess")}
    found = {"HarvestableProviderPreset": [], "RefiningProcess": []}
    for i, si in enumerate(core.record_structs()):
        if si in wanted:
            found[wanted[si]].append(core.record(i))
    element = db.element(texts)

    places, facts = {}, {}                              # place -> {(ore, kind): chance}; (ore, kind) -> (weight, instability, resistance)
    for rec in found["HarvestableProviderPreset"]:
        place = place_name(rec["name"], texts)
        if not place:
            continue
        total, hit = {}, {}
        for g in db.props(rec).get("harvestableGroups") or ():
            g = db.sub(g)
            kind = KINDS.get(g.get("groupName"))
            if not kind:
                continue
            entries = [db.sub(h) for h in g.get("harvestables") or ()]
            entries = [h for h in entries if (h.get("relativeProbability") or 0) > 0]
            whole = sum(h["relativeProbability"] for h in entries)
            group = g.get("groupProbability") or 1.0
            for h in entries:
                weight = group * h["relativeProbability"] / whole
                total[kind] = total.get(kind, 0.0) + weight            # a deposit that cannot be read still counts, so no share is inflated
                held = {}                                              # one deposit may list an ore twice (two quality bands)
                for el, prob in db.deposit(h):
                    e = db.once(element, el)
                    if e and prob > 0:
                        key = (e["name"], kind)
                        held[key] = max(held.get(key, 0.0), prob)
                        if weight > facts.get(key, (0.0,))[0]:
                            facts[key] = (weight, e["instability"], e["resistance"])
                for key, prob in held.items():
                    hit[key] = hit.get(key, 0.0) + weight * prob
        for key, w in hit.items():
            chance = round(min(1.0, w / total[key[1]]), 4)
            if chance > 0:
                here = places.setdefault(place, {})
                here[key] = max(here.get(key, 0.0), chance)

    ores = {}
    for place, here in places.items():
        for key, chance in here.items():
            ores.setdefault(key, []).append({"place": place, "chance": chance})
    return {"ores": [{"name": n, "kind": k, "instability": facts[n, k][1], "resistance": facts[n, k][2],
                      "places": sorted(rows, key=lambda r: (-r["chance"], r["place"]))}
                     for (n, k), rows in sorted(ores.items(), key=lambda x: (x[0][0], _ORDER.index(x[0][1])))],
            "places": [{"place": place, "ores": [{"name": n, "kind": k, "chance": c}
                                                 for (n, k), c in sorted(here.items(), key=lambda x: (_ORDER.index(x[0][1]), -x[1], x[0][0]))]}
                       for place, here in sorted(places.items())],
            "refining": _refining(db, texts, found["RefiningProcess"])}


@dcb.one_at_a_time
def build(game_dir, archive=None):
    """The cached shape: extract() plus "v" and the loader's "names". A database this reader does not know gives empty lists (cached: it
    will not change until the next game update)."""
    archive = archive or keydefaults.p4k_path(game_dir)
    if archive is None:
        raise p4k.P4kError("Data.p4k not found")
    text = shipnames._ini_text(game_dir, archive)
    if not text:
        raise p4k.P4kError("the game's English text file was not found")
    texts = {}
    for line in text.splitlines():
        k, sep, v = line.partition("=")
        if sep:
            k = k.strip().lower()
            texts[k[:-2] if k.endswith(",p") else k] = v
    data = {"ores": [], "places": [], "refining": []}
    try:
        entries = p4k.find_entries(archive, [shipnames.DCB_ENTRY])
        if shipnames.DCB_ENTRY in entries:
            data = extract(dcb.DataCore(p4k.read_entry(archive, entries[shipnames.DCB_ENTRY], limit=dcb.MAX_FILE)), texts)
    except dcb.DcbError:
        pass
    return dict(data, v=VERSION, names={})


class MiningData(shipnames.ShipNames):
    """The loader of shipnames.py (background thread, per-build cache, retry after a failed read) with this module's cache and builder."""

    def __init__(self, game_dir_callable, data_dir=None, builder=build):
        super().__init__(game_dir_callable, data_dir, builder)
        self.cache = pathlib.Path(data_dir) / CACHE_NAME if data_dir else None

    def _load_cache(self, fp):
        data = super()._load_cache(fp)
        return data if data and data.get("v") == VERSION else None

    def view(self):
        """GET /api/mining: {"state": "ready"|"loading"|"unavailable", "ores", "places", "refining"}. Never blocks, never raises."""
        try:
            data, st = self._get()
        except (OSError, ValueError, TypeError):
            data, st = None, {"state": "error"}
        out = {k: (data or {}).get(k) or [] for k in ("ores", "places", "refining")}
        if st["state"] == "building":
            state = "loading"
        else:
            state = "ready" if any(out.values()) else "unavailable"
        return dict(state=state, **out)

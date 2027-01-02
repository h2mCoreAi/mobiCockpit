r"""Our own text pack (owner, 2026-12-19; AGENTS.md rule 13a): builds a `global.ini` on the player's PC from the player's OWN game files.

Nothing of CIG's or anyone else's text is shipped. The input is the game's vanilla English text (read from `Data.p4k`, never from the file
on disk, which may already be modified) and the game's own database (`Data/Game2.dcb`, read by `dcb.py`). The output is the same text with some values
changed by rules we wrote, each switched on or off by the player. This module only builds text; `textapply.py` writes it (rule 13a: narrow, backed up,
never while the game runs). The rules were worked out from the game data (`docs/DCB_SPIKE.md`).
When the player ticks it, the community file StarStrings (`starstrings.py` downloads it) is the base and our rules add what it lacks (`layer`).

Phase 1 (this file's `item_edits`): ship components get `Class/Size/Grade` before their name (`Civ/2/D RPEL`), missiles get `[IR3]` (signature and size)
and lose their roman numeral, multitool attachments get a one-word name, illegal goods get `[!]` and "Raw X" reads "X (Raw)". Phase 2 (`contract_edits`): contract titles get the reputation they pay and a
blueprint flag, descriptions get the reputation by faction, the cooldown, the ace pilot chance, ore scan signatures and the blueprint list.
"""
import re

from . import dcb

OPTIONS = ("items", "missiles", "multitool", "illegal", "raw", "contract_titles", "contract_desc", "contract_mode")
DEFAULTS = {k: True for k in OPTIONS}

CLASS_ABBR = {"civilian": "Civ", "military": "Mil", "industrial": "Ind", "competition": "Cmp", "stealth": "Sth"}
# ship components whose name gets the prefix (AttachDef.Type)
COMPONENT_TYPES = {"PowerPlant", "Cooler", "Shield", "Radar", "QuantumDrive", "LifeSupportGenerator", "JumpDrive", "QuantumInterdictionGenerator", "Misc"}
SIGNATURE = {"CrossSection": "CS", "Infrared": "IR", "Electromagnetic": "EM"}
_CLASS = re.compile(r"(?:^|\\n)Class:\s*(.*?)\s*(?=\\n|$)")
_GRADE = re.compile(r"(?:^|\\n)Grade:\s*([A-Za-z]+)\s*(?=\\n|$)")
_ROMAN = re.compile(r"\s(?:I{1,3}|IV|VI{0,3}|IX)(?=-|\s|$)")          # I to IX; a torpedo's "X" is part of its name


def clean_options(raw):
    raw = raw if isinstance(raw, dict) else {}
    return {k: raw.get(k) is not False for k in OPTIONS}


# ------------------------------------------------------------------ the text file
class IniText:
    """The vanilla file as lines, with a lowercase key index. Values are replaced in place; every other byte of every line is kept."""

    def __init__(self, text):
        parts = text.split("\n")                       # only a newline ends a line (splitlines would also split on characters that can sit inside a text)
        self.lines = [p + "\n" for p in parts[:-1]] + ([parts[-1]] if parts[-1] else [])
        self.index = {}
        for i, line in enumerate(self.lines):
            k, sep, _ = line.partition("=")
            if sep:
                self.index[k.strip().lstrip("\ufeff").lower().removesuffix(",p")] = i

    @staticmethod
    def key(ref):
        """`@item_Name_X` (a text key as the database writes it) -> `item_name_x`; None when it is not a key."""
        return ref[1:].lower() if isinstance(ref, str) and ref.startswith("@") and len(ref) > 1 else None

    def find(self, ref):
        """The lowercase ini key a database text key refers to, trying the spellings the game uses (`_scitem` present or not)."""
        k = self.key(ref)
        if k is None:
            return None
        alts = [k]
        alts.append(k[:-7] if k.endswith("_scitem") else k + "_scitem")
        if k.startswith("item_desc_"):
            alts.append("item_desc" + k[10:])
        elif k.startswith("item_name_"):
            alts.append("item_name" + k[10:])
        return next((a for a in alts if a in self.index), None)

    def value(self, key):
        i = self.index.get(key)
        if i is None:
            return None
        line = self.lines[i]
        body = line.rstrip("\r\n")
        return body.partition("=")[2]

    def set(self, key, value):
        i = self.index[key]
        line = self.lines[i]
        eol = line[len(line.rstrip("\r\n")):]
        self.lines[i] = line.partition("=")[0] + "=" + value + eol

    def text(self):
        return "".join(self.lines)


# ------------------------------------------------------------------ reading the database
def read_items(core):
    """{class: {name, short, desc, type, size, grade, sig}} for every entity with an AttachDef (text keys are the database's own, `@item_Name_X`)."""
    ecd = core.struct_index("EntityClassDefinition")
    if ecd is None:
        raise dcb.DcbError("DataCore has no EntityClassDefinition")
    out = {}
    for i, si in enumerate(core.record_structs()):
        if si != ecd:
            continue
        rec = core.record(i)
        ad, sig = None, None
        for c in core.field(ecd, core.inst_off(ecd, rec["inst"]), "Components") or ():     # reading only what is used: 31,000 entities
            if core.pointed(c) not in ("SAttachableComponentParams", "SCItemMissileParams"):
                continue
            got = core.follow(c)
            if got is None:
                continue
            if got[0] == "SAttachableComponentParams":
                ad = got[1].get("AttachDef")
            elif got[0] == "SCItemMissileParams":
                sig = ((got[1].get("targetingParams") or {}).get("trackingSignalType"))
        if not isinstance(ad, dict):
            continue
        loc = ad.get("Localization") or {}
        typ = ad.get("Type")
        out[rec["name"].split(".", 1)[-1]] = {
            "name": loc.get("Name"), "short": loc.get("ShortName"), "desc": loc.get("Description"),
            "type": typ[5:] if isinstance(typ, str) and typ.startswith("enum:") else typ,
            "size": ad.get("Size"), "grade": ad.get("Grade"),
            "sig": sig[5:] if isinstance(sig, str) and sig.startswith("enum:") else None}
    return out


# ------------------------------------------------------------------ commodities
def _records(core, struct_name, wanted=None):
    """(record, properties) of every record of one struct; `wanted(record name)` skips decoding the rest. Nothing when the database has no such struct."""
    si = core.struct_index(struct_name)
    if si is None:
        return
    for i, s in enumerate(core.record_structs()):
        if s == si:
            rec = core.record(i)
            if wanted is None or wanted(rec["name"].split(".", 1)[-1]):
                yield rec, core.read(si, core.inst_off(si, rec["inst"]))


def read_illegal(core):
    """The name keys of every commodity or item that some jurisdiction lists as a controlled substance or prohibited goods."""
    refs, keys = Refs(core), set()
    for _, j in _records(core, "Jurisdiction"):
        found = list(j.get("prohibitedResources") or ())
        for group in j.get("controlledSubstanceClasses") or ():
            got = core.follow(group)
            found += list((got[1] if got else group if isinstance(group, dict) else {}).get("resources") or ())
        for ref in found:
            _, res = refs.get(ref)
            if res and res.get("displayName"):
                keys.add(res["displayName"])
    return keys


_ROCK = re.compile(r"^MineableRock_(?:Surface|Asteroid)(?!.*(?:_v\d|TEMPLATE))", re.I)      # the rocks a ship scans; hand and vehicle rocks share one value


def read_signatures(core):
    """{ore name key: the number a ship's scanner shows for its rock}, only where every such rock of an ore agrees."""
    ecd = core.struct_index("EntityClassDefinition")
    refs, seen = Refs(core), {}
    for _, root in _records(core, "EntityClassDefinition", _ROCK.match) if ecd is not None else ():
        parts = {}
        for c in root.get("Components") or ():
            if core.pointed(c) in ("SSCSignatureSystemParams", "MineableParams"):
                got = core.follow(c)
                if got:
                    parts[got[0]] = got[1]
        radar = core.follow((parts.get("SSCSignatureSystemParams") or {}).get("radarProperties"))
        base = core.follow(radar[1].get("baseSignatureParams")) if radar else None
        sigs = base[1].get("signatures") if base else None
        _, comp = refs.get((parts.get("MineableParams") or {}).get("composition"))
        if sigs and len(sigs) > 4 and sigs[4] > 0 and comp and comp.get("depositName"):
            seen.setdefault(comp["depositName"], set()).add(int(round(sigs[4])))
    return {k: v.pop() for k, v in seen.items() if len(v) == 1}


# ------------------------------------------------------------------ phase 1: items
def class_of(ini, desc_ref):
    """The item class abbreviation from the `Class:` line of the item's vanilla description, or None."""
    key = ini.find(desc_ref)
    m = _CLASS.search(ini.value(key) or "") if key else None
    return CLASS_ABBR.get(m.group(1).strip().lower()) if m else None


def _grade_letter(grade):
    return chr(64 + grade) if isinstance(grade, int) and 1 <= grade <= 26 else None


def _missile_name(text, tag):
    return "[%s] %s" % (tag, _ROMAN.sub("", text, count=1))


def item_edits(ini, items, options, report):
    """{ini key: new value} for the item rules; counts go to `report`."""
    edits = {}
    chosen = {}                                         # a few name keys are shared by several classes: take the class the key is named after
    for cls, it in items.items():
        nk = ini.find(it.get("name"))
        if nk is None or not nk.startswith("item_name"):
            continue
        own = nk[9:].lstrip("_") in (cls.lower(), cls.lower().removesuffix("_scitem"))
        if nk not in chosen or (own and not chosen[nk][2]):
            chosen[nk] = (cls, it, own)
    for nk, (cls, it, _) in chosen.items():
        typ, size = it.get("type"), it.get("size")
        if options.get("missiles") and typ == "Missile" and it.get("sig") in SIGNATURE and isinstance(size, int) and size >= 1:
            tag = SIGNATURE[it["sig"]] + str(size)
            edits[nk] = _missile_name(ini.value(nk), tag)
            sk = ini.find(it.get("short"))
            if sk and ini.value(sk):
                edits[sk] = _missile_name(ini.value(sk), tag)
            report["missiles"] = report.get("missiles", 0) + 1
        elif options.get("multitool") and typ == "WeaponAttachment" and "multitool" in cls.lower() and "attachment" in (ini.value(nk) or "").lower():
            word = nk.rsplit("_", 1)[-1].capitalize()
            if word.isalpha():
                edits[nk] = word
                report["multitool"] = report.get("multitool", 0) + 1
        elif options.get("items") and typ in COMPONENT_TYPES:
            abbr = class_of(ini, it.get("desc"))
            gl = _grade_letter(it.get("grade"))
            dk = ini.find(it.get("desc"))
            text_grade = _GRADE.search(ini.value(dk) or "") if dk else None
            if abbr and gl and isinstance(size, int) and text_grade and len(text_grade.group(1)) == 1:        # "Bespoke" items are left as they are
                edits[nk] = "%s/%d/%s %s" % (abbr, size, gl, ini.value(nk))
                report["items"] = report.get("items", 0) + 1
    return edits


def commodity_edits(ini, illegal, options, report):
    """{ini key: new value}: "Raw Silicon" reads "Silicon (Raw)" (it sorts next to Silicon), and illegal goods get "[!]" in front."""
    edits = {}
    if options.get("raw"):
        for k in ini.index:
            if k.startswith("items_commodities_") and not k.endswith("_desc") and (ini.value(k) or "").startswith("Raw "):
                edits[k] = ini.value(k)[4:] + " (Raw)"
        report["raw"] = len(edits)
    if options.get("illegal"):
        n = 0
        for ref in illegal:
            k = ini.find(ref)
            if k and ini.value(k):
                edits[k] = "[!] " + edits.get(k, ini.value(k))
                n += 1
        report["illegal"] = n
    return edits


# ------------------------------------------------------------------ phase 2: contracts (reading the database)
CONTRACT_LISTS = ("contracts", "legacyContracts", "serviceBeaconContracts", "PVPBountyContract")
SKIP_SCOPES = ("ReputationScope_Guild", "ReputationScope_Affinity")


class Refs:
    """Resolves the database's by-GUID references to the record they name, once each."""

    def __init__(self, core):
        self.core, self.guid, self.cache = core, core.guid_index(), {}

    def get(self, ref):
        """(record, properties) of a ('ref', n, guid), or (None, None)."""
        if not (isinstance(ref, tuple) and len(ref) == 3 and ref[0] == "ref"):
            return None, None
        hit = self.cache.get(ref[2])
        if hit is None:
            i = self.guid.get(ref[2])
            if i is None:
                hit = (None, None)
            else:
                rec = self.core.record(i)
                hit = (rec, self.core.read(rec["struct"], self.core.inst_off(rec["struct"], rec["inst"])))
            self.cache[ref[2]] = hit
        return hit


def _strings(params):
    """{param: text key} from a list of ContractStringParam pointers (the core is needed to follow them, so this takes already-read dicts)."""
    return {p["param"][5:] if str(p.get("param")).startswith("enum:") else p.get("param"): p.get("value") for p in params if isinstance(p, dict)}


def _follow_all(core, ptrs):
    out = []
    for p in ptrs or ():
        got = core.follow(p)
        if got:
            out.append(got)
    return out


def _int_params(core, ptrs):
    out = {}
    for _, d in _follow_all(core, ptrs):
        k = d.get("param")
        if isinstance(k, str):
            out[k.replace("enum:", "")] = d.get("value")
    return out


def _blueprint_names(refs, items, pool_ref):
    """[(item name key, item type)] of a blueprint pool: pool -> BlueprintReward -> CraftingBlueprintRecord -> blueprint -> processSpecificData -> entity."""
    core = refs.core
    rec, pool = refs.get(pool_ref)
    if not pool:
        return None, []
    names = []
    for _, br in _follow_all(core, pool.get("blueprintRewards")):
        _, bp = refs.get(br.get("blueprintRecord"))
        got = core.follow(bp.get("blueprint")) if bp else None
        psd = core.follow(got[1].get("processSpecificData")) if got else None
        ent_rec, _ = refs.get(psd[1].get("entityClass")) if psd else (None, None)
        it = items.get(ent_rec["name"].split(".", 1)[-1]) if ent_rec else None
        if it and it.get("name"):
            names.append((it["name"], it.get("type")))
    return rec["name"] if rec else None, names


# Land or Flight: the game has no such field. What it can spawn for the contract decides (`mode_from_spawns`); for the many without such a list it is
# read from the names of the contract's generator and template (checked by hand against the
# game's own list of them). A contract whose names say neither (courier boxes, career boards, resource gathering without a hint) gets no label.
_LAND_GEN = re.compile(r"FPS|GroundMining|Investigation|KillAnimals|Mercenary_FPS", re.I)
_FLIGHT_GEN = re.compile(r"Ship|Space|Pilot|Hauling|RecoverCargo", re.I)
_LAND_TPL = re.compile(r"^(?:Eliminate|ChainEliminate|MissingPerson(?!s?_Space)|KillAnimals|Handyman|Locate-Eliminate|PowerOn|RepairO2|FindAndDeliverIntel|UploadData"
                       r"|Salvage_FPS|InteractionOrStateMachineCheck|DestroyItems(?!_BombingRun|_KillShip|_Starchitect_Gas)|AttackDestructibleEntities(?!\w*_Supplies)|Phase\d-|Chain_Locate|Locate(?:Multi)?-Eliminate|MultiLocate-Eliminate|MultiEliminateAllAndBoss|Courier_(?:Steal|Retrieve|ItemPort|Recover_)|RCD_|RecoverEncryptedData|ItemResourceGathering_Generic_NyxPlanet)", re.I)
_FLIGHT_TPL = re.compile(r"Bounty|ShipWave|ShipAmbush|SupportAttackedShip|DefendShip|ShipRefuel|DefendLocationSpace|EscortShip|MultiKillShip|ShipHeist|TimeTrial|BombingRun"
                         r"|AssistShipInCombat|_Space|HaulCargo|DeliveryPilot|RecoverCargo|Salvage_(?:Lawful|Unlawful|ResourceGathering)|ShipCombatEncounter|SurveyLocations|DestroySatellite|DestroyItems_KillShip"
                         # the game's own texts call for pilots and combat-rated ships (the owner flew one, 2027-01-01)
                         r"|DefendDestructibleEntities|AttackDestructibleEntities\w*_Supplies|Starchitect_Gastanks_Killship", re.I)


def contract_mode(generator, template, debug=None):
    """'land', 'flight' or None from the generator and template names. The template says most; the generator breaks a tie.
    A career board uses one template for every kind of mining and salvage: there the contract's own debug name says which are done with a ship."""
    if re.search(r"_RG_SMine_|_SSalvage_", debug or ""):
        return "flight"
    gen, tpl = generator or "", template or ""
    land, flight = bool(_LAND_TPL.search(tpl)), bool(_FLIGHT_TPL.search(tpl))
    if land != flight:
        return "land" if land else "flight"
    if _LAND_GEN.search(gen) and not re.search(r"Ship", gen, re.I):
        return "land"
    if _FLIGHT_GEN.search(gen) and not _LAND_GEN.search(gen):
        return "flight"
    return None


_SPAWNS = {"MissionPropertyValue_ShipSpawnDescriptions": "ship", "MissionPropertyValue_NPCSpawnDescriptions": "foot"}
_SEARCH_TPL = re.compile(r"Locate(?:Multi)?-Eliminate", re.I)          # go to a monitor, then to the hideout: on foot by the game's own text, though the target's list is one of ships
_BOARD_TPL = re.compile(r"HijackedShip", re.I)                         # fly there and board: the people aboard are in no list


def spawn_kinds(core, values):
    """{'ship', 'foot'}: what the game can spawn for a contract with these properties (docs/DCB_SPIKE.md). An empty list says nothing."""
    out = set()
    for ptr in values.values():
        kind = _SPAWNS.get(core.pointed(ptr)) if isinstance(ptr, tuple) and ptr and ptr[0] == "ptr" else None       # the type first: reading every property is slow
        if kind and kind not in out and (core.follow(ptr) or (None, {}))[1].get("spawnDescriptions"):
            out.add(kind)
    return out


def mode_from_spawns(named, template, kinds):
    """'land', 'flight', 'both' or None: the spawn lists decide, and the guess from the names (`named`) counts where there is no list."""
    if not kinds:
        return named
    if len(kinds) == 2 or _BOARD_TPL.search(template or ""):
        return "both"
    if kinds == {"foot"}:
        return "land"
    return "land" if named == "land" and _SEARCH_TPL.search(template or "") else "flight"


ACE = "AllEncounters_AcePilotChance_BP"


def _overrides(core, ptrs):
    """{mission variable: its value pointer} from a list of property overrides (or pointers to them)."""
    out = {}
    for p in ptrs or ():
        got = core.follow(p)
        d = got[1] if got else p if isinstance(p, dict) else None
        if d and d.get("missionVariableName"):
            out[d["missionVariableName"]] = d.get("value")
    return out


def _resources(core, value, depth=0):
    """The resource references inside a property value (hauling orders), however deeply they nest."""
    if depth > 8:
        return []
    if isinstance(value, tuple) and value and value[0] == "ptr":
        got = core.follow(value)
        if got is None:
            return []
        if got[0] == "HaulingOrderContent_Resource":
            return [got[1].get("resource")]
        value = got[1]
    parts = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return [r for v in parts for r in _resources(core, v, depth + 1)]


def _ace_and_resources(refs, props):
    """(the ace pilot chances this contract can roll, the commodity name keys its orders ask for)."""
    core, ace, resources = refs.core, set(), []
    got = core.follow(props.get(ACE))
    if got:
        for o in got[1].get("options") or ():
            opt = core.follow(o)
            v = (opt[1] if opt else o if isinstance(o, dict) else {}).get("value")
            if isinstance(v, (int, float)) and 0 <= v <= 1:
                ace.add(int(round(v * 100)))
    for value in props.values():
        for ref in _resources(core, value):
            _, res = refs.get(ref)
            if res and res.get("displayName") and res["displayName"] not in resources:
                resources.append(res["displayName"])
    return sorted(ace), resources


def _results(refs, items, contract):
    """(reputation amounts, the blueprint results, item rewards, whether the server works the pay out) of one generator contract."""
    rep, blueprints, rewards, calc = [], [], [], False
    for kind, r in _follow_all(refs.core, (contract.get("contractResults") or {}).get("contractResults")):
        if kind == "ContractResult_LegacyReputation":
            a = r.get("contractResultReputationAmounts") or {}
            frec, fprops = refs.get(a.get("factionReputation"))
            srec, sprops = refs.get(a.get("scope"))
            if srec is None:
                srec, sprops = refs.get(a.get("reputationScope"))
            _, amt = refs.get(a.get("reward"))
            if frec and srec and amt:
                rep.append({"faction": frec["name"], "faction_text": fprops.get("displayName"), "scope": srec["name"],
                            "scope_text": sprops.get("displayName"), "amount": amt.get("reputationAmount")})
        elif kind == "ContractResult_CalculatedReward":
            calc = True                                  # the money is worked out by the server, not stored in the game files
        elif kind == "ContractResult_Item":
            erec, _ = refs.get(r.get("entityClass"))
            it = items.get(erec["name"].split(".", 1)[-1]) if erec else None
            if it and it.get("name"):
                rewards.append((it["name"], r.get("amount")))
        elif kind == "BlueprintRewards":
            blueprints.append(r)
    return rep, blueprints, rewards, calc


def read_contracts(core, items):
    """[contract facts] for every generator contract: text keys, reputation amounts, blueprint pools, cooldown, rank needed, debug name."""
    refs = Refs(core)
    gi = core.struct_index("ContractGenerator")
    if gi is None:
        raise dcb.DcbError("DataCore has no ContractGenerator")
    out = []
    for i, si in enumerate(core.record_structs()):
        if si != gi:
            continue
        rec = core.record(i)
        root = core.read(gi, core.inst_off(gi, rec["inst"]))
        for _, h in _follow_all(core, root.get("generators")):
            hp = h.get("contractParams") or {}
            hstr = _strings([d for _, d in _follow_all(core, hp.get("stringParamOverrides"))])
            hint = _int_params(core, hp.get("intParamOverrides"))
            avail = h.get("defaultAvailability") or {}
            for prop in CONTRACT_LISTS:
                val = h.get(prop)
                for _, c in _follow_all(core, val if isinstance(val, list) else [val]):
                    po = c.get("paramOverrides") or {}
                    strs = dict(hstr, **_strings([d for _, d in _follow_all(core, po.get("stringParamOverrides"))]))
                    ints = dict(hint, **_int_params(core, po.get("intParamOverrides")))
                    cd = None
                    if "PersonalCooldownTime" in ints:
                        cd = ints["PersonalCooldownTime"]
                    elif avail.get("hasPersonalCooldown"):
                        cd = avail.get("personalCooldownTime")
                    rep, blueprints, rewards, calc = _results(refs, items, c)
                    pools = [_blueprint_names(refs, items, r.get("blueprintPool")) for r in blueprints]
                    rank = None
                    for kind, pre in _follow_all(core, list(c.get("additionalPrerequisites") or ()) + list(avail.get("prerequisites") or ())):
                        if kind == "ContractPrerequisite_Reputation" and rank is None:
                            _, st = refs.get(pre.get("minStanding"))
                            if st and (st.get("minReputation") or 0) > 0:          # the lowest standing is not a requirement
                                rank = st.get("displayName")
                    trec, tprops = refs.get(c.get("template"))
                    values = _overrides(core, (tprops or {}).get("contractProperties"))           # the template first, the handler and contract override it
                    values.update(_overrides(core, hp.get("propertyOverrides")))
                    values.update(_overrides(core, po.get("propertyOverrides")))
                    ace, resources = _ace_and_resources(refs, values)
                    tpl = trec["name"].split(".", 1)[-1] if trec else None
                    mode = mode_from_spawns(contract_mode(rec["name"].split(".", 1)[-1], tpl, c.get("debugName")), tpl, spawn_kinds(core, values))
                    out.append({"mode": mode, "title": strs.get("Title"), "desc": strs.get("Description"), "debug": c.get("debugName"), "nfr": bool(c.get("notForRelease")),
                                "rep": rep, "pools": pools, "cooldown": cd, "rank": rank, "rewards": rewards, "calc": calc, "ace": ace, "resources": resources})
    return out


# ------------------------------------------------------------------ one contract by its id (contractinfo.py; the text pack does not use this)
def _orders(refs, items, values):
    """[(name key, least, most, unit)] of what a hauling contract asks for. Other forms of an order are left out, not guessed."""
    core, out = refs.core, []
    for value in values.values():
        got = core.follow(value)
        if not got or got[0] != "MissionPropertyValue_HaulingOrders":
            continue
        for kind, d in _follow_all(core, got[1].get("haulingOrderContent")):
            if kind == "HaulingOrderContent_Resource":
                _, res = refs.get(d.get("resource"))
                name, lo, hi, unit = res.get("displayName") if res else None, d.get("minSCU"), d.get("maxSCU"), "SCU"
            elif kind == "HaulingOrderContent_EntityClass":
                erec, _ = refs.get(d.get("entityClass"))
                it = items.get(erec["name"].split(".", 1)[-1]) if erec else None
                name, lo, hi, unit = it.get("name") if it else None, d.get("minAmount"), d.get("maxAmount"), ""
            else:
                continue
            row = (name, lo if lo and lo > 0 else None, hi if hi and hi > 0 else None, unit)
            if name and row not in out:
                out.append(row)
    return out


def _standing(refs, ref):
    """(least reputation, name key) of a standing, or None when it asks for none."""
    _, st = refs.get(ref)
    return (st["minReputation"], st.get("displayName")) if st and (st.get("minReputation") or 0) > 0 else None


def _tags(values):
    return [t[2] for t in values or () if isinstance(t, tuple) and len(t) == 3]


def _template_facts(refs, template):
    """(contract variables, illegal, can be shared or None) of a contract template."""
    core = refs.core
    _, t = refs.get(template)
    t = t or {}
    illegal, share = False, None
    info = t.get("contractDisplayInfo")
    if core.pointed(info):                                   # one field only: the struct also holds a fixed-size array
        illegal = bool(core.field(info[1], core.inst_off(info[1], info[2]), "illegal"))
    got = core.follow(t.get("contractClass"))
    if got and got[0] == "ContractClass_Contract":
        share = (got[1].get("additionalParams") or {}).get("canBeShared")
        # no time limit: `missionCompletionTime` is 300 for hauling and 7200 for a satellite job, so its unit is not known (docs/DCB_SPIKE.md)
    return _overrides(core, t.get("contractProperties")), illegal, None if share is None else bool(share)


def read_by_id(core, items):
    """[facts of one contract] for every contract and subcontract that has an id (`contractDefinitionId` in Game.log). A subcontract takes
    its results, template and everything else from its parent; its own overrides replace the parent's and its prerequisites are added."""
    refs = Refs(core)
    gi = core.struct_index("ContractGenerator")
    if gi is None:
        raise dcb.DcbError("DataCore has no ContractGenerator")
    out, templates, pools = [], {}, {}

    def flags(d):
        return _int_params(core, d.get("boolParamOverrides"))

    def strings(d):
        return _strings([x for _, x in _follow_all(core, d.get("stringParamOverrides"))])

    def pool(ref):
        key = ref[2] if isinstance(ref, tuple) and len(ref) == 3 else None
        if key not in pools:
            pools[key] = [n for n, _ in _blueprint_names(refs, items, ref)[1]]
        return pools[key]

    for i, si in enumerate(core.record_structs()):
        if si != gi:
            continue
        rec = core.record(i)
        root = core.read(gi, core.inst_off(gi, rec["inst"]))
        for _, h in _follow_all(core, root.get("generators")):
            hp = h.get("contractParams") or {}
            avail = h.get("defaultAvailability") or {}
            for prop in CONTRACT_LISTS + ("introContracts",):
                val = h.get(prop)
                for _, c in _follow_all(core, val if isinstance(val, list) else [val]):
                    rep, blueprints, rewards, calc = _results(refs, items, c)
                    drops = [(r.get("chance"), pool(r.get("blueprintPool"))) for r in blueprints]
                    template = c.get("template")
                    tkey = template[2] if isinstance(template, tuple) and len(template) == 3 else None
                    if tkey not in templates:
                        templates[tkey] = _template_facts(refs, template)
                    tvalues, illegal, share = templates[tkey]
                    trec, _ = refs.get(template)
                    named = contract_mode(rec["name"].split(".", 1)[-1], trec["name"].split(".", 1)[-1] if trec else None, c.get("debugName"))
                    grants = [t for kind, r in _follow_all(core, (c.get("contractResults") or {}).get("contractResults")) if kind == "ContractResult_CompletionTags"
                              for _, tag in _follow_all(core, r.get("completionTags")) for t in _tags([tag.get("tag")])]
                    po = c.get("paramOverrides") or {}
                    for sub in [None] + [s for _, s in _follow_all(core, c.get("subContracts"))]:
                        layers = [hp, po] + ([sub] if sub else [])
                        ident = (sub or c).get("id")
                        if not ident:
                            continue
                        strs, ints, bools, values = {}, {}, {}, dict(tvalues)
                        for d in layers:
                            strs.update(strings(d))
                            ints.update(_int_params(core, d.get("intParamOverrides")))
                            bools.update(flags(d))
                            values.update(_overrides(core, d.get("propertyOverrides")))
                        cd = ints.get("PersonalCooldownTime", avail.get("personalCooldownTime") if avail.get("hasPersonalCooldown") else None)
                        standings, needs = [_standing(refs, c.get("minStanding"))], []
                        for kind, pre in _follow_all(core, list(c.get("additionalPrerequisites") or ()) + list((sub or {}).get("additionalPrerequisites") or ())
                                                     + list(avail.get("prerequisites") or ())):
                            if kind == "ContractPrerequisite_Reputation" and not pre.get("exclude"):
                                standings.append(_standing(refs, pre.get("minStanding")))
                            elif kind == "ContractPrerequisite_CompletedContractTags":
                                tags = _tags((pre.get("requiredCompletedContractTags") or {}).get("tags"))
                                if tags:                           # one group per prerequisite: every group is asked for; a count above 1 (5 to 1200) means more than one run
                                    needs.append((tags, (pre.get("requiredCountValue") or 1) > 1))
                        need = max(filter(None, standings), key=lambda x: x[0], default=None)
                        out.append({"id": str(ident).lower(), "title": strs.get("Title"), "mode": mode_from_spawns(named, trec["name"].split(".", 1)[-1] if trec else None, spawn_kinds(core, values)), "rep": rep, "pools": drops, "cooldown": cd,
                                    "rank": need[1] if need else None, "rank_rep": need[0] if need else None, "rewards": rewards, "calc": calc,
                                    "orders": _orders(refs, items, values), "illegal": bool(bools.get("Illegal", illegal)),
                                    "share": bool(bools["CanBeShared"]) if "CanBeShared" in bools else share,
                                    "grants": grants, "needs": needs, "hidden": bool(h.get("notForRelease") or c.get("notForRelease"))})
    return out


# ------------------------------------------------------------------ phase 2: contracts (the rules)
BLUEPRINT_LABEL = {"DockingCollar": "Fuel Nozzle", "PowerPlant": "Powerplant", "Shield": "Shield", "Cooler": "Cooler", "QuantumDrive": "Quantum Drive",
                   "Radar": "Radar", "WeaponMining": "Mining Laser", "SalvageModifier": "Salvage Mod"}
NL = "\\n"                                   # the text file holds a literal backslash and n between lines


def _short(rec_name):
    return rec_name.split(".", 1)[-1]


def _rep_by_faction(contract, scopes):
    """{(faction, scope): summed positive amount} (all amounts when none is positive) of one contract, for the scopes `scopes` (None = all)."""
    acc = {}
    for r in contract["rep"]:
        if scopes is not None and _short(r["scope"]) not in scopes:
            continue
        acc.setdefault((r["faction"], r["scope"], r["faction_text"], r["scope_text"]), []).append(r["amount"] or 0)
    return {k: (sum(a for a in v if a > 0) if any(a > 0 for a in v) else sum(v)) for k, v in acc.items()}


def title_amounts(group):
    """The sorted distinct reputation amounts printed in a title: per contract, per faction, the summed positive amounts of its results outside the guild
    and affinity scopes; a contract that has nothing else falls back to its affinity amounts, but only when no contract of the title has anything else."""
    prim, aff = set(), set()
    for c in group:
        got = _rep_by_faction({"rep": [r for r in c["rep"] if _short(r["scope"]) not in SKIP_SCOPES]}, None)
        prim.update(got.values())
        aff.update(_rep_by_faction({"rep": [r for r in c["rep"] if _short(r["scope"]) == "ReputationScope_Affinity"]}, None).values())
    return sorted(prim or aff)


def _num(n):
    return str(int(n)) if float(n).is_integer() else str(n)


def _commas(n):
    return "{:,}".format(int(n)) if float(n).is_integer() else str(n)


def _cooldown_text(minutes):
    m = int(minutes)
    if m < 60:
        return "%dmins" % m
    h, r = divmod(m, 60)
    return "%dhr%s" % (h, "" if h == 1 else "s") + (" %dmins" % r if r else "")


MODE_LABEL = {frozenset(["flight"]): "Flight", frozenset(["land"]): "Land", frozenset(["flight", "land"]): "Flight/Land"}


def mode_label(group):
    """'Flight', 'Land' or 'Flight/Land' over the contracts of a title that have a mode; None when none has."""
    modes = {c.get("mode") for c in group if c.get("mode")}
    return MODE_LABEL.get(frozenset(("flight", "land") if "both" in modes else modes))


def contract_title_edit(vanilla, group, mode=False):
    amts = title_amounts(group)
    n_bp = sum(1 for c in group if c["pools"])
    bp = "" if not n_bp else (" [BP]" if n_bp == len(group) else " [BP]*")
    ml = mode_label(group) if mode else None
    parts = [p for p in ("[%s]" % ml if ml else "", ("[%s Rep]" % "/".join(_num(a) for a in amts)) if amts else "", bp.strip()) if p]
    return "%s <EM4>%s</EM4>" % (vanilla, " ".join(parts)) if parts else None


def _faction_label(ini, faction_text, scope_text, scope):
    label = (ini.value(ini.find(faction_text) or "") or "").strip()
    sc = (ini.value(ini.find(scope_text) or "") or "").strip()
    if not label:
        return None
    if _short(scope) == "ReputationScope_Affinity":
        return label + " Affinity"
    if sc and not label.lower().endswith(sc.lower()) and _short(scope) not in ("ReputationScope_Wikelo",) and "standing" not in sc.lower():
        label += " " + sc
    return label


def _ore_name(ini, key):
    return re.sub(r"\s*\((?:Raw|Ore|R)\)\s*$", "", (ini.value(ini.find(key) or "") or "").strip())


def _signature_lines(ini, group, signatures):
    """"Quantainium 3170" per ore this contract's orders ask for, matched by name (the order and the rock can use different keys for one ore)."""
    by_name = {_ore_name(ini, k).lower(): v for k, v in (signatures or {}).items() if _ore_name(ini, k)}
    out = {}
    for c in group:
        for key in c.get("resources") or ():
            name = _ore_name(ini, key)
            if name.lower() in by_name:
                out[name] = by_name[name.lower()]
    return ["%s %d" % (n, out[n]) for n in sorted(out)]


def contract_desc_block(ini, group, options, signatures=None):
    """The text added after a contract description: reputation by faction, cooldown, blueprints (and debug names when asked)."""
    blocks = []
    lines, order, multi, rank_of = {}, [], False, {}
    for c in group:
        for key, amt in _rep_by_faction(c, None).items():
            label = _faction_label(ini, key[2], key[3], key[1])
            if label:
                if label not in lines:
                    lines[label] = set(); order.append(label)
                    sc = _short(key[1])
                    rank_of[label] = 2 if sc == "ReputationScope_Affinity" else (1 if sc == "ReputationScope_Guild" else 0)
                lines[label].add(amt)
    order.sort(key=lambda lb: rank_of[lb])                  # the faction itself first, then its guild, then affinity (a stable sort keeps the rest)
    if lines:
        multi = any(len(v) > 1 for v in lines.values())
        rows = ["<EM4>Reputation Awarded%s</EM4>" % (" (by difficulty)" if multi else "")]
        rows += ["<EM4>%s:</EM4> %s" % (lb, " / ".join(_commas(a) for a in sorted(lines[lb]))) for lb in order]
        blocks.append(NL.join(rows))
    cds = sorted({c["cooldown"] for c in group if c["cooldown"]})
    if cds:
        blocks.append("<EM4>Cooldown:</EM4> " + " / ".join(_cooldown_text(m) for m in cds))
    ace = sorted({a for c in group for a in c.get("ace") or ()})
    if ace and ace[-1]:
        blocks.append("<EM4>Ace Pilot Chance:</EM4> " + " / ".join("%d%%" % a for a in ace))
    sig = _signature_lines(ini, group, signatures)
    if sig:
        blocks.append("<EM4>Scan Signatures (RS):</EM4> " + ", ".join(sig))
    pools = []
    for c in group:
        for name, names in c["pools"]:
            lst = []
            for key, typ in names:
                txt = (ini.value(ini.find(key) or "") or "").strip()
                if txt:
                    lst.append("- %s%s" % (txt, " (%s)" % BLUEPRINT_LABEL[typ] if typ in BLUEPRINT_LABEL else ""))
            if lst and lst not in pools:
                pools.append(lst)
    if pools:
        rank = next((c["rank"] for c in group if c["pools"] and c["rank"]), None)
        rank = (ini.value(ini.find(rank) or "") or "").strip() if rank else ""
        suffix = " (%s only)" % rank if rank else ""
        if len(pools) == 1:
            blocks.append("<EM4>Potential Blueprints%s</EM4>%s%s" % (suffix, NL, NL.join(pools[0])))
        else:
            parts = ["<EM4>Multiple Blueprint Pools%s</EM4>" % suffix]
            for n, lst in enumerate(pools, 1):
                parts.append("<EM4>Pool %d</EM4>%s%s" % (n, NL, NL.join(lst)))
            blocks.append(NL.join(parts))
    if options.get("contract_debug"):
        names = []
        for c in group:
            if c["debug"] and c["debug"] not in names:
                names.append(c["debug"])
        if names:
            blocks.append("<EM4>Debug Name(s):</EM4> " + ", ".join(names))
    return (NL + NL).join(blocks)


def titles_of(ini, contracts):
    """{title key: its contracts}."""
    by_title = {}
    for c in contracts:
        tk = ini.find(c.get("title"))
        if tk and "desc" not in tk and not tk.startswith("loc_"):  # a few contracts name the wrong kind of text key (or none): left alone
            by_title.setdefault(tk, []).append(c)
    return by_title


def contract_edits(ini, contracts, options, report, signatures=None):
    """{ini key: new value} for the contract rules (titles: reputation and blueprint flag; descriptions: reputation, cooldown, blueprints)."""
    by_title, by_desc = titles_of(ini, contracts), {}
    for c in contracts:
        dk = ini.find(c.get("desc"))
        if dk and "desc" in dk and "title" not in dk:
            by_desc.setdefault(dk, []).append(c)
    edits = {}
    if options.get("contract_titles"):
        for k, group in by_title.items():
            new = contract_title_edit(ini.value(k), group, options.get("contract_mode"))
            if new:
                edits[k] = new
        report["contract_titles"] = len(edits)
    if options.get("contract_desc"):
        n = 0
        for k, group in by_desc.items():
            block = contract_desc_block(ini, group, options, signatures)
            if block:
                edits[k] = ini.value(k) + NL + NL + block
                n += 1
        report["contract_desc"] = n
    return edits


# ------------------------------------------------------------------ StarStrings as the base
STARSTRINGS_BUILD_KEY = "starstrings_for_version"
MIN_SHARED = 0.9                             # a file with fewer of the game's text keys than this is not a text file for this game


def starstrings_edits(ini, base, same_build):
    """{ini key: StarStrings' value} for every text it changed. Made for another game build, only the texts that still hold the game's current wording
    in full are taken: the rest may be old text, and ours or the game's own is used instead."""
    if sum(1 for k in ini.index if k in base.index) < MIN_SHARED * len(ini.index):
        return {}
    out = {}
    for k in ini.index:
        new, now = base.value(k), ini.value(k)
        if new is None or new == now or not new.strip():
            continue
        if same_build or (now.strip() and now.strip() in new):
            out[k] = new
    return out


def add_mode_tag(title, label):
    """The [Flight] / [Land] tag, inside the title's last tag block when it ends with one."""
    head, sep, tail = title.rpartition("<EM4>[")
    if sep and tail.rstrip().endswith("</EM4>"):
        return "%s<EM4>[%s] [%s" % (head, label, tail)
    return "%s <EM4>[%s]</EM4>" % (title, label)


def layer(ini, theirs, ours, contracts, illegal, options, report):
    """Both sets of edits as one: StarStrings where it changed a text, with our extras added to it; our own edit everywhere else."""
    out = dict(theirs)
    if options["contract_titles"] and options["contract_mode"]:
        for k, group in titles_of(ini, contracts).items():
            label = mode_label(group)
            if label and k in out:
                out[k] = add_mode_tag(out[k], label)
    if options["illegal"]:
        for k in {ini.find(ref) for ref in illegal} & out.keys():
            if "[!]" not in out[k]:
                out[k] = "[!] " + out[k]
    report["starstrings"] = len(theirs)
    report["extras"] = len(ours.keys() - theirs.keys()) + sum(out[k] != theirs[k] for k in theirs)
    return {**ours, **out}


# ------------------------------------------------------------------ the whole build
def generate(text, items, contracts, options, illegal=(), signatures=None, base=None, build=None):
    """(new text, report): the vanilla text with every enabled rule applied. All rules read the vanilla values (nothing reads another rule's output).
    `base` is StarStrings' text, `build` (branch, change number) this game's build, to see whether that text was made for it."""
    options = dict(DEFAULTS, **{k: v for k, v in (options or {}).items() if k in OPTIONS + ("contract_debug",)})
    ini = IniText(text)
    report = {}
    edits = {}
    if options["items"] or options["missiles"] or options["multitool"]:
        edits.update(item_edits(ini, items, options, report))
    if options["contract_titles"] or options["contract_desc"]:
        edits.update(contract_edits(ini, contracts, options, report, signatures))
    edits.update(commodity_edits(ini, illegal, options, report))
    if base is not None:
        theirs = IniText(base)
        made_for = (theirs.value(STARSTRINGS_BUILD_KEY) or "").strip().lower()
        report["same_build"] = bool(build and all(build) and made_for.startswith(build[0].lower() + "_") and made_for.endswith("_" + build[1]))
        edits = layer(ini, starstrings_edits(ini, theirs, report["same_build"]), edits, contracts, illegal, options, report)
    for k, v in edits.items():
        ini.set(k, v)
    report["changed"] = len(edits)
    return ini.text(), report


@dcb.one_at_a_time
def build(archive, options, ini_member="Data/Localization/english/global.ini", dcb_member="Data/Game2.dcb", base=None, game_build=None):
    """(new text, report) from a game folder's Data.p4k: the vanilla English text and the database are both read from the archive, never from disk.
    `base` (bytes): the StarStrings text to start from, for `game_build` see `generate`."""
    from . import p4k
    entries = p4k.find_entries(archive, [ini_member, dcb_member])
    if ini_member not in entries:
        raise p4k.P4kError("the game's English text file was not found")
    text = p4k.read_entry(archive, entries[ini_member], limit=64 * 1024 * 1024).decode("utf-8", "surrogateescape")          # the byte order mark stays: the file is written back the way the game ships it
    items, contracts, illegal, signatures = {}, [], set(), {}
    wants_db = any(options.get(k, True) for k in ("items", "missiles", "multitool", "illegal", "contract_titles", "contract_desc"))
    if wants_db:
        if dcb_member not in entries:
            raise p4k.P4kError("the game's database was not found")
        core = dcb.DataCore(p4k.read_entry(archive, entries[dcb_member], limit=dcb.MAX_FILE))
        items = read_items(core)
        if options.get("contract_titles", True) or options.get("contract_desc", True):
            contracts = read_contracts(core, items)
        if options.get("illegal", True):
            illegal = read_illegal(core)
        if options.get("contract_desc", True):
            signatures = read_signatures(core)
    return generate(text, items, contracts, options, illegal, signatures,
                    base=None if base is None else base.decode("utf-8", "surrogateescape"), build=game_build)

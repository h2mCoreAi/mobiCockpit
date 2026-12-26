"""Item facts for the FPS additions (docs/FPS_CONTRACT.md): names, fire modes, rate of fire, magazine size, armor.

Read from the player's own `Data.p4k` (the database through `dcb.py`, the names from the English text), files on disk only, never the game
process (AGENTS.md rule 2 / H1). Same caching as `shipnames.py`, whose loader this reuses: built once per game build on a background thread,
kept as `fpsitems.json` next to settings.json, never in the repo, never uploaded. `facts()` never blocks: it answers {} until ready.
"""
import json
import pathlib

from . import dcb, keydefaults, p4k, shipnames

CACHE_NAME = "fpsitems.json"
VERSION = 1                                    # bump when the cached shape changes
_GUNS = ("Small", "Medium", "Large")           # WeaponPersonal sizes that are carried firearms; gadgets, knives and grenades are other sub types
_NOT_GUN = ("Healing", "TractorBeam", "Salvage", "Mining", "Repair")        # fire action names of tools that sit in weapon slots


def _enum(v):
    return str(v or "").replace("enum:", "")


def _actions(core, ptr, out, depth=0):
    """(mode name, rounds per minute, action kind) of one fire action; charged and sequence actions are looked into."""
    got = core.follow(ptr) if depth < 4 else None
    if got is None:
        return
    kind, p = got
    if kind == "SWeaponActionSequenceParams":
        for e in p.get("sequenceEntries") or ():
            e = core.follow(e)
            if e:
                _actions(core, e[1].get("weaponAction"), out, depth + 1)
        return
    rpm = p.get("fireRate")
    if not rpm:
        inner = []
        _actions(core, p.get("weaponAction"), inner, depth + 1)
        rpm = inner[0][1] if inner else None
    out.append((p.get("name") or "", rpm, kind))


def _weapon(core, props):
    acts = []
    for a in props.get("fireActions") or ():
        _actions(core, a, acts)
    fire = []
    for name, _, _ in acts:
        if name and name not in fire:
            fire.append(name)
    out = {"gun": bool(acts) and not any(w in kind for _, _, kind in acts for w in _NOT_GUN)}
    if fire:
        out["fire"] = fire
    rpm = next((r for _, r, _ in acts if r), None)
    if rpm:
        out["rpm"] = int(rpm)
    return out


def item_facts(core):
    """{lowercase class: {"name" (text key), "type", "sub", and as they apply "gun", "fire", "rpm", "mag", "magcls", "reduction", "tmin",
    "tmax"}} for personal weapons and armor."""
    ecd = core.struct_index("EntityClassDefinition")
    if ecd is None:
        raise dcb.DcbError("DataCore has no EntityClassDefinition")
    guids = core.guid_index()

    def target(ref):
        i = guids.get(ref[2]) if isinstance(ref, tuple) and ref[:1] == ("ref",) else None
        return None if i is None else core.record(i)

    def short(rec):
        return rec["name"].split(".", 1)[-1].lower()

    out, mags, phys = {}, {}, {}
    for i, si in enumerate(core.record_structs()):
        if si != ecd:
            continue
        rec = core.record(i)
        comps = {}
        for c in core.field(ecd, core.inst_off(ecd, rec["inst"]), "Components") or ():
            kind = core.pointed(c)
            if kind:
                comps[kind] = c
        if "SAttachableComponentParams" not in comps:
            continue
        ad = core.follow(comps["SAttachableComponentParams"])[1].get("AttachDef") or {}
        typ, sub = _enum(ad.get("Type")), _enum(ad.get("SubType"))
        cls = short(rec)
        if "SAmmoContainerComponentParams" in comps and typ == "WeaponAttachment":
            n = core.follow(comps["SAmmoContainerComponentParams"])[1].get("maxAmmoCount")
            if n:
                mags[cls] = int(n)
            continue
        if typ != "WeaponPersonal" and not typ.startswith("Char_Armor"):
            continue
        f = {"name": (ad.get("Localization") or {}).get("Name"), "type": typ, "sub": sub}
        if typ == "WeaponPersonal" and "SCItemWeaponComponentParams" in comps:
            props = core.follow(comps["SCItemWeaponComponentParams"])[1]
            f.update(_weapon(core, props))
            f["gun"] = f["gun"] and sub in _GUNS
            mag = target(props.get("ammoContainerRecord"))
            if mag:
                f["magcls"] = short(mag)
        if "SCItemSuitArmorParams" in comps:
            macro = target(core.follow(comps["SCItemSuitArmorParams"])[1].get("damageResistance"))
            if macro:
                key = macro["name"]
                if key not in phys:
                    d = core.read(macro["struct"], core.inst_off(macro["struct"], macro["inst"]))
                    phys[key] = ((d.get("damageResistance") or {}).get("PhysicalResistance") or {}).get("Multiplier")
                if phys[key] is not None:
                    f["reduction"] = round(min(1.0, max(0.0, 1.0 - phys[key])), 3)
        if "SCItemClothingParams" in comps:
            t = core.follow(comps["SCItemClothingParams"])[1].get("TemperatureResistance") or {}
            if t.get("MinResistance") is not None and t.get("MaxResistance") is not None and t["MaxResistance"] > t["MinResistance"]:
                f["tmin"], f["tmax"] = round(t["MinResistance"]), round(t["MaxResistance"])
        out[cls] = f
    for f in out.values():
        if f.get("magcls") in mags:
            f["mag"] = mags[f["magcls"]]
    return out


@dcb.one_at_a_time
def build(game_dir, archive=None):
    """{"v", "names": {}, "items": item_facts with English names}. A database this reader does not know gives no items (cached: it
    will not change until the next game update)."""
    archive = archive or keydefaults.p4k_path(game_dir)
    if archive is None:
        raise p4k.P4kError("Data.p4k not found")
    texts = {}
    for line in (shipnames._ini_text(game_dir, archive) or "").splitlines():
        k, sep, v = line.partition("=")
        k = k.strip().lower()
        if sep and k.startswith(shipnames.ITEM):
            v = shipnames._TAGS.sub("", v.replace("\\n", " ")).strip()
            if v:
                texts[k[:-2] if k.endswith(",p") else k] = v
    items = {}
    try:
        entries = p4k.find_entries(archive, [shipnames.DCB_ENTRY])
        if shipnames.DCB_ENTRY in entries:
            items = item_facts(dcb.DataCore(p4k.read_entry(archive, entries[shipnames.DCB_ENTRY], limit=dcb.MAX_FILE)))
    except dcb.DcbError:
        pass
    for f in items.values():
        name = texts.get(shipnames._key(f.pop("name", None)) or "")
        if name:
            f["name"] = name
    return {"v": VERSION, "names": {}, "items": items}


class FpsItems(shipnames.ShipNames):
    """The loader of shipnames.py (background thread, per-build cache, retry after a failed read) with this module's cache and builder."""

    def __init__(self, get_game_dir, data_dir=None, builder=build):
        super().__init__(get_game_dir, data_dir, builder)
        self.cache = pathlib.Path(data_dir) / CACHE_NAME if data_dir else None

    def _load_cache(self, fp):
        data = super()._load_cache(fp)
        return data if data and data.get("v") == VERSION else None

    def facts(self):
        """{lowercase class: facts}, {} while they are being read or when they cannot be. Never blocks, never raises."""
        try:
            data = self._get()[0]
        except (OSError, ValueError, TypeError):
            return {}
        return (data or {}).get("items") or {}

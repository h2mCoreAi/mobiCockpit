"""Our own text pack (cockpit/textpack.py, rule 13a): the text file wrapper, the item rules, the contract rules and the whole build, on small synthetic
facts and a synthetic Data.p4k. No game file is touched and nothing of CIG's is in the repo."""
import os
import pathlib
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import p4k, textpack  # noqa: E402

INI = (
    "\ufeffitem_Name_SHLD_TEST_S02_RPEL=RPEL\r\n"
    "item_Desc_SHLD_TEST_S02_RPEL=Item Type: Shield\\nSize: 2\\nGrade: D\\nClass: Civilian\\n\\nA shield.\r\n"
    "item_Name_COOL_TEST_S01_BESP=Bespoke Cooler\r\n"
    "item_Desc_COOL_TEST_S01_BESP=Item Type: Cooler\\nGrade: Bespoke\\nClass: Industrial\r\n"
    "item_Name_WPN_TEST_S1_RIFLE=Rifle\r\n"
    "item_Desc_WPN_TEST_S1_RIFLE=Item Type: Gun\\nClass: Military\r\n"
    "item_NameGMISL_S02_IR_TEST_FOX=Fox II-G Missile\r\n"
    "item_NameGMISL_S02_IR_TEST_FOX_short=Fox II-G\r\n"
    "item_NameMISL_S10_EM_TEST_BIG=Big X-EM Torpedo\r\n"
    "item_NameGRIN_MULTITOOL_01_CUTTER=OxyTorch Cutter Attachment [BROKEN]\r\n"
    "item_NameGRIN_MULTITOOL_01_CUTTER_MAG=OxyTorch Canister\r\n"
    "item_Name_STH_TEST_S03_STEALTH=Ghost,P\r\n"
    "item_Desc_STH_TEST_S03_STEALTH=Class: Stealth\\nGrade: B\r\n"
    "Faction_One=Covalex Hauling\r\n"
    "Faction_Guild=Interstellar Transport Guild\r\n"
    "Scope_Hauling=Hauling\r\n"
    "Scope_Standing=Standing\r\n"
    "Rank_Jr=Jr. Contractor\r\n"
    "item_Name_BP_ONE=Trawler Scraper Module\r\n"
    "item_Name_BP_TWO=Gallant Rifle\r\n"
    "c_title_a=Haul Boxes\r\n"
    "c_title_b=Haul Crates\r\n"
    "c_desc_a=Move boxes.\r\n"
    "c_desc_b=Move crates.\r\n"
    "unrelated=left alone\r\n"
)


def item(name, typ, size=1, grade=1, sig=None, desc=None, short=None):
    return {"name": "@" + name, "short": ("@" + short) if short else "@LOC_EMPTY", "desc": ("@" + desc) if desc else None, "type": typ, "size": size, "grade": grade, "sig": sig}


ITEMS = {
    "SHLD_TEST_S02_RPEL": item("item_Name_SHLD_TEST_S02_RPEL", "Shield", 2, 4, desc="item_Desc_SHLD_TEST_S02_RPEL"),
    "COOL_TEST_S01_BESP": item("item_Name_COOL_TEST_S01_BESP", "Cooler", 1, 1, desc="item_Desc_COOL_TEST_S01_BESP"),
    "WPN_TEST_S1_RIFLE": item("item_Name_WPN_TEST_S1_RIFLE", "WeaponPersonal", 1, 1, desc="item_Desc_WPN_TEST_S1_RIFLE"),
    "GMISL_S02_IR_TEST_FOX": item("item_Name_GMISL_S02_IR_TEST_FOX".replace("Name_", "Name"), "Missile", 2, 1, "Infrared", short="item_NameGMISL_S02_IR_TEST_FOX_short"),
    "MISL_S10_EM_TEST_BIG": item("item_NameMISL_S10_EM_TEST_BIG", "Missile", 10, 1, "Electromagnetic"),
    "GRIN_MULTITOOL_01_CUTTER": item("item_NameGRIN_MULTITOOL_01_CUTTER", "WeaponAttachment", 1, 1),
    "GRIN_MULTITOOL_01_CUTTER_MAG": item("item_NameGRIN_MULTITOOL_01_CUTTER_MAG", "WeaponAttachment", 1, 1),
    "STH_TEST_S03_STEALTH": item("item_Name_STH_TEST_S03_STEALTH", "Misc", 3, 2, desc="item_Desc_STH_TEST_S03_STEALTH"),
}


def rep(faction, scope, amount):
    return {"faction": "FactionReputation." + faction, "faction_text": "@Faction_" + faction.split("_")[-1], "scope": "SReputationScopeParams." + scope,
            "scope_text": "@Scope_Standing" if "Guild" in scope else "@Scope_Hauling", "amount": amount}


def contract(title, desc, reps=(), pools=(), cooldown=None, rank=None, debug="D"):
    return {"title": ("@" + title) if title else None, "desc": ("@" + desc) if desc else None, "debug": debug, "nfr": False, "rep": list(reps), "pools": list(pools), "cooldown": cooldown, "rank": rank}


def ini_with_item_edits():
    return textpack.IniText(INI)


def test_ini_wrapper_keeps_every_other_byte_and_finds_keys_by_their_spellings():
    ini = textpack.IniText(INI)
    assert ini.value("item_name_shld_test_s02_rpel") == "RPEL" and ini.value("item_name_sth_test_s03_stealth") == "Ghost,P"
    assert ini.find("@item_Name_STH_TEST_S03_STEALTH") == "item_name_sth_test_s03_stealth"          # ",P" on a key does not matter
    assert ini.find("@item_Desc_SHLD_TEST_S02_RPEL_SCItem") == "item_desc_shld_test_s02_rpel"           # `_scitem` present or not
    assert ini.find("@LOC_EMPTY") is None and ini.find(None) is None and ini.find("plain") is None
    ini.set("unrelated", "changed")
    out = ini.text()
    assert out.replace("unrelated=changed", "unrelated=left alone") == INI                                 # line endings and the BOM survive
    assert "unrelated=changed\r\n" in out


def test_item_rules_prefix_components_tag_missiles_and_shorten_multitools():
    ini = textpack.IniText(INI)
    rep_ = {}
    ed = textpack.item_edits(ini, ITEMS, textpack.DEFAULTS, rep_)
    assert ed["item_name_shld_test_s02_rpel"] == "Civ/2/D RPEL"                                              # class from the text, size and grade from the database
    assert "item_name_cool_test_s01_besp" not in ed                                                         # a Bespoke grade is left alone
    assert "item_name_wpn_test_s1_rifle" not in ed                                                          # not a ship component
    assert ed["item_namegmisl_s02_ir_test_fox"] == "[IR2] Fox-G Missile" and ed["item_namegmisl_s02_ir_test_fox_short"] == "[IR2] Fox-G"
    assert ed["item_namemisl_s10_em_test_big"] == "[EM10] Big X-EM Torpedo"                                # a torpedo's X is part of its name
    assert ed["item_namegrin_multitool_01_cutter"] == "Cutter"
    assert "item_namegrin_multitool_01_cutter_mag" not in ed                                                # only the attachments themselves
    assert ed["item_name_sth_test_s03_stealth"] == "Sth/3/B Ghost,P"
    assert rep_ == {"items": 2, "missiles": 2, "multitool": 1}
    off = textpack.item_edits(ini, ITEMS, {"items": False, "missiles": False, "multitool": False}, {})
    assert off == {}                                                                                         # each rule has its own switch


def test_contract_titles_show_the_reputation_and_a_blueprint_flag():
    a = contract("c_title_a", "c_desc_a", [rep("One", "ReputationScope_Hauling", 100), rep("Guild", "ReputationScope_Guild", 50)], pools=[("P", [("@item_Name_BP_ONE", "SalvageModifier")])])
    b = contract("c_title_a", "c_desc_a", [rep("One", "ReputationScope_Hauling", 200), rep("One", "ReputationScope_Hauling", 60), rep("One", "ReputationScope_Hauling", -500)])
    ini = textpack.IniText(INI)
    assert textpack.title_amounts([a, b]) == [100, 260]                                                     # positive amounts of one faction add up; the guild's are not in the title
    assert textpack.contract_title_edit("Haul Boxes", [a, b]) == "Haul Boxes <EM4>[100/260 Rep] [BP]*</EM4>"       # only some variants carry a blueprint
    assert textpack.contract_title_edit("T", [a]) == "T <EM4>[100 Rep] [BP]</EM4>"
    assert textpack.contract_title_edit("T", [contract("x", "y")]) is None                                  # nothing to say: no edit
    aff = contract("t", "d", [rep("One", "ReputationScope_Affinity", 40)])
    assert textpack.contract_title_edit("T", [aff]) == "T <EM4>[40 Rep]</EM4>"                              # the affinity amount only when nothing else is paid
    neg = contract("t", "d", [rep("One", "FactionReputationScope", -190500)])
    assert textpack.contract_title_edit("T", [neg]) == "T <EM4>[-190500 Rep]</EM4>"
    assert textpack.contract_title_edit("T", [contract("t", "d", pools=[("P", [])])]) == "T <EM4>[BP]</EM4>"
    assert ini.value("c_title_a") == "Haul Boxes"


def test_contracts_are_tagged_flight_or_land_from_their_generator_and_template_names():
    m = textpack.contract_mode
    assert m("HeadHunters_Mercenary_FPS", "EliminateAll") == "land" and m("HeadHunters_Mercenary_Ship", "Bounty_NearLocation") == "flight"
    assert m("UnitedWayfarersClub", "ShipRefueling") == "flight" and m("Shubin_ResourceGathering_GroundMining", "ItemResourceGathering_Generic") == "land"
    assert m("Shubin_ResourceGathering_ShipMining", "ItemResourceGathering_Generic") == "flight"       # the generator decides when the template is generic
    assert m("HeadHunters_DestroyItems", "DestroyItems") == "land" and m("HeadHunters_DestroyItems", "DestroyItems_BombingRun_ShipCombatEncounter") == "flight"
    assert m("X", "MissingPersons_Space") == "flight" and m("X", "MissingPersons_ParentLocation_MarkerToGuide") == "land"
    for t in ("Phase3-MainMission", "Chain_Locate-Eliminate_Single", "Courier_StealRetrieve_1H", "AttackDestructibleEntities_ServerRacks_Locked_01", "ItemResourceGathering_Generic_NyxPlanet"):
        assert m("X", t) == "land", t
    assert m("X", "DestroySatellite_Lawful") == "flight" and m("X", "DestroyItems_KillShip") == "flight"
    for t in ("DefendDestructibleEntities", "AttackDestructibleEntities_Supplies", "AttackDestructibleEntities_EliminateAll_Supplies", "DestroyItems_Starchitect_Gastanks_Killship"):
        assert m("FoxwellEnforcement_DefendDestructibleEntities", t) == "flight", t       # flown, seen in the game 2027-01-01
    assert m("NorthRock_CareerBoard", "DestroyItems_Starchitect_GasTanks") is None and m("X", "DestroyItems_Starchitect_Generators") == "land"
    assert m("Shubin_CareerBoard", "ItemResourceGathering_Generic_NyxPlanet", "CB_URW_R_Shubin_RG_SMine_Nyx_MediumQuantity_Tin_Hub") == "flight"
    assert m("Adagio_CareerBoard", "ItemResourceGathering_Generic_NyxPlanet", "CB_URW_R_Adagio_SSalvage_10SCU_RMC") == "flight"
    assert m("Adagio_CareerBoard", "ItemResourceGathering_Generic_NyxPlanet", "CB_URW_L_Adagio_FPSSalvage_2_S01_Cooler") == "land"
    assert m("Shubin_CareerBoard", "ItemResourceGathering_Generic_NyxPlanet", "CB_URW_R_Shubin_RG_GVMine_Nyx_Hub") == "land"
    assert m("X", "SecurityPatrol") is None and m("X", "Courier_3boxes") is None
    assert m("CFP_Courier", "Courier_1box") is None and m("Tutorial_Generator_Stanton1", "Tutorial_Part1") is None and m(None, None) is None
    base = contract("t", "d", [rep("One", "ReputationScope_Hauling", 100)])
    f, l = dict(base, mode="flight"), dict(base, mode="land")
    assert textpack.mode_label([f]) == "Flight" and textpack.mode_label([f, l]) == "Flight/Land" and textpack.mode_label([base]) is None
    assert textpack.contract_title_edit("T", [f], mode=True) == "T <EM4>[Flight] [100 Rep]</EM4>"
    assert textpack.contract_title_edit("T", [f]) == "T <EM4>[100 Rep]</EM4>"                          # the tag is its own tick box
    assert textpack.contract_title_edit("T", [dict(contract("t", "d"), mode="land")], mode=True) == "T <EM4>[Land]</EM4>"


def test_the_spawn_lists_decide_flight_or_land_before_the_names():
    class Core:
        objs = {"s": ("MissionPropertyValue_ShipSpawnDescriptions", {"spawnDescriptions": [1]}), "n": ("MissionPropertyValue_NPCSpawnDescriptions", {"spawnDescriptions": [1]}),
                "e": ("MissionPropertyValue_NPCSpawnDescriptions", {"spawnDescriptions": []}), "b": ("MissionPropertyValue_Boolean", {"value": 1})}

        def pointed(self, p):
            return self.objs[p[1]][0] if p[1] in self.objs else None

        def follow(self, p):
            return self.objs.get(p[1])

    kinds = lambda keys: textpack.spawn_kinds(Core(), {k: ("ptr", k) for k in keys})
    assert kinds("sb") == {"ship"} and kinds("sne") == {"ship", "foot"} and kinds("eb") == set() and kinds("z") == set()
    assert textpack.spawn_kinds(Core(), {"a": None, "b": 3, "c": ()}) == set()
    m = textpack.mode_from_spawns
    assert m("land", "SomethingNew", {"ship"}) == "flight" and m(None, "SecurityPatrol", {"ship"}) == "flight" and m("flight", "X", {"foot"}) == "land"
    assert m("flight", "ShipHeist", {"ship", "foot"}) == "both" and m("land", "HijackedShip_890J", {"ship"}) == "both"
    assert m("land", "Locate-Eliminate_Single", {"ship"}) == "land" and m("land", "LocateMulti-Eliminate_Single", {"ship"}) == "land"      # the game's text: boots on the ground
    assert m("land", "EliminateAll", set()) == "land" and m(None, None, set()) is None                                                      # no list: the names
    base = contract("t", "d", [rep("One", "ReputationScope_Hauling", 100)])
    assert textpack.mode_label([dict(base, mode="both")]) == textpack.mode_label([dict(base, mode="both"), dict(base, mode="flight")]) == "Flight/Land"


def test_contract_descriptions_get_reputation_cooldown_and_blueprint_blocks():
    ini = textpack.IniText(INI)
    pool = [("@item_Name_BP_ONE", "SalvageModifier"), ("@item_Name_BP_TWO", "WeaponPersonal")]
    a = contract("c_title_a", "c_desc_a", [rep("Guild", "ReputationScope_Guild", 50), rep("One", "ReputationScope_Hauling", 100)], pools=[("P1", pool)], cooldown=90, rank="@Rank_Jr", debug="Alpha")
    b = contract("c_title_a", "c_desc_a", [rep("One", "ReputationScope_Hauling", 1500)], cooldown=0, debug="Beta")
    got = textpack.contract_desc_block(ini, [a, b], {"contract_debug": True})
    lines = got.split("\\n")
    assert lines[0] == "<EM4>Reputation Awarded (by difficulty)</EM4>"
    assert lines[1] == "<EM4>Covalex Hauling:</EM4> 100 / 1,500"                                          # the scope's word is not added when the name already ends with it
    assert "<EM4>Interstellar Transport Guild:</EM4> 50" in got and got.index("Covalex") < got.index("Interstellar")      # the faction before its guild
    assert "<EM4>Cooldown:</EM4> 1hr 30mins" in got                                                          # minutes become hours; a cooldown of 0 is not printed
    assert "<EM4>Potential Blueprints (Jr. Contractor only)</EM4>\\n- Trawler Scraper Module (Salvage Mod)\\n- Gallant Rifle" in got
    assert got.endswith("<EM4>Debug Name(s):</EM4> Alpha, Beta")
    assert "Debug Name" not in textpack.contract_desc_block(ini, [a], {})                                     # debug names are off unless asked
    two = textpack.contract_desc_block(ini, [contract("t", "d", pools=[("P1", pool[:1])]), contract("t", "d", pools=[("P2", pool[1:])])], {})
    assert two.startswith("<EM4>Multiple Blueprint Pools</EM4>\\n<EM4>Pool 1</EM4>\\n- Trawler") and "\\n<EM4>Pool 2</EM4>\\n- Gallant Rifle" in two
    assert textpack.contract_desc_block(ini, [contract("t", "d")], {}) == ""


def test_illegal_goods_are_marked_and_raw_names_are_turned_round():
    ini = textpack.IniText("items_commodities_maze=Maze\r\nitems_commodities_raw_ice,P=Raw Ice\r\nitems_commodities_raw_ice_desc=Raw ice.\r\nitems_commodities_iron_ore=Iron (Ore)\r\n")
    report = {}
    edits = textpack.commodity_edits(ini, {"@items_commodities_maze", "@items_commodities_raw_ice", "@items_commodities_nope"}, {"illegal": True, "raw": True}, report)
    assert edits == {"items_commodities_maze": "[!] Maze", "items_commodities_raw_ice": "[!] Ice (Raw)"} and report == {"raw": 1, "illegal": 2}
    assert textpack.commodity_edits(ini, {"@items_commodities_maze"}, {"illegal": False, "raw": False}, {}) == {}


def test_descriptions_get_the_ace_chance_and_the_scan_signatures_of_the_ores_asked_for():
    ini = textpack.IniText("items_commodities_iron=Iron\r\nitems_commodities_iron_ore=Iron (Ore)\r\nitems_commodities_gold=Gold\r\n")
    group = [{"rep": [], "cooldown": None, "pools": [], "rank": None, "debug": None, "ace": [0, 25], "resources": ["@items_commodities_iron_ore", "@items_commodities_gold"]}]
    block = textpack.contract_desc_block(ini, group, {}, {"@items_commodities_iron": 3400})
    assert block == "<EM4>Ace Pilot Chance:</EM4> 0% / 25%\\n\\n<EM4>Scan Signatures (RS):</EM4> Iron 3400"          # nothing for gold: no rock of it was read
    group[0]["ace"], group[0]["resources"] = [0], []
    assert textpack.contract_desc_block(ini, group, {}, {}) == ""                                                  # "no aces" alone says nothing


class FakeCore:
    """Just enough of dcb.DataCore for the readers: a pointer is ("ptr", name), a reference ("ref", 0, guid)."""

    def __init__(self, pointers=None, records=()):
        self.pointers, self.records = pointers or {}, list(records)          # records: (struct name, record name, properties)

    def follow(self, p):
        return self.pointers.get(p[1]) if isinstance(p, tuple) and p[0] == "ptr" else None

    def pointed(self, p):
        got = self.follow(p)
        return got[0] if got else None

    def struct_index(self, name):
        return name if any(r[0] == name for r in self.records) else None

    def record_structs(self):
        return [r[0] for r in self.records]

    def record(self, i):
        return {"name": self.records[i][1], "struct": self.records[i][0], "inst": i}

    def inst_off(self, si, inst):
        return inst

    def read(self, si, o):
        return self.records[o][2]

    def guid_index(self):
        return {r[1]: i for i, r in enumerate(self.records)}


def ref(name):
    return ("ref", 0, name)


def test_illegal_goods_are_read_from_every_jurisdiction():
    core = FakeCore({"c": ("ControlledSubstanceClass", {"resources": [ref("Res.Maze")]})}, [
        ("Jurisdiction", "J.one", {"prohibitedResources": [ref("Res.Hides"), ref("Res.gone")], "controlledSubstanceClasses": [("ptr", "c")]}),
        ("Jurisdiction", "J.two", {"controlledSubstanceClasses": [{"resources": [ref("Res.Slam")]}]}),
        ("ResourceType", "Res.Maze", {"displayName": "@maze"}), ("ResourceType", "Res.Hides", {"displayName": "@hides"}), ("ResourceType", "Res.Slam", {"displayName": "@slam"})])
    assert textpack.read_illegal(core) == {"@maze", "@hides", "@slam"}


def test_scan_signatures_come_from_ship_rocks_that_agree():
    pointers, records = {}, []

    def rock(name, ore, value):
        pointers.update({name + "s": ("SSCSignatureSystemParams", {"radarProperties": ("ptr", name + "r")}), name + "r": ("Radar", {"baseSignatureParams": ("ptr", name + "b")}),
                         name + "b": ("Base", {"signatures": [0, 0, 0, 0, value]}), name + "m": ("MineableParams", {"composition": ref("Comp." + name)})})
        records.append(("EntityClassDefinition", "E." + name, {"Components": [("ptr", name + "s"), ("ptr", name + "m")]}))
        records.append(("Composition", "Comp." + name, {"depositName": "@" + ore}))
    rock("MineableRock_SurfaceRare_Iron", "iron", 3400.0)
    rock("MineableRock_AsteroidRare_Iron", "iron", 3400.0)
    rock("MineableRock_SurfaceRare_Iron_v5", "iron", 1700.0)         # a variant that is not placed: skipped
    rock("MineableRock_FPS_Gem", "gem", 3000.0)                      # hand rocks share one number: skipped
    rock("MineableRock_SurfaceCommon_Tin", "tin", 3100.0)
    rock("MineableRock_AsteroidCommon_Tin", "tin", 3200.0)           # they disagree: not shown
    assert textpack.read_signatures(FakeCore(pointers, records)) == {"@iron": 3400}


def test_ace_chance_and_ore_orders_follow_the_overrides():
    pointers = {"low": ("Float", {"options": [{"value": 0.05}]}), "high": ("Float", {"options": [{"value": 0.33}, {"value": 0.0}]}),
                "o1": ("MissionProperty", {"missionVariableName": textpack.ACE, "value": ("ptr", "low")}),
                "o2": ("MissionProperty", {"missionVariableName": textpack.ACE, "value": ("ptr", "high")}),
                "orders": ("MissionPropertyValue_HaulingOrders", {"haulingOrderContent": [("ptr", "res")]}),
                "res": ("HaulingOrderContent_Resource", {"resource": ref("Res.Iron")})}
    core = FakeCore(pointers, [("ResourceType", "Res.Iron", {"displayName": "@iron"})])
    values = textpack._overrides(core, [("ptr", "o1")])
    values.update(textpack._overrides(core, [("ptr", "o2")]))         # the later level wins
    values["ore"] = ("ptr", "orders")
    assert textpack._ace_and_resources(textpack.Refs(core), values) == ([0, 33], ["@iron"])


def test_a_subcontract_is_its_parent_with_its_own_overrides_and_prerequisites():
    pointers = {
        "h": ("ContractGeneratorHandler_Career", {"contracts": [("ptr", "c")], "defaultAvailability": {"hasPersonalCooldown": True, "personalCooldownTime": 30}}),
        "c": ("CareerContract", {"id": "AA-parent", "template": ref("T.one"), "minStanding": ref("S.low"), "subContracts": [("ptr", "s")],
                                 "paramOverrides": {"stringParamOverrides": [("ptr", "title")], "propertyOverrides": [("ptr", "prop"), ("ptr", "people")]},
                                 "additionalPrerequisites": [("ptr", "need1")], "contractResults": {"contractResults": [("ptr", "bp"), ("ptr", "tag")]}}),
        "s": ("SubContract", {"id": "bb-sub", "stringParamOverrides": [("ptr", "title2")], "boolParamOverrides": [("ptr", "legal")], "propertyOverrides": [("ptr", "ships")],
                              "additionalPrerequisites": [("ptr", "rank"), ("ptr", "need2")]}),
        "title": ("ContractStringParam", {"param": "enum:Title", "value": "@parent"}),
        "title2": ("ContractStringParam", {"param": "enum:Title", "value": "@sub"}),
        "legal": ("ContractBoolParam", {"param": "enum:Illegal", "value": 0}),
        "prop": ("MissionProperty", {"missionVariableName": "Order", "value": ("ptr", "orders")}),
        "people": ("MissionProperty", {"missionVariableName": "Enemies", "value": ("ptr", "npcs")}),
        "ships": ("MissionProperty", {"missionVariableName": "Enemies", "value": ("ptr", "wave")}),
        "npcs": ("MissionPropertyValue_NPCSpawnDescriptions", {"spawnDescriptions": [1]}),
        "wave": ("MissionPropertyValue_ShipSpawnDescriptions", {"spawnDescriptions": [1]}),
        "orders": ("MissionPropertyValue_HaulingOrders", {"haulingOrderContent": [("ptr", "res"), ("ptr", "box"), ("ptr", "other")]}),
        "res": ("HaulingOrderContent_Resource", {"resource": ref("R.food"), "minSCU": 4.0, "maxSCU": 0.0}),
        "box": ("HaulingOrderContent_EntityClass", {"entityClass": ref("E.Box"), "minAmount": 1, "maxAmount": 3}),
        "other": ("HaulingOrderContent_MissionItem", {}),
        "need1": ("ContractPrerequisite_CompletedContractTags", {"requiredCompletedContractTags": {"tags": [ref("g1")]}}),
        "need2": ("ContractPrerequisite_CompletedContractTags", {"requiredCompletedContractTags": {"tags": [ref("g2")]}}),
        "rank": ("ContractPrerequisite_Reputation", {"minStanding": ref("S.high")}),
        "bp": ("BlueprintRewards", {"chance": 0.25, "blueprintPool": ref("missing")}),
        "tag": ("ContractResult_CompletionTags", {"completionTags": [("ptr", "t3")]}),
        "t3": ("ContractResult_CompletionTag", {"tag": ref("g3"), "count": 1}),
        "info": ("ContractDisplayInfo", {"illegal": 1}),
        "class": ("ContractClass_Contract", {"additionalParams": {"canBeShared": 1}, "autoFinishSettings": {"contractDeadline": {"missionCompletionTime": 45.0}}}),
    }
    records = [("ContractGenerator", "G.Demo_Hauling", {"generators": [("ptr", "h")]}),
               ("ContractTemplate", "T.one", {"contractDisplayInfo": ("ptr", "info", "info"), "contractClass": ("ptr", "class")}),
               ("Standing", "S.low", {"minReputation": 100, "displayName": "@low"}), ("Standing", "S.high", {"minReputation": 900, "displayName": "@high"}),
               ("ResourceType", "R.food", {"displayName": "@food"}), ("EntityClassDefinition", "E.Box", {})]

    class Core(FakeCore):
        def field(self, si, o, name):
            return self.pointers["info"][1][name]

        def pointed(self, p):
            return FakeCore.pointed(self, p[:2]) if p else None

        def inst_off(self, si, inst):
            return inst

    parent, sub = textpack.read_by_id(Core(pointers, records), {"Box": {"name": "@box"}})
    assert (parent["id"], sub["id"]) == ("aa-parent", "bb-sub") and (parent["title"], sub["title"]) == ("@parent", "@sub")
    assert (parent["mode"], sub["mode"]) == ("land", "flight")          # the spawn lists, not the generator's name (Hauling), and the subcontract's own list replaces its parent's
    assert [c["mode"] for c in textpack.read_contracts(Core(pointers, records), {})] == ["land"]
    assert parent["illegal"] is True and sub["illegal"] is False and sub["share"] is True
    assert (parent["rank"], parent["rank_rep"], sub["rank"], sub["rank_rep"]) == ("@low", 100, "@high", 900)
    assert parent["needs"] == [(["g1"], False)] and sub["needs"] == [(["g1"], False), (["g2"], False)] and parent["grants"] == sub["grants"] == ["g3"]
    assert sub["pools"] == parent["pools"] == [(0.25, [])] and sub["cooldown"] == 30
    assert sub["orders"] == parent["orders"] == [("@food", 4.0, None, "SCU"), ("@box", 1, 3, "")]


def test_bytes_that_are_not_text_go_back_as_they_were():
    raw = b"a=\xff\xfe broken\r\nitems_commodities_raw_ice=Raw Ice\r\n"
    text, _ = textpack.generate(raw.decode("utf-8", "surrogateescape"), {}, [], {})
    assert text.encode("utf-8", "surrogateescape") == raw.replace(b"Raw Ice", b"Ice (Raw)")


def test_contract_edits_only_touch_title_and_description_keys():
    ini = textpack.IniText(INI)
    a = contract("c_title_a", "c_desc_a", [rep("One", "ReputationScope_Hauling", 100)])
    wrong = contract("c_title_b", "c_title_b", [rep("One", "ReputationScope_Hauling", 7)])                 # a contract that names a title as its description
    ed = textpack.contract_edits(ini, [a, wrong, contract(None, None)], textpack.DEFAULTS, {})
    assert ed["c_title_a"] == "Haul Boxes <EM4>[100 Rep]</EM4>" and ed["c_desc_a"].startswith("Move boxes.\\n\\n<EM4>Reputation Awarded</EM4>")
    assert ed["c_title_b"] == "Haul Crates <EM4>[7 Rep]</EM4>" and "c_desc_b" not in ed
    only_titles = textpack.contract_edits(ini, [a], {"contract_titles": True, "contract_desc": False}, {})
    assert list(only_titles) == ["c_title_a"]


def test_generate_applies_all_rules_from_the_vanilla_values_and_reports_counts():
    a = contract("c_title_a", "c_desc_a", [rep("One", "ReputationScope_Hauling", 100)])
    text, report = textpack.generate(INI, ITEMS, [a], textpack.DEFAULTS)
    assert "item_Name_SHLD_TEST_S02_RPEL=Civ/2/D RPEL\r\n" in text and "c_title_a=Haul Boxes <EM4>[100 Rep]</EM4>\r\n" in text
    assert "unrelated=left alone\r\n" in text and text.startswith("\ufeff")
    assert report["items"] == 2 and report["missiles"] == 2 and report["multitool"] == 1 and report["contract_titles"] == 1 and report["contract_desc"] == 1
    assert report["changed"] == 8                                                                           # 2 components, 3 missile texts (two missiles and one short name), 1 tool, 1 title, 1 description
    plain, rep2 = textpack.generate(INI, ITEMS, [a], {k: False for k in textpack.OPTIONS})
    assert plain == INI and rep2["changed"] == 0                                                            # everything off: the vanilla file, unchanged
    assert textpack.clean_options({"items": False, "x": 1}) == dict(textpack.DEFAULTS, items=False)


def test_build_reads_the_vanilla_text_from_the_archive_and_needs_the_database_only_for_enabled_rules():
    root = pathlib.Path(tempfile.mkdtemp())
    with zipfile.ZipFile(root / "Data.p4k", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Data/Localization/english/global.ini", INI.encode("utf-8"))
    off = {k: False for k in textpack.OPTIONS}
    text, report = textpack.build(str(root / "Data.p4k"), off)
    assert text == INI                                                                                      # nothing enabled: the vanilla file, byte for byte (the BOM too)
    try:
        textpack.build(str(root / "Data.p4k"), {})
        raise AssertionError("built without a database")
    except p4k.P4kError:
        pass
    empty = pathlib.Path(tempfile.mkdtemp()) / "Data.p4k"
    with zipfile.ZipFile(empty, "w") as z:
        z.writestr("x", b"x")
    try:
        textpack.build(str(empty), off)
        raise AssertionError("built without a text file")
    except p4k.P4kError:
        pass


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

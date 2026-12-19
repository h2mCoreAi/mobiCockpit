# DataCore (`Game2.dcb`) reader spike (2026-12-19)

Question: can our own code read the game's database, so ship names, item classes and contract data come from the player's own files instead of guesses or shipped data? **Answer: yes.** Research only; the spike code is `local/dcb_spike.py` (untracked, no game data in it). Nothing in `cockpit/` changed. The file was extracted from `Data.p4k` to a scratch folder for the work and deleted afterwards (extracting it takes about 3 s: `p4k.find_entries` 3.0 s, unpack 0.4 s, 357 MB).

## The format as measured (game 5.0.205.33738, DCB version 8)

Everything below was found from the data itself and then checked against the P4KX catalog.

- **Header, 120 bytes** (little endian u32): `[0]` 0, `[1]` version (8), `[2..3]` 0, then counts: structs 6,863, properties 24,095, enums 782, data mappings 6,863, records 122,846, then the value tables in this order (bool, int8, int16, int32, int64, uint8, uint16, uint32, uint64, float, double, guid, string, locale, enum, strong pointer, weak pointer, reference, enum option) and two text sizes (`tl1`, `tl2`).
- **Tables follow in order:** struct definitions (16 bytes: name offset, parent index (-1 = none), attribute count u16, first attribute index u16, node type u32); property definitions (**12 bytes**: name offset, struct index u16, data type u16, conversion u16 (0 single, otherwise an array), padding u16); enum definitions (8); data mappings (8: instance count u32, struct index u32, one per struct in struct order); record definitions (**36 bytes**: name offset, file-name offset, tag offset, struct index, GUID 16, instance index u16, struct size u16).
- **Value tables** (sizes 1, 1, 2, 4, 8, 1, 2, 4, 8, 4, 8, 16, 4, 4, 4, 8, 8, 20, 4 bytes per entry), then **two string pools**: pool A (`tl1` bytes: record file names, string and locale values) and pool B (`tl2` bytes: struct, property and enum names, record names, tags), then the **instance data** (the rest of the file, 291,400,514 bytes here).
- **GUIDs:** each 8-byte half is stored reversed.
- **Data types:** 0x01 to 0x09 integers and bool, 0x0A string, 0x0B float, 0x0C double, 0x0D locale, 0x0E guid, 0x0F enum, 0x10 class (inline struct), 0x110 strong pointer (struct, instance), 0x210 weak pointer, 0x310 reference (instance + GUID).
- **Instances:** grouped by struct in struct order; a struct's instance size is the sum of its properties' sizes, parents first, a class property being the size of its struct and any array property 8 bytes (count, first index into the value table, or the struct's instance list for class arrays).

## Proof it is right

- The sum over all structs of (count x instance size) equals the data section **to the byte** (291,400,514). A wrong size anywhere would break it.
- Record 120173 is `EntityClassDefinition.ANVL_Hornet_F7C_Mk2_AI_Super`, with the catalog's GUID, file name and tag. Its decoded `vehicleName`, `vehicleDescription`, `vehicleCareer` and `vehicleRole` keys equal the catalog's.
- All 31,468 `EntityClassDefinition` records parse in **3.9 s** (pure Python). Of the catalog's 1,049 ships, **1,040 have exactly the same name key and none differ**; the other 9 (ARGO_ATLS family, ground vehicles) keep their name in another component and were not looked for.
- It fixes what the text-file guess could not: `ANVL_C8R_Pisces` gets its own key (the Rescue one), and the true key for `RSI_Constellation_Mk5_Centaurus` is found (the guess found none).
- Item data is reachable: an item's `AttachDef` holds `Type`, `Size`, `Grade` (a shield seen has size 2, grade 4), `Manufacturer` (a reference), `Tags` and `Localization` (`Name`, `ShortName`, `Description`).

## What this does and does not give us

- Ship name keys, roles, careers and descriptions: exact, no guessing; the name then comes from the English `global.ini` (disk copy first, as now).
- Item size and grade: exact. **Not yet found:** where an item's class (Civilian, Military, Stealth, Industrial, Competition) lives; the catalog has it as `itemClass`, probably in another component or derived from tags. **Not yet tried:** contracts, blueprint reward sources, shops, reputation; their structs exist in the file (`contractTemplates`, `blueprintRewardSources` in the catalog).
- Speed and size: loading the tables takes 0.16 s; a full pass over the entities is a few seconds; a cache per game build (the keybind-defaults pattern) makes it a one-time background cost.
- Risk: the format is reverse-engineered, so a patch can change it (it is version 8 today). A version check and a clean "cannot read this build, using plain text" fallback are required. The two string pools and the 36-byte record would be the likely things to move.

## Item class (found, 2026-12-19)

**There is no item-class field in the database.** An item's class (Civilian, Military, Stealth, Industrial, Competition) is a line of its **English description text**: `item_Desc_<name>` reads `Item Type: ...\nManufacturer: ...\nSize: 2\nGrade: D\nClass: Civilian\n\n...`. Checked against the P4KX catalog's `itemClass` for 347 items: the `Class:` line of the game's own (vanilla, `Data.p4k`) text equals it in **346 of 346** that have the line (the 347th has no such line); a few values carry trailing spaces, so trim. So the catalog field is derived from the text, not read from data.

- **Where to get it:** the item's `AttachDef.Localization.Description` key (database, exact) -> the English text -> the `Class:` line. The same line carries `Item Type`, `Size` and `Grade`; `Size` and `Grade` are also in the database (`AttachDef.Size`, `AttachDef.Grade`, grade letter = A for 1, B for 2...). Some items say `Grade: Bespoke` (ship-specific power plants), which the number does not give; take the text.
- **Which text:** the vanilla copy inside `Data.p4k`, not the file on disk, when the player's file is StarStrings' (its names are rewritten as `Civ/2/D RPEL`; its descriptions were not looked at).
- **Consequence for the own-text-pack plan:** the `Civ/2/D RPEL`-style names can be made from the player's own text and database, with no stored class table: prefix from the description's `Class:`, size and grade from the same lines. Items without a `Class:` line (most non-ship-component items) get no prefix.
- Contracts and rewards are still to locate.

## Contract data (found, 2026-12-19)

Contracts are `ContractGenerator` records (131). Each has `generators`, a list of handlers (`ContractGeneratorHandler_Career` 270, `_List` 60, tutorial, PvP bounty, ...); each handler has `contracts`, a list of `CareerContract` / `Contract` (about 3,400 in all). Read with `dcb.DataCore.read` and `follow`, nothing new needed in the reader.

- **Text:** the contract's `paramOverrides.stringParamOverrides` hold `Title` and `Description` text keys (`@Shubin_..._Title_001`); the handler's `contractParams.stringParamOverrides` hold `Contractor` (`@shubin_from`). So a contract's title key is exact.
- **Results:** `contractResults` is an inline class whose own `contractResults` list holds the result objects. Seen: `ContractResult_LegacyReputation` (3,467), `ContractResult_CalculatedReward` (2,436 + 288), `BlueprintRewards` (1,105), `ContractResult_Item`, `_CompletionTags`, `_BadgeAward`, `_JournalEntry`, `_ScenarioProgress`, `_ItemsWeighting`, `_Reward` (8), `_CalculatedReputation` (4).
- **Reputation amounts (what StarStrings prints):** `ContractResult_LegacyReputation.contractResultReputationAmounts` = faction (`FactionReputation.*`), scope (`SReputationScopeParams.*`) and `reward`, a reference (by GUID, resolved through the record table) to an `SReputationRewardAmount` record whose `reputationAmount` is the number (e.g. `GuildRepReward_Easy` = 100). One contract can pay several (guild and faction).
- **Blueprint reward (the `[BP]` flag):** a `BlueprintRewards` result with `chance` (1.0 = always) and `blueprintPool` -> `BlueprintPoolRecord` (`blueprintPoolDisplayName`, `blueprintRewards` = weighted `BlueprintReward` -> `CraftingBlueprintRecord`). So "this contract can reward a blueprint" and which ones are exact.
- **Money:** `ContractResult_CalculatedReward` carries no amount in the contract (only `missionResults`); the amount is computed at run time, so it is probably in the template or a difficulty profile (`ContractDifficultyProfile`, 7 records). **Not traced yet.** Only 8 fixed `ContractResult_Reward` exist.
- **Join to the 612 `ContractTemplate` records:** each contract's `template` is a reference (GUID); not needed for the rep and blueprint facts.
- **Reading cost:** a full pass over the generators was a few seconds; reference lookups need a GUID -> record index built once (122,846 records, fast).
- **Consequence:** the contract edits StarStrings makes (rep amounts and the `[BP]` flag in contract titles) can be generated from the player's own database and text, with no shipped table.

## Recommended next steps

1. Turn the spike into `cockpit/dcb.py` with a per-build cache (small extracted tables only, never shipped; game text and data stay on the player's PC) and tests on a synthetic file.
2. First use: exact ship names in the Hangar (replace the lookup guess), plus ship role, career and crew facts.
3. Then the text-pack work (`docs/STARSTRINGS_OWN_PLAN.md`): find the item class field, read contracts and rewards.

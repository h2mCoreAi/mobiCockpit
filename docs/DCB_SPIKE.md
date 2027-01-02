# DataCore (`Game2.dcb`) reader spike (2026-12-19)

> **History:** the reader is built (`cockpit/dcb.py`) and feeds ship names, item facts, mining, contract info and the text pack; "nothing in `cockpit/` changed" below is out of date. The format notes still hold.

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
- **Which text:** the vanilla copy inside `Data.p4k`, not the file on disk, because a text pack on disk rewrites names (`Civ/2/D RPEL`).
- **Consequence for the own-text-pack plan:** the `Civ/2/D RPEL`-style names can be made from the player's own text and database, with no stored class table: prefix from the description's `Class:`, size and grade from the same lines. Items without a `Class:` line (most non-ship-component items) get no prefix.
- Contracts and rewards are still to locate.

## Contract data (found, 2026-12-19)

Contracts are `ContractGenerator` records (131). Each has `generators`, a list of handlers (`ContractGeneratorHandler_Career` 270, `_List` 60, tutorial, PvP bounty, ...); each handler has `contracts`, a list of `CareerContract` / `Contract` (about 3,400 in all). Read with `dcb.DataCore.read` and `follow`, nothing new needed in the reader.

- **Text:** the contract's `paramOverrides.stringParamOverrides` hold `Title` and `Description` text keys (`@Shubin_..._Title_001`); the handler's `contractParams.stringParamOverrides` hold `Contractor` (`@shubin_from`). So a contract's title key is exact.
- **Results:** `contractResults` is an inline class whose own `contractResults` list holds the result objects. Seen: `ContractResult_LegacyReputation` (3,467), `ContractResult_CalculatedReward` (2,436 + 288), `BlueprintRewards` (1,105), `ContractResult_Item`, `_CompletionTags`, `_BadgeAward`, `_JournalEntry`, `_ScenarioProgress`, `_ItemsWeighting`, `_Reward` (8), `_CalculatedReputation` (4).
- **Reputation amounts (what the titles and descriptions print):** `ContractResult_LegacyReputation.contractResultReputationAmounts` = faction (`FactionReputation.*`), scope (`SReputationScopeParams.*`) and `reward`, a reference (by GUID, resolved through the record table) to an `SReputationRewardAmount` record whose `reputationAmount` is the number (e.g. `GuildRepReward_Easy` = 100). One contract can pay several (guild and faction).
- **Blueprint reward (the `[BP]` flag):** a `BlueprintRewards` result with `chance` (1.0 = always) and `blueprintPool` -> `BlueprintPoolRecord` (`blueprintPoolDisplayName`, `blueprintRewards` = weighted `BlueprintReward` -> `CraftingBlueprintRecord`). So "this contract can reward a blueprint" and which ones are exact.
- **Money:** `ContractResult_CalculatedReward` carries no amount in the contract (only `missionResults`); the amount is computed at run time, so it is probably in the template or a difficulty profile (`ContractDifficultyProfile`, 7 records). **Not traced yet.** Only 8 fixed `ContractResult_Reward` exist.
- **Join to the 612 `ContractTemplate` records:** each contract's `template` is a reference (GUID); not needed for the rep and blueprint facts.
- **Reading cost:** a full pass over the generators was a few seconds; reference lookups need a GUID -> record index built once (122,846 records, fast).
- **Consequence:** the contract edits (rep amounts and the `[BP]` flag in contract titles) can be generated from the player's own database and text, with no shipped table.

## Follow-up research (2026-12-19; three read-only subagents, each report checked by the Director)

Everything below was measured on a modified `global.ini` on the owner's PC against the vanilla copy in `Data.p4k` and against `Game2.dcb`. No game text is stored in the repo.

**Contract money (not in the database).** `ContractResult_CalculatedReward` has no amount and nothing in the database feeds it (the difficulty profiles hold only 4 weights; `partialRewardPayout` is percent thresholds). Only 8 fixed `ContractResult_Reward` exist (matching the catalog's 8 `fixedRewards`); the catalog also has no calculated amount. The payout is most likely decided by the game server, so the app should never show a calculated payout. `hasCalculatedRewardOnSuccess` matched the database 2,946 of 2,949.

**What the modified file changes** (2,551 of 94,907 values; same keys): 460 item names, 941 contract titles, 1,083 contract descriptions, 1 ship (`[CS10] Vanduul Cleaver`), the rest mining and similar. **It changes no `item_Desc_` string.**

**Item names, rule (verified against the database).**
- Armor and components (335): `{Abbr}/{AttachDef.Size}/{letter of AttachDef.Grade} {vanilla name}`; Abbr from the vanilla description's `Class:` line (Civilian=Civ, Military=Mil, Industrial=Ind, Competition=Cmp, **Stealth=Sth**). **335 of 335 exact** using the database's Size and Grade. The description text's own `Size:`/`Grade:` lines are wrong for 8 items; the database is right, so Size and Grade must come from `AttachDef`, only the class from the text. Description keys are spelled inconsistently (`item_Desc_` with or without `_SCItem`), so match through `AttachDef.Localization.Description` and not by name.
- Missiles and torpedoes (120 = 60 names + 60 `_short`): `[{CS|IR|EM}{AttachDef.Size}] {name}`; size matched 60 of 60; signature from the missile component `SCItemMissileParams.targetingParams.trackingSignalType` (CrossSection, Infrared, Electromagnetic), 78 of 79 (the one difference, the Thunderbolt, follows the database, not the key). The name itself is edited (roman numerals dropped, `-G` tightened, long names abbreviated): exact rules not checked.
- 5 multitool attachments are reduced to one word (`Cutter`, `Healing`, `Mining`, `Salvage`, `Tractorbeam`). No Bespoke grades among the changed names.

**Contract count.** 3,380 distinct contracts (not 3,400 by walking only `contracts`): handlers `contracts` (Career 2,522, List 409), `legacyContracts` (419), `serviceBeaconContracts` (5), `PVPBountyContract` (4), plus 19 stray `Contract` instances outside any handler.

**Contract titles: `<vanilla title> <EM4>[<amounts> Rep] [BP][*]</EM4>`** (941 changed keys; 877 found in the database; 859 carry a rep marker).
- Amounts: per contract, take its `ContractResult_LegacyReputation` results, drop scopes `ReputationScope_Guild` and `ReputationScope_Affinity`, group by faction and take the sum of positive amounts (all amounts if a faction has no positive one; a contract with nothing left falls back to its Affinity amounts, only when no contract under the key has a primary result); then the union over every contract sharing the title key, sorted ascending, joined with `/`. **856 of 859 reproduce.**
- `[BP]` when the contract has a `BlueprintRewards` result; one title key covers difficulty variants, so `[BP]` = all variants have one, `[BP]*` = only some. 873 of 877 match; 4 exceptions unexplained (2 `notForRelease` cases, 2 Covalex titles).

**Contract descriptions** (vanilla text kept as a prefix, blocks appended; about 110 also have part of the vanilla text rewritten, not studied):
- `Reputation Awarded` (or `(by difficulty)`) then `<EM4>Faction:</EM4> N` lines: **890 of 893** (label = faction display text plus the scope's display text, with a few exceptions; Affinity scope gives `<faction> Affinity`; thousands commas; same positive-sum rule).
- `Cooldown`: **458 of 473**; minutes, from the contract's `PersonalCooldownTime` int override, else the handler's, else `defaultAvailability.personalCooldownTime`; formats `Nmins`, `Nhr`, `Nhrs`, `1hr 30mins`.
- `Potential Blueprints`: appears exactly when a contract under the key has a `BlueprintRewards` result (384 of 384). Names: pool -> `BlueprintReward` -> `CraftingBlueprintRecord` -> `blueprint` -> `processSpecificData` -> `entityClass` -> item `AttachDef.Localization.Name` text, plus a fixed suffix by item type (Fuel Nozzle, Powerplant, Shield, Cooler, Quantum Drive, Radar, Mining Laser, Salvage Mod; weapons and armor none; a table we would author). Single-pool 295 of 299 as sets; `Multiple Blueprint Pools` / `Pool N` 42 of 60 exact, the rest differ by a duplicate; the pool numbering order is not determined.
- `Debug Name(s)`: equals the contract debug names, 1,005 of 1,020. `Ships to Expect` and `Variant N`: not checked.

**Not reproducible from the database yet:** 64 title keys not found on any generator contract (50 only in `MissionStringVariant` inside `MissionItem`/`MissionOrganization`, a dozen in `MissionBrokerEntry` and similar), the Vaughn and Redwind intro cases, the `[BP]*` exceptions, the description rewrites, and that file's own occasional omissions of variants.

**Reader gap found:** `ContractResultBase.missionResults` is a fixed-size array (conversion type 3, 5 entries over `EMissionResult`: Completed, InProgress, Failed, Abandoned, Withdrawn). `dcb.py` sizes it (8 bytes, the sums still balance) but reads it as a counted array, so its values are wrong (it would tell which outcome a reward applies to). Unused so far; fix before relying on any enum or fixed array.

## Recommended next steps

1. Turn the spike into `cockpit/dcb.py` with a per-build cache (small extracted tables only, never shipped; game text and data stay on the player's PC) and tests on a synthetic file.
2. First use: exact ship names in the Hangar (replace the lookup guess), plus ship role, career and crew facts.
3. Then the text-pack work (`docs/TEXTPACK_PLAN.md`): find the item class field, read contracts and rewards.

## Land or Flight (2026-12-19)

The database has no field for whether a contract is flown or done on foot. `textpack.contract_mode(generator, template)` guesses it from the names of the contract's generator record (`HeadHunters_Mercenary_FPS`, `Shubin_ResourceGathering_ShipMining`) and its template (`EliminateAll`, `ShipRefueling`, `HaulCargo_*`, `Bounty`): the template decides, the generator breaks a tie, and anything else stays untagged (courier boxes, career boards, tutorials, generic gathering). Over the 3,380 generator contracts: 1,853 flight, 643 land, 884 untagged; per title key 450 Flight, 313 Land, 3 mixed, 345 none. Checked in play only where a player reported one: on 2027-01-01 the owner flew a `DefendDestructibleEntities` contract that was tagged Land. That template, `AttackDestructibleEntities_*Supplies`, `DestroyItems_Starchitect_Gastanks_Killship` and career board orders with `_RG_SMine_` or `_SSalvage_` in the debug name are Flight since then (the game's own texts ask for pilots and combat-rated ships). UEX's API has no such field (its `/contracts` lists mission givers); SCMDB shows mission types and a ship count but no land/flight filter.

### The spawn lists are better evidence (2027-01-01; built for the tag: `spawn_kinds`, `mode_from_spawns`)

A contract's properties (template, then handler, then contract; `_overrides`) hold `MissionPropertyValue_ShipSpawnDescriptions` and `MissionPropertyValue_NPCSpawnDescriptions`. Each has `spawnDescriptions`: groups with a `Name` ("Wave 1"), `ships[].options[].concurrentAmount` or NPC `options[]`. An empty list means nothing.

- **Ships or people on foot:** compared with the Star Citizen Wiki's `combat.spawns[].spawn_kind` by contract id: the same in 118 of 118 sampled contracts, and its `has_combat` fits in all 1,481 contracts both have. The Wiki probably reads the same file, so this checks our reading, not the game.
- **Against `contract_mode` (3,380 contracts):** 1,214 have a list. 869 Flight and 202 Land agree. 102 without a tag have ships only (patrols, defend and escort: Flight) and 4 people only (Land). 24 `ShipHeist` tagged Flight also have people aboard. 10 tagged Land have ships (Eckhart `Locate-Eliminate` 7: stays Land, the text sends you to a monitor, "boots on the ground"; `RecoverEncryptedData` 2 and `HijackedShip_890J` 1: Flight/Land). Result: 2,036 flight, 727 land, 30 both, 587 none. The other 2,166 have no list, so the names stay the only hint there.
- **Counts:** only 26 of 70 equal the Wiki's. Lists also hold ships that are not enemies (`AttackedShip`, `Allied`, `CargoShip`, `RecipientShip`, `EscortShip`), and the rest of the difference is not explained. Do not show a count before it is.
- **Ship models** come from tags; the Wiki gives a median of 10 names for a group (up to 121).

## More rule sources (2026-12-22; counts from the owner's game files, none checked in play)

- **Illegal goods:** `Jurisdiction.prohibitedResources` and `controlledSubstanceClasses[].resources` -> `ResourceType.displayName` (the text key); 8 controlled, 9 prohibited.
- **Scan signature:** `MineableRock_{Surface,Asteroid}{Rarity}_{Ore}` entities: `SSCSignatureSystemParams.radarProperties.baseSignatureParams.signatures[4]`, ore from `MineableParams.composition.depositName`. Hand-mined rocks all read 3000, vehicle-mined 4000.
- **Ace pilot chance:** the mission property `AllEncounters_AcePilotChance_BP` (template `contractProperties`, then handler and contract `propertyOverrides`).
- **Ships to expect (not built):** `ShipSpawnDescriptions` tags matched against PU AI ship tags; the match rule is inferred and gives a median of 23 names.
- **Hauling titles (not built):** no vanilla hauling title has a location token; descriptions use `~mission(Location|...)` and `~mission(Destination|...)`. Whether a token added to a title is filled in needs a check in game.

## One contract by its id (2027-01-01, game 5.0.205.51942)

`textpack.read_by_id` reads every contract and subcontract with an id (5,641): `BlueprintRewards.chance` and its pool, `MissionPropertyValue_HaulingOrders`, `ContractResult_CompletionTags` against `requiredCompletedContractTags` (the chain: many to many, by tag), `CareerContract.minStanding`, `ContractDisplayInfo.illegal`, `canBeShared`. A subcontract takes its results and template from its parent.

- **Time limit, not shown:** `contractDeadline.missionCompletionTime` is 300 for 261 hauling and gathering templates and 7200 for satellite jobs, 1800 for an outpost raid. They cannot share one sensible unit, so what it means is unknown.
- **Not in the file:** the payout (`ContractResult_CalculatedReward` has no amount) and fixed from and to places of hauling.
- **Count of a chain, shown only as "several runs":** `requiredCountValue` is 1 for most, else 5 to 1200; the large ones look like points, not completions. Each prerequisite is one group and all groups are asked for (read from the structure, not seen in play).
- An order often has a least amount and no most (218 of 830): shown as "at least".
- Nearly every blueprint pool has chance 1.0; seven contracts have less.

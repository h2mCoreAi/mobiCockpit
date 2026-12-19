# Our own text pack instead of StarStrings: findings and options (2026-12-19)

**BUILT 2026-12-19 (owner: own generator, in phases):** `cockpit/textpack.py`, `cockpit/textapply.py`, Settings > Text pack, rule 13a; results and checks in `docs/DCB_SPIKE.md` and `docs/PROGRESS.md`. The text below is the research that led to it. Today mobiCockpit downloads MrKraken's StarStrings and installs its `global.ini` (rule 13, `docs/STARSTRINGS_PLAN.md`). The owner asked what building our own, inside mobiCockpit and going further, would take. No StarStrings text is copied here (rule 9).

## What StarStrings is (README, release workflow and repo tree, read 2026-12-19)

- Repo `MrKraken/StarStrings`, 95 commits. **No licence file.** The README grants no right to copy, derive or redistribute and says content not authored by the host is its owners' property. So its data and rules cannot be reused, forked or ported; only the idea (a changed `global.ini`) is free.
- It is find-and-replace rules over extracted game data, kept as `.ini` rule files (components, contracts, mining, ordnance). A GitHub Action zips the result on every push and republishes `latest` (LIVE) and `latest-ptu`. Updates lag patches; the README says PTU builds show blank contracts and missing text because new strings are not covered.
- Install: `Data/Localization/english/global.ini` in the game folder plus `g_language = english` in `user.cfg`.
- Its README says it is not endorsed by CIG, cites CIG's 2023 Community Localization post, and says CIG can ask it to stop.

## What it changes on this PC (measured against the vanilla text inside `Data.p4k`)

2,551 of 94,907 values (2.7 %) differ; no keys are added or removed. Roughly: 460 item names (a class, size and grade prefix, for example `Civ/2/D` before a component's name), about 2,000 contract titles and descriptions (reputation amounts and a blueprint `[BP]` flag in the title, plus descriptions and cooldowns), and one ship name. It does not rename ships in general.

## Why our own generator is attractive

- **Rules, not text:** ship a small rule set; build the pack on the player's PC from their OWN vanilla `global.ini` (read from `Data.p4k`) plus their own game data. No CIG text and no one else's text is distributed, which also answers the licence question for the output.
- **Never behind a patch:** the pack is regenerated from the player's current files, so every key exists and new strings stay vanilla instead of blank. The updater, its network use and rule 14-style hosts for it (rule 13's GitHub downloads) could go.
- **Per-player choices:** each change a tick box (rep amounts, `[BP]`, item prefixes, ship names with role, and so on).
- **Fits rule 2:** the one narrow game-file write already approved (`global.ini`, backup kept, refused while the game runs).

## What it needs

1. **Vanilla text:** read from `Data.p4k` (`cockpit/p4k.py`, about 3 s), never from the on-disk file, which may already be modified. Easy.
2. **Game data for the rules:** an item's class (Civilian, Military, Stealth, Industrial, Competition) and grade, contract rewards, reputation and blueprint sources live in the game's database (`Game2.dcb`), which we do not read. The P4KX catalog proves the data exists (`items.itemClass`, 5,633 contract rows, blueprint reward sources, shops) but it is CIG data and cannot ship. A player-side DataCore reader is the one large piece of work, and it is the same piece the map and ship-name research wanted. An item's type, maker and size are in the text key itself (for example `SHLD_SECO_S02_...`), so a first version without the database can already do those.
3. **Open fact:** where an item's grade (the letter) comes from is not yet located in the catalog.

## Options

| | What | Cost | Risk |
|---|---|---|---|
| A | Own generator, rules applied to the player's vanilla text; DataCore reader for class, grade and contracts | large (reader) then moderate (rules, tick boxes) | format changes after patches; mitigated by cache plus fallback to vanilla text |
| B | Keep StarStrings and add our own layer on top of its file (for example ship roles) | small | stays tied to its lag, licence and a second author's edits to the same keys |
| C | Fork or redistribute StarStrings' rules or data | none | not possible: no licence |
| D | Generate offline from the P4KX catalog and ship the `.ini` | moderate | ships CIG and P4KX-flagged game text; rejected |

Recommendation: **A, in phases.** Phase 1 (no database): rules from the key alone (item type, maker and size), ship names with role (from the ship-name cache's text), tick boxes, backup and restore, refuse while the game runs; run beside StarStrings off by default. Phase 2: the DataCore reader, then class, grade and contract rules. Phase 3: retire the StarStrings download if the owner agrees. Candidate extras beyond StarStrings, all from data seen in the catalog and none verified in-game: ship roles, crew and cargo SCU on ship names; commodity short names; reward and standing on contract titles; shop and location names.

## Open decisions for the owner

1. A (own generator, phased), B (layer only) or something else.
2. Keep the StarStrings updater as a fallback or retire it.
3. CIG stance. CIG's community localisation post (2023) describes a loose `global.ini` plus `g_language` as supported but experimental; no current policy was found, and the SDK licence's "do not change game files" tension is already an open item (`docs/PROGRESS.md`). Only the owner can decide the risk.
4. Which extras first.

## Not verified

CIG's current policy; where grade comes from; how much of the 2,000 contract edits the catalog's contract rows can reproduce; the effort of a DataCore reader (P4KX and other community tools read it, but nothing here does).

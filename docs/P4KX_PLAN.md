# P4KX catalog: findings and plan (2026-12-19)

Research only; nothing is built from this yet. The catalog itself is CIG data and stays in `local/` (ignored by git, refused by the pre-commit hook and by `tools/build.ps1` / `tools/release.ps1`, `docs/DECISIONS.md` 2026-12-19). This file holds structure and class names only, no game text (P4KX flags game texts as not to be passed to third parties).

## The tool

P4KX (https://github.com/p4kx-org/p4kx, Apache-2.0 or MIT, unofficial, no game data shipped) opens, lists, compares and extracts `Data.p4k` and can export a game-data "catalog": `p4kx catalog <archive> --out <file>.markers.json`. Docs: its README, `docs/catalog.md` and the v0.4.2 release notes (only the first part of `catalog.md` was read; the CLI JSON page did not load). A full unfiltered export needs under 40 GB of memory, `.gz` output is refused, `.zst` is allowed, and a `--filter` makes a section partial (its syntax was not verified).

## The owner's file (`local/p4kx-catalog.markers.json`, 11.6 GB, no filter)

- Format `p4kx-catalog-markers` v1, `schemaVersion` 3, P4KX 0.5.4, channel LIVE, build `5.0.205.33738` (the same build the app targets), `encryptedEntriesUnread` 0, every section `complete`.
- Values are wrapped: `{"state": "present", "value": ..., "containsEncryptedSource": false}`. Unwrap with `value` when `state` is `present`.
- Layout under `catalog`: `ships`, `items`, `paints`, `shipStoreSlugs`, `shops`, `loadouts` (arrays) and `definitions`, `declarations`, `configurations`, `projections`, `placements`, `texts` (objects of sub-sections, each `{availability, rows}`). About 10.5 GB is animation, interaction, UI-style, loot and canvas data the app does not need (the largest: `configurations.interactions` 2.5 GB, `projections.weaponPlayerAnimationCandidates` 1.5 GB).
- Useful and small: `ships` (1,049 records, 8.6 MB), `shipStoreSlugs` (225), `projections.shipBaseFacts` (1.7 MB), `items` (24,606, 85 MB), `paints` (1,110), `texts.gameTexts` and `texts.publicNames` (about 77 MB, 25,397 English keys resolve), `projections.contracts` and `missionTitles` (72 MB), `shops`.
- Ship record fields: `className`, `name`, `description`, `role`, `career`, `crewSize`, `vehicleManufacturer`, `size`, `mass`, `hullHealth`, `playability` (`player`, `ai`, `mission`), `variantOf`, `insurance`. `name` and `role` are text keys (`name:32:@vehicle_Name...`) that resolve through `texts`.
- Item record fields: `className`, `itemClass`, `playability`, `variantOf`, `defaultMountEditability`.

## Checked against what the app sees

- **Ship class:** all 10 classes in the owner's `hangar.json` equal a catalog `className` exactly (telemetry 3.2.2 is the join key). Names and roles resolve for all of them.
- **Item class:** the class field of Game.log's `AttachmentReceived` line (group 2 of `_ATTACH`) matched the catalog 24 of 24 (the first group is the item name with the numeric id on the end). Counts only; no log content kept.
- **Maker prefixes (a real gap):** the catalog's player ships use `XIAN` (Aopoa Nox, Khartu-al), `XNAA` (Aopoa San'tok.yai) and `GLSN` (Grey's Shiv, Basher). `cockpit/makers.py` has `XNAA` (labelled "Xi'an") and `AOPOA`, but no ship starts with `AOPOA_`, so that entry never matches, and `XIAN` and `GLSN` ships get the default colours. Not changed: the colours are the owner's call.
- 825 of 1,049 ships have no store slug (mostly AI variants such as `*_AI_*`, `*_PU_AI_*`); `playability` separates them.

## Rules that shape any use

Rule 2 and H1 (files on disk only), the no-CIG-data-in-the-package rule, rule 9 (no third-party code copied; using the tool's output is fine), and P4KX's own text restriction. So: nothing from the catalog is committed or packaged, and the app cannot run P4KX itself (40 GB, minutes).

## Options for using it

1. **Reference only (no code):** use the catalog to check our own tables (maker prefixes, class names). Zero risk. Do this now.
2. **Player-side cache built by the app:** read `Data.p4k` (our `cockpit/p4k.py`) for `global.ini` (display text) plus a small DataCore reader for ship and item records, cache in `%APPDATA%\mobiCockpit`. Matches the keybind-defaults pattern and refreshes itself each patch. Costs a `.dcb` reader (the missing piece also named in the map research); the catalog is the ground truth to test it against.
3. **Optional import:** the player runs a filtered `p4kx catalog` and points Settings at the file. Cheap to build, but needs the player to install another tool and the filter syntax is unverified.

Recommendation: option 1 now, option 2 as the real feature, option 3 only if option 2 proves too heavy.

## Candidate features (all behind the cache in option 2)

Hangar and Server card show the ship's real name, role and crew size; HUD and page colours from a maker table checked against the catalog; Loadout and Activity show item names; Missions show contract titles. None built.

## Re-running the scan

`local/scan_catalog.js` (untracked) streams the file and writes section sizes and counts: `node local/scan_catalog.js local/p4kx-catalog.markers.json 4 local/catalog_structure.json` takes under two minutes and never loads the file whole.

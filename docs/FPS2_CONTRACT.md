# Competitive FPS additions, round two: the contract (2026-12-23)

> **History:** what was agreed when this was built (2026-12-23). The code and `docs/ARCHITECTURE.md` win where they differ.

Owner: "imagine you are a competitive star citizen player and you specialize in FPS combat ... determine features that would enhance your gameplay then add them". Builds on `docs/FPS_CONTRACT.md`. UI: `docs/UI_STANDARD.md`; clean, nothing cluttered, at a glance.

## 1. My loadout (lane A data, lane B alert, lane C page)

- `POST /api/fps` `{"save": "loadout"}` stores the current kit as the standard; `{"clear": "loadout"}` forgets it. Any allowed client, same-origin (like the injuries clear). Saved in the app's data folder (`loadout.json`), never in the repo. Saving with no known kit does nothing.
- Stored and published: `game.fps.standard = {"weapons": [{"cls", "name", "mags": int}], "medpens": int, "oxypens": int, "grenades": int, "t": epoch}` (absent when none saved).
- `game.fps.missing = [{"what": "Med pens" | "Grenades" | "Oxy pens" | "<weapon name>" | "<weapon name> magazines", "have": int, "want": int}]`: absent with no standard or no known kit; `[]` when complete. A missing weapon is have 0 want 1. Extra items are never listed.
- `kitcheck` alert: with a standard, `missing` replaces the old thresholds (`medpens`/`mags` params still apply without one). It fires (15 s) on leaving armistice, and also when a fresh spawn loadout arrives after a regeneration (`game.fps.spawn_seq`, int, rises with each respawn) and something is missing. word `CHECK YOUR KIT`, text `MISSING: 3 Med pens, P4-AR magazines x2` (at most three items then `+N`), `stats` rows `[what, "have/want", true]`.
- `kit` card: missing items as rows at the top (highlighted); value `READY` when a standard exists and nothing is missing.
- Page: in the Combat kit dialog, buttons **Save as my loadout** and **Forget** (shown when saved) with one line saying what is saved.

## 2. Death recap (lane B engine; lane C only lists the id)

Alert `recap`, group suit, title `Death recap`, on, hud false, overlay false, sound none. The engine keeps the last 20 s of health. On death (event dead, or health gone/0 while it was being followed) or downed it freezes: seconds from the first hit of the final run (a run ends after 5 s without loss) to death, number of hits, biggest hit %, health at the start of the run, place (`place_name`), time alive since the last spawn, deaths this session. Level 1 for 60 s, ending 60 s after the respawn at the latest 3 minutes after death. word `DEATH RECAP`, value `2.3 s`, sub the place, text `DOWN IN 2.3 s - 4 hits`, `stats` rows. No recap when health simply stops because of a disconnect, menu or boarding.

## 3. Overdose warning (lane B; lane C lists the id)

Alert `drugs`, group suit, title `Drug level`, on, hud, sound chirp. Telemetry 6.1.10 (0-3; absent = 0): 1 at level 2 (`DRUG LEVEL HIGH - next pen may overdose`), 2 at level 3 (`OVERDOSE`). No parameters.

## 4. Combat HUD line (lane B HUD; lane C one checkbox)

HUD setting `combat_line` (default true). On foot (context "foot"), when the telemetry or log says **not** in an armistice zone, the in-game HUD strip shows instead of food, water and temperature: health, oxygen only if under 100 %, heart rate, med pens, grenades, spare magazines of the primary weapon, drug level only if above 0. Same strip size and style as now; counts only when the kit is known (else `--`); a count of 0 is red, 1 amber. In an armistice zone, unknown zone, or with the setting off: unchanged. Tray item and HUD dialog: "Combat line outside armistice zones".

## Ids, appended to `alerts.REGISTRY` after `combat`

`recap`, `drugs`. Page: add to the id lists (`recap` is blue/info; `drugs` amber/red).

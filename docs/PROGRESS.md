# Progress

Live status and open work, kept short on purpose: every session reads it whole (a test caps it at 16,000 characters). Rules and how to work: `AGENTS.md`. Why things are as they are: `docs/DECISIONS.md`. Everything older: `docs/PROGRESS_ARCHIVE.md` (search it, do not read it whole).
Update this file in the same commit as any change (Handover protocol, `AGENTS.md` section 3).

## Next action (the next session starts here; rewrite this after every commit)

**State (2026-12-22):** `v0.6.12` is released (the owner's word: "commit , push, publish"), nothing half-done. The next release would be 0.6.13, on the owner's word only (H4).

Steps:
1. If the owner's message names a task, do that.
2. If it is only "start" or "continue": ask what they saw in game with 0.6.12 (FPS warnings, combat HUD line, loadout, death recap, location box, then the older ones: alerts, overlays, HUD lines, HUD Manager, altitude warning, Connection card), then offer the open work below. Nothing is mandatory.
3. Likely next: read the check log beside `Game.log` after a session (`tools/dev.py log`), fixes from the in-game test; the Graphics, Audio and Controls lists for the Options tab (`cockpit/optionlist.py`).

Acceptance for any task: `tools/dev.py test` passes; what is visible was seen in the browser against the mock; README, `tools/START-HERE.txt` and the in-app Help change together when a tab changes; this file is rewritten.

- **Ship combat additions (2026-12-23, owner; docs/SHIPCOMBAT_CONTRACT.md):** unreleased. Tests and mock only. Real logs showed NPC and player kills; how your own loss is logged is not seen yet. Watch: whether NAV mode reports weapons power off (ship check would then nag).

- **Industry tools (2026-12-23, owner; docs/INDUSTRY_CONTRACT.md):** unreleased. Tests and mock only. Not confirmed in game: haul fail/cancel lines, relog behaviour, commodity price fields (last seen in Sept logs), mining odds against scanning. Mining cold read peaks near 0.8 GB, once per game build.

- **Mining sub-tab (2026-12-23, owner: "nobody would refer to it as prospect"):** was Prospect (ids unchanged). Kind follows the seat (`indContext`); ground vehicles by class list. Not checked in a ground vehicle. A seat with no vehicle block also counts as ground vehicle.

- **HUD Manager filters (2026-12-23, owner):** categories, "Switched on", search; non-alert HUD pieces as cards (`HM_PARTS`); test keeps every alert categorised.

- **Touch audit (2026-12-23, owner: tablet is the main input):** coarse-pointer sizes, header wraps, hold-for-tooltip (`#tip`), Options crash (`os-cats`). Open: HUD/overlay/pop-out/update/launch settings are loopback-only, so greyed out on the tablet (asked the owner). Not tried on the real tablet.

- **HUD settings from a tablet (2026-12-23, owner: "allow"):** `/api/hud` open to LAN clients except `HUD_PC_ONLY`.

- **Altitude steadying (2026-12-23, owner: "Steady it"):** radar jumped 200/1580 m several times a second (check log 00:47); `altitude.Steady`, 3 s step-down. Not checked in game.

## Released in v0.6.12 (2026-12-22): what was and was not verified

Tests and the mock for all of it; the location box, the restricted area fix, the FPS warnings, combat HUD line, loadout, recap and drug warning are not confirmed in a fight or by the owner on screen.

- **FPS combat research (2026-12-22, owner):** ranked proposals in `docs/FPS_AUDIT.md`; nothing built, waiting for the owner's pick.

- **FPS additions, all seven (2026-12-22, owner "Build all seven"):** `docs/FPS_CONTRACT.md`; `gamelog.py` (injuries, kit, area, crime), new `fpsitems.py` (item facts from `Data.p4k`), seven alerts, On foot visor. Reviewed; checked in mock and tests; the data lane ran it against the real log and game files. **Not verified:** in game. To test there: whether a used med pen or grenade, a reload, a new injury and leaving a restricted area are logged; whether armour values match; new alert sounds play from the page (PC window clicked once).

- **HUD location box (2026-12-22, owner):** fixed-width window right of the strip (`render_place`, setting `place`). Checked by rendering and tests; not seen on screen.

- **Restricted area stuck (2026-12-23, owner, Lorville):** "Restricted Area ... relocated" notices mean you are now outside; only "Restricted Area - ..." entries set the state. Found in the owner's log; not yet seen fixed in game.

- **Competitive FPS additions (2026-12-23, owner; docs/FPS2_CONTRACT.md):** combat HUD line, saved loadout, death recap, drug warning. Tests and mock only; none seen in game.

- **Check log (2026-12-23, owner: verify without asking them):** `logs/checks.log` (cockpit/checklog.py, listed in docs/ARCHITECTURE.md). Spare magazine counts read the kit's `spare` field (fixed after the first launch). After a session, read it beside Game.log to verify kit counts, spare mags, combat line, recap, drug level.

- **Check log in the test run (2026-12-23, owner):** a full `tools/dev.py test` (or `dev.py log`) reports the last 24 h of checks.log: alerts raised, unknown counts, a death without recap, drug level without warning, flapping. Information only. CLAUDE.md step 8 says so (owner approved).

## Released in v0.6.11 (2026-12-22): what was and was not verified

- **Owner's in-game test (2026-12-22):** tablet taps tick on the PC; RRR reminder is now alert `rrr` (19 alerts) with HUD line and overlay; blinks, and the app's HUD loop plays its sound; missing hydrogen reads unknown (0 only after a reading of 5 % or less); the owner saw 83 % in game later, matching the ship. The game sent no hydrogen at all for a full Cutlass Red in both visits in the log. **Not verified:** the sounds by ear, a real tablet, the next in-game fuel reading (check `3.2.8.3.2` in `/api/state` while seated).

- **Silence alarm (2026-12-22, owner, for outpost landings):** quiets whatever is critical now, PULL UP and missile included, on PC and tablet (`POST /api/silence`). Checked in mock and tests; not in game.

## Released in v0.6.10 (2026-12-22): what was and was not verified

- **Every idea in `docs/UI_AUDIT.md` built (2026-12-22, owner):** one engine `cockpit/alerts.py` (18 alerts), overlay windows and HUD lines for each, tap-for-settings, Alerts tab,
  arrange mode, per-ship values, sounds; design in `docs/ALERTS_CONTRACT.md`; scaling rules in `docs/UI_STANDARD.md`. Verified: tests, page in the mock, app self-test, all 18
  windows opened by script. **Not verified:** in game, sound by ear, mouse drag and resize, 4K, mixed-DPI monitors. One self-test run of about 12 hung and could not be repeated.
- **Connection overlay (2026-12-22, owner):** lists every connection reading and boxes the causes (`stats` in the link state). Checked by rendering only.
- **One-page Settings (2026-12-22, owner):** no tabs; alerts, HUD and throttle bar moved to HUD Manager, text pack has its own window, duplicate sound and pop-out controls removed. Checked in a temporary source copy of the app.
- **Hints button and HUD Manager tab (2026-12-22, owner):** marks are off until Hints is on; the new top tab lists all 18 alerts and opens their dialogs. Tab bar now fits a phone. Checked in the mock.
- **Tap marks (2026-12-22, owner):** a corner notch on every clickable readout that does not look like a button (UI_STANDARD 20); the small cyan size is the owner's choice (a larger white one was tried). Checked in the mock only.
- **Standard for HUD elements and settings windows** (owner, 2026-12-22): checklist in `docs/UI_STANDARD.md`.
- **Altitude warning rebuilt (2026-12-22, owner):** `cockpit/altitude.py`, Altitude box dialog, HUD line, overlay window; arms after climbing to the Warning height. Verified: tests, the dialog and cockpit word in the mock, the real overlay window from a script (show, click-through, drag spot, hide). **Not verified:** the real game, the sound by ear, the HUD line on the real HUD, a tablet, the packaged app. Then (owner): the Altitude box shows radar height only (sea level, labelled, without radar) and the overlay's opacity is a slider in the dialog (a right-click version was tried first; the owner did not like it). Then (owner): no Move toggle; the overlay drags and resizes while the dialog is open (not tried with a real mouse). `dist` rebuilt with both for the owner's test. Owner then found tray Quit leaving the process alive (only the tray thread left): fixed by closing off the tray thread (`app.py` quit_all/close_all). Seen once on the owner's PC, not reproducible on demand (16 test quits passed before the fix). The 6fd9877 build had a blank dashboard (a misplaced comment broke the page script); fixed, and the tests now syntax-check the page.
- **Own text pack only (2026-12-22, owner):** the downloaded community text file and its updater are removed (`cockpit/gamefiles.py` holds what was shared); new pack rules (illegal `[!]`, "X (Raw)", ace chance, scan signatures); build 13 s to 5 s (faster archive lookup and database reads, output identical for the old rules); fixes for a leftover PTU folder and per-channel errors; "Use the game's own text" button. Verified: tests, builds against the real `Data.p4k` into a scratch folder. **Not verified:** anything written to the real game folder, the new tags in the game, a tablet.
- **StarStrings is no longer used** (owner, 2026-12-22): old history left as written; the reference link to its repository is in `docs/TEXTPACK_PLAN.md`.
- **Server tab colors (2026-12-22):** ok / amber / red on ping, loss, server fps and frame time, your fps and frame times, video memory (levels in `docs/DECISIONS.md`). Seen in the mock with good and forced bad values; not seen on the real game. The owner's running build does not have it yet.
- **Clear all deaths tells the truth (2026-12-22):** if `deaths.json` cannot be written, nothing is forgotten and the dialog says so (`DeathLog.act`); tests now cover the route, including the refusal for a LAN device. Checked in the mock and tests; not on a real failing disk.

- **Agent workflow rebuilt (2026-12-22, owner request; tools and docs only):** `tools/dev.py` (parallel tests, mock start/stop, page map, `AGENTS.md` by section) and `tests/test_dev.py`; the subagent files rewritten, an `Explore` agent added, `CLAUDE.md` tiers changed, this file split from its archive. Reasons and numbers: `docs/DECISIONS.md`, 2026-12-22. Tried on real jobs (the Clear all fix): the new reviewer (found a real timing bug) and the new verifier. Not tried: the new implementer. The owner keeps auto-compact at 400k (a 1M window was found to work against the savings).
- **`c2f7773` Server sub-tab (2026-12-21):** Ops > Server (tab id `server`, `#srvv`) with every server and debug figure the game sends (paths 9.1 to 9.9, 9.5.x) plus the Game.log data; the On foot visor lost its loadout panel; footnotes removed. Not checked on the real game: universe time, video memory, data rates.
- **`09e4488` Tabs, Loadout, visor shell (2026-12-21):** tab groups (`TGROUPS`: Flight = Cockpit and MFD; Ops = Activity, Hangar, Server, Options, Debug); the Vehicle drawer became the Loadout drawer with the game's item names (`cockpit/shipnames.py` items, `/api/shipnames?k=item`; every class in the live Game.log resolved); Hangar maker drop-down, Size and Columns; Deaths "Clear all" (`POST /api/deaths`); visor-shell CSS. Not checked: a real Clear all, tablet layout of On foot and Flight.
- **`93a60f2`, `a4c6920` (2026-12-20):** glass panels on MFD, Missions, Activity, Hangar and the drawers; the HUD contracts drawer in the visor style. Not seen on the real HUD window.

## Open work (nothing started; the owner picks)

1. Options: Graphics, Audio and Controls lists; `actionmaps.xml` editing and simulated-key buttons (both approved 2026-12-21, rules 1 and 2, not built).
2. Text pack gaps: "Ships to expect" (inferred matching, noisy), hauling from/to titles (needs a token test in game), regional variants, rank name in blueprint titles, the mining journal; 64 title keys not on generator contracts (`docs/DCB_SPIKE.md`, `docs/TEXTPACK_PLAN.md`).
3. DataCore reader: fixed-size arrays are not read. Contract payouts are calculated by the server and cannot be shown.
4. Maker colours: `GLSN` has none, `AOPOA` matches no ship, several makers were never measured (`cockpit/makers.py`; the owner supplies screenshots).
5. Page, found 2026-12-22 and not fixed: the bottom status strip is cut off at 1024 px and at phone width when its fields are filled; at 820 px the alert banner covers the sub-tabs. When fixed, take them off the known list in `.claude/agents/verifier.md`.
6. Research only, notes in the archive (search "3D ship models" and "a map in the dashboard"): Hangar 3D models, a map. Social: `docs/SOCIAL_PLAN.md`.
7. Smaller ideas: keybind conflict warnings, more overlay alerts, what the COOL light means, a visor-style foot layout for the HUD, a unit test for `hitTrack`, bigger tablet buttons in Systems.

## For the owner to decide

- SDK licence sections 4 and 5 (`docs/TELEMETRY.md`): accepting the terms; whether writing `global.ini` stays; `Game.log` is not one of CIG's designated interfaces.
- Ship buttons: drop `v_target_hail` (it contacts an NPC)? Ask before risky single taps (All power, IFCS core, door and port locks)?
- Guesses in the Options list: HeadtrackingSource values 1 and 2; Highlighting Mode "Always" = 1.

## Not verified (needs the real game, a tablet or the owner)

- Real presses of the ship and on-foot buttons and their lit states; the helmet lamp on a real toggle; a real missile warning, hit, downed and death; the Flight pull-up, RRR and Flight ready items; the HUD RRR strip.
- A real save from the Options tab, and when the game itself writes `attributes.xml`.
- CrimeStat (6.2.8), game mode (9.3), menu state (9.2) and the lag chip (9.5.x) on the live game.
- Countermeasure "last launch N" with real bursts of 1, 2 and 3; a regenerated passphrase; real Cyclone and Ursa seats.
- Any tab on a real tablet; MFD drag by touch; Launch game with the real RSI Launcher; an app update installing while the game runs.

## Practical notes

- Builds: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/build.ps1` with the owner's app closed (`Get-Process mobiCockpit`); if `dist\` is locked by something unseen see `AGENTS.md` section 11.
- `p4kx-catalog.markers.json` (about 11 GB, CIG data) and `local/` stay untracked; delete scratch copies of game text.
- Two Claude sessions sometimes work in this folder: read `git status` before you commit and leave out what is not yours.

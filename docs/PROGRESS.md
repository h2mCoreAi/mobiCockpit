# Progress

Live status and open work, kept short on purpose: every session reads it whole (a test caps it at 16,000 characters). Rules and how to work: `AGENTS.md`. Why things are as they are: `docs/DECISIONS.md`. Everything older: `docs/PROGRESS_ARCHIVE.md` (search it, do not read it whole).
Update this file in the same commit as any change (Handover protocol, `AGENTS.md` section 3).

## Next action (the next session starts here; rewrite this after every commit)

**State (2026-12-23):** `v0.7.3` is the latest release (fix for non-English Windows; before it `v0.7.2`: the 3D armor starts facing you; before it `v0.7.1`: Flight tab around a 3D ship, 3D armor, On foot kit list; before it `v0.7.0`: one layout on every tab; before it `v0.6.13`: ship combat, Industry, HUD Manager filters, tablet touch, HUD from a tablet, altitude steadying).

Steps:
1. If the owner's message names a task, do that.
2. If it is only "start" or "continue": ask what they saw on the tablet and in game (the list under "Open items and not verified in game"), then offer the open work below. Nothing is mandatory.
3. Likely next: read the check log beside `Game.log` after a session (`tools/dev.py log`), fixes from the in-game test; the Graphics, Audio and Controls lists for the Options tab (`cockpit/optionlist.py`).

Acceptance for any task: `tools/dev.py test` passes; what is visible was seen in the browser against the mock; README, `tools/START-HERE.txt` and the in-app Help change together when a tab changes; this file is rewritten.

- **2026-12-23, owner:** "Building 3D model…" / "No 3D model for this ship" under the ship name.

- **2026-12-23, owner:** large ships: caps raised (ship .cga 128 MB, 3M points); Polaris 22 s, Perseus 21 s, Idris 8 s, about 1 GB peak memory for the biggest, once per game version. Rendered outside the app only.

- **2026-12-23, owner:** Flight tab rebuilt around the ship: large draggable 3D hull with loadout parts (pods, mining arm), compass thinner, concept approved before building. Seen with the real Prospector in a test copy; not on the tablet or in game.

- **2026-12-23, owner:** Flight tab's ship / seat / mode chip in white.

- **2026-12-23, owner:** ship hull on the Flight tab (`cockpit/shipmesh.py`): converted 6 real ships in 1 to 7 s, seen in a test copy (not in game or on the tablet); hull only, no weapons; `.cga`-based ships only.

- **2026-12-23, owner:** throttle bar only in a vehicle seat (`hud.in_vehicle_seat`; not seen in game); On foot kit is a list under the tracked contract (checked with the real loadout in a test copy; not on the tablet).

- **3D armor (2026-12-23, owner: "build it with the 3D models"; `docs/ARMOR3D_CONTRACT.md`):** tried on the real install with the worn heavy set (6 of 6). Not seen on the tablet; male body only; standard male head (`_head`) without a helmet, not the player's face (not checked whether their face settings are readable); no visor glass; an armor change holds the last 3D picture up to 20 s instead of flashing the drawing (checked in mock only); other backpacks unchecked. CIG not asked (see DECISIONS): ask before release.

- **On foot decluttered (2026-12-23, owner approved the concept):** each number once; bars, ring, trace and injuries list removed; drug and damage cards only when they matter; kit bar centred under the figure and lists every weapon (it showed only the first). Mock only.

- **Suit figure (2026-12-23, owner: "build the drawn armor figure with injuries"):** On foot centre (`footFigure`). Mock only; injury part names from the real log beyond the six assumed ones are not seen. Owner spells it "armor". Idea asked about, not agreed: renders from `Data.p4k`.

- **GitHub description (2026-12-23, owner):** README intro, tabs, alerts and HUD sections rewritten for today's app; screenshots retaken from the mock (headless Edge); the repo's About text goes with the push.

- **One page frame (2026-12-23, owner: "make the app feel fully cohesive"):** every tab is drawer, centre, drawer (`docs/UI_STANDARD.md`, Page framework). Released in v0.7.0. A test guards the frame and the verifier does a UX pass (no separate UX agent). Mock only, touch emulated; not seen on the tablet.

- **Ship combat additions (2026-12-23, owner; docs/SHIPCOMBAT_CONTRACT.md):** in v0.6.13. Tests and mock only. Real logs showed NPC and player kills; how your own loss is logged is not seen yet. Watch: whether NAV mode reports weapons power off (ship check would then nag).

- **Industry tools (2026-12-23, owner; docs/INDUSTRY_CONTRACT.md):** in v0.6.13. Tests and mock only. Not confirmed in game: haul fail/cancel lines, relog behaviour, commodity price fields (last seen in Sept logs), mining odds against scanning. Mining cold read peaks near 0.8 GB, once per game build.

- **Mining sub-tab (2026-12-23, owner: "nobody would refer to it as prospect"):** was Prospect (ids unchanged). Kind follows the seat (`indContext`); ground vehicles by class list. Not checked in a ground vehicle. A seat with no vehicle block also counts as ground vehicle.

- **HUD Manager filters (2026-12-23, owner):** categories, "Switched on", search; non-alert HUD pieces as cards (`HM_PARTS`); test keeps every alert categorised.

- **Touch audit (2026-12-23, owner: tablet is the main input):** coarse-pointer sizes, header wraps, hold-for-tooltip (`#tip`), Options crash (`os-cats`). HUD and overlay settings were then opened to the tablet (next entry); pop-outs, updates and Launch Game stay on the PC. Not tried on the real tablet.

- **HUD settings from a tablet (2026-12-23, owner: "allow"):** `/api/hud` open to LAN clients except `HUD_PC_ONLY`.

- **Altitude steadying (2026-12-23, owner: "Steady it"):** radar jumped 200/1580 m several times a second (check log 00:47); `altitude.Steady`, 3 s step-down. Not checked in game.

- **Portability check (2026-12-23, owner):** two bugs fixed, `tests/test_portability.py` guards them; not tried on a second PC. Released in v0.7.3.

- **Released in v0.7.2 (owner):** the 3D armor now starts facing you (it showed its back). The drawn fallback figure still has the left limbs on screen left.

## Released in v0.7.1 (2026-12-23)

3D ship (with loadout parts, large ships too) and 3D armor from the player's own game files, the On foot clean-up and kit list, throttle bar only when seated. The owner had the build running; tablet and in-game checks are not reported. CIG not asked (`docs/DECISIONS.md`).

## Released in v0.7.0 (2026-12-23)

One page frame on every tab, new README and screenshots. Checked in the mock only (touch emulated); the owner saw the local build. Version 0.7.0 on the owner's word.

## Released in v0.6.13 (2026-12-23): what was and was not verified

- Released on the owner's word after they used the build on their PC and tablet. Tests, mock and, for some parts, real logs; the items under "Open items and not verified in game" still apply.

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

## Open work (nothing started; the owner picks)

1. Options: Graphics, Audio and Controls lists; `actionmaps.xml` editing and simulated-key buttons (both approved 2026-12-21, rules 1 and 2, not built).
2. Text pack gaps: "Ships to expect" (inferred matching, noisy), hauling from/to titles (needs a token test in game), regional variants, rank name in blueprint titles, the mining journal; 64 title keys not on generator contracts (`docs/DCB_SPIKE.md`, `docs/TEXTPACK_PLAN.md`).
3. DataCore reader: fixed-size arrays are not read. Contract payouts are calculated by the server and cannot be shown.
4. Maker colours: `GLSN` has none, `AOPOA` matches no ship, several makers were never measured (`cockpit/makers.py`; the owner supplies screenshots).
5. Page, found 2026-12-22 and not fixed: the bottom status strip is cut off at 1024 px and at phone width when its fields are filled; at 820 px the alert banner covers the sub-tabs. When fixed, take them off the known list in `.claude/agents/verifier.md`.
6. Research only, notes in the archive (search "3D ship models" and "a map in the dashboard"): Hangar 3D models, a map. A social relay idea is in the archive (its plan file is not in the repository).
7. Smaller ideas: keybind conflict warnings, more overlay alerts, what the COOL light means, a visor-style foot layout for the HUD, a unit test for `hitTrack`, bigger tablet buttons in Systems.

## Open items and not verified in game

- **Nothing** for FPS, ship combat, Industry, altitude steadying or tablet behaviour has been verified on the real game or tablet (tests, mock and, for some, real logs only).
- Unconfirmed: how your own ship's loss is logged; whether NAV mode reports weapons power off (the ship check would nag); hauling fail, abandon and relog; commodity buy/sell log lines (last seen September); ground-vehicle detection by class list.
- LAN access has no passcode and is not encrypted.
- Proposed to the owner, **not built:** a Debug mode (one opt-in structured debug.log plus a Mark button).

## For the owner to decide

- SDK licence sections 4 and 5 (`docs/TELEMETRY.md`): accepting the terms; whether writing `global.ini` stays; `Game.log` is not one of CIG's designated interfaces.
- Ship buttons: drop `v_target_hail` (it contacts an NPC)? Ask before risky single taps (All power, IFCS core, door and port locks)?
- Guesses in the Options list: HeadtrackingSource values 1 and 2; Highlighting Mode "Always" = 1.

## Older items not verified (needs the real game, a tablet or the owner)

- Real presses of the ship and on-foot buttons and their lit states; the helmet lamp on a real toggle; a real missile warning, hit, downed and death; the Flight pull-up, RRR and Flight ready items; the HUD RRR strip.
- A real save from the Options tab, and when the game itself writes `attributes.xml`.
- CrimeStat (6.2.8), game mode (9.3), menu state (9.2) and the lag chip (9.5.x) on the live game.
- Countermeasure "last launch N" with real bursts of 1, 2 and 3; a regenerated passphrase; real Cyclone and Ursa seats.
- Any tab on a real tablet; MFD drag by touch; Launch game with the real RSI Launcher; an app update installing while the game runs.

## Practical notes

- Builds: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/build.ps1` with the owner's app closed (`Get-Process mobiCockpit`); if `dist\` is locked by something unseen see `AGENTS.md` section 11.
- `p4kx-catalog.markers.json` (about 11 GB, CIG data) and `local/` stay untracked; delete scratch copies of game text.
- Two Claude sessions sometimes work in this folder: read `git status` before you commit and leave out what is not yours.

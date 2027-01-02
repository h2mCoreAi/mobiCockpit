# Progress

## Current Handoff

- **Working tree:** clean on `main`, several commits ahead of `origin/main` (`git log origin/main..HEAD`): not pushed, not released. Latest release `v0.7.19`; `[Unreleased]` holds the Deck's reactive keys, the HUD timing fix and the Quit fix (next version 0.7.20).
- **Last commit:** shorter handoff docs, test intervals and session start (tooling and docs only, nothing in the app).
- **Just completed:** `tools/dev.py start`; only Current Handoff and Next action are read at session start; when to run which tests (handbook section 7); tests no longer wait for ports they only mention; the check log no longer reports refilling magazines. Before that: the Deck's reactive keys, flashing (`docs/DECISIONS.md` 2027-01-01).
- **Verified / Not verified:** all tests pass. The saving in tokens is calculated from file sizes, not measured in a session. What is unproven in the game is in "Open items and not verified in game" below.
- **What runs at the owner's (2027-01-01, 23:48):** `dist\mobiCockpit\mobiCockpit.exe`, a test build that calls itself 0.7.19 and has all of `[Unreleased]`; the owner is trying it in the game. To rebuild, ask them to quit it from the tray; never stop it yourself (handbook section 11).
- **Next up:** "Next action" below.

## Status

Every session reads `Current Handoff` and `Next action` (`tools/dev.py start` prints them; a test caps both), the rest of this file only when it picks or closes work. Rules and how to work: `docs/HANDBOOK.md`. Why things are as they are: `docs/DECISIONS.md`. Everything older: `docs/PROGRESS_ARCHIVE.md` (search it, do not read it whole).
Update this file in the same commit as any change (handbook section 3).

## Next action (the next session starts here; rewrite this after every commit)

**Steps. If the owner says only "continue" (or "start"), do exactly this, in order, without asking which task:**

1. Look at what runs (`tools/dev.py start` says it) and change nothing. The mock on 8751 is yours; 8750 and the game are the owner's.
2. Ask how the test build did in the game: the Deck's reactive keys (line up a jump with the Deck open; a missile lock if they can get one), the HUD while a new ship is built in 3D, and one Quit. If `dist\` must be rebuilt: only once they have quit their copy from the tray, `tools/build.ps1`, then start it for them (handbook section 12). Push and release only on their word.
3. Ask whether they have a ship for the Mining, Salvage and Scan screens; guide that test one short instruction at a time and note it here and in `docs/TELEMETRY.md`.
4. Offered, not chosen yet: "enemy ships" or "enemies on foot" on Missions, and enemy counts (they differ from the Wiki's, unexplained). Later ideas: a crew and turret screen, icons on the keys, moving keys around.

The agent does not press buttons in the game (the owner once allowed five, `docs/DECISIONS.md` 2026-12-31). The owner shares the app with their org: for a report from another PC ask for the Windows version, language and game folder.

Otherwise: if the owner's message names a task, do that.

Acceptance for any task: `tools/dev.py test` passes if code changed; what is visible was seen in the browser against the mock; README, `tools/START-HERE.txt` and the in-app Help change together when a tab changes; this file is rewritten.

## Open work (nothing started; the owner picks)

- **Workflow, to measure after a few sessions:** the context size after the session start (it was about 88k tokens), whether `Explore` gets used, whether page lanes still write their own screenshot scripts, and how the verifier does a full check.
- **Hang after Quit (2027-01-01): fixed without a reproduction** (`host.end_process`, `docs/DECISIONS.md`). If a copy ever stays after Quit again, first note whether port 8750 is free: if it is not, the hang is earlier, in `close_all` or `save_all`.
- **Deck tab (`docs/DECK_PLAN.md`):** the seven screens are released in v0.7.18; Mining, Salvage and Scan are untried in the game.
- **UI revamp (`docs/UI_REVAMP_PLAN.md`): built and released in v0.7.11.** Its "Offered, not decided" list is still open.
0. The best-practices audit, `docs/BEST_PRACTICES_AUDIT.md`: worked through on 2026-12-26; the open rows were left on purpose or are the large rewrites (2-10, 5b-10).
1. Options: Graphics, Audio and Controls lists; `actionmaps.xml` editing (approved 2026-12-21, not built). Simulated keys: the eleven ids in `cockpit/keypress.py`.
2. Text pack gaps: "Ships to expect" (inferred matching, noisy), hauling from/to titles (needs a token test in game), regional variants, rank name in blueprint titles, the mining journal; 64 title keys not on generator contracts (`docs/DCB_SPIKE.md`, `docs/TEXTPACK_PLAN.md`).
3. DataCore reader: fixed-size arrays are not read. Contract payouts are calculated by the server and cannot be shown.
4. Maker colours: `GLSN` has none, `AOPOA` matches no ship, several makers were never measured (`cockpit/makers.py`; the owner supplies screenshots).
5. Page, 2026-12-25: the alert banner no longer covers tabs at 820 or 390, and phone tabs are at least 44 px. The 1024x768 touch findings of 2026-12-24 no longer show.
   **Flight altitude sentinel, 2026-12-25:** radar jumped to `5.75e10` and the box showed about 57474 KM. A reading above 250 km is no reading. Not rechecked in the live game.
6. Research only, notes in the archive (search "3D ship models" and "a map in the dashboard"): 3D models on the Hangar tab (Flight has them), a map. A social relay idea is in the archive (its plan file is not in the repository).
7. Refinery (researched 2026-12-23, not asked for): `Game.log` names only finished orders (station, count, time), so a "ready" row could be
   added from that notice; ores, quantity, cost and duration are in no file searched.
8. Smaller ideas: keybind conflict warnings, more overlay alerts, what the COOL light means, a visor-style foot layout for the HUD, a unit test for `hitTrack`, bigger tablet buttons in Systems.

## Open items and not verified in game

- **Waiting in `[Unreleased]` (2027-01-01):** the Deck's reactive keys in the game (the missile lamp was never seen lit in any log, so Decoy and Noise at the top are unproven); the HUD staying smooth while a new ship is built in 3D (the owner chose to move on without that test); Quit in a packaged build.
- **Deck screens:** the hold while downed or dead (no mock scene); Mining, Salvage and Scan; the missile count with missiles aboard (More and Reset were sent, no effect seen). Subtarget does nothing, and neither does R on the keyboard: not the Deck. ESP, Stability, Proximity and Door locks answer OK and do nothing on the Centaurus. What the owner confirmed: archive, "handoff trimmed".
- Contract tags: Eckhart's Chase Down and Track Down say Land, though the list has ships (unsure). StarStrings component tags: in the file, not looked at in the game.
- Setup guide (v0.7.4): its QR code, a real tablet and the first-run steps with a real game are not tried; the RRR reminder 1 s after landing was not seen in the game.
- Carried weapons and relaxed arms on the figure (2026-12-27): not seen with a live kit or on the tablet.
- 3D ship and armor: not reported from the tablet or in game; only some ships rendered and looked at; other ships, ground vehicles and female
  body are unchecked. The drawn fallback figure has the left limbs on screen left, the 3D figure faces you. The ship's loadout is the factory one.
- The README screenshots (`docs/img/`, 2026-12-24) come from the mock, so the ship and armor are blocks; real ones would need the owner's game files and OK.
- Portability: never run on a second PC (clean install, other scaling, weak graphics card).
- **Nothing** for FPS, ship combat, Industry, altitude steadying has been verified on the real game (tests, mock and, for some, real logs only). On a tablet the owner has seen only the touch layout (2026-12-25).
- Unconfirmed: how your own ship's loss is logged; whether NAV mode reports weapons power off (the ship check would nag); hauling fail, abandon and relog; commodity buy/sell log lines (last seen September); ground-vehicle detection by class list.
- LAN access is not encrypted (devices are paired since 2026-12-26). Pairing was not tried on a real tablet.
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
- Tabs other than Flight and On foot on a real tablet; MFD drag by touch; Launch game with the real RSI Launcher; an app update installing while the game runs.

## Practical notes

- Builds: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/build.ps1` with the owner's app closed (`Get-Process mobiCockpit`); if `dist\` is locked by something unseen see `docs/HANDBOOK.md` section 11.
- `p4kx-catalog.markers.json` (about 11 GB, CIG data) and `local/` stay untracked; delete scratch copies of game text.
- Two Claude sessions sometimes work in this folder: read `git status` before you commit and leave out what is not yours.

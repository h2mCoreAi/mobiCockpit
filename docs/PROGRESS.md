# Progress

## Current Handoff

- **Working tree:** clean on `main`. **Last commit:** the Deck's reactive keys; several commits ahead of `origin/main` (`git log origin/main..HEAD`): not pushed, not released. Latest release: `v0.7.19`. Waiting in `[Unreleased]`: the Deck's reactive keys, and two fixes, the HUD timing and the Quit hang; next version 0.7.20.
- **Just completed:** the Deck brings up Quantum (lining up a jump), Shield power (shields low) and Flight ready (no power) at the top too, flashing, also with Windows' animation effects off (`docs/DECISIONS.md` 2027-01-01). Verified: all tests, one minute of the mock scene with nothing sent by itself, a tap on a key at the top, the layout at four sizes; the Quantum trigger comes from five real jumps in the log. **Not seen in the game**, and the missile lamp was never seen lit in any log, so Decoy and Noise at the top are unproven there. **Before that:** Quit ends the process at once when all is saved (`host.end_process`); all tests, hidden starts and Quits from source, one with a stuck clean-up forced; not tried in a packaged build or by the owner. Also a shorter thread switch time (`runner.SWITCH_SECONDS`), so a 3D build no longer slows the HUD's drawing; all tests, and HUD frames timed during a real ship build (`docs/DECISIONS.md` 2027-01-01, also why there is no rewrite in Rust or C++). **Not tested in the game** (owner, 2027-01-01: move on without it). Before that: `v0.7.19` (contract tags) and `v0.7.18` (the Deck's seven screens, `docs/DECK_PLAN.md` section 9).
- **Verified / Not verified** (the Deck's screens): verified: all tests; on fake telemetry every switch (not the pin), no switch during a missile warning, the layout at six sizes, and that only taps send.
- **Exact contracts on the Missions cards (2027-01-01, `docs/DECISIONS.md`):** checked with all tests, the mock in the browser, and a build from the real files (the ids in the 40 newest logs all resolve; the text pack output is unchanged). In the game (2027-01-01) the tracked contract showed only its name: the game sends the definition's id and a title with tags. Fixed (`ctMine`), confirmed by the owner in the game the same evening. The id is logged in the same instant as the acceptance.
- **Confirmed in the game (owner, 2027-01-01):** Flight in the seat, Combat in SCM, Flight in NAV and On foot by themselves; the pin. On foot keys: Helmet (on and off), Flashlight and Wave, and the owner said "the buttons worked" after also pressing Salute, Point, Agree, Disagree and Visor wipe (`actions.log`: all ok). Combat keys: Weapon, Shield and Engine power, Balance, Target in view, Unlock target. Subtarget does nothing, and neither does R on the keyboard: not the Deck. More and Reset missiles were sent (G, Left Alt + G, the game's defaults); no missiles aboard, so no effect seen.
- **StarStrings as the base of the text pack (owner, in the game, 2027-01-01):** the menu text and the contract title tags are right; the component tags were not looked at in the game (they are in the file).
- **Not verified yet:** Quit in a packaged build with the fix; the HUD staying smooth while a new ship is built in 3D (no in-game test was done); the hold while downed or dead (no mock scene); Mining, Salvage and Scan in the game; the missile count with missiles aboard.
- **Confirmed by the owner in the game (the old single screen, 2026-12-31):** All power, Thrusters, Lights, Gear, Doors, SCM, NAV, Quantum up to the jump, Decoy and Noise (not inside armistice), Decoupled, G-safe, Limiter, Gimbals, Stagger, Lead / lag, VTOL. The game answers OK to ESP, Stability, Proximity and Door locks and does nothing on the Centaurus: the key says "No change".
- **What runs at the owner's (2027-01-01, 23:48):** `dist\mobiCockpit\mobiCockpit.exe`, a test build that calls itself 0.7.19 and has all that is in `[Unreleased]`: the Deck's reactive keys, the HUD timing fix and the Quit fix. The owner is trying it in the game. To rebuild, ask them to quit it from the tray. Never stop it yourself with its process tree (handbook section 11), and look at what runs before starting anything.
- **Next up:** "Next action" below.
- **The owner wants** ultra short replies, one instruction at a time, and several changes batched into one go.

## Status

Live status and open work, kept short on purpose: every session reads it whole (a test caps it at 16,000 characters). Rules and how to work: `docs/HANDBOOK.md`. Why things are as they are: `docs/DECISIONS.md`. Everything older: `docs/PROGRESS_ARCHIVE.md` (search it, do not read it whole).
Update this file in the same commit as any change (Handover protocol, `docs/HANDBOOK.md` section 3). Read `Current Handoff` first.

## Next action (the next session starts here; rewrite this after every commit)

**Steps. If the owner says only "continue" (or "start"), do exactly this, in order, without asking which task:**

1. **Look at what runs** (processes `StarCitizen`, `mobiCockpit`, `python*` with `cockpit`; port 8750) and change nothing. The mock on 8751 is yours to use; 8750 and the game are the owner's.
2. Done: `v0.7.19` is DELIVERED (2027-01-01, on the second build: a timing test failed the first). **In it:** the Flight and Land tags come from the contracts' spawn lists (`docs/DCB_SPIKE.md`). The owner applied them from a test build and said they look right in the game (2027-01-01); unsure: Eckhart's Chase Down and Track Down (Land, though the list has ships). Offered, not chosen yet: "enemy ships" or "enemies on foot" on Missions, and enemy counts (they differ from the Wiki's, unexplained).
3. Offer the owner a test build with the Deck's reactive keys and both unreleased fixes (try: line up a jump with the Deck open; a missile lock if they can get one). Only once they have quit their copy from the tray: `tools/build.ps1`, start it for them (handbook section 12), then have them Quit it once to try the fix. Push and release only on their word.
4. Ask the owner whether they have a ship for the Mining, Salvage and Scan screens; guide that test one short instruction at a time and note it here and in `docs/TELEMETRY.md`.

The agent does not press buttons in the game; the owner once allowed five for a test (`docs/DECISIONS.md` 2026-12-31).

**Project moved (2026-12-24)** to a new folder; `.venv` rebuilt there, all 38 test files pass, the path in `docs/THROTTLE_PLAN.md` updated. A packaged build from there into a scratch folder passed the build script's own checks; its `--selftest` on 8751 (scratch `%APPDATA%`, game running) exited 0 with every check true. Not tried after the move: building into `dist\`.

**Tooling since v0.7.4 (not for players; details in the archive and `docs/DECISIONS.md`):** documentation review with guidelines 3 to 12 restored; `tools/dev.py look`; the `researcher` agent. Next session: check whether `Explore` gets used,
whether page lanes stopped writing their own screenshot scripts, and how the verifier does a full check with its new text.

**Agent setup (2026-12-24, not for players):** Grok Build has the same Director workflow (`.cursor/rules/director.mdc`, five subagents in `.cursor/agents/`); the full guide moved from the root `AGENTS.md` to `docs/HANDBOOK.md`, and the root file is one page (`docs/DECISIONS.md`).
Verified: all tests, `tools/dev.py doc`, the browser steps of the verifier in a trial run; `implementer`, `researcher` and `reviewer` run from their `.cursor/agents/` files. `readonly: true` starts a subagent in Ask mode without a shell, so `reviewer`, `researcher` and (since 2026-12-25) `scout` are `readonly: false` with a written no-edit rule (owner); the first two ran `git status` in a smoke test on 2026-12-25, and that new chat loaded only the one-page `AGENTS.md`. `Explore` started Grok Build's built-in agent, not our file, so ours is now `.cursor/agents/scout.md` (`.claude/agents/Explore.md` unchanged). `scout` quoted its written shell limits and ran `tools/dev.py map banner` (2026-12-25, same chat as the file edits; a later chat is the one that loads the committed files). H1 to H3 are worded neutrally in `.cursor/` (same meaning; `docs/DECISIONS.md`), so that Grok Build's usage filter does not react to them. The one-page `AGENTS.md` and `CLAUDE.md` still use the original wording: a test pins the `AGENTS.md` lines.

**Released in v0.7.18 (2027-01-01; the owner tested it in the game and chose to release after trying StarStrings):** `CHANGELOG.md`, `docs/DECISIONS.md`.

**State (2027-01-01):** `v0.7.19` is the latest release (the owner tested its tags in the game and said "Release 0.7.19"). Cross-tool handoff rules (`Current Handoff`, session start/end in `AGENTS.md`) are on `main`. `v0.7.4` earlier: setup guide (its QR code, a real tablet and the first-run steps with a real game are not tried), RRR reminder 1 s after landing (not seen in game).
Since `v0.7.0`: the Flight tab is built
around a 3D ship, the On foot figure is the worn armor in 3D (`docs/ARMOR3D_CONTRACT.md`), the kit is a list, and two faults on other PCs
are fixed (`tests/test_portability.py`). The owner is starting to share the app with their org, so expect reports from other PCs: ask for
the Windows version, language and game folder. Their own running copy may be older than the release (they chose not to rebuild).
The share image is kept in `local/ad/` (untracked). Older detail: `docs/PROGRESS_ARCHIVE.md`, `CHANGELOG.md`.

Otherwise: if the owner's message names a task, do that. Later ideas: a crew and turret screen, icons on the keys, moving keys around, the Graphics, Audio and Controls lists for the Options tab.

Acceptance for any task: `tools/dev.py test` passes if code changed; what is visible was seen in the browser against the mock; README, `tools/START-HERE.txt` and the in-app Help change together when a tab changes; this file is rewritten.

## Open work (nothing started; the owner picks)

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

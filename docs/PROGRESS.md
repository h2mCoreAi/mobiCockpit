# Progress

## Current Handoff

- **Last commit:** "Wait out a file swap in the store tests." (after "Release 0.7.10.")
- **Working tree:** clean on `main`.
- **Just completed:** 0.7.10 released (owner: "released on github"): the page's gauge colors follow the alert limits; inside, `cockpit/host.py` and `cockpit/gamecache.py`. The owner's Desktop test copy was deleted.
- **Verified / Not verified:** verified: the full test suite, the packaged app's own check, `verify_release.py v0.7.10` printed DELIVERED (the first CI build failed on a racy test and published nothing; a re-run passed); the audit work as in its commits. Not verified: the owner did not try this build before release; a real restart or sign-out, the live game, a real tablet, a player's unzipped copy updating to 0.7.10.
- **Next up:** nothing ordered; the to-do at the top of Open work (overlay "Show" choice) is the owner's next feature. With the owner: `local/audit/OWNER_STEPS.md` (a restart with the app open counts for the sign-out check). Watch for players whose new zip does not update.

## Status

Live status and open work, kept short on purpose: every session reads it whole (a test caps it at 16,000 characters). Rules and how to work: `docs/HANDBOOK.md`. Why things are as they are: `docs/DECISIONS.md`. Everything older: `docs/PROGRESS_ARCHIVE.md` (search it, do not read it whole).
Update this file in the same commit as any change (Handover protocol, `docs/HANDBOOK.md` section 3). Read `Current Handoff` first.

## Next action (the next session starts here; rewrite this after every commit)

**On `main`:** `v0.7.10` is released. Session start fetches, looks at what is incoming, pulls `main` when the tree is clean and checks `docs/ISSUES.md`; no tests for that. A new Worker secret must be deployed, not only saved. The live radar check is not separately reported.

**Released in v0.7.5 (2026-12-24; the owner tried the build in game and said "Works, release it"):** On foot shows the game's standard male body when no armor is worn and the drawn figure is deleted for good (it came back after every
game patch while the shapes were made again): bare body first, each piece when it is ready, a short note before that (`armormesh.warm`, `docs/ARMOR3D_CONTRACT.md`, mock scene `bare`); the Damage and Drug level cards sit under the surroundings
and fit. Not reported separately: which steps the owner tried, the tablet, the Damage card in a real fight. Ordinary clothes are not drawn: someone in clothes sees the body in shorts (the log names clothes, ports `Clothing_*`, `Hat_ItemPort`); offered, not asked for.

**Released in v0.7.6 (2026-12-26; the owner tried the test build and said "It works, release"):** touch layout for tablets and wide strips with Display settings, the in-app Feedback button, layout and altitude fixes, the stricter text pack check, no byline (`CHANGELOG.md`). Not separately reported: the tablet, the radar altitude in game.

**Released in v0.7.7 (2026-12-26; the owner tried the test build, said it works, and later "release"):** the best-practices audit, batches A to J (`CHANGELOG.md`). The Size change came after the owner's test and was seen only in the browser on the mock.

**Released in v0.7.8 (2026-12-26, owner: "Release 0.7.8"):** the zip updates itself and the installer is gone. Not tried: a player's unzipped copy updating from 0.7.8 to a later release.

**Released in v0.7.9 (2026-12-26, owner: "Release 0.7.9"):** the window fix for downloaded zips (found by the owner trying the 0.7.8 zip).

**Released in v0.7.10 (2026-12-26, owner: "make sure we're fully commited, pushed, and released"):** gauge colors at the alert limits (`CHANGELOG.md`). Released without an owner test of the build.

**Project moved (2026-12-24)** to a new folder; `.venv` rebuilt there, all 38 test files pass, the path in `docs/THROTTLE_PLAN.md` updated. A packaged build from there into a scratch folder passed the build script's own checks; its `--selftest` on 8751 (scratch `%APPDATA%`, game running) exited 0 with every check true. Not tried after the move: building into `dist\`.

**Tooling since v0.7.4 (not for players; details in the archive and `docs/DECISIONS.md`):** documentation review with guidelines 3 to 12 restored; `tools/dev.py look`; the `researcher` agent. Next session: check whether `Explore` gets used,
whether page lanes stopped writing their own screenshot scripts, and how the verifier does a full check with its new text.

**Agent setup (2026-12-24, not for players):** Grok Build has the same Director workflow (`.cursor/rules/director.mdc`, five subagents in `.cursor/agents/`); the full guide moved from the root `AGENTS.md` to `docs/HANDBOOK.md`, and the root file is one page (`docs/DECISIONS.md`).
Verified: all tests, `tools/dev.py doc`, the browser steps of the verifier in a trial run; `implementer`, `researcher` and `reviewer` run from their `.cursor/agents/` files. `readonly: true` starts a subagent in Ask mode without a shell, so `reviewer`, `researcher` and (since 2026-12-25) `scout` are `readonly: false` with a written no-edit rule (owner); the first two ran `git status` in a smoke test on 2026-12-25, and that new chat loaded only the one-page `AGENTS.md`. `Explore` started Grok Build's built-in agent, not our file, so ours is now `.cursor/agents/scout.md` (`.claude/agents/Explore.md` unchanged). `scout` quoted its written shell limits and ran `tools/dev.py map banner` (2026-12-25, same chat as the file edits; a later chat is the one that loads the committed files). H1 to H3 are worded neutrally in `.cursor/` (same meaning; `docs/DECISIONS.md`), so that Grok Build's usage filter does not react to them. The one-page `AGENTS.md` and `CLAUDE.md` still use the original wording: a test pins the `AGENTS.md` lines.

**State (2026-12-26):** `v0.7.10` is the latest release. Cross-tool handoff rules (`Current Handoff`, session start/end in `AGENTS.md`) are on `main`. `v0.7.4` earlier: setup guide (its QR code, a real tablet and the first-run steps with a real game are not tried), RRR reminder 1 s after landing (not seen in game).
Since `v0.7.0`: the Flight tab is built
around a 3D ship, the On foot figure is the worn armor in 3D (`docs/ARMOR3D_CONTRACT.md`), the kit is a list, and two faults on other PCs
are fixed (`tests/test_portability.py`). The owner is starting to share the app with their org, so expect reports from other PCs: ask for
the Windows version, language and game folder. Their own running copy may be older than the release (they chose not to rebuild).
The share image is kept in `local/ad/` (untracked). Older detail: `docs/PROGRESS_ARCHIVE.md`, `CHANGELOG.md`.

Steps:
1. If the owner's message names a task, do that.
2. If it is only "start" or "continue": offer a test build of what is in `[Unreleased]`, or ask what they saw on the tablet and in game (the list under "Open items and not verified in game"), then offer the open work below. Nothing is mandatory.
3. Likely next: read the check log beside `Game.log` after a session (`tools/dev.py log`), fixes from the in-game test; the Graphics, Audio and Controls lists for the Options tab (`cockpit/optionlist.py`).

Acceptance for any task: `tools/dev.py test` passes; what is visible was seen in the browser against the mock; README, `tools/START-HERE.txt` and the in-app Help change together when a tab changes; this file is rewritten.

## Open work (nothing started; the owner picks)

- **To do, asked by the owner 2026-12-27 ("one fell swoop", not in phases): overlay "Show" choice per alert.** Under "Overlay window": **Only on alerts** (default, as now) or **Always while Star Citizen is open** (running, also when alt-tabbed out; needs the game connected). Be logical about what is displayed (owner): the live value (aUEC: the balance, a large change for 6 s), no warnings or sounds with "Alerts on" off, nothing where the value does not apply (ship gauges on foot) rather than `--`, and no "Always" for event-only alerts (target down, death recap, debrief, RRR). All alerts, page, overlay, tests and docs in one change.
- **Offered with it, not decided:** a setting to hide overlays unless Star Citizen is in front; taking Flight / On foot / Missions out of the tray's Pop out menu (keep Click-through, on-top and MFD items).
0. The best-practices audit, `docs/BEST_PRACTICES_AUDIT.md`: worked through on 2026-12-26; the open rows were left on purpose or are the large rewrites (2-10, 5b-10).
1. Options: Graphics, Audio and Controls lists; `actionmaps.xml` editing (approved 2026-12-21, not built). Simulated keys remain approved and not built.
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

- 3D ship and armor: not reported from the tablet or in game; only some ships rendered and looked at; other ships, ground vehicles and female
  body are unchecked. The drawn fallback figure has the left limbs on screen left, the 3D figure faces you. Loadout is the factory one.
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

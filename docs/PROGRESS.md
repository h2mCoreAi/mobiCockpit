# Progress

## Current Handoff

- **Last commit:** the check log review no longer calls weapon swaps or worsening damage flapping (`tools/dev.py`, `19385a6`). Confirm with `git log -n 3 --oneline`.
- **Working tree:** clean; `main` pushed to `origin` at the owner's word (2026-12-25), touch layout and log review fix included. Nothing is tagged or released since v0.7.5.
- **Just completed:** the 2026-12-25 `LOOK:` lines were false alarms. Every `kit` change was a weapon drawn, swapped or holstered (counts unchanged); `damage` was two bursts of hits ending in a death. The review now counts `kit` count changes only, and not an alert's rise from one level to a higher one.
- **Verified / Not verified:** all test files pass (new cases in `tests/test_dev.py`); `tools/dev.py log` on the real check log says nothing looks wrong. `telemetry.log` no longer reached back to those times, so the check log alone is the evidence.
- **Touch layout (before):** owner approved the test copy. Not verified: iPad Safari, a Xeneon Edge, phones, Lock hold-to-unlock in the strip menu, the setup guide there; a few px of scroll in Flight's side columns at 1707x420, 1280x400 and 1280x720 touch.
- **Next up:** if the owner names a task, do that; else the Next action below. The test copy may still be running from `dist\` on 8750: check `Get-Process mobiCockpit` before building.

## Status

Live status and open work, kept short on purpose: every session reads it whole (a test caps it at 16,000 characters). Rules and how to work: `docs/HANDBOOK.md`. Why things are as they are: `docs/DECISIONS.md`. Everything older: `docs/PROGRESS_ARCHIVE.md` (search it, do not read it whole).
Update this file in the same commit as any change (Handover protocol, `docs/HANDBOOK.md` section 3). Read `Current Handoff` first.

## Next action (the next session starts here; rewrite this after every commit)

**Nothing is mandatory.** The touch layout is pushed and unreleased; a release happens only on the owner's word (`docs/HANDBOOK.md` section 3b). Run `git status --short` and `git log -n 3 --oneline`, do what the owner names, and if they only say start, ask whether anything on the tablet needs changing and offer the open work below.

**Released in v0.7.5 (2026-12-24; the owner tried the build in game and said "Works, release it"):** On foot shows the game's standard male body when no armor is worn and the drawn figure is deleted for good (it came back after every
game patch while the shapes were made again): bare body first, each piece when it is ready, a short note before that (`armormesh.warm`, `docs/ARMOR3D_CONTRACT.md`, mock scene `bare`); the Damage and Drug level cards sit under the surroundings
and fit. Not reported separately: which steps the owner tried, the tablet, the Damage card in a real fight. Ordinary clothes are not drawn: someone in clothes sees the body in shorts (the log names clothes, ports `Clothing_*`, `Hat_ItemPort`); offered, not asked for.

**Since v0.7.5, unreleased (2026-12-24, from a project review):** the text pack uses the strict running-game check (`gamefiles.game_running_strict`); the bottom bar never cuts the clock and takes two rows below 900 px; no alert banner on On foot (its visor states the warning); `client.py` docstring corrected. Verified by tests and `tools/dev.py look` against the mock; not on the tablet or in game. Not reviewed in that review: `Game.log` parsing, alert rules, HUD drawing, game-file readers, most page script.

**Project moved (2026-12-24)** to `..\`; `.venv` rebuilt there, all 38 test files pass, the path in `docs/THROTTLE_PLAN.md` updated. A packaged build from there into a scratch folder passed the build script's own checks; its `--selftest` on 8751 (scratch `%APPDATA%`, game running) exited 0 with every check true. Not tried after the move: building into `dist\`.

**Tooling since v0.7.4 (not for players; details in the archive and `docs/DECISIONS.md`):** documentation review with guidelines 3 to 12 restored; `tools/dev.py look`; the `researcher` agent. Next session: check whether `Explore` gets used,
whether page lanes stopped writing their own screenshot scripts, and how the verifier does a full check with its new text.

**Agent setup (2026-12-24, not for players):** Grok Build has the same Director workflow (`.cursor/rules/director.mdc`, five subagents in `.cursor/agents/`); the full guide moved from the root `AGENTS.md` to `docs/HANDBOOK.md`, and the root file is one page (`docs/DECISIONS.md`).
Verified: all tests, `tools/dev.py doc`, the browser steps of the verifier in a trial run; `implementer`, `researcher` and `reviewer` run from their `.cursor/agents/` files. `readonly: true` starts a subagent in Ask mode without a shell, so `reviewer`, `researcher` and (since 2026-12-25) `scout` are `readonly: false` with a written no-edit rule (owner); the first two ran `git status` in a smoke test on 2026-12-25, and that new chat loaded only the one-page `AGENTS.md`. `Explore` started Grok Build's built-in agent, not our file, so ours is now `.cursor/agents/scout.md` (`.claude/agents/Explore.md` unchanged). `scout` quoted its written shell limits and ran `tools/dev.py map banner` (2026-12-25, same chat as the file edits; a later chat is the one that loads the committed files). H1 to H3 are worded neutrally in `.cursor/` (same meaning; `docs/DECISIONS.md`), so that Grok Build's usage filter does not react to them. The one-page `AGENTS.md` and `CLAUDE.md` still use the original wording: a test pins the `AGENTS.md` lines.

**State (2026-12-25):** `v0.7.5` is the latest release. Cross-tool handoff rules (`Current Handoff`, session start/end in `AGENTS.md`) are in this commit and not pushed until the owner says so. `v0.7.4` before it: setup guide (its QR code, a real tablet and the first-run steps with a real game are not tried), RRR reminder 1 s after landing (not seen in game).
Since `v0.7.0`: the Flight tab is built
around a 3D ship, the On foot figure is the worn armor in 3D (`docs/ARMOR3D_CONTRACT.md`), the kit is a list, and two faults on other PCs
are fixed (`tests/test_portability.py`). The owner is starting to share the app with their org, so expect reports from other PCs: ask for
the Windows version, language and game folder. Their own running copy may be older than the release (they chose not to rebuild).
The share image is kept in `local/ad/` (untracked). Older detail: `docs/PROGRESS_ARCHIVE.md`, `CHANGELOG.md`.

Steps:
1. If the owner's message names a task, do that.
2. If it is only "start" or "continue": ask what they saw on the tablet and in game (the list under "Open items and not verified in game"), then offer the open work below. Nothing is mandatory.
3. Likely next: read the check log beside `Game.log` after a session (`tools/dev.py log`), fixes from the in-game test; the Graphics, Audio and Controls lists for the Options tab (`cockpit/optionlist.py`).

Acceptance for any task: `tools/dev.py test` passes; what is visible was seen in the browser against the mock; README, `tools/START-HERE.txt` and the in-app Help change together when a tab changes; this file is rewritten.

## Open work (nothing started; the owner picks)

1. Options: Graphics, Audio and Controls lists; `actionmaps.xml` editing and simulated-key buttons (both approved 2026-12-21, rules 1 and 2, not built).
2. Text pack gaps: "Ships to expect" (inferred matching, noisy), hauling from/to titles (needs a token test in game), regional variants, rank name in blueprint titles, the mining journal; 64 title keys not on generator contracts (`docs/DCB_SPIKE.md`, `docs/TEXTPACK_PLAN.md`).
3. DataCore reader: fixed-size arrays are not read. Contract payouts are calculated by the server and cannot be shown.
4. Maker colours: `GLSN` has none, `AOPOA` matches no ship, several makers were never measured (`cockpit/makers.py`; the owner supplies screenshots).
5. Page, found 2026-12-22 and not fixed: at 820 px the alert banner covers the header buttons and sub-tabs (not on Flight's threat or On foot). When fixed, take it off the known list in `.claude/agents/verifier.md` and `.cursor/agents/verifier.md`.
   Sub-tab buttons are 31 px wide at 390 (`tools/dev.py look`, 2026-12-24). The 1024x768 touch findings of that date no longer show (2026-12-25, touch layout).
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
- LAN access has no passcode and is not encrypted.
- Proposed to the owner, **not built:** a Debug mode (one opt-in structured debug.log plus a Mark button).

## For the owner to decide

- CIG has not been asked about reading game models (`docs/DECISIONS.md`); the app is now being shared.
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

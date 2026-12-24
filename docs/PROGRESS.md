# Progress

Live status and open work, kept short on purpose: every session reads it whole (a test caps it at 16,000 characters). Rules and how to work: `AGENTS.md`. Why things are as they are: `docs/DECISIONS.md`. Everything older: `docs/PROGRESS_ARCHIVE.md` (search it, do not read it whole).
Update this file in the same commit as any change (Handover protocol, `AGENTS.md` section 3).

## Next action (the next session starts here; rewrite this after every commit)

**2026-12-24, On foot without armor (owner chose "3D person"); not released:** the game's standard male body (`/api/mesh?c=_body`) when a spawn was seen and no undersuit is worn; "No armor worn",
no empty labels, Kit "Nothing carried"; the drawn figure is deleted
(owner saw it after a game patch, while the shapes were being made again): bare body first, pieces pop in, a note before that, `armormesh.warm` at start, "Loading name…" for names. New mock scene `bare`. Seen with the real body and head
from the game files in a test copy at 1920 and 1024. Not seen in game or on the tablet. Ordinary clothes are not drawn: someone in clothes sees the body in shorts (the log does name clothes, ports `Clothing_*`, `Hat_ItemPort`).

**2026-12-24, agent workflow tuned from measured use (owner; `docs/DECISIONS.md`); tooling only, nothing for players:** new `tools/dev.py look` (layout faults on every tab at four sizes, as text) and a
`researcher` agent; verifier, implementer, reviewer, `Explore` and `CLAUDE.md` adjusted. Tried the same day: `researcher` (one question, 9 tool calls, 43k tokens, under a minute; the COOL lamp notes in `docs/TELEMETRY.md`),
the reviewer (four real findings in `look`) and the verifier, still with its old text (found the damage card overflow). Not tried: a full check by the verifier with its new text. Next session: check whether `Explore` gets used and whether page lanes stopped writing their own screenshot scripts.

**2026-12-24, Damage card (owner); committed, not released:** on the On foot tab the Damage and Drug level cards moved from the right column (cut off there) to the left, under the surroundings.
The first version still overflowed with a real drug level plus hits (found by the verifier); now both cards shrink to the essentials when they show together. Measured over the whole `fight` scene: 0 px over at 1920x1080,
1600x870 and 1366x768. Not seen on the tablet or in game.

**2026-12-24, documentation review (owner: "review the current project and ensure documentation is fully updated"); not released, nothing in the app changed except one tooltip.**
`AGENTS.md`, README, PRIVACY, START-HERE and CONTRIBUTING were checked against the code; the other documents only by header, named paths and stale terms. Found and fixed: guidelines 3 to 12 and the config-file part of rule 2 had been deleted by accident on 2026-12-22 (commit `15ec9ea`,
with rule 13); they are back in `AGENTS.md` section 2, and a test now guards the numbers. Corrected: saved keys, page frame, tray and release steps in `AGENTS.md`; README, START-HERE
and PRIVACY (what is read and written, CIG's API is documented now); README screenshots retaken from the mock. Verified: tests and the screenshots by eye. Not checked: claims that need the game, every line of the reference and history files.

**Released in v0.7.4 (2026-12-23): setup guide** (owner approved the concept, `local/onboarding/concept.html`). First run on each device, reopened from Help or Settings; nine steps on the PC, seven on a tablet; new `cockpit/qr.py`, `tests/test_setup_guide.py`, saved key `setup`; the mock marks it seen (`--set setup=null` shows it). Verified: tests, review, and in the browser against the mock at 1366, 820 and 390. **Not verified:** a real phone scanning the QR code, a real tablet, the app window, the passphrase and missing-folder steps with a real game.

**State (2026-12-23):** `v0.7.4` is the latest release (setup guide, RRR reminder 1 s; its QR code, a real tablet and the live game are not tried. Before it `v0.7.3`: fix for non-English Windows; before it `v0.7.2`: the 3D armor starts facing you; before it `v0.7.1`: Flight tab around a 3D ship, 3D armor, On foot kit list; before it `v0.7.0`: one layout on every tab; before it `v0.6.13`: ship combat, Industry, HUD Manager filters, tablet touch, HUD from a tablet, altitude steadying).

**Handover (2026-12-24):** everything up to `v0.7.4` is pushed and released; the documentation review after it is pushed, not released. No work is in progress. Since `v0.7.0`: the Flight tab is built
around a 3D ship, the On foot figure is the worn armor in 3D (`docs/ARMOR3D_CONTRACT.md`), the kit is a list, and two faults on other PCs
are fixed (`tests/test_portability.py`). The owner is starting to share the app with their org, so expect reports from other PCs: ask for
the Windows version, language and game folder. Their own running copy may be older than the release (they chose not to rebuild).
The share image is kept in `local/ad/` (untracked). Older detail: `docs/PROGRESS_ARCHIVE.md`, `CHANGELOG.md`.

**2026-12-23, owner:** RRR reminder delay 5 s to 1 s after the game's landed flag (not seen in game; how late the game sets that flag is not measured).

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
5. Page, found 2026-12-22 and not fixed: the bottom status strip is cut off at 1024 px and at phone width when its fields are filled; at 820 px the alert banner covers the sub-tabs. When fixed, take them off the known lists in `.claude/agents/verifier.md` and `KNOWN` in `tools/look.py`.
   Found 2026-12-24 by `tools/dev.py look`: On foot on a 1024x768 touch screen the right column (contract, kit, events) is up to about 86 px too tall; it scrolls, with a thin scrollbar since 2026-12-24; Silence alarm is 31 px high there; sub-tab buttons are 31 px wide at 390.
6. Research only, notes in the archive (search "3D ship models" and "a map in the dashboard"): 3D models on the Hangar tab (Flight has them), a map. A social relay idea is in the archive (its plan file is not in the repository).
7. Refinery (researched 2026-12-23, not asked for): `Game.log` names only finished orders (station, count, time), so a "ready" row could be
   added from that notice; ores, quantity, cost and duration are in no file searched.
8. Smaller ideas: keybind conflict warnings, more overlay alerts, what the COOL light means, a visor-style foot layout for the HUD, a unit test for `hitTrack`, bigger tablet buttons in Systems.

## Open items and not verified in game

- 3D ship and armor: not reported from the tablet or in game; only some ships rendered and looked at; other ships, ground vehicles and female
  body are unchecked. The drawn fallback figure has the left limbs on screen left, the 3D figure faces you. Loadout is the factory one.
- The README screenshots (`docs/img/`, 2026-12-24) come from the mock, so the ship and armor are blocks; real ones would need the owner's game files and OK.
- Portability: never run on a second PC (clean install, other scaling, weak graphics card).
- **Nothing** for FPS, ship combat, Industry, altitude steadying or tablet behaviour has been verified on the real game or tablet (tests, mock and, for some, real logs only).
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
- Any tab on a real tablet; MFD drag by touch; Launch game with the real RSI Launcher; an app update installing while the game runs.

## Practical notes

- Builds: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/build.ps1` with the owner's app closed (`Get-Process mobiCockpit`); if `dist\` is locked by something unseen see `AGENTS.md` section 11.
- `p4kx-catalog.markers.json` (about 11 GB, CIG data) and `local/` stay untracked; delete scratch copies of game text.
- Two Claude sessions sometimes work in this folder: read `git status` before you commit and leave out what is not yours.

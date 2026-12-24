# Progress

Live status and open work, kept short on purpose: every session reads it whole (a test caps it at 16,000 characters). Rules and how to work: `AGENTS.md`. Why things are as they are: `docs/DECISIONS.md`. Everything older: `docs/PROGRESS_ARCHIVE.md` (search it, do not read it whole).
Update this file in the same commit as any change (Handover protocol, `AGENTS.md` section 3).

## Next action (the next session starts here; rewrite this after every commit)

**Released in v0.7.5 (2026-12-24; the owner tried the build in game and said "Works, release it"):** On foot shows the game's standard male body when no armor is worn and the drawn figure is deleted for good (it came back after every
game patch while the shapes were made again): bare body first, each piece when it is ready, a short note before that (`armormesh.warm`, `docs/ARMOR3D_CONTRACT.md`, mock scene `bare`); the Damage and Drug level cards sit under the surroundings
and fit. Not reported separately: which steps the owner tried, the tablet, the Damage card in a real fight. Ordinary clothes are not drawn: someone in clothes sees the body in shorts (the log names clothes, ports `Clothing_*`, `Hat_ItemPort`); offered, not asked for.

**Tooling since v0.7.4 (not for players; details in the archive and `docs/DECISIONS.md`):** documentation review with guidelines 3 to 12 restored; `tools/dev.py look`; the `researcher` agent. Next session: check whether `Explore` gets used,
whether page lanes stopped writing their own screenshot scripts, and how the verifier does a full check with its new text.

**State (2026-12-24):** `v0.7.5` is the latest release; everything is committed and pushed, no work is in progress. `v0.7.4` before it: setup guide (its QR code, a real tablet and the first-run steps with a real game are not tried), RRR reminder 1 s after landing (not seen in game).
Since `v0.7.0`: the Flight tab is built
around a 3D ship, the On foot figure is the worn armor in 3D (`docs/ARMOR3D_CONTRACT.md`), the kit is a list, and two faults on other PCs
are fixed (`tests/test_portability.py`). The owner is starting to share the app with their org, so expect reports from other PCs: ask for
the Windows version, language and game folder. Their own running copy may be older than the release (they chose not to rebuild).
The share image is kept in `local/ad/` (untracked). Older detail: `docs/PROGRESS_ARCHIVE.md`, `CHANGELOG.md`.

- **Interface localization (branch `ru-localization`, rebased onto `origin/main` 4c6348d / Release 0.7.5, 2026-12-24):** flat English/Russian catalogs in `cockpit/locales` (1,270 keys), header Auto/English/Русский selector saved per browser in `localStorage` key `dash-lang`, `tr()` + DOM phrase pass in the page, Python `i18n.tr` for tray/splash/startup messages, `/locales/<name>.json` served by `web.py`, resources added to `tools/build.ps1`, tests in `tests/test_i18n.py`, guide in `docs/LOCALIZATION.md`. Covered upstream 0.7.5 additions: Setup guide/walkthrough, 3D On foot person and 3D ship hints, Damage and Drug level cards, kit/missing list, new alert titles and labels. Verified: `tests/test_i18n.py`, `tests/test_docs.py`, `node --check` on the page script, headless Edge mock probe of the setup guide (all steps/tour), all tabs, alert dialogs, Help and Settings in Russian. Not verified: native WebView2/tray, packaged build, real game/tablet, mock `bare` scene probe. Native in-game HUD text, backend alert sentences/parameter labels and game data remain English. Not pushed or released.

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

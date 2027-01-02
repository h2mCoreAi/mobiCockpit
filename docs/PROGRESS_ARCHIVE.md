# Progress archive

History only: `docs/PROGRESS.md` as it was on 2026-12-22, moved here word for word. Do not read this file whole; search it (`grep -n "<word>" docs/PROGRESS_ARCHIVE.md | cut -c1-300`). "Next action", "uncommitted" and test counts in here are out of date. When `docs/PROGRESS.md` gets too long, its older entries are added under the next heading.

**mobiCockpit no longer uses StarStrings (2026-12-22).** Entries here that name it are history; see `docs/TEXTPACK_PLAN.md`.

## Moved from PROGRESS.md for room (2027-01-01, handoff trimmed): the handoff and Next action after the Deck's reactive keys

### Current Handoff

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

### Next action (the next session starts here; rewrite this after every commit)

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

## Moved from PROGRESS.md for room (2027-01-01): the state at v0.7.17 and releases v0.7.8 to v0.7.17

**On `main`:** `v0.7.17` is released; StarStrings as the text pack's base waits for the owner's test in game and a release. Session start fetches, looks at what is incoming, pulls `main` when the tree is clean and checks `docs/ISSUES.md`; no tests for that. A new Worker secret must be deployed, not only saved. The live radar check is not separately reported.

**Released in v0.7.8 (2026-12-26, owner: "Release 0.7.8"):** the zip updates itself and the installer is gone. Not tried: a player's unzipped copy updating from 0.7.8 to a later release.

**Released in v0.7.9 (2026-12-26, owner: "Release 0.7.9"):** the window fix for downloaded zips (found by the owner trying the 0.7.8 zip).

**Released in v0.7.10 (2026-12-26, owner: "make sure we're fully commited, pushed, and released"):** gauge colors at the alert limits (`CHANGELOG.md`). Released without an owner test of the build.

**Released in v0.7.11 (2026-12-27; the owner tried each test build and said "Good, release it"):** the UI revamp: HUD Manager breaker panel, overlay "Show" choice, paged MFD, Hangar list, the other tabs without cards (`CHANGELOG.md`). A scrollbar fix (an empty strip at the right edge) came after the owner's test and was seen only in the browser.

**Released in v0.7.12 (2026-12-27; the owner tried the test build and said "Works, release it"):** hotkey-only contracts drawer with its own Setup window, three hotkey groups (`CHANGELOG.md`, `docs/DECISIONS.md`).

**Released in v0.7.13 (2026-12-27; the owner tried the test build and said "Works, release it"):** the contracts drawer works without the In-game HUD (`CHANGELOG.md`, `docs/DECISIONS.md`).

**Released in v0.7.14 (2026-12-27; the owner tried it in the real game and said "Works, release it"):** new players are told to switch on the game's telemetry (setup guide, banner, README, START-HERE; `CHANGELOG.md`).

**Released in v0.7.15 (2026-12-27; the owner tried two test builds and said "Works, release it"):** bigger small labels on Flight, and on a tablet the page no longer resizes between button groups (`CHANGELOG.md`).

**Released in v0.7.16 (2026-12-27; the owner tried the test build and said "Works, release it"):** short tray menu, tablet access switched in Settings (`CHANGELOG.md`, `docs/DECISIONS.md`).

**Released in v0.7.17 (2026-12-28; the owner tried the test build and said "Works, release it"):** alarm and timer in the clock window, missile and hit warnings split, relaxed arms and carried weapons on the 3D figure (`CHANGELOG.md`, `docs/DECISIONS.md`).

## Moved from PROGRESS.md for room (2026-12-31): releases v0.7.5 to v0.7.7

**Released in v0.7.5 (2026-12-24; the owner tried the build in game and said "Works, release it"):** On foot shows the game's standard male body when no armor is worn and the drawn figure is deleted for good (it came back after every
game patch while the shapes were made again): bare body first, each piece when it is ready, a short note before that (`armormesh.warm`, `docs/ARMOR3D_CONTRACT.md`, mock scene `bare`); the Damage and Drug level cards sit under the surroundings
and fit. Not reported separately: which steps the owner tried, the tablet, the Damage card in a real fight. Ordinary clothes are not drawn: someone in clothes sees the body in shorts (the log names clothes, ports `Clothing_*`, `Hat_ItemPort`); offered, not asked for.

**Released in v0.7.6 (2026-12-26; the owner tried the test build and said "It works, release"):** touch layout for tablets and wide strips with Display settings, the in-app Feedback button, layout and altitude fixes, the stricter text pack check, no byline (`CHANGELOG.md`). Not separately reported: the tablet, the radar altitude in game.

**Released in v0.7.7 (2026-12-26; the owner tried the test build, said it works, and later "release"):** the best-practices audit, batches A to J (`CHANGELOG.md`). The Size change came after the owner's test and was seen only in the browser on the mock.

## Moved from PROGRESS.md at the v0.7.5 release (2026-12-24)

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
`AGENTS.md`, README, PRIVACY, START-HERE and CONTRIBUTING were checked against the code; the other documents only by header, named paths and stale terms. Found and fixed: guidelines 3 to 12 and the config-file part of rule 2 had been deleted by accident on 2026-12-22 (commit `6374f10`,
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

## Moved from PROGRESS.md at the handover (2026-12-23, after v0.7.3)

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

### Released in v0.7.1 (2026-12-23)

3D ship (with loadout parts, large ships too) and 3D armor from the player's own game files, the On foot clean-up and kit list, throttle bar only when seated. The owner had the build running; tablet and in-game checks are not reported. CIG not asked (`docs/DECISIONS.md`).

### Released in v0.7.0 (2026-12-23)

One page frame on every tab, new README and screenshots. Checked in the mock only (touch emulated); the owner saw the local build. Version 0.7.0 on the owner's word.

### Released in v0.6.13 (2026-12-23): what was and was not verified

- Released on the owner's word after they used the build on their PC and tablet. Tests, mock and, for some parts, real logs; the items under "Open items and not verified in game" still apply.

### Released in v0.6.12 (2026-12-22): what was and was not verified

Tests and the mock for all of it; the location box, the restricted area fix, the FPS warnings, combat HUD line, loadout, recap and drug warning are not confirmed in a fight or by the owner on screen.

- **FPS combat research (2026-12-22, owner):** ranked proposals in `docs/FPS_AUDIT.md`; nothing built, waiting for the owner's pick.

- **FPS additions, all seven (2026-12-22, owner "Build all seven"):** `docs/FPS_CONTRACT.md`; `gamelog.py` (injuries, kit, area, crime), new `fpsitems.py` (item facts from `Data.p4k`), seven alerts, On foot visor. Reviewed; checked in mock and tests; the data lane ran it against the real log and game files. **Not verified:** in game. To test there: whether a used med pen or grenade, a reload, a new injury and leaving a restricted area are logged; whether armour values match; new alert sounds play from the page (PC window clicked once).

- **HUD location box (2026-12-22, owner):** fixed-width window right of the strip (`render_place`, setting `place`). Checked by rendering and tests; not seen on screen.

- **Restricted area stuck (2026-12-23, owner, Lorville):** "Restricted Area ... relocated" notices mean you are now outside; only "Restricted Area - ..." entries set the state. Found in the owner's log; not yet seen fixed in game.

- **Competitive FPS additions (2026-12-23, owner; docs/FPS2_CONTRACT.md):** combat HUD line, saved loadout, death recap, drug warning. Tests and mock only; none seen in game.

- **Check log (2026-12-23, owner: verify without asking them):** `logs/checks.log` (cockpit/checklog.py, listed in docs/ARCHITECTURE.md). Spare magazine counts read the kit's `spare` field (fixed after the first launch). After a session, read it beside Game.log to verify kit counts, spare mags, combat line, recap, drug level.

- **Check log in the test run (2026-12-23, owner):** a full `tools/dev.py test` (or `dev.py log`) reports the last 24 h of checks.log: alerts raised, unknown counts, a death without recap, drug level without warning, flapping. Information only. CLAUDE.md step 8 says so (owner approved).

### Released in v0.6.11 (2026-12-22): what was and was not verified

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
- **Altitude warning rebuilt (2026-12-22, owner):** `cockpit/altitude.py`, Altitude box dialog, HUD line, overlay window; arms after climbing to the Warning height. Verified: tests, the dialog and cockpit word in the mock, the real overlay window from a script (show, click-through, drag spot, hide). **Not verified:** the real game, the sound by ear, the HUD line on the real HUD, a tablet, the packaged app. Then (owner): the Altitude box shows radar height only (sea level, labelled, without radar) and the overlay's opacity is a slider in the dialog (a right-click version was tried first; the owner did not like it). Then (owner): no Move toggle; the overlay drags and resizes while the dialog is open (not tried with a real mouse). `dist` rebuilt with both for the owner's test. Owner then found tray Quit leaving the process alive (only the tray thread left): fixed by closing off the tray thread (`app.py` quit_all/close_all). Seen once on the owner's PC, not reproducible on demand (16 test quits passed before the fix). The a50f73a build had a blank dashboard (a misplaced comment broke the page script); fixed, and the tests now syntax-check the page.
- **Own text pack only (2026-12-22, owner):** the downloaded community text file and its updater are removed (`cockpit/gamefiles.py` holds what was shared); new pack rules (illegal `[!]`, "X (Raw)", ace chance, scan signatures); build 13 s to 5 s (faster archive lookup and database reads, output identical for the old rules); fixes for a leftover PTU folder and per-channel errors; "Use the game's own text" button. Verified: tests, builds against the real `Data.p4k` into a scratch folder. **Not verified:** anything written to the real game folder, the new tags in the game, a tablet.
- **StarStrings is no longer used** (owner, 2026-12-22): old history left as written; the reference link to its repository is in `docs/TEXTPACK_PLAN.md`.
- **Server tab colors (2026-12-22):** ok / amber / red on ping, loss, server fps and frame time, your fps and frame times, video memory (levels in `docs/DECISIONS.md`). Seen in the mock with good and forced bad values; not seen on the real game. The owner's running build does not have it yet.
- **Clear all deaths tells the truth (2026-12-22):** if `deaths.json` cannot be written, nothing is forgotten and the dialog says so (`DeathLog.act`); tests now cover the route, including the refusal for a LAN device. Checked in the mock and tests; not on a real failing disk.

- **Agent workflow rebuilt (2026-12-22, owner request; tools and docs only):** `tools/dev.py` (parallel tests, mock start/stop, page map, `AGENTS.md` by section) and `tests/test_dev.py`; the subagent files rewritten, an `Explore` agent added, `CLAUDE.md` tiers changed, this file split from its archive. Reasons and numbers: `docs/DECISIONS.md`, 2026-12-22. Tried on real jobs (the Clear all fix): the new reviewer (found a real timing bug) and the new verifier. Not tried: the new implementer. The owner keeps auto-compact at 400k (a 1M window was found to work against the savings).
- **`6e4e745` Server sub-tab (2026-12-21):** Ops > Server (tab id `server`, `#srvv`) with every server and debug figure the game sends (paths 9.1 to 9.9, 9.5.x) plus the Game.log data; the On foot visor lost its loadout panel; footnotes removed. Not checked on the real game: universe time, video memory, data rates.
- **`d438eb9` Tabs, Loadout, visor shell (2026-12-21):** tab groups (`TGROUPS`: Flight = Cockpit and MFD; Ops = Activity, Hangar, Server, Options, Debug); the Vehicle drawer became the Loadout drawer with the game's item names (`cockpit/shipnames.py` items, `/api/shipnames?k=item`; every class in the live Game.log resolved); Hangar maker drop-down, Size and Columns; Deaths "Clear all" (`POST /api/deaths`); visor-shell CSS. Not checked: a real Clear all, tablet layout of On foot and Flight.
- **`edb126d`, `0411b98` (2026-12-20):** glass panels on MFD, Missions, Activity, Hangar and the drawers; the HUD contracts drawer in the visor style. Not seen on the real HUD window.

## Entries moved here later (newest first)

(none yet)

## The old PROGRESS.md, 2026-12-22


Status and open work. Read `AGENTS.md` first (rules, architecture, commands). Rationale for choices:
`docs/DECISIONS.md`. HUD research and design: `docs/HUD.md`. API and log facts: `docs/TELEMETRY.md`, `docs/GAMELOG.md`.
Update this file in the same commit as any change (see "Handover protocol" in `AGENTS.md`).


### To do (owner's list, 2026-12-19; the colour list below is DONE and kept as the record; open work is under Next action)

- **Manufacturer colours, one maker at a time from in-game MFD screenshots** (the owner is analysing more; the HUD and the page share one table, `cockpit/makers.py`, since 2026-12-19; the page fetches `/api/makers`). Tumbril done (`#e77b4a` / `#7cecfd`).
  - **Anvil (applied 2026-12-19):** primary `#8fe9dc` (aqua-mint; measured glow `#aaf2e9`, main UI `#85d2d2`), secondary `#3f9a9a` (mid teal; the screen body measured `#285a5b`, too dark for the HUD outline and dividers). Now `#8be07a` / `#3f5243`.
  - **Aegis (applied 2026-12-19):** primary `#9de1ed` (the measured screen glow), secondary `#c2384d` (the red trim). Now `#8fd8ff` / `#3d5a73`. Measured: screen body `#406473` (not used), glow peaks `#ccfcfc`; the red is hardware trim, chosen deliberately for the HUD outline, dividers and clock icon.
  - **Argo (applied 2026-12-19):** now `#ff9a3c` / `#2f353b`. The screen is red-orange (text `#ea4e33`, peaks `#fc543c`) with yellow highlight buttons (`#eccc51`) and dim red body (`#8b2f1f`). Agreed, re-measured with the brighter half: primary `#f65c3f`, secondary `#ffd761` (first values were `#ee5638` / `#eccc51`).
  - **Consolidated Outland (applied 2026-12-19):** now `#f2f6fa` / `#35b5e5` (white and blue, matching the hull). The screen is cyan (`#7ee2e8`, peaks `#54e4fc`) on a teal body (`#2e4e58`) inside a silver bezel (`#949da3`), with small yellow tab highlights. Agreed: primary `#7ee2e8`, secondary `#949da3`. Note: Anvil, Aegis and Consolidated Outland screens are all the same cyan-teal, so on the HUD only the secondary tells them apart (teal, red, silver).
  - **Crusader (applied 2026-12-19):** now `#4e6bff` / `#f0f4f8` (violet-blue and white). The screen is azure (glow `#4fb7e9`, peaks `#6cccfc`) with deeper blue outlines (`#1c73a4`), a navy body (`#0f3249`) and white text (`#e2eaed`). Agreed, re-measured with the brighter half: primary `#6cd0f7`, secondary `#f5fcfd` (first values were `#4fb7e9` / `#e2eaed`) (white, nearly what it is now).
  - **Drake (applied 2026-12-19):** now `#e86a24` / `#3b3d38`. The screens are amber (`#cc8118`, peaks near `#e5a247`) on a dark amber body (`#62340e`); the hull is blue-grey steel (`#4b5562`) and the panel indicator lights are cream (`#ece4c0`). Agreed: primary `#d98a1c`, secondary `#ece4c0`. Alternative secondary: the steel `#4b5562` (true to the hull, but dim on the HUD outline).
  - **MISC (applied 2026-12-19, revised after the owner's second screenshots):** now `#3b74c4` / `#c5d1dd` (blue and light grey; these came from the old table, not the screens). Measured: teal `#4ce9da` (numbers, bars, buttons), yellow `#e4cc84` (headings, peaks `#efda5a`), dark olive-brown body `#494136` (too dark for the HUD outline). Agreed, re-measured with the brighter half: primary `#6af3e7`, secondary `#f0db72` (first values were `#4ce9da` / `#e4cc84`).
  - **Mirai (applied 2026-12-19):** now `#5c54ff` / `#ff4d79` (violet and pink-red). The screens are bright sky-cyan (`#44c8f5`, peaks `#54e4fc`) on deep navy (`#0c1c4a`), with a magenta bezel trim (`#db4897`) and red toggles (`#e6435f`). The all-pixels average `#44c8f5` read dark; the brighter half is `#55e3fc`. Agreed: primary `#55e3fc`, secondary `#db4897`.
  - **RSI (applied 2026-12-19):** now `#4f9cff` / `#e6ecf2` (blue and pale grey). The screens are white text and outlines (`#e4edfd`; brighter half `#f6f9fe`) on a charcoal body (`#232125`) with orange highlights (`#f39e3c`; brighter half `#feab48`: the selected tab, OFFLINE, CPLD/ESP, the cursor bars) and a few red toggles (`#ec5841`). Agreed (brighter-half values): primary `#f6f9fe`, secondary `#feab48`.
  - **RSI, revised 2026-12-19 after the owner saw the HUD:** the orange secondary made the whole bar read orange (the HUD draws the outline, dividers and clock icon in the secondary). Now primary `#f7fbfe` (white text) and secondary `#8585a4` (the blue-grey lavender of the screen's panels and bars, measured from a third screenshot); orange is only a small accent on the real screen.
  - Other makers (Origin, Banu, Esperia, Kruger, Greycat, Aopoa, Vanduul, Gatac, Xi'an): the owner has no screenshots ("these are all the manufacturers I have"), so they keep the 2026-12-16 values.
  - **Applied 2026-12-19:** all of the above are in `cockpit/makers.py`; this list is done.

### Next action (the next session starts here; rewrite this after every commit)

**Committed 2026-12-19 as `231be85`, released in `v0.6.7`:** the On foot visor's centre fill (location breadcrumb, contract line, 60 s vitals trace, last-5-hits list limited to 10 minutes) and five on-foot tap buttons (`actions.BUTTONS` group `foot`: Helmet with an amber ! badge, Flashlight, Visor wipe, MobiGlas, Star map; rule 1 exception extended, DECISIONS entry written, buttons off by default). All twenty-four test files pass; verifier and reviewer found no blockers on the mock (`--mock-scene fight`, buttons on) at 1920x1080, 1024x768, 820x1180, 390x844. Probed live: the game lists those five on-foot actions and no combat ones. **Not checked:** a real press in the game (helmet, flashlight, visor wipe, MobiGlas, star map), a tablet, the live CrimeStat / game mode / lag chip. Next session: rebuild `dist\` for the owner's test (`dist\` holds `2e7eb62`, not this work). Reviewer nits left: the trace freezes (does not scroll) with no new samples; a canvas resize blanks it up to 0.5 s.

**After v0.6.7 (released in v0.6.8, owner asked 2026-12-19):** the On foot tracked contract is a card in the middle of the visor (title, giver, wrapped objective, progress bar, time left) with the last events (Downed, Respawn, vitals warnings; 5 items, 3 minutes, newest first) under it; the empty bottom-left grid cell is gone (the left gauges column now spans two rows). Checked on `--mock-scene fight` at 1024 px only; not seen at 1920 or on the live game. a short tick sounds when a ship or on-foot button is tapped (low note if refused; `tapSound`/`tapFail`, follows the Sound button) and the foot breadcrumb no longer repeats the jurisdiction. The owner asked for lit toggle states on Helmet and Flashlight: NOT possible, the telemetry (SDK 5.0.4 protos and the live stream, checked 2026-12-19) has no helmet or flashlight field and the game lists only `toggleEquipHelmet` and `toggle_flashlight` (no on/off actions), so they stay plain taps; an "assumed from taps" lamp was offered and advised against. Checked: tests and a JS syntax check; the sound not yet heard by the owner.

**Server sub-tab, no loadout on On foot, footnotes removed (2026-12-21, Standard, owner request):** Ops gained the Server sub-tab (internal tab id `server`, section `#srvv` holding the old `#dbg-srv` card, no longer inside Debug); the card now also shows data in/out, server frame time min to max and hitches, your fps, frame time, main/render thread, GPU time, VRAM (paths 9.5.1 to 9.5.9 of `game.debug`, from CIG's `types.proto`), game state and mode, universe time, build date and session environment. The On foot visor lost its loadout panel and `renderKit`; removed the footnotes (drawer note, Server note, Hangar explanation line). Page only, tests pass; checked in the mock (Server sub-tab). Not checked against the real game: universe time, VRAM and data-rate values (the mock sends its own numbers).

**Tabs, Loadout and visor shell (2026-12-20/21, Full tier, one writer, owner asked for seven things):** (1) the Vehicle drawer is now the Loadout drawer; `cockpit/dcb.py` `ship_facts(core, items)` also collects item text keys, `cockpit/shipnames.py` builds `items` (cache version 3, `lookup(classes, items=True)`, `/api/shipnames?k=item`), page `loadoutBuild`/`loLoadNames`; checked against the owner's real 5.0 files: 10,574 items, every class in the live Game.log resolved ("Arclight Pistol", "Venture Core Executive"); (2) Hangar: maker drop-down, Size S/M/L and Columns Auto/1-4 (`hgBarPaint`, keys `dash-hgsize`, `dash-hgcols`); (3) On foot: loadout panel in the middle (`.vz-lo`, order after the status word; the old bottom rows are gone, the action buttons stay and the kit box hides when none is shown); (4) Deaths card Clear all: `DeathLog.clear()`, `POST /api/deaths {"clear": true}`, dialog `#clrdlg`; (5) MFD is a sub-tab of Flight; (6) new tab Ops with Activity, Hangar, Options, Debug (`TGROUPS`, `#subtabs`; internal ids unchanged); (7) visor shell CSS (last block of `<style>`). Tests: new cases in `test_shipnames.py` and `test_deaths.py`; all 27 files pass. Checked in the built-in browser (mock, 1400x850 and 820x1180): On foot with 12 loadout tiles and real names, Ops sub-tabs, Flight sub-tabs, Hangar, Debug, Options, the clear dialog. NOT checked: the real game's loadout beyond the names, a real clear on real data (endpoint answered {"ok": true}), tablet layout of On foot and the Flight cockpit, window corner brackets on a real tablet. Not built: a spec for what "clear everything" covers beyond the death log (only deaths are cleared; the Activity feed is live and in memory).

**After v0.6.8 (unreleased, owner asked 2026-12-20):** the On foot top bar shows the same ping / loss / server pill as Flight (same limits), and LINK UNSTABLE joins the centre word. A Drug level box on the right edge (`drugTrack`, called every frame like `hitTrack`) follows the a third-party dashboard method: the one telemetry field `6.1.10` (0 to 3) as a three-step meter with advice and a log of changes; that dashboard reads only that field too, so nothing new is read from the game. How long a level lasted is counted by the page. INTOXICATED and OVERDOSED also show as the centre word. Checked on `--mock-scene fight` at 1100 px only; not checked on the real game or a tablet.

**Helmet lamp (2026-12-20, unreleased):** `GameTracker.helmet()` (`cockpit/gamelog.py`, in the snapshot as `helmet`) follows the entity last seen on `Armor_Helmet`: still there = on, moved to another port (a hand) = off, unknown until seen. The On foot Helmet button is lit when on. Unit-tested; the page was checked with injected states on the mock only; NOT yet checked against a real helmet toggle in the game. Flashlight still has no known source.

**Start here (2026-12-20, after release `v0.6.9`; owner said "commit - push - release" after testing the build):** `v0.6.9` holds the Options tab (the game's six sub-tabs; Game Settings and Comms, FOIP, VR & Head Tracking with the owner's chosen options, editable only while the game is closed, with backup and restore; Keybindings moved in), the Flight pull-up / RRR / Flight ready items and tablet fixes, and the HUD RRR strip. Run the Start-here checks in `AGENTS.md` section 0, confirm `tools/verify_release.py v0.6.9` says DELIVERED, then wait for the owner's pick. Next likely: the Graphics, Audio and Controls option lists (the owner pastes them), editing `actionmaps.xml`, the simulated key buttons (rule 1, approved not built). Not checked on the real game: a real save from the Options tab, the game writing attributes.xml (when?), the HUD RRR strip, the Flight pull-up and RRR items. Earlier text: nothing is half-done and the tree is clean. (From v0.6.8:) Run the Start-here checks in `AGENTS.md` section 0, confirm `tools/verify_release.py v0.6.8` says DELIVERED, then wait for the owner's pick. Open checks nobody has made on the real game: a real press of the five on-foot buttons (Helmet, Flashlight, Visor wipe, MobiGlas, Star map) and of the ship buttons; CrimeStat (`6.2.8`), game mode (`9.3`), pause-menu state (`9.2`) and the LAG chip (`9.5.x`, needs the game's Debug Info on); a real hit, downed and death for `hitTrack`; the kit row against a real Game.log loadout (pens and grenades are only "carried at spawn"); the visor on a tablet. Ideas not built: a visor-style foot layout for the in-game HUD (`hud.py`), a unit test for `hitTrack`. Push, tag and release only on the owner's word (H4).
Push, tag and release only on the owner's word (H4). The Flight visor and the other Flight items under "Built after v0.6.6" are still unverified against the real game (button presses, lit states, missile warning).

**State (2026-12-20): `v0.6.8` is released (the owner's word; tag `v0.6.8`; delivery is proved by `tools/verify_release.py v0.6.8` printing DELIVERED: check it before saying so). It contains the Flight tab as a pilot visor (link readout, tapes, one word that matters, tabbed button groups) and the tap tick; 0.6.7 held the Flight cockpit grid, ship buttons and the On foot visor. The text below about 0.6.6 and 0.6.7 is history.** Everything is pushed (`origin/main` equals HEAD), tree clean, all twenty-four test files pass, `tools/release_check.py` says nothing is waiting. `dist\` holds the build of `a146f29` the owner tested. It works with Star Citizen 5.0.205 (telemetry passphrase), reads the game's location, server and contract data, shows ground vehicles, shares one maker colour table, and adds three things this session:
- **Own text pack (rule 13a, Settings > General > Text pack, off by default):** `cockpit/textpack.py` builds the game's English text on the player's PC from `Data.p4k` (vanilla `global.ini` plus the database `Game2.dcb`, read by our own `cockpit/dcb.py`): item names, missile and multitool names, contract titles (`[100/260 Rep] [BP]`, optional `[Flight]`/`[Land]`), contract descriptions. `cockpit/textapply.py` applies and restores it (backup, note file, refuses while the game runs, one writer with the StarStrings updater). `/api/textpack`. About 14 s for a full build; all options off reproduces the vanilla file byte for byte; item names match StarStrings 460 of 460, contract titles 834 of 911. Details: `docs/STARSTRINGS_OWN_PLAN.md`, `docs/DCB_SPIKE.md`.
- **Missions range line:** `cockpit/contractinfo.py` + `/api/contractinfo` + a line under each Missions contract (mode word, reputation range, item reward such as MG Scrip, cooldown, blueprints, rank). Contracts are matched by displayed title because the Game.log gives no contract id; 73% of the owner's 1,674 accepted contracts get a line.
- **Flight/Land tag:** `contract_mode` in `textpack.py`, a guess from the contract's generator and template names (regexes `_LAND_*`, `_FLIGHT_*`), left blank when unsure: about 695 of 3,380 contracts stay untagged on purpose (patrols, escorts, plain couriers). The owner confirmed it works in game; it is not validated against every contract.

**Built after v0.6.6 (2026-12-19, all committed and pushed: `4adb97d`, `46113ea`, `0f61594`; decision entries in `docs/DECISIONS.md`; the `[Unreleased]` changelog has the player-facing text):**
- **Probe result (read-only, the owner's live 5.0.205 game on port 50051):** `ListTriggerableActions` returns 191 actions and NONE for countermeasures, missiles or weapon fire (CIG's own Stream Deck plugin snapshot lists the same plus two push-to-talk). So no tap-to-launch decoy exists. A press needs Game Telemetry Actions switched on in the game's Options; the list call works either way.
- **Ship buttons (rule 1 exception):** `cockpit/actions.py` (`BUTTONS`: 54 tap-only flying actions: power, master mode, seat modes, flight computer, gear/transform/VTOL, lights/doors/locks, weapon aiming options, radar ping/scan/focus/hail, quantum drive, docking/ATC), `/api/action`, `tests/test_actions.py` (9 tests, fake transport), Settings > General (off by default; the tablet needs its own tick). Never sent: eject, self-destruct, emergency exit, remote turrets, mining, salvage, emotes. Each press must also be in the game's own list and is logged (name and result) in actions.log. **Never pressed against the real game yet** (only the list call was made live).
- **Options: internal name line removed (2026-12-21, Quick, owner request):** the small blue line under each label (attribute name and console variable) is no longer drawn; it is in the label's hover text.
- **Glass panels on the other tabs (2026-12-20, Full tier, one writer, owner: make MFD, Missions, Activity, Hangar and the Vehicle and Contracts drawers more like the visors, not identical):** one CSS block at the end of `<style>` in `cockpit/static/index.html` ("Glass panels"): `#rail`, `#contracts`, `.card`/`.tl` on mfd/missions/log, `.hgc` get a gradient pane, reflection, scanlines and eight corner-bracket gradients (all in `background`, so scrolling panels keep them), an inset rim; captions get the spaced cyan style with a fading rule; `.mc` tiles are tinted by state; `.bar` and `.hg-bar` get tick marks; `.ct` mission cards get an edge glow and `ctBar()` (new, JS) draws a segmented progress bar in `contractCard` and `trackedCard`; activity rows get a hover. Checked in the browser on the mock at 1400x850 and 820x1180 (MFD, Missions, Activity, Hangar, Flight drawers folded and open); NOT seen on a real tablet or with real game data.
- **Contracts drawer restyled (2026-12-20, Standard, owner: "give the onscreen Contracts Drawer some aesthetics loving"):** `cockpit/hud.py` drawer section rewritten: `_drawer_shape` (gradient glass, reflection, scanlines, curved brackets, tab separator), `_card_layers` (cached card fills/borders with the accent edge), `_drawer_plan` (one layout pass used for the height and the drawing; fits cards under `DRAWER_MAX_H` 520, counts the rest), new font kind `semi` (Segoe UI Semibold). Same data, same handle size and API (`render_drawer`). Checked as rendered images (empty, 9 contracts, server block, left edge, 1x and 1.8x) and `tests/test_hud.py`; NOT yet seen on the real HUD window in the game.
- **Options > Comms, FOIP, VR & Head Tracking (2026-12-21, Standard, owner pasted the list):** `optionlist.py` gained `@ tab` lines (entries carry `tab`: game or comms; negative slider ranges parse) and 69 comms entries mapped to attribute names and checked against the owner's file values. Page: rows are filtered by `r.my.tab === osSub`, the group drop-down is rebuilt per tab. Not added: Microphone device and Faceware camera device (device ids, hashes). Guesses: Head tracking Source stores Tobii = 3 (confirmed), TrackIR/Faceware = 1 and HMD = 2 are guesses. Where the owner's list and the file disagree (Tobii FPS responsiveness, Faceware yaw dead zone, smoothing, position scale) the file wins and the entry carries a note; the Faceware smoothing and position scale may use a different menu scale. Enable FOIP stores -1 (default). Game telemetry is in the list but mobiCockpit needs it on.
- **Options sub-tabs (2026-12-21, Standard, owner request with a screenshot of the in-game menu):** Options has the game's six sub-tabs (`OS_SUBS`, `osSub`, `osSubApply()`, body `data-sub`): Game Settings (the chosen list), Graphics / Audio / Controls / Comms, FOIP, VR & Head Tracking (placeholders `#oss`), and Keybindings, which is the old Keybinds view `#kbv` moved in (the top-level Keybinds tab is gone from `TABS`; a saved `keys` tab maps to Options > Keybindings). Checked in the browser against the mock: tabs show/hide the right panel, 135 rows and the keybinds list load.
- **Options: typed slider values (2026-12-21, Quick, owner request):** each slider's number is now a text box: type an exact value, press Enter (or leave the box); it is clamped into the menu's range, the slider moves and the value saves with the usual backup. The slider's own step only snaps the thumb. Checked on the scratch copy: 3.25 saved exactly, 99 clamped to 5.
- **Options: aligned controls (2026-12-21, Quick, owner request):** each row's value cell is a fixed 330 px box with the selected text (Yes / No / the number) on the left and the switch, slider or drop-down flush right, so the controls form one column.
- **Options: the "Showing the 135 options you chose" line removed (2026-12-21, Quick, owner request).**
- **Options: in-game order is one option per line (2026-12-21, Quick, owner request):** the flat view uses a single column (`.osgrid.one`, 900 px wide); Grouped keeps the 3-column grid.
- **Options: order and group filter (2026-12-21, Quick, owner request):** the owner's list is in the game's own menu order, so the tab has two views (a drop-down: In-game order = one flat list, the default; Grouped by us = our 10 sections) and the group jump buttons were replaced by a group drop-down (All groups or one). The chips All / Changed by you / Still default / user.cfg stay. Checked in the browser against a mock (flat 135 rows, grouped 10 sections, Weapons filter 19).
- **Options list corrections (2026-12-21, Quick, owner checked the menu order):** Trap Threshold scale is x200 (in game 40 = stored 0.2); Missiles Can Loop is an inverted switch (stored 1 = No); drop-down choices can now carry their own stored numbers (`c:Name=2/Other=1`), used for Highlighting Mode (Interaction Mode = 2 confirmed by the file, Always = 1 is a guess to verify in game). Vibration, Driver range/deadzone, ESP dampening, nameplate and the rest: the file was right. `tests/test_optionlist.py` covers it.
- **Options: `?` markers removed (2026-12-21, Quick, owner request):** the amber `?` next to labels is no longer drawn; the notes stay in `cockpit/optionlist.py`. The tab always shows the value read from the player's own attributes.xml (the game's default where the file has no line).
- **Options: the owner's list (2026-12-21, Full tier):** the owner pasted the options they care about (menu wording, possible values, current value). `cockpit/optionlist.py` maps 135 of them to attribute names (checked against the owner's current values; disagreements carry a `?` note, they never block), with switch / drop-down (stored number = position in the list, confirmed on 9 options) / slider (range, step, scale) rules. The tab shows only these; `optionedit.change` enforces the real rules (`optionlist.check`). Not matched: Head bob enabled (no such attribute). Assumed: Print Toggle = Prone, Aim Down Sights Toggle = Hold Toggle Zoom, Cruise Mode = Sticky Throttle, last Driver look-ahead line = Forward. Not checked: a real save from the page (the game was running); tablet layout.
- **Options switches, range warning, HUD RRR (2026-12-21, Full tier, owner request):** options whose default and value are 0/1 are a switch (with a small more button for a typed number); `osFar()` in `index.html` asks before saving a number 10x off the default or of opposite sign (no hard ranges exist in the game's list). The HUD strip gets the RRR reminder: `hud.RrrReminder` (stateful, same rule as the Flight tab; armistice from `6.2.6.3` or the Game.log zone), `alerts(snap, cfg, now)` level 0 drawn in the accent colour, setting `rrr` (Settings HUD, tray). `tests/test_hud.py` covers it. Not checked on the real HUD window.
- **Options editing (2026-12-21, Full tier; owner: "Options editing"):** `cockpit/optionedit.py` is the one writer of `attributes.xml` / `user.cfg`: Settings tick `options_edit` (off), loopback only, refused while the game runs (looked at twice: before and right before the swap), one entry at a time with a read-back check that nothing else changed, dated `.bak` before every write (30 kept), one-click restore (itself backed up), options.log, secrets refused. Page: click a value (Save / Default / Cancel), banner turns green, restore buttons. `tests/test_optionedit.py` (the 26th test file). Verified on a scratch copy (hard-linked `Data.p4k`, copied attributes/user.cfg): one-line diff, restore byte-identical, real files untouched. Not done: `actionmaps.xml` editing, tablet layout check, Options editing in the real game folder.
- **Options tab (2026-12-21, committed `2479640`, Full tier; owner asked after wanting a searchable game Options menu):** read-only first. New `cockpit/gamesettings.py` (+ `tests/test_gamesettings.py`, the 25th test file), `GET /api/gamesettings` (`gamesettings` in `/api/app`), page tab `opts` ("Options", not poppable). Sources: the default options entry in `Data.p4k` (321 rows, CryXmlB, each with its console variable; console-only platform rows dropped), the player's `attributes.xml` (changed values only; 165 rows on the owner's PC) and `user.cfg`. Labels: normalised key match on `pause_`/`ui_` text keys (105 of 310 found; the game keeps no name-to-label list), otherwise the name split into words and the row says "(our guess)"; groups are our own prefix rules. Secrets (`pass|token|secret|auth|urn|hash|session|...`) are masked on the server so the value never leaves it; entitlement-id and QR-code rows are dropped. A banner always says Read only and whether the game is running (`starstrings.game_running`, cached 5 s). `keydefaults.Defaults` got `cache_name` and `what`; `keydefaults.VERSION` is now 2 (rebuilds both caches once). Checked in the mock against the owner's real files at 1400x900 (search, folded groups, hidden passphrase). Not checked: tablet layout, a build without `Data.p4k`, the owner's PTU folder. Next, on the owner's word: editing while the game is closed (backup, atomic write, one-click restore, refused while the game runs) and a decision-log entry for it.
- **Flight warning words (2026-12-20, `index.html` only):** the owner's tablet showed the quantum message and big words spilling behind the speed and altitude boxes (the middle cell is about 290 design px wide at tablet size). The quantum word is now `QUANTUM` with state, percent and ETA on the detail line; `.fv-word b` is 36 px (30 px when a word has over 8 letters, 26 px in a narrow container); measured every warning word against the cell at 1024x700. Not checked on the tablet itself.
- **Flight pull-up alert, RRR reminder, Flight ready pin (2026-12-20, committed `0ec2143`, `index.html` only):** the owner pointed at a third-party dashboard (all rights reserved: studied the behaviour only, no code or design copied). Pull-up: spaceship, not landed, not in quantum, gear not down, radar altitude 1-800 m, climb rate under -12 m/s and time to ground (radar/-vsi) under 4 s: `PULL UP` word plus a repeating `alarm()` every 1.6 s; also `LOW ALTITUDE` under 40 m at over 60 m/s. RRR: an armistice zone seen in the last 10 minutes arms it; 5 s after the ship lands the word `RRR REMINDER` shows (with hull and hydrogen when not full) until about 20 s, once per landing. Two chips in the lamp row switch them (`dash-lowfly`, `dash-rrr`, both default on). `v_flightready` moved from the Ship tab to a tall pinned button (rows 1-2, column 3); tab tip text became a tooltip; Flight design height 900 to 920, fuel bars 70 px, tabs 48 px so the left column fits. Checked by injecting fields in the mock (pull up, slow descent, gear down, low and fast, high, landed, RRR timing, toggle off) and at 1500x900 and 1024x700. Not checked: real radar altitude/climb-rate values (unknown whether radar altitude is absent in space), real landing detection, the sound. 
- **Flight tablet fix (2026-12-20, committed `3c96917`, Quick, `index.html` CSS only):** owner's tablet photo showed the group tabs tiny and the place clipped. Tabs are now `flex:1`, 52 px tall, 14 px; `.fv-loc` has its own row (`.fv-r1` wraps); fuel bars 118 to 90 px to pay for the extra rows. Checked in the mock at 1280x800 and 1024x700, tests pass. Not checked on the tablet.
- **Flight visor (2026-12-20, committed as `a146f29`, released in `v0.6.8`; decision entry in `docs/DECISIONS.md`; mock `docs/mockups/flight-visor.html`, untracked until committed):** the owner asked for the On foot ideas (ping, packet loss, server fps, a visor look) on Flight and approved the mock ("Build it"). `index.html` only (no `snapshot()` or Python change): `#v-flight` is now `.visor.fv`, one fixed layout like On foot (top: chips, place, link cells, PILOT chip, clock, ten lamps; left: shield ring with up to four faces, hull, hydrogen/boost/quantum gauges, G; middle: heading tape, tracked contract, speed and altitude ladders, `.fv-word` with one word chosen by priority; right: weapons, countermeasures; bottom: NAV, SCM, Gear, Lights pinned plus `FGRP` tabs, last tab kept in `dash-fgroup`). The card grid, drag/resize code, `FDEF`/`fLayout`/`fStart`, the old Defenses panel, the "Cards" settings section and `Reset card sizes` are gone. All 54 button names are placed exactly once (pinned 4, Power 4, Computer 12, Ship 10, Sensors 5, Aim 7, Travel 5, Seat 7); the nine power groups are display chips under Power because the game has no actions for them (the mock wrongly drew them as buttons). Checked in the built-in browser against `--mock --mock-scene alerts` at 1600x1000, 1024x700 (scale 0.7, nothing scrolls) and 820 px (stacked, no overlap), the missile warning word and flashing card, the EVA "not in a vehicle" state, and a group switch; all 24 test files pass. **Not checked:** a real ship's lit states and single-face shields, the real link cells (the mock sends ping 36-39 ms, loss 0.4 %, server 28 fps; the game sends them only with Debug Info on), touch taps on a tablet, a real missile warning, the pop-out Flight window (`bare` size set to 1200x720 by guess).
- (History) **Flight tab = a fighter cockpit on a free grid (replaced on 2026-12-20 by the visor above):** `FDEF`/`fLayout`/`fStart` in `index.html` (24 columns x 28 px rows, drag by title, resize by corner grip, snap, push-down on overlap, key `dash-flight-layout`, reset in Settings > Reset card sizes); caution strip on top (annunciator lamps, NAV/SCM/Cycle, warnings, PILOT % chip), Systems and Sensors, small instrument tiles, Defenses (one slim row of shield faces plus hull), Weapons with aiming switches, Countermeasures (flashes on a missile warning, shows the player's own launch keys, a touch silences it), bottom switch panel. Every control with an on/off state is drawn as a switch and shows the game's state even with taps off (`BDEF`, `paintBtns`; the state paths come from the SDK notes, never all seen on the live game). The pilot rail is a drawer (folded by default). Below 900 px the cards stack; on touch screens Flight may scale below 100% so the cockpit fits (`fit()`).
- **Launch Game fix:** `launcher.py` starts the RSI Launcher in its own folder; before, the launcher inherited the app's folder and Windows refused to replace `dist\mobiCockpit` while it ran.
- **Mock:** `--mock` serves ship shields, hull, master mode and the action list/press calls (the server object is kept alive in `runner.start`, which fixed new calls getting UNAVAILABLE).
- **Checked:** every test; the built-in browser against `--mock-scene alerts` at 1920x1080, 1280x800 and 820 px (stacked), including drag, resize, save and reset; the owner saw it on a PC and a tablet (the tablet clipped the bottom row at 100% scale: fixed by the Flight scale floor, not yet re-seen by the owner). **Not checked:** any real button press in game, the lit states for lights, doors, seat mode and the flight computer on a live ship, single-face shields beyond the owner's ship, a real missile warning, dragging by touch, the 1024 px width after the last changes.
- **Owner calls still open (reviewer, 2026-12-19):** `v_target_hail` is allowed (it contacts an NPC); `All power`, `IFCS core` and the door/port lock toggles are single unconfirmed taps (the first two can cut power or the flight computer mid-flight); the new DECISIONS entry reverses the earlier "rejected: doors, quantum engage".
- **On foot tab = a helmet-visor HUD (2026-12-19, committed as `2e7eb62`, not pushed; owner asked for a combat-on-foot soldier view):** page only (`index.html`; no `snapshot()` change), plus a `--mock-scene fight` in `mock.py`. Dark curved glass with CSS-only vignette and scanlines; left edge O2 / water / food gauges plus an air strip (breathable, pressure, outside temp, radiation, gravity); right edge health arc, heart rate sparkline, intoxication and a worked-out damage readout (`hitTrack`: last hit, past 10 s, recovery; closes a hit after 1.5 s); top bar location, Armistice, Monitored, CrimeStat (6.2.8), game mode (9.3), LAG chip (9.5.x, only when the game sends it) and the tracked contract; centre words only for DOWNED, DEAD, MENU OPEN, NO AIR, LOW OXYGEN, CRITICAL HEALTH; bottom event feed, kit row from the Game.log loadout (pens and grenades are "carried at spawn", never live counts) and aUEC / deaths. The pilot rail is folded by default on foot (`dash-ropen-foot`). The old resizable-card code and the rail widening are removed; "Reset card sizes" now resets Flight only. The game sends NO ammo, weapon, stamina, armour or on-foot compass data and lists no on-foot actions, so none is shown. On touch the tab may scale to 0.85 like Flight. The in-game HUD overlay (`hud.py`) was not changed. **Checked:** all twenty-four tests; the page on `--mock` scenes fight, foot and demo at 1920x1080, 1280x800, 1024x768, 820x1180, 390x844 and a bare pop-out (verifier and reviewer subagents). **Not checked:** the live game (CrimeStat, game mode, menu state and LAG paths come from the SDK proto), a real death or hit, a tablet, the 390 px clipped header (old, not from this change).
- **Ideas offered, not built:** a group switcher in Systems (Power / Flight computer / Sensors) or a pinned quick row so tablet buttons are bigger; GameGlass-style vertical power switches, boxed scanning and docking zones.

**Open work (nothing here is started; the owner picks):**
1. Text pack gaps: "Ships to Expect" and "Variant" blocks, regional-variant lines, about 110 description rewrites, 64 title keys not on generator contracts, `[BP]*` exceptions (`docs/DCB_SPIKE.md`, `docs/STARSTRINGS_OWN_PLAN.md`). Untagged contract types the owner can classify (patrols, escorts, couriers): add a pattern in `textpack.py` and a line in `tests/test_textpack.py`.
2. DataCore reader gap: fixed-size arrays (for example `missionResults`) are not read.
3. Contract money is a server-calculated `ContractResult_CalculatedReward`, not in the game files: the page says so; no way to show a payout.
4. Maker colours: `GLSN` (Grey's Shiv, Basher) has no key and gets the default; the `AOPOA` key matches no ship. The owner picks colours if wanted (`cockpit/makers.py`).
5. Verification debt: the Settings text-pack section and the Missions line at 390 px width and on a tablet; the real Cyclone and Ursa ground-vehicle seats; the passphrase flow on a regenerated passphrase; the MFD and countermeasure items listed below.
6. Cleanup: `docs/P4KX_PLAN.md` research is parked (a player-side catalog cache was never built); Hangar names now come from our own DataCore reader instead.

**For the owner to decide (SDK licence sections 4 and 5, summary in `docs/TELEMETRY.md`):** (1) the licence asks the developer to accept its terms before integrating; only the owner can. (2) "Do not change game files": the StarStrings updater and the new own text pack write `global.ini` and add `g_language` to `user.cfg` (rules 13 and 13a); the owner decides whether that stays. (3) Reading `Game.log` is not one of the interfaces CIG designates. (4) Keybind buttons, if ever built, fit the licence only as a deliberate player tap (rule 1). Also open: keep or retire the StarStrings updater now the own pack exists.

**Director workflow (2026-12-19):** `CLAUDE.md` holds the tier rules (Quick, Standard, Full) and `.claude/agents/` has `implementer`, `verifier`, `reviewer`; they were used on the text pack and range display (the verifier found a real page crash, the reviewers found real bugs in `textapply.py` and `contractinfo.py`). Adjust the tiers if the Director picks wrongly. Subagents never commit, build into `dist\` or touch port 8750.

**P4KX catalog safeguards (2026-12-19):** `p4kx-catalog.markers.json` (about 11 GB, CIG data) and `local/` are untracked and ignored; the pre-commit hook blocks them and `tools/build.ps1`/`release.ps1` refuse oversized files. No CIG-derived data may be committed or packaged; scratch copies of game text must be deleted (the `tp\` scratch folder was).

**Practical notes from this session:** a failed CI run on a tag that is not yet published may be fixed by committing the fix, `git tag -f` and a forced tag push (AGENTS section 11); then run `verify_release.py` again, it can read the old failed run for a minute. `test_textapply.py` once failed intermittently because `snapshot()` also calls `running()`: tests must not count calls (fixed 2026-12-19; see its "game that starts during the build" test). If `dist\` is locked by an unseen process, build to a scratch folder with `-OutDir C:/temp/b2` (tests only). Run builds from the Bash tool as `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/build.ps1`.

**Release policy (owner, 2026-12-14):** releases happen only when the owner says so, and every release is +0.0.1 unless the owner asks otherwise. `tools/release_check.py` only prints a tally. The rest of rule 16 (owner's test of the rebuilt exe, full release, `verify_release.py` until DELIVERED) is unchanged. `docs/DECISIONS.md`, 2026-12-14.

**Not verified on a real installed copy (v0.6.1):** that an app update installs cleanly while Star Citizen runs (the app is a separate process; none is expected to fail).

**Things in v0.6.0 that still need the owner on the live game:** the countermeasure "last launch N" (the page works the burst size out from the count falling, the game sends only the count; how the count falls in a real burst is unknown: have the owner launch bursts of 1, 2 and 3; `docs/TELEMETRY.md` "Countermeasure burst size"); the death log with a real death; MFD drag by touch or in a detached window; the menu bar and Keybinds tab on a tablet and the Help page on a phone-sized screen. The Settings dialog's own "? Help" texts were not re-read for stale facts.

**Audit and MFD facts worth knowing:** audits read the app's own log with `tools/audit_log.py` (no recorder; `docs/DECISIONS.md`); findings in `docs/TELEMETRY.md`. Ground vehicles (Ursa, Cyclone) send no vehicle data, so the Ground tab was dropped. The MFD tab (seven panels, up to four detached windows `mfd1` to `mfd4`, Size and Columns, drag to reorder) is documented in `docs/MFD_PLAN.md` and AGENTS.md section 8. The header is counter-zoomed in `fit()` so the menu bar is one size on every tab.

**Owner note (2026-12-13): Star Citizen 5.0 will let telemetry dashboards send inputs such as pips** (the owner was told this; not verified by us). Rule 1 keeps the Keybind buttons held until CIG officially supports it and the owner confirms; when 5.0 is on LIVE, read the patch notes and the new schema (the exe extraction in `cockpit/schema.py` will show `ListTriggerableActions` / `TriggerGameAction`), then follow rule 1's specification and record a decision.

Only rules H1 to H4 are hard; everything else is a guideline (`AGENTS.md` section 2, `docs/DECISIONS.md`). If the owner's message names a task, do that. If it is only "start" or "continue", ask which of these (nothing is mandatory). Steps:
1. **Hangar tab (owner, 2026-12-16): the tab is released in v0.6.4; next is the 3D ship models, research only, nothing built.** The tab lists ships the player has piloted (crew role pilot with a ship class; passenger, gunner and crew seats never count), favourites first then newest, maker colours and badge, time piloted, longest sitting, top speed and peak G seen (live only), a note, a maker filter and Remove (the stats, star and notes were added 2026-12-16 after the owner chose options 1, 2 and 3) (see AGENTS.md section 8 and `cockpit/hangar.py`). **Not verified:** a real flight with the tab open, and the maker colours on real cards at the owner's window size. History is rebuilt from the app's own `telemetry.log` (so it starts about 2026-12-12, when the app first logged). **`Game.log` ClearDriver was rejected as the source** (it fires for NPC ships, `docs/GAMELOG.md`). **The Server card's "last ship" now comes from the telemetry too** (`GameTracker.note_ship` fed by `Hangar.last_pilot`; old stored ships were blanked, `shards.json` is version 2; not seen on a real drop). **3D models (later, owner approved research only):** read the ship meshes (`.cgf`, `.cgfm`, `.skin`, plus textures and materials) from the player's own `Data.p4k` and convert them on their PC into a cache in the app data folder (read-only, rule 2; nothing ships in the package, the build check enforces it). Needs: a mesh reader, the ship to model mapping (lives in `Game2.dcb`, the same missing DataCore reader as the map research, item 7), a WebGL viewer (a bundled library needs a licence check), and a fallback to no model when parsing fails after a patch. Findings on a third-party dashboard (2026-12-16): it does NOT read the player's files at runtime; it ships about 1,000 pre-extracted `.glb` models in its repo (about 650 MB) under an all-rights-reserved licence that says they are included for fan use and will be removed if CIG asks. We must not copy its models or code (rule 9, and its licence), and our own no-CIG-art rule rules out its approach. Output: findings in a new `docs/HANGAR_PLAN.md` (can one ship's mesh be read and drawn from the owner's files, effort, a recommendation).
2. **Nothing is open;** ask the owner what is next (steps below are ideas, none mandatory).
3. **Telemetry audit, later rounds:** run `.venv\Scripts\python tools\audit_log.py --since "<time>" --ship <name>` after any flight. Missing so far: turret, doors or ramps, transformation, firing, countermeasure launch, quantum spool, a boat.
4. **Keybinds tab follow-ups:** conflict warnings (two actions on one key); the write exception only if the owner asks.
5. **Other owner-approved ideas, none built:** more overlay alerts, COOL light meaning (needs evidence), HUD follow-ups (small fixes only, the owner dropped HUD depth 2026-12-09).
6. **Social, later:** `docs/SOCIAL_PLAN.md` (party-only relay, needs a server, a `PRIVACY.md` change and a decision entry).
7. **Research: a map in the dashboard (owner, 2026-12-13; research only, nothing built).** Find out (a) whether maintained Star Citizen maps exist (community or official, and their licences: can we link to or embed them), and (b) whether map data or images can be extracted from the player's own game files on disk (`Data.p4k` via `cockpit/p4k.py`, read-only, rule 2: star systems, bodies, locations, orbital data, map images). Known constraints to answer first: the telemetry has NO position or location (`docs/TELEMETRY.md` Limits) and the location parsing from `Game.log` was removed because it only worked near cities and Stanton bodies, so say what could place the player on a map at all (log tags, nothing else?); CIG data and art must never ship in the package (the build check enforces it), so any map has to be built on the player's PC from their own files, as the keybind defaults are; third-party code and designs are not copied (rule 9); no process reads (H1). **Leads from an AI answer the owner pasted (2026-12-13), ALL UNVERIFIED, check each at its source:** VerseGuide (textures page and its SCAR coordinate helper `scarFromXYZ`; claims 8192x4096 equirectangular planet textures for Stanton, Pyro and Nyx I, free to download); `scunpacked-data` on GitHub (pre-dumped `starmap.json`, `starmap_positions.json`, `trade_locations.json`); unp4k, ScDataDumper and StarBreaker (offline `Data.p4k` and `Game2.dcb` readers; our own `cockpit/p4k.py` and `cryxml.py` may already do most of it); the idea of seeding the position from the game's `/showlocation` text on the clipboard and dead-reckoning from telemetry speed, height and bearing. What our own checks found: a web search found no VerseGuide terms and no licence for the starmap data (one third-party listing says the scunpacked project is GPL-3.0, and the wiki says the starmap data traces back to RSI material), so redistribution is unknown and CIG art/data cannot ship anyway; the answer's port 2942 and env-var advice is stale (4.10 and 5.0 use 50051, see `docs/TELEMETRY.md`); the clipboard idea needs the player to type a game command (no input from us, rule 1) and must be checked against rules 1 and 6 and labelled a guess when dead-reckoned. **Upkeep findings (2026-12-13, checked read-only against the owner's `Data.p4k`):** it has 1.4 million entries, one database file `Data\Game2.dcb` (341 MB, the game's DataCore; the old name was Game.dcb), 9,718 `.socpak` object containers, 1,183 entries named starmap (mostly UI materials) and about 49,000 planet-texture-like entries. Our `cockpit/p4k.py` already finds and reads entries; what is missing is a DataCore (`.dcb`) reader and a `.socpak` reader (neither exists here; community tools exist but a Python port is real work and each game patch may change the format). Locations, orbits and jump points live in that database, so a map built from the player's own files refreshes by itself on each patch (the same cache-by-`Data.p4k`-size-and-time idea as the keybind defaults), while a bundled or downloaded dataset needs someone to re-publish it after every patch (the wiki says its own copy of the starmap data was seeded once and is now hand-maintained; update cadence of the community dumps is unconfirmed). Content churn is real: Nyx arrived in 4.4, Nyx I with 5.0 and the other Nyx planets are expected around 5.1, so a map stays correct only if it is rebuilt from the game files or fed by a source updated each patch. Output: a short findings section in a new `docs/MAP_PLAN.md` (sources, licences, what the files hold, what we could show, effort, a recommendation) and a question for the owner.
9. **Held:** key-press buttons wait for CIG's official dashboard support (rule 1).

Verification debt (do alongside): Launch game with the real RSI Launcher (only fakes tried) (the StarStrings update has run for real: the game's `global.ini` was written 2026-12-03 with our backup beside it; later automatic runs not checked), touch on a real tablet, the empty cells a resized card can leave. Code signing is decided: unsigned for now.

Acceptance: every test passes (twenty-four files); docs current per the Handover protocol (README, `tools/START-HERE.txt` and the in-app Help text change together, a test checks the tabs); verified live where the change is visible.

### Docs review (2026-12-13, in v0.5.3)

Fixed stale text found in a review of `AGENTS.md`: the section 13 updater row (said "not built"), roadmap item 1 (release list stopped at v0.2.2), and a note in section 2 plus `CLAUDE.md` saying rule 16 lives in section 3b. Also (owner's yes): the source file table moved from `AGENTS.md` (was about 30k tokens, over one Read) to `docs/ARCHITECTURE.md`; `tests/test_docs.py` and `.githooks/pre-commit` now look there, so a new source, test or tool file is listed in `docs/ARCHITECTURE.md`. Some facts still repeat across sections of `AGENTS.md` and may drift. Verified: `tests/test_docs.py` run; the other test files do not read these docs.

### Release rule H4 / rule 16 (2026-12-09, in v0.5.0's history)

`tools/release_check.py` + `tests/test_release_check.py` (3 tests) + AGENTS.md rule 16 (section 3b) + H4 in the hard rules + CLAUDE.md. Due = a fix, or two `[Unreleased]` entries, or a 7 day old tag; the owner's test of the rebuilt exe is the gate, then the agent releases without asking. **Verified:** the new tests and the tool on the current tree (no release due); all 14 test files. `tools/verify_release.py` + `tests/test_verify_release.py` (3 tests) prove delivery after the tag: run live against the real `v0.4.0` release it printed DELIVERED (5 files, feed lists 0.4.0). **Not verified:** the first real release under the rule, and a failing CI run (only the checker's judgement is unit-tested). Keep `[Unreleased]` in `CHANGELOG.md` current as each user-visible change is made.

### v0.4.0: Keybinds tab with the game's defaults (2026-12-09; tagged and pushed on the owner's word, CI builds and publishes)

The tab lists every action of the game (1,104 on this build) with its default keys, and the player's own changes on top (dashed = default, solid = yours; chips All / Keyboard / Joystick / Gamepad / Mouse / Unbound / Changed by you; search). New: `cockpit/p4k.py` (read-only `Data.p4k` reader), `cockpit/cryxml.py` (CryXmlB decoder), `cockpit/keydefaults.py` (defaults from `Data/Libs/Config/defaultProfile.xml`, names from `global.ini`, cached as `keybind_defaults.json` per `Data.p4k` size and time), `keybinds.merge`; `tests/test_keybinds.py` has 8 tests. A kind (keyboard, joystick, gamepad, mouse) the player touched replaces that kind's default; a blank bind means cleared. **Verified:** all 13 test files; against the owner's real `Data.p4k` (162 GB, read-only, game running): index scan 3.6 s, whole build about 4 s, 1,104 actions, 715 bound, 279 changed, spot checks (landing system N + button 27 + D-pad down, flight ready Right Alt + R + button 29); in the built-in browser on port 8751 (stopped afterwards): search, every chip, no-match. **Not verified:** the packaged exe (rebuild needed; the owner's copy runs from `dist/`, so quit it first), PTU (only the folder in use is read), the layout at tablet sizes, a build where `defaultProfile.xml` moves or changes shape (the tab then says the defaults could not be read and shows only the player's changes), the 'a kind the player touched replaces the default' rule against the in-game menu (it matches how the file is written, but not compared by eye). Known roughness: some actions have no label in `global.ini` and show a tidied internal name; joystick defaults are generic (Button 12), not tied to a device.

### Forks and contributions (2026-12-09, in v0.4.0)

License stays MIT (it already allows forks, changes and sharing). Added `CONTRIBUTING.md` and a README section: fork freely, send suggestions, corrections, bug reports and pull requests; never attach `Game.log`.

### v0.3.3: Launch game, Classic removed, Debug split, fold arrows (2026-12-06; tagged and pushed on the owner's word, CI builds the draft release)

- **Launch game** (rule 15, `cockpit/launcher.py`, `/api/launch`, `tests/test_launcher.py`): header button in the app window, hidden while Star Citizen is in the process list or telemetry flows; starts `RSI Launcher.exe`
  (found next to the game folder, then Program Files). **Verified:** 5 new tests (fakes only: nothing was started), the button's show/hide logic in the built-in browser against `--mock` on port 8751 (state set by hand, since browser
  mode has no hooks). **Not verified:** clicking it with the real launcher on the owner's PC, and `os.startfile` on the real path.
- **Classic view removed** with its CSS, JS (layout, drag, export/import, per-card opacity, the ship/foot card renderers) and the `layout-*` settings keys. The page loads and all tabs update with no console errors (mock demo scene, Flight/On foot/Missions/Debug).
- **Telemetry status** (connecting / streaming / no telemetry, fps) is now at the top of the Debug tab; the header keeps only the live/offline pill. **Contracts rail** starts folded by default.
- **Sound button** (owner): reads "Sound on" from the start instead of "Sound on · click page"; audio still unlocks on the first click (verified by reading the code; built into dist and handed to the owner).
- **Debug tab split** (owner): left half = the Server card (moved off Missions, which now holds Active and Finished), right half = raw stream and pins; stacks when narrow. Verified in the built-in browser at 1920 wide (mock, port 8751); not checked at tablet sizes.
- **Left rail folds** (owner): on Missions and Activity the vehicle panel collapses to a 46 px strip on the left, like Contracts on the right; a click opens it (`dash-ropen`, remembered). On Flight the rail is also a drawer since 2026-12-19 (folded by default, own key `dash-ropen-flight`); On foot always shows it; Debug already hides the dashboard. Verified in the built-in browser at 1920 wide (mock): widths per tab, open/close, no new console errors; not checked at tablet sizes.
- **Fold arrows** (owner): both side rails (vehicle, contracts) have a bold bordered arrow button, open and folded (pulsing when folded); ▴/▾ in the stacked layout. Verified in the built-in browser at 1600 wide (mock); not checked at tablet sizes.
- **Update check timing** (owner, after 0.3.3): first check 5 s after start (was 45 s), then hourly (was 4 h), plus a check when the window comes back into view (page-side, at most every 10 minutes, only while the auto tick is on). Checked: JS syntax, tests; not run live against GitHub; unreleased, not pushed.
- **Tests:** all twelve files pass (`test_docs.py` after the doc edits); the exe was not rebuilt and the page was not checked at the tablet sizes (header spacing changed: `#hsp` replaced the status text as the gap).

### Location window and collapsed-only HUD (2026-12-06, in v0.3.4; the location window was removed 2026-12-09, see the Next action)

The expanded HUD panel was removed (owner): `hud.py` keeps only the strip (`render_main` = `render_small`), the `collapsed`, `monitor/x/y` and
full-panel size constants are gone (saved `collapsed` and the old position keys are dropped on load; the strip uses `smonitor/sx/sy`). New
location window (`location` setting, default on) right of the strip, anchored to its right edge, from two `Game.log` tags (`docs/GAMELOG.md`
"Location"). All twelve test files pass; the render was checked as an image. Not yet seen on the real game: whether the location updates promptly in flight.

### v0.3.7: resizable cards and pilot card (2026-12-07; tagged and pushed on the owner's word, CI builds and publishes)

(History: the Flight grid below was replaced on 2026-12-19 by the free 24-column cockpit grid; On foot still uses this.) Flight and On foot grids doubled their columns and use 79 px rows (tile = 2 x 2, status and lower flight cards 3 rows; the old explicit row templates are gone), key `dash-gsizes`. The pilot/vehicle card has a drag bar on its right edge (`dash-railw`, 300 to 800, 50 px steps; the page scale follows through `fit()`). Checked in the browser (mock): tile resize, rail resize, double-click reset, Flight default layout. Not tried: touch; the empty cells a resized card can leave.

### Resizable cards (2026-12-07)

Grip in each card/tile corner on Flight and On foot; drag snaps to the grid's own column and row tracks (read from computed style, corrected for the page zoom), `grid-auto-flow: row dense` repacks, spans stored per tab and card in `dash-sizes` (clamped to the current column count by a ResizeObserver on `#center`). Double-click resets one; Settings, General resets all. Checked in the browser (mock) at 1511x784: drag, snap, repack, reset. Not done: Missions and Activity (two big cards, nothing to rearrange), touch not tried, the grip is hidden when the cockpit lock is on and in the stacked phone layout.

### Wider pilot card on Flight and On foot (2026-12-07, uncommitted)

`--railw` (700 px on `data-tab` flight/foot, else 300) drives the `#dash` first column; `fit()` adds 400 to its 1500 design width on those tabs (`setTab` calls `fit()`), so the centre keeps its design-pixel width and the whole page zooms down instead of squeezing. Checked in the browser at 1511x784 on both tabs (mock). Side effect: the page rescales when switching between these tabs and Missions/Activity.

### Drawer handle caption fix (2026-12-07, uncommitted)

The rotated CONTRACTS caption was centred in a 132 px tag pasted 40 px down, so it ran past the handle's bottom; the tag is now only as long as the word and starts at 38 px under the count (`render_drawer`). Checked as images on both edges at two sizes.

### v0.3.6: manufacturer colours on the HUD, smooth drawer (2026-12-07; tagged and pushed on the owner's word, CI builds and publishes)

`hud.accent_for(snap)` themes the strip, Clock, Location and drawer (static cache keyed by colour). Drawer: cause of the choppy slide was the 15 fps frame loop with a 0.18 s slide; now `_drawer_fast` redraws only the drawer at ~60 Hz between frames with ease-out. Not checked on the real game. Throttle bar left on its own colours (not asked).

### v0.3.5: update blocked while the game runs (2026-12-07; tagged and pushed on the owner's word, CI builds and publishes)

`Updater(running=starstrings.game_running)`: `snapshot()` has `game_running` (only while an update is waiting), `install()` refuses with "Star Citizen is running: close it to update."; the banner and Settings show it and disable the button. Evidence: `velopack_mobiCockpit.log` showed "Unable to start the update, because one or more running processes prevented it" (a file in `current` locked) on 2026-12-06 20:42 and 20:45 while the game ran. That the game is the locker is the owner's observation, not proven (no handle tool to see who holds the file).

### Release workflow publishes by itself (2026-12-06, uncommitted)

`build.yml`: the `release` job (was `draft-release`) drops `--draft`; untested until the next version tag.

### v0.3.4: Clock window, Location window, collapsed-only HUD (2026-12-06; tagged and pushed on the owner's word, CI builds the draft release)

A local-time window left of the HUD strip (`clock`, `clock24` settings; `hud.render_clock`, `clock_text`), mirrored on the location window. All twelve test files pass; render checked as an image; not yet seen on the live HUD.

### Current status

- **Date / HEAD:** 2026-12-19, `main` (`0f61594`, pushed) is the `v0.6.6` release plus the docs handover and the Flight tab work; tag `v0.6.6` is on `ca745a8` (it was moved there after the first CI run failed). `origin/main` equals HEAD. Older: `v0.6.4` 2026-12-16, `v0.6.3` to `v0.6.0` 2026-12-14, `v0.5.3`, `v0.4.0` 2026-12-09. Older releases: `v0.3.7` `260388e`, `v0.2.2` 2026-12-03, `v0.2.0` `03169c4`, `v0.1.1` `3922ecf`. All twenty-four test files pass (2026-12-19); per-file counts are in the test files themselves.
- **Working tree:** 2026-12-16: clean after the release commit. `local/` (untracked, in `.gitignore`) holds owner-only tools such as `probe_reflection.py`. Remote `origin` = https://github.com/h2mCoreAi/mobiCockpit
  (public, MIT).
- **Tests (all must pass):** the twenty-four files in `tests/` (listed in AGENTS.md section 7); run each with `.venv\Scripts\python tests\<file>.py`.
- **Running next to a live game:** yes, verified on LIVE 4.10.201.48085 (stream, `Game.log`, contracts, loadout; the HUD
  and drawer hotkey were used by the owner over the game).
- **Build:** `dist\mobiCockpit` (54 MB) is rebuilt on demand with `tools\build.ps1`; releases are built by CI from the tag (`verify_release.py` proves delivery).
- **Published:** `LICENSE` (MIT), `THIRD_PARTY_NOTICES.md`, `CHANGELOG.md`, README, tag `v0.1.0` and its release (unsigned,
  SmartScreen warns). Privacy scan before publishing: no personal names, paths or handles in tracked files; fixtures use
  the nickname "TestPilot". Not verified: the release zip on a clean PC.

### SignPath Foundation: preparing (2026-12-06)

The application form and conditions were read; `docs/SIGNPATH_PLAN.md` has the draft answers, a conditions table and an ordered work plan (exe version metadata, CI build on GitHub Actions, "Code signing policy" and privacy text, owner actions, apply, post-acceptance setup). Main finding: the weak point is **reputation** (repo 4 days old, 0 stars, about 8 downloads per release), plus no CI build yet. Not applied; the owner submits the form. Nothing else changed.

### v0.3.2 released through the CI tag build (2026-12-06)

Version 0.3.2 (exe file properties, x64 pack, IP-address wording, CI-built releases). Tag `v0.3.2` triggers `.github/workflows/build.yml`, which builds, scans with VirusTotal and creates a DRAFT release; the first tag run PASSED (run 47684196467): build, VirusTotal scan (Setup.exe 0 malicious of 68, zip 0 of 66) and the draft-release job all worked; the draft had the five assets, SHA-256 and VirusTotal table in its notes, and a feed listing 0.3.2 full and delta plus 0.3.1 full (the delta is 3.1 MB, the first x64 one). Published by the assistant on the owner's "Release 0.3.2" request. **Verified by the owner:** the installed 0.3.1 updated in-app to this CI-built 0.3.2 and is running it.

### SignPath paused until there is usage (2026-12-06)

Owner decision: no application yet (too little usage). Everything that does not need an accepted project is done (see `docs/SIGNPATH_PLAN.md`, "Paused until there is usage", which also lists the re-apply conditions). Nothing further to build for SignPath now. Next release: the first CI tag build.

### SignPath item 3 written (2026-12-06)

`PRIVACY.md` and a README "Code signing policy" section (also fixed the README line that called StarStrings the "only network use"). Uncommitted. The owner confirmed GitHub two-factor authentication is on (the README states it). Next: item 4 (owner actions), then apply when reputation allows.

### CI build workflow works (2026-12-06)

Manual run on GitHub: tests, PyInstaller build, `vpk` pack, artifact upload and the VirusTotal scan all pass (CI `Setup.exe` 0 malicious of 68 engines). The CI zip matches the local build except 43 bundled Microsoft UCRT DLLs and checkout line endings, and its exe passes `--selftest`. Untested: the tag path (draft release job, deltas). Next: when the next version is ready, bump `cockpit/__init__.py`, tag `vX.Y.Z` (owner's OK), let CI make the DRAFT release, try its `Setup.exe` on a scratch pack or the real update path, then publish by hand.

### CI build workflow written (2026-12-06)

`.github/workflows/build.yml` (build, VirusTotal scan, draft release on a tag), `requirements-lock.txt`, `tools/vt_report.py` (+2 tests). Parse-checked and unit-tested only: **it has not run on GitHub**. Next: owner OKs a push to `main`, then a manual run (Actions, build, Run workflow); compare its `Setup.exe` with the local build and do a scratch install/update with it (`docs/SIGNPATH_PLAN.md` item 2 gate); expect to fix runner differences (Python 3.14, test environment, `vpk download`). The first tag build after that creates a draft release to publish by hand.

### SignPath work item 1 done (2026-12-06)

`mobiCockpit.exe` now carries a Windows version resource (`tools/make_version_file.py`, wired into `build.ps1`; `release.ps1` checks it). Scratch build verified (properties, `--selftest`, a dry pack). Ships with the next release; no release made. Next in `docs/SIGNPATH_PLAN.md`: item 2 (CI build on GitHub Actions) and item 3 (policy text).

### In-app updater: open items (2026-12-06)

Items 1 (wire check: GithubSource sends no id; wording now says GitHub sees the IP), 2 (win-x64 pack), 4 (link, code-checked) and 5 (README line) are done; 3 (VirusTotal) is decided to be automated: a GitHub Actions workflow with the API key as a repo secret (plan item 7, to implement later, needs the owner to create the key); 0.3.1 `Setup.exe` was scanned by hand, no detections. Phases 0 to 7 done. Original order (details in `docs/UPDATER_PLAN.md`, "Open items after phase 7"): 1 wire check of the update request vs the privacy wording, 2 `--runtime win-x64` in `tools\release.ps1`, 3 VirusTotal scan per release, 4 release-page link from the native window, 5 README line for a failed apply, 6 later: SignPath, a publish step.

### In-app updater: Phase 7 published (2026-12-06)

`v0.3.1` released (full, delta, feed, Setup.exe, zip). **PASSED:** the owner clicked Update now in the installed 0.3.0 and it relaunched on 0.3.1 (GitHub lookup, delta and relaunch work for real). D2 (Update.exe failing after quit) tested on a scratch install: the old version is relaunched, see `docs/UPDATER_PLAN.md`. No updater item is open.

### In-app updater: Phase 6 done (2026-12-06)

`v0.3.0` released with `mobiCockpit-win-Setup.exe`, the nupkg, `releases.win.json` and the plain zip. Next: the owner installs `Setup.exe` once; the next release (0.3.1) is the first real in-app update, which also checks `GithubSource` against a real release.

### In-app updater: Phase 5 done (2026-12-06)

End-to-end on a scratch install with the real Velopack manager: update and relaunch, corrupt package, offline feed and unwritable folder all behave as designed (`docs/UPDATER_PLAN.md`, "Phase 5 result"). Test-only env var `MOBICOCKPIT_TEST_UPDATE_FEED` (local URLs only); relaunch keeps the app's arguments. Not tested: `Update.exe` failing after the app quit. 160 tests. Next: Phase 6 (first real release, needs the owner's explicit OK).

### In-app updater: Phase 4 done (2026-12-06)

Banner and Settings "Updates" section built and checked against a mock (details, the header fix and what is not verified in `docs/UPDATER_PLAN.md`, "Phase 4 result"). Next: Phase 5, the end-to-end run on a scratch install with the real Velopack manager (install 0.0.1, update through the banner's path to 0.0.2, then a bad package, an offline feed and a read-only folder); the README and `START-HERE.txt` check text is written in phase 6 with the release.

### In-app updater: Phase 3 done (2026-12-06)

Rule 14 approved and added. `cockpit/updater.py`, `/api/update`, the app wiring and `tests/test_updater.py` are built and pass (157 tests in eleven files; details, design points and what is not verified in `docs/UPDATER_PLAN.md`, "Phase 3 result"). Next: Phase 4, the banner under the header and the Settings line (page only talks to `/api/update`; banner only on the local page), checked in the browser pane against a mock `/api/update`; also README / `START-HERE.txt` text about the check (rule 14 requires it before a release).

### In-app updater: Phase 2 done (2026-12-06, docs only)

The no-network rig passed (details and two plan corrections in `docs/UPDATER_PLAN.md`, "Phase 2 result"): a delta update worked on a scratch install, a corrupted package was refused, settings untouched. Velopack keeps no old-version folder; the safety is that a bad package never replaces `current`. Next: rule 14 approval (owner), then Phase 3, `cockpit/updater.py` and `/api/update`.

### In-app updater: Phase 1 done (2026-12-06)

`tools\release.ps1` builds the Velopack release files (details and the verified results in `docs/UPDATER_PLAN.md`, "Phase 1 result"). Next: Phase 2, the no-network update test rig (serve the scratch releases folder on port 8752, install 0.0.1, update to 0.0.2); rule 14 is needed before Phase 3.

### In-app updater: Phase 0 done (2026-12-06, scratch only, nothing in the repo changed except docs)

Velopack feasibility spike passed every gate; details and findings are in `docs/UPDATER_PLAN.md` ("Phase 0 result"). Next: Phase 1, `tools\release.ps1`
(needs `velopack` added to `requirements-window.txt` and the `velopack.App().run()` call at the start of `mobicockpit_window.py`; rule 14 comes before Phase 3).
Scratch files (scratchpad `spike\`) are disposable. The owner's running Desktop copy was never touched.

### HUD is never clicked (2026-12-05)

The click-to-collapse (`Hud._toggle_collapsed`, `_poll_click`, which watched the left button over the panel) is removed: the main HUD only ever ignores the mouse (edit mode still lets you drag it). Collapsed vs full is the Settings (HUD) checkbox or the tray item. Also means the HUD no longer reads the mouse button at all (rule 11). Verified: `test_hud.py` passes. Not verified: on screen over the game (the owner's app 8750 was running, so no selftest); the exe is not rebuilt.

### Activity tab and window scaling (2026-12-05)

- The Activity log is its own tab (`log`, not poppable) instead of cards on On foot and Missions, so a long log no longer pushes the Server card down. Missions now shows Active, Finished and Server only.
- The tabbed view scales with the window (`fit()`: CSS zoom, details in AGENTS.md section 8). Verified in the built-in browser against `--mock` on port 8751 (stopped afterwards): loaded fresh at 1920x1080 (scale 1.26), 1100x650 (0.76), 2560x1440 (1.67) with no page overflow, and the pop-out page. All ten test files pass. `toolsbuild.ps1` built `distmobiCockpit` (51.4 MB) with it; the built exe itself was not launched. Next action: the owner tries the rebuilt exe, drags the window edge, and checks the Activity tab.
- Not verified: dragging the real native window edge (WebView2) and the owner's tablet; the pane's resize emulation does not send `resize`, so live dragging was only checked by firing the event by hand. Text gets small near 900 px (scale 0.7 floor) by design.

### Throttle bar, Phases 1 to 3 (2026-12-03; phase 1 `7ba1d8c`, phase 2 `986dd1f`, phase 3 previews uncommitted)

Owner approved the plan in `docs/THROTTLE_PLAN.md` and the rule change (rule 12: controllers may be read, read-only). Built: `cockpit/joy.py` (winmm device layer + the ported throttle logic) and `tests/test_joy.py` (8 tests). NOT wired into anything yet. Verified: unit tests; on the owner's PC winmm and SDL read the same values at rest on all six axes of the VKB (the throttle-like axis rests at -0.39 in both). Gate PASSED: the owner-assisted live comparison (`local/joy_compare.py`, untracked) showed winmm and SDL identical on all six axes while moving (difference 0.000), but numbered differently (winmm R, U, V = SDL 5, 4, 3), so axes are saved by winmm name. Phase 2 built: `joy.Engine`, `joy.Service`, `throttle` settings inside the HUD settings, `State.set_throttle` (snapshot key `throttle`), started in `app.py`; script gate on the owner's VKB: 0.000 percent CPU off, 0.35 percent on, no heap growth. Not verified: the `app.py` wiring in a running app, unplug/replug on hardware. Phase 3 so far (renderers only, not yet shown in any window): `hud.render_throttle` (the standalone bar ported from mobiThrottle's `bar.py`: vertical or horizontal, centre-zero colours, detents, home flash, disconnected), a THR gauge in the full flight panel (it grows by `THR_PANEL_W` when the feature is on) and a THR cell in the collapsed flight strip (`THR_CELL_W`), `hud.throttle_on/throttle_text/indicator_color`. Previews approved. Phase 3 window BUILT (uncommitted): `hudwin.Hud` owns a third `Overlay` (`_throttle_frame`) for the bar; settings `orientation/bar_w/bar_h/bg_opacity/line_opacity/centre_zero/bar_visible/click_through/monitor/x/y/pos1/pos2`; default spot is 100 px in from the corner of the second monitor (or the only one); drag in Edit mode; saved spots 1/2 via hooks `throttle_save`/`throttle_goto`; home flash. Render cost 0.13 ms (static base cached). Verified: all test files pass, and `--selftest` on 8751 with the real engine and the owner's VKB (engine runs, bar shown click-through, Edit unlocks and drags, hides on bar_visible false; instance stopped). Not verified: the bar over the real game, unplug/replug, a second stick. Phase 4 BUILT (uncommitted): a "Throttle bar" section in the page's Settings and a 8-step Setup guide dialog (`#thrdlg`): controller and axis pulldowns, Detect axis (3 s sweep), live bar with rest-jitter hint and suggested deadzone, Reverse, deadzone, orientation, size, opacity, centre-zero, two detents, Move the bar, spots 1/2, click-through. Engine additions: `ask('preview'|'scan'|'detect')` (done on the poll thread; the page pings preview every 0.5 s and the engine stops reading 4 s after the page goes away, so it still costs nothing when off), `detail()` (device list, every axis live, hint). Hook key `throttle_ask`. Verified: all tests (hud 28, joy 17), and a browser run on 8751 against the owner's VKB: list, axes, live value while the feature was off, guide steps, Detect with no movement says so, turning it on saves the device. Not verified: Detect with the owner moving the throttle in the page, the bar placement by dragging, a second stick. No mobiThrottle import (decided: SDL axis numbers differ from winmm and Detect takes 3 s). Phase 5 BUILT (uncommitted): `cockpit/chirp.py` (home tick with count and cooldown, detent ticks, low tone when the controller is lost; PlaySoundW from memory, a thread per play that ends, silent on failure), settings `chirp_*`, a Sounds block in Settings and the guide (now 8 steps), Hear buttons (hook `throttle_test`). Fixed on the way: a reconnect no longer fakes a detent crossing or a "came home" from the stale position. Verified: tests (joy 20), real PlaySoundW returns true and leaves no thread. Not verified: that the owner hears them over Star Citizen in the foreground. Phase 6 BUILT (uncommitted): two throttle hotkeys, `hotkey_toggle` (hide/show the bar) and `hotkey_spot` (swap spots 1 and 2), settings `throttle.hotkey_*` (normalised by `hud.clean_config` with the drawer hotkey's parser), same two methods and the same `hotkey_mode` as the drawer hotkey (Compatibility key-state watch by default, or RegisterHotKey on the bar's window with ids 0x4D44/0x4D45), active only while the feature is on and the page is not recording; no keyboard hook. `Overlay.register_extra/unregister_extra`, `Hud._sync_thr_hotkeys`, status in `/api/hud` as `thr_hotkeys`, Record/Clear rows in Settings and the guide. Verified: tests (hud 29), and on 8751 the real RegisterHotKey and the watch method both report active, clearing releases them, the page records a combination. Not verified: the owner pressing them over the game (the test sends no keys). HUD SNAP (owner, 2026-12-03; uncommitted): setting `snap_bottom` (default on): `hudwin.bottom_middle` centres the HUD on the work area (no taskbar) of its monitor and rests it 6 px (scaled) above the bottom edge, every frame, so the collapsed strip, full panel, flight and foot all stay centred and fully visible; Move HUD is disabled while it is on, saved positions are kept for when it is off. Verified: tests (hud 30), selftest on 8751 (snapped is not draggable, unsnapped is), a real window placed at the computed spot. Not seen on the owner's screen yet. STARSTRINGS UPDATER (owner, 2026-12-03; committed `cfc84e2`, then made automatic by default: a check 20 s after start and every 6 h, one tick turns it off; uncommitted): `cockpit/starstrings.py`, `tests/test_starstrings.py` (10), `/api/starstrings`, a StarStrings section in Settings, General, rule 13 in `AGENTS.md`, plan and checks in `docs/STARSTRINGS_PLAN.md`. Verified: tests (no network, temp folders); live read-only against GitHub into temp folders (hash published and matched, only the `.ini` installed); the section on 8751 refuses while Star Citizen runs. NOT verified: the real update into the game folders (the game was running): the owner closes the game and presses Update, then checks the in-game text. THROTTLE BAR SMOOTHNESS (owner: felt like 10 fps): the bar was only redrawn with the HUD's 15 fps frames and polled at 30 Hz. Now it redraws between frames (`Hud._thr_fast`, about 60 times a second, only when the value changed) and the controller is read at 60 Hz (measured about 56 Hz real; about 1 percent of one core while on, nothing while off). Test added; not yet seen on the owner's screen. SETTINGS SIMPLIFIED (owner, 2026-12-03: it took minutes to read; 698 words and 3110 px tall before): three tabs (General, HUD, Throttle), basics visible, the rest in collapsed groups (Fade, Contracts drawer, Behaviour; Look, Detents, Sounds, Place and hotkeys) that remember being open, and every explanation hidden behind a "? Help" button (about 85 to 120 words per tab now, 600 to 890 px). A test guards against two page functions with one name (a clash with the main tab switcher was caught that way). Phase 7 done: `CHANGELOG.md` entry, `THIRD_PARTY_NOTICES.md` credit, `dist\mobiCockpit` rebuilt from source (51.3 MB, was 51.27: no Qt or pygame), the built exe passed `--selftest` from a clean settings folder on 8751 (every check true, including the throttle ones; instance gone). NOT yet relaunched, NOT pushed. Owner acceptance on the live game: turn it on in Settings, Throttle bar (or the guide), check the bar over Star Citizen, the sounds, the hotkeys, unplug/replug the stick, a second stick if any.

### Collapsible HUD (2026-12-03)

`collapsed` HUD setting (`hud.py`: `render_small`, `small_cells`, `small_chips`, `_icon`, `main_size(ctx, k, collapsed)`; icons are drawn from shapes, no image files; the layout is the owner's own mock-up with the bars removed: on foot six cells (health, O2, food, water, heart rate, temperature) 438x34 logical px, in flight seven cells (speed, altitude, heading, G with a unit line; H2, QT, BOOST) plus IN FLIGHT/LANDED, GEAR and COUPLED pills, 822x46). The strip and the full panel have separate saved positions (`smonitor`/`sx`/`sy` next to `monitor`/`x`/`y`; `hud.position_of`/`position_patch`; an unplaced strip starts top centre). Switched in Settings (HUD) and and the tray HUD menu. Verified: 106 tests, rendered previews the owner approved. Not verified: the click over the real game (a click over the HUD also reaches the game), the strip on screen over the game. `dist\` rebuilt from it.

### Code sweep (2026-12-03, after `d0c3b8f`)

Edge cases found by reading every module, none seen by the owner yet, all fixed with tests where testable: `wire.flatten` read a schema
`string` that looked like a valid message as numbers (now the schema type wins); shard history took the next log's start time as the leave
time, lost the area and showed a kick-to-menu as "crashed" (join logs a menu event before the game event, so only a menu event with no game
event after it counts; `menu` flag); the same/not-your-drop check now only applies within 24 h (`DROP_WINDOW`); tests no longer depend on
today's date; `fmt_dur` / page `fmtDur` / `ago` rounded 7190 s to "1 h 0 min" or "1 h 60 min"; `window.json` atomic and type-checked;
POST handlers answer 500 instead of dropping; `/labels.json` copies the live dict; a game-folder change during schema extraction re-runs it;
`desktop_bounds` uses a private `WinDLL`; the HUD skips identical frames (no copy when nothing changed) and refuses a null DIB. Tracked docs no
longer name the other dashboard (rule 9); `tools/probe_reflection.py` moved to untracked `local/`. Re-run on the real logs: 214 normal,
66 lost (crash/closed), 3 lost at the menu, 17 dropped; area on 292 of 300. Not verified live: the HUD frame skip over the game (tests only).

### Shard history and last-drop check (2026-12-03, commit `a9b16c8`)

Owner need: after a game drop the ship is gone unless you log back onto the same server. Built: `cockpit/shards.py` (`shards.json` in the
settings folder: one record per server connection, how it ended normal/dropped/lost, last ship piloted, last area; no address; 300 kept;
backfill of `logbackups` once in the background), per-connection records in `GameTracker`, a `ClearDriver` parser, the Server card verdict
(same / different server than your last drop), recent connections, a 30-minute community-advice hint (wait about 10 minutes, Retrieve not
Claim; unofficial, from web research, labelled), an amber status chip, and a drawer line in the HUD. Findings on the owner's 546 logs:
`docs/GAMELOG.md` "Dropped connections". Verified: 100 tests (5 new in `test_gamelog.py`, 1 in `test_hud.py`); a real backfill of the owner's
logs (800 connections in 24 s, 300 kept; 214 normal, 69 lost, 17 dropped), read-only; the card, verdict, hint, list and chip in the browser
pane against a synthetic log on port 8751 (stopped). Not verified: over the real game after a real drop, the HUD drawer line on screen, a
mid-session server hop, whether the "lost" kind matches the owner's experience. `dist\mobiCockpit` was rebuilt from it (51.3 MB); not launched yet. The shard-lock rules (how the game picks your server) could not be read; nothing claims the app can put you back.

### Server information (commit `877ad14`)

Owner asked what server information the game gives (name/location, server fps, population, shard population, player fps).
Findings (details in `docs/GAMELOG.md` and `docs/TELEMETRY.md`): the telemetry schema has none of it; `Game.log` has the build,
environment, the joined server's address and port, the shard id (region code + zone + shard number), connection uptime and
disconnect reason, and each ended connection's `frame` count and `uptime_secs` (average client fps afterwards). Server fps,
server/shard population, ping and live player fps are not available. Built: parser and `GameTracker.server`, a Server card on the
Missions tab, a status-strip chip, two lines in the HUD drawer. Region names are labelled as guesses (rule 6). The address is hidden
until clicked. Verified: 98 tests (synthetic lines only, documentation address 203.0.113.7); parsed the owner's real `Game.log`
(build, shard `euw1b`/440, connected, the menu connection's 71 fps); the card, chip and click-to-reveal in the browser pane
against the real log; the drawer render. Not verified: the HUD drawer lines over the real game, a mid-session server hop,
`logbackups` history (not built), Windows 10. Ideas not built: a per-session shard history from `logbackups`; an ETW (PresentMon-style)
fps reader for live player fps (needs administrator rights and sits close to the game: the owner must ask for it).

### Since v0.1.0 (released in v0.1.1)

| Commit | What |
|---|---|
| `1495d6b` | Code review: 14 bug and edge-case fixes (reader crash after 50 finished contracts, twin copies sharing a port, saved window off-screen, game folder change ignored, logger names, event de-dup, tablet-mode hardening, splash timeout, ...) and hot-path trimming. Details below |
| `8dc8116` | M8a pop-out windows, Settings dialog upgrade (tablet address, pop-outs, refusal messages), `--mock-scene`, touch and word-tile fixes, README screenshots |
| `43159dd` | HUD (own-drawn see-through overlay, auto flight/foot, contracts drawer, four independently faded layers, click-through, calm fade, edit/lock), window opacity and Pin, dark title bar, app icon, `docs/HUD.md` |
| `d3d6d1b` | "by TheRealKestryl" branding everywhere, drawer hotkey (Compatibility default, plain F-keys allowed), Restart as administrator, tray menu DPI fix and logging, bind-first startup, hardened `build.ps1` |

Details worth keeping (what was verified and what was not):

- **Pop-outs (M8a).** Flight / On foot / Missions in their own windows from a tab right-click, the tray ("Pop out") or
  Settings. One geometry per tab in `window.json` through `runner.clean_popouts`; open pop-outs reopen at the next
  start; closing one never touches the main window; `/?tab=` pages never auto-switch tabs. Fixed while testing: at 125 %
  scaling a minimised window reports -25600 (not -32000) and windows destroyed at Quit fire a last junk resize; both used
  to be saved (`on_screen_xy` plus keep-guards). Verified by self-test (open, move, resize, reopen, close) and from a
  packaged scratch build. Not verified by hand: dragging across monitors, the tray submenu clicked, a real tablet.
- **Window look.** Per-window opacity (30 to 100 %) and Pin for pop-outs (`#popbar`) and the main window (Settings, "This
  window"); dark title bar in the header's colours (Windows 11 caption colours, dark mode on 10), "mC" icon (title bar,
  taskbar, tray, exe). Native frame kept on purpose. Bug found by the self-test: click-through stayed on after toggling it
  off. Not verified: Windows 10 title bar, dragging the slider by hand.
- **HUD.** Two small layered windows drawn with Pillow (`hud.py`, `hudwin.py`): main panel (flight: speed, altitude, heading,
  G, hydrogen/quantum/boost, gear, coupled, MISL/HIT; on foot: vitals, heart rate, body temperature; flashing alert strip)
  and a contracts drawer at a screen edge. Fade when calm, size, monitor, edge, mode, click-through lock, drag-to-move,
  hide unless Star Citizen is in front. Saved in `window.json`. Why not a web page and the CIG policy check: `docs/HUD.md`.
  Bug found: setting `argtypes` on the shared `ctypes.windll.user32` broke pywebview's `move()` (private `WinDLL` handles
  now). Verified: renderers and layer independence by test; the real windows (see-through over live content, drawer
  slides, click-through, edit drag, clean stop) and the self-test; the owner has used it over the game. Not verified:
  Windows 10, long-session CPU (a frame renders in about 5 ms at 15 fps).
- **Drawer hotkey.** Recorded in Settings (HUD, Drawer hotkey). Two methods: Compatibility (default; watches only that
  combination's key state at 60 Hz, nothing registered, the game still gets the keys, a plain F-key such as F10 is allowed)
  and Standard (`RegisterHotKey`; needs a modifier; took the key from the game). Owner result: Standard did not reach the
  app while Star Citizen had focus (probably an elevated game, UIPI; cannot be checked, rule 2); Compatibility did. Settings
  shows how often the combination arrived and which window was in front, and has "Restart as administrator" (UAC prompt,
  `--after-restart`). Verified by tests (parsing, a real registration and conflict, `WM_HOTKEY` routing by posting the
  message to our own window, poller edges and exact modifiers) and the self-test. By rule nothing here sends input.
- **Branding.** "mobiCockpit by TheRealKestryl" (`cockpit.BRAND`) on the page title, header byline (hidden under 1180 px),
  Settings about line, window and pop-out titles, tray tooltip, message boxes, notifications, `START-HERE.txt`; guarded by
  `test_docs.test_branding_is_spelled_out_everywhere`. Not verified: the native title bar and tray tooltip on screen.
- **Tray menu position.** The owner saw the menu far from the cursor. First fix: the tray thread is made per-monitor DPI aware
  (`Tray` subclass, `winfx.per_monitor_aware()`). Still wrong for the owner (hidden-icons flyout). Not reproducible here:
  posting the tray's right-click message to the packaged exe puts the menu exactly at the cursor. Second step: the menu
  opens at `winfx.menu_anchor` and every open is logged to `tray.log`. **Open: see Next action 1.**
- **Broken exe incident.** The owner got a crash dialog "No module named 'cockpit.app'" from a packaged exe. Cause: scratch
  builds made while `cockpit/app.py` had a syntax error from one of my edits (`dist\` was fine). `build.ps1` now compiles
  first, uses `--clean`, fails on PyInstaller's "invalid module named cockpit..." warning, requires `cockpit.app` in the
  archive and deletes the intermediate `build\mobiCockpit\mobiCockpit.exe`.
- **Startup 0.6 s.** The "is a copy already running?" probe cost 0.6 s on every launch (Windows is slow to refuse a
  connection to a free port); the port is now bound first and probed only if that fails.
- **Code review (`1495d6b`).** Fixed: (1) `Game.log` reader crash on logout after more than 50 finished contracts (dict
  changed during a loop); (2) one odd line, a missing timestamp or an unclosed notification could kill or stall the
  reader; (3) a game folder chosen in the page never reached the reader; (4) the telemetry log lost field names after a
  first run (shared dict replaced by a private copy); (5) events on one frame shared a timestamp and one was dropped; (6)
  two copies could share port 8750 silently (second launch now shows the first); (7) a minimised or off-screen window
  position was saved; (8) an unwritable log folder stopped the app; (9) any error ended the telemetry thread; (10) in
  tablet mode a device could post a folder path (`/api/setup` loopback only) and a hostile website could reach the
  server by name (Host check); (11) the splash could stay on top for ever; (12) "session end" was rarely written; (13) a
  damaged `settings.json` was overwritten (kept as `.bad`); (14) Settings worked while the cockpit lock was on. Faster: one
  JSON encoding per frame, 4 MB reads, no drawing of hidden views, DOM touched only on change.
- **README screenshots** in `docs/img/` come from `--mock-scene flight` / `foot` with `--game-log` pointing at lines of the
  public scrubbed fixtures, captured from a frameless 1600x900 pywebview window with Pillow (headless Edge writes nothing
  on the owner's PC), downscaled and reduced to 256 colours. No real player data.

### What is built (milestone to commit)

| Item | Commit | One line |
|---|---|---|
| Telemetry dashboard (before the plan) | `cbf1f7b` | gRPC client, schema-less decode, classic card UI, logger, mock |
| M0 safety net | `cbf1f7b`, `f67f523` | local git |
| M1 Game.log reader | `b197915` | `LogTail`, parser, `GameTracker`, `State.game`, fixtures |
| M2 Missions card | `ae5a6b9` | active/finished contracts, Activity lines |
| M3 Loadout | `3aeff5d` | `AttachmentReceived` + `StoreItem`, local player only |
| M4 Zone feed + session summary | `f20992b` | HUD notices -> `game.zone` |
| M5 Per-card opacity | `172f746` | classic view slider, saved with the layout |
| M6 Native window (spike, tray) | `1c051c9`, `47f29fc` | pywebview + pystray; close hides to tray |
| D5 Server-side settings | `280ace1` | `/api/settings`, one-time localStorage import |
| M7 Packaging, first-run schema | `edf8ea6` | per-user `labels.json`, setup banner, `build.ps1` |
| Browser fallback, tablet access | `c48dc80` | WebView2 check, tray toggle, LAN guard, safer build |
| Tabbed layout | `0a3dace` | tabs, status strip, auto-switch, lock, deep links, 404 fix |
| Cockpit view redesign + tablet address | `90e9a3a` | rail, tile grids, contracts rail; one tablet URL |
| Docs overhaul, handover protocol | `c664fdf`, `1b5e176` | `AGENTS.md`, hook, docs test |
| Release prep: logs, version, START-HERE | `e62a726` | `%APPDATA%` logs, `__version__`, player text |
| Settings dialog | `47f4ffd` | game folder, sound, version |
| Splash + wordmark | `e411770` | mobiOverlay/mobiThrottle style |
| Code review | `1495d6b` | see above |
| Release v0.1.0 | `ce92c28` (tag) | MIT, changelog, README, GitHub release |
| M8a pop-outs, mock scenes, screenshots | `8dc8116` | see above |
| M8b HUD, window look | `43159dd` | see above |
| Branding, hotkey, tray fix, build hardening | `d3d6d1b` | see above |

Measured: packaged exe page-ready 1.8-2.4 s (about 3.7 s with the splash and the self-test); first-run extraction on the
real exe 0.2 s (176 fields, identical to the dev `labels.json`); the Flight tab fits a 1920x1080 monitor without scrolling.

### Verified vs not verified (as of v0.1.x, kept as history; newer items are under Next action)

**Verified live:** stream decode and vitals; ship instruments; gear/power/quantum changes; speed in m/s; missions
(complete, abandon, fail, logout-clear); loadout swap, store and respawn; zone notices; window position restore on the
second monitor; tray menu and close-to-tray; cockpit view at four viewport sizes with live ship data; first-run
extraction in the packaged exe with an empty data folder; packaged exe with Python removed from PATH and an empty
`%APPDATA%`; simulated missing WebView2; the HUD over the game and the drawer hotkey on the owner's PC.

**Not verified (do these when convenient):**
- Real **touch** use on the tablet (tabs, lock hold-to-unlock, scrolling, the HUD is not for tablets), a real Wi-Fi load of
  `http://192.168.1.40:8750/`, and the Windows Firewall prompt on first LAN use.
- Alert banner and critical-vital flashing/alarm in the dashboard with **real** alerts (forced in tests and by
  `--mock-scene alerts`; audio loudness not heard by the owner); the HUD's alert strip over the real game.
- A real PC **without Python / WebView2** (only simulated), the SmartScreen prompt, and the release zip on a clean PC.
- Windows 10 (title bar colours, tray, HUD).
- A game patch landing while the app runs (extraction is tested; the live reload only by reasoning).
- Taking off shoulders separately from arms; what an expired timed mission logs; very long ship or contract names; the
  manufacturer colours (hex values are our picks; Grey's Market missing).
- Export/Import round trip with the opacity values (code path unchanged).
- The real UAC restart ("Restart as administrator").

### Older open work (2026-12-03 list, kept as history; the current list is under Next action)

1. Done and closed 2026-12-03: tray menu (accepted as is), the F10 hotkey in the game, release `v0.1.1`. Looking for Group was
   looked at and skipped by the owner's decision (`docs/DECISIONS.md`).
2. **Verification debt:** the drawer's server lines over the real game, real missile/critical-vital alerts, real tablet touch.
3. **Release prep, rest:** clean-PC smoke test of the zip (owner), code signing is decided (stay unsigned; SignPath later, optional), a test for the telemetry port fallback.
3b. **Approved 2026-12-03, not built (the owner picks the order; `docs/DECISIONS.md` has the rule changes):**
   - **Keybind buttons** on the dashboard pages, **only through the game's official action calls**, which the owner says CIG will allow for dashboards in the next big release (unverified by us; check patch notes and the LIVE schema before any work). Until then rule 1 is absolute: do not call `TriggerGameAction`. No simulated key presses. Specification: rule 1 in `AGENTS.md`.
   - **Read and list the player's keybinds** (`actionmaps.xml`, read-only; shown in Settings). Needed for conflict alerts: when a key is chosen for a dashboard button, a popup names the game action that already uses it. Decided 2026-12-03: setting a keybind from the dashboard writes the game's own keybind file (`actionmaps.xml`), under the strict specification in rule 2 of `AGENTS.md` (opt-in, game not running, one binding, backup and restore, conflict popup, validated atomic write, logged). Build the read-only reader and the conflict check first; the write comes last.
   - **MFD tab** (built). **Ground tab:** dropped 2026-12-13, the telemetry carries no ground vehicle data.
   - **Hangar page:** ships the player has piloted are added from the log (`ClearDriver` lines give the class name), with a remove action; stored locally.
   - **More overlay alerts:** reminders and alerts from our own data (invites and requests need a server: out for now).
   - **Collapsible HUD:** DONE 2026-12-03 (see the section below).
4. **HUD follow-ups:** more widgets (power, weapons, loadout), per-widget toggles, colour-blind palettes, more hotkeys
   (Show/hide HUD). Pop-out follow-ups: per-window on-top for all, a Debug pop-out, a layout for narrow pop-outs.
5. Per-device layouts for the classic view (layouts are shared by all devices, scaled by width).
6. Quality of life from the original ideas: an OBS-friendly stream view (`?tab=..&bare=1` is most of it),
   death/downed/respawn log from events (only seat events were tested), ship-specific tiles.

### Ideas (nothing claimed)

- Find out what the **COOL** light means (toggle coolers, heat the ship) and update `TELEMETRY.md`.
- Confirm HIT/PROX/MISL semantics once seen live (MISL major was only forced in tests).
- Per-ship profiles beyond layout. 3D ship models need a separate, permitted source (not from game
  files; rights risk) and are not planned.
- A one-click launcher/shortcut.

### Things that are easy to get wrong

Full list in `AGENTS.md` "Gotchas". The short version: missing field = 0 but `None` = no value; the owner's app owns port
8750 (test on 8751, stop by port); never rebuild `dist\` while the exe runs, and the only exe to run is
`dist\mobiCockpit\mobiCockpit.exe`; the exe bundles `index.html` so UI changes need a rebuild; scrub and show fixtures
before committing them; heredoc escaping can inject control characters (and break a source file: compile before
building); never set `argtypes` on `ctypes.windll.*`; screen grabs of the owner's desktop may show the game: delete them.

### History notes worth keeping

- 2026-12-02: a syntax error from one scripted edit produced a broken exe and a crash dialog for the owner. Compile and run
  the tests before any build; `build.ps1` now enforces it.
- 2026-12-01 code review: the worst finds were silent ones (two copies sharing a port, a reader thread that
  died without a trace, a logger holding a private empty dict). When a thread can die, its status must show it.
- 2026-12-01: studied a competing dashboard's files and screenshots for layout principles only (its own
  license forbids reuse); decision recorded in `DECISIONS.md`.
- 2026-12-01 incident: rebuilding `dist\` under a running exe half-deleted it ("Cannot find win-arm64"
  dialog). Fixed in `tools/build.ps1`; recorded in `AGENTS.md` Gotchas.
- A fixture bug class to remember: a stray control character (from escaping) once disabled the
  armistice zone regex; tests caught it. Check files for control characters after scripted edits.

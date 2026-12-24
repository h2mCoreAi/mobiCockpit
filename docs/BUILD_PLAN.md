# Build plan: Game.log features, then native window and packaging

> **History:** M0 to M8 are built and released; the current state is in `AGENTS.md` section 4 and `PROGRESS.md`.

Written 2026-12-02 for the agent that will build it. Read `AGENTS.md` first (hard rules,
testing on port 8751, stop by port). Background and evidence: `NEXT_VERSION_OUTLINE.md`.
Decisions: `DECISIONS.md`. Work milestone by milestone; each ends with tests passing and a
short note in `PROGRESS.md`. Do not start a milestone whose owner decision is still open.

## Status (updated 2026-12-02; the live status is in `PROGRESS.md`)

M0-M8 are **done and committed**, and v0.1.0 is released on GitHub (hashes in `PROGRESS.md`); later work is unreleased. The milestone text
below is kept as the original plan and reasoning; where the build differs, this is what actually
happened:

- M1: multi-line notifications continue on *timestamped* lines; the in-game marker is
  `Loading GameModeRecord='SC_Default'`; see `docs/GAMELOG.md` for the verified formats.
- M3: live-confirmed with the owner; a burst of 15+ persistent attachments replaces the loadout.
- M6: window host built with pywebview + pystray as planned, plus a browser fallback when WebView2 is
  missing and an opt-in tablet (LAN) toggle. D5 (server settings) done.
- M7: `build.ps1` also refuses to build over a running exe and checks the WebView2 runtime folders.
- Not in the original plan, added later at the owner's request: the tabbed **cockpit view** (rail, tile
  grids, contracts rail, status strip, auto-switch, cockpit lock, deep links) which is now the default; the
  classic card board remains as an option.
- Also added after the plan: Settings dialog, startup splash and wordmark, a code review pass (single instance per port,
  hardened LAN mode, resilient readers), and the public release (MIT, `CHANGELOG.md`). See `DECISIONS.md`.
- M8 is built: pop-out windows (`8dc8116`) and the HUD overlay (`43159dd`); the CIG policy check and the design are in `DECISIONS.md` and `HUD.md`.

## Principles

- **No rewrite.** Keep `index.html`, the SSE server, `State`, and the card/layout system.
  Add alongside them.
- **Read-only.** `Game.log` is read with open-read-close polling; nothing is written to
  game folders; no game process handles; no input.
- **One data path.** New sources feed `State`; the browser only renders `/events`.
- **Stdlib only** for new backend code until milestone 6 (window host).
- **Unknowns are shown, not hidden.** Anything unrecognised is displayed raw and logged.

## Owner decisions

**All five accepted by the owner on 2026-12-02, as recommended below.** M0's git init is
approved (local only, never push).

| ID | Question | Recommendation | Needed by |
|---|---|---|---|
| D1 | `git init` + first commit, no remote? | Yes, before M1 | M1 |
| D2 | How to find `Game.log` for other players? | `--game-log` arg, then a saved setting, then common install paths. No process lookup | M1 |
| D3 | Window host for the native window | pywebview (WebView2) + pystray, packaged with PyInstaller one-folder. Same language, same page | M6 |
| D4 | How do other players get `labels.json`? | Don't ship it. The app runs the existing extractor on the player's own `StarCitizen.exe` on first start and after a patch | M7 |
| D5 | Where do layouts live once there's a native window? | Move from browser `localStorage` to a settings file via `/api/settings`, with one-time import of existing layouts | M6 |

## Milestone 0: safety net (small)

- After D1: `git init`, commit the current tree (`.gitignore` already excludes logs, venv,
  labels). Owner's OK required; never push.
- Done when: clean `git status` after the commit.

## Milestone 1: Game.log reader (backend only)

New `cockpit/gamelog.py`, three layers so each is testable alone:

1. **Tailer** `LogTail(path)`:
   - Every 0.5 s: open in binary, seek to saved offset, read to EOF, close. Never keep the
     file open: the game renames `Game.log` into `logbackups` at start and an open handle
     could block that.
   - Keep an incomplete last line in a buffer until its newline arrives.
   - Detect a new log: file shorter than the offset, or the first line ("Log started on ...")
     changed. Then reset offset to 0 and emit a `log_reset` event.
   - Decode UTF-8 with `errors="replace"`.
   - Join continuation lines: a line not starting with `<20` belongs to the previous entry
     (notifications can span lines, for example "Objective Complete: ...").
2. **Line parser** `parse_line(text) -> Event | None`: regexes keyed on the tag in `<...>`.
   Returns small dicts such as `{"kind": "mission_end", "mission_id", "completion", "reason", "t"}`.
   Tags to handle in M1:
   - `SHUDEvent_OnNotification`: "Contract Accepted:", "Contract Complete:", "Contract
     Failed:", "New Objective:", "Objective Complete:", zone texts. Use the `MissionId`
     on the same line. Ignore the `UpdateNotificationItem` repeats.
   - `ObjectiveUpserted` (mission_id, objective_id, state).
   - `MissionEnded` (mission_id, mission_state).
   - `EndMission` (MissionId, CompletionType, Reason). **The single end event.**
   - `PlayerLeft` (mission_id). Informational only.
   - Session markers: `gamerules="SC_Frontend"` channel lines (menu) and `SC_Default`
     (in game), `Log started on`.
   - Explicitly ignored: `GenerateLocationProperty`, `AddToPlayerDataBank`,
     `ATC_Reset_*`, `Subsumption`.
3. **Tracker** `GameTracker` (pure state machine, no I/O):
   - `missions`: by `mission_id`: title, rep text (`[100 Rep]`), flags (`[BP]` labelled
     "unconfirmed"), objectives (id, text, state), status, accepted_at, ended_at.
   - Repeated "Contract Accepted" for a known id: update, don't duplicate.
   - End mapping: `Complete` -> completed, `Fail` -> failed, `Abandon` -> abandoned,
     anything else -> `ended_unverified` with the raw values.
   - Menu session start or `log_reset`: every open mission -> `cleared_by_logout`.
   - On start the whole current file is replayed (offset 0) so state is rebuilt; events
     replayed before "now" are marked historical so the UI doesn't alert on them.
   - Keeps the last 50 finished missions.

Wiring:
- `State` gets a `game` dict and `set_game(d)` which bumps `seq` (same pattern as
  `set_status`). `snapshot()` adds `"game"`. No other `State` changes.
- `__main__.py`: new thread `gamelog.run(path, state, stop, log_dir)`; new args
  `--game-log PATH` and `--no-gamelog`. If the file is missing, `game.status` says so and
  the tailer keeps checking every 5 s.
- Files written (in `logs/`, already gitignored): `missions.log` (one line per mission
  start/end with raw `EndMission` text) and `unknown_events.log` (unknown CompletionType or
  unknown tags in `[Missions]`). Rotate at 1 MB, one backup, reusing the pattern in
  `logger.py`.

Tests (`tests/test_gamelog.py`, plain asserts like the existing file):
- Fixture `tests/fixtures/gamelog_missions.log`: scrubbed excerpt of the real lines from
  2026-12-02 (complete, abandon, fail, logout, duplicate accept, multi-line notification).
  Replace the handle with `TestPilot`, player/item ids with fake numbers, keep GUID shape.
  The agent must show the owner the fixture before saving it.
- Cases: each end type; duplicate accept; logout clears; unknown CompletionType ->
  unverified + unknown log line; truncated file triggers reset; partial line buffered;
  continuation line joined; noise ignored.

Done when: tests pass; a run on port 8751 against the owner's real log shows the right
`game.missions` in `/api/state`; the instance is stopped.

## Milestone 2: Missions card (UI)

- `index.html`: new `.panel` `p-missions` (shown on foot and in ship). Active missions
  first (title, rep, current objective), then the last few finished ones with a colored
  status word (completed green, failed red, abandoned amber, cleared grey, unverified
  shows raw text).
- `updateMissions()` called from `onState()`; add an entry to `defaults()` for both layouts.
- Mission start/end lines go to the existing Activity card. Historical events don't.
- Check: element ids match `$()` lookups and `defaults()`; no console errors at 1500 px.

Done when: card renders live data from the owner's game and from the fixture.

## Milestone 3: Loadout (needs one live check first)

- Before coding: owner changes armor in game; agent reads the log to confirm
  `AttachmentReceived` (and any detach/remove tag) for a swap and for respawn.
- Tracker keeps `loadout` by port (`Armor_Helmet`, `Armor_Undersuit`, `wep_sidearm`, ...)
  for the local player's handle only. Item names are class names; show them tidied
  (underscores to spaces), labelled as raw names. No game-file lookups for nicer names.
- Card `p-loadout` (foot layout).

## Milestone 4: Location feed and timeline

- Zone notifications ("Entered ... Jurisdiction", armistice enter/leave, monitored space)
  -> `game.zone` (current) and Activity entries.
- Optional session summary: missions done/failed this session, aUEC change (already known
  from telemetry).

## Milestone 5: Per-card opacity (small, independent)

- Add `o` (opacity 0.2-1.0) to each card's layout entry; default 1. Slider in the card's
  existing edit affordance; applied as CSS `opacity` on the panel background (text stays
  readable). Saved and exported with layouts as today.

## Milestone 6: Native window (after D3, D5)

- Spike first (half a day): pywebview window loading `http://127.0.0.1:<port>`, pystray
  icon with Show/Hide/Always on top/Quit, window position saved. Measure startup time and
  folder size with PyInstaller. Report to the owner before going further.
- `cockpit/app.py`: starts the server thread, then the window. `python -m cockpit` stays
  browser-only, so nothing breaks.
- D5: `/api/settings` GET/POST backed by `settings.json` (next to the app, or
  `%APPDATA%\mobiCockpit`). `index.html` reads layouts from it, falls back to
  `localStorage`, and copies old layouts over once.
- Main-window toggle and tray item for overlay edit/play mode are added as disabled
  placeholders here, so M8 doesn't touch the shell again.

## Milestone 7: Packaging (after D4)

- PyInstaller one-folder build script `tools/build.ps1`; output `dist/mobiCockpit/`.
- First run: pick or confirm the game folder (D2), run schema extraction from the
  player's own exe if `labels.json` is missing or the game version changed.
- No CIG assets, no logs, no `labels.json`, no `schema_dump.json` in the package.
- Smoke test on a clean Windows user without Python, if the owner can.

## Milestone 8: Pop-outs and overlay (done; see `HUD.md`, the text below is the original plan)

- Pop-out: `/?card=p-missions` renders one card; host opens it as a frameless window with
  saved position and opacity.
- Overlay (Borderless only): transparent, topmost, no-activate window holding popped
  cards; play mode click-through, edit mode interactive. Read CIG's current policy on
  overlays first and record it in `DECISIONS.md`.

## Risks to watch

- **Log format changes per patch.** Tags are the contract; unknown-event logging is the
  early warning. Re-check the fixture after each patch.
- **Holding the log open** could interfere with the game's own rotation. Hence
  open-read-close polling.
- **Large logs** (tens of MB late in a session): initial replay reads the whole file once;
  parse only lines containing `<` tags of interest (cheap substring check first).
- **Privacy:** logs and fixtures can contain the handle and other players' names. Fixtures
  are scrubbed; nothing from `Game.log` is sent anywhere.
- **localStorage layouts** don't follow the user into a WebView2 window. D5 solves it;
  until then, export/import.

## Out of scope

Key presses, `TriggerGameAction`, editing `USER.cfg`/keybinds, memory or process access,
party/social servers, ship models from game files, OBS stream view.

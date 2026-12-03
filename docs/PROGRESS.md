# Progress

Status and open work. Read `AGENTS.md` first (rules, architecture, commands). Rationale for choices:
`docs/DECISIONS.md`. HUD research and design: `docs/HUD.md`. API and log facts: `docs/TELEMETRY.md`, `docs/GAMELOG.md`.
Update this file in the same commit as any change (see "Handover protocol" in `AGENTS.md`).

## Next action (the next session starts here; rewrite this after every commit)

**Task: close the open owner-test items, then release 0.1.1.** The owner has not named a different priority; if their
message does, do that instead.

Context: since `v0.1.0` the app gained pop-out windows, window opacity and a styled title bar, the HUD with its contracts
drawer and hotkey, branding, and many fixes (see "Since v0.1.0" below and `CHANGELOG.md` "Unreleased"). The owner has been
testing it; two items are still open, and a third is waiting for a rebuild (the server card).

Steps:
1. **Tray menu position.** The owner saw the tray's right-click menu appear far from the cursor (about 1/1.25 of the
   cursor position) from the hidden-icons flyout, even after the DPI fix. The app now logs every menu open to
   `%APPDATA%\mobiCockpit\tray.log` (cursor numbers and the menu window's real rectangle). Ask the owner to right-click
   the tray icon once, read that file, and fix from the numbers (compare `GetCursorPos`, `GetPhysicalCursorPos`,
   `for_menu_window` and the menu rectangle). If the menu is now correct, delete this item.
1b. **Server card needs a rebuild.** `dist\mobiCockpit` predates the server information feature (`877ad14`). When the owner has quit the app:
   rebuild (`tools\build.ps1`), relaunch, and ask them to look at the Missions tab Server card, the status chip and the HUD drawer
   lines over the real game. The owner said not to worry about the tray menu for now: leave item 1 until they raise it.
2. **Hotkey in the game.** The owner's drawer hotkey is plain `F10` on the Compatibility method (default). Ask whether it
   now toggles the drawer in the game; if not, check the press counter in Settings (HUD, Drawer hotkey).
3. **Release 0.1.1** only when the owner says so, following `AGENTS.md` section 3b: bump `cockpit/__init__.py`, turn
   `CHANGELOG.md` "Unreleased" into `[0.1.1]` with its link line, update the README download name, all eight test files,
   `tools\build.ps1` (owner's exe closed), smoke-run the build in a scratch `%APPDATA%`, commit, tag, push, zip,
   `gh release create`.

Acceptance: every test passes; the tray menu opens at the cursor on the owner's PC; the hotkey works in the game; for the
release, the zip contains no CIG data (the build check enforces it) and the release notes match the CHANGELOG.
Never rebuild `dist\` while the owner's exe runs.

## Current status

- **Date / HEAD:** 2026-12-03, `877ad14` on `main`, pushed. Release `v0.1.0` is the tag on `ce92c28`; `main` is 8 commits
  ahead of it.
- **Working tree:** clean after this status fix. Remote `origin` = https://github.com/h2mCoreAi/mobiCockpit
  (public, MIT).
- **Tests (all must pass):** `tests/test_wire_and_stream.py` (10), `test_gamelog.py` (27), `test_settings.py` (22),
  `test_schema.py` (5), `test_splash.py` (3), `test_winfx.py` (5), `test_hud.py` (21), `test_docs.py` (5): 98 in all.
- **Running next to a live game:** yes, verified on LIVE 4.10.201.48085 (stream, `Game.log`, contracts, loadout; the HUD
  and drawer hotkey were used by the owner over the game).
- **Build:** `dist\mobiCockpit` (51.2 MB) was last rebuilt on 2026-12-02 from `d3d6d1b` (the owner runs it); it lacks the server information feature (`877ad14`). The release zip
  (`mobiCockpit-0.1.0-win64.zip`) is the older `v0.1.0` build and lacks everything under "Since v0.1.0".
- **Published:** `LICENSE` (MIT), `THIRD_PARTY_NOTICES.md`, `CHANGELOG.md`, README, tag `v0.1.0` and its release (unsigned,
  SmartScreen warns). Privacy scan before publishing: no personal names, paths or handles in tracked files; fixtures use
  the nickname "TestPilot". Not verified: the release zip on a clean PC.

## Server information (commit `877ad14`)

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

## Since v0.1.0 (committed, unreleased)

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

## What is built (milestone to commit)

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

## Verified vs not verified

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

## Open work (priority order)

1. **Tray menu position** and **hotkey in the game**: Next action 1 and 2.
2. **Release 0.1.1** when the owner says so (Next action 3).
3. **Release prep, rest:** clean-PC smoke test of the zip (owner), decide on code signing.
4. **HUD follow-ups:** more widgets (power, weapons, loadout), per-widget toggles, colour-blind palettes, more hotkeys
   (Show/hide HUD). Pop-out follow-ups: per-window on-top for all, a Debug pop-out, a layout for narrow pop-outs.
5. Per-device layouts for the classic view (layouts are shared by all devices, scaled by width).
6. Quality of life from the original ideas: an OBS-friendly stream view (`?tab=..&bare=1` is most of it),
   death/downed/respawn log from events (only seat events were tested), ship-specific tiles.

## Ideas (nothing claimed)

- Find out what the **COOL** light means (toggle coolers, heat the ship) and update `TELEMETRY.md`.
- Confirm HIT/PROX/MISL semantics once seen live (MISL major was only forced in tests).
- Per-ship profiles beyond layout. 3D ship models need a separate, permitted source (not from game
  files; rights risk) and are not planned.
- A one-click launcher/shortcut.

## Things that are easy to get wrong

Full list in `AGENTS.md` "Gotchas". The short version: missing field = 0 but `None` = no value; the owner's app owns port
8750 (test on 8751, stop by port); never rebuild `dist\` while the exe runs, and the only exe to run is
`dist\mobiCockpit\mobiCockpit.exe`; the exe bundles `index.html` so UI changes need a rebuild; scrub and show fixtures
before committing them; heredoc escaping can inject control characters (and break a source file: compile before
building); never set `argtypes` on `ctypes.windll.*`; screen grabs of the owner's desktop may show the game: delete them.

## History notes worth keeping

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

# Progress

Status and open work. Read `AGENTS.md` first (rules, architecture, commands). Rationale for choices:
`docs/DECISIONS.md`. API and log facts: `docs/TELEMETRY.md`, `docs/GAMELOG.md`. Update this file in the
same commit as any change (see "Handover protocol" in `AGENTS.md`).

## Next action (the next session starts here; rewrite this after every commit)

**Task: M8a pop-out windows (one tab in its own window).** The owner has not named a different priority; if
their message does, do that instead.

Context: the Settings panel and the splash/wordmark are done. Goal: open Flight / On foot / Missions in their own
native window (`/?tab=X&bare=1` already serves a bare page), remembering position, size and on-top per
window, from the tray menu and a right-click or button on a tab. Steps: (1) add a window manager to
`cockpit/app.py` (pywebview create_window per tab, positions in `window.json`); (2) tray entries per tab;
(3) tests for the saved-geometry logic, `--selftest` coverage; (4) verify with `--mock` on 8751, then docs and
ask for "Commit". Never rebuild `dist` while the owner's exe runs. 
Acceptance: every test passes; a tab opens in its own window, position/size/on-top survive a restart; the main
window and tray still work.

After it: the overlay (read CIG's overlay
policy first, record in `DECISIONS.md`).

## Current status

- **Date / HEAD:** 2026-12-01, `47f4ffd` plus the splash/wordmark (uncommitted until the owner says "Commit").
- **Working tree:** splash, wordmark, Settings-panel follow-ups. No remote; nothing pushed.
- **Tests (all must pass):** `tests/test_wire_and_stream.py` (6), `test_gamelog.py` (17),
  `test_settings.py` (12), `test_splash.py` (3), `test_schema.py` (5), `test_docs.py` (4).
- **Running next to a live game:** yes, verified on LIVE 4.10.201.48085 (packaged exe on port 8750 and
  source on 8751 against the owner's game, in a Gladius with 2 active contracts and 19 loadout items).
- **Build:** `dist` (51.1 MB) rebuilt 2026-12-01 from the working tree (part 1 + Settings panel); rebuild after UI/Python changes while the exe is closed.
- **Release prep part 1 (new):** logs default to `%APPDATA%\mobiCockpit\logs` when frozen
  (`runner.default_log_dir`); `__version__ = "0.1.0"` in the header, window title, tray tooltip and the
  `version` key of `/api/state` and `/events`; `tools/START-HERE.txt` is copied into the package by
  `build.ps1`. Verified: all tests; a test build in a scratch folder, run with `--mock --selftest` and a scratch
  `%APPDATA%`: `telemetry.log` appeared under `%APPDATA%\mobiCockpit\logs`, none under `_internal`,
  `START-HERE.txt` present, `/api/state` returned version 0.1.0, selftest passed. Not verified: the window title
  and tray tooltip visually, the header version in a screenshot, `missions.log`/`unknown_events.log` in the
  packaged exe (same code path, but created only when a log line occurs; the mock has no Game.log).
- **Splash and wordmark (new, uncommitted):** `cockpit/splash.py` reproduces the mobiOverlay/mobiThrottle splash (text "mobiCockpit" / "by TheRealKestryl") and the page header uses the same two-tone Orbitron wordmark. Verified: render test; the splash on the real screen at 125% scaling (crisp, centred, transparent corners, closes); header in the browser pane; a scratch packaged build bundles the font and passes `--selftest` (the splash flashes on screen during it). Not verified: the splash timing on a cold start, a dismiss-by-click, and the owner's `dist` (not rebuilt after this change).
- **Settings panel:** header Settings button opens a dialog: game folder (POST /api/setup), sound, version; tablet access stays tray-only by design. Verified in the browser pane with --mock on 8751 (opens, sound toggles, bad folder shows the server error, version shown). Not verified: a successful folder change on a real game, the packaged exe's dialog, the 390x844 layout.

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
| M8 pop-outs / overlay | not started | see Open work |

Measured: packaged exe page-ready 1.8-2.4 s; first-run extraction on the real exe 0.2 s (176 fields,
identical to the dev `labels.json`); the Flight tab fits a 1920x1080 monitor without scrolling.

## Verified vs not verified

**Verified live:** stream decode and vitals; ship instruments; gear/power/quantum changes; speed in m/s;
missions (complete, abandon, fail, logout-clear); loadout swap, store and respawn; zone notices;
window position restore on the second monitor; tray menu and close-to-tray; cockpit view at four
viewport sizes with live ship data; first-run extraction in the packaged exe with an empty data folder;
packaged exe with Python removed from PATH and an empty `%APPDATA%`; simulated missing WebView2.

**Not verified (do these when convenient):**
- Real **touch** use on the tablet (tabs, lock hold-to-unlock, scrolling), a real Wi-Fi load of
  `http://192.168.1.40:8750/`, and the Windows Firewall prompt on first LAN use.
- Alert banner and critical-vital flashing/alarm in the **new view** with real alerts (missile/hit
  warnings and low vitals were only forced in tests; audio loudness not heard by the owner).
- A real PC **without Python / WebView2** (only simulated), and the SmartScreen "unknown publisher" prompt.
- A game patch landing while the app runs (extraction is tested; the live reload only by reasoning).
- Taking off shoulders separately from arms; what an expired timed mission logs; layouts with very long
  ship or contract names; the manufacturer colours (hex values are our picks; Grey's Market missing).
- Export/Import round trip with the opacity values (code path unchanged).

## Open work (priority order)

1. **Release prep, rest:** zip packaging, clean-PC smoke test (owner), decide on code signing. (Logs location, version and
   START-HERE.txt are done, see Current status.)
2. **M8a pop-out windows:** one tab per window (`/?tab=X&bare=1` exists), remembered position/size/on-top,
   tray entry and right-click on a tab. Disabled tray placeholder "Overlay edit / play mode (later)" exists.
3. **M8b game-screen overlay:** Borderless only; **first read CIG's current third-party overlay policy and
   record it in `docs/DECISIONS.md`**. Owner plays fullscreen, so this is last.
4. Per-device layouts for the classic view (layouts are shared by all devices, scaled by width).
5. Quality of life from the original ideas: an OBS-friendly stream view (`?tab=..&bare=1` is most of it),
   death/downed/respawn log from events (only seat events were tested), ship-specific tiles.

## Ideas (nothing claimed)

- Find out what the **COOL** light means (toggle coolers, heat the ship) and update `TELEMETRY.md`.
- Confirm HIT/PROX/MISL semantics once seen live (MISL major was only forced in tests).
- Per-ship profiles beyond layout. 3D ship models need a separate, permitted source (not from game
  files; rights risk) and are not planned.
- A one-click launcher/shortcut and README screenshots.

## Things that are easy to get wrong

Full list in `AGENTS.md` "Gotchas". The short version: missing field = 0 but `None` = no value; the
owner's app owns port 8750 (test on 8751, stop by port); never rebuild `dist\` while the exe runs; the exe
bundles `index.html` so UI changes need a rebuild; scrub and show fixtures before committing them;
heredoc escaping can inject control characters.

## History notes worth keeping

- 2026-12-01: studied a competing dashboard's files and screenshots for layout principles only (its own
  license forbids reuse); decision recorded in `DECISIONS.md`.
- 2026-12-01 incident: rebuilding `dist\` under a running exe half-deleted it ("Cannot find win-arm64"
  dialog). Fixed in `tools/build.ps1`; recorded in `AGENTS.md` Gotchas.
- A fixture bug class to remember: a stray control character (from escaping) once disabled the
  armistice zone regex; tests caught it. Check files for control characters after scripted edits.

# Progress

Status and open work. Read `AGENTS.md` first (rules, architecture, commands). Rationale for choices:
`docs/DECISIONS.md`. API and log facts: `docs/TELEMETRY.md`, `docs/GAMELOG.md`. Update this file in the
same commit as any change (see "Handover protocol" in `AGENTS.md`).

## Next action (the next session starts here; rewrite this after every commit)

**Task: release 0.1.1 once the owner has tried the pop-outs.** The owner has not named a different priority;
if their message does, do that instead.

Steps:
1. Ask the owner to try the rebuilt exe (pop-outs and their opacity/pin on their monitors, the title bar, Settings,
   the alerts scene `mobiCockpit.exe --mock --mock-scene alerts --port 8751`) and fix what they report.
2. Only when they say so: release 0.1.1 by AGENTS.md section 3b (bump `cockpit/__init__.py`, move the
   "Unreleased" CHANGELOG section to `[0.1.1]`, rebuild, tag, push, `gh release create` with the zip).
3. Then M8b, the game overlay: read CIG's current third-party overlay policy first and record it in `DECISIONS.md`.

Acceptance (for 0.1.1): all tests pass, the packaged self-test passes (pop-out keys included), the zip contains no
CIG data, the release notes match the CHANGELOG. Never rebuild `dist\` while the owner's exe runs.

## Current status

- **Date / HEAD:** 2026-12-02, `43159dd` (committed, not pushed) plus the drawer hotkey below (uncommitted until the owner says "Commit").
  Release `v0.1.0` is the tag on `ce92c28`.
- **Working tree:** drawer hotkey, uncommitted. Remote `origin` = https://github.com/h2mCoreAi/mobiCockpit
  (public, MIT); `main` and tag `v0.1.0` pushed; GitHub release `mobiCockpit-0.1.0-win64.zip` published.
- **Branding (new, uncommitted):** "by TheRealKestryl" added wherever "mobiCockpit" is spelled out for a person: page title,
  header byline (hidden under 1180 px wide), Settings about line, window / pop-out titles, tray tooltip, message boxes,
  tray notifications, the HUD window name, `START-HERE.txt` (the splash, README and LICENSE already had it). One constant:
  `cockpit.BRAND`. Guarded by `test_docs.test_branding_is_spelled_out_everywhere`. Verified: the header in the browser pane
  (no overflow), tests. Not verified: the native window and tray tooltip on screen (strings are set in code).
- **Broken exe (new, uncommitted):** the owner got a crash dialog "No module named 'cockpit.app'" from a packaged exe. Cause: scratch/work-folder builds made while
  `cockpit/app.py` had a syntax error from one of my edits (the `dist\` exe from 7:38 PM was fine: its self-test ran). Fixed the source and hardened
  `build.ps1` (compile check, `--clean`, warn-file check, archive check, removes the intermediate exe). Verified: the checks fail on the old broken
  build's files, a clean build passes, its self-test passes.
- **Tray menu position (new, uncommitted):** the owner saw the tray's right-click menu appear far from the cursor. Cause: the
  pystray thread (and its windows) were created before pywebview switched the process to system-DPI-aware, so the cursor
  position (real pixels) and the menu window (scaled) disagreed at 125 %. Fix: `Tray` subclass puts its thread in per-monitor
  v2 mode before it creates anything. Verified: unit test of the awareness call on a fresh thread, `--selftest` reports
  `tray_dpi_aware: true`. The owner still saw the menu far from the cursor (about 0.8x the position, i.e. 1/1.25) after that fix, from the
  hidden-icons flyout. I could not reproduce it: posting the tray's own right-click message to a packaged exe puts the menu exactly at the cursor (dx=dy=0).
  So the menu now opens at `winfx.menu_anchor` (cursor converted for the menu window) and every open is logged to `%APPDATA%\mobiCockpit\tray.log`
  (cursor numbers + the menu's real rectangle). **Next: owner right-clicks the tray icon once and I read `tray.log`.**
- **Hotkey in game (uncommitted):** the owner bound Ctrl+F10; it works on the desktop and not while Star Citizen has focus. Most
  likely cause: the game (or launcher) runs as administrator, and Windows (UIPI) then withholds hotkeys and key state from a
  normal program. Not checkable by us (opening the game process is forbidden). Added: press counter and front-window title in
  Settings (the owner can see whether presses arrive in game), a "Hotkey method" select (Standard = RegisterHotKey,
  Compatibility = watch only that combination's key state at 60 Hz, nothing registered, the game still gets the keys), and
  "Restart as administrator" (Settings button and tray item; UAC prompt; `--after-restart` waits for the old copy). Also fixed:
  every launch lost 0.6 s probing for a twin before binding (now bind first, probe only on failure).
  - Verified: 90 tests (poller edge/exactness/Win key, relaunch command, port wait, diagnostics, mode switching), `--selftest`
    with poll mode and the counters, the Settings controls in the browser pane. Not verified: whether the owner's game is
    elevated, whether Compatibility works over the game (key state may be withheld too if elevated), the real UAC restart.
  - **Result from the owner:** the standard method does not work with the game focused; Compatibility does. So Compatibility is now the
    default (`hotkey_mode: poll`) and allows a plain key such as F10 (F-keys, Insert/Delete/Home/End/Page, numpad digits; never
    letters/digits/arrows/Space). The standard method keeps requiring a modifier and says so (`hotkey_error`) if given a plain key.
    An existing saved `hotkey_mode: system` stays until changed in Settings. Verified: 92 tests, `--selftest` (poll mode with a plain
    F10), the recording UI in both modes. Not verified: a real press of plain F10 in the game by the owner.
- **Drawer hotkey (uncommitted):** Settings, HUD, "Drawer hotkey": Record (press the keys; Esc cancels), Clear. Stored as
  text such as `Ctrl+Alt+C` in `window.json` (`hud.hotkey`). A modifier is required except F13-F24; Ctrl+Alt+Delete refused.
  The app registers it with plain `RegisterHotKey` (no keyboard hook) only while the HUD is showing and the drawer is on, and
  releases it while the page records and when the HUD is hidden; if another program owns the combination the Settings row
  says so. This reverses the earlier "no hotkey" choice at the owner's request (DECISIONS.md).
  - Verified: 84 tests (parsing table, a real window registering, a conflicting registration refused, `WM_HOTKEY` routed to
    the drawer toggle by posting the message to our own window, registration following HUD state); `--selftest` (registered,
    toggles the drawer, paused while recording, bad value dropped); the recording UI in the browser pane (bare key refused,
    Ctrl+Alt+Delete refused, Ctrl+Alt+C saved, Esc keeps the old one, F13 accepted, Clear).
  - Not verified: pressing a real key combination (by rule nothing here sends input), the combination over the real game,
    and how a game that reads keys through raw input reacts to a swallowed combination.
- **HUD batch (commit `43159dd`):** owner asked for a HUD mode (auto flight/foot, contracts as an edge drawer, parts that
  fade independently so nothing needed becomes invisible). Research, review and design: `docs/HUD.md`.
  - CIG policy: no published rule for overlays; a separate topmost window that only reads our own state is the low-risk
    kind (no injection, no input, no focus steal); owner accepts the residual risk; opt-in, off by default.
  - Why it draws itself: WebView2 cannot be see-through per pixel (measured). `hud.py` renders four layers (Backdrop,
    Outline, Labels, Values) with Pillow, each with its own opacity, plus an alert layer that is never faded;
    `hudwin.py` shows them in layered Win32 windows with true per-pixel alpha.
  - Two windows: main panel (flight: speed/altitude/heading/G, hydrogen/quantum/boost bars, gear, coupled, MISL/HIT;
    on foot: health/O2/food/water, heart rate, body temp; alert strip) and a contracts drawer (slim tab with count at
    the screen edge; click to slide out the active contracts; closes on click or after N seconds away).
  - Also: Fade when calm (eases down while nothing is wrong and the pointer is away, back at once on an alert or
    pointer), size, monitor, edge, mode (auto/flight/foot), click-through lock, drag-to-move edit mode, hide unless
    Star Citizen is in front. Start: header HUD button, tab right-click menu, tray, Settings. Saved in `window.json`.
  - Bug found: setting `argtypes` on the shared `ctypes.windll.user32` broke pywebview's `move()`; all three of my
    Win32 modules now use private `WinDLL` handles (AGENTS.md gotcha).
  - Verified: 81 tests (renderers, layer independence, alert strength, drawer, a real hidden window, endpoint);
    standalone run of the real windows (see-through over live content with solid text, drawer slides, click-through
    on/off, edit drag flag, clean stop); `cockpit.app --selftest` with the HUD (hud_running, context, click-through,
    edit, drawer open/close, layers clamped); the page (menu, HUD button, every Settings control, clamping) against a
    stub host in the browser pane.
  - Not verified: the HUD over the real game (needs Borderless/windowed; owner to try), dragging it by hand, clicking the
    drawer by hand, two-monitor placement beyond the unit tests, Windows 10, CPU cost over a long session (a frame
    renders in about 5 ms at 15 fps by measurement).
- **Window look batch (uncommitted):** from the owner's first test of the pop-outs (they wanted a transparency
  slider as overlay apps have, and a title bar that blends in).
  - Overlay-style controls: per-window opacity (30 to 100 %) and Pin (always on top) for every pop-out (`#popbar`,
    under the title bar) and for the main window (Settings, "This window"); both saved in `window.json`. Tray:
    "Click-through (mouse passes through)" for all pop-outs (runtime only). New `GET/POST /api/window`.
  - Sleek window: dark title bar in the header's colours (Windows 11 caption/text/border colours; dark mode on 10),
    new "mC" app icon in the title bar, taskbar, tray and the exe file. Native frame kept on purpose (resize, snap,
    maximise, keyboard shortcuts keep working); a fully custom frameless frame was rejected, see DECISIONS.md.
  - Bug found by the self-test: click-through stayed on after toggling it off. Fixed (`fx` clears it explicitly).
  - Verified: 68 tests (the Win32 effects on a real hidden window); `cockpit.app --selftest` from source and from
    a scratch packaged build (fx_titlebar, fx_opacity, fx_saved, fx_clamped, fx_ghost_on/off, fx_main_opacity,
    fx_main_reset all true; exe carries the icon); a real pop-out grabbed from the screen at 70 % (title bar and
    bar match, icon shows, desktop visible through it); the Settings "This window" section in the browser pane
    against a stub window host (slider 55 %, Pin, server state updated).
  - Not verified: the main window's title bar on Windows 10 (only the dark-mode attribute applies there), the
    tray click-through toggle clicked by hand, dragging the slider by hand in the native window, transparency
    over the game in fullscreen (the game must be Borderless/windowed for any overlay to show; untested).
- **M8a batch (commit `8dc8116`):**
  - Pop-out windows: Flight / On foot / Missions in their own native windows from a tab right-click, the tray
    ("Pop out" submenu, ticks show open ones, "Pop-outs always on top") or Settings. One geometry per tab in
    `window.json`, all through `runner.clean_popouts`; pop-outs open at Quit reopen at the next start; closing a
    pop-out never touches the main window. `/?tab=` pages no longer auto-switch tabs.
  - Fixed while testing: at 125 % scaling a minimised window reports -25600 (not -32000), and windows destroyed at
    Quit fire a last junk resize; both used to be saved. Now `on_screen_xy` plus keep-guards.
  - Settings dialog: sections; tablet state and address (read-only); pop-out buttons; game folder disabled with
    a note on non-PC devices; refusals in red. New `GET /api/app`, `POST /api/popout` (loopback only).
  - Mock: game-shaped frames and `--mock-scene demo|foot|flight|alerts`.
  - Touch pass at 820x1180 and 390x844: only the rail vital rows were under 40 px (now 40 on touch/narrow
    screens); no sideways scrolling; dialog fits at 390x844. Word tiles no longer cut off "BREATHABLE"/zone names.
    `color-scheme: dark` so native scrollbars are dark.
  - README screenshots in `docs/img/` (mock data, the public scrubbed fixtures for contracts/loadout).
  - Verified: 63 tests; alerts scene in the browser pane (missile/hit banner, status strip, MISL/HIT lights,
    critical O2 flashing and logged, silence-on-click, "No breathable atmosphere" on EVA); Settings at 390x844
    (bad folder, empty folder); pop-out page at 500x640; `cockpit.app --selftest` from source three times and
    from a scratch packaged build (pop_opened, pop_geometry_saved, pop_reopen_listed, pop_closed,
    main_alive_after_pop_close, pop_restored all true; geometry stable across restarts).
  - Not verified: pop-outs dragged by hand across the owner's monitors, the tray submenu clicked by hand, right-
    click on a tab inside the native window (the page path is tested; the context menu event in WebView2 by
    reasoning), a real tablet. `dist\` rebuilt with this batch for the owner to try.
  - How the screenshots were made: mock `--mock-scene flight` / `foot` with `--game-log` pointing at lines of
    `tests/fixtures/gamelog_missions.log` and the attachment lines of `gamelog_loadout.log`, captured from a
    frameless 1600x900 pywebview window with Pillow, downscaled to 1600 px and reduced to 256 colours.
- **Published (2026-12-02):** `LICENSE` (MIT), `CHANGELOG.md`, README download/disclaimer/license sections. Privacy
  scan before publishing: no personal names, paths or handles in tracked files; fixtures use the nickname
  "TestPilot". The zip is the same `dist\mobiCockpit` build smoke-tested this session (unsigned; SmartScreen warns).
  Not verified: the release zip on a clean PC.
- **Tests (all must pass):** `tests/test_wire_and_stream.py` (10), `test_gamelog.py` (22), `test_settings.py` (22), `test_schema.py` (5),
  `test_splash.py` (3), `test_winfx.py` (5), `test_hud.py` (20), `test_docs.py` (5): 92 in all.
- **Running next to a live game:** yes, verified on LIVE 4.10.201.48085 (packaged exe on port 8750 and
  source on 8751 against the owner's game, in a Gladius with 2 active contracts and 19 loadout items).
- **Build:** `dist\mobiCockpit` (51.2 MB) was rebuilt on 2026-12-02 from the code of commit `1495d6b` (identical to the
  release); rebuild after any UI/Python change while the exe is closed. The release zip is that build.
- **Release prep part 1:** logs default to `%APPDATA%\mobiCockpit\logs` when frozen
  (`runner.default_log_dir`); `__version__ = "0.1.0"` in the header, window title, tray tooltip and the
  `version` key of `/api/state` and `/events`; `tools/START-HERE.txt` is copied into the package by
  `build.ps1`. Verified: all tests; a test build in a scratch folder, run with `--mock --selftest` and a scratch
  `%APPDATA%`: `telemetry.log` appeared under `%APPDATA%\mobiCockpit\logs`, none under `_internal`,
  `START-HERE.txt` present, `/api/state` returned version 0.1.0, selftest passed. Not verified: the window title
  and tray tooltip visually, the header version in a screenshot, `missions.log`/`unknown_events.log` in the
  packaged exe (same code path, but created only when a log line occurs; the mock has no Game.log).
- **Code review (commit `1495d6b`):** whole codebase read; bugs and edge cases fixed, hot paths trimmed.
  Fixed: (1) Game.log reader crashed for the rest of the session when a logout cleared active contracts after more
  than 50 had finished (dict changed during a loop); (2) one odd line, a missing timestamp or a notification that
  never closed could kill or stall the reader; (3) a game folder chosen in the setup form or Settings never reached
  the Game.log reader until restart; (4) the telemetry log showed raw field paths instead of names for the whole
  session after a first run (shared dict replaced by a private copy); (5) two events on one frame could share a
  timestamp and one was dropped from the log and the Activity list; (6) two copies of the app could share port 8750
  silently: a second launch now shows the first one and exits, and a port held by another program gives a clear
  message instead of a crash dialog; (7) a minimised or off-screen window position was saved and reused; every
  move wrote `window.json`; (8) an unwritable log folder stopped the app at start; (9) any unexpected error ended
  the telemetry thread for good; (10) in tablet mode a device on the network could post a folder path for the PC
  to read (`/api/setup` is now loopback only) and a hostile website could reach the local server through its own
  domain name (Host check); (11) the splash could stay on top for ever if the page never loaded; (12) "session
  end" was almost never written to the log; (13) a damaged `settings.json` was overwritten (now kept as `.bad`);
  (14) Settings button worked while the cockpit lock was on.
  Faster: one JSON encoding per frame for all clients; a large Game.log is read 4 MB at a time; the page no longer
  draws the hidden classic board, the hidden Debug table (it was rebuilt every 0.7 s on every tab) or anything
  while the window is hidden; tiles and the alert card change the DOM only when a value changed.
  Verified: 60 tests (16 new); the page with the mock and with injected ship data in both views, no console errors;
  a scratch packaged build: self-test passes with the exclusive port, a second launch reports
  `already_running` and exits, a port held by another program reports `port_error` and exits, "session end" is
  written, `window.json` is saved; the source build on 8751 against the owner's running game: stream connected,
  the real 7 MB Game.log replayed (9 contracts, 2 active, 17 loadout items), no parser errors.
  Not verified: the second-launch "show" bringing a tray-hidden window forward on screen (the request is
  delivered; nobody watched the window), the port-in-use message box itself, a minimise/restore cycle by hand,
  CPU saving measured (only reasoned), a first run with async extraction feeding the logger names, the 403 for a
  real tablet posting `/api/setup`.
- **Splash and wordmark:** `cockpit/splash.py` reproduces the mobiOverlay/mobiThrottle splash (text "mobiCockpit" / "by TheRealKestryl") and the page header uses the same two-tone Orbitron wordmark. Verified: render test; the splash on the real screen at 125% scaling (crisp, centred, transparent corners, closes); header in the browser pane; a scratch packaged build bundles the font and passes `--selftest` (the splash flashes on screen during it). Not verified: the splash timing on a cold start, a dismiss-by-click.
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
| M8a pop-out windows | uncommitted | tab windows, tray submenu, Settings; M8b overlay not started |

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

1. **Release prep, rest:** clean-PC smoke test (owner), decide on code signing. (Logs location, version and
   START-HERE.txt are done, see Current status.)
2. **Owner tries the M8a batch** (pop-outs on real monitors, tray submenu, Settings), then release 0.1.1.
   Follow-ups if wanted: per-window on-top, a Debug pop-out, a layout tuned for narrow pop-outs.
3. **HUD follow-ups after the owner's trial:** more widgets (power, weapons, loadout), per-widget toggles, colour-blind palettes,
   more hotkeys if wanted (Show/hide HUD). Policy and design: `docs/HUD.md`.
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

- 2026-12-01 code review: the worst finds were silent ones (two copies sharing a port, a reader thread that
  died without a trace, a logger holding a private empty dict). When a thread can die, its status must show it.
- 2026-12-01: studied a competing dashboard's files and screenshots for layout principles only (its own
  license forbids reuse); decision recorded in `DECISIONS.md`.
- 2026-12-01 incident: rebuilding `dist\` under a running exe half-deleted it ("Cannot find win-arm64"
  dialog). Fixed in `tools/build.ps1`; recorded in `AGENTS.md` Gotchas.
- A fixture bug class to remember: a stray control character (from escaping) once disabled the
  armistice zone regex; tests caught it. Check files for control characters after scripted edits.

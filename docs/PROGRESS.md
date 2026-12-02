# Progress

One-page status. Last updated 2026-11-30. Rationale for choices is in
`docs/DECISIONS.md`; API facts are in `docs/TELEMETRY.md`.

## State of the project

Working end to end against the owner's live game (LIVE 4.10.201.48085). Not a git
repo, nothing published. Tests: `.venv\Scripts\python tests\test_wire_and_stream.py`
(6 tests, all passing at last run).

## Built

- Schema-less protobuf decoding with schema-typed floats; reconnecting read-only client.
- Schema extraction from the exe on disk (`tools/extract_schema.py`) -> real field names and enums.
- Web UI (single `index.html`), auto-switching between **ship** and **on foot** views:
  - Ship: status lights, power, flight computer, flight display (speed, altitude, vertical
    speed, radar alt, rotating compass), ship state (gear, lights, boost/hydrogen/quantum
    bars), weapons readiness, countermeasures, pilot vitals, status.
  - On foot: ring gauges for vitals, heart-rate trace, environment, wallet (with change since load).
  - Activity log (state changes + game events), Alerts card (invisible until needed, then
    flashes), debug section with raw field table and pins.
  - Modular cards: drag by title, resize from the corner, per-ship layouts, import/export,
    layouts scale with window width.
  - Manufacturer color accent (from class-name prefix) tinting the UI and the outer frame;
    manufacturer name colored and ship name white, centered in the flight card title.
  - Vitals color by level (green/yellow/amber/red); critical (<15%) repeats an audible
    alarm, click the vital to silence it for that episode; no popup for vitals.
- `logs/telemetry.log`: timestamped change log, dead-banded, 5 MB rotation.
- Mock gRPC server for development without the game.

## Verified live vs not

Verified on the owner's game: stream connects and decodes; vitals; ship instruments;
gear/power/quantum/shield changes; speed is m/s; cooler and status lights read as noted
in `TELEMETRY.md`; UI renders at 1500 px wide with no console errors.

**Not verified:**
- Audio alarm loudness/pitch to the owner's ears (logic was tested, sound was not heard).
- Resize handle, layout Export/Import buttons, the red flashing animation in real play.
- A real missile/hit warning (only forced in tests), and real game events in the activity
  log (seat enter/leave etc.) since the server-side capture was added.
- The manufacturer colors are approximate: hue names came from a list the owner supplied
  (source unknown), hex values are our picks. Grey's Market has no entry (prefix unknown).

## Build plan status

- **M0 done (2026-12-01):** local `git init` (branch `main`), first commit `cbf1f7b`, clean
  status, no remote, nothing pushed. Repo-local git identity is a placeholder
  (`mobiCockpit <mobicockpit@localhost>`); change it if you want your own name on commits.
- **M1 built (2026-12-01), awaiting owner OK of the fixture before commit:** `cockpit/gamelog.py`
  (LogTail, parse_line, GameTracker, run), `State.game`/`set_game`, args `--game-log`/`--no-gamelog`,
  `tests/test_gamelog.py` (11 tests pass) and `tests/fixtures/gamelog_missions.log` (scrubbed:
  handle -> TestPilot, ids and GUIDs faked). Live check on :8751 against the real log gave the right
  missions (completed, 2 abandoned, failed, 1 cleared by logout); instance stopped. Python edits need
  a dashboard restart. Findings that differ from the plan: multi-line notifications continue on
  *timestamped* lines (joined while "to queue" is missing); the in-game marker is
  `Loading GameModeRecord='SC_Default'` (menu = `SC_Frontend`); replayed history is not written to
  `missions.log`; unknown tags are logged once per run, live only.

- **M2 built (2026-12-01), uncommitted:** `p-missions` card in `index.html` (both views; active
  missions with rep, `BP?` hint, open objectives; last 8 finished with colored status; unverified shows
  raw values) and `updateMissions()`. Live accept/end lines go to Activity; replayed history and anything
  present at page load do not. Checked on :8751 at 1500 px against the fixture plus a live-appended
  mission: no console errors; instance stopped. Not checked: against the owner's real running game, and
  the ship-view placement (only the on-foot layout was viewed). A browser refresh is enough, no restart.

- **M3 built (2026-12-01), uncommitted, fixture awaiting owner OK:** loadout from `AttachmentReceived`
  and `StoreItem`. Live-confirmed with the owner: a swap logs `EquipItem`, then a `Status[local]`
  placeholder, then `Status[persistent]` for the real item (a new persistent item on a port replaces the
  old one, no detach line); taking a piece off logs `StoreItem` (names the item, not the port, so it is
  removed by entity id); a respawn re-sends the whole loadout as one burst of persistent attachments
  (a burst of 15+ in the same second replaces the loadout). Local player only (nickname from the
  Channel line; never published). Cleared on menu/new log. `p-loadout` card in the on-foot layout shows
  armor slots (missing = "none"), weapons, grenades, pens, utility, as tidied raw class names.
  Tests: 4 new in `test_gamelog.py` + `tests/fixtures/gamelog_loadout.log` (scrubbed). Real log on
  :8751 gave the correct current loadout; instance stopped. Not verified: taking off *shoulders*
  separately from arms (the log showed one arms item), non-armor swaps beyond what the owner did.

- **M4 built (2026-12-01), uncommitted:** zone feed from HUD notifications. `game.zone`
  (`jurisdiction`, `armistice`, `monitored`; unknown until the first notice, cleared on logout), zone
  lines in Activity (dim), a "Zone: ... | This session: N completed, N failed, N abandoned" line at the top of
  the Missions card (session = since the last in-game start; cleared-by-logout not counted; aUEC change
  is already in the Wallet card). 2 new tests (17 in `test_gamelog.py`, all pass). Checked on :8751
  against the fixture with a live-appended notice; instance stopped. Zone is inferred from
  notifications only, so it can be wrong after a restart mid-session if no notice follows (the log
  replay rebuilds it from the whole file, which covers the normal case). Python change needs a restart.

- **M5 built (2026-12-01), uncommitted:** per-card opacity. Each layout entry may carry `o` (0.2-1.0,
  default 1); an "Opacity" slider appears on every card in Edit layout mode; applied as the alpha of the
  card background only (text and border stay solid) via the `--o` CSS variable. Saved per layout
  (foot / per ship) and exported/imported with it (entries are copied whole); moving or resizing a card
  keeps its `o`. Checked on :8751 at 1500 px: slider sets alpha, persists across reload, a move keeps it,
  no other card changed. Not checked: Export/Import round trip with `o` (code path unchanged), touch use.
  HTML only, a browser refresh is enough.

- **M6 spike done (2026-12-01), uncommitted, owner report pending:** `cockpit/runner.py` (shared
  startup, `python -m cockpit` behaves as before), `cockpit/app.py` (`python -m cockpit.app`:
  pywebview/WebView2 window on the same page + pystray tray: Show/hide, Always on top, disabled
  "Overlay edit / play mode (later)" placeholder, Quit; close button hides to tray; position/size/on-top
  saved to `%APPDATA%\mobiCockpit\window.json`), `mobicockpit_window.py` (PyInstaller entry),
  `requirements-window.txt`. Measured on :8751 (mock): from source, server ready 0.4 s, page loaded
  3.4-4.8 s; PyInstaller one-folder exe (`--windowed`, index.html only, no labels/logs) is **52 MB**,
  page loaded in **1.8 s**, exits cleanly, no leftover processes or port. Works on Python 3.14 with
  pythonnet 3.2.1. Not verified: tray icon appearance/menu clicks (created without errors, not seen or
  clicked), restoring position on a second monitor (a saved x was 2896, the move target was 120,90 so
  multi-monitor coordinates need a look), `--lan`, running next to the real game. Not started: D5
  (`/api/settings`, layouts out of localStorage) and the rest of M6.

- **D5 built (2026-12-01), uncommitted:** `cockpit/settings.py` + `GET/POST /api/settings`
  (`%APPDATA%\mobiCockpit\settings.json`, or `--settings-dir`). Fixed key list (layouts, pins, labels,
  sound, ui), 1 MB cap, atomic write, cross-origin POSTs refused (Origin must match Host). `index.html`
  now loads settings from the server (synchronous request at start), saves debounced (300 ms, flushed on
  page hide), falls back to localStorage if the server has no API, and **imports the browser's old
  localStorage layouts once** (never overwriting server values; flag `_imported`). Export/Import
  format unchanged. 5 new tests in `tests/test_settings.py`; checked on :8751 (import, slider save,
  reload, reset, export). Note: layouts are now shared by every browser that opens the server, and with
  `--lan` any device on the network can change them (no auth, same as everything else there). The
  native window starts fine with it. Python change: owner must restart; the first page load after that
  imports the layouts saved in the owner's browser on :8750.

- **M6 window checks (2026-12-01):** owner ran `python -m cockpit.app` against the live game on :8751:
  tray and window worked; dragged to the 2nd monitor, quit, relaunch restored the exact position
  (x=2970 on a screen spanning 2560-4480, so those coordinates are real). Fixed: the close button hid
  the window without updating the tray toggle state, so the first Show/hide click could do nothing; the
  state is now tracked at runtime (`hidden` no longer saved) and `--selftest` checks close -> toggle
  shows it again. Still open in M6: nothing in the plan except the owner's go-ahead for M7.

- **M7 built (2026-12-01), uncommitted:** `cockpit/schema.py` (extraction moved out of
  `tools/extract_schema.py`, which is now a thin wrapper; `Setup` manager), per-user labels in
  `%APPDATA%\mobiCockpit\labels.json` (+ `labels.meta.json` fingerprint), first-run/after-patch
  extraction in the background (took 0.2 s on the real exe; result identical to the dev `labels.json`, 176
  fields), setup banner in the page with a game-folder box (`POST /api/setup`) when no folder is found,
  page reloads itself when labels become ready, `tools/build.ps1` (one-folder PyInstaller build to
  `dist/mobiCockpit`, 51.1 MB, fails if labels/logs/settings are inside). 5 new tests in
  `tests/test_schema.py` (synthetic exe). The packaged exe with an empty data folder extracted, connected
  to the live game and showed missions/loadout on :8751; stopped, nothing left running. **Not done:** the
  smoke test on a clean Windows user without Python (owner), the banner's look in the browser (not viewed),
  a patch happening while running (extraction is covered by a test, the live reload only by reasoning).

- **Browser fallback + tablet access (2026-12-01), uncommitted:** `cockpit/app.py` now checks for the
  WebView2 runtime (registry) and for pywebview; if either is missing, or the window fails to start, it
  opens the default browser and keeps running in the tray (`--browser` forces it; `--no-open` for tests).
  The page is always served over HTTP, so any browser works. Tray menu: Show/hide, Always on top, **Open in
  browser**, **Tablet access (LAN, no login)** toggle (saved as the `lan` setting, rebinds the server live,
  shows the tablet URL), Quit. LAN mode only answers non-public client addresses (loopback, private,
  link-local, CGNAT/VPN); `lan` and `game_dir` can no longer be written by the web page. Verified on the
  packaged exe: window mode, simulated missing WebView2 (env `MOBICOCKPIT_TEST_NO_WEBVIEW2`), and a LAN
  toggle on/off (self-test binds 127.0.0.2 instead of 0.0.0.0 so no firewall prompt). Not verified: a real
  tablet over Wi-Fi, the Windows Firewall prompt on first LAN use, the real no-WebView2 PC. Layouts are
  shared by every device (scaled by width); per-device layouts are not built.
  **Incident:** rebuilding `dist/` while the owner's exe was running half-deleted it (missing
  `win-arm64`/`win-x86` runtime folders -> "Cannot find win-arm64" crash dialog on launch). `tools/build.ps1`
  now refuses to build over a locked folder, accepts `-OutDir`, and fails if any WebView2 runtime folder is
  missing. `dist/` itself must be rebuilt after the owner closes the running exe.

- **Tabbed layout (2026-12-01), uncommitted:** the page now opens in a tabbed layout (Flight, On foot,
  Missions, Debug) over the same cards; the old free-form board is the "Classic layout" button (its saved
  layouts, Edit layout and opacity sliders are untouched). Each tab is a CSS grid (3 columns from 900 px,
  2 below, 1 on phones) that stretches to the screen height; on a 1920x1080 monitor the Flight tab fits
  without scrolling. Frame: header (connection, Sound, Auto, Lock, Classic layout), big tab buttons (54 px
  on touch), bottom status strip (all clear / worst alert, zone chips, last activity line, in game/menu,
  clock). Alerts float over any tab only while active. **Auto** moves Flight <-> On foot when you board or
  leave a ship (never pulls you off Missions/Debug). **Lock**: tap to lock, hold ~1 s to unlock; blocks
  tabs and buttons, not scrolling. Per-device choices (tab, view, auto, lock) are in localStorage, not the
  shared server settings, so the tablet and monitor can differ. Deep links: `/?tab=flight` (one tab),
  `&bare=1` (no header or tab bar, for a tablet/pop-out/stream); fixed a 404 for URLs with a query string.
  Checked in the browser pane at 1920x1080, 1600x900, 1024x768, 820x1180 and 390x844: no sideways
  overflow on any tab; flight scrolls vertically on tablets and phones. Not checked: real touch input,
  the Flight tab with live ship data in a game, the native window, dist rebuild (index.html is bundled).
  Layout principles came from studying another dashboard's structure only (see DECISIONS).

- **Tablet address fix (2026-12-01), uncommitted:** the tray listed every private adapter (WSL/Hyper-V
  virtual ones too). `runner.lan_urls` now shows only the router-facing address (found with a UDP route
  lookup, nothing sent) and falls back to all private ones if that is unknown. Owner's PC: only
  `192.168.1.40:8750` now. Needs an exe rebuild to appear in the tray.

- **Cockpit view redesign (2026-12-01), uncommitted:** the tabbed mode is now an app shell, inspired by
  studying another dashboard's screenshots (principles only, see DECISIONS): fixed frame of header with
  tabs, **left rail** (ship identity in the manufacturer colour or "No vehicle", health ring, heart rate,
  O2/food/water bars except on the On foot tab, loadout summary), **centre tile grid** per tab (one fact
  per tile: label, big number, plain-English line, bar only where a real maximum exists), **contracts rail**
  on the right (active contracts and open objectives; folds to a slim tab, closed by default under
  1200 px; hidden on the Missions tab), **status strip** (overall state, status lights when aboard,
  role and flight state, zone, session, clock) and a floating alert banner. Flight tab: speed (boost
  reserve), altitude (radar, air density), vertical, heading with a tape, G-load (max), hydrogen,
  quantum, ship state, countermeasures, power and flight-computer indicator grids, weapons (preset,
  gimbals). On foot: O2, food, water, body temp, atmosphere, outside temp, pressure, gravity, radiation,
  zone, status (state, role, intoxication, aUEC, change) and activity. Missions: active contracts with
  every objective, finished list with session counts, activity. Numbers use Segoe UI; labels stay
  monospace. Newly shown fields: G-load, air density, intoxication, VTOL, doors, weapon preset, gimbal
  lock. Checked against the live game at 1920x1080, 1024x768, 820x1180 and 390x844 (no overlap, no
  sideways overflow; portrait/phone stack tab content first). Classic layout unchanged. Not checked:
  real touch input on a tablet, alert banner and critical-vital flashing with real alerts, layouts
  with long ship or contract names beyond what was live.

## Next up

`docs/BUILD_PLAN.md` (2026-12-02): Game.log reader -> Missions card -> Loadout -> Location
feed -> card opacity -> native window -> packaging -> pop-outs/overlay. Owner decisions
D1-D5 in that file gate some milestones.

## Open ideas (nothing claimed)

- Test what the **COOL** light does (toggle coolers; heat the ship) and update `TELEMETRY.md`.
- Rename/confirm HIT/PROX/MISL semantics once seen live.
- Per-ship custom cards or ship-specific profiles beyond layout (Hardpoint does this).
- Death/downed/respawn log and stats from events (events exist; only seat events were tested).
- 3D ship models: the API gives only the ship's name string; models would need a separate,
  permitted source. Not started.
- `git init` and a first commit (ask the owner; don't push anywhere).
- A one-click launcher (`start.ps1`) and a README screenshot.

## Ideas from reviewing Spooner Systems (2026-12-01)

Third-party dashboard (closed exe, no source; reviewed statically, never run by us).
Borrow ideas only; no code. Its exe sends keystrokes, edits USER.cfg and talks to a
party server, so none of that is allowed here (see `AGENTS.md` hard rules).

- Same source: game gRPC on `127.0.0.1:2942`.
- Check whether we show: shield faces/level, weapon gimbals/settings, g-force, coupled
  flight mode, contracts/missions, vehicle systems list. Verify each exists on LIVE 4.10.
- Use a keybind list (action names grouped by section) for labels only; never press keys.
- Auto-detect game folder from the running game's path instead of a fixed path.
- Display modes: floating always-on-top window, ultrawide fill, pop-out tabs, auto-switch tabs.
- Cockpit lock: hold a button ~1 s to unlock, to stop stray touches.
- OBS-friendly stream view of the dashboard.
- Demo mode when the game sends nothing (we have `--mock`).
- Skip: ship hologram models extracted from game files (rights risk, ~1.2 GB).

## Things that are easy to get wrong

- Missing field = 0, but `None` = no value. Check `TELEMETRY.md` before changing decoders.
- Python changes need the owner to restart their dashboard; HTML changes need a refresh.
- The owner's dashboard runs on 8750. Test on 8751 and stop it by port.
- `index.html` is large (~700 lines); edits that rename element ids must be checked
  against the `$()` lookups and the layout `defaults()` table.

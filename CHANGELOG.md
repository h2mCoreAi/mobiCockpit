# Changelog

All notable changes. Versions follow [Semantic Versioning](https://semver.org/); the version string lives in
`cockpit/__init__.py`. Targets Star Citizen LIVE 4.10.

## [Unreleased]

### Added
- Pop-out windows: Flight, On foot or Missions in their own window (right-click a tab, the tray's Pop out menu,
  or Settings). Each remembers its place; pop-outs open at Quit come back at the next start.
- Settings dialog shows the tablet address and state, offers pop-outs, and explains refusals.
- `--mock-scene demo|foot|flight|alerts` for the built-in fake telemetry.
- README screenshots.

- "by TheRealKestryl" in the window titles, tray tooltip, page title and header, Settings and START-HERE (as on the splash).
- The build refuses to produce an exe whose modules did not import (a broken exe used to be possible).
- The tray icon's menu now opens at the cursor on scaled (125 %) displays instead of far away.
- The drawer hotkey now defaults to the Compatibility method (works while the game has focus) and accepts a plain F-key such as F10.
- Hotkey troubleshooting for games run as administrator: press counter, a Compatibility method, and Restart as administrator.
- HUD drawer hotkey: record a key combination in Settings to open and close the contracts drawer from anywhere (needs a modifier;
  active only while the HUD is showing; the game does not see that combination).
- HUD mode (opt-in): a see-through in-game overlay drawn by the app. A panel that switches between flight and on foot by
  itself, and a contracts drawer at a screen edge that expands on click. Backdrop, outline, labels and values fade
  separately (alerts never do); fade when calm; size, monitor, edge, click-through, drag to move, hide unless the game
  is in front. Start it from the header, a tab right-click, the tray or Settings. See `docs/HUD.md`.
- Window transparency: an opacity slider and Pin for every pop-out and for the main window (Settings), saved per
  window; a tray toggle makes pop-outs click-through.
- Dark, header-coloured title bar and a new app icon (window, taskbar, tray, exe).

### Fixed
- Window positions from a minimised or closing window are no longer saved (at 125 % scaling Windows reports
  -25600, which slipped past the old check).
- Pages opened for one tab (pop-outs, `/?tab=` links) no longer auto-switch to another tab.
- Long words in the Atmosphere and Zone tiles are no longer cut off; vital rows are easier to tap on tablets.

## [0.1.0] - 2026-12-02

First public release.

### Added
- Read-only dashboard fed by the game's local telemetry stream (`127.0.0.1:2942`) and `Game.log`: tabs Flight,
  On foot, Missions and Debug, a left rail (ship, health, heart rate, vitals, loadout), a contracts rail and a
  status strip. Auto-switch between Flight and On foot, cockpit lock, deep links (`/?tab=flight&bare=1`).
- Classic view: free-form draggable and resizable cards, per-ship layouts, opacity sliders.
- Contracts, loadout, zone and session summary read from `Game.log`.
- Alerts: critical-vital alarm (click to silence), missile/hit warnings, "no breathable air".
- Native window with tray icon (WebView2), browser fallback, opt-in tablet access on the home network.
- Standalone Windows build (`tools/build.ps1`): no Python needed, no game data shipped; each player generates their
  own field-name map from their own `StarCitizen.exe` on first start and after each game patch.
- Settings dialog (game folder, sound), version in the header, window title and tray tooltip.
- Startup splash and header wordmark in the mobiOverlay / mobiThrottle style.
- Logs in `%APPDATA%\mobiCockpit\logs` for the packaged app; `START-HERE.txt` in the package.

### Safety and robustness
- One copy per port: starting the app again brings the running one forward; a port used by another program gives a
  clear message.
- Tablet mode: the game folder can only be changed on the PC itself; requests must address this PC directly
  (stops DNS rebinding); public-internet clients are refused.
- The `Game.log` reader and the telemetry client survive bad lines and unexpected errors; saved window positions
  are validated; damaged settings are kept as `settings.json.bad`.

### Notes
- The executable is unsigned: Windows SmartScreen shows "unknown publisher" (More info, Run anyway).
- Unofficial; not affiliated with Cloud Imperium Games. The telemetry API is unannounced and may change.

[0.1.0]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.1.0

# mobiCockpit

**mobiCockpit by TheRealKestryl** · [MIT licensed](LICENSE) · [Changelog](CHANGELOG.md) ·
[Releases](https://github.com/h2mCoreAi/mobiCockpit/releases)

> **Unofficial fan tool.** Not made by, affiliated with or endorsed by Cloud Imperium Games. Star Citizen is a
> trademark of its owners. The telemetry API it reads is unannounced and may change or disappear; its
> anti-cheat/terms stance is unknown. Use at your own risk.

> Working on this with an AI agent or taking over the project? Start with [`AGENTS.md`](AGENTS.md)
> (the single handover file), then [`docs/PROGRESS.md`](docs/PROGRESS.md).

A **read-only** companion dashboard for Star Citizen (LIVE 4.10). It reads the game's own local
telemetry stream and `Game.log`, and shows your ship, flight data, vitals, contracts, loadout and
zone on a second screen, in a floating window, or on a tablet. Separate from mobiOverlay on purpose:
mobiOverlay never touches the game; this app reads the game's local API and log.

It never sends input to the game, never reads its memory, and never talks to CIG's servers.

## Screenshots

Made with the built-in fake telemetry (`--mock`); no real player data.

![Flight tab](docs/img/flight.png)

| On foot | Missions |
|---|---|
| ![On foot tab](docs/img/foot.png) | ![Missions tab](docs/img/missions.png) |

## What you see

Tabs along the top, auto-switching between **Flight** and **On foot** when you board or leave a ship:

- **Flight:** speed, altitude, vertical speed, heading tape, G-load, hydrogen, quantum, ship state,
  countermeasures, power, flight computer, weapons.
- **On foot:** oxygen, food, water, body temperature, atmosphere, outside temperature, pressure,
  gravity, radiation, zone, status, activity.
- **Missions:** active contracts with every objective, finished contracts, this session's counts.
- **Debug:** the raw stream, with pins.
- Always visible: a left rail (ship or "no vehicle", health, heart rate, vitals, loadout), a contracts
  rail, and a status strip (overall state, ship status lights, zone, session, clock).
- Critical vitals (under 15%) sound a repeating alarm (click the vital to silence it); ship warnings
  (missile, hit) and "no breathable air" appear as a banner. **Cockpit lock** blocks stray touches:
  tap to lock, hold about a second to unlock. A **Classic layout** button gives the free-form card
  board (drag, resize, per-ship layouts, opacity) instead.
- **Pop-out windows:** right-click Flight, On foot or Missions (or use the tray menu, or Settings) to open
  that tab in its own window, for example on a second monitor. Each pop-out remembers where you put it, and
  the ones open when you quit come back next time. The tray has "Pop-outs always on top".
- **See-through windows:** every pop-out has an opacity slider and a Pin button (always on top) under its title
  bar; the main window has the same in Settings. The tray's Pop out menu can make pop-outs click-through so the
  mouse goes to the game behind them. (Over a game this needs the game in windowed or borderless mode.)
- **HUD (opt-in):** a see-through overlay for the game (use the game in windowed or borderless mode). It shows a
  flight or on-foot panel that switches by itself, and a **Contracts drawer** at the screen edge: click the slim tab to
  slide out your active contracts. Backdrop, outline, labels and values fade **separately**, so you can drop the
  background and keep the numbers; alerts never fade, and it can dim itself while everything is calm. Click-through by
  default. An optional **hotkey** (record it in Settings) opens and closes the drawer; pick a combination the game does not
  use, because the game will not receive it while the HUD shows. The default Compatibility method only watches the keys
  (so a plain F-key like F10 works, and the game still receives it); the Standard method hands the combination to mobiCockpit and may
  not work while the game has focus, in which case use Compatibility or Restart as administrator (Settings, tray). Start it with the **HUD** button, a right-click on a tab, or the tray; tune it in Settings. It only reads
  this app's data and draws its own window: it never touches the game process or sends input. Unofficial; CIG has no
  published overlay policy, so use it at your own risk (details in `docs/HUD.md`).
- **Settings** (header button): game folder, sound, the tablet address, pop-outs, version.

## Download

Windows 10/11. Get `mobiCockpit-0.1.0-win64.zip` from the
[latest release](https://github.com/h2mCoreAi/mobiCockpit/releases/latest), unzip it anywhere and run
`mobiCockpit.exe` (read `START-HERE.txt` inside). The app is unsigned, so SmartScreen shows "unknown
publisher": choose More info, then Run anyway. No Python needed and no game data is included.

## Run

**Packaged app** (no Python needed): run `mobiCockpit.exe`. It opens a window and a tray icon
(Show/hide, Always on top, Open in browser, Tablet access, Pop out, Quit). The dashboard is at
`http://127.0.0.1:8750` in any browser on the PC. If the window cannot start (no WebView2) it opens
your browser instead. On first start it reads the field names from your own `StarCitizen.exe` (a few
seconds); if it cannot find the game it asks for the `LIVE` folder.

**From source** (Python 3.14):

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt            # browser-only mode
.venv\Scripts\pip install -r requirements-window.txt     # adds the window, tray and the build tool
.venv\Scripts\python -m cockpit --mock                   # fake data, no game needed
.venv\Scripts\python -m cockpit                          # real game, browser only
.venv\Scripts\python -m cockpit.app                      # window + tray
powershell -File tools\build.ps1                         # standalone app -> dist\mobiCockpit
```

Options: `--port N`, `--game-log PATH`, `--game-dir DIR`, `--no-gamelog`, `--log-dir DIR`,
`--no-log`, `--settings-dir DIR`, `--target host:port`, `--lan`, `--mock` with
`--mock-scene demo|foot|flight|alerts` (`alerts` shows every warning and alarm without having to get shot at).

Starting the app a second time brings the running one forward instead of opening a twin. If another program
already uses the port, the app says so; start it with `--port N`.

## On a tablet

Tray menu, **Tablet access (LAN, no login)**, then open the address it shows (like
`http://192.168.1.40:8750/`) on a tablet on the same Wi-Fi. There is no password, so use it only on a
network you trust; it only answers devices on private networks. Windows may ask to allow the app on
private networks the first time. `/?tab=flight` shows one tab, and `&bare=1` hides the header and
tab bar. Your tab choice, view and lock are remembered per device.

## Where things are saved

- `%APPDATA%\mobiCockpit\`: `settings.json` (layouts, pins, labels, sound), `labels.json` and
  `labels.meta.json` (the field names generated from your own game files), `window.json`.
- Logs: `telemetry.log`, `missions.log`, `unknown_events.log` (see below) in `%APPDATA%\mobiCockpit\logs`
  for the packaged app, `logs\` next to the source when run from source (`--log-dir` overrides). They
  contain your player name and aUEC balance: do not post them publicly.
- The packaged app ships a `START-HERE.txt` and shows its version in the header, window title and tray tooltip.

## Design

- **Schema-light.** The game's `.proto` is embedded in `StarCitizen.exe` and can change every patch,
  so frames are decoded from the raw wire format into `path -> value` (e.g. `6.1.1.1`). Real names come
  from a schema the app extracts from your own exe (read-only, never the running process).
- **Read-only by construction.** The client only calls `TelemetryStream`; there is no code for
  `ListTriggerableActions` / `TriggerGameAction`. `Game.log` is only ever read.
- **Local by default.** Tablet/LAN access is opt-in and unauthenticated.
- Nothing from the game's files is shipped: no ship models, no `labels.json`, no logs.

## Logs

`logs\telemetry.log`: one timestamped line per change with schema names and enum values, an
initial-state dump, game events and connect/disconnect notes (noisy values are dead-banded; it
rotates at 5 MB). `logs\missions.log`: contract starts and ends. `logs\unknown_events.log`: mission
lines the parser did not recognise (the early warning after a patch).

## Known limits

- Not sent by the game on LIVE: weapon fire/ammo/heat, quantum fuel, hull and shield levels, location.
- The COOL light reads "off" even with coolers powered; its meaning is unknown (cooler power is in the
  Power indicators).
- The zone comes from HUD notices and is unknown until the first one appears after a restart.
- Loadout names are the game's raw class names, only tidied.
- The telemetry API is unannounced and CIG may change or remove it; its anti-cheat/ToS stance is
  unknown. Use at your own risk. Targets LIVE 4.10 only (the 5.0 PTU had the server disabled).

## Tests

```powershell
.venv\Scripts\python tests\test_wire_and_stream.py
.venv\Scripts\python tests\test_gamelog.py
.venv\Scripts\python tests\test_settings.py
.venv\Scripts\python tests\test_schema.py
.venv\Scripts\python tests\test_splash.py
.venv\Scripts\python tests\test_docs.py
```

## License

[MIT](LICENSE), copyright TheRealKestryl. Third-party parts (the Orbitron font, SIL OFL 1.1) are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

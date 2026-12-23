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
zone on a second screen, in a floating window, or on a tablet (touch-friendly). Separate from mobiOverlay on purpose:
mobiOverlay never touches the game; this app reads the game's local API and log.

It never sends input to the game, never reads its memory, and never talks to CIG's servers. Its only network use is GitHub: a check for a
newer version of this app (on by default, one tick in Settings turns it off). A new version is only
installed when you click Update now, and only if you installed the app with the installer.

## Screenshots

Made with the built-in fake telemetry (`--mock`); no real player data.

![Flight tab](docs/img/flight.png)

| On foot | Missions |
|---|---|
| ![On foot tab](docs/img/foot.png) | ![Missions tab](docs/img/missions.png) |

## What you see

Tabs along the top, auto-switching between **Flight** and **On foot** when you board or leave a ship:

- **Flight:** the view through a pilot's visor (the same glass as On foot). Top: where you are, the link (ping, packet loss, server fps), master mode and the ten status lamps. Left: shields (each face), hull, fuel and G-load. Middle: heading, speed and altitude tapes; the middle stays empty until something matters, then one big word says it (altitude, missile warning, low shields, quantum, landing, link trouble).
  **Altitude warning:** tap the Altitude box to set it. The box shows your height above the ground (radar), which is what the warning uses (without a radar reading it shows the height above sea level and says so). The warning works while you are in a ship. Under the warning altitude (150 m at first) LOW ALTITUDE shows with one soft tone; under the emergency altitude (50 m at first) PULL UP flashes and the alarm repeats on every tab until you climb or switch alerts off. After a take-off it waits until you have climbed to the warning altitude once (so lifting off stays quiet), unless you are about to hit the ground first. It is quiet when landed, with the gear down, or in quantum. In the app on this PC it can also show the warnings just above the in-game HUD (the HUD must be on), or in an overlay window that is shown whenever you sit in a ship; the window is click-through, except while the altitude settings are open: then drag it to move it, or drag its bottom right corner to resize it. A slider there makes it see-through.
  **More alerts, set the same way:** gear up, fuel, shields and hull, countermeasures, missile and hit, oxygen, health, food, water, surroundings, G-load, connection, quantum, zones and CrimeStat, contract, aUEC changes and play time. Tap the readout (Speed, Fuel & load, G-load, Shields, Countermeasures, an On foot gauge, the surroundings, the contract, the ping chip, the QDRV lamp, a zone chip, aUEC, the clock) or open it from the HUD Manager tab. Each window has on/off, HUD line, overlay window, opacity, sound (with Test), thresholds and, for ship alerts, separate values for the ship you are in. A tablet on your network can change these too, including the HUD and overlay settings. HUD Manager, Arrange overlays lets you place every overlay at once; Reset overlay positions puts them back. Taps do nothing while Lock is on.
  Right: weapons and countermeasures (they flash on a missile warning and show your launch key). Bottom: NAV, SCM, Gear and Lights stay in reach and the other buttons sit in tabs (Power, Computer, Ship, Sensors, Aim, Travel, Seat). Optional **ship and on-foot buttons** (Settings; off by default; one tap sends one action the game itself offers, such as shield power, NAV/SCM, gear or gimbals, or on foot the helmet, flashlight, visor wipe, MobiGlas and star map; the game offers no weapon, healing, grenade or countermeasure actions).
- **On foot:** the view through a soldier's helmet visor. Left edge: oxygen, water and food gauges, then air, pressure,
  outside and body temperature, radiation and gravity. Right edge: health, heart rate, drug level (a meter with advice and a short history) and a damage readout
  (last hit, the past 10 seconds, recovery) that is worked out from the health gauge, because the game does not report
  damage. Top: where you are as a breadcrumb (system, planet, moon, place), Armistice and Monitored space, CrimeStat, game mode, ping and packet loss when the game sends
  them, and your tracked contract. Lower middle: a 60-second trace of health, oxygen and heart rate with a tick for each hit. Bottom: the last events, aUEC and deaths, and, when the buttons are on, taps for helmet, flashlight, visor wipe, MobiGlas and star map. The middle stays
  empty until something matters (DOWNED, DEAD, MENU OPEN, CRITICAL HEALTH, LOW OXYGEN, NO AIR); a red edge flash shows each
  hit and a slow pulse warns while health is critical (a steady tint if your system asks for reduced motion). The game sends no
  ammo, weapon, stamina or armour values on foot, so none are shown.
- **Missions:** active contracts with every objective, finished contracts, this session's counts. A small chip with
  the region and shard number is always in the status strip, and the HUD drawer shows the same two lines.
- **Industry:** four sub-tabs for mining, salvage and hauling work. **Haul:** delivery objectives grouped by destination with the SCU left. **Mining:** where an ore is found, or what a place holds, with odds from the game files; ship, vehicle or FPS mining is chosen from where you are. **Refinery:** timers for orders you enter. **Earnings:** net aUEC, per hour, and what each change was.
- **Ops:** the tab for everything that is not flying: Activity, Hangar, Server, Options and Debug are its five sub-tabs. The tab bar is Flight (sub-tabs Cockpit and MFD), On foot, Missions, Industry, HUD Manager and Ops.
- **HUD Manager:** every warning and popup window in one place; tap one for the same settings as tapping its readout. Filter by Flight, Ship combat, On foot, Industry or General, show only what is switched on, or search by name. The **Hints** button in the header marks everything that can be tapped.
- **Server (under Ops):** everything the game tells us about the server you are on: region (a guess from the shard code), shard, build and build date, session environment, how long you have been connected, the server address (hidden until you click it), the last disconnect and drop, the servers you have used, and, while the game's Game Telemetry Debug Info is on, ping, packet loss, data rates, the server's frame rate, frame times and hitches, your own fps, frame times, GPU time and video memory, the game state and mode and the universe time. The game never says how many players are on a server. Bad figures on the Server tab are colored: green is fine, amber is poor, red is bad (server fps under 20 amber, under 10 red). The levels for frame times, your own fps and video memory are our own guesses.
- **Loadout drawer:** the panel on the left (it replaced the Vehicle drawer) lists what you carry, armour first, then weapons and tools and the pens and grenades, with the game's own item names read from the game files on your PC.
- **Activity:** a live feed of what changed (boarding, gear, warnings, contracts), and a **Deaths** card: each time you died or were downed, the last readings the game sent before it (ship or on foot, speed, G, oxygen, temperatures, zone) and how long until you were back. The game does not say why you died, so no cause is guessed. Kept on your PC in `deaths.json`. The Deaths card has a **Clear all** button; it asks before it forgets every recorded death.
- **Hangar:** the ships you have piloted, newest first, counted when you sit in the pilot seat (passenger, co-pilot and turret seats do not count; the game has no list of the ships you own, so it starts from when mobiCockpit first logged your flights). Ground vehicles (Cyclone, Ursa) count when you drive them. Each card has the game's own name for the ship (read from the game's text file on your PC, never uploaded; where the game has no text for that exact version the closest name is shown with a ≈, and the ship class stays under the name), a badge and the maker's colours, when you last flew it, how many sittings, the time you have piloted it and your longest sitting, the top speed and peak G the telemetry showed while you piloted (not the ship's real limits; counted from when you first ran this version), and a note you can type. The star pins a ship to the top; filter by maker; Remove takes a ship off the list (it returns only if you pilot it again). Saved in `hangar.json`. Choose one maker from the drop-down, and set the card Size (S, M, L) and Columns (Auto, 1 to 4) as on the MFD sub-tab.
- **Options:** the game's own Options menu with its six sub-tabs. **Game Settings** shows the options you chose with the value in your file, as switches, drop-downs and sliders (you can type an exact slider value). **Keybindings** (the old Keybinds tab) lists every action in the game with its default keys and your own changes on top; search or filter by device; read-only. **Comms, FOIP, VR & Head Tracking** does the same for voice, head tracking, Tobii and Faceware. Graphics, Audio and Controls are not in the app yet. Options are searchable. With the switch in Settings turned on you can change an option by clicking its value, but only while the game is closed: a dated backup is made first and one click restores it (passwords and account ids are never shown or edited).
- **Debug:** connection status and the raw stream, with pins.
- **Help:** the header **Help** button (or press `?`) opens a short page about the tab you are on and the header buttons. Hover a tab or an MFD control for a one-line hint.
- Beside most tabs: the Loadout drawer on the left and a contracts rail on the right; always: a status strip (overall state, ship status lights, zone, session, clock).
- Critical warnings (PULL UP, a missile, vitals under 15% at first) sound a repeating alarm; **Silence alarm** quiets the
  current one on every screen until it ends. Ship warnings
  (missile, hit) and "no breathable air" appear as a banner. **Cockpit lock** blocks stray touches:
  tap to lock, hold about a second to unlock. The contracts rail starts folded away (one click opens it).
- **Launch game** (header, the app window only): starts the official RSI Launcher, and only shows while Star Citizen is not running.
  Telemetry connection status is at the top of the Debug tab.
- **MFD (a sub-tab of Flight) and MFD windows:** the MFD sub-tab shows ship-system panels (flight data, power, status lights, flight computer, weapons, countermeasures, gear and doors) as big cells that reflow to fit the window. Size (Auto, S, M, L) and Columns can be set by hand, and you can drag a panel by its title to rearrange them (they snap into the grid; Reset order undoes it). Right-click a panel or press "New MFD window" to open panels in their own windows (up to four, for example on a second monitor); each remembers its panels, size and place, and the tray's Pop out menu can tile them on one monitor. It shows only what the game reports; ammo and weapon heat are not sent by the game.
- **Pop-out windows:** right-click Flight, On foot or Missions (or use the tray menu, or Settings) to open
  that tab in its own window, for example on a second monitor. Each pop-out remembers where you put it, and
  the ones open when you quit come back next time.
- **See-through windows:** every pop-out has an opacity slider and a Pin button (always on top) under its title
  bar; the main window has the same in Settings. The tray's Pop out menu can make pop-outs click-through so the
  mouse goes to the game behind them. The title bar is dark and matches the header.
- **Settings** (header button): one short page (ship buttons, this window's opacity and Pin, updates, game folder, tablet
  address, text pack, version). Warnings, the HUD and the throttle bar are on the HUD Manager tab.
- **Your own text pack (off by default; Settings, Text pack):** builds the game's text file on your PC from your own game files (component class/size/grade names, missile tags, contract reputation and blueprint info). Preview, Apply (backup kept, refused while the game runs), Restore previous file, and Use the game's own text (renames the text file away); nothing is downloaded. Apply again after a game update, or tick "Rebuild it".
- **Throttle bar (opt-in):** a bar over the game that shows where your joystick throttle is. It only reads your own game controller
  (read-only; nothing is sent to it). HUD Manager, Throttle bar, Setup guide: pick the controller, let Detect find the axis, Reverse if needed,
  then place the bar (two saved spots, hotkeys to hide it or swap spots, short sounds for home, detents and a lost controller).

## HUD (opt-in)

A see-through overlay for the game. **The game must run windowed or borderless**; no overlay can show over exclusive
fullscreen. Start it with the header **HUD** button, a right-click on a tab, the tray's HUD menu or Settings; it is
off until you do.

- **Main panel:** flight (speed, altitude, heading, G-load, hydrogen/quantum/boost, gear, MISL/HIT) or on foot (health,
  oxygen, food, water, heart rate, body temperature); it switches by itself when you board or leave a ship. Warnings
  flash in a strip above it at full strength.
- **Contracts drawer:** a slim tab at the screen edge with your contract count. Click it to slide out the active
  contracts and their open objectives; click again, or move away for a few seconds, to close it. An optional
  **hotkey** (record it in HUD Manager, In-game HUD) does the same.
- **Fade each part separately:** Backdrop, Outline, Labels and Values have their own sliders, so you can drop the
  background and keep the numbers solid (Values stay at 30 % or more). **Fade when calm** dims everything while nothing
  is wrong and the pointer is away. Alerts never fade.
- **Also:** the HUD snaps to the bottom middle of the screen by default (flight or on foot, always fully visible above the
  taskbar; untick Snap in HUD Manager, In-game HUD to place it yourself), size, monitor, drawer edge and height, click-through (the mouse goes to the game;
  on by default), drag to move (HUD Manager, In-game HUD, Move HUD, when Snap is off), and hide unless Star Citizen is the front window (with the extra option "keep showing while the game is running" the HUD also stays up when you alt-tab to a screenshot tool).
- **Clock window:** an optional small window with your local time to the left of the HUD strip (HUD Manager, In-game HUD; 12 or 24 hour).
- **Ship combat:** a combat HUD line in a fight, shield face callouts, kill confirmations and a tally, a ship check on leaving armistice and a fight debrief.
- **Combat extras:** a combat HUD line outside armistice zones, a saved loadout with a missing-kit warning, a death recap and a drug level warning.
- **Location window:** the same kind of box to the right of the strip, showing where you are.
- **Hotkey methods:** *Compatibility* (default) only watches that key combination, takes nothing from the game and works
  while the game has focus, so a plain F-key such as F10 is fine (the game also receives the key). *Standard* hands the
  combination to mobiCockpit so the game never sees it; it needs Ctrl, Alt or Shift and may not work over a game run as
  administrator (then use Compatibility, or Restart as administrator in HUD Manager, In-game HUD or the tray).
- **Safety:** the HUD only reads this app's own data and draws its own window. It never touches the game process or its
  renderer, never sends input and never takes focus. CIG has published no overlay policy, so it is unofficial and at your
  own risk; the research and design are in [`docs/HUD.md`](docs/HUD.md).

## Troubleshooting

- **Hotkey works on the desktop but not in the game:** switch the method to Compatibility (HUD Manager, In-game HUD, Drawer hotkey), or
  use Restart as administrator. The press counter there shows whether presses arrive and which window was in front.
- **Tray menu opens far from the cursor:** `%APPDATA%\mobiCockpit\tray.log` records where each menu was placed; please send
  the last lines when reporting it.
- **"No module named cockpit.app" crash dialog:** you started a broken or intermediate build. Run
  `dist\mobiCockpit\mobiCockpit.exe` (or the unzipped release); `tools\build.ps1` refuses to produce a broken one.
- **"Port 8750 is in use":** another program has it (or a second copy: starting the app again just brings the first
  one forward). Start with `--port N`.

## Download

**Installer (recommended, updates itself):** get `mobiCockpit-win-Setup.exe` from the
[latest release](https://github.com/h2mCoreAi/mobiCockpit/releases/latest) and run it. It installs for your user only (no admin), keeps
your settings between versions, and shows a banner when a newer version exists: click Update now and the app restarts on the new version.
The check is a plain HTTPS request to GitHub: no ID, name or setting is sent (GitHub sees your IP address, like any web request); untick "Check for updates automatically" in Settings, Updates to stop it. If nothing starts after an update, run `mobiCockpit.exe` from the install folder (`%LOCALAPPDATA%\mobiCockpit`) and it finishes the update.

**Plain zip (no installer, no self-update):** Windows 10/11. Get `mobiCockpit-0.6.13-win64.zip` from the
[latest release](https://github.com/h2mCoreAi/mobiCockpit/releases/latest), unzip it anywhere and run
`mobiCockpit.exe` (read `START-HERE.txt` inside). The app is unsigned (a free hobby project with no paid
certificate), so SmartScreen shows "unknown publisher": choose More info, then Run anyway. The release page shows a SHA-256 for the
zip if you want to check your download, and the source is public under the MIT license. No Python needed and no game data is included.

**Needs WebView2** (Microsoft's web runtime) for the app window. It is built into Windows 11 and most up-to-date
Windows 10 installs; if yours lacks it, get the free "Evergreen" runtime from Microsoft. Without it the app still
works: it opens the dashboard in your default browser instead.

## Code signing policy

**Status: releases are unsigned today** (see Download for the SmartScreen steps). This project is preparing an application to the
[SignPath Foundation](https://signpath.org/); once it is accepted, releases will be signed and this section will say so. The policy below is what applies from then on.

Free code signing provided by [SignPath.io](https://signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

- **What is signed:** `mobiCockpit.exe` and the installer, built by GitHub Actions from this repository's tagged source (`.github/workflows/build.yml`).
  Third-party files in the package (the Python runtime, libraries, Velopack's own `Update.exe`) keep their publishers' signatures or none; this project does not sign other people's binaries.
- **Team roles** (a one-person project): committers, reviewers and approvers: [h2mCoreAi](https://github.com/h2mCoreAi), who is the only maintainer. Every release needs the
  approver's manual signing approval, and the account uses multi-factor authentication.
- **Privacy policy:** [PRIVACY.md](PRIVACY.md). In short: the app does not collect or send anything about you; its only network use is HTTPS to GitHub (the update check), switchable off.
- **Verify a download:** the release page lists the SHA-256 of the installer and the zip, and the VirusTotal scan of the same files.

## Run

**Packaged app** (no Python needed): run `mobiCockpit.exe`. It opens a window and a tray icon
(Show/hide, Always on top, Open in browser, Tablet access, Pop out, HUD, Quit). The dashboard is at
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
`--mock-scene demo|foot|flight|alerts|fight` (`alerts` shows every warning and alarm without having to get shot at; `fight` plays hits, a downing and a respawn for the On foot visor).

Starting the app a second time brings the running one forward instead of opening a twin. If another program
already uses the port, the app says so; start it with `--port N`.

## On a tablet

Tray menu, **Tablet access (LAN, no login)**, then open the address it shows (like
`http://192.168.1.40:8750/`) on a tablet on the same Wi-Fi. There is no password, so use it only on a
network you trust; it only answers devices on private networks. Windows may ask to allow the app on
private networks the first time. `/?tab=flight` shows one tab, and `&bare=1` hides the header and
tab bar. Your tab choice, view and lock are remembered per device. From the tablet you can also change the HUD and overlay windows; pop-outs, updates, Launch Game and the drawer hotkey stay on the PC.

## Where things are saved

- `%APPDATA%\mobiCockpit\`: `settings.json` (pins, labels, sound, alerts), `hangar.json`, `loadout.json`, `refinery.json`, caches
  built from your game files, `labels.json` and
  `labels.meta.json` (the field names generated from your own game files), `window.json` (window, pop-out and HUD
  settings, including the hotkey), `shards.json` (the server connection history), `deaths.json` (the death log), `tray.log` (where the tray menu opened).
- Logs: `telemetry.log`, `missions.log`, `unknown_events.log` (see below), `checks.log` and the button and option logs in `%APPDATA%\mobiCockpit\logs`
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

- The HUD cannot show over exclusive fullscreen, and only over the game's window, not over other programs' fullscreen.
- Not sent by the game: weapon fire/ammo/heat, quantum fuel, and server or shard population. LIVE 4.10 also sends no location, ping or
  server fps; 5.0 does (ping and frame rates only with the game's Debug Info on).
- Ship combat, the Industry tab, the altitude steadying and the tablet touch layout have been checked with fake data only, not yet in
  the game or on a real tablet.
- The COOL light reads "off" even with coolers powered; its meaning is unknown (cooler power is in the
  Power indicators).
- The zone comes from HUD notices and is unknown until the first one appears after a restart.
- Loadout names come from the game's own files; an item the files do not name shows its class name, tidied.
- The telemetry API is unannounced and CIG may change or remove it; its anti-cheat/ToS stance is
  unknown. Use at your own risk. Built and tested on LIVE 4.10; on newer builds (such as 5.0) it works only while the game still offers the telemetry server. Ground vehicles (Cyclone, Ursa) send no driving data, so there is nothing to show for them.

## Tests

Plain asserts, no framework: run every `tests\test_*.py` (the full list is in `AGENTS.md`), for example:

```powershell
.venv\Scripts\python tests\test_docs.py
```

## License

[MIT](LICENSE), copyright TheRealKestryl. Third-party parts (the Orbitron font, SIL OFL 1.1) are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

### Forks, suggestions, corrections and bugs

The MIT license already lets you copy, modify, fork, share and even sell this project; the only condition is that you keep the
copyright notice and license text. No permission needed, no license change needed. Suggestions, corrections and bug reports are very
welcome: open an issue at https://github.com/h2mCoreAi/mobiCockpit/issues, or send a pull request.
See [CONTRIBUTING.md](CONTRIBUTING.md) for how (and please never attach `Game.log`, it holds your player handle).

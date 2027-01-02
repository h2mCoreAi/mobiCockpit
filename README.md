# mobiCockpit

**mobiCockpit** · [MIT licensed](LICENSE) · [Changelog](CHANGELOG.md) ·
[Releases](https://github.com/h2mCoreAi/mobiCockpit/releases)

> **Unofficial fan tool.** Not made by, affiliated with or endorsed by Cloud Imperium Games. Star Citizen is a
> trademark of its owners. CIG documents the telemetry API it reads (since game 5.0), but the API
> may change or disappear, and CIG has not reviewed or approved this app. Use at your own risk.

> Working on this with an AI agent or taking over the project? Start with [`AGENTS.md`](AGENTS.md)
> (one page that points to the full guide, [`docs/HANDBOOK.md`](docs/HANDBOOK.md)), then [`docs/PROGRESS.md`](docs/PROGRESS.md).

A companion app for **Star Citizen** (built on LIVE 4.10, telemetry also checked on 5.0). It puts your ship or suit, your contracts and your industry work on a
second screen, a floating window or a tablet, warns you when something needs attention, and can draw a see-through HUD
over the game. It works from the game's own local telemetry stream, `Game.log` and the game files on your PC.

- **Cockpit and helmet visor:** flight data, shields, fuel and weapons in a ship; vitals, suit and surroundings on foot. It switches by itself. Your ship, the armor you wear and the weapons you carry show in 3D, made on your PC from your own game files; drag them to turn them.
- **Alerts you set by tapping:** altitude, fuel, shields, missiles, oxygen, health and more, each with its own sound, HUD line and overlay window.
- **Contracts and industry:** objectives, hauling drop-offs, where to mine each ore, refinery timers and your aUEC per hour.
- **In-game HUD:** a see-through panel, contracts drawer and warning overlays (game windowed or borderless).
- **Made for touch:** one layout on every tab, big targets on a tablet, and a Lock button against stray taps.

**What it does not do:** it never reads the game's memory, injects into it or hooks your keyboard. By itself it contacts
only GitHub, to check for a newer version (no ID or setting is sent, and one tick turns it off). The optional text pack can
download the community text file [StarStrings](https://github.com/MrKraken/StarStrings) by MrKraken, also from GitHub. The red **Feedback** button
sends what you typed, when you press Send, to the developer (approved reports are listed in public, with the handle you gave).

**Out of the box it only reads.** A few extras change something, and each happens only when you switch it on or ask for it:
ship and on-foot buttons (one tap sends one action the game itself offers), Decoy, Noise, targeting, missile count and power balance on the Deck tab (one tap presses the keyboard key you set for it in the game, once, only while the game is in front; not with a game started as administrator), editing the game's options while the game is closed
(backup first), and building a text pack from your own game files, with StarStrings as its base if you like (backup first).

## Screenshots

Made with the built-in fake telemetry (`--mock`); no real player data. The blocky ship and suit are stand-ins: with the game installed
you see the real shapes from your own game files.

![Flight tab](docs/img/flight.png)

| On foot | Missions |
|---|---|
| ![On foot tab](docs/img/foot.png) | ![Missions tab](docs/img/missions.png) |

![HUD Manager tab](docs/img/hudmanager.png)

## The tabs

Hide the ones you do not use: **Tabs** at the end of the tab bar (on a tablet in the menu button, in a small window in Settings) is a checklist, saved on each device. Alerts, HUDs and timers of a hidden tab keep working.

Every tab has the same layout: the **Loadout** drawer on the left (what you carry: armor, weapons, tools, pens and grenades),
the tab in the middle and the **Contracts** drawer on the right. A status strip along the bottom shows overall state, ship status
lights, zone and clock.

| Tab | What is there |
|---|---|
| **Flight**: Cockpit | The view through a pilot's visor, with your ship in 3D in the middle (drag to turn it, tap it for the shield and hull settings) and its shields around it; location, ping and server fps, master mode and status lamps, hull, fuel, G-load, heading, speed and altitude, weapons and countermeasures. |
| **Deck** | Touch buttons like a button deck on a tablet, on seven screens that switch by themselves (Flight, Combat, Mining, Salvage, Scan, On foot; Systems by tap); Auto at the top right pins a screen. Each button shows its real state where the game sends one, comes up at the top and flashes when it matters (lining up a jump, missile warning, shields off or low, gear up, power off) and sends one action per tap. Power, shields and thrusters need a hold to switch off, doors always. `/?tab=deck&bare=1` shows only the deck. |
| **Flight**: MFD | Ship systems for a second screen, one page at a time (Flight, Power, Weapons, Gear and doors) with the status lamps on top; open up to four windows of panels, where you choose size and columns and drag to rearrange. |
| **On foot** | The view through a helmet visor: the armor you wear and the weapons you carry in 3D with any injuries lit up (drag to turn it), your kit list, vitals, surroundings and tracked contract, plus drug level and a damage readout when they matter. |
| **Missions** | Active contracts with every objective, finished contracts and this session's counts. |
| **Industry**: Haul | Deliveries grouped by destination, with the SCU left. |
| **Industry**: Mining | Where an ore is found, or what a place holds, with odds from the game files. Ship, vehicle or FPS mining follows where you are. |
| **Industry**: Refinery | Timers for the work orders you enter. |
| **Industry**: Earnings | Net aUEC, per hour, and what each change was. |
| **HUD Manager** | A breaker panel: a switch and a Setup button for every warning and popup window, main switches for each group and for all, three hotkey groups of your own, and search. |
| **Ops**: Activity | What changed, and each death with the last readings before it (the game does not say why you died). |
| **Ops**: Hangar | The ships you have piloted in a list; pick one for its time flown, records and your note. |
| **Ops**: Server | Region and shard, connection history and, with the game's Debug Info on, ping, packet loss, frame rates and frame times. |
| **Ops**: Options | The game's own options, searchable, and every keybinding with your changes on top. Voice and head tracking included; Graphics, Audio and Controls are not yet. |
| **Ops**: Debug | Connection status and the raw telemetry stream. |

The header **Help** button (or `?`) explains the tab you are on, and **Hints** marks everything that can be tapped.

## Alerts

Tap a readout (Speed, Fuel, Shields, a gauge, a zone chip, the clock...) or press Setup on the HUD Manager. Each alert has on/off,
thresholds, sound with a Test button, a line in the in-game HUD and its own overlay window with opacity. Ship alerts can have
separate values for each ship. An overlay can come up only on alerts, or stay up with the live value while the game is open.

On the HUD Manager every HUD has a switch: off means nothing shows and nothing sounds. The switch on a group cuts everything under it, and **Mute everything** at the top
cuts all of it; both later give it back as it was. Muting also silences critical warnings (missile, oxygen); the
bottom bar says so while anything is cut. The readouts on the dashboard always stay.

- **Flying:** altitude (a soft warning, then a repeating PULL UP, from your height above the ground), gear up, fuel, G-load, quantum, landing reminders.
- **Ship combat:** shield faces and hull, countermeasures, missiles and hits, kill confirmations and tally, a ship check on leaving armistice and a fight debrief.
- **On foot:** oxygen, health, food, water, surroundings, drug level, a missing-kit warning and a death recap.
- **Everything else:** connection, zones and CrimeStat, contracts, aUEC changes and play time.

Critical warnings repeat until they clear; **Silence alarm** quiets the current one.

## HUD and windows

The HUD is opt-in and **needs the game windowed or borderless**: no overlay can show over exclusive fullscreen.

- **Main panel** that follows you between ship and suit, a **contracts drawer** at the screen edge (opened and closed only by its hotkey; the mouse goes through it), and optional clock and location boxes.
- **Alarm and timer** in the clock window: set a time of day or some minutes, with a note if you like ("Take a break"). The PC plays the sound and the HUD shows it (HUD Manager, General, Clock window, Setup).
- **Hotkey groups:** pick any HUDs for up to three groups and hide or show each group with its own key (HUD Manager, Hotkeys).
- **Fade** backdrop, outline, labels and values separately; click-through by default; move and resize the pieces to taste.
- **Pop-out windows:** right-click Flight, On foot or Missions to put it on another monitor, with opacity and always on top.
- **Throttle bar** (opt-in): shows where your joystick throttle is, read from the controller only.
- **Safety:** the HUD draws its own window and never touches the game process or its renderer. CIG has published no overlay policy, so it is unofficial and at your own risk; see [`docs/HUD.md`](docs/HUD.md).

## Troubleshooting

- **Hotkey works on the desktop but not in the game:** switch the method to Compatibility (HUD Manager, Contracts drawer, Setup, Hotkey method), or
  use Restart as administrator there. The line under the hotkey shows whether presses arrive and which window was in front.
- **Tray menu opens far from the cursor:** `%APPDATA%\mobiCockpit\tray.log` records where each menu was placed; please send
  the last lines when reporting it.
- **"No module named cockpit.app" crash dialog:** you started a broken or intermediate build. Run
  `dist\mobiCockpit\mobiCockpit.exe` (or the unzipped release); `tools\build.ps1` refuses to produce a broken one.
- **"Port 8750 is in use":** another program has it (or a second copy: starting the app again just brings the first
  one forward). Start with `--port N`.

## Download

Windows 10/11, no installer: get `mobiCockpit-0.7.19-win64.zip` from the
[latest release](https://github.com/h2mCoreAi/mobiCockpit/releases/latest), unzip it into a folder of its own that you can write to
(for example in Documents, not in Program Files) and run `mobiCockpit.exe` (read `START-HERE.txt` inside). The app is unsigned (a free hobby project
with no paid certificate), so SmartScreen shows "unknown publisher": choose More info, then Run anyway. The release page shows a SHA-256 for the
zip if you want to check your download, and the source is public under the MIT license. No Python needed and no game data is included.

**Updates:** the app shows a banner when a newer version exists: click Update now and it restarts on the new version, in the same folder. Your settings are
kept elsewhere (`%APPDATA%\mobiCockpit`) and stay. The zip of version 0.7.7 or older only tells you about a new version: download the next one once, and from then on it updates itself.
Copies set up with the installer of an earlier version keep updating themselves too; the installer is no longer offered since 2026-12-26.
The check is a plain HTTPS request to GitHub: no ID, name or setting is sent (GitHub sees your IP address, like any web request); untick "Check for updates automatically" in Settings, Updates to stop it. If nothing starts after an update, run `mobiCockpit.exe` from the app's folder (`%LOCALAPPDATA%\mobiCockpit` for an installed copy) and it finishes the update.

**To remove it:** quit the app and delete its folder. Settings and logs stay in `%APPDATA%\mobiCockpit`; delete that folder too if you want them gone.

**Needs WebView2** (Microsoft's web runtime) for the app window. It is built into Windows 11 and most up-to-date
Windows 10 installs; if yours lacks it, get the free "Evergreen" runtime from Microsoft. Without it the app still
works: it opens the dashboard in your default browser instead.

## Code signing policy

**Status: releases are unsigned today** (see Download for the SmartScreen steps). This project is preparing an application to the
[SignPath Foundation](https://signpath.org/); once it is accepted, releases will be signed and this section will say so. The policy below is what applies from then on.

Free code signing provided by [SignPath.io](https://signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

- **What is signed:** `mobiCockpit.exe`, built by GitHub Actions from this repository's tagged source (`.github/workflows/build.yml`).
  Third-party files in the package (the Python runtime, libraries, Velopack's own `Update.exe`) keep their publishers' signatures or none; this project does not sign other people's binaries.
- **Team roles** (a one-person project): committers, reviewers and approvers: [h2mCoreAi](https://github.com/h2mCoreAi), who is the only maintainer. Every release needs the
  approver's manual signing approval, and the account uses multi-factor authentication.
- **Privacy policy:** [PRIVACY.md](PRIVACY.md). In short: the app sends nothing by itself except the update check to GitHub (switchable off); the Feedback form is sent only when you press Send, and approved reports are listed in public with the handle you gave.
- **Verify a download:** the release page lists the SHA-256 of the zip and its VirusTotal scan. Releases after 0.7.6 also carry a signed build record: `gh attestation verify <file> -R h2mCoreAi/mobiCockpit` shows that GitHub built the file from this repository.

## Run

**Packaged app** (no Python needed): run `mobiCockpit.exe`. It opens a window and a tray icon
(Show/hide, Always on top, Open in browser, Tablet access, Pop out, HUD, Quit). The dashboard is at
`http://127.0.0.1:8750` in any browser on the PC. If the window cannot start (no WebView2) it opens
your browser instead. On first start it reads the field names from your own `StarCitizen.exe` (a few
seconds); if it cannot find the game it asks for the `LIVE` folder. A skippable setup guide then walks you through the
rest (run it again from Help or Settings). **One switch in the game, once:** its telemetry is off by default. In the game open
Options, Comms, FOIP, VR & Head Tracking, scroll to the end, set **Game Telemetry** to **Yes**, then click **Game Telemetry Passphrase** to copy it
and paste it into mobiCockpit when it asks.

**From source** (Python 3.14):

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt            # browser-only mode
.venv\Scripts\python -m pip install --require-hashes --build-constraint requirements-lock.txt -r requirements-lock.txt   # or: window, tray and build tool too, tested versions
.venv\Scripts\python -m cockpit --mock                   # fake data, no game needed
.venv\Scripts\python -m cockpit                          # real game, browser only
.venv\Scripts\python -m cockpit.app                      # window + tray
powershell -File tools\build.ps1                         # standalone app -> dist\mobiCockpit
```

Options: `--port N`, `--game-log PATH`, `--game-dir DIR`, `--no-gamelog`, `--log-dir DIR`,
`--no-log`, `--settings-dir DIR`, `--target host:port`, `--lan`, `--mock` with
`--mock-scene demo|foot|flight|alerts|ground|fight|bare` (`alerts` shows every warning and alarm without having to get shot at; `fight` plays hits, a downing and a respawn for the On foot visor).

Starting the app a second time brings the running one forward instead of opening a twin. If another program
already uses the port, the app says so; start it with `--port N`.

## On a tablet

On the PC: Settings, **Turn on tablet access**. It then shows a QR code: scan it with a tablet on the same Wi-Fi, or open
the address (like `http://192.168.1.40:8750/`) and type the code. You do this once per tablet; Settings lists the paired
devices and can forget them. An unpaired device sees nothing. Traffic is not encrypted, so use it only on a
network you trust; it only answers devices on private networks. If the PC gets another address, pair again. Windows may ask to allow the app on
private networks the first time. `/?tab=flight` shows one tab, and `&bare=1` hides the header and
tab bar. A touch screen of tablet size, held either way, gets the touch layout: bigger buttons, plain status lines, Hints, Help,
Settings and Display in the menu button, and Loadout and All contracts as buttons. A short, wide screen such as a
Corsair Xeneon Edge gets it too (with a mouse as well), with the tabs down the left side. Phones keep the normal page.
**Display** (in the menu button, or in Settings) sets Layout (Auto, Touch, PC), Size (on a PC: 100 to 150 % for the tabs with lists; greyed out on Flight, On foot and MFD, which always fill the window), and on a wide strip which side
the buttons sit on. Your tab choice, view and lock are remembered per device. From the tablet you can also change the HUD and overlay windows; pop-outs, updates, Launch Game and recording hotkeys stay on the PC.

## Where things are saved

- `%APPDATA%\mobiCockpit\`: `settings.json` (pins, labels, sound, alerts), `hangar.json`, `loadout.json`, `refinery.json`, caches
  built from your game files, `labels.json` and
  `labels.meta.json` (the field names generated from your own game files), `window.json` (window, pop-out and HUD
  settings, including the hotkey), `shards.json` (the server connection history), `deaths.json` (the death log), `telemetry.json` (the telemetry passphrase, only if you typed it into the app), `paired.json` (your paired tablets),
  `updater.log` and `tray.log` (where the tray menu opened). A file that turns out to be damaged is kept with `.bad` added to its name.
- `meshes\` in the same folder: the 3D shapes of your ship and armor, made from your own game files. Delete it any time; it is rebuilt.
- Logs: `telemetry.log`, `missions.log`, `unknown_events.log` (see below), `checks.log`, `errors.log` and the button and option logs in `%APPDATA%\mobiCockpit\logs`
  for the packaged app, `logs\` next to the source when run from source (`--log-dir` overrides). They
  contain your player name and aUEC balance: do not post them publicly.
  The exception is `errors.log`, the app's own errors: only the time, the version, the kind of error and the place in the
  app's code. It holds nothing about you or your game, is never sent, and is the one to look at when something stops working.
- The packaged app ships a `START-HERE.txt` and shows its version in the header, window title and tray tooltip.

## Design

- **Schema-light.** The game's `.proto` is embedded in `StarCitizen.exe` and can change every patch,
  so frames are decoded from the raw wire format into `path -> value` (e.g. `6.1.1.1`). Real names come
  from a schema the app extracts from your own exe (read-only, never the running process).
- **Read-only unless you say otherwise.** The telemetry client only listens, and `Game.log` is only ever read. The optional ship and
  on-foot buttons call the actions the game itself offers, one per tap; Decoy, Noise, targeting, missile count and power balance press your own key, because the game offers no action for them. One switch turns them all on, also for your paired tablets: "Let buttons control my ship" in Settings. It is off until you do.
- **Local by default.** Tablet/LAN access is opt-in, and each device is paired once with a code from the PC.
- Nothing from the game's files is shipped: no ship models, no `labels.json`, no logs.

## Logs

`logs\telemetry.log`: one timestamped line per change with schema names and enum values, an
initial-state dump, game events and connect/disconnect notes (noisy values are dead-banded; it
rotates at 5 MB). `logs\missions.log`: contract starts and ends. `logs\unknown_events.log`: mission
lines the parser did not recognise (the early warning after a patch).

## Known limits

- 3D models take a few seconds to build the first time (about 20 seconds and up to 1 GB of memory for the largest ships), show
  the ship's factory fittings rather than yours, and use a standard male body and head; where one cannot be made, a ship shows as a drawing and you as a list of what you wear.
- The game folder is found by itself for LIVE in the usual places on drives C to H; otherwise enter it once.
- The HUD cannot show over exclusive fullscreen, and only over the game's window, not over other programs' fullscreen.
- Not sent by the game: weapon fire/ammo/heat, quantum fuel, and server or shard population. LIVE 4.10 also sends no location, ping or
  server fps; 5.0 does (ping and frame rates only with the game's Debug Info on).
- Ship combat, the Industry tab, the altitude steadying and the tablet touch layout have been checked with fake data only, and the 3D models with
  real game files; none of them yet in the game or on a real tablet.
- The COOL light reads "off" even with coolers powered; its meaning is unknown (cooler power is in the
  Power indicators).
- The zone comes from HUD notices and is unknown until the first one appears after a restart.
- Loadout names come from the game's own files; an item the files do not name shows its class name, tidied.
- CIG may change or remove the telemetry API at any time and has not reviewed this app. Use at your own risk. Built and tested on LIVE 4.10; the telemetry was also checked on 5.0.205. It works only while the game offers the telemetry server. Ground vehicles (Cyclone, Ursa) send no driving data, so there is nothing to show for them.

## Tests

Plain asserts, no framework. Run them all (about 20 seconds), or one file by itself (the list is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)):

```powershell
.venv\Scripts\python tools\dev.py test
.venv\Scripts\python tests\test_docs.py
```

## License

[MIT](LICENSE), copyright TheRealKestryl. Third-party parts are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); their license texts are in the `licenses` folder of the app.

### Forks, suggestions, corrections and bugs

The quickest way is the red **Feedback** button in the app: no account needed. Approved reports are listed in public in [`docs/ISSUES.md`](docs/ISSUES.md) with the handle you typed in Contact; leave it empty to stay unnamed.

The MIT license already lets you copy, modify, fork, share and even sell this project; the only condition is that you keep the
copyright notice and license text. No permission needed, no license change needed. Suggestions, corrections and bug reports are very
welcome: open an issue at https://github.com/h2mCoreAi/mobiCockpit/issues, or send a pull request.
See [CONTRIBUTING.md](CONTRIBUTING.md) for how (and please never attach `Game.log`, it holds your player handle).

# Privacy policy

mobiCockpit is a free, open-source (MIT), unofficial Star Citizen companion dashboard. This page says exactly what it does with your data.
Short version: **it sends nothing by itself except the update check to GitHub**, which can be switched off (and, if you turn on the text pack's "Keep it current" with StarStrings, a check for a newer StarStrings file, also on GitHub). If you use the red Feedback button,
what you typed is sent when you press Send, and an approved report is listed in public with the handle you gave.

## What stays on your PC

- The app reads the game's local telemetry stream (a port on your own PC), the game's `Game.log`, your keybind file (`actionmaps.xml`) and, for the Keybindings list, the game's default keybinds and
  action names out of `Data.p4k` and `global.ini`, all read-only. It never sends input to the game (except the opt-in buttons below: through the game's own calls, and for Decoy, Noise, targeting, missile count and power balance by pressing the key you set), never reads the game's memory, and never talks to Cloud Imperium Games' servers.
- The Options tab reads the game's option list from `Data.p4k`, your `attributes.xml` and `user.cfg`. Only when you tick the switch in Settings, and only on this PC while the game is closed, it can also change one option at a time in those two files (backup first; each change is logged in options.log with the option name and values, never a secret). Values whose names say they are secrets (the telemetry passphrase, tokens, account ids, hashes) are blanked on this PC before anything reaches the page. The rest of your option values are shown; with tablet access on, anyone on your network who can open the dashboard can read them.
- It also reads ship, item, mining and contract facts and the 3D models of the ship and armor you are using out of your own `Data.p4k`, read-only.
- Everything it learns is shown on your screen and kept in files on your PC only:
  - `%APPDATA%\mobiCockpit\`: your settings, window and HUD layout, the field names generated from your own game files, the game's default keybinds read from `Data.p4k` (`keybind_defaults.json`, rebuilt after a game update), your death log (`deaths.json`: when it happened and the last readings the telemetry sent before, such as speed and oxygen; no handle, address or item id), and a tray log.
  - `%APPDATA%\mobiCockpit\loadout.json`, only if you press Save as my loadout: weapon names and classes, item counts and the time.
  - `%APPDATA%\mobiCockpit\logs\`: `telemetry.log`, `missions.log`, `unknown_events.log`. These can contain your player name and aUEC
    balance, so do not post them publicly. The app never uploads them.
  - `%APPDATA%\mobiCockpit\refinery.json`, only if you add a refinery order: its name, place and timer.
  - `%APPDATA%\mobiCockpit\logs\checks.log`: what the combat features showed (kit counts, weapon names, injuries, alerts, deaths) with times. No player
    name or balance. Capped at about 1 MB.
  - `%APPDATA%\mobiCockpit\logs\errors.log`, only once something in the app fails: the time, the app version, the kind of error and the place in the app's own code. No player name, item id, balance,
    passphrase, folder or line of `Game.log`. Capped at about 1 MB and never sent.
  - `%APPDATA%\mobiCockpit\hangar.json` (ships you piloted, your notes) and `shards.json` (your recent server connections, no address).
  - `%APPDATA%\mobiCockpit\telemetry.json`, only if you type the game's telemetry passphrase into the app. It is never shown again or logged.
  - `%APPDATA%\mobiCockpit\paired.json`, only once you pair a tablet: the kind of device, the day it was paired and last used, and a fingerprint of its key (not the key). The device keeps the key in one cookie, used for nothing else.
  - If one of these files is damaged, the app keeps it beside the new one with `.bad` added to its name. Typing a new passphrase deletes such a copy of `telemetry.json`.
  - Caches built from your own game files (ship and item names, weapon and armor facts, mining data, and the 3D shapes of your ship and armor in `meshes\`), rebuilt after a game update.
  - Updater messages in `updater.log` next to your settings.
- Your aUEC changes and hauling list (Industry tab) and ship kill tally are held in memory only and end when the app closes.
- There are no accounts, no analytics, no usage statistics and no automatic crash reports.
- The dashboard is served on `127.0.0.1` (this PC only). Tablet/LAN access is **off by default**; if you switch it on (in Settings on the PC, or `--lan`),
  a device on your own network can open the dashboard after you pair it once with a code that only the PC shows. Other devices see a page that asks for the code. Paired devices see what the dashboard shows (including your aUEC and, after you lose a ship, the name of the player who
  destroyed it) and can change alerts, pins, labels, sound and the in-game HUD and overlay windows, silence an alarm, and change the saved kit, injuries, refinery orders and the earnings list.
  If you switch on "Let buttons control my ship" in Settings (off by default), every paired device can press the buttons too, Decoy and Noise included, and that acts in the game.
  They are not told your game folder. Forget a device in Settings and it is out at once. Traffic on your network is not encrypted.

## What the app sends over the internet

The app uses HTTPS to **GitHub** (github.com and its release-download hosts) for updates and the optional StarStrings text, and to our feedback service on **Cloudflare** when you
send the Feedback form. Both, like any web server, can see your IP address and the usual request details. GitHub's handling is described in [GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement).

| What | Where to | What is sent | Default | Turn it off |
|---|---|---|---|---|
| Check for a newer version of mobiCockpit | this project's GitHub releases (`h2mCoreAi/mobiCockpit`) | one request for the release list; **no ID, name, version of your PC or setting** (checked on the wire, `docs/UPDATER_PLAN.md`) | on, a little after start, about hourly and when the window comes back | Settings, Updates, untick "Check for updates automatically" |
| Install an update | the same releases | a download of the new version's package, verified against its SHA-256; **only after you click Update now**, and only for a copy that can update itself (an installed one, or a zip newer than 0.7.7) | never automatic | do not click it |
| StarStrings text for the text pack | the community project's GitHub releases (`MrKraken/StarStrings`) | a request for the release list and a download of its text file; no ID, name or setting | when you press Preview or Apply; at app start and about every six hours only while "Keep it current" is ticked too | Settings, Text pack, untick "Start from StarStrings" |

| Feedback (only when you press Send) | a Cloudflare Worker (source in `feedback-worker/`), which files it as an issue in a private GitHub repository the developer reads; from there it goes through an approval queue on Discord, and **approved reports are published** (see below) | the category, summary, details and contact you typed; and, while the box is ticked, the app version, the PC's Windows version, the browser and screen size of the device you send from, the layout and the tab. No game files or logs | never automatic | do not press Send |

The Worker uses your IP address only to limit how often one sender can post, and does not put it in the issue. Cloudflare's own request logs for the service are described in [Cloudflare's privacy policy](https://www.cloudflare.com/privacypolicy/). To have a report removed, ask as described in [`SECURITY.md`](SECURITY.md) (in private).

**Approved reports become public.** When the developer approves a report, a public GitHub issue and a line in [`docs/ISSUES.md`](docs/ISSUES.md) show its category, a short summary of what you
wrote and the handle you typed in Contact. Leave Contact empty and no handle is shown; do not put anything in the form that you would not want others to read. Reports that are not approved are not published.
A public entry can be removed when you ask, but copies made by others (search engines, forks, the repository's history) may remain.

Nothing else is contacted. The app does not phone home, and a copy that cannot update itself (a zip of 0.7.7 or older) only shows a
"newer version exists" notice.

## What the app changes on your PC

- **Zip:** nothing outside its own folder except the settings and logs in `%APPDATA%\mobiCockpit`. Delete both folders to remove everything.
- **Installer** (offered up to 2026-12-26): installs for your user only (no administrator rights) into `%LOCALAPPDATA%\mobiCockpit`, and adds a Desktop shortcut, a Start
  menu shortcut and an entry in Add/Remove Programs. Uninstall from there removes the program folder. Your settings and logs in
  `%APPDATA%\mobiCockpit` are **not** removed; delete that folder yourself if you want them gone.
- **Own text pack** (off until you press Apply in Settings, Text pack): builds the game's English text on your PC from your own `Data.p4k` and writes it to
  `Data\Localization\english\global.ini` in the LIVE and PTU folders, next to a backup (`global.ini.mobicockpit-backup`) and a small note
  (`global.ini.mobicockpit-pack.json`); it adds the same `g_language = english` line to `user.cfg` if missing, after a dated copy of that file (`user.cfg.mobicockpit-<time>.bak`). It never writes while the game runs, and
  Restore puts the backup back; "Use the game's own text" renames the text file. The text comes from your own game files and, while "Start from StarStrings" is ticked, from that community file, which is downloaded from GitHub (a copy stays in `%APPDATA%\mobiCockpit` as `starstrings-LIVE.ini` / `starstrings-PTU.ini`). The app also keeps two caches in
  `%APPDATA%\mobiCockpit` (`contractinfo.json` for the Missions range line, `shipnames.json` for Hangar names), rebuilt after a game update.
  The own text pack and the opt-in option editing (above) are the only things the app writes outside its own folders.
- **Buttons that control your ship** (off until you switch them on in Settings; the button group you last opened on the Flight tab is kept only in this browser): a tap sends one action name to the game on this PC (never over the internet); Decoy, Noise, targeting, missile count and power balance press the keyboard key you set in the game, which is read from your keybinds and not stored; the app's own `actions.log` keeps the action name, the result and the time, and for a Deck tap that was turned away or had no result one of a fixed list of reasons (also from a paired tablet), nothing else (500 KB, then one older file, `actions.log.1`). It is in the app's log folder and is never uploaded.

## Release builds

Releases are built by GitHub Actions from the tagged source. The built zip is uploaded to VirusTotal for a malware scan (a build-time
step; the app itself never contacts VirusTotal). Once signed, releases are signed through SignPath Foundation (see "Code signing policy" in the
[README](README.md)).

## Questions or problems

Use the Feedback button, or open an issue at https://github.com/h2mCoreAi/mobiCockpit/issues. This policy changes only together with the code, in the same commit.

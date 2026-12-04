# StarStrings updater in mobiCockpit: plan and checks

Status 2026-12-03: BUILT, awaiting the owner's live try-out and "Commit". Approved by the owner on 2026-12-03 ("Proceed as recommended"), which
added rule 13 to `AGENTS.md`.

## Source reviewed

The owner's PowerShell launcher (`%LOCALAPPDATA%\SC-StarStrings\SC-StarStrings-Launch.ps1`, started by a Desktop shortcut): it asks
GitHub for the `MrKraken/StarStrings` releases `latest` (LIVE) and `latest-ptu` (PTU), downloads `StarStrings-LIVE.zip` / `-PTU.zip` when the
asset's `updated_at` differs from the saved stamp, extracts every `Data/*` entry over the game folder, appends `g_language = english` to
`user.cfg` when missing, then starts the RSI Launcher and another overlay.

## What changed in the port

| Old script | mobiCockpit |
|---|---|
| Runs on every game launch, hidden, `-ExecutionPolicy Bypass` | Automatic by default (owner, 2026-12-03): a check 20 s after start and every 6 h, or the Update button; one tick turns it off; status shown in Settings |
| Extracts any `Data/*` entry, no path check | Only `Data/Localization/**/*.ini`; `..`, absolute, drive, backslash and non-ini entries skipped; whole zip validated before any write |
| No integrity check | Size caps (zip 64 MB, unpacked 192 MB), GitHub's published SHA-256 checked, zip tested |
| Overwrites in place | Temp name then swap; the file that was there is kept once as `<name>.mobicockpit-backup` |
| Runs while the game may be open | Refuses while `StarCitizen.exe` runs; checked again before each channel |
| Redirects unchecked | HTTPS only; API host and GitHub's asset hosts only, redirects included |
| Launches the RSI Launcher and another overlay | Not ported (the owner's shortcut can stay for launching) |

## Checks done (2026-12-03)

- Unit tests with a fake network and temp folders (`tests/test_starstrings.py`, 10): traversal, absolute and non-ini entries, hash mismatch,
  oversize, damaged zip, backup kept once, redirects off GitHub refused, the `user.cfg` line never rewrites, current / forced / failed channel,
  refusal while the game runs, stops when the game starts between channels, a dying thread still ends in a status, the endpoint (bad bodies 400,
  cross-origin 403, no hook 404).
- Live, read-only against GitHub with everything written to temp folders (never the game): both channels' metadata read; GitHub publishes the
  SHA-256 and the download matched it; each zip holds `Data/Localization/english/global.ini` (11 MB LIVE, 11.6 MB PTU) and a `USER.cfg`, which is
  not extracted (the old script skipped it too); only the `.ini` was installed.
- The Settings section on 8751 with Star Citizen running on this PC: detected as running, button disabled, message shown.

## Not verified yet

- The update itself into the real game folders from the page (the game was running during development; the owner closes it and presses Update).
- The first update after install downloads once even if the old script already did (our version stamp starts empty) and backs up the current
  file as the "original", which then is the old StarStrings file, not the vanilla one.

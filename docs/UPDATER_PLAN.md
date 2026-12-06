# In-app updater plan (proposal, 2026-12-06; nothing built, not yet approved as a rule)

Goal (owner): run the app, it notices a newer GitHub release, shows a small banner near the top of the window, one click
downloads it, applies it and relaunches the new version. Settings stay (they live in `%APPDATA%\mobiCockpit`, outside the app).

Approach: the industry standard, a per-user installer plus a background updater that puts each version in its own folder and
switches on restart (Chrome, Discord, Slack, VS Code). Tool: **Velopack** (PyPI `velopack`, Python API `UpdateManager`; its
packaging tool `vpk` is a .NET global tool, so building releases needs the .NET SDK; users need nothing). Docs:
https://docs.velopack.io/getting-started/python . Pin a stable release; PyPI also lists many `.dev` builds.

## Ground rules this plan must respect

- New network use: needs a new **rule 14** in `AGENTS.md` before phase 3 (HTTPS to this one GitHub repository's releases only,
  generic User-Agent, nothing about the player, replaces only the app's own files). Owner approves the wording first.
- Rule 3: never touch the owner's running app on port 8750; all tests use scratch folders, port 8751 and a fake feed.
- Rule 8: nothing is pushed, tagged or released without the owner's OK; every real release is an explicit ask.
- Only loopback clients may start an update (like `/api/setup`); a tablet page may see the banner but not press it.
- No update while the player is mid-session without the player's click: nothing installs by itself, the banner is the only prompt.

## Architecture (one path, each stage logs one line to `updater.log` so a failure points at its stage)

```
GitHub Releases (feed + packages)
  --[A check]--> version compare --[B banner]--> page asks POST /api/update
  --[C download]--> Velopack download + hash check --[D apply]--> app exits, Velopack switches the version, relaunch
```

Each stage has its own error code in the status (`check_failed`, `download_failed`, `verify_failed`, `apply_failed`) so a
report says which stage broke without reading code.

## Phases (each ends in a gate; do not start the next until the gate passes; each is its own commit)

### Phase 0: feasibility spike (no repo changes, scratch folder only)
Do: install `vpk`; `vpk pack` the current `dist\mobiCockpit` into a Setup.exe into a scratch dir; install, run, uninstall.
Gate (all must hold): window, tray icon, splash, pop-outs and HUD work from the installed location; `%APPDATA%` data is found;
WebView2 detection unchanged; the packaged exe still shows version and `--selftest` passes; uninstall leaves `%APPDATA%` alone;
Velopack's Python module imports inside the frozen build (PyInstaller hidden import). If any fails: stop and report; fall back
options are in "If the spike fails".

**Phase 0 result (2026-12-06): PASSED.** Done in the scratch folder only, no repo change. Tools: .NET SDK 8 was already installed; `vpk` 1.2.161
installed with `dotnet tool install vpk --tool-path <scratch>` (not global); Python package `velopack==1.2.161` pip-installed into `.venv`
(a Windows `velopack.pyd`, imports fine). A scratch PyInstaller entry did `import velopack; velopack.App().run()` before importing `cockpit.app`
(Velopack needs that call first in the program, it answers the installer's `--veloapp-install` / uninstall hooks) and PyInstaller bundled `velopack`
with no extra flags. `vpk pack` gave `Setup.exe` 35.8 MB, full package 28.7 MB (smaller than the 51 MB folder). Silent install to a scratch folder worked
(`<root>\current\mobiCockpit.exe`, `Update.exe`, `packages\`, Desktop and Start-menu shortcuts), the install hook ran, `--selftest` from the installed copy
reported every check true (window, pop-outs, opacity, HUD, hotkey, throttle window, tray DPI, LAN toggle), `/api/state` reported 0.2.2, and
`Update.exe uninstall --silent` removed the folder, both shortcuts and the registry key and left the settings folder alone.
Findings to carry forward: (1) `Setup.exe ... -- <exe args>` panics in 1.2.161 (clap "Mismatch ... EXE_ARGS"), so do not pass app arguments through Setup;
(2) silent Setup does not start the app; (3) the packaged title ("mobiCockpit spike") names the shortcuts, so set `--packTitle` deliberately;
(4) installs default to `%LOCALAPPDATA%\<packId>`; (5) not yet tested: `UpdateManager` inside the frozen app, a real feed, delta packages (phases 2 to 5),
and the interactive (non-silent) Setup look.

### Phase 1: release build (tools only)
Do: a `tools\release.ps1` that runs the tests, `build.ps1`, then `vpk pack` with the version from `cockpit/__init__.py`, producing
the Setup.exe, the full package and the release feed files in a scratch `releases\` folder (git-ignored). Keep the plain zip too.
Gate: two builds (0.0.1 and 0.0.2 fake versions) in scratch; `vpk` produces a delta; the build check (no CIG data, no labels,
logs or settings inside) runs on the packed result.

**Phase 1 result (2026-12-06): PASSED.** Added `tools\release.ps1`, `velopack==1.2.161` in `requirements-window.txt`, the `velopack.App().run()` call at the top of `mobicockpit_window.py`, a
velopack check in `build.ps1`, and `releases/` in `.gitignore`. Stages name themselves in their errors (`stage 1 tests`, `2 build`, `3 pack`, `4 check`). Verified in scratch
folders (never `dist\` or the owner's copy): the script ran all ten test files, built, packed 0.0.1 (full 28.7 MB, Setup 35.9 MB, plain zip 26.7 MB) and then a changed 0.0.2, which gave a
46 KB delta package; the feed (`releases.win.json`) lists SHA-256 for every package; the forbidden-file scan of the package passed; `--selftest` of the freshly built exe (entry
point change included, not installed) reported every check true. The delta was tiny because only a comment in the page changed; a real release will be larger. A missing test file or vpk
stops the script with a message. Not tested: running the script on the real version number into `releases\`, and Setup/updates from the packed output (phases 2 and 5).

### Phase 2: update-on-disk test rig (no network)
Do: serve the scratch `releases\` folder from a local static server (port 8752); install 0.0.1; point it at the local feed
(`--update-url` for tests only); update to 0.0.2 by hand through Velopack's own tools.
Gate: 0.0.2 runs, settings kept, old version kept for rollback, a corrupted package is refused.

### Phase 3: updater module and API (`cockpit/updater.py`, after rule 14 is approved)
Do: a small class like the StarStrings `Updater`: injectable feed URL, clock and Velopack manager so tests need no network.
Methods: `check()`, `download()`, `apply()`; state `{state, latest, current, message}` in `/api/update` (GET status, POST start,
loopback only). Check a short while after start and every few hours; an Off tick in Settings; the version the player skipped is
remembered. Frozen-only: from source (`python -m cockpit`) the updater reports "not an installed copy" and does nothing.
Gate: unit tests with a fake manager (up to date, newer, download error, hash error, apply error, skipped version, source run);
the loopback-only and same-origin guards tested like `/api/setup`.

### Phase 4: banner and Settings
Do: a slim banner under the header ("Version X is available. Update now / Later / Skip this version"), progress text while
downloading, "Restarting" before the exit; a Settings line with the current version, "Check now" and the auto-check tick; the
same banner in pop-outs is hidden (`bare`). Page only talks to `/api/update`.
Gate: checked in the browser pane against a mock `/api/update` at several sizes (the window now scales with CSS zoom, see
`AGENTS.md` section 8); banner not shown on a LAN client's Update button.

### Phase 5: end-to-end on a scratch install
Do: install 0.0.1 from the local feed, run it, click the banner, watch it go to 0.0.2 and relaunch; repeat with a deliberately
bad package, with the feed offline and with the app started from a read-only folder.
Gate: every failure leaves the old version running and says which stage failed.

### Phase 6: first real release (owner's explicit OK)
Do: publish the first Velopack release (needs the owner's go-ahead, rule 8); owner installs it by hand once (the old zip users
must do that one step too); the next release is the first real in-app update. README and `START-HERE.txt` updated, rule 14
in `AGENTS.md`, a `DECISIONS.md` entry. Code signing: decided 2026-12-06 to stay unsigned (see below and `docs/DECISIONS.md`); Velopack supports signing if that changes.

## Troubleshooting map (where to look first)

| Symptom | Stage | First check |
|---|---|---|
| No banner though a newer release exists | A | `updater.log` for `check_failed`; feed URL; version compare; auto-check tick; source run |
| Banner but the click does nothing | B | loopback guard (tablet?), `/api/update` response, console |
| Download stalls or fails | C | `updater.log` `download_failed`, size/hash, network, disk space |
| Hash or package refused | C | `verify_failed`; do not retry blindly: the feed and package disagree |
| App closes, old version returns | D | `apply_failed`; Velopack's own log next to the install; antivirus quarantine |
| App closes and nothing starts | D | the install folder's `current` version; Velopack rollback; run the previous version's exe |
| Works from source, not installed | all | the frozen build is missing the `velopack` import: check the PyInstaller warn file |

## If the spike fails

1. Velopack's Python module does not work frozen: call its `Update.exe` from our own code, or write the packaging with a small C# glue app.
2. Velopack does not suit the build: Inno Setup installer plus our own versioned-folder launcher (more code to own).
3. Neither is worth it: keep the zip and show only a "new version available" banner that links to the release page (phases 3 and 4 without download or apply).

## Decisions needed from the owner before phase 3

- Rule 14 wording and whether the automatic check is on by default (recommended: on, one tick to turn off, like StarStrings).
- Whether to also keep publishing the plain zip (recommended: yes, for people who do not want an installer).
- ~~Code signing~~ decided (owner, 2026-12-06): no paid certificate, release unsigned. Make that painless: README and `START-HERE.txt`
  explain More info, Run anyway; each release shows its SHA-256; scan each release on VirusTotal and report any antivirus false
  positive to the vendor; keep the code open source; two-factor authentication on the GitHub account (the updater's hash check does not
  help if the account were taken over). Possible later step: apply to the **SignPath Foundation** (free code signing for open-source
  projects, with eligibility conditions and an application); if accepted, add signing to `tools
elease.ps1` (Phase 1) and the
  updater's trust story improves. Not a blocker for any phase.

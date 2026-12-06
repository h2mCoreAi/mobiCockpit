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

**Phase 2 result (2026-12-06): PASSED, with two corrections to the plan.** Rig (scratch only, ports 8752 and 8753, both stopped): packed 0.0.1 and 0.0.2 into one folder, served it with
`python -m http.server`, installed 0.0.1 with the saved Setup, then drove Velopack's `UpdateManager` from a scratch script using `HttpSource` and an explicit `VelopackLocatorConfig`
(root, `Update.exe`, `packages`, `current\sq.version`, `current`, not portable). Results: `check_for_updates()` found 0.0.2 as a delta over 0.0.1; `download_updates()` then
`apply_updates_and_exit()` switched `current` to 0.0.2 (the page file showed the new change); the freshly updated copy passed `--selftest` (all true); the settings file in the settings folder was
untouched. A 0.0.3 package with flipped bytes (delta and full) was refused: `RuntimeError: Checksum did not match ... expected ... actual ...` (the delta failed, it fell back to the full package, which failed too), the
installed copy stayed 0.0.2 and ran. Corrections: (1) **no old-version folder is kept for rollback**: after an update `packages` holds only the newest full package and `current` is replaced;
Velopack's protection is that the apply is staged and checked (a bad package never reaches `current`), not a second copy. The plan's "old version kept" gate therefore becomes "a bad package never replaces the working
one", which passed. If we want a way back to the previous version, we must keep the previous release downloadable and offer a reinstall. (2) `--update-url` in the app is not needed: the module takes the feed as a
parameter, which the tests can set. Also seen: a failed download leaves `*.partial` files and a `VelopackTemp` folder in `packages` (harmless; Phase 3 should clean `.partial` files after a failed download), the
progress and `apply_updates_and_exit` never return (the process ends, so print or log before calling it), and `Update.exe uninstall` cleaned everything. Not tested: GitHub as the feed source (`GithubSource`, rate limit 60 an hour without a
token), a very large real delta, and an update while the app is running from the installed folder (Phase 5).

### Phase 3: updater module and API (`cockpit/updater.py`, after rule 14 is approved)
Do: a small class like the StarStrings `Updater`: injectable feed URL, clock and Velopack manager so tests need no network.
Methods: `check()`, `download()`, `apply()`; state `{state, latest, current, message}` in `/api/update` (GET status, POST start,
loopback only). Check a short while after start and every few hours; an Off tick in Settings; the version the player skipped is
remembered. Frozen-only: from source (`python -m cockpit`) the updater reports "not an installed copy" and does nothing.
Gate: unit tests with a fake manager (up to date, newer, download error, hash error, apply error, skipped version, source run);
the loopback-only and same-origin guards tested like `/api/setup`.

**Phase 3 result (2026-12-06): PASSED.** Rule 14 approved by the owner and added (`AGENTS.md`, `CLAUDE.md`, `docs/DECISIONS.md`). Built `cockpit/updater.py`, `/api/update` in `web.py`
(GET status; POST `action` check / install / skip and `auto`; loopback only, same-origin, strict input), the wiring in `app.py` (`update_hook`, a check 45 s after start then every 4 h when the auto tick is on, never in `--selftest`),
and `tests/test_updater.py` (14 tests, fake manager). Design points: install = one click: download (Velopack checks the feed's SHA-256), then `wait_exit_then_apply_updates(info, silent=True, restart=True)` so Velopack's
`Update.exe` waits for our graceful quit instead of the app killing itself; a failed download removes the `.partial` files; each stage logs a line to `updater.log` in the settings folder; skip is a version string.
Plain-zip and source copies cannot install: `real_manager()` raises `NotInstalled`, and the updater only reads the latest release's version from `api.github.com` (state `notice`, or `not_installed` when up to date). Verified: all 11 test files
pass (157 tests); the app started from source with `--selftest` passed every check, and a live `POST /api/update {"action":"check"}` hit the real GitHub API once and answered `not_installed` (v0.2.2 is the latest and this is 0.2.2), with a line in `updater.log`.
Not verified: Velopack's `GithubSource` against a real published Velopack release (none exists yet: phase 6), what the Velopack client sends on the wire (README must state it before release; check with a proxy or its source), and the
install + restart path with the real manager (phase 5).

### Phase 4: banner and Settings
Do: a slim banner under the header ("Version X is available. Update now / Later / Skip this version"), progress text while
downloading, "Restarting" before the exit; a Settings line with the current version, "Check now" and the auto-check tick; the
same banner in pop-outs is hidden (`bare`). Page only talks to `/api/update`.
Gate: checked in the browser pane against a mock `/api/update` at several sizes (the window now scales with CSS zoom, see
`AGENTS.md` section 8); banner not shown on a LAN client's Update button.

**Phase 4 result (2026-12-06): PASSED.** Page: banner `#upd` under the header (Update now / Later / Skip this version; downloading and installing text; an install-failure banner with Check again / Dismiss; a link to the release page for a
copy that cannot self-update; a failed check stays silent; a skipped version stays hidden), a Settings (General) "Updates" section (Check for updates, Install now when waiting, the auto-check tick, plain explanation, version), polling `/api/update` every 10 s (every second while busy), main window and local page only.
Checked in the browser pane against a scratch mock of `/api/update` (states edited by hand): available, downloading (42%), applying, verify_failed, notice, skipped and check_failed hidden, current; the clicks sent exactly `install` and `skip`
(with the version) to the endpoint; "Later" hid the banner; Settings section built and showed the tick on. Found while testing: the new fifth tab (Activity) made the header overflow at the scaled width, and CSS media queries see the real window width, not the zoomed one,
so the header is now always compact and may wrap, `#ver` hides under a 1700 px window, and the scale base width is 1500 (verified no overflow at 960, 1000, 1280 and 1920 px wide). One page test added (`test_updater.py`, 15 tests). Changed from the plan: the README and
`START-HERE.txt` text about the check moves to phase 6, because it would describe behaviour the released version does not have yet (rule 14 still requires it before the release). Not verified: the banner in the real native window
(WebView2) and whether a click on the release-page link opens the browser from inside the native window (it may not: the page text also names the repository; a fallback would need an app hook to open the browser).

### Phase 5: end-to-end on a scratch install
Do: install 0.0.1 from the local feed, run it, click the banner, watch it go to 0.0.2 and relaunch; repeat with a deliberately
bad package, with the feed offline and with the app started from a read-only folder.
Gate: every failure leaves the old version running and says which stage failed.

**Phase 5 result (2026-12-06): PASSED, one case not tested.** Real Velopack 1.2.161 manager, a scratch install (`Setup.exe --silent
--installto`), a local HTTP feed, the app on port 8751. Test hook: env var `MOBICOCKPIT_TEST_UPDATE_FEED` (only a `127.0.0.1`/`localhost`/`[::1]`
http URL is accepted; anything else is ignored, so it cannot redirect a real install). Found and fixed: the relaunch lost the app's arguments
(now `restart_args=sys.argv[1:]`); a `Setup.exe -- args` clap panic (do not pass args through Setup); an unreadable packages folder raised from
the partial-file clean-up and hid the real download error (now swallowed, test added).
- A, update 0.0.1 to 0.0.2 by the banner path: downloaded, SHA-256 checked, handed to `Update.exe`, app quit, new version relaunched with the same arguments.
- B, corrupted package: `verify_failed`, the old version keeps running.
- C, feed offline: `check_failed`, nothing else changes.
- D1, packages folder not writable (ACL deny): the old version keeps running with a named error; the code is `apply_failed` (the OS error text is in the message).
- Not tested (D2): `Update.exe` failing after the app has quit (for example `current` locked). Velopack applies a staged package and a bad one never replaces `current`, but whether it relaunches the old version in that case is unconfirmed; check in phase 6 on the first real release.
Tests: 160 across eleven files. Scratch servers and install removed; the owner's Desktop copy (port 8750) was not touched.

### Phase 6: first real release (owner's explicit OK)
Do: publish the first Velopack release (needs the owner's go-ahead, rule 8); owner installs it by hand once (the old zip users
must do that one step too); the next release is the first real in-app update. README and `START-HERE.txt` updated, rule 14
in `AGENTS.md`, a `DECISIONS.md` entry. Code signing: decided 2026-12-06 to stay unsigned (see below and `docs/DECISIONS.md`); Velopack supports signing if that changes.

**Phase 6 result (2026-12-06): `v0.3.0` built and published** (owner approved version and publish). Assets: `mobiCockpit-win-Setup.exe`,
`mobiCockpit-0.3.0-full.nupkg`, `releases.win.json`, `mobiCockpit-0.3.0-win64.zip`; unsigned. README and `START-HERE.txt` describe the installer and the check. Still to
verify by hand: install `Setup.exe` once (owner), see the banner stay quiet on 0.3.0, then the next release is the first real in-app update (also
tests `GithubSource` on a real release, the release-page link from the native window, and the unverified D2 case).

### Phase 7: first real in-app update (owner chose this, 2026-12-06)
Do: release 0.3.1 (small change: Settings, Updates shows the last check time; delta package 47 KB) and click Update now in the installed 0.3.0.
Gate: the installed app goes to 0.3.1 and relaunches by itself. Also confirms `GithubSource` on a real release and the release-page link.
**Result:** published 0.3.1; **PASSED (owner, 2026-12-06): clicked Update now in the installed 0.3.0, it went to 0.3.1 and relaunched.** 
**D2 result (2026-12-06, scratch install, a file inside `current` held open by another process):** when the swap cannot happen, `Update.exe` retries
about 10 s, leaves `current` untouched, logs "Unable to start the update, because one or more running processes prevented it" and **relaunches the old
version**, which shows the update as available again (the log is `%LOCALAPPDATA%\velopack\velopack_mobiCockpit.log`, a shared name per app id). If it fails even earlier
(the manifest `sq.version` itself locked) `Update.exe` exits without a relaunch and nothing is running; `current` is intact and the next manual start
applies the staged package (Velopack's startup hook applies a downloaded update on the next launch). No code change needed; troubleshooting map row "App closes and nothing starts" is confirmed.
Gotcha: a silent scratch `Setup.exe` uses the same app id as the real install, so it overwrote the owner's Desktop/Start-menu shortcuts and Add/Remove entry
(restored by hand afterwards; the real install was never touched). Next time give the scratch pack a different `--packId` or restore those three things.

### Open items after phase 7 (in this order; each is its own commit; none changes a rule)
Phases 0 to 7 are done. What is left, in the recommended order:
1. **Wire check** (privacy claim): capture what the installed app sends on a check (Velopack `GithubSource`: host, path, headers, User-Agent) against a local
   listener or a proxy, and compare with what README and Settings say ("nothing about you or your PC is sent"). Fix the wording or the request if they differ.
   Gate: a recorded request list in this plan; the claim matches it.
2. **x86 pack warning:** `vpk` said "No architecture specified with --runtime, defaulting to x86". Pass `--runtime win-x64` in `toolselease.ps1`, rebuild a scratch
   pack and check the installer still installs and updates. Gate: pack log without the warning; scratch install and update pass. Ships with the next release.
3. **VirusTotal scan** of `Setup.exe` and the zip for each release; add the report link to the release notes and `toolselease.ps1` output hint. Report any
   false positive to the vendor.
4. **Release-page link in the native window:** check that "Open the release page" opens the default browser from the pywebview window (only shown to
   plain-zip and source copies). If it does not, add an app hook that opens it. Gate: click works in the zip copy.
5. **Failed-apply README line** (optional): one sentence saying to start `mobiCockpit.exe` from the install folder if nothing starts after an update.
6. **Later, no date:** apply to SignPath Foundation (see "Decisions needed"); a `toolselease.ps1` publish step (upload assets, SHA-256 notes) to replace the manual `gh release create`.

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

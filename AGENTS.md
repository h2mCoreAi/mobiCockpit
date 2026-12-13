# mobiCockpit: handover and agent guide

**This is the one file to read first.** It is written so that any agent or AI (Claude, GPT, Cursor,
a human) can take over the project from zero. Read it fully, then `docs/PROGRESS.md` (status and
open work). Everything else is reference, linked from "Where to read next". If another file
disagrees with this one, this one wins.

**Maintenance rule (applies to every agent, every commit): see "Handover protocol" below.
After each commit this file and `docs/PROGRESS.md` must be current.** A pre-commit hook and
`tests/test_docs.py` enforce part of it.

Last full review: 2026-12-13, after release `v0.5.0` (rule 15, the Classic removal and the Debug status line were added 2026-12-06; the location window was removed 2026-12-09). Current status and open work: `docs/PROGRESS.md`.

---

## 0. Start here (do this when a session begins, whatever the owner's first message says)

1. **Orient.** Read this file fully, then `docs/PROGRESS.md`. Run `tools\release_check.py`: if it says RELEASE DUE, finishing that release comes first (rule 16). Skim `docs/DECISIONS.md` headings.
2. **Check the ground.** `git status` and `git log --oneline -5` (clean tree expected); run the fifteen test
   files (section 7) and expect all to pass; check `Get-Process mobiCockpit` and ports 8750/8751 (the owner's
   app may be running: leave it alone, and do not rebuild `dist\` while it runs).
3. **Pick the task.**
   - If the owner's message names a task, do that.
   - If it is only "start", "continue" or a bare instruction to read this file, do the **Next action** in
     `docs/PROGRESS.md` (top of the file). It is written to be self-contained: goal, steps, acceptance
     criteria, files to touch. Do not wait to be told; do not ask the owner which task unless that section
     says a decision is needed.
4. **Report in 3-4 lines** what state you found and what you are about to do, then do it.
5. **Finish properly:** tests pass, verified live where possible, docs updated (Handover protocol), then ask
   the owner for the go-ahead to commit. After the commit, **rewrite the Next action** so the following
   session starts at the right place.

## 1. What this is, in 60 seconds

A **read-only** Star Citizen companion dashboard for **LIVE 4.10.x**. It reads two things the game
already writes on the owner's PC: the local gRPC telemetry stream (`127.0.0.1:50051` on 4.10, `2942` before) and `Game.log`.
It decodes them, and serves a web page (ship/on-foot cockpit, missions, loadout, zone, alerts,
log) to a native window, any browser on the PC, or a tablet on the home network.

- Default run: the packaged app `dist\mobiCockpit\mobiCockpit.exe` (window + tray icon) serving
  `http://127.0.0.1:8750`. Developers run `python -m cockpit` (browser only) or `python -m cockpit.app`.
- **Owner** = the only developer, tester and first user (Windows 11, primary monitor 2560x1440 at 125 % scaling, a second
  monitor 1920x1080 at 100 %, a tablet; plays Star Citizen in a window mode that lets the HUD show over it). "Works on the owner's PC next to the live game" is the bar.
  The owner decides what ships; ask only when a choice is genuinely theirs.
- Goal beyond the owner: give the app to other players with no Python install (see Roadmap).
- **Separate from mobiOverlay** (the owner's UEX trade overlay in `..\mobiOverlay`). That project
  promises it never touches the game; this one reads the game's local API, so it lives apart.
  Never merge them or import code across.
- Git: `main`, remote `origin` = https://github.com/h2mCoreAi/mobiCockpit (**public**, MIT). The first push and the
  `v0.1.0` tag/release were done at the owner's request on 2026-12-02. **Still never push, tag or release without the
  owner's explicit OK** (rule 8). Committer identity is a placeholder (`mobiCockpit <mobicockpit@localhost>`).

## 2. Hard rules (four) and guidelines (everything else)

**Owner decision 2026-12-09:** only the four rules below are hard (H1 to H3 protect the game account; H4, added the same day, keeps releases on a fixed schedule). They protect the player's game account (anti-cheat) and nothing, not
a request and not a convenience, overrides them. Every numbered item after them (1 to 15) is a **guideline**: a default the owner chose and
the specification of what was approved, to be followed unless the owner says otherwise in this session. Where those items say "never" or
"only", read "by default". When the owner decides to go beyond a guideline, do it, say so in one line, and add a dated entry to
`docs/DECISIONS.md`; no need to ask again each time. Rationale: `docs/DECISIONS.md`, 2026-12-09.

**Hard rules (absolute):**

- **H1. Never read the running game's memory, and never open, scan or inject into the game process.** Files on disk are fine.
- **H2. Never install a keyboard hook** (`SetWindowsHookEx`, raw input). Reading the state of a few configured keys (`RegisterHotKey`, key-state polling) is fine.
- **H3. Never kill or force-stop Star Citizen, its launcher or its anti-cheat.** Only stop mobiCockpit processes you started, by port.
- **H4. The release rule (rule 16, section 3b) is followed every time.** Run `tools/release_check.py` at the end of every task and after every commit. When it says RELEASE DUE, do the whole release (rebuild, owner test, then bump, changelog, docs, tests, commit, tag, push, verify CI) and start no new feature first. Once the owner has confirmed the build works, the push and tag are pre-authorised: do not ask again.

**Guidelines (defaults; the owner can change any of them):**

1. **Default: read-only.** The client calls only `TelemetryStream`. Prefer not to add code for
   keystrokes or input injection (`SendInput`, key events, macros); the owner decides if and when (memory reads and process injection stay hard, H1). The owner approved one future
   feature on 2026-12-03 (`docs/DECISIONS.md`): **Keybind buttons through the game's OWN official mechanism.** The owner reports that CIG
   plans, in the next big Star Citizen release, to let dashboards built on the telemetry trigger actions (today the schema has
   `ListTriggerableActions` / `TriggerGameAction`, which this project does not call). Until that is officially supported on LIVE, the
   rule is absolute: never call them. When it is (check CIG's patch notes and the LIVE schema, and confirm with the owner), the feature
   may call exactly those official calls, under this specification, all required: opt-in and off by default; one deliberate tap, one
   action (no macros, sequences, timing, repeat or automation); the buttons live in the dashboard page only (never in the HUD or any
   click-through window); every press is logged; only actions the game itself lists as triggerable; nothing that is not an official
   game call (no `SendInput`, no simulated keys, no memory access); the README states what it does. Simulating key presses is NOT
   approved, and is only reconsidered if the owner asks for it again in writing. (A reviewed third-party dashboard presses keys and
   edits keybind files; we do not.)
2. **Never open or scan the running game process (hard, H1).** Guideline: the only game files we read, read-only and in
   chunks: `StarCitizen.exe` (schema, `cockpit/schema.py`), `build_manifest.id` (version), and
   `Game.log` / `logbackups` (shared access, never written, never uploaded or pasted: it holds the
   player handle and item ids). Read-only listing BUILT 2026-12-09 (`cockpit/keybinds.py`, `keydefaults.py`, `p4k.py`, `cryxml.py`, Keybinds tab; the defaults are read from `Data.p4k` on disk, never the process); the rest planned, not built (owner, 2026-12-03): the player's keybind file
   (`USER\Client\0\Profiles\default\actionmaps.xml`), to list keybinds, to warn when a key chosen in the dashboard is already used, and,
   as the ONE game file this project may ever write, to save a keybind the player sets in the dashboard. Writing it needs all of: opt-in
   and off by default; only the one binding the player just chose, never any other line; refused while Star Citizen is running (detected
   without opening or scanning the process, for example the file's own lock or the process name list); a conflict check first, with a
   popup naming what already uses the key, and the player's explicit OK to overwrite; a timestamped backup next to it before every
   write plus a one-click restore; the XML validated before and after; an atomic write; every change logged; the file never uploaded or
   pasted. No other game file is ever written, except the StarStrings localisation files under rule 13. See `docs/DECISIONS.md`.
3. **Never force-kill Star Citizen or its launcher/anti-cheat (hard, H3).** Guideline: only stop mobiCockpit processes
   *you* started, by **port** (8751 for tests). Never kill by command-line pattern (it once hit the
   wrong process). The owner's instance on port **8750** is theirs: do not stop it, and do not rebuild
   `dist\` while it runs (see Gotchas).
4. **Never leave a test instance running** next to the game. Stop it when done.
5. **LAN access is opt-in.** `--lan` or the tray's "Tablet access" binds all interfaces with **no
   login**; default is `127.0.0.1` only. LAN mode refuses public-internet clients and any `Host` that is not
   this PC. The web page cannot change `lan`; `game_dir` (`POST /api/setup`) and `/api/show` only answer
   loopback clients. Never turn LAN on by default.
6. **Don't invent game logic.** Show what the API/log says. Anything inferred (manufacturer colours,
   `[BP]`, what the COOL light means) is labelled as a guess. Unknowns: `docs/TELEMETRY.md`,
   `docs/GAMELOG.md`.
7. **Privacy.** `Game.log`, `logs/telemetry.log` and `logs/missions.log` contain the player handle,
   aUEC balance, ship names, item ids. Don't paste or upload them. Test fixtures must be scrubbed
   and **shown to the owner before they are committed**. Screen grabs taken to verify the UI can show the owner's live game
   (it has happened): look at them, then delete them; never send or keep them.
8. **Suggestion: push, tag or publish a release only with the owner's OK, except the releases rule 16 / H4 orders (the owner pre-authorised those once their test passed)** (the repo is public and a tag publishes through CI, so ask when unsure). **Commit when the owner asks** (they say "Commit"); until then finish the
   work, verify, and ask. The repo is **public**: nothing private may ever be committed (rule 7).
9. **Third-party code and designs are not copied.** Another Star Citizen dashboard (the owner has a local copy; it is
   not named in this public repo) was studied for layout *principles* and feature ideas only; its license forbids presenting
   its code or design as one's own, and its files must not be shared. Never run it, never load its pages, never name or quote it
   in tracked files. See `docs/DECISIONS.md`.
10. **Handover protocol (below) is part of "done".** A change is not finished until the docs are.
11. **The HUD and its hotkey stay passive (the keyboard-hook ban is hard, H2; the rest is a guideline).** The HUD is a separate, always-on-top, never-activating window that draws our own
    state. Never hook the game's renderer, never use a keyboard hook (`SetWindowsHookEx`/raw input) or `SendInput`, never read
    more keys than the one configured combination (`RegisterHotKey`, or the key state of just that combination). Tests post
    `WM_HOTKEY` to our own window instead of pressing keys. See `docs/HUD.md` section 2.
12. **Game controllers may be read, read-only (owner, 2026-12-03).** mobiCockpit may read the position of the player's OWN game controllers
    (axis values through the Windows joystick interface, `winmm` `joyGetPosEx`, and the device list with names from the registry) to
    show a throttle bar, as the owner's standalone mobiThrottle does. It never sends anything to a controller, never remaps or
    changes a device, never reads buttons for any purpose other than what the player configured, and never touches the game. No
    keyboard hook (rule 11). The feature is off by default. Plan and gates: `docs/THROTTLE_PLAN.md`.
13. **StarStrings localisation updater: one narrow game-file write and one network use (owner, 2026-12-03).** mobiCockpit may, automatically
    (ON BY DEFAULT, owner 2026-12-03: a check a little after the app starts and every 6 hours; one tick in Settings turns it off for good) or when
    the player presses Update, and never while StarCitizen.exe is running (a read-only
    look at the process list; the process is never touched): (a) write `.ini` files under `Data\Localization\` of the LIVE/PTU folder (in practice
    `english\global.ini`), keeping a one-time backup of the file that was there next to it, and (b) append the single line `g_language = english`
    to `user.cfg` if no `g_language` line exists (never rewrite or remove anything in it; the player can turn this off). The only network use:
    HTTPS to `api.github.com` and GitHub's release-asset hosts for the one repository MrKraken's StarStrings project on GitHub, generic User-Agent, nothing about
    the player; the zip is size-capped, checked against GitHub's published SHA-256 and every path in it validated before a byte is written
    (only `.ini` under Data/Localization/; no `..`, no absolute paths). The README, START-HERE and Settings say plainly that it is on by default. No other game file is ever written (rule 2 still holds
    for everything else) and nothing else goes on the network. Code: `cockpit/starstrings.py`; plan: `docs/STARSTRINGS_PLAN.md`.

14. **In-app updater: one narrow network use and one narrow write (owner, 2026-12-06).** mobiCockpit may check for a newer release of itself and, only
    when the player clicks the update banner, download and install it. Network: HTTPS only, to GitHub's API and release-download hosts, for this one repository
    (h2mCoreAi/mobiCockpit); nothing about the player or the PC is sent and no identifier is stored (what the Velopack client itself sends is checked and stated in the
    README). The check runs 5 s after start, about every hour and when the window comes back into view (at most every 10 minutes), ON BY DEFAULT, one tick in Settings turns it off for good; a check only reads the release
    list. Install: nothing installs without the player's click, only a loopback client can press it (never a tablet or LAN page), the packages are checked against
    the SHA-256 in the release feed and a package that fails is discarded while the working version keeps running. Write: only the app's own install folder, through the
    Velopack updater (`Update.exe` in that folder) and its temporary download files; no game file, no settings file and nothing outside the install folder.
    Star Citizen processes are never touched (rule 3). A source run or a plain-zip copy never updates itself (it only shows that a newer version exists, with a link).
    The README, START-HERE and Settings say plainly that the app checks GitHub. Code: `cockpit/updater.py`; plan and phase results: `docs/UPDATER_PLAN.md`.

15. **Launch Game button: start the official RSI Launcher, nothing else (owner, 2026-12-06).** The dashboard may start `RSI Launcher.exe` (CIG's own launcher: login, patching and
    anti-cheat stay its business) exactly as a double click would, from a header button that is shown only while Star Citizen is not running. Required: opt-in by the player's click
    (never automatic, never on start-up); only a loopback client can press it (never a tablet or LAN page); the process list is only read, never opened (the same read-only look as rule 13);
    never start `StarCitizen.exe` directly, pass no arguments, no keys and no input (rules 1 and 11 stay absolute); a second click right after the first starts nothing more; nothing is written
    to disk and nothing goes on the network. Code: `cockpit/launcher.py`; endpoint `/api/launch`.

## 3. Handover protocol (do this after EVERY commit)

Docs are part of the product. A fresh agent must be able to rely on them without reading git history.

Before you commit (the commit may not be made until these are true):
1. **`docs/PROGRESS.md`**: update "Current status" (date, HEAD, tests), add/adjust the entry for what
   changed, and **rewrite "Next action"** (what the next session should do first, self-contained). A
   stale Next action is the most common way a handover goes wrong. Describe what was **verified, how, and what was not verified**. Remove "uncommitted"
   wording once committed; move finished items out of "Open work".
2. **`AGENTS.md` (this file)**: if you added/removed/renamed a source, test or tool file, changed a
   command, a rule, a data location, a port, the UI structure or a gotcha, change the matching section
   here, and bump "Last full review" above. New files must appear in the architecture table (a test
   checks this).
3. **`docs/DECISIONS.md`**: append a dated entry for any choice a future agent might undo
   (what, why, what was rejected). Append-only.
4. **`docs/GAMELOG.md` / `docs/TELEMETRY.md`**: update when you learn a new log tag, a field meaning,
   or resolve one of their open questions.
5. **`README.md`**: update only user-visible behaviour, options or limits.
6. Commit docs together with the code (same commit). AI agents: use the attribution line your harness gives you.

Enforcement: `.githooks/pre-commit` blocks a commit that changes `cockpit/`, `tools/`, `tests/` or
packaging files without `docs/PROGRESS.md` staged, and blocks one that **adds** a source/test/tool file
without `AGENTS.md` staged. One-time setup per clone: `git config core.hooksPath .githooks`.
Emergency bypass for a genuinely doc-free commit: `SKIP_DOCS_CHECK=1 git commit ...` (say so in the
commit message). `tests/test_docs.py` fails if a file is missing from the table below or a path named in
this file does not exist.

## 3b. Release rule 16 (hard rule H4; owner, 2026-12-09): when a release is due, it happens

**When it is due** (`tools/release_check.py` prints RELEASE DUE and exits 10). Anything a player would notice goes into `[Unreleased]` in `CHANGELOG.md` as one bullet when the change is made (docs, rules, tests and tooling do not). It is due when that section is not empty and any one of these holds:
1. **Fix:** an entry is a fix (under `### Fixed`, or starting `**Fix`). Fixes ship promptly.
2. **Features:** two or more entries have piled up.
3. **Age:** the newest tag is 7 or more days old.
The number: any non-fix entry means a minor bump (0.4.0 to 0.5.0), only fixes means a patch bump (0.4.0 to 0.4.1). A game patch that breaks the dashboard is a fix release at once.

**What the agent must do:**
- Run `.venv\Scripts\python tools\release_check.py` at the end of every task and after every commit, and keep `[Unreleased]` current while working.
- Due: say so in one line, start no new feature, and make the release candidate: tests pass, rebuild `dist\` (the owner quits their copy first), launch it for the owner.
- **The owner's test is the only gate.** Once they say it works (or "release"), do everything below without asking again: the push and the tag are pre-authorised for this. If they find a problem, fix it and test again; the release stays due.
- The full release, in order: bump `__version__`, date the `[Unreleased]` section as the new version in `CHANGELOG.md` (with its link line), the zip name in `README.md`, the version in `CLAUDE.md` and the Published row of section 4 here, `docs/PROGRESS.md` (status, the release entry, a rewritten Next action), `docs/DECISIONS.md` if a choice was made; all test files pass; commit; `git tag -a vX.Y.Z`; `git push origin main vX.Y.Z`; run `.venv\Scripts\python tools\verify_release.py vX.Y.Z` (the delivery check: waits for CI, then confirms the release is published, not a draft, has Setup.exe, the full package, the feed releases.win.json and the zip, and that the feed lists the new version as a full package, which is what every installed copy reads); report DELIVERED or the failure and fix it; one-line summary to the owner.
- **Delivery is automatic and must be proven.** Pushing the tag makes CI build, scan and publish the release and its update feed; installed copies check the feed 5 s after start, hourly and when their window returns, and show the update banner (the player clicks Update). A release is not finished until `verify_release.py` prints DELIVERED. If CI fails or the feed is wrong, tell the owner at once, fix the cause and re-run; never leave a tag without a published release unreported. Copies from the plain zip never update themselves (they only show a notice), and neither do copies with the update check switched off.
- Never release while tests fail or the owner's test has not passed. Never skip a due release because the owner did not mention it.

**The mechanics (the CI tag build does the rest; steps 2 and 4 are the local checks):**

1. Bump `__version__` in `cockpit/__init__.py`; add a dated section (and its link line) to `CHANGELOG.md`; update the
   zip name in `README.md` ("Download").
2. All fifteen test files pass; run `tools\build.ps1` (owner's exe closed); smoke-run the build against a scratch `%APPDATA%`.
3. Commit (docs per the Handover protocol), then `git tag -a vX.Y.Z -m "..."` and `git push origin main vX.Y.Z`.
4. Zip `dist\mobiCockpit` as `mobiCockpit-X.Y.Z-win64.zip` and `gh release create vX.Y.Z <zip> --notes-file ...`
   (notes = the CHANGELOG section). The package must contain no CIG data (the build check enforces it).
5. Rewrite the Next action in `docs/PROGRESS.md`.

## 4. Current state (summary; details in `docs/PROGRESS.md`)

Everything in `docs/BUILD_PLAN.md` (M0-M8) is built and committed, and later work is listed below. Working on the owner's live game.

| Area | State |
|---|---|
| Telemetry decode, schema labels | Done. 176 fields on 4.10.201.48085. Labels are per-user, generated from the player's own exe |
| Game.log: missions, loadout, zone, session | Done (M1-M5); formats in `docs/GAMELOG.md` |
| Cockpit view (default, tabbed) | Done: tabs Flight / On foot / Missions / Activity / Keybinds / Debug (the Activity log has its own tab; the others no longer carry a log card), left rail, tile grids, contracts rail, status strip, alerts, auto-switch, cockpit lock, deep links. Verified on the live game at 1920x1080, 1024x768, 820x1180, 390x844 |
| Launch game | Done: header button, app window only, shown only while Star Citizen is not running; starts the RSI Launcher (rule 15, `cockpit/launcher.py`). Not yet tried against the real launcher on the owner's PC |
| Native window + tray | Done (pywebview/WebView2 + pystray). Falls back to the default browser if WebView2 is missing |
| Tablet / LAN | Done, opt-in (tray toggle). Tray shows the router-facing address only. Hardened in the code review (Host check, setup endpoint loopback-only) |
| Packaging | `tools\build.ps1` -> `dist\mobiCockpit` (51 MB, no CIG data), `START-HERE.txt` inside, logs in `%APPDATA%`. First-run schema extraction + game-folder banner |
| Settings | Server-side `settings.json`, one-time import of what older versions kept in localStorage; header Settings dialog: game folder, "This window" (opacity, Pin), HUD (layers, drawer, hotkey, behaviour incl. "hide unless the game is in front" and "...but keep showing while the game is running"), pop-outs, sound, tablet address, version, branding line |
| Splash, wordmark | Done: mobiOverlay/mobiThrottle style, "mobiCockpit by TheRealKestryl" |
| Single instance, robustness | Done (code review 2026-12-01): one copy per port, second launch shows the first, reader threads survive bad input |
| Published | Public repo https://github.com/h2mCoreAi/mobiCockpit, MIT, tag `v0.5.0` (2026-12-13: HUD keeps showing while the game runs, location window removed; v0.4.0 2026-12-09: Keybinds tab with the game's defaults, CONTRIBUTING.md; pushed on the owner's word, CI builds and publishes it), release `v0.3.7` (resizable cards and pilot card, drawer caption fix), release `v0.3.6` (manufacturer colours on the HUD, smooth drawer), release `v0.3.5` (updater refuses while the game runs), release `v0.3.4` (one-line HUD only, Location and Clock windows), release `v0.3.3` (2026-12-06: Launch game, Classic removed, Debug split), release `v0.3.2` (2026-12-06, first built by the CI tag workflow; `v0.3.1`, `v0.3.0` was the first with the installer `mobiCockpit-win-Setup.exe` and the update feed) with `mobiCockpit-0.3.2-win64.zip` (`v0.3.0`, `v0.2.2`, `v0.2.1`, `v0.2.0`, `v0.1.1` 2026-12-03, `v0.1.0` 2026-12-02) |
| M8a pop-out windows | Done (`8dc8116`): Flight / On foot / Missions in their own windows from a tab right-click, the tray or Settings; geometry per window, reopened at start |
| Window look | Done (`43159dd`): per-window opacity and Pin, dark header-coloured title bar, "mC" app icon (window, taskbar, tray, exe) |
| M8b game overlay (the HUD) | Done (`43159dd`): own-drawn see-through HUD, auto flight/foot, contracts drawer at a screen edge, four independently faded layers, click-through, calm fade, edit/lock; opt-in; see `docs/HUD.md` |
| HUD drawer hotkey | Done (`d3d6d1b`): recorded in Settings; Compatibility method (default, works over the game; plain F-keys allowed) or Standard `RegisterHotKey`; press diagnostics; Restart as administrator |
| Build safety | Done (`d3d6d1b`): `build.ps1` compiles first, `--clean`, fails on unimportable cockpit modules, removes the intermediate exe |
| Throttle bar | Done (`v0.2.0`, accepted by the owner on the live game): reads the player's own controller read-only (rule 12), shown in the HUD with optional chirps; off by default; `docs/THROTTLE_PLAN.md` |
| StarStrings updater | Done (`v0.2.1`): rule 13; automatic by default, one tick in Settings turns it off; `cockpit/starstrings.py`. Owner's check of a real update into the game folders still open |
| In-app updater | Phases 0 to 7 done (rule 14, `docs/UPDATER_PLAN.md`): the banner and Settings section are in, Velopack packaging and `tools\release.ps1`, `cockpit/updater.py`, `/api/update`, auto-check 5 s after start, every hour and on the window coming back into view (on by default). Phase 5 (scratch end-to-end) passed. `v0.3.0` is the first Velopack release; `v0.3.1` (phase 7) is the first real in-app update, owner confirmed it works; failed-apply case tested (old version relaunches). Scratch installs share the app id with the real one: use a different `--packId` or restore shortcuts and the Add/Remove entry. The update check sends no ID (wire-checked: only the GitHub releases request); the installer is packed `--runtime win-x64`. SignPath application preparation: `docs/SIGNPATH_PLAN.md`. Open items and the planned VirusTotal GitHub Actions workflow (needs a repo secret from the owner): `docs/UPDATER_PLAN.md`, "Open items after phase 7" |
| Shard history | Done: finished server connections kept in `shards.json`, last-drop verdict on the Missions tab server card (`cockpit/shards.py`) |
| Open | Tray menu position on the owner's PC (logged to `tray.log`), see `docs/PROGRESS.md` Next action |

Verified vs not: see `docs/PROGRESS.md` "Not verified". Biggest open items: the tray menu position, real tablet touch,
real alerts (missile/critical vital) in the dashboard and the HUD, and a smoke test of the release zip on a clean PC.

## 5. Roadmap (priority order; owner picks)

1. **Release prep for other players:** logs in `%APPDATA%\mobiCockpit\logs`, version, `START-HERE.txt`, Settings
   dialog, zip, the GitHub releases (`v0.1.0`, `v0.1.1`, `v0.2.0`, `v0.2.1`, `v0.2.2`) and README screenshots are done. Remaining: clean-PC smoke test of the zip.
   Code signing: decided 2026-12-06 to stay unsigned (no paid certificate); SignPath Foundation's free signing for open source is a possible later step (`docs/DECISIONS.md`).
2. **Pop-out windows (M8a):** done. Possible follow-ups: per-window on-top (today one setting for all pop-outs),
   a Debug pop-out, a smaller layout tuned for narrow pop-outs.
3. **Game-screen overlay (M8b): the HUD is built (see `docs/HUD.md`); the CIG policy check is recorded in `docs/DECISIONS.md`.**
   Follow-ups: more widgets (power, weapons, loadout), per-widget toggles, colour-blind palettes, more hotkeys.
4. **Planned, owner-approved 2026-12-03 (none built; the owner picks the order):** Keybind buttons (only through the game's official
   action calls once CIG supports them, see rule 1; waiting on the next big release); conflict alerts for the keybind list (the read-only list itself is done in v0.4.0; choosing a key for a dashboard button would pop up what already uses it); an MFD tab; a Ground tab; a Hangar page (ships the player
   has piloted are added to a hangar list from the log, with remove); more overlay alerts (reminders and other alerts we can raise
   locally; invites and requests would need a server we do not run, see the Looking for Group decision).
5. Verification debt and ideas: `docs/PROGRESS.md`.

## 6. Architecture

One data path; new sources feed `State`; the browser only renders `/events`/`/api/state`:

```
game gRPC :50051 (or 2942) --client.py--> wire.py (schema-less decode) --> State --+--> web.py (SSE /events, /api/state) --> index.html
Game.log --gamelog.py (LogTail -> parse_line -> GameTracker) ----------+--> logger.py --> logs/telemetry.log
StarCitizen.exe (disk, read-only) --schema.py--> labels.json (user data) -> shared dicts used by client/logger/web
```

### Source files (every file must be listed here; `tests/test_docs.py` checks)

| File | Job |
|---|---|
| `cockpit/wire.py` | Protobuf wire-format decoder to a flat `{"path": value}` map (path = dotted field numbers, `[n]` for repeated). Schema types make floats decode correctly; FLT_MAX/NaN become `None`. Also an encoder for the mock/tests |
| `cockpit/client.py` | The only gRPC code. Reconnects forever; empty request to `TelemetryStream`. Takes the shared `types` dict. Catches every exception (a bad frame is skipped, anything else retries in 2 s) so the thread never dies |
| `cockpit/state.py` | Thread-safe latest frame, fps, status, deque of game **events** (field 5 is transient), `game` (Game.log tracker output) and `setup` (schema status). `set_*` bump `seq` |
| `cockpit/web.py` | Stdlib `ThreadingHTTPServer`: `/` (query strings allowed), `/labels.json`, `/fonts/Orbitron-Bold.ttf`, `/api/state`, `/events` (SSE; one JSON encoding per state change shared by all clients), `GET/POST /api/settings`, `GET /api/app` (what this device may do: `local`, `popout`, `window`, `lan`, `lan_urls`), `GET/POST /api/window` (opacity and always-on-top of one window: `main` or a pop-out tab), `GET/POST /api/hud` (HUD settings; `drawer_open` opens the drawer), `GET/POST /api/starstrings` (updater status, Update now and the on/off setting; rule 13), `GET/POST /api/launch` (rule 15: running / available, and `{"action": "launch"}`; loopback only), `GET/POST /api/update` (the app's own updater, rule 14: status, `action` check / install / skip, `auto`; loopback only), `POST /api/setup`, `POST /api/show` and `POST /api/popout` (all of these write/act endpoints **loopback clients only**). Refuses public-internet clients in LAN mode, refuses a `Host` that is not this PC (`allowed_host`, stops DNS rebinding), same-origin check on POSTs. On Windows the port is bound with `SO_EXCLUSIVEADDRUSE` (never shared) |
| `cockpit/logger.py` | Timestamped change log with dead-bands, 5 MB rotation (one `.1` backup) |
| `cockpit/gamelog.py` | `LogTail` (open-read-close polling, 4 MB per poll so a big log is replayed in pieces), `parse_line`, `GameTracker` (missions, `location` (system, body, place from two tags, see `docs/GAMELOG.md` "Location"), loadout, zone, session summary, per-connection records for the shard history (`conn`, `closed`, `drain_closed`, `finish`, `last_ship` from the `ClearDriver` line), and `server`: build, shard, region, address, connection time, disconnects with average client fps; see `docs/GAMELOG.md` "Server and connection"), `run()` thread (follows `Setup.game_dir`, survives any bad line: `PARSER ERROR` lines go to `unknown_events.log`); writes `logs/missions.log` and `logs/unknown_events.log`. Format notes: `docs/GAMELOG.md` |
| `cockpit/shards.py` | Shard history: `ShardHistory` (finished server connections in `shards.json` next to `settings.json`: shard id, join/leave times, cause and reason, kind normal/dropped/lost, last ship piloted, last area; no server address; 300 kept; damaged file kept as `.bad`), `view()` (recent connections, the last drop, `match` same/different against the server you are on now, only for a drop in the last 24 h: `DROP_WINDOW`; a `menu` flag marks a connection that went back to the menu with no disconnect line) and `backfill()` (reads `logbackups` once, read-only, parsing only the lines it needs; each file remembered by name and size). Why: after a drop your ship is on the server you were on |
| `cockpit/starstrings.py` | The StarStrings updater (rule 13): fetch the release metadata from GitHub, download and check the zip (size cap, SHA-256), validate every path, write only Data/Localization `.ini` files with a one-time backup, append the `g_language` line to `user.cfg`; `Updater` runs it on a background thread and keeps the status for `/api/starstrings`. Network, clock and process list are injectable. |
| `cockpit/keybinds.py` | The Keybinds tab's data (rule 2, read-only): `actionmaps_path` (`<game folder>/user/client/0/Profiles/default/actionmaps.xml`), `parse` (the player's changes; each action's name made readable with `pretty`, each bind with `pretty_token`/`pretty_input`, a bind with no input is a cleared bind and its device kind is kept in `touched`; device product names from the `<options>` lines, without the GUID), `merge` (every default action with the player's changes applied: a kind the player touched replaces that kind's default, the others keep the default; rows carry `binds` with `source` default or yours, `unbound`, `changed`, `activation`), `Keybinds` (`snapshot()`, the player's file cached by size and time, 8 MB cap, a damaged file gives an `error` and never raises, only ever opened for reading). `web.make_server` offers it as `GET /api/keybinds` whenever there is a setup (window and browser mode; GET only, any allowed client may read, nothing can be written) |
| `cockpit/keydefaults.py` | The game's default keybinds (rule 2, files only): `build` finds Data/Libs/Config/defaultProfile.xml in `Data.p4k`, decodes it, and takes the display names (`@ui_` keys) from the on-disk Data/Localization/english/global.ini (StarStrings may have improved it) or, failing that, the copy in the archive; `Defaults` builds it on a background thread (about 4 s) the first time the Keybinds tab asks, caches it as keybind_defaults.json in the app's data folder keyed by `Data.p4k`'s size and time, and rebuilds after a patch. States missing / building / ready / error, never blocks. Nothing is written to the game folder |
| `cockpit/p4k.py` | A tiny read-only reader for `Data.p4k` (a ZIP64 archive, zstd entries): `find_entries` walks the 450 MB central directory in 4 MB chunks (never held whole; about 3.5 s) and stops when every wanted name is found, `read_entry` unpacks one entry (stored, deflate, or zstd through Python 3.14's `compression.zstd`), refusing encrypted, unknown-method or over-64 MB entries. Not a general extractor |
| `cockpit/cryxml.py` | Decoder for CryXmlB, the game's binary XML (header, node table, child table, attribute table, string table; node size worked out from the offsets); plain XML is accepted too. Returns an ElementTree element |
| `cockpit/launcher.py` | Launch Game (rule 15): `find_launcher` (RSI Launcher.exe next to the game folder, then Program Files), `Launcher` (`snapshot()` = running / available / launching, with the process-list answer cached for 5 s; `launch()` refuses while the game runs, when the launcher is missing or within 20 s of a click, otherwise `os.startfile` of the launcher). Process check, file test, opener and clock are injectable. `app.py` wires it as the `launch` hook (`/api/launch`, loopback only) |
| `cockpit/updater.py` | The in-app updater (rule 14, `docs/UPDATER_PLAN.md` phase 3): `Updater` checks GitHub for a newer release through Velopack's `UpdateManager` (`real_manager`), `install()` downloads (checked against the feed's SHA-256) and hands over to `Update.exe`, then quits the app (`wait_exit_then_apply_updates`); status states idle/checking/available/current/notice/not_installed/downloading/applying/error with error codes `check_failed`, `download_failed`, `verify_failed`, `apply_failed`; one log line per stage in `updater.log` next to `window.json`; a plain-zip or source copy (no installer) only reports a newer version (`latest_release`, `notice` state). `clean_store` keeps the `auto` tick (default on) and a skipped version. Velopack, the lookup and the clock are injectable. The page banner is phase 4. Test hook: env var `MOBICOCKPIT_TEST_UPDATE_FEED` points the manager at a local (loopback) HTTP feed, any other value is ignored; the relaunch passes the app's own arguments |
| `cockpit/chirp.py` | The throttle bar's sounds: sine chirps made in memory and played through winmm `PlaySoundW` (shared audio, works over a game), one short thread per play, `plan()` decides what an engine tick should sound like (home tick with cooldown and count, detent tick, low tone when the controller is lost; silent unless the feature is on). |
| `cockpit/joy.py` | Game-controller reading (rule 12, read-only) and the throttle logic ported from the owner's mobiThrottle: `Winmm` (device list with real names from the registry, per-axis ranges, `joyGetPosEx` reads, no handle kept), `normalise`, `shape` (reverse, deadzone), `pick_axis`/`Detector` (auto-detect), `AxisStats`, `detent_crossed`, `device_key`/`find_device` (a device is saved by vid:pid and nth, never by winmm id). Phases 1 and 2 of `docs/THROTTLE_PLAN.md`: also `DEFAULTS`/`clean_config`/`merge_config` (the `throttle` settings live inside the HUD settings in `window.json`; off by default), `Engine` (one axis: finds the saved device, reads, shapes, handles unplug and a 5 s rescan, detents, detect; no thread, no clock) and `Service` (the poll thread: idle while off, 30 Hz while on, publishes at most 10 times a second via `State.set_throttle`). `app.py` starts it; the HUD's throttle bar (`hudwin.py`) shows the value, with the chirps from `chirp.py` |
| `cockpit/schema.py` | Schema extraction from `StarCitizen.exe` (read-only) and the first-run `Setup` manager: per-user `labels.json` + `labels.meta.json` fingerprint in `%APPDATA%\mobiCockpit`, refreshed when the game build changes |
| `cockpit/settings.py` | `settings.json` store (pins, labels, sound, ui; `lan`/`game_dir` app-only), atomic writes, key whitelist, 1 MB cap; a damaged file is kept as `settings.json.bad` |
| `cockpit/runner.py` | Shared startup for browser mode and window mode: `start()` (binds the port first, raises `OSError` if it cannot; only then is the port probed for a twin, because Windows needs 0.6 s to refuse a connection to a free port), `relaunch_command()` / `wait_until_port_free()` (elevated restart), `finish()` (stops threads, lets the log write "session end"), `running_instance()` / `ask_to_show()` (a second launch finds the first and asks it to show), `clean_window()` / `clean_popouts()` / `on_screen_xy()` (saved geometry made safe, including the scaled -32000 a minimised window reports), `POP_TABS`, `default_log_dir()`, `lan_urls()` (router-facing address) |
| `cockpit/app.py` | Native window host: splash, single-instance check (second launch shows the first and exits), port-in-use message, WebView2 check, window (geometry via `clean_window`, saved 0.5 s after the last move, not while maximised, minimised or closing), pop-out windows (`pop_open`/`pop_close`, one geometry per tab in `window.json` incl. `opacity` and `top`, reopened at start), `window_hook` (the `/api/window` backend), `fx()` (title-bar style + opacity + click-through applied on `shown`/`loaded`), `Tray` (pystray icon whose message thread is made per-monitor DPI aware, and whose menu is opened at `winfx.menu_anchor`; every open is logged to `tray.log` next to `window.json` with the cursor numbers and the menu window's real rectangle), `hud_hook` (`drawer_open`, `hotkey_pause`, `restart_admin` keys too), `restart_elevated()` (ShellExecute `runas` with `--after-restart`, then quit; tray item "Restart as administrator" while not elevated) and the HUD tray submenu (Show, Edit position, Click-through, Contracts drawer, Hide unless Star Citizen is in front), tray menu (Show/hide, Always on top, Open in browser, Tablet access, Pop out submenu with "Pop-outs always on top" and "Click-through", HUD, Quit), browser fallback, `--selftest` (reports close/hide/show, LAN toggle, pop-outs, window effects, the HUD and its hotkey, and `tray_dpi_aware`) |
| `cockpit/__main__.py` | `python -m cockpit`: browser-only mode; exits with a message if a copy already serves the port or the port is taken |
| `cockpit/__init__.py` | Holds `__version__` (shown in the page header, window title, tray tooltip; `version` key in `/api/state` and `/events`) and the branding constants `AUTHOR` ("TheRealKestryl") and `BRAND` ("mobiCockpit by TheRealKestryl") |
| `cockpit/mock.py` | Fake gRPC server for UI work without the game (`--mock`). Game-shaped frames (real field numbers, zero values omitted) and scenes via `--mock-scene`: `demo` (on foot 20 s, flying 40 s), `foot`, `flight`, `alerts` (missile/hit warnings and critical O2 seated, then no air on EVA) |
| `cockpit/splash.py` | Startup splash, same look as mobiOverlay/mobiThrottle (320x150, two-tone Orbitron "mobiCockpit", "by TheRealKestryl", status line). Pillow-drawn, shown in a layered Win32 window via ctypes (no Qt), DPI-aware; shown first in `app.py`, closed when the page loads |
| `cockpit/winfx.py` | Windows window effects via ctypes, all quiet no-ops when unsupported: `style_titlebar` (dark title bar in the header's colours; caption/text/border colours on Windows 11), `set_opacity` (0.3 to 1.0, layered window), `set_click_through`, `per_monitor_aware()` (per-thread DPI mode), `hwnd_of(pywebview window)` |
| `cockpit/brand.py` | The app icon ("m" white + "C" blue on the splash background): `icon_image(size)` for the tray, `write_ico()` for the window, taskbar and exe (`build.ps1` calls it, `--icon`) |
| `cockpit/hud.py` | The HUD without Win32, so it is testable: the one-line HUD strip (the only HUD format; the expanded panel was removed 2026-12-06; `render_main` = `render_small`, `small_cells`, `small_chips`) a clock window to its left (`clock`, `clock24` settings; `render_clock`, `clock_text`) manufacturer colours (`MFR_COLORS`, `accent_for`, same hues as the dashboard's `MFR`), (the location window was removed 2026-12-09: it only worked in major cities; `CLK_GAP` is the gap beside the strip), settings (`clean_config`, `merge_config`; layers Backdrop/Outline/Labels/Values, idle fade, scale, drawer, monitor, lock), context (`context`: flight or foot), `alerts`, `contracts`, and the Pillow renderers `render_main` / `render_drawer` (four layers each with its own opacity plus an alert layer that is never faded). `parse_hotkey(text, bare=False)` (the drawer hotkey: the standard method needs a modifier except F13-F24; `bare=True`, used by the compatibility method, also allows plain F-keys, Insert/Delete/Home/End/Page and numpad digits, never letters, digits, arrows or Space; Ctrl+Alt+Delete refused), `system_ok`, `hotkey_mode` (`poll` default, or `system`). Design and research: `docs/HUD.md` |
| `cockpit/hudwin.py` | The HUD's Win32 side: `Overlay` (layered, topmost, no-activate window with per-pixel alpha, click-through, drag), `Hud` (one 15 fps thread, three windows: main panel, contracts drawer and the throttle bar; calm-fade, drawer animation and auto-close, monitor placement), `monitors()`, the drawer hotkey (`Overlay.register_hotkey` = plain `RegisterHotKey`, no keyboard hook; `Hud._sync_hotkey` registers it only while the HUD is showing and not while the page records one; a taken combination shows as `hotkey_error`), `HotkeyPoller` (compatibility method: watches the key state of just that combination at 60 Hz, nothing registered), `is_admin()`, press diagnostics (`hotkey_presses`, `hotkey_last` with the front window's title) |
| `cockpit/assets/fonts/` | Orbitron-Bold.ttf (SIL OFL, from mobiThrottle) for the splash and the header wordmark; served at `/fonts/Orbitron-Bold.ttf`; bundled by `build.ps1` |
| `cockpit/static/index.html` | The whole UI: one file, vanilla JS/CSS, no build step, no CDN (see section 8). Flight and On foot cards are resizable (corner grip, snaps to the grid tracks, `dash-gsizes` in localStorage: `gridTracks`, `applySizes`, `startResize`; the Flight and On foot grids are a fine grid, 4/8/12 and 4/6/10 columns, rows of 79 px, default sizes are spans). The pilot/vehicle card's width is `dash-railw` (`railGrip`, 300 to 800 in 50 px steps, `--railwide`, `fit()` adds its excess over 300 to the design width). Settings is three tabs (General, HUD, Throttle; the last two only in the app) with the basics showing and the rest in collapsed groups, and explanations hidden behind a "? Help" button (class `help`; give every new explanatory text that class and every new setting a place in a group); it has a "Throttle bar" section and a 8-step guide dialog (`#thrdlg`) driven by `/api/hud` (`throttle`, `throttle_ask`, `throttle_save`, `throttle_goto`, `throttle_test`; status `thr_hotkeys`) |
| `cockpit/static/labels.json` | Dev-only generated schema map. Gitignored. Used only if no per-user copy exists |
| `mobicockpit_window.py` | PyInstaller entry point (imports `cockpit.app`) |
| `tools/build.ps1` | One-folder PyInstaller build to `dist\mobiCockpit` (`--clean`); refuses to overwrite a locked folder; fails if `cockpit/` does not compile, if PyInstaller could not import a cockpit module ("invalid module named cockpit..." in its warn file), if `cockpit.app` is not in the archive, if labels/logs/settings or a WebView2 runtime folder are wrong; deletes PyInstaller's intermediate `build\mobiCockpit\mobiCockpit.exe` (not a usable app). `-OutDir` for test builds |
| `tools/release.ps1` | Phase 1 of `docs/UPDATER_PLAN.md`: runs all test files, `build.ps1`, `vpk pack` (Velopack) and checks the result, writing `Setup.exe`, the full and delta packages, the update feed (a JSON file) and the plain zip to a `releases` folder (git-ignored). Nothing is published. Options: `-Vpk`, `-BuildDir`, `-OutDir`, `-PackVersion` (fake version for tests), `-SkipTests`, `-SkipBuild`; each stage names itself in its error |
| `tools/START-HERE.txt` | Player-facing text; `build.ps1` copies it into the package (and checks it is there) |
| `tools/make_version_file.py` | Writes the Windows version resource for `mobiCockpit.exe` (product name, version from `cockpit/__init__.py`, publisher `TheRealKestryl`); `build.ps1` passes it to PyInstaller as `--version-file` and `release.ps1` refuses an exe without it (`docs/SIGNPATH_PLAN.md` item 1) |
| `.github/workflows/build.yml` | Release build on GitHub Actions (SignPath plan item 2): on a `v*` tag or a manual run it installs the pinned requirements (`requirements-lock.txt`) and `vpk` 1.2.161, runs `tools/release.ps1` on `windows-latest`, uploads the files as an artifact, uploads `Setup.exe` and the zip to VirusTotal (secret `VT_API_KEY`) and waits for the verdict (`tools/vt_report.py`), and on a tag only publishes the release itself once build and scan succeed (owner's request, 2026-12-06; was a draft). Pushing the tag is still only on the owner's word (rule 8), so the tag is the publish decision. Actions are pinned by commit SHA. Manual run verified on GitHub (build, pack, VirusTotal: 0 malicious); the tag path (draft release) is untested |
| `tools/release_check.py` | Rule 16 / H4: reads `[Unreleased]` in `CHANGELOG.md`, the newest tag and its age, and prints whether a release is DUE (exit 10) with the next version number; the three triggers are a fix, two entries, or a 7 day old tag. Stdlib only, writes nothing; run at the end of every task |
| `tools/verify_release.py` | Rule 16 delivery check (needs `gh`): waits for the CI run of a tag, then checks the release is published (not a draft), carries Setup.exe, the full package, releases.win.json and the zip, and that the feed lists the new version as a full package whose file is attached (what installed apps read). Exit 0 DELIVERED, 1 NOT DELIVERED with the reasons |
| `tools/vt_report.py` | Polls VirusTotal for the verdict on the uploaded files (by SHA-256), prints engine counts, writes a Markdown table to the release notes and the job summary, warns on a detection, never fails the build (stdlib only; tested in `tests/test_updater.py`) |
| `tools/extract_schema.py` | Dev wrapper around `cockpit/schema.py`: writes `schema_dump.json` and `cockpit/static/labels.json` |
| `tools/watch.py` | Debug helper (change recorder). An untracked reflection probe may sit in the git-ignored `local/` folder; the game does not support reflection |
| `tests/test_wire_and_stream.py` | Decoder, mock stream and scenes, logger (late-arriving labels, unwritable folder), event timestamps, client survives errors, end-to-end |
| `tests/test_gamelog.py` | Tailer, parser, missions, loadout, zone, summary, server facts and shard history (connection records, lost connections, store, last-drop match, backfill; synthetic lines), shard decoding, many-finished-contracts logout, unclosed notification, chunked reads, reader following the game folder and surviving bad lines, location from the zone and inventory lines (fixtures in `tests/fixtures/`) |
| `tests/test_settings.py` | Settings store/API (incl. damaged file), origin, client and `Host` guards, exclusive port, second-launch detection and `/api/show`, window and pop-out geometry, `/api/app` and `/api/popout`, log dir and version, font route, LAN URL, query-string serving |
| `tests/test_schema.py` | Extraction from a synthetic exe, first run, patch refresh, setup endpoint |
| `tests/test_hud.py` | HUD settings clamping, server lines in the drawer, context and alert logic, layer independence (backdrop gone, values solid), alerts never faded, drawer geometry, window wrapper on a real hidden window, placement, `/api/hud` |
| `tests/test_winfx.py` | Opacity, click-through and title-bar calls on a real hidden Win32 window, clamping, icon file |
| `tests/test_joy.py` | Normalising, reverse and deadzone, detent crossing, throttle auto-detect (a sprung stick axis loses), axis statistics, device identity across plug orders, a fake device layer with unplug, settings clamping, the engine (off reads nothing, unplug and rescan, a missing device is not swapped, detents, detect), the poll service (rate limit, last change kept, clean stop) and a read-only smoke test of the real winmm layer |
| `tests/test_starstrings.py` | Path safety (traversal, absolute, non-ini), zip planning, install with backup, hash and size checks, redirects off GitHub refused, the `user.cfg` line, channel update, the background updater (refuses while the game runs, stops when it starts), the endpoint. No network, temp folders only. |
| `tests/test_keybinds.py` | CryXmlB decoding (a small encoder is in the test), the `Data.p4k` reader on a synthetic archive (never written, encrypted and oversized entries refused), action-map parsing, readable names, merging defaults with the player's changes (replace per kind, cleared, unknown actions), the defaults cache per build, found / missing / cached / damaged / oversized file, the GET-only endpoint. Temp folders only, ports 8784 and 8785 |
| `tests/test_release_check.py` | The release-due check: only `[Unreleased]` is read, each trigger, the minor and patch version numbers. No git |
| `tests/test_verify_release.py` | The delivery check's judgement: a complete release passes, missing files and a feed that hides the update (new version absent, delta only, unattached file) fail. No network, no gh |
| `tests/test_launcher.py` | Finding the launcher, one start per click window, refusal while the game runs or the launcher is missing, a failed start reported, the cached process check, the loopback-only strict endpoint (exactly `{"action": "launch"}`, cross-origin refused, 404 without the hook) |
| `tests/test_updater.py` | Version compare, saved options, every stage and error code with a fake manager (check, not installed, refused install, install order and quit, bad checksum cleaned up and never applied, failing apply keeps the app, one check at a time), log cap, source run cannot self-update, the endpoint (this PC only, cross-origin refused, strict input). No network, no Velopack install |
| `tests/test_splash.py` | Splash render (size, colours, text) and bundled font; no display needed |
| `tests/test_docs.py` | Docs stay in step with the code: every file listed here, every named path exists, no control characters, a real "Next action" exists |
| `.githooks/pre-commit` | Doc-update enforcement (see Handover protocol) |
| `requirements.txt`, `requirements-window.txt`, `requirements-lock.txt` (exact versions for the CI release build, from `pip freeze`) | `grpcio`; window host adds pywebview, pystray, Pillow (splash, HUD, icon), PyInstaller, velopack (installer/updater client; `mobicockpit_window.py` calls `velopack.App().run()` first) |

### Where things live at run time

| What | Where |
|---|---|
| User data (settings, labels, window and HUD settings) | `%APPDATA%\mobiCockpit\` (`settings.json`, `labels.json`, `labels.meta.json`, `window.json` = main window, pop-outs, opacity, HUD settings incl. the hotkey; `shards.json` = the shard history; `updater.log` = the updater's one line per stage, `window.json` key `update` = its auto tick and a skipped version; `app.ico`; `tray.log` = where each tray menu opened, rotated at 64 KB); override with `--settings-dir` |
| Logs | Packaged exe: `%APPDATA%\mobiCockpit\logs\`; source runs: `logs\` next to the source tree (`telemetry.log`, `missions.log`, `unknown_events.log`); `--log-dir` overrides (`runner.default_log_dir`) |
| Game (owner) | `C:\Program Files\Roberts Space Industries\StarCitizen\LIVE\` (`Bin64\StarCitizen.exe`, `Game.log`, `build_manifest.id`) |
| Per-device UI state | browser `localStorage` keys `dash-tab`, `dash-ropen`, `dash-auto`, `dash-lock`, `dash-cclosed` (not the shared settings, so tablet and monitor differ) |
| Ports | 8750 app (owner's), 8751 agent tests, 50051 game telemetry on 4.10 (the app tries 50051 then 2942; `--target` takes a comma list), 2943 mock |

## 7. Commands (PowerShell, from the project folder)

```powershell
.venv\Scripts\python -m cockpit                 # browser-only, real game, UI on :8750
.venv\Scripts\python -m cockpit --mock          # fake telemetry, no game needed
.venv\Scripts\python -m cockpit.app             # native window + tray (needs requirements-window.txt)
powershell -File tools\build.ps1                # standalone app -> dist\mobiCockpit (close the exe first)
powershell -File tools\build.ps1 -OutDir C:\temp\b   # test build elsewhere, safe while the app runs
powershell -File tools\release.ps1              # installer + update packages + plain zip into releases (needs vpk, see the script header; publishes nothing)
.venv\Scripts\python tests\test_wire_and_stream.py   # tests: plain asserts, no framework; run all fifteen
.venv\Scripts\python tests\test_gamelog.py
.venv\Scripts\python tests\test_settings.py
.venv\Scripts\python tests\test_schema.py
.venv\Scripts\python tests\test_splash.py
.venv\Scripts\python tests\test_winfx.py
.venv\Scripts\python tests\test_hud.py
.venv\Scripts\python tests\test_joy.py
.venv\Scripts\python tests\test_starstrings.py
.venv\Scripts\python tests\test_updater.py
.venv\Scripts\python tests\test_launcher.py
.venv\Scripts\python tests\test_keybinds.py
.venv\Scripts\python tests\test_release_check.py
.venv\Scripts\python tests\test_verify_release.py
.venv\Scripts\python tests\test_docs.py
```

Options (both entry points): `--port N`, `--log-dir DIR`, `--no-log`, `--lan`, `--target host:port`,
`--mock`, `--mock-scene demo|foot|flight|alerts`, `--game-log PATH`, `--no-gamelog`, `--game-dir DIR`, `--settings-dir DIR`. Window mode adds
`--browser`, `--no-open`, `--selftest SECS`, `--report FILE`, and `--after-restart` (used by Restart as administrator: wait for the old copy to exit). Env `MOBICOCKPIT_TEST_NO_WEBVIEW2=1`
simulates a PC without WebView2. Python is 3.14 (`.venv`); runtime dependency is `grpcio` only
(window host adds pywebview, pystray, Pillow, pythonnet; build adds PyInstaller).

Run all tests before every commit; all must pass. Pure-Python edits need the owner to restart the app;
`index.html` is read from disk per request (source mode) so a refresh is enough; the **exe bundles
`index.html`**, so UI changes reach the exe only after a rebuild.

## 8. UI structure (`cockpit/static/index.html`)

Single file; one global `fields` (latest frame); `onState()` runs on every update and calls the `update*`
functions. Two views share all data code:

- **Cockpit view (default, `body.tabbed`)**: header (title and byline, tab buttons, status pill, Sound / Auto / Lock /
  Launch game (only when the game is not running) / HUD / Settings buttons) + `#dash` grid = `#rail` (identity, health ring, heart rate, vitals bars, loadout) |
  `#center` (one `.view` per tab holding a CSS-grid of `mkTile` tiles and `mkCard` cards) | `#contracts`
  (collapsible rail) + `#bottom` status strip + `#alertfloat` banner. Tiles are built once by `mkTile()`
  and refreshed by `setTile(T, value, {unit, sub, frac, level, color})`; cards by `mkCard()`. Per tab:
  `updateFootTab()`, `updateFlightTab()`, `updateContracts()` (also feeds Missions), `updateRail()`,
  `updateBottom()`, all called from `updateDash()`. Grids size with container queries; below 900 px
  everything stacks (tab content first) and scrolls. Tab/view/auto/lock state: `setTab`, `setView`,
  `autoTab` (Flight<->On foot on boarding, never pulls you off Missions/Debug), `lock` (tap to lock, hold
  ~1 s to unlock). Deep links: `/?tab=flight`, `&bare=1` (no header/tab bar, for a tablet or pop-out).
- **Classic view: removed (2026-12-06).** `body.tabbed` is always set (kept as a constant class); the free-form board, its layouts (`layout-*` settings keys are no longer accepted and old ones are dropped on load), Edit layout/Export/Import and the per-card opacity code are gone.
- **Telemetry status** (`#tstat`, `paintTelemetry`): the connecting / streaming / no telemetry text and fps live at the top of the Debug tab, not in the header (the header keeps only the live/offline pill). `#hsp` is the header's flexible gap.
- **Keybinds tab (`#kbv`, tab id `keys`):** like Debug it hides `#dash`; a sticky search box (every word must match the action, its group, the raw action name, the activation, the key or button, the device name, `unbound` or `changed`), kind chips (All, Keyboard, Joystick, Gamepad, Mouse, Unbound, Changed by you) and one card per action group, every action of the game with its default keys (dashed) and the player's own changes (solid). `kbLoad` fetches `/api/keybinds` on opening and every 10 s while the tab shows (every 2 s while the server is still reading the defaults, which are cached afterwards); `kbRender` draws with `textContent` only. Not offered as a pop-out (`NO_POPOUT`).
- **Launch game (`#launchbtn`, rule 15):** header button, shown only when `/api/app` says `launch` (app window, this PC), the launcher was found, `/api/launch` says the game is not running and telemetry is not flowing. `launchPoll` asks every 5 s (the server caches the process-list answer for 5 s); a click POSTs `{action: "launch"}`.
- **Vehicle rail** (`#rail`, left) folds to a strip on Missions and Activity (`RAIL_FOLDS`, `syncRail`, `#r-toggle`, class `r-closed`, `dash-ropen`); Flight and On foot always show it.
- **Contracts rail** starts folded (`dash-cclosed` defaults to closed); one click opens it and the choice is remembered per device.
- Header wordmark: Orbitron Bold, "mobi" white + "Cockpit" ice-blue (`#6ec8ff`), same as the splash.
- **Window scaling (`fit()`, end of the script):** the tabbed view scales everything with the window by setting CSS `zoom` on `<html>` (and `--z`, the same number). Scale = min(width/1500, height/860), clamped 0.7 to 2.5; a bare pop-out uses 760x520 as its base. A main window narrower than 900 px stays at 1 (the stacked tablet layout); touch screens never go below 1. Under zoom, `vh` is NOT scaled: use `calc(Nvh / var(--z,1))` for anything sized by viewport height (the body does), and `body.tabbed` sets `min-height:0` because the classic body's `min-height:100vh` would win. The classic board is not scaled. Tested by loading the page at each size (the pane's resize emulation does not fire `resize`, and under 768 px it reports a touch device).
- **Update banner (`#upd`, rule 14):** a slim bar under the header in the tabbed view of the main window only (not pop-outs, not a tablet: it needs `appInfo.update`, which is local-only). It shows when `/api/update` says a newer version is waiting (Update now / Later / Skip this version; Later lasts until the page reloads), while downloading or installing, and when an install failed (a failed check stays silent); a copy that cannot update itself (plain zip) gets a link to the release page instead. `upCall` is the page's only call; it can send just check, install, skip and the auto tick. The header never overflows: tabs and gaps are compact and it may wrap (media queries see the real window width, not the zoomed one, so do not use them for header layout).
- Drawing rules: `onState()` runs for every frame (~17/s). Nothing is drawn while the page is hidden, and tiles/cards only touch the DOM when a
  value changed (`setTile`, `chipSet`, `dataset.k` keys). Logging, alerts and alarms always run. Keep it that way.
- Server card: left half of the Debug tab (`#c-server` inside `#dbg-srv`; the right half `#dbg-raw` is the raw stream and pins; `updateServer`, `updateShards`: a last-drop verdict, a labelled community-advice hint for 30 minutes after a drop, the recent connections) and a status-strip chip (`#srvchip`, region+zone and shard number, shown while connected; amber when you are not on your last drop's server). Data is `game.server` from `Game.log`. The address is hidden until clicked (`dash-ip` per device). The page says plainly that the game gives no server fps, population or ping.
- HUD controls: header `#hudbtn` (hidden unless `/api/app` says `hud`), tab right-click menu `#ctxmenu` (Pop out / Start HUD / HUD settings), and the Settings "HUD" section built by `buildHudSettings()` from `/api/hud`. The page only edits settings; the HUD is drawn by the app (`hud.py`/`hudwin.py`), never by this page.
- Drawer hotkey: `hudHotkeyRow()` records a combination from `keydown` (capture phase), validates like `hud.parse_hotkey`, and posts it; the app registers it. While recording the page posts `hotkey_pause` so the old combination is released.
- Settings dialog (`#setdlg`, header Settings button): three tabs (General, HUD, Throttle; the last two only in the app). General holds the game
  folder (`/api/setup`; disabled with a note on a non-PC device), This window (opacity, Pin), Pop out (only when `popout`), sound, the StarStrings
  updater (on/off tick and Update button, `/api/starstrings`), Updates (rule 14: Check now, Install when one is waiting, the auto-check tick, `/api/update`; local only), tablet access (read-only state and address), version and the branding line. HUD
  and Throttle are built from `/api/hud` (the throttle also has its guide dialog `#thrdlg`). Errors show in red in `#setnote`. No LAN control on purpose. `appInfo` / `loadAppInfo()` hold `/api/app`.
- Window look: native frame kept (resize, snap, maximise all work) but the title bar is dark and header-coloured
  (`winfx.style_titlebar`: Windows 11 caption/text/border colours, dark mode on 10), with the "mC" app icon. Pop-outs
  start with `#popbar` (flush under the title bar, same colour; opacity slider and Pin, quiet until hovered);
  the main window gets the same two controls in Settings ("This window"). Both talk to `/api/window` through
  `winPost()` (debounced). Opacity is the whole window (0.3 to 1.0, never invisible); click-through is a tray
  toggle only and is never saved, so a restart always gives you clickable windows back.
- Pop-outs: a tab right-click calls `popout(tab)` (`POST /api/popout`). A pop-out loads `/?tab=X&bare=1&pop=1`; any
  `?tab=` page never auto-switches tabs. Word tiles (`.tl.word`) shrink with the tile and wrap to two lines.
- Shared: manufacturer accent (`--cyan` overridden from the ship class prefix via `MFR`), vitals colours
  (`vlevel`), alarms (`checkVitals`, `alarm`; critical < 15% repeats, click to silence), alerts
  (`computeAlerts`), Activity log (`logAdd`), pins/raw table (Debug), setup banner (`updateSetup`).
- Rules of thumb: tiles show a value plus words that only restate it; no invented interpretation; a
  progress bar only where the game gives a real maximum; keep ids stable (`$()` lookups use them); player vitals have **no popup** (colour + alarm only); sound needs one click
  on the page (browser rule).
- To add a tile: `mkTile(grid, id, label, cls)` once, then set it in the tab's update function;
  to add a field, check `docs/TELEMETRY.md` and `cockpit/static/labels.json` for its path first.

## 9. Key data facts (details: `docs/TELEMETRY.md`, `docs/GAMELOG.md`)

- The game **omits zero/false fields** (proto3): a missing key means 0/off on a live frame; a key
  present with `None` means "no value" (altitude in a hangar). Use `val()`/`zf()` helpers.
- Frames are full snapshots ~17 per second; events (field 5) exist only on the frame they happen.
- Enum names come from `labels.json`; never hard-code enum numbers without checking.
- Not available on LIVE: weapon fire/ammo/heat, quantum fuel (field exists, never sent), hull,
  shield level, location, **server fps, server or shard population, ping, live player fps** (not in the telemetry or `Game.log`; the log does give build,
  shard, region code, server address and, after a connection ends, its average client fps). Don't promise them.
- `Game.log`: tags are the contract; unknown tags are logged to `logs/unknown_events.log`.

## 10. Running and testing safely

- Test instances: `--port 8751`, `--log-dir` and `--settings-dir` in a scratch folder (the harness
  gives you a scratchpad), then stop **by port**:
  ```powershell
  $c = Get-NetTCPConnection -LocalPort 8751 -State Listen -EA SilentlyContinue; if ($c) { Stop-Process -Id $c.OwningProcess -Force }
  ```
- For UI checks use the built-in browser pane: `resize_window` to 1920x1080 / 1024x768 / 820x1180 /
  390x844, test with `--mock`, and against the live game for real data; reset the viewport to `desktop`
  afterwards. Prefer `javascript_tool` / `get_page_text` over screenshots for facts.
- `cockpit.app --selftest N --report FILE` opens the real window briefly (the splash, the window, a pop-out and the HUD
  appear on the owner's screen) and checks close/hide/show, pop-outs, opacity/click-through, the HUD (drawer, layers, hotkey)
  and the LAN toggle (binding `127.0.0.2`, no firewall prompt). A second
  launch on the same port reports `already_running`; a port held by another program reports `port_error`.
  For packaged-build checks use `build.ps1 -OutDir <scratch>` and a scratch `%APPDATA%` (`$env:APPDATA`).
- The owner usually has the app running on 8750; check `Get-Process mobiCockpit` before building.

## 11. Gotchas (all of these bit us)

- **Do not rebuild `dist\` while the exe runs.** Locked files make the folder half-deleted and the next
  launch crashes with "Cannot find win-arm64". `build.ps1` now refuses; ask the owner to Quit first
  (tray icon, or a leftover process they authorised you to close).
- **Shell/heredoc escaping corrupts text.** Backslash sequences (`\b`, `\r`, `\n`, `\t`, `\f`) written
  through Python/PowerShell heredocs became control characters in code and docs. Prefer the file
  Write/Edit tools; for paths use `chr(92)`; afterwards check:
  `LC_ALL=C grep -c $'[\x01-\x08\x0b\x0c\x0e-\x1f]' <file>` must print 0.
- Git warns "LF will be replaced by CRLF": normal on Windows, ignore.
- Windows Firewall prompts the first time a process binds all interfaces; tests avoid it.
- PyInstaller + pywebview needs all three `webview\lib\runtimes\win-*` folders; `build.ps1` verifies.
- A windowed exe shows an error dialog on a crash and then hangs: stop it by its port.
- **Windows lets two programs share a port** when the socket is opened the usual way (`SO_REUSEADDR`): two copies of
  the app once served 8750 together without any error. `web._Server` binds exclusively; do not replace it with a
  plain `ThreadingHTTPServer`.
- **`x or {}` on a shared dict** silently makes a private copy when the dict is still empty (the logger lost the
  field names on a first run this way). Use `x if x is not None else {}` for dicts that are filled later.
- A minimised window reports position -32000 **scaled by the display** (-25600 at 125 %) and a tiny size; a window
  being destroyed at Quit fires one last move/resize with junk (it once saved a maximised-looking 1934x1094). Saving
  either made the next start open off-screen. `runner.on_screen_xy`, `clean_window` and the keep-guards in `app.py`
  (not quitting, not closing, not maximised/minimised) handle it.
- Opacity and click-through are Win32 layered-window styles (`winfx`). `fx()` must run again after the window is shown
  and loaded (WebView2 start-up can reset styles), and turning click-through off must clear `WS_EX_TRANSPARENT`
  explicitly: `set_opacity` alone leaves it (the self-test caught this).
- **Never set `argtypes`/`restype` on `ctypes.windll.user32` (or other shared `windll` DLL objects).** They are shared by every
  caller in the process; my HUD set `SetWindowPos` argtypes and pywebview's own `move()` then crashed with
  `ArgumentError`. `winfx`, `hudwin` and `splash` use private `ctypes.WinDLL(...)` handles.
- A WebView2 window cannot be see-through per pixel (transparent background shows the form colour, colour-key is ignored,
  DWM glass is static): hence the HUD draws itself with Pillow and a layered window. Details: `docs/HUD.md` section 5.
- `HTTRANSPARENT` only passes clicks to windows of the *same thread*; click-through to the game needs `WS_EX_TRANSPARENT`
  (all or nothing per window), which is why the drawer is its own small window.
- **A registered hotkey did not reach us while Star Citizen had focus; key-state watching did** (owner's test: Ctrl+F10 worked on
  the desktop only; Compatibility worked in the game). So `hotkey_mode` defaults to `poll`. Probable cause for the standard method:
  an elevated game (UIPI), which we cannot check (rule 2).
  Settings still shows press counts and the title of the front window at each press, and offers "Restart as administrator"
  (UAC approval every time; nothing is auto-elevated).
- **PyInstaller does not fail on a broken module, it warns, and a stale analysis cache hides a fix:** a syntax error in `cockpit/app.py` once produced an exe
  that died at start with "No module named 'cockpit.app'" (a crash dialog for the owner). `build.ps1` now compiles first, uses `--clean`, reads the warn file and
  checks the archive. The only exe to run is `dist\mobiCockpit\mobiCockpit.exe`; scratch builds (`-OutDir`) are for tests only. Never chain a build after a
  compile check with `;` (use `&&`).
- **DPI modes are per thread, and pywebview switches the process to system-DPI-aware only when it creates its window.** Threads and windows
  made before that (the pystray tray thread) stay unaware while `GetCursorPos` already returns real pixels: the tray menu then popped up
  far from the cursor on a scaled display (owner, 125 %). Our own threads that create windows or read the cursor (`Tray`, splash,
  HUD) call `winfx.per_monitor_aware()` first. Window positions saved in `window.json` come from the toolkit's own (logical) coordinates:
  do not change the process DPI mode without migrating them.
- **Windows takes 0.6 s to refuse a connection to a free local port**: never probe a port with HTTP/socket before starting; bind first.
- **The Standard hotkey method is a system-wide `RegisterHotKey`**: while the HUD shows, Windows delivers that combination to us and
  the game never receives it, so it needs a modifier and is released while the HUD is hidden. The default Compatibility method
  (`HotkeyPoller`) only reads the key state of the configured combination. Never replace either with a keyboard hook
  (`SetWindowsHookEx`/raw input): anti-cheat dislikes that. Tests post `WM_HOTKEY` to our own window instead of sending keys.
- Headless Edge (`msedge --headless --screenshot`) writes nothing on the owner's PC. README screenshots were made with
  a frameless pywebview window grabbed with Pillow (see `docs/PROGRESS.md`).
- `--selftest` toggles LAN by rebinding to 127.0.0.2 for a few seconds: a second test instance started in that
  window sees a free 127.0.0.1 port. Start the second one later (about 15 s in).
- Mutating a dict while looping over it (`GameTracker._finish` inside `_clear_active`) only fails once more than
  `KEEP_FINISHED` contracts are finished: such bugs need a test with realistic volume.
- Seat names in telemetry are internal item names (`AEGS_Gladius_SCItem_Seat_Pilot`): show the crew
  role, not the seat.
- The tray's three addresses (WSL/Hyper-V virtual adapters) were confusing: only the router-facing
  address is shown now.
- Release CI runs `tests/test_docs.py` on a clean checkout: a backticked path-like name in AGENTS.md that exists only in your working folder (build output such as releases.win.json) fails it there but not locally. Write such names without backticks. v0.5.0 needed a re-tag because of this.
- After moving a tag, `tools/verify_release.py` can read the old failed run for a minute and say NOT DELIVERED: run it again. Re-tagging an unpublished release needs `git tag -f` and a forced tag push (ask the owner first: it is a force push).
- Tests start servers on ports 8761-8781; keep them unique when adding tests.

## 12. Owner preferences

- **Short replies.** Lead with the result, skip recaps, no long lists. Say plainly what was verified and
  what was not.
- The owner expects the agent to do the work (build, test, verify live) rather than hand back
  instructions. Ask only for genuinely theirs: scope, look-and-feel, anything outward-facing.
- Commits happen when the owner says "Commit". Offer it after verifying; do not commit unprompted. Push, tag and
  release only when they ask for it (see 3b); the repo is public.
- **The owner runs a copy, not `dist\`** (since 2026-12-06): they copy `dist\mobiCockpit` to `C:\Users\mhoward\Desktop\mobiCockpit` and run that, so a working version stays up while we develop. Rebuilding `dist\` is therefore normally safe, but still check `Get-Process mobiCockpit` first (rule 3: the instance on 8750 is theirs; never stop it, never touch that Desktop copy). The updater plan's tests must also use scratch installs only.
- When you launch the app for the owner to try, say which port, what to look at, and that they should
  use the tray's Quit afterwards.
- **Branding:** wherever the product name is spelled out for a person it reads "mobiCockpit by TheRealKestryl" (the byline the
  sibling apps use; the owner's shorthand "by Kestryl" means this). Use `cockpit.BRAND`; surfaces done: splash, page title and header
  byline, Settings about line, window and pop-out titles, tray tooltip, message boxes and notifications, `START-HERE.txt`,
  README, LICENSE. `tests/test_docs.py` guards it.
- They want clean, accessible, uncluttered UI inspired by good dashboards, not copies of them.

## 13. Where to read next

| Need | File |
|---|---|
| Status, verified vs not, open work, ideas | `docs/PROGRESS.md` |
| Milestones M0-M8 and the reasoning behind the order | `docs/BUILD_PLAN.md` |
| Why things are the way they are (append-only) | `docs/DECISIONS.md` |
| Telemetry API behaviour, field map, unknowns | `docs/TELEMETRY.md` |
| Game.log formats and findings | `docs/GAMELOG.md` |
| Early Game.log feature brainstorm (historical) | `docs/NEXT_VERSION_OUTLINE.md` |
| End-user usage and policy | `README.md` (incl. the "Code signing policy"), `PRIVACY.md` (what the app sends and writes: change it in the same commit as any network or file-write behaviour), `tools/START-HERE.txt` (ships in the package) |
| HUD: research, review of wants, technical findings, design | `docs/HUD.md` |
| In-app updater (proposal, not built): phases, gates, troubleshooting map | `docs/UPDATER_PLAN.md` |
| Release history, license | `CHANGELOG.md`, `LICENSE`, `THIRD_PARTY_NOTICES.md` |
| Short pointer for Claude Code sessions | `CLAUDE.md` |

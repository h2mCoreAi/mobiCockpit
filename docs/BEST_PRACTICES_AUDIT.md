# Best-practices audit (2026-12-26)

A pass over the whole repository against common industry practice, at commit `27e1ba3` (v0.7.6). **The audit itself fixed nothing: this is the list to work from**, and the Status column says what was fixed since. The owner picks what to do and when.

**How it was done.** Seven areas, eight reviewers with a fresh context each. Every finding had to quote a line it had opened. The Director then checked the High and most of the Medium ones against the code, dropped two that were wrong, merged one duplicate and lowered two severities. Nothing was run in a browser, in the packaged app or in the game, so an effect marked *unconfirmed* must be reproduced before it is fixed.

**Where the detail is.** `local/audit/` on the owner's PC (untracked): one file per phase with evidence, impact and suggested fix, and `VERIFIED.md` with the corrections, which win. Twelve security-sensitive findings appear here by number only, because this repository is public. Do not copy their detail into a tracked file, commit message or issue before they are fixed.

**Working on an item:** open its entry in `local/audit/phase-<n>.md`, re-check the cited line (line numbers move), fix, then put the date and commit in the Status column here.

## Result

| Area | High | Medium | Low |
|---|---|---|---|
| 1 Security and network | 0 | 6 | 3 |
| 2 Backend core | 0 | 7 | 7 |
| 3 Game-file readers and writers | 0 | 7 | 6 |
| 4 Window, HUD, Win32 | 0 | 5 | 6 |
| 5a Page: markup, CSS, accessibility | 0 | 9 | 4 |
| 5b Page: JavaScript | 0 | 5 | 8 |
| 6 Tests, CI, dependencies, release | 2 | 7 | 6 |
| 7 Docs, licensing, privacy, repo | 2 | 5 | 4 |
| **Total (99)** | **4** | **51** | **44** |

**Already at or above common practice:** atomic saves; strict, narrow game-file writers with backups; request origin and host checks; no unsafe HTML building found in the page; actions pinned to commit SHAs with read-only default permissions; a release delivery check; a precise privacy document; 39 of 39 test files passing.

**The four themes behind most findings**

1. **Failures are invisible.** No `logging` anywhere, 75 broad `except Exception` of which 25 do nothing, and a windowed exe without a console (2-02, 2-03, 4-02, 5b-06, 5b-07).
2. **The same infrastructure is written many times** and the copies have drifted: JSON stores, cached loaders, window code (2-04, 2-05, 2-09, 3-05, 3-06, 4-09).
3. **Checks run late.** Nothing runs on a push or pull request, there is no linter or type check, and the shipped exe is never started before it is published (6-01, 6-04, 6-05, 6-09, 5b-12).
4. **A few very large units** are hard to test: `app.main` 860 lines, `alerts._evaluate` 478, a 4,908-line page (2-10, 4-08, 5b-10).

## Suggested order

| Batch | Items | Why first |
|---|---|---|
| A. Quick and important | 7-01, 7-02, 7-05, 6-02 | Privacy and the release channel; mostly settings and wording |
| B. Safety net | 6-04, 6-05, 6-03, 6-08, 6-12, 5b-12, then 6-01 | Makes every later fix safer |
| C. See failures | 2-02 with 2-01, 2-03, 4-02 | One log file; 2-01 is a small real bug |
| D. Player's data | 2-04, 2-05, 2-06, 4-01 (one shared store), 3-01 to 3-05 | Settings, history and game files |
| E. Network hardening | 1-01, 1-02, 1-04, 1-09, then 1-03, 1-06, 1-07 | Small header and validation changes first |
| F. Page behavior | 5b-01 to 5b-05 | Players notice these |
| G. Accessibility | 5a-07 (owner decides the look), 5a-01 to 5a-06, 5a-08, 5a-11 | Mostly attributes |
| H. Licenses and public-repo files | 7-03, 7-04, 7-06, 7-10 | Before a SignPath application |
| I. Structure, a piece at a time | 2-08, 2-10, 3-06, 3-07, 4-08, 5b-10 | Large; only after batch B |
| J. The rest | everything Low | When a file is touched anyway |

## Findings

Effort: S under an hour or so of focused work, M a session, L several. *Deliberate* means the owner chose it; it is listed for its cost. Paths are under `cockpit/` unless they say otherwise; "page" is `cockpit/static/index.html`.

### 1 Security and network (detail private)

| Id | Severity | Effort | Status |
|---|---|---|---|
| 1-01 | Medium | S | fixed 2026-12-26 `0cf9c94` |
| 1-02 | Medium | S | fixed 2026-12-26 `e4fc9b9` |
| 1-03 | Medium | M | fixed 2026-12-26 `7c4ca36` |
| 1-04 | Medium | S | fixed 2026-12-26 `0cf9c94` |
| 1-06 | Medium | M | fixed 2026-12-26 `9648685` |
| 1-07 | Medium | L | fixed 2026-12-26 `deaff87` |
| 1-08 | Low | S | fixed 2026-12-26 `7375fd2`; it takes effect when the owner deploys the Worker |
| 1-09 | Low | S | fixed 2026-12-26 `0cf9c94` |
| 1-10 | Low | S | partly 2026-12-26 `7375fd2`; the rest comes with the game's own interface |
| 1-12 | Low | S | fixed 2026-12-26 `7375fd2` |

1-05 is merged into 7-01. 1-11 was wrong and is dropped (the Worker's tests do run, through `tests/test_feedback.py`).

### 2 Backend core

| Id | Severity | Finding | Where | Suggested fix | Effort | Status |
|---|---|---|---|---|---|---|
| 2-01 | Medium | A hydrogen reading of "no value" is remembered as a level; later frames without it raise, the error is swallowed, and the page goes stale while it says "streaming". Reproduced; whether the game sends such a reading is unconfirmed | `state.py:98-101`, `client.py:90-93` | Remember numbers only; add a test | S | fixed 2026-12-26 `b6c6090` |
| 2-02 | Medium | No application error log; errors are swallowed or printed to a console that does not exist | `client.py:81,92,115`, `alerts.py:1135`, `schema.py:166`, `hangar.py:278`, `shards.py` | One rotating `logging` file, no player data in it | M | fixed 2026-12-26 `b6c6090` (`cockpit/applog.py`); the game-file readers still report some failures only on the page |
| 2-03 | Medium | The logger, hangar and deaths threads end on the first unexpected error | `logger.py:153`, `hangar.py:359`, `deaths.py:185` | One guarded "follow the state" loop for all | S | fixed 2026-12-26 `b6c6090` (`state.follow`; also the alerts thread and the reading of old logs) |
| 2-04 | Medium | A file that cannot be read for a moment at start is treated as empty or damaged; the next save can overwrite it | `settings.py:31`, `hangar.py:106`, `deaths.py:103`, `shards.py:67`, `industry.py:49`, `gamelog.py:415` | Tell missing, unreadable and damaged apart in one store helper | S | fixed 2026-12-26 `6e9129c` (`cockpit/store.py`) |
| 2-05 | Medium | Saves are atomic but not flushed to disk (no `fsync`), so a power cut can leave an empty file | eight places, for example `settings.py:62` | Do it once in the shared helper | S | fixed 2026-12-26 `6e9129c` (`store.write_file`; the caches that are rebuilt from the game files stay as they are, see 3-06) |
| 2-06 | Low | Up to a minute of hangar time is lost at quit | `hangar.py:220,366` | Save when the loop ends | S | fixed 2026-12-26 `6e9129c` |
| 2-07 | Low | `user.cfg` is read again for every telemetry frame | `client.py:74`, `passphrase.py:55` | Read once per connection | S | fixed 2026-12-26 `7375fd2` |
| 2-08 | Medium | Alert and altitude logic import the HUD drawing module, and it imports them back | `alerts.py:641,1133`, `altitude.py:108,117`, `hud.py:915` | Move shared facts to a small module of their own | M | fixed 2026-12-26 `d023da4` |
| 2-09 | Low | JSON saving, `.bad` recovery, log rotation and folder lookup are each written several times | see 2-05; `logger.py:86`, `checklog.py:27`, `runner.py:238-335` | One storage module | M | partly 2026-12-26 `7375fd2`: one log writer (`store.append`); JSON saving was done in batch D. The settings folder lookup stays |
| 2-10 | Medium | Very large branching functions and an untyped snapshot (989 functions, no return annotations) | `alerts.py:640`, `gamelog.py:229,550,948`, `runner.py:232` | Split `_evaluate` by alert group; type the module boundaries | L | open (owner, 2026-12-26: not now) |
| 2-11 | Low | Snapshots share live objects; alert settings are cleaned again on every evaluation | `gamelog.py` `snapshot`, `state.py:133`, `alerts.py:651` | Copy when publishing; cache the cleaned settings | S | fixed 2026-12-26 `7375fd2` |
| 2-12 | Low | The telemetry log has local time without an offset, so a rebuild can count a sitting twice around a clock change | `logger.py` `_ts`, `hangar.py` `_read` | Write the offset | S | fixed 2026-12-26 `7375fd2` |
| 2-13 | Low | The second telemetry port is not tried after a gRPC error on the first; a silent open stream is never reopened | `client.py:61-114` | Move on after any failed attempt; allow a cancel | S | fixed 2026-12-26 `7375fd2`, except that a silent open stream is reported and not reopened (reopening would look live for a moment) |
| 2-14 | Low | If `injuries_cleared.txt` cannot be read at the start, injuries the player had cleared show again until they are cleared once more (nothing is lost). Seen on 2026-12-26, while fixing batch D | `gamelog.py` `run` | Read it again and drop the older injuries | S | fixed 2026-12-26 `9a86b59` |

### 3 Game-file readers and writers

| Id | Severity | Finding | Where | Suggested fix | Effort | Status |
|---|---|---|---|---|---|---|
| 3-01 | Medium | Text pack: a crash between the file swap and the note makes our own pack look like the player's original; the backup is not written atomically. "Use the game's own text" always recovers | `textapply.py:83-99` | Write the note first; copy the backup to a temporary name, then rename | S | fixed 2026-12-26 `0596f2a` |
| 3-02 | Medium | Options restore offers no backup when `attributes.xml` itself is missing | `optionedit.py:106,256`, `gamesettings.py:162` | Look for backups by path, not by the file's existence | S | fixed 2026-12-26 `880d2ca` |
| 3-03 | Medium | "The old file was put back" is shown even when putting it back failed | `optionedit.py:241-252` | Report what happened and name the backup | S | fixed 2026-12-26 `880d2ca` |
| 3-04 | Medium | A read-only or locked file gives the wrong message, and each try leaves another backup | `optionedit.py:147-175,236` | Check first; drop the backup of a write that did not happen | S | fixed 2026-12-26 `880d2ca` (the text pack part in `0596f2a`) |
| 3-05 | Medium | The default keybinds and options loader can stay on "building" or "error" until a restart; `shipnames.py` already has the fix | `keydefaults.py:130-154` | Catch everything and retry, as `ShipNames` does | S | fixed 2026-12-26 `880d2ca` (`TextPack.start` in `0596f2a`) |
| 3-06 | Medium | Four hand-written cached loaders, six readers of the same text file | `keydefaults.py`, `shipnames.py`, `contractinfo.py`, `armormesh.py` and users | One loader, one reader; move one user at a time | M | fixed 2026-12-26 (the commit "Share one loader and one text reader between the game-file readers"): `gamecache.py`, for the loaders and readers that did the same. Left on purpose: `armormesh.py` (one file per shape and a queue), the line parsers of `textpack.py` (keeps every byte) and `gamesettings.py` (keeps the case of keys). Not changed: keybind and option labels refresh only after a game update, not after the text pack is applied or removed |
| 3-07 | Medium | Six builders each unpack the large game database, with no shared lock (effect on memory and the HUD unconfirmed) | `armormesh.py:198`, `contractinfo.py:79`, `fpsitems.py:142`, `mining.py:222`, `shipnames.py:117`, `textpack.py:649` | One build at a time; measure first | M | fixed 2026-12-26 `d023da4`: one build at a time; memory and HUD effect still not measured |
| 3-08 | Low | The `user.cfg` language line is added without a backup or log | `gamefiles.py:58-69` | Use the options writer's path | S | fixed 2026-12-26 `7375fd2` |
| 3-09 | Low | Restore and remove check for the running game once, not again right before the write; status polling starts `tasklist` each time | `textapply.py` `_one`, `snapshot` | Check again; cache the display-only look | S | fixed 2026-12-26 `7375fd2` |
| 3-10 | Low | The archive and binary XML readers trust some sizes and links in the file | `p4k.py:105-134`, `cryxml.py:64-68` | Cap the unpacked size; refuse a node with two parents | S | fixed 2026-12-26 `7375fd2` |
| 3-11 | Low | The options API still says editing is not built; a few dead names | `gamesettings.py:293`, `keybinds.py:21` | Delete | S | fixed 2026-12-26 `7375fd2` |
| 3-12 | Low | Dense functions and unexplained constants in the riskiest code | `optionedit.py:183`, `textpack.py:376,533`, `shipmesh.py:15,112,301` | Split into check, build, commit; name the constants | M | partly 2026-12-26 `7375fd2`: the options writer is split, the mesh streams are explained; the text pack and mesh functions stay |
| 3-13 | Low | The Options tab gets the ten newest backups of both files together, sorted by name, so ten of `user.cfg` hide every backup of `attributes.xml`. Seen on 2026-12-26, while fixing batch D | `optionedit.py` `view` | Sort by time and always include the newest of each file | S | fixed 2026-12-26 `9a86b59` |
| 3-14 | Low | `options.log` has no size limit (it grows only when an option is changed). Seen on 2026-12-26, while fixing batch E | `optionedit.py` `_log` | One log helper with a limit (see 2-09) | S | fixed 2026-12-26 `7375fd2` |

### 4 Window, HUD, Win32

| Id | Severity | Finding | Where | Suggested fix | Effort | Status |
|---|---|---|---|---|---|---|
| 4-01 | Medium | Window and HUD settings are changed by several threads without a lock (a lost change was not reproduced) | `app.py:69-80,172-180,458` | A small settings store with one lock | M | fixed 2026-12-26 `6e9129c` (`settings.WindowSettings`; also two MFD windows asked for at once) |
| 4-02 | Medium | HUD, controller and start failures leave no trace; some error fields are never shown | `hudwin.py:657-673,950,1012`, `joy.py:499`, `app.py:232` | Log them (2-02) and show the fields | M | fixed 2026-12-26 `b6c6090` |
| 4-03 | Low | `GetModuleHandleW` has no `restype`, so the handle is cut to 32 bits (reproduced). It works because the same wrong value is used twice | `hudwin.py:151,173`, `splash.py:154` | Declare types for every handle call | S | fixed 2026-12-26 `7375fd2` (`cockpit/layered.py`) |
| 4-04 | Medium | The close handler probably also refuses a Windows sign-out or shutdown (code confirmed, effect unconfirmed) | `app.py:763-772` | Hide only on the user's close; test by signing out | S | fixed 2026-12-26 `7375fd2`; tried with simulated Windows messages, a real sign-out is with the owner |
| 4-05 | Medium | The HUD uses one system scaling for every monitor (effect unconfirmed) | `hudwin.py:1004`, `splash.py:139` | Use the scaling of each monitor | M | left 2026-12-26: could resize a HUD someone has set up, and needs monitors with different scaling to try |
| 4-06 | Low | Some Win32 results are not checked; the splash lacks the empty-bitmap guard the HUD has | `hudwin.py:215`, `splash.py:167` | Check, and share the guard | S | fixed 2026-12-26 `7375fd2` |
| 4-07 | Low | The HUD thread works at full rate with everything off (cost not measured) | `hudwin.py:649-671,993` | Slow down when nothing can show | S | fixed 2026-12-26 `7375fd2` |
| 4-08 | Medium | `app.main` is one 860-line function with nested functions, runs on import, and no unit test imports it | `app.py:104-966` | Take out settings store, hooks, pop-outs, LAN, tray and self-test, in that order | L | partly 2026-12-26 (the commit "Move the testable parts of the window host out of app.main"): `host.py` holds the window settings, pop-out bookkeeping, LAN switch and request handlers, with tests. Left in `app.py`: tray, quit order, window events and the self-test (they only mean something with a real window), and the start picture shown on import (it must come before the slow imports) |
| 4-09 | Low | Layered-window code is written twice | `splash.py:86-200`, `hudwin.py:45-220` | One small module | M | fixed 2026-12-26 `7375fd2` |
| 4-10 | Low | 307 basic type-check reports; those sampled were noise, which hides real ones | `app.py`, `hudwin.py`, `hud.py`, `joy.py` | Fix the three patterns, then turn the check on | M | left 2026-12-26: ruff (6-09) finds the real slips; the noise is not worth the edits |
| 4-11 | Low | The start picture fails in its last clean-up step (the window class is not removed), at every start; the picture itself is fine. Seen in the new error log on 2026-12-26, while fixing batch C; it writes one entry there each time | `splash.py:207` | Declare the argument types (with 4-03) | S | fixed 2026-12-26 `7375fd2` |

### 5a Page: markup, CSS, accessibility

| Id | Severity | Finding | Where (page) | Suggested fix | Effort | Status |
|---|---|---|---|---|---|---|
| 5a-01 | Medium | Alerts are never announced to a screen reader (no live region) | 1233, 1349, 1351, 3877 | One hidden live region, changed only when the alert changes | S | fixed 2026-12-26 `dad4839` |
| 5a-02 | Medium | The open tab and most toggles show their state by CSS class only | 3911-3916, 1618, 1739 | Set `aria-current`, `aria-pressed`, `aria-expanded` beside the class | S | fixed 2026-12-26 `dad4839` |
| 5a-03 | Medium | The cockpit lock works by pointer only | 4738-4744 | Same action for Enter and Space | S | fixed 2026-12-26 `dad4839` |
| 5a-04 | Medium | Five clickable elements are not buttons | 1462, 3699, 4597, 4621, 4698 | Make them buttons | S | fixed 2026-12-26 `dad4839` |
| 5a-05 | Medium | Many inputs and sliders have no accessible name | 1239-1331, 1765, 1775, 4501-4537 | Name them in the three builders | S | fixed 2026-12-26 `dad4839` |
| 5a-06 | Medium | 9 of 10 dialogs have no name; the setup guide shades the page but does not hold focus | 1181-1235, 4879 | `aria-labelledby`, `inert`, Escape | M | fixed 2026-12-26 `dad4839` |
| 5a-07 | Medium | Dim text is 3.9 to 4.47 to 1 (4.5 is the usual minimum for small text); "off" lamps about 2 to 1 | 8, 319, 372, 531, 582 | Lighter `--dim` and off colors; the owner decides the look | S | fixed 2026-12-26 `dad4839` |
| 5a-08 | Medium | Lamp state is color only | 1428, 3294 | Add a mark or word per level | S | fixed 2026-12-26 `dad4839` |
| 5a-09 | Low | The reduced-motion setting covers only part of the flashing | 387, 811 | List the other animations | S | fixed 2026-12-26 `dad4839` |
| 5a-10 | Medium | Window scaling probably cancels browser zoom (unconfirmed); 85 font sizes under 12 px | 4190-4212 | Offer the Size setting in the PC layout too | M | partly 2026-12-26 `7375fd2`: Display has a Size for the PC layout, for the tabs with lists; the cockpits must fit one screen |
| 5a-11 | Low | Some touch targets are under the 44 px of `docs/UI_STANDARD.md` | 94, 141, 142, 152, 236 | Add them to the touch rules | S | fixed 2026-12-26 `dad4839` |
| 5a-12 | Low | Style sheet: 42 repeated selectors, 321 literal colors, `--body` used but never defined | 7-1157 | Define `--body`; tidy when a section is touched | L | partly 2026-12-26 `dad4839`: `--body` is defined |
| 5a-13 | Low | No headings for cards, a button inside a button role, uneven focus rings | 2352, 4063, 150 | Headings; one focus style | S | fixed 2026-12-26 `dad4839`, except the button inside a button role |

### 5b Page: JavaScript

| Id | Severity | Finding | Where (page) | Suggested fix | Effort | Status |
|---|---|---|---|---|---|---|
| 5b-01 | Medium | The Options tab refresh replaces a value being typed | 4475-4480, 4536 | Skip the refresh while an editor is open | S | not reproducible 2026-12-26: the text editor with this fault can no longer be opened (every listed option has its own control, and those were already protected); a guard is in place anyway |
| 5b-02 | Medium | The message of a failed option save is erased about 300 ms later | 4486-4491, 4634 | Keep it until the next action | S | fixed 2026-12-26 `3da84f9` |
| 5b-03 | Medium | After the game link drops, the last readings stay as if live; only the small pill changes | 2288-2310, `state.py:123` | Dim the readouts while stale | M | fixed 2026-12-26 `3da84f9` |
| 5b-04 | Medium | Settings saves are not checked or retried; a failed first load switches to browser storage for the session | 1371-1390 | Check, keep and retry | S | fixed 2026-12-26 `3da84f9` |
| 5b-05 | Medium | HUD settings: polling timers add up; a hotkey recording survives closing the window | 1807-1831, 2004 | One timer; cancel on close | S | fixed 2026-12-26 `3da84f9` |
| 5b-06 | Low | 55 fetch calls handled in different ways, about 48 empty catches | throughout | One helper with status check and timeout | M | fixed 2026-12-26 `7375fd2` |
| 5b-07 | Low | One error in a renderer stops the rest of every frame, unseen | 2289-2309 | Guard each updater and report | S | fixed 2026-12-26 `7375fd2` |
| 5b-08 | Low | Keybinds and Options lists are rebuilt every 10 s unchanged (cost not measured) | 4478, 4666 | Rebuild on change only | M | fixed 2026-12-26 `7375fd2` for the two lists; the per-frame lookups stay (cost never measured) |
| 5b-09 | Low | Some limits are kept in the page as well as in Python, so colors and alerts can disagree | 1400, 3292 | Serve them from one place | M | fixed 2026-12-26 (the commit "Color the page's gauges at the player's own alert limits"), only where a warning color could disagree with an alert: vitals, pilot health, shields, hull, hydrogen, G-load, radiation, and ping, loss and server fps (`7375fd2` did not work: the limits were never sent to the page). The tables without an alert setting stay in the page. New, not fixed: the HUD colors its suit gauges at fixed 15 and 35 % (`hud.py`, `vital_color`, `_level_color`) |
| 5b-10 | Low | One global scope, long functions, no strict mode | whole script | Add `"use strict"`; later plain modules, no build needed | L | partly 2026-12-26 `d023da4`: strict mode. Splitting the script stays open (the single file is deliberate) |
| 5b-11 | Low | Five unused functions | 2334-2360, 2740, 3596 | Delete | S | fixed 2026-12-26 `7375fd2` |
| 5b-12 | Low | The only automatic check of the script is a parse, skipped without Node | `tests/test_altitude.py:348` | Fail in CI without Node; add a lint | M | fixed 2026-12-26 `d229ccc` (fails in CI without Node) and `984c565` (ESLint); unit tests for the page's helpers were not part of it |
| 5b-13 | Low | One unguarded browser-storage read can stop the script | 1850 | Use the guarded helper | S | fixed 2026-12-26 `7375fd2` |

### 6 Tests, CI, dependencies, release

| Id | Severity | Finding | Where | Suggested fix | Effort | Status |
|---|---|---|---|---|---|---|
| 6-01 | High | CI rebuilds the exe and publishes it to every installed copy without ever starting it; the build the owner tests is a different one | `.github/workflows/build.yml:49,159`, `tools/build.ps1` | A windowless `--check` run of the packed exe before publishing | M | fixed 2026-12-26 `5c4c79f`; passed on GitHub in the manual build of 2026-12-26 (auto-publish is deliberate) |
| 6-02 | High | Detail private | | | S | partly 2026-12-26 `7228349`; the rest is with the owner |
| 6-03 | Medium | Likely cause of the failed v0.7.6 release run: a refused POST is answered before its body is read, so Windows can drop the connection, which the test does not expect. Not proven for that run | `web.py:146-190`, `tests/test_launcher.py:89` | Read the body (with a limit) before refusing | S | fixed 2026-12-26 `d229ccc`; that it caused the v0.7.6 failure stays unproven |
| 6-04 | Medium | The release script throws away a failing test's output | `tools/release.ps1:36-39` | Use `tools/dev.py test` there | S | fixed 2026-12-26 `d229ccc` |
| 6-05 | Medium | Nothing checks a push or a pull request; failures appear at release time | `.github/workflows/build.yml:9-12` | A small test workflow | S | fixed 2026-12-26 `d229ccc` (`test.yml`; first run passed; requiring it on `main` is a setting for the owner) |
| 6-06 | Medium | No written way to withdraw a bad release, and the one note about it is wrong | `docs/UPDATER_PLAN.md:78,200` | A short step in handbook section 3b | S | fixed 2026-12-26 `7375fd2` (handbook 3b); the way out was never tried |
| 6-07 | Medium | The VirusTotal step cannot stop or delay a release; two texts still speak of a draft | `tools/vt_report.py` | Draft above a threshold, or say it only informs | S | fixed 2026-12-26 `7375fd2`: wording only, a detection never blocks (deliberate) |
| 6-08 | Medium | No dependency alerts, no hashes in the lock file, loose lower bounds | `requirements*.txt` | Dependabot, a hashed lock | S | fixed 2026-12-26 `d229ccc` (hashed lock) and `984c565` (Dependabot file); alerts are a setting for the owner; the Worker's `npx wrangler` stays unpinned |
| 6-09 | Medium | No linter or type check; no tests for the window host | `app.py`, `tools/build.ps1:24` | A minimal lint rule set in the hook and CI | M | partly 2026-12-26 `7375fd2`: ruff in the tests and on GitHub; the parts of `app.py` that need no window are tested since 4-08 (`tests/test_host.py`); a type check is still left out (4-10) |
| 6-10 | Low | About 30 fixed test ports and timing-based checks | `tests/` | Port 0; wait for a condition | S | left 2026-12-26: `tools/dev.py test` lets files that share a port take turns; no false failure seen since |
| 6-11 | Low | `tests/test_docs.py` accepts untracked local files, so it can fail only on a clean checkout | `tests/test_docs.py:51` | Compare with `git ls-files` | S | fixed 2026-12-26 `b843446` |
| 6-12 | Low | Skipped tests look like passes | `tests/test_feedback.py:61`, `tools/dev.py:147` | Show skips; fail them in CI | S | fixed 2026-12-26 `d229ccc` |
| 6-13 | Low | The guards are local hooks only (this clone's `core.hooksPath` pointed to a tool's own folder; set back 2026-12-26) | `.githooks/` | Repeat the checks in CI | S | partly 2026-12-26 `7375fd2`: game data and big files are checked by a test on GitHub too; the name check would need a secret (owner) |
| 6-14 | Low | The tag and version are compared only in the last job; some step failures are hidden | `.github/workflows/build.yml:34-47,141` | Check first, fail fast | S | fixed 2026-12-26 `7375fd2`; seen only by reading, it runs at the next tag |
| 6-15 | Low | `pre-commit` is stored without the executable bit, so Git skips it on Linux and macOS clones (found 2026-12-26, while fixing batch A) | `.githooks/pre-commit` | `git update-index --chmod=+x` | S | fixed 2026-12-26 `d229ccc` |

### 7 Docs, licensing, privacy, repo

| Id | Severity | Finding | Where | Suggested fix | Effort | Status |
|---|---|---|---|---|---|---|
| 7-01 | High | The Feedback form and `PRIVACY.md` speak of a private list, but approved entries are meant to go to the public `docs/ISSUES.md` with the sender's handle. No entry has been published yet | page 1202-1206, `PRIVACY.md:42`, `docs/ISSUES.md:3` | Publish no handle or sender text without an opt-in, or say so in both places | S | fixed 2026-12-26 `7228349`; the feedback bot must follow it (owner) |
| 7-02 | High | Detail private | | | S | fixed 2026-12-26 `7228349`; a rest is with the owner |
| 7-03 | Medium | The package holds none of the bundled components' licenses (one is LGPL), nor this project's own; the notices list is incomplete. Judged from the build script and a local build | `tools/build.ps1:39-54`, `THIRD_PARTY_NOTICES.md` | Collect the license texts into the package | M | fixed 2026-12-26 `b843446` |
| 7-04 | Medium | `PRIVACY.md` lists only part of what a device on the home network may do when tablet access is on | `PRIVACY.md:28-31` | Complete the sentence | S | fixed 2026-12-26 `b843446` |
| 7-05 | Medium | Detail private | | | S | fixed 2026-12-26 `7228349`; a rest is with the owner |
| 7-06 | Medium | No security policy, issue or pull request templates, or dependency update file | repository root, `.github/` | Add `SECURITY.md` with private reporting, then the templates | S | fixed 2026-12-26 `b843446`; the owner switches on private reporting; the dependency file exists since batch B |
| 7-07 | Medium | Handbook rules 1 and 8 state old and new positions side by side | `docs/HANDBOOK.md` section 2 | Current rule only; history in `docs/DECISIONS.md` | M | fixed 2026-12-26 `7375fd2` (rules 1, 2 and 8) |
| 7-08 | Low | Every session must read about 55,000 characters, with repeats | `AGENTS.md`, `CLAUDE.md`, handbook, progress | One home per fact | M | partly 2026-12-26 `7375fd2`: rules 1, 2 and 8 are shorter; the rest stays |
| 7-09 | Low | Finished plans still carry "nothing built" lines | `docs/THROTTLE_PLAN.md`, `docs/UPDATER_PLAN.md`, `docs/MFD_PLAN.md` | An archive folder | S | fixed 2026-12-26 `7375fd2`: the stale lines are gone; the files stay where links expect them |
| 7-10 | Low | README: game version and the "sends nothing by itself" sentence are out of date; 16 changelog versions have no link | `README.md:13,23,219`, `CHANGELOG.md` | Update; let a test check the links | S | fixed 2026-12-26 `b843446` |
| 7-11 | Low | The two agent folders are kept equal by hand and have drifted | `.claude/agents/`, `.cursor/agents/` | A test with a list of allowed differences | S | fixed 2026-12-26 `7375fd2` |

## Not covered

- Anything at run time: browser behavior, a real tablet, the packaged app, sleep, sign-out, mixed scaling, memory, CPU, the HUD's frame rate.
- Known vulnerabilities in the locked dependency versions (no scanner was run).
- The deployed Worker, the feedback triage bot, account access and token scopes.
- What `/api/state` holds field by field; most of the HUD drawing code; about half of the test files; the content of `docs/TELEMETRY.md`, `docs/GAMELOG.md` and `docs/HUD.md`.

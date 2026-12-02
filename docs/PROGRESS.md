# Progress

Status and open work. Read `AGENTS.md` first (rules, architecture, commands). Rationale for choices:
`docs/DECISIONS.md`. API and log facts: `docs/TELEMETRY.md`, `docs/GAMELOG.md`. Update this file in the
same commit as any change (see "Handover protocol" in `AGENTS.md`).

## Next action (the next session starts here; rewrite this after every commit)

**Task: release prep, part 1: make the packaged app safe to hand to another player.** The owner has not
named a different priority; if their message does, do that instead and leave this section for later.

Why first: the packaged exe currently writes `logs\` inside its own folder (`dist\mobiCockpit\_internal\logs`),
which fails under Program Files, vanishes on every rebuild, and cannot be found by a player.

Steps:
1. **Logs go to user data when frozen.** In `cockpit/runner.py` (`make_parser`, the `--log-dir` default) use
   `%APPDATA%\mobiCockpit\logs` when `getattr(sys, "frozen", False)`; keep `<project>\logs` for source runs.
   Add a test in `tests/test_settings.py` (or a new test file, then list it in `AGENTS.md`) that the default
   resolves correctly for both cases (monkeypatch `sys.frozen`). Update the "Where things live" table in
   `AGENTS.md` and `README.md` (the "bug" wording goes away).
2. **Version number.** Add `__version__ = "0.1.0"` to `cockpit/__init__.py`; show it in the page header (small,
   dim), in the window title and the tray tooltip (`cockpit/app.py`), and in `/api/state` (so a bug report can
   quote it). Add a test.
3. **Player "start here" text.** Make `tools/build.ps1` copy a short `START-HERE.txt` (write it from the
   README: what it is, first run, tablet, where data and logs live, "unofficial, read-only, use at your own
   risk") into `dist\mobiCockpit\`; extend its safety check to expect it.
4. **Rebuild and verify.** Close the owner's exe first (ask them; never kill it yourself), build, then run the
   packaged exe with `--selftest` against a scratch settings dir: logs must appear under the scratch
   `%APPDATA%` equivalent, not under `_internal`; version visible; `START-HERE.txt` present. Use port 8751.
5. Run all five test files; update `docs/PROGRESS.md` (status, verified, open work: tick #1, keep #2 reduced
   to the rest), `AGENTS.md` if files/commands/locations changed, `docs/DECISIONS.md` if you chose between
   options. Ask the owner for the go-ahead to commit.

Acceptance: every test passes; the packaged exe writes all three logs to user data; the version shows in the
UI, window title and tray tooltip; `START-HERE.txt` ships; no CIG-derived data in the package (the build
check still passes).

Out of scope for this task (separate Next actions, in order after it): Settings panel (game folder, sound,
tablet access), then M8a pop-out windows, then the overlay (read CIG's overlay policy first). See "Open work".

## Current status

- **Date / HEAD:** 2026-12-01, `90e9a3a` plus the documentation overhaul commit that follows it.
- **Working tree:** clean after the doc commit. No remote; nothing pushed.
- **Tests (all must pass):** `tests/test_wire_and_stream.py` (6), `test_gamelog.py` (17),
  `test_settings.py` (9), `test_schema.py` (5), `test_docs.py` (4).
- **Running next to a live game:** yes, verified on LIVE 4.10.201.48085 (packaged exe on port 8750 and
  source on 8751 against the owner's game, in a Gladius with 2 active contracts and 19 loadout items).
- **Build:** `dist\mobiCockpit` (51.1 MB) is current as of `90e9a3a`; rebuild after UI/Python changes.

## What is built (milestone to commit)

| Item | Commit | One line |
|---|---|---|
| Telemetry dashboard (before the plan) | `cbf1f7b` | gRPC client, schema-less decode, classic card UI, logger, mock |
| M0 safety net | `cbf1f7b`, `f67f523` | local git |
| M1 Game.log reader | `b197915` | `LogTail`, parser, `GameTracker`, `State.game`, fixtures |
| M2 Missions card | `ae5a6b9` | active/finished contracts, Activity lines |
| M3 Loadout | `3aeff5d` | `AttachmentReceived` + `StoreItem`, local player only |
| M4 Zone feed + session summary | `f20992b` | HUD notices -> `game.zone` |
| M5 Per-card opacity | `172f746` | classic view slider, saved with the layout |
| M6 Native window (spike, tray) | `1c051c9`, `47f29fc` | pywebview + pystray; close hides to tray |
| D5 Server-side settings | `280ace1` | `/api/settings`, one-time localStorage import |
| M7 Packaging, first-run schema | `edf8ea6` | per-user `labels.json`, setup banner, `build.ps1` |
| Browser fallback, tablet access | `c48dc80` | WebView2 check, tray toggle, LAN guard, safer build |
| Tabbed layout | `0a3dace` | tabs, status strip, auto-switch, lock, deep links, 404 fix |
| Cockpit view redesign + tablet address | `90e9a3a` | rail, tile grids, contracts rail; one tablet URL |
| M8 pop-outs / overlay | not started | see Open work |

Measured: packaged exe page-ready 1.8-2.4 s; first-run extraction on the real exe 0.2 s (176 fields,
identical to the dev `labels.json`); the Flight tab fits a 1920x1080 monitor without scrolling.

## Verified vs not verified

**Verified live:** stream decode and vitals; ship instruments; gear/power/quantum changes; speed in m/s;
missions (complete, abandon, fail, logout-clear); loadout swap, store and respawn; zone notices;
window position restore on the second monitor; tray menu and close-to-tray; cockpit view at four
viewport sizes with live ship data; first-run extraction in the packaged exe with an empty data folder;
packaged exe with Python removed from PATH and an empty `%APPDATA%`; simulated missing WebView2.

**Not verified (do these when convenient):**
- Real **touch** use on the tablet (tabs, lock hold-to-unlock, scrolling), a real Wi-Fi load of
  `http://192.168.1.40:8750/`, and the Windows Firewall prompt on first LAN use.
- Alert banner and critical-vital flashing/alarm in the **new view** with real alerts (missile/hit
  warnings and low vitals were only forced in tests; audio loudness not heard by the owner).
- A real PC **without Python / WebView2** (only simulated), and the SmartScreen "unknown publisher" prompt.
- A game patch landing while the app runs (extraction is tested; the live reload only by reasoning).
- Taking off shoulders separately from arms; what an expired timed mission logs; layouts with very long
  ship or contract names; the manufacturer colours (hex values are our picks; Grey's Market missing).
- Export/Import round trip with the opacity values (code path unchanged).

## Open work (priority order)

1. **Packaged exe writes logs inside its own folder** (`dist\...\_internal\logs`): default log dir should be
   `%APPDATA%\mobiCockpit\logs` when frozen (unwritable under Program Files; also wiped by rebuilds).
2. **Release prep:** player-facing README / "start here", version number shown in the UI and tray, zip
   packaging, Settings panel (game folder, sound, tablet access) so nothing important is tray-only,
   clean-PC smoke test (owner), decide on code signing.
3. **M8a pop-out windows:** one tab per window (`/?tab=X&bare=1` exists), remembered position/size/on-top,
   tray entry and right-click on a tab. Disabled tray placeholder "Overlay edit / play mode (later)" exists.
4. **M8b game-screen overlay:** Borderless only; **first read CIG's current third-party overlay policy and
   record it in `docs/DECISIONS.md`**. Owner plays fullscreen, so this is last.
5. Per-device layouts for the classic view (layouts are shared by all devices, scaled by width).
6. Quality of life from the original ideas: an OBS-friendly stream view (`?tab=..&bare=1` is most of it),
   death/downed/respawn log from events (only seat events were tested), ship-specific tiles.

## Ideas (nothing claimed)

- Find out what the **COOL** light means (toggle coolers, heat the ship) and update `TELEMETRY.md`.
- Confirm HIT/PROX/MISL semantics once seen live (MISL major was only forced in tests).
- Per-ship profiles beyond layout. 3D ship models need a separate, permitted source (not from game
  files; rights risk) and are not planned.
- A one-click launcher/shortcut and README screenshots.

## Things that are easy to get wrong

Full list in `AGENTS.md` "Gotchas". The short version: missing field = 0 but `None` = no value; the
owner's app owns port 8750 (test on 8751, stop by port); never rebuild `dist\` while the exe runs; the exe
bundles `index.html` so UI changes need a rebuild; scrub and show fixtures before committing them;
heredoc escaping can inject control characters.

## History notes worth keeping

- 2026-12-01: studied a competing dashboard's files and screenshots for layout principles only (its own
  license forbids reuse); decision recorded in `DECISIONS.md`.
- 2026-12-01 incident: rebuilding `dist\` under a running exe half-deleted it ("Cannot find win-arm64"
  dialog). Fixed in `tools/build.ps1`; recorded in `AGENTS.md` Gotchas.
- A fixture bug class to remember: a stray control character (from escaping) once disabled the
  armistice zone regex; tests caught it. Check files for control characters after scripted edits.

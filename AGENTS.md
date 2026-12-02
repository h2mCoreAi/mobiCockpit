# AI Agent Onboarding: mobiCockpit

Canonical onboarding file for any AI agent (Claude, GPT, Cursor, ...) working on
this project. Read this first, then `docs/PROGRESS.md` (status, open work), then
only the docs relevant to your task. If any other file disagrees with this one,
this one wins.

## What it is

A **read-only** Star Citizen telemetry dashboard. It connects to the game's own
local gRPC telemetry server (`127.0.0.1:2942`), decodes the stream, and serves a
browser UI at `http://127.0.0.1:8750` with a ship cockpit view, an on-foot view,
alerts, an activity log and a persistent change log file.

- Owner is the only developer/tester and first user. "Works on the owner's PC
  next to a live game" is the bar for every change.
- **Separate from mobiOverlay** (the owner's UEX trade overlay, in the sibling
  folder `..\mobiOverlay`). That project promises "never touches the game, no
  telemetry"; this one deliberately reads the game's telemetry API, so it lives
  apart. Do not merge them or import code across.
- Target: **Star Citizen LIVE 4.10.x** only. The 5.0 PTU currently has the local
  telemetry server disabled, so PTU-only fields are out of scope.
- Not a git repository yet (no remote, nothing pushed).

## Hard rules

1. **Read-only, always.** The client calls only `TelemetryStream`. Never add code
   for `ListTriggerableActions` / `TriggerGameAction` or anything that sends
   input to the game. No keystrokes, no memory reads, no process injection.
2. **Never open or scan the running game process.** The only game file access is
   `tools/extract_schema.py` reading `StarCitizen.exe` **on disk**, read-only, in
   chunks, run by hand once per game patch. The one other allowed game file is
   `Game.log` (and `logbackups`): read-only, shared access, never write to it, never
   upload or paste it (it holds the player handle and item IDs). See `docs/DECISIONS.md`.
3. **Never force-kill Star Citizen or its launcher/anti-cheat.** Only stop
   mobiCockpit's own Python processes, by port (see "Running safely").
4. **Never leave a test instance running** next to the game. Stop it when done.
5. **No auth, so no `--lan` by default.** `--lan` (or the tray's "Tablet access") binds all interfaces with no
   login; the user must opt in. Default is `127.0.0.1` only; LAN mode refuses public-internet clients.
6. **Don't invent game logic.** Show what the API sends. Anything inferred (the
   manufacturer colors, what the COOL light means) must be labelled as a guess.
   Unknowns are listed in `docs/TELEMETRY.md`.
7. **Privacy:** `logs/telemetry.log` contains the player's aUEC balance and ship
   names. Don't paste log contents into external services without asking.
8. **No pushing anywhere** (there is no repo yet) without the owner's explicit OK.

## Quick commands (PowerShell, from the project folder)

```powershell
.venv\Scripts\python -m cockpit                  # real game on 127.0.0.1:2942, UI on :8750
.venv\Scripts\python -m cockpit --mock           # fake telemetry, no game needed
.venv\Scripts\python tests\test_wire_and_stream.py   # all tests (plain asserts, no framework)
powershell -File tools\build.ps1                # standalone app -> dist\mobiCockpit (needs requirements-window.txt)
.venv\Scripts\python tools\extract_schema.py "C:\Program Files\Roberts Space Industries\StarCitizen\LIVE\Bin64\StarCitizen.exe"
```

Options: `--port N`, `--log-dir DIR`, `--no-log`, `--lan`, `--target host:port`.
Dependencies: only `grpcio` (see `requirements.txt`); the venv is `.venv/`.

## Architecture (one data path)

```
game gRPC :2942 --client.py--> wire.py (schema-less decode) --> State --+--> web.py (SSE /events, /api/state) --> index.html
                                                                        +--> logger.py --> logs/telemetry.log
```

| File | Job |
|---|---|
| `cockpit/wire.py` | Protobuf wire-format decoder to a flat `{"path": value}` map (path = dotted field numbers, `[n]` for repeated). Uses schema types so floats decode correctly; FLT_MAX/NaN become `None`. Also an encoder for the mock/tests. |
| `cockpit/client.py` | The only gRPC code. Reconnects forever; sends an empty request to `TelemetryStream`. |
| `cockpit/state.py` | Thread-safe latest frame + fps + connection status + a deque of game **events** (field 5 is transient, so it is captured here, not in the browser). |
| `cockpit/web.py` | Stdlib `ThreadingHTTPServer`: `/` page, `/labels.json`, `/api/state`, `/events` (SSE). |
| `cockpit/logger.py` | Timestamped change log with dead-bands, 5 MB rotation (one `.1` backup). |
| `cockpit/gamelog.py` | Read-only `Game.log` tail (open-read-close), line parser, mission tracker -> `State.game`; writes `logs/missions.log`, `logs/unknown_events.log`. Args `--game-log`, `--no-gamelog`. Test: `tests/test_gamelog.py`. |
| `cockpit/schema.py` | Schema extraction from `StarCitizen.exe` on disk (read-only) + first-run `Setup`: per-user `labels.json` in `%APPDATA%\mobiCockpit`, refreshed when the game build changes. `tools/extract_schema.py` is a wrapper. Test: `tests/test_schema.py`. |
| `cockpit/settings.py` | Layouts/pins/labels/sound in `settings.json` (`%APPDATA%\mobiCockpit`), served at `/api/settings`; index.html falls back to localStorage without it. Test: `tests/test_settings.py`. |
| `cockpit/runner.py`, `cockpit/app.py` | Shared startup; `app.py` is the native window host (pywebview + tray, `python -m cockpit.app`, needs `requirements-window.txt`). |
| `cockpit/mock.py` | Fake gRPC server for UI work without the game. |
| `cockpit/static/index.html` | The whole UI: one file, vanilla JS/CSS, no build step, no CDN. |
| `cockpit/static/labels.json` | Generated schema map (field path -> name/type/enum). Gitignore-d, per game version. |
| `tools/extract_schema.py` | Pulls the embedded `.proto` out of `StarCitizen.exe` -> `labels.json` + `schema_dump.json`. |
| `tools/watch.py`, `tools/probe_reflection.py` | Debug helpers (change recorder; reflection probe, which the game does not support). |

## Key facts about the data (details in `docs/TELEMETRY.md`)

- The game **omits zero/false fields** (proto3). A missing key means 0/off on a
  live frame. A key present with `None` means "no value" (e.g. altitude in a hangar).
- The frame is a full snapshot ~17 times a second. Events (field 5) appear only on
  the frame where they happen.
- Enum names are in `labels.json` (`enum` map per path); never hard-code the numbers
  without checking it.
- Not available on LIVE: weapon fire/ammo/heat, quantum fuel, hull, shields level,
  location. Don't promise them.

## UI conventions (index.html)

- One `fields` object holds the latest frame; `onState()` runs every update and calls
  the `update*` functions. Cards are `.panel` elements with ids `p-*`.
- Cards are absolutely positioned on a 10 px grid inside `#board`; layouts are saved
  on the server (`/api/settings`; keys `layout-foot`, `layout-ship:<class_name>`),
  scale with window width (`_W`), and can be exported/imported.
- `.ship` cards show only in a vehicle, `.foot` cards only on foot (`body.in-ship`).
- Accent color = CSS var `--cyan`, overridden per manufacturer (`MFR` table, from the
  ship class-name prefix like `AEGS_`). The outer `#frame` border uses it too.
- Vitals use `vlevel()` colors; critical (<15%) plays a repeating alarm, click the
  vital to silence it for that episode. Ship warnings go to the Alerts card, which is
  invisible until an alert is active. Player vitals deliberately have **no popup**.
- Sound needs one click on the page (browser rule); the button says so until then.

## Running safely (agent testing)

- The owner usually has their own dashboard running on **port 8750**. Don't start a
  second one there. For tests use **`--port 8751`** (and `--log-dir` to a scratch
  folder), then stop it **by port**:
  ```powershell
  $c = Get-NetTCPConnection -LocalPort 8751 -State Listen; Stop-Process -Id $c.OwningProcess -Force
  ```
  Don't kill by command-line pattern: it matched the wrong processes once.
- Python edits (anything in `cockpit/*.py`) need the owner to restart their instance.
  `index.html` is read from disk on each request, so a browser refresh is enough.
- To look at the UI, use the built-in browser pane and set a wide viewport
  (`resize_window` 1500x950); reset it to `desktop` afterwards. Use `get_page_text` /
  JS (`fields`, `curKey`, ...) rather than only screenshots.
- To check what the game did, read `logs/telemetry.log` (the owner will say "check
  the log"). Format: `date time | schema.name | old -> new`, plus `# notes` and `EVENT` lines.

## Owner preferences

- **Short replies.** Lead with the result, skip recaps.
- The owner expects the agent to do the work (build, test, verify live), not to hand
  back instructions. Ask only when a choice is genuinely theirs.
- Be honest about what is verified vs guessed; say what was not tested.

## Where to read next

| Need | File |
|---|---|
| Status, open work, ideas | `docs/PROGRESS.md` |
| What to build next, in order | `docs/BUILD_PLAN.md` |
| API behaviour, field map, unknowns | `docs/TELEMETRY.md` |
| Why things are the way they are | `docs/DECISIONS.md` |
| End-user usage | `README.md` |

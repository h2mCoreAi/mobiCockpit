# mobiCockpit

> Working on this with an AI agent? Start with [`AGENTS.md`](AGENTS.md), then
> [`docs/PROGRESS.md`](docs/PROGRESS.md).

A **read-only** dashboard for Star Citizen's local telemetry stream. Separate
from mobiOverlay on purpose: mobiOverlay never touches the game, this app does
read the game's own local API.

Open it in a browser on the PC. It switches automatically between a **ship
cockpit** view and an **on-foot** view, color-codes your vitals, sounds an alarm
when one goes critical (click it to silence), and logs what happens. Cards can be
dragged and resized (Edit layout), with a separate layout saved per ship.

## Run

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m cockpit --mock      # fake data, no game needed
.venv\Scripts\python -m cockpit             # real game: 127.0.0.1:2942
.venv\Scripts\python -m cockpit --lan       # reachable from phone/tablet (no auth)
```

Then open http://127.0.0.1:8750.

## Design

- **Schema-light.** The game's `.proto` is embedded in `StarCitizen.exe` and can
  change every patch, so frames are decoded from the raw protobuf wire format
  into `path -> value` (path = field numbers, e.g. `6.1.1.1`). Real names come
  from the schema extracted by `tools/extract_schema.py`; any field can still be
  pinned from the Debug section. Layouts and pins are stored in the browser only.
- **Read-only by construction.** The client only calls `TelemetryStream`.
  There is no code for `ListTriggerableActions` / `TriggerGameAction`.
- **Local only by default.** `--lan` binds all interfaces with no
  authentication; use it only on a network you trust.

## Telemetry log

While running, changes are written to `logs/telemetry.log` (override with
`--log-dir`, disable with `--no-log`): one timestamped line per change with
schema names and enum values, an initial-state dump, game events, and
connect/disconnect notes. Noisy values (speed, heart rate...) are dead-banded.
The file rotates to `telemetry.log.1` at 5 MB.

## Field names

Run `tools/extract_schema.py "<path to StarCitizen.exe>"` once per game patch.
It reads the exe file on disk (read-only, never the running process), pulls out
the embedded telemetry schema and writes `cockpit/static/labels.json`. Without
it the dashboard still works but shows raw field numbers.

## Known limits of the game's API

- Weapon fire, ammo and heat are not reported: only powered/ready per weapon
  and countermeasure counts (tested in flight on 4.10 LIVE).
- Quantum fuel is not sent on LIVE; hull and shield levels were not seen.
- The COOL annunciator is the game's own cooler light. Its meaning is unknown:
  it reads "off" even with the coolers powered (seen on three ships). It is
  shown like the other lights; cooler power is on the Power card.
- Speed is m/s (confirmed against the in-game HUD).

## Status and unverified assumptions

- Verified live on LIVE 4.10.201.48085 (2026-11-29/30): the stream connects with
  an empty request; vitals and ship data (Constellation, Sabre, Cutlass) decode
  correctly using the schema's types.
- How the server gets enabled in-game is **not confirmed** here; the owner's
  build had it listening. proto3 omits zero values, so a missing field means 0.
- The telemetry API is unannounced and CIG may change or remove it, and its
  anti-cheat/ToS stance is unknown. Use at your own risk.
- Manufacturer colors are approximate. See `docs/PROGRESS.md` for what is and
  is not verified.

## Tests

```powershell
.venv\Scripts\python tests\test_wire_and_stream.py
```

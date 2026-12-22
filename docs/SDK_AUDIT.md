# Audit against CIG's official Telemetry SDK (2026-12-18)

**What was compared:** the protos of SDK 5.0.4 (game 5.0.0; Perforce changes 13359035 `api.proto`, 13267051 `types.proto`; reference copy in `local/sdk/5.0.4/`, untracked) against (a) the schema our app extracted from the owner's own `StarCitizen.exe` (build 5.0.205.33738, `%APPDATA%\mobiCockpit\labels.json`), (b) every field path the code uses, (c) the enum meanings the code hard-codes, (d) what `docs/TELEMETRY.md` and the page claim. The comparison script is `local/proto_compare.py` (untracked; rerun it after each SDK or game release: `.venv\Scripts\python local\proto_compare.py`, add `--used` for the path check).

## Result in one line
The official protos and the schema in the game's exe are **identical**: 243 of 243 fields, every name, type, repeated flag and every enum value. Nothing the app decodes is mislabelled.

## Checks that passed
- Field paths: the code names no path that is missing from the official schema.
- Annunciator states (1 nominal, 2 off, 3 and 4 minor, 5 and 6 major), event types (2 dead, 5 respawn, 6 downed), crew role (1 pilot, 2 gunner, 3 crew), locomotion and gear states match the official enums.
- Units: speed in m/s, heading in degrees 0 to 360, fuel and boost 0.0 to 1.0, altitude only near a planet (optional; the page already guards with `has()`), temperature in C, gravity in G, pressure in atmospheres.
- The Hangar rule (crew role pilot) and the ground vehicle inference are supported by the docs: crew role "Pilot, driver, or helmsman" and `seat_name` "Name of the seat the player occupies (only set when seated)".
- The app only calls `TelemetryStream` and never sends commands; display updates trigger nothing (licence section 4).

## Findings (what is wrong or stale)
1. **The app sent no passphrase** (fixed 2026-12-18, `cockpit/passphrase.py`, not yet released).
2. **Stale claim, page and docs (fixed 2026-12-18: the Debug tab note now says the game never reports player counts, and that with Game Telemetry Debug Info on the stream also carries ping, packet loss and server fps, which the card does not show yet):** "The game does not report server fps, player counts or ping" (Debug tab server card) and "No server name, shard, region, server or client fps, ping, packet loss" (TELEMETRY.md). On 5.0 `game.debug` carries fps, frame times, VRAM, ping, packet loss, server fps, hitch count, shard id and name and universe time, but only while `server.game.telemetry.debug.displayinfo` is on (the owner's user.cfg has it on). Player counts are still not sent. TELEMETRY.md is marked superseded. Not seen live (the app was offline when this was written).
3. **Packed repeated floats were decoded as a hex string** (fixed 2026-12-18 in `wire.flatten`: with the schema type float or double a packed field now gives one value per item, `3.2.10.2[0]` to `[3]`, or the plain path for a single value; tested in `tests/test_wire_and_stream.py`); before, it was not a list: `vehicle.state.shields.faces` (path 3.2.10.2) arrives packed in proto3, and `wire.flatten` returns e.g. `'0000803f0000003f...'`. The app does not use shields yet, so nothing was wrong in use (found with a hand-built frame).
4. **Ground vehicles:** the schema has `VEHICLE_TYPE_GROUND` and the docs say the vehicle block is present "when controlling a vehicle", yet a Cyclone and an Ursa (5.0.205) send none. Either ground vehicles are not wired yet or it is a game bug; our seat-name inference stays.
5. **Doc frame rate:** the official default is 20 frames/s (50 ms), configurable (`stream.interval.ms`); our notes say about 17 (4.10).

## Official data the app does not use (items 1 to 4 below were built on 2026-12-18, owner "do 4-7": location in the Zone tile and chips, game.debug figures and shard name on the Server card, the tracked contract at the top of Active contracts, seat mode in the Status card; the rest is still open)
- `actor.state.location`: hierarchy (system, planet, moon, place), jurisdiction, armistice zone. The Zone card now relies on HUD notices in `Game.log`.
- `actor.state.tracked_contract` (title, giver, current objective text, objectives done and total, end time) and `crime_stat`, `player_name`, `operator_mode` (inactive, flight, combat, turret, missile, scanning, mining, quantum navigation, refuel, salvage).
- `vehicle.state.shields` (level, per-face), `health` (hull ratio), `master_mode` (NAV, SCM, stealth, spooled), `quantum_travel` (state, spool, calibration, destination, ETA, distance left), `type`.
- `game.state` (front end, loading, in game), `menu_open`, `game_mode`, and the debug block of finding 2.
- `weapons` per-weapon names, powered, ready to fire, in preset; most weapon and flight settings (`Availability` pairs).
- Header `sequence`: "if it stops rising the stream is frozen" is a better freeze detector than our connected flag.

## Needs the real game to confirm
Whether the stream connects once the passphrase is set; that `game.debug` arrives with the owner's settings; the shield `faces` order (front, back, left, right per the docs); ground vehicle data after a game patch.

## Licence points (see TELEMETRY.md and PROGRESS.md "For the owner to decide")
Accept the SDK terms; the text pack writes a game file; `Game.log` is not a designated interface.

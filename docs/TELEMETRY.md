# Telemetry API notes

Everything here was observed on **Star Citizen LIVE 4.10.3 (StarCitizen.exe file
version 4.10.201.48085)**, mostly on 2026-11-29/30 with the owner flying a
Constellation Mk5 Centaurus, an Aegis Sabre and a Drake Cutlass Red. The API is
**unannounced by CIG and undocumented**; I found no official documentation. It may
change or vanish in any patch. Mark anything not verified live as a guess.

## Connection

- gRPC, plaintext (no TLS, no auth). **Port: `127.0.0.1:50051` on LIVE 4.10 (found 2026-12-02 from the game's listening ports); earlier
  builds used `2942`.** The app tries both (`--target 127.0.0.1:50051,127.0.0.1:2942`, a comma list tried in turn). If it shows offline
  while the game runs, list the game's loopback listeners: `Get-NetTCPConnection -OwningProcess (Get-Process StarCitizen).Id -State Listen`.
- Service `sc.game.telemetry.v1.GameTelemetryService`, method
  `/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream`: server-streaming, empty
  request, ~17 frames/s, response type `.sc.game.telemetry.v1.TelemetryStreamResponse`.
- **No gRPC reflection** (probed: UNIMPLEMENTED). The schema is embedded in
  `StarCitizen.exe` as `sc/game/telemetry/v1/types.proto` and `api.proto`.
- Enabling the server is not documented by us: the owner's install already had it
  listening. Community reports vary (env var `GRPC_CLIENT_SERVER_ENABLED=true`, or
  `user.cfg`); don't rely on either. The 5.0 PTU (build 5.0.202.35026) reportedly
  turned the server off.
- `TriggerGameAction` / `ListTriggerableActions` exist only on 5.0; this project never uses them.

## Getting the schema

`tools/extract_schema.py <exe>` scans the exe file for `sc/game/telemetry/` descriptor
blobs, parses them with our own wire parser (no protobuf library) and writes
`cockpit/static/labels.json` (path -> `{name, type, enum, repeated}`) and
`schema_dump.json`. Re-run after each game patch; "other versions may add, remove or
change fields". 176 labelled paths on 4.10.201.48085. Prior art: `Purzifal/sc_make_proto`
(does the same thing; GPL-3.0, we did not copy its code).

## Decoding rules (hard-won)

- Frames are **full snapshots**; the decoded map has ~95 fields in a ship, fewer on foot.
- proto3 drops zero values: a **missing key = 0 / false / enum 0** while the frame is live.
  The UI treats missing as 0 for speed, vertical speed, G, radiation, etc.
- A float that is **FLT_MAX (0x7F7FFFFF) or NaN** means "no value" (altitude when landed
  in a hangar). `wire.py` decodes it as `None` when the schema type is `float`.
- Guessing float vs int from raw bits is wrong for tiny floats (a speed of 0.0006 looks
  like an integer). Always decode with schema types (`types` argument).
- Repeated fields are `path[n]`; a single element has **no index** (`4.4.1`, not `4.4[0].1`).
- **Events (field 5) are transient**: present only on the frame where the event happens.
  `State.update()` captures them into a deque; the browser reads `events` from the snapshot.

## Field map (paths are field numbers; names are from the schema)

Verified live unless marked.

| Path | Meaning |
|---|---|
| `3.2.1` / `3.2.2` / `3.2.3` / `3.2.4` | vehicle name (with entity id) / class_name (`AEGS_Sabre`) / manufacturer (**usually absent**) / type enum |
| `3.2.5` | lights_enabled |
| `3.2.7.1..10` | status lights (annunciators): PWR, WPN, THR, SHLD, COOL, QDRV, RADR, PROX, HIT, MISL. Enum: 1 nominal, 2 off, 3 minor flashing, 4 minor on, 5 major flashing, 6 major on |
| `3.2.8.1.1/2/3` | is_landed / gear (1 retracted, 2 deploying, 3 deployed, 4 retracting) / vtol |
| `3.2.8.2.N.1/.2` | IFCS settings as enabled/active pairs: 1 coupled, 2 ESP, 3 gravity comp, 4 G-safe, 5 cruise, 7 speed limiter, 8 prox assist, 9 landing assist, 10 stability, 11 core, 16 wind comp |
| `3.2.8.3.1` speed (**m/s**, confirmed) | `.2` hydrogen_fuel (0-1), `.3` quantum_fuel (**absent on LIVE**), `.4.1/.4.2` G current/max, `.5.1/.3` boost engaged / reserves, `.6` altitude, `.7` radar_altitude, `.8` vertical speed, `.9` atmospheric density, `.10` heading (deg) |
| `3.2.9.1..9` | power: powerplants, engines, weapons, coolers, life support, gravity gen, sensors, shield generators, shield emitters (booleans) |
| `4.4[].1..4` | weapon: name, is_powered, ready_to_fire, in preset |
| `4.5[].1/.2` | countermeasure type (1 decoy, 2 noise) / amount |
| `5.1.1` | game event type: 1 spawn, 2 dead, 3 enter seat, 4 leave seat, 5 respawn, 6 downed |
| `6.1.1..5` | gauges (`.1` current, `.2` max): health, oxygen, hunger, thirst, body temperature |
| `6.1.7/8/9/10` | heart rate / gravity / pressure / intoxication |
| `6.2.1/2/3/4` | locomotion (1 on foot, 2 EVA, 3 seated) / crew role (1 pilot, 2 gunner, 3 crew) / seat name / **uec_balance** |
| `6.3.1/2/3` | external temperature / ambient radiation / breathable atmosphere |
| `7.*`, `8.*` | force feedback, turret (light amplification); present in schema, unused by the UI |

Hunger/thirst current values are 0-100; oxygen and others use their own `max` (oxygen max was 1).

## Behaviour observed

- Gear retract/deploy, quantum spool, shield and power toggles all show up promptly.
- **Quantum spool turns the shields off**: QDRV goes nominal, SHLD goes off, shield
  generators/emitters power off; the reverse when the spool ends.
- THR flashes major briefly when gear moves.
- Landed on a pad: speed ~0, altitude is `None`, radar altitude small.

## Limits (not exposed on LIVE)

Weapon fire, ammo and heat; quantum fuel and jump progress; hull and shield levels;
player/ship coordinates and location; kill feed; economy/prices; targeted ship;
power pip counts. Don't build features that need them.

## Open questions

- **What the COOL light means.** It reads `off` (2) even with coolers powered, on three
  different ships. Guess: a fault/load light (overheat or cooler failure) that stays dark
  normally. Test idea: record while toggling coolers and while heating the ship.
- Whether HIT/PROX/MISL non-nominal states are warnings the way we label them (we assume
  yes; MISL major was never seen live, only forced in tests).
- Whether the manufacturer field (`3.2.3`) is ever filled (it was empty on all ships seen).
- Quantum fuel/hull/shield levels may appear on later patches or the PTU.

## What the telemetry does not contain (checked 2026-12-03)

No server name, shard, region, server or client fps, ping, packet loss or population. The schema (176 fields in
`sc.game.telemetry.v1`) has only `vehicle`, `weapons`, `events`, `actor`, `force_feedback` and `turret`, and one RPC
(`TelemetryStream`). The ~17 frames per second are the stream rate, not the game's frame rate. Server and connection facts come from
`Game.log`, see `docs/GAMELOG.md` "Server and connection".

## Audit for the MFD panels (2026-12-13, one ship, about 6 minutes, LIVE 4.10.201.48085)

A recorder polled the running app twice a second while the owner flew an Aegis Vanguard Sentinel (723 samples; the owner also spent 440 samples on foot). It counted, per field, how many frames carried it and the distinct values. **Only one ship was flown, so a field missing here is not proven missing everywhere.** Raw numbers stayed out of the repo (they hold item ids).

**Moves (live data):** speed, vertical speed, altitude, radar altitude, atmospheric density, heading, G current and max, hydrogen, boost reserves and **boost output** (`3.2.8.3.5.2`, 0.23 to 1.0 while boosting; the MFD did not show it before), all annunciators except PWR/COOL/HIT/MISL (those stayed constant on this ship: PWR, HIT and MISL nominal, COOL off), gear (all four states seen), `vtol` (stayed deployed), `is_landed` (a few frames), **weapons `preset_index` (`4.2`, values 1, 2 and 4; zero is omitted)**, the weapon list (the order and the item names change when the preset changes).

**Constant on this ship (true or nominal all along, so unproven as live signals):** all IFCS enabled/active pairs (coupled, ESP, gravity comp, G-safe is absent, speed limiter, prox assist, stability, core, wind comp, command behaviour), the advanced-HUD settings (`3.2.8.2.12` to `.15`), power (every group on; gravity generators never on), `precision_lines`, every weapon powered, ready and in the preset, countermeasures (decoy 48, noise 5, unchanged: no launch was tried).

**Never seen at all:** doors (`3.2.6.*`), transformation (`3.2.8.1.4`), the preset name (`4.3`), force feedback (`7.*`, including gunfire and stick shaker) and turret (`8.*`). A Vanguard has no doors or transformation in the data; the owner did not sit in a turret, and force feedback may need a force-feedback device. **Seen only a moment:** lights enabled (2 frames), light amplification (2 frames), gimbals locked (on foot, 1 frame). On foot the weapons list (`4.4`) and countermeasure type still arrive from the last ship; the page already ignores vehicle data when not in a ship.

**Consequences for the MFD:** the Doors, Door lock and Transform cells stay conditional (they appear only when the game sends them). Added to the MFD (and the Weapons header on the Flight tab): boost output on the Flight data panel, and "Preset N" in the Weapons header when there is no preset name. Nothing in the data says a weapon fired or is hot: ready-to-fire stayed true. Still to audit: a second ship with doors, a ship with a VTOL or transformation, a turret seat, a ground vehicle or boat, firing weapons, launching countermeasures, and a quantum spool.

## Audit round 2, read from the log (2026-12-13, five ships, LIVE 4.10.201.48085)

Method: `tools/audit_log.py` over the app's `telemetry.log` (the owner flew a Constellation Centaurus for about 10 minutes, after earlier time in a Vanguard Sentinel, a Cutlass Red and a Freelancer). Conclusions only; the output holds item ids.

**Moves on the Centaurus:** everything round 1 saw, plus the IFCS pairs coupled and ESP (toggled, `active` and `enabled` both change), `ifcs_stability.active` and `ifcs_wind_compensation.active` (appear and vanish), `vtol` (all four states), `is_landed`, `lights_enabled`, `boost.engaged`, `boost.output` and `boost.reserves`, all power groups (they drop out of the frame when off, seen as `(none)`), the annunciators including **PROX major on** (a real proximity warning, seen once for 3 s, then nominal), `weapons.settings` (gimbals locked, precision lines, staggered fire, fading pips), and **`ready_to_fire` per weapon, which flips off and on 40 times** (round 1 saw it constant; what drives it is not known: it may follow power, heat or the seat, so label it as the game's own word). Seat events (enter and leave) arrive as `events`.

**Never in the log on any ship flown (so not proven to exist on LIVE):** doors (`open_state`, `lock_state`), transformation, `preset_index` and `preset_name` (round 1 saw the index on the Vanguard only through the live page; the log did not carry it on the Centaurus), cruise mode, G-safe and the `proximity_assist.active` and `landing.active` halves, quantum fuel, `boost.critical`, gravity generators power, manufacturer, light amplification (flight and turret), `fallback_convergence_distance`, `magnified_ui`, lag and single pips, force feedback (gunfire, stick shaker, all axes) and turret. Countermeasure counts never dropped (no launch happened). Not covered by any flight yet: a turret seat, a ground vehicle or boat, a ship with doors or transformation, firing, a quantum spool, a countermeasure launch.

**Consequences:** the MFD keeps Doors, Transform, cruise and G-safe cells conditional. Nothing in the data says a weapon fired or is hot. Method for later audits: `.venv\Scripts\python tools\audit_log.py --since "<time>" --ship <name>`; nobody has to fly to order any more, any flight leaves the evidence.

## Ground vehicles send no vehicle data (2026-12-13, 5.0, an Ursa Rover and a Cyclone)

**But the actor block names the seat (seen 2026-12-17 in a Cyclone):** `6.2.1` = 3 (seated), `6.2.2` = 1 (pilot) and `6.2.3` = `TMBL_Cyclone_SCItem_Seat_Driver_<id>`. The vehicle class is the part before `_SCItem_Seat` (`gamelog.seat_vehicle`, an inference from the seat's name, checked on one vehicle). It is used for the maker colours, the Hangar and the Server card only; `in_ship` / `inShipNow` still read 3.2.x, so a ground vehicle is still "on foot" for the tabs and the HUD layout.

Read with `tools/audit_log.py` from the log. While the owner sat in the driver seat of a Cyclone (about 90 s, driven) and in two seats of an Ursa Rover, the stream carried **no `vehicle` block at all**: no type, class name, speed, altitude, heading, lights, power, annunciators or IFCS. Only these changed: `actor.state.locomotion` (on foot to seated), `actor.state.seat_name` (an internal item name such as `TMBL_Cyclone_SCItem_Seat_Driver_<id>`, so the vehicle's maker and model are readable from it), `actor.state.crew_role` (pilot, then crew in a co-pilot seat), the enter and leave seat events, `weapons.settings.*` (gimbals, staggered fire, precision lines, fading pips) and `weapons.countermeasures.type` (decoy and noise listed with no amounts). The Ursa also listed two weapons (name, powered, ready, in preset) that behaved like a ship's. So a Ground tab has no speed or state to show; the one ground-specific fact is which vehicle you sit in. Hover vehicles (GRAVLEV) and boats were not tried and may differ.

## Countermeasure burst size (2026-12-14)

The schema has only `weapons.countermeasures.type` and `.amount` (a count): no burst size, no launch event. The page works the burst out from the count falling (`cmTrack` in `index.html`: drops within 900 ms are one launch, a rise or a ship change is ignored) and labels it as worked out. **Not yet verified on the live game:** that the count falls once per launch rather than per frame, how a burst of several arrives (one frame or staggered), and whether a launch can be too slow for the 900 ms window. Check with `tools/audit_log.py` (the amount lines carry the count) after launching bursts of different sizes.

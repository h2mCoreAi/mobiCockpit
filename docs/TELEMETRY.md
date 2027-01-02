# Telemetry API notes

Everything here was observed on **Star Citizen LIVE 4.10.3 (StarCitizen.exe file
version 4.10.201.48085)**, mostly on 2026-11-29/30 with the owner flying a
Constellation Mk5 Centaurus, an Aegis Sabre and a Drake Cutlass Red; later additions name
their build. CIG has documented the API since game 5.0 (next section), but it may still
change or vanish in any patch. Mark anything not verified live as a guess.

## Official documentation (CIG, read 2026-12-18)

CIG published the Star Citizen SDK for game release 5.0.0 (SDK **5.0.4**, the only release so far): https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/
Pages: Overview, Telemetry API (`/telemetry/`), Downloads (`/download/`), API reference (`/api/`, package `sc.game.telemetry.v1`). The SDK zip holds the Telemetry Viewer (open source, a reference implementation), the proto files and docs; CIG's repositories are at https://github.com/cig-oss. **Local reference copy (downloaded 2026-12-18 with the owner's OK, 4 MB):** `local/sdk/5.0.4/starcitizen-sdk-sc-5.0.4.zip`, extracted beside it in `local/sdk/5.0.4/extracted/` (the `local/` folder is untracked and git-ignored, so it never ships and needs no re-download). SHA-256 of the zip `691f7e2c90d028431185fb01b2addba3d6f8c2f1b532f5392441d4b4dbefdfbc`, from https://github.com/cig-oss/starcitizen-sdk/releases/download/sc-5.0.4/starcitizen-sdk-sc-5.0.4.zip . The protos are `crates/sc-telemetry-proto/proto/sc/game/telemetry/v1/api.proto` and `types.proto` (Perforce changes 13359035 and 13267051); the Viewer and client are Rust crates; `docs/` holds `telemetry-service.md` and `telemetry-viewer.md`. Read it for reference only: nothing from it is copied into this repo or the package. It is licensed under the "Star Citizen Developer Terms and Licence" (its `LICENSE`): free, non-commercial, Star Citizen only, include the licence and notices with any copy.

**The licence's developer terms (sections 4 and 5, for tools that connect to the game; the text, not legal advice):** accept before integrating (18+); use only interfaces CIG designates; "the player controls each action" and only documented commands the player deliberately initiates may be sent, and a display update from telemetry must never trigger a gameplay action; do not automate gameplay, "change game files or game state directly", intercept communications or access hidden or other players' data; before installation explain what the tool does, its limits and how it uses data, with a support and privacy contact; keep telemetry on the player's device and local peripherals; no fees, advertising or paywalls, voluntary donations only under conditions; say the project is independent and not endorsed by RSI or CIG.

What it says that matters here (the page, not our observation):
- **Port and passphrase:** the game hosts gRPC on `127.0.0.1:2942` once the service is on. **Every call must send the passphrase** in the gRPC metadata entry `authorization: Bearer <passphrase>` (Bearer is case-sensitive). Wrong or missing: `UNAUTHENTICATED`; a burst of wrong ones: `RESOURCE_EXHAUSTED` for up to a second; no passphrase made yet: `UNAVAILABLE`. A new passphrase (Options, Comms, FOIP, VR & Head Tracking, "New Game Telemetry Passphrase") closes open streams with `UNAUTHENTICATED`; the app must then ask for the new one, a retry with the old one fails. The connection is not encrypted (warning for LAN use).
- **Switches (user.cfg or Options):** `server.game.telemetry.enabled` (the service, off by default), `.passphrase` (up to 128 printable ASCII characters; empty means the game makes one and saves it in the player's profile), `.stream.interval.ms` (default 50 ms = 20 frames/s), `.debug.displayinfo` (adds `game.debug`, refreshed once a second), `.trigger.actions.enabled` ("Game Telemetry Actions", off by default). "Local Services Access: Local Only" restricts to this computer.
- **Methods:** `TelemetryStream`, `ListTriggerableActions`, `TriggerGameAction` (by name, with optional `hold_ms` up to 10 s for holdable actions; heavily rate limited; works only while the player has Game Telemetry Actions on; the list excludes combat actions). The app uses the two action calls only for the opt-in ship and on-foot buttons (AGENTS.md rule 1, `cockpit/actions.py`, since 2026-12-19), never with `hold_ms`.
- **Frame parts:** header (sequence number, game time), game (always, also in menus), actor (a local player exists), vehicle ("seated at a vehicle's controls"; the API page says "present when controlling a vehicle"), weapons, turret, events, force_feedback ("not filled yet"). A frame without actor means no player yet, not a lost connection; if the header sequence stops rising the stream is frozen. The tracked contract is sent in full once per revision: keep the last details until the revision changes. What is filled depends on locomotion (on foot, EVA, seated).
- **Compatibility:** "subject to change; no guarantee of backward compatibility between game releases". Use the protos of the players' game release; regenerate and check the API reference on each release.
- **Acceptable use:** hardware integration and companion apps and devices; not to automate gameplay, gain an unfair advantage, abuse the game or players, or hack it. Matches our read-only default.

Differences from what this file observed on 4.10 (below): plaintext and no auth, port 50051, about 17 frames/s. On **5.0.205.33738 (built 2026-12-18) the stream answers `UNAUTHENTICATED`** to the app, which sends no passphrase (seen the same day: status "stream ended: UNAUTHENTICATED").

## Connection

- gRPC, plaintext (no TLS, no auth). **Port: `127.0.0.1:50051` on LIVE 4.10 (found 2026-12-02 from the game's listening ports); earlier
  builds used `2942`.** The app tries both, 2942 first since 5.0 (`--target 127.0.0.1:2942,127.0.0.1:50051`, a comma list tried in turn). If it shows offline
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
- `TriggerGameAction` / `ListTriggerableActions` exist only on 5.0. Since 2026-12-19 the app uses them for the opt-in ship buttons only (`cockpit/actions.py`, AGENTS rule 1 exception): a plain tap by action name, never `hold_ms`. Probed read-only on the owner's 5.0.205 game: the list returns 191 actions (categories player, seat_general, spaceship_* and so on; emotes exist but are not offered), among them the on-foot `toggleEquipHelmet`, `toggle_flashlight`, `visor_wipe`, `mobiglas` and `v_starmap` (re-probed live 2026-12-19; none of them has a state in the telemetry), none for countermeasures, missiles or weapon fire (the game leaves combat out), so a dashboard cannot launch decoys. A press needs the game option Game Telemetry Actions (`server.game.telemetry.trigger.actions.enabled`). Status codes: 1 ok, 2 unknown action, 3 map inactive, 4 rate limited, 5 failed, 6 hold not allowed, 7 filtered.
- **Vehicle state paths the Flight tab reads (field `3.2`, from the SDK's `VehicleState`; not every one has been seen on a live ship):** shields `3.2.10` (`.1` level, `.2` packed faces front/back/left/right), hull health `3.2.11` (one ratio; there are no armour values), master mode `3.2.12` (`.1` 1 NAV, 2 SCM, 3 stealth; `.2` spooled, omitted when false), quantum travel `3.2.13`, annunciators `3.2.7.N` (1 PWR, 2 WPN, 3 THR, 4 SHLD, 5 COOL, 6 QDRV, 7 RADR, 8 PROX, 9 HIT, 10 MISL; 1 nominal, 2 off, 3/5 flashing, 4/6 on), power `3.2.9.1-9`, flight state `3.2.8.1` (landed, gear, VTOL, transformation), flight-computer settings `3.2.8.2.N` (`.1` available, `.2` active), instruments `3.2.8.3`, lights `3.2.5`, doors `3.2.6`, weapon settings `4.1.N`, weapons `4.4[]`, countermeasures `4.5[]`, seat mode `6.2.5`.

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
- **A ship without power can report `powerplants`, `weapons` and `coolers` as on** (live, a Constellation just spawned, 2026-12-31; PWR lamp nominal, WPN and THR lamps off). Engines, life support, sensors and shields were missing and came on with the U key. After All power off the power plants and coolers do go off, `weapons` stays on. `shipPower` in `index.html` is the test to use.
- **Taps the game answers with OK and does nothing about** (live, a Constellation, 2026-12-31): `v_ifcs_toggle_esp` (also in SCM), `v_ifcs_stability_toggle`, `v_ifcs_proximity_assist_toggle`, `v_toggle_all_doorlocks`; `v_light_amplification_toggle` changed nothing in the telemetry. The separate on and off actions of stability, proximity assist and the door locks are answered with OK and change nothing either (NAV mode, thrusters on and off). `v_vtol_toggle` needs the thrusters: with them on it deployed in 1.6 s and came back. The Centaurus has no night vision (owner). For coupled, G-safe and the limiter `enabled` goes away together with `active`.
- **On foot actions that work** (live, 2027-01-01, owner): `toggle_flashlight`, `emote_wave`, `toggleEquipHelmet` (both ways). Also answered ok and reported as working together: `emote_salute`, `emote_point`, `emote_agree`, `emote_disagree`, `visor_wipe`.
- **Combat key presses** (live, a Constellation Centaurus, SCM, 2027-01-01, owner): F5, F6, F7, F8 (power), T and Left Alt + T (target in view, unlock) work. R (`v_target_cycle_subitem_fwd`) changed nothing visible, from the Deck or the keyboard; why is not known. G and Left Alt + G (missile count) were sent without missiles aboard: effect not seen.
- **Tracked contract (`6.2.7.2`), live 2027-01-01:** `.1` is the contract definition's id (the `contractDefinitionId` of `CreateMarker` in `Game.log`), not the mission's id, and `.2` is the title with the text pack's tags but without the `<EM4>` markup. `ctMine` in the page matches on that.
- **Lining up a jump** (live log, five jumps, 2027-01-01): `calibration_ratio` is there exactly while the nose is on a jump target, also while the drive still spools, and goes when the nose drifts off; `state` 3 (aligning) comes only after the player engages and lasts about 0.4 to 0.8 s before traveling.
- **The quantum state says `idle` while the drive spools** (live, a Constellation, 2026-12-31): in NAV mode `spool_ratio` (`3.2.13.2`) went 0, 0.51, 1 in about 10 s with `state` 2 all along, and vanished on the change to SCM. With a target lined up `calibration_ratio` (`3.2.13.3`) then went 0 to 1 in about 8 s and vanished when the nose left it, still with `state` 2 and no destination: calibration 1 is the sign that the jump is ready. **Countermeasures (live, the same evening):** a press of the key launches outside armistice only; one launch of a burst of 3 came as three falls of 1, about 0.1 s apart.
- **Quantum spool turns the shields off**: QDRV goes nominal, SHLD goes off, shield
  generators/emitters power off; the reverse when the spool ends.
- THR flashes major briefly when gear moves.
- Landed on a pad: speed ~0, altitude is `None`, radar altitude small.

## Limits (not exposed on LIVE)

Weapon fire, ammo and heat; quantum fuel and jump progress; hull and shield levels;
player/ship coordinates and location; kill feed; economy/prices; targeted ship;
power pip counts. Don't build features that need them.

## Open questions

- **What the COOL light means.** It reads `off` (2) even with coolers powered, on five
  different ships, about 36 minutes in all (logs to 2026-12-24); it never had another value, also not while
  coolers were switched on and off. The SDK says only "Cooling system" and calls the enum's off "System powered off",
  so the game may simply not feed it. Older guess: a fault light (overheat or cooler failure). Test idea: heat the
  ship or lose a cooler, and compare with the lamp in the ship's own MFD.
- Whether HIT/PROX/MISL non-nominal states are warnings the way we label them (we assume
  yes; MISL major was never seen live, only forced in tests).
- Whether the manufacturer field (`3.2.3`) is ever filled (it was empty on all ships seen).
- **Radar altitude sentinel (seen 2026-12-25):** `3.2.8.3.7` read real heights of a few metres, then `5.75e10`, then real heights again, in one flight. That value is not a height. The app treats a radar reading above 250 km as no reading and falls back to sea-level altitude.
- Quantum fuel/hull/shield levels may appear on later patches or the PTU.

## What the telemetry does not contain (checked 2026-12-03 on 4.10; OUT OF DATE for 5.0, see `docs/SDK_AUDIT.md`)

**Superseded on 5.0:** CIG's protos (243 fields) add `game` (session state, pause menu, game mode, and with debug info on: fps, frame times, VRAM, ping, packet loss, server fps, shard id and name, universe time), `actor.state.location` (system, planet, moon, place, jurisdiction, armistice zone), the tracked contract, `crime_stat`, `player_name`, `operator_mode`, vehicle shields, health, master mode and quantum travel. The paragraph below was true of 4.10 only.

No server name, shard, region, server or client fps, ping, packet loss or population. The schema (176 fields in
`sc.game.telemetry.v1`) has only `vehicle`, `weapons`, `events`, `actor`, `force_feedback` and `turret`, and one RPC
(`TelemetryStream`). The ~17 frames per second are the stream rate, not the game's frame rate. Server and connection facts come from
`Game.log`, see `docs/GAMELOG.md` "Server and connection".

## Audit for the MFD panels (2026-12-13, one ship, about 6 minutes, LIVE 4.10.201.48085)

A recorder polled the running app twice a second while the owner flew an Aegis Vanguard Sentinel (723 samples; the owner also spent 440 samples on foot). It counted, per field, how many frames carried it and the distinct values. **Only one ship was flown, so a field missing here is not proven missing everywhere.** Raw numbers stayed out of the repo (they hold item ids).

**Hydrogen can be missing altogether** (2026-12-22, Cutlass Red, full tank: every other flight reading came, no `3.2.8.3.2`). A zero is also left out, so `state.py` reads a missing level as 0 only when that ship class last sent 5 % or less (seen later that day: the same ship reported 83 %, falling as it flew).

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

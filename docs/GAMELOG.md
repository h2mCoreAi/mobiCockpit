# Game.log reference (what the parser relies on)

Everything here was observed on **LIVE 4.10.x** (log from 2026-12-02) on the owner's PC. The
format has no public spec and can change per patch: tags are the contract, free text is not.
Code: `cockpit/gamelog.py`. Tests: `tests/test_gamelog.py` with scrubbed fixtures in
`tests/fixtures/`. Rules for touching the file: `docs/HANDBOOK.md` rule 2 (read-only, shared access,
never write, never upload or paste it: it holds the player handle and item ids).

## File lifecycle

- Path (owner): `C:\Program Files\Roberts Space Industries\StarCitizen\LIVE\Game.log`; older logs in
  `LIVE\logbackups\`. The game renames the old file into `logbackups` at start and writes a new one,
  so **never keep the file open**: `LogTail` opens, seeks to its offset, reads to EOF and closes on
  every poll (0.5 s; 5 s while the file is missing).
- A new log is detected when the file is shorter than the offset or its first two lines change
  (`BackupNameAttachment=...`, `Log started on ...`). The tracker then clears active missions.
- A log is 3-4 MB after a few hours. The whole file is replayed from byte 0 on start; events
  replayed during that first pass are flagged `hist` and never raise alerts or Activity lines.

## Entry shape

```
<2026-12-02T01:15:37.742Z> [Notice] <EndMission> Ending mission for player. MissionId[...] ... [Team_MissionFeatures][Missions]
```

- Timestamp (UTC), optional `[Level]`, then `<Tag>`; the trailing `[Team_X][Category]` groups are
  informational. About 345 lines per session start have **no** timestamp (stack dumps, `Components:`
  blocks): they belong to the previous entry and are appended to it.
- **Multi-line notifications:** a `SHUDEvent_OnNotification ... Added notification "text` whose text
  contains a newline continues on the next line, and *that line is timestamped too*
  (`<ts> : " [13] to queue. ... MissionId: [...]`). `LogTail` joins lines until `to queue` appears.
  (The plan's "a line not starting with `<20` continues" rule is wrong for these.)

## Session markers

| Line | Meaning |
|---|---|
| `Requesting game mode Frontend_Main/SC_Frontend` | going to the main menu (logout / start) |
| `Loading GameModeRecord='SC_Default' ...` | entering the persistent universe (in game) |
| `<Channel Connection Complete> ... gamerules="SC_Frontend"/"SC_Default" hostType="Replicant" ... nickname="..."` | also marks menu/game, and is where the **local player's nickname** comes from (used only to filter other players' events; never published) |

A transition into the menu clears the loadout, the zone and every active mission
(`cleared_by_logout`, never failed/abandoned).

## Missions (tracker: `GameTracker`)

All carry the mission GUID. Zero GUID `00000000-...` means "not a mission".

| Line | Use |
|---|---|
| `SHUDEvent_OnNotification ... "Contract Accepted:  <title> <EM4>[100 Rep] [BP]*</EM4>: "` | start; title and rep. `[BP]` meaning is **unconfirmed** (shown as "BP?") |
| same, `"New Objective: <text>: "` with `ObjectiveId: [...]` | objective text |
| same, `"Objective Complete: <text>"` (multi-line) | objective done |
| same, `"Contract Complete:"` / `"Contract Failed:"` | notifications only; status comes from `EndMission` |
| `<ObjectiveUpserted> ... mission_id X - objective_id Y - state MISSION_OBJECTIVE_STATE_INPROGRESS - created 1 - flags=Hidden\|...` | objective state; `Hidden`/`OverallPhase`/`phase_*` ids are not shown |
| `<MissionEnded> ... mission_state MISSION_STATE_COMPLETED/FAILED` | informational |
| `<EndMission> ... MissionId[X] Player[..] PlayerId[..] CompletionType[Complete\|Fail\|Abandon] Reason[Mission Ended\|Player left]` | **the single end event** |
| `<PlayerLeft> ... mission_id X` | informational (precedes an Abandon and also appears on logout) |

Observed end sequences (2026-12-02):
- Complete: objectives completed -> `MissionEnded COMPLETED` -> `EndMission Complete / Mission Ended` -> notification.
- Fail: phase objective FAILED -> `MissionEnded FAILED` -> `EndMission Fail / Mission Ended`. The cause is not logged.
- Abandon: only `PlayerLeft` + `EndMission Abandon / Player left`; no notification.
- **Logout to menu: no `EndMission` at all**; the mission is never mentioned again.
- `Contract Accepted` is re-announced for a known mission after loading screens: update, never duplicate.
  A re-announce of a mission that was `cleared_by_logout` revives it.
- The game can list the same objective text twice; the UI shows it once.
- Unknown `CompletionType` becomes status `ended_unverified` with the raw values, plus a line in
  `logs/unknown_events.log`. **Unresolved:** what an expired timed mission writes (once seen as
  `Abandon / Player left`, unclear if the player abandoned it).

**Which contract it is (2027-01-01):** `<CLocalMissionPhaseMarker::CreateMarker>` lines carry `missionId [..]` and `contractDefinitionId[..]` (no space before that bracket). The second is the id of a contract or a subcontract in `Data/Game2.dcb`. Counted over 650 logs: 1,340 of 1,380 accepted missions have such a line, about half naming a subcontract. It can repeat and can come before or after the accept line. Not known: how soon it follows the accept in play, and whether the telemetry's tracked-contract id is the same id.

## Ship combat and Industry lines (added 2026-12-23)

Patterns are in `cockpit/gamelog.py` and `cockpit/industry.py`; tests use synthetic lines. Player names are never written to any file of ours.

| Line | Use | State |
|---|---|---|
| `<Vehicle Destroyed> Vehicle ... class ... (owner ..., driver ...) destroyed: reason [..] level [a] -> [b] ... killer ...` | ship kills (level 2), disables (level 1), losses | NPC and player kills seen; how your own loss is logged is **not seen** |
| notice `New Objective: Deliver x/y SCU of <what> to <dest>` | hauling drop-offs | fail, abandon and relog behaviour **not confirmed** |
| notices `Awarded N aUEC`, `Fined N UEC`; `SendShopBuyRequest` / `RmShopFlowResponse` | name an aUEC change | |
| `SendCommodityBuyRequest` / `SendCommoditySellRequest` | name a commodity trade | last seen in September logs |
| notice `N Refinery Work Orders have been Completed at <place>` | refinery ready | |

## Zone notices (same notification tag, zero GUID)

`Entered Monitored Space`, `Exited Monitored Space`, `Entering Armistice Zone - Combat Prohibited`,
`Leaving Armistice Zone - Caution Advised`, `Entered <Name> Jurisdiction`. Sets `game.zone`
(`monitored`, `armistice`, `jurisdiction`). Only what the notices said: a flag never reported stays
unknown. Other zero-GUID notices ("Hangar Request Completed", "You have joined channel ...") are
ignored.

## Loadout (local player only)

```
<AttachmentReceived> Player[Name] Attachment[<class>_<id>, <class>, <id>] Status[persistent|local] Port[Armor_Helmet] Elapsed[..]
<StoreItem> Request[110] store '<class>_<id>' [<id>] by 'Name' [playerid] ... Class[<class>]
```

- `Status[persistent]` is the truth. `Status[local]` (item `Inventory_LocalAttach_Item`) is a
  provisional placeholder shown while a swap is processed: ignore it.
- A new persistent item on a one-item port (`Armor_*`, `backpack`, `wep_*`, `utility_attach_*`,
  `medPen_attach_*`, `oxyPen_attach_*`, `grenade_attach_*`) replaces what was there. There is **no
  detach line**.
- Taking an item off logs `StoreItem` naming the entity id, not the port: remove by id.
- A spawn or respawn re-sends the whole loadout as one burst of persistent attachments in the same
  second (74 lines; `Elapsed` is large on the first). 15 or more in the same second = replace the
  loadout with that burst (`RESYNC_MIN`).
- Armor ports seen: `Armor_Helmet`, `Armor_Torso`, `Armor_Arms`, `Armor_Legs`, `Armor_Undersuit`,
  `backpack`. Cosmetic ports (hair, eyes, mobiGlas, visor, necksock) are tracked but never shown.
  Item names are raw class names, only tidied (underscores to spaces).
- Unverified: taking off shoulders separately from arms (the log showed one arms item).

## Location (removed 2026-12-09)

The location window and the `game.location` field were removed: the two tags behind them (`RequestLocationInventory`, `ProximitySensorMakingLocalHelper`) only name a place in major cities and near the four Stanton bodies, so anywhere else the display was empty or wrong, and no definitive fix was found. The parser no longer reads those tags. The telemetry has no location on LIVE either.

## Ignored on purpose

`UpdateNotificationItem` (repeats of every notification), `GenerateLocationProperty`,
`AddToPlayerDataBank`, `ATC_Reset_*`, `Subsumption`, `CMissionLogEntry`, `CommsNotifications`,
`CObjectiveMarkerComponent`, plus a few routine mission tags (see `_QUIET` in `gamelog.py`).
A line the parser cannot handle (an exception) is written as `PARSER ERROR ...` to the same log (first 20 per run) and
skipped; it never stops the reader. The reader follows the game folder chosen in the setup form or Settings, and a
multi-line notification that never closes is abandoned after 8000 characters.
Any other tag in a `[Missions]` line is written once per run to `logs/unknown_events.log` (live only,
not during the initial replay): that file is the early warning that a patch changed the format.

## Side files and fixtures

- `logs/missions.log`: one line per live mission start and end with the raw `EndMission` text.
  Replayed history is not written (it would repeat on every restart).
- Fixtures are **scrubbed**: the player handle becomes `TestPilot`, player and entity ids and GUIDs
  are mapped to fake numbers of the same shape. A scrubbed fixture must be shown to the owner before
  it is committed. Re-check them after each game patch.

## Server and connection (added 2026-12-03, read from `Game.log` only)

The telemetry stream has **no** server, shard, fps, ping or population fields (its schema is only vehicle, weapons, events,
actor, force feedback and turret). `Game.log` has the following; everything else the owner asked about (server fps, server or
shard population, ping, live player fps) is **not logged anywhere we can read**.

| Line (tag) | Format and what we take from it |
|---|---|
| header `BackupNameAttachment=" Build(13220821) ..."` | game build number |
| header `Built on Nov 18 2026 13:20:14` | build date |
| header `[Trace] Environment:   PUB` | environment (PUB = live) |
| header `[Trace] @env_session:  'pub-sc-alpha-4100-13165946'` | environment session / patch id |
| `<Join PU> address[a.b.c.d] port[64333] shard[pub_euw1b_13165946_440] locationId[...]` | the server we joined: address, port, shard |
| `<Update Shard Id> New Shard Id: pub_euw1b_13165946_440. Old Shard Id` | shard id (same value, logged a moment later) |
| `<Channel Disconnected> cause=30010 reason="Nub destroyed" frame=1938 ... uptime_secs=27.33 hostType="Replicant"` | a connection ended; `frame / uptime_secs` = the client's **average fps over that connection** (only known afterwards) |
| `<Channel Connection Complete> ... uptime_secs=...` | connection started (already used for menu/game detection) |
| `<Session Manager [Request Connect]> Connecting a.b.c.d:64333!` | same address, logged when connecting |

- **Shard id** `pub_euw1b_13165946_440` = environment `pub`, region code `euw1` + zone `b`, build `13165946`, shard number `440`.
  Codes seen in the owner's 25 most recent logs: `use1b` (19), `euw1b` (3), `apse2a` (1). The readable region name (US East, Europe
  West, Asia Pacific South-East ...) is a **guess** from the letters (`gamelog.REGIONS`); the card says so. Unknown letters show the code only.
- Each connection is logged twice (`hostType="GameClient"` and `"Replicant"`); the parser keeps the Replicant line. The menu's own
  local connection (`gamerules="SC_Frontend"`, remote `<local>`) disconnects when you join the server; that is not a server disconnect.
- `GameTracker.server` / `snapshot()["server"]`: `build`, `built`, `environment`, `env_session`, `shard`, `address`, `port`,
  `joined_at`, `connected`, `disconnects` (last 5: `t`, `cause`, `reason`, `gamerules`, `uptime`, `avg_fps`) plus the decoded
  `region_code`, `zone`, `number`, `region_name`. A new log file resets it; `Log started` keeps the build lines (they arrive around it).
- **Privacy:** the address is shown hidden by default in the dashboard (click to show; remembered per device) because people stream
  their dashboards. It is still in `/api/state` and `/events`, which a tablet on the home network can read.
- Not tried: `logbackups` (544 old logs on the owner's PC) would give a history of shards and regions per session.


## Dropped connections and the shard history (added 2026-12-03)

Why: after a drop (game bug, kick, crash) you log back in and your ship is not where you were flying it. Player reports say it is on
the server you were on, so finding out which server that was (`shards.json`, `cockpit/shards.py`) is the point.

- How a connection ends, counted over the owner's 546 logs (Replicant lines of the real server, not the menu's local `SC_Frontend` one):
  `cause=30016` "Remote Disconnect - Player requested disconnect" or "DisconnectCmd: disconnect light ExitToMenu" = a logout the player asked for
  (about 580); `30028` "player inactive" (65); `30015` "Dup Login" (3); `30010` "Nub destroyed" inside game modes (a handful, the 800+ others
  are the menu's own connection); `30026` a server restart by the operator (1, the text includes server-internal ids, kept short).
  `30020` "DGS disconnecting all channels" is a server shutdown. The numbers are the log's; "normal / dropped" is our reading (`gamelog.end_kind`).
- **Lost** = a connection with no disconnect line at all (69 of 300 connections). Detected when the next join or the next log begins, or at the
  end of an old file. Two kinds: the log simply stops (the game crashed or was closed; 66), or the game went back to the menu with no disconnect
  line (3; a kick or an error screen). For the second, the end time and area are taken at that return to the menu (`menu: true` in the record).
- Event order (checked in the real logs): joining a server logs a menu event BEFORE the game-mode event, and a normal logout logs the disconnect
  BEFORE the return to the menu. So a menu event only counts as "left" if no game-mode event follows it on the same connection.
- The last-drop check on the Server card (same / not your drop server) only applies for 24 hours after that drop (`shards.DROP_WINDOW`);
  older drops are still listed but not compared.
- The last ship: NOT from the log. `<Vehicle Control Flow> CVehicleMovementBase::ClearDriver: ... releasing control token for 'AEGS_Gladius_<id>'` looks
  like a pilot-seat line but also fires for NPC and streamed ships (checked 2026-12-16: 546 real logs gave 78 classes, including AI ships such as
  `MISC_Freelancer_MIS_AI_Super_Crim`, with up to 175 releases each, against 7 ships the telemetry says the owner actually piloted). The parser still reads
  the line (`ship_left`) but the tracker ignores it. A connection's `ship` now comes from the telemetry's crew role (pilot) and ship class, through
  `GameTracker.note_ship` fed by `hangar.Hangar.last_pilot` (the ship piloted now, else the last one piloted since the app started; it is kept only if
  it is not older than the join). Connections read from old logs (`logbackups`) have no ship, and a `shards.json` written by version 1 has its ships
  blanked once. It is not "the ship you were in when it dropped" if you had left the pilot seat.
  The area is the last jurisdiction notice of that connection. The telemetry has no location on LIVE.
- Not stored: the server address (privacy); the shard id (`pub_euw1b_13165946_440`) identifies a server. The build number in it changes with a
  patch, so after a patch no shard can match an older one.
- Unofficial advice found online (player guides, the community wiki starcitizen.tools "Error:30000", RSI Spectrum threads; NOT verified by us and may be
  outdated): rejoining the server you were on restores your location; after a server crash wait about 10 minutes before logging in (close the game
  and launcher); at the ASOP terminal use "Retrieve", do not click "Claim" for a ship that should still exist (Claim files an insurance claim).
  The dashboard shows this for 30 minutes after a drop, labelled as community advice. How the game picks your server (shard locks) could not be read.
- Backfill: `logbackups` is read once in a background thread, parsing only the lines with the tags above (about 24 s for 546 logs); each file is
  remembered by name and size in `shards.json`.

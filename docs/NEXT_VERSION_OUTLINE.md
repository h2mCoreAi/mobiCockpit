# mobiCockpit next version: high-level outline

> **HISTORICAL (2026-12-02 brainstorm).** Most of this is now built; the status lives in
> `PROGRESS.md` and the verified Game.log formats in `GAMELOG.md`. Kept for its reasoning and the
> early observations. Do not treat "nothing built" below as current.

Draft, 2026-12-02. Nothing built. Still read-only toward the game: no input, no
memory reads, no config edits. Ideas inspired by a review of another dashboard (see
`PROGRESS.md`); no code copied.

## Goal

Keep the live telemetry cockpit, and add a second data source: the game's own
`Game.log`, read-only, so the dashboard knows what you are wearing and doing, not
just ship/vitals numbers.

## Data sources

1. **Telemetry stream** (`127.0.0.1:2942`): ship, flight, power, vitals, wallet. As now.
2. **Game.log tail** (new): read-only, shared-access, never written. Parsed live.
   Private: contains handle and item IDs, so never uploaded or pasted.
3. **Older logs** (`logbackups`) for catch-up after a restart (optional).

## New features

- **Missions panel**: accepted contract (title, rep reward), current objective, objective
  history, completed/failed/abandoned. Keyed by `mission_id`; handles several at once.
- **Loadout panel**: worn armor, helmet, undersuit, sidearm, attachments, from
  equip events. Shows what is equipped, not storage.
- **Location feed**: zone and jurisdiction entries (armistice, ungoverned, etc.) from HUD
  notifications, as a stand-in for location data that LIVE 4.10 does not send.
- **Session timeline**: merge game events, mission steps and zone changes into the
  existing activity log.
- **Session summary**: contracts done, rep, aUEC change since load.

## Quality-of-life ideas (optional)

- Auto-detect the game folder from the running game.
- Cockpit lock (hold to unlock) for touch screens.
- Native window, per-card opacity, pop-out cards and a game-screen overlay: see
  "Window and display" below (phased, built on the current UI).

## Parser design notes

- Match on stable tags (`MissionEnded`, `EndMission`, `ObjectiveUpserted`,
  `AttachmentReceived`, `UpdateNotificationItem`), not on free text where possible.
- De-duplicate: objective updates repeat many times per second.
- Ignore noise: `GenerateLocationProperty`, `AddToPlayerDataBank`, ATC resets.
- Labelled as inferred where the log is a guess (for example the `[BP]` tag).

## Self-verification (owner requirement: agent will not always be watching)

- Every `<EndMission>` is written verbatim to `logs/missions.log` (mission_id, title,
  CompletionType, Reason, time, last objective) plus whether the player pressed abandon is
  unknown, so keep the raw line.
- Any `CompletionType`/`Reason` pair not in the known table (Complete/Mission Ended,
  Abandon/Player left) shows as "Ended (unverified: <raw>)" in the UI and is also written
  to `logs/unknown_events.log`. The owner reviews that file to confirm new values.
- Same for unrecognised tags inside the `[Missions]` category.
- Expiry/timeout test: unresolved. 2026-12-02 an expired courier mission ended as
  `Abandon / Player left` (unclear if the player abandoned it manually).

## Logout to menu (observed 2026-12-02)

Logging out clears the in-game contracts. The log shows `<PlayerLeft> mission_id ...`, then the
`SC_Frontend` menu session, and **no `<EndMission>`**. After logging back in, the old mission
is never mentioned again. Rule: when a new `SC_Frontend` session starts (or the game
restarts), move every active mission to "Cleared by logout" and stop tracking it. Never
mark it failed or abandoned. A repeated "Contract Accepted" for a known `mission_id` is a
re-announcement, not a new mission.

## Open questions (verify live before building)

- Failed mission: CONFIRMED 2026-12-02 ("Combat Gauntlet - Scenario #6"). Sequence:
  `<ObjectiveUpserted> ... state MISSION_OBJECTIVE_STATE_FAILED` (hidden overall phase),
  `<MissionEnded> ... mission_state MISSION_STATE_FAILED`,
  `<EndMission> ... CompletionType[Fail] Reason[Mission Ended]`, then notification
  "Contract Failed: <title>". Cause of failure is not in these lines.
- Failed mission values. Seen so far (2026-12-02):
  - Complete: `<MissionEnded> ... MISSION_STATE_COMPLETED`, then `<EndMission> ... CompletionType[Complete] Reason[Mission Ended]`, then a "Contract Complete" notification.
  - Abandon: only `<EndMission> ... CompletionType[Abandon] Reason[Player left]`. No `<MissionEnded>` line and no "abandoned" notification. Parse `<EndMission>` as the single end event.
- Armor change events beyond the default undersuit (equip, swap, respawn).
- Log rotation: what happens to the tail on game restart.
- Whether a mission accepted before a restart can be recovered.

## Out of scope (kept from AGENTS.md)

Sending key presses, `TriggerGameAction`, editing `USER.cfg` or keybinds, memory reads,
party/social server, ship model extraction from game files.

## Distribution goal

Ship to other players with no Python install: a standalone Windows build (for example
PyInstaller) with the UI and `labels.json` bundled. Open: bundle size from `grpcio`, and
how `labels.json` is delivered per game patch (we cannot ship CIG-derived data casually).

## Window and display (phased, no rewrite)

Principle: the current `index.html`, SSE server and card/layout system stay as they are.
Each phase wraps or extends them. Brainstorm 2026-12-02; owner plays **fullscreen** and
uses the dashboard on a **second screen**, so the overlay is last and opt-in.

1. **Native window (pairs with packaging).** A thin window host loads the same
   `http://127.0.0.1:8750` page instead of a browser tab. Remembers position/size,
   optional always-on-top, tray icon (show/hide, quit). The host choice is made together
   with the no-Python packaging decision above. Backend and UI unchanged.
2. **Per-card opacity.** Extend the existing card layout (already saved per ship and
   exportable) with an `opacity` value per card and a slider. CSS only; no new engine.
3. **Pop-out cards.** A "pop out" button on a card opens it in its own window (same page,
   one card shown, same live data). Position, size and opacity saved with the layout.
4. **Game-screen overlay (opt-in, Borderless only).** A transparent, always-on-top,
   click-through window showing popped-out cards. Edit mode (mouse works, drag/resize)
   and play mode (click-through), switched by a button in the main window and a tray
   item. Never takes focus; no input to the game. Does not work in exclusive fullscreen.

Constraints: no process handle on the game, only ask Windows which window is in front
(or skip detection); read CIG's overlay/third-party-tool policy before phase 4; Borderless
performance on the owner's PC is untested.

## Rule changes (done 2026-12-02)

- `AGENTS.md` rule 2 now allows read-only access to `Game.log`.
- Decisions recorded in `docs/DECISIONS.md`.

## Decisions confirmed by owner

Build order missions > loadout > location feed; `cockpit/gamelog.py` stdlib module; read
current log from the top on start; scrubbed log excerpt for tests; owner will abandon
(and if possible fail) a mission live to capture those values.

Window plan (owner answers 2026-12-02): plays fullscreen; dashboard on a second screen;
overlay toggle via tray icon plus a button in the main window. Build order: native
window, per-card opacity, pop-out cards, then overlay.

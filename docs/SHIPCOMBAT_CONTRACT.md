# Ship combat additions: the contract (2026-12-23)

> **History:** what was agreed when this was built (2026-12-23). The code and `docs/ARCHITECTURE.md` win where they differ. Not yet verified in game.

Owner: "put yourself into the seat of a professional star citizen pilot that regularly does dog fights against other players but also does ship fighting against NPCs. Review the app and add the feature that you need". UI: `docs/UI_STANDARD.md`; clean, at a glance, nothing cluttered. The game reports no ammo, weapon heat, target or enemy data: do not invent any.

## Data (lane A: gamelog.py, runner.py, mock.py, tests/test_gamelog.py)

Source, `Game.log`:
`<T> [Notice] <Vehicle Destroyed> Vehicle 'ANVL_Arrow_1016865334479' [id] class 'ANVL_Arrow' (owner NAME [id], driver NAME-or-[0] ...) destroyed: reason [Combat] level [0] -> [2] flags [..] killer 'NAME' [id] ...`
(reasons seen: Combat, Collision, SelfDestruct, GameRules, ShipItemCritical, BoundaryViolation, Ejection 0>1). "Me" is the logged-in player the tracker already knows. An NPC ship has `_PU_AI` (or `_AI_`) in its class, or driver `[0]` with such a class.

Published `game.fight`:
```
{"kills": int, "pvp_kills": int, "disabled": int, "losses": int,
 "last": {"seq": int, "t": epoch, "kind": "kill"|"disabled"|"loss", "ship": "Gladius", "npc": bool, "by": str, "reason": str}}   # "last" absent until one happens
```
- kill: killer is me, level reaches 2, not my own ship. disabled: killer is me, level reaches 1 (not 2). loss: my name is owner or driver of the destroyed ship (level 2). One vehicle id counts once per kind; a kill after disabled turns into a kill (disabled minus 1).
- `ship`: the class without `_PU_AI...`/variant tails, shown with the ship-name table the app already has when it matches, else the words of the class (`Gladius`). `by`: for a loss only, the killer's name ('' when none or NPC). Names live in memory only, never written to disk.
- Counts cover the current game log (a replay at app start counts them, but `seq` must not rise during the replay, so nothing announces). Reset on log reset (new game session).

## Engine and HUD (lane B: alerts.py, hud.py, hudwin.py, app.py tray only, checklog.py, their tests)

Fields: faces `3.2.10.2[0..3]` = front, back, left, right; hull `3.2.11`; boost reserves `3.2.8.3.5.3`; speed `3.2.8.3.1` m/s; lamps `3.2.7.9` HIT, `3.2.7.10` MISL (>=3 lit); master mode `3.2.12.1` (1 NAV, 2 SCM); weapons power `3.2.9.3`; shields power `3.2.9.8`; armistice `6.2.6.3` (else game.zone). proto3 omits zero/false inside a block that is sent.

**In a fight** (one definition, in alerts): seated in a ship and, in the last 30 s, HIT or MISL lit, or hull or any shield face fell by 2 points or more (not by power off), or `game.fight.last` seq rose.

1. **Ship combat HUD line**, HUD setting `ship_combat_line` (default true): in a ship, when in a fight, or (SCM and weapons powered and known to be outside armistice). Replaces the flight strip's cells with: hull %, weakest shield face (`R 40%`, label F/B/L/R), decoys, noise, boost %, speed, kills. Same strip size and style; unknown values `--`; red/amber thresholds from the existing shield, hull and countermeasure alert settings. Otherwise unchanged.
2. **Shield face callout**: the `shields` alert names the face and where to turn: text `REAR SHIELD 12% - SHOW FRONT` (strongest face, only with 4 faces); hull wording unchanged.
3. Alert `target` (Target down, group ship, on, hud, sound chirp): on a new `fight.last` kill or disabled, level 1 for 8 s; word `TARGET DOWN` / `TARGET DISABLED`, value the ship, sub `NPC` or `PLAYER`, text `TARGET DOWN: Gladius (3)`. On a loss: level 2 for 15 s, word `SHIP LOST`, text `SHIP LOST to <by>` (or the reason).
4. Alert `shipcheck` (Ship check, group ship, on, hud, sound chirp), params `decoys` (default 10), `noise` (default 4), `hull` (percent, default 90), `fuel` (percent, default 40): once when a seated pilot goes from inside armistice to outside (15 s): text `CHECK SHIP: 6 decoys, hull 72%`, at most three items then `+N`; items also shields off, weapons off, NAV is NOT an item. Stats rows.
5. Alert `debrief` (Fight debrief, group ship, on, hud false, overlay false, sound none): when a fight ends (30 s without the signals) and lasted 10 s or more, or the ship is lost: level 1 for 60 s; value duration `1:42`; text `FIGHT 1:42 - 2 kills`; stats rows: Kills, Hull lost, Lowest shield, Missile warnings, Decoys used.
6. `threat` (missile lamp): its sub also says the decoy count when known.

New ids `target`, `shipcheck`, `debrief` appended to `alerts.REGISTRY` in this order; add them to `checklog.ALERTS`. The check log also writes a `fight` line when the counts change: `kills 2, pvp 0, disabled 1, losses 0` (never names; the `target` alert text for a loss must be logged without the `by` name).

## Page (lane C: cockpit/static/index.html only)

- The three ids in the alert id lists (`target` info/green-blue unless lost; `shipcheck` amber; `debrief` blue).
- Flight tab: one compact chip in the top bar `KILLS 3 · LOST 0` (hidden until a fight event exists), tapping it opens the `debrief` alert dialog; the dialog shows kills, player kills, disabled, losses. Text from the game via textContent.
- HUD dialog checkbox "Combat line in your ship during a fight" (hudCheck key `ship_combat_line`).

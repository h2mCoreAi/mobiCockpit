# UI audit: what else could use tap-for-settings, HUD lines and overlays (2026-12-22)

> **History:** every idea here was built in v0.6.10; "nothing is built" below is out of date.

Ideas only; nothing here is built. Each would follow `docs/UI_STANDARD.md`. Based on reading the code and `docs/TELEMETRY.md`, not on a live flight.

## Gaps in what warns you today

- **No low-fuel warning at all**, neither on the Flight tab nor on the HUD.
- **Fixed thresholds the player cannot change:** hull 25%, shields 15%, vitals 15% and 35%, ping 250 ms, packet loss 5%, server 10 fps.
- **Altitude is silent with the gear down, and nothing reminds you the gear is still up** when you come in slow and low.

## Ideas

| # | Idea | Tap | Settings | HUD line | Overlay | Effort |
|---|---|---|---|---|---|---|
| 1 | Low hydrogen fuel | Fuel & load card | warn %, critical % | yes | fuel bar | small |
| 2 | "GEAR UP" landing reminder (low, slow, descending) | Altitude box or Gear | height, speed | yes | shares altitude card | small |
| 3 | Shields and hull | Shields card | warn %, critical % | yes | ring of shield faces | medium |
| 4 | Low countermeasures | Countermeasures card | decoy count, noise count | yes | two counts | small |
| 5 | Missile and hit warning | Countermeasures card or lamps | sound, flash | already | large flashing banner you can place near the crosshair | small |
| 6 | Suit vitals: oxygen, health, food, water | each gauge (On foot) | warn %, critical % per gauge | yes | one small vitals strip | medium |
| 7 | Suit surroundings: radiation, temperature | surroundings block | limits | yes | no | small |
| 8 | Tracked contract objective | contract chip | on/off | no | click-through objective card | medium |
| 9 | Server and link health | ping / server chips | the three limits | yes | one-line meter | small |
| 10 | Quantum: progress and an "arrived" chime, for when you look away | QUANTUM word or drawer button | chime on/off | yes | progress bar | small |
| 11 | Left the armistice zone, entered unmonitored space, gained a CrimeStat | those chips | which ones, sound | yes | brief banner | medium |
| 12 | G-load limit and peak | G-load figure | limit | yes | no | small |
| 13 | aUEC change ticker ("+12,500") | aUEC figure | minimum amount | no | brief toast | small |
| 14 | Play-time and break reminder | clock | interval | yes | no | small |

## Bigger ideas

- **Profiles per ship.** The game names the ship you sit in, so warning heights and fuel limits could switch by themselves (a fighter and a cargo hauler need different ones).
- **Arrange mode.** One button unlocks every overlay at once, to lay out the whole screen, with "reset positions" for a lost one.
- **One alerts page.** Every warning in one list: on/off, threshold, sound, HUD, overlay.
- **Sounds per warning**, so you can tell fuel from altitude without looking.

## Suggested order

1. Shared overlay and alert code (today it is altitude-only), built together with low fuel as its first user.
2. Shields and hull, then countermeasures.
3. Suit vitals.
4. The information overlays (contract, server, quantum) as wanted.

## Limits from the game

The game sends no ammo or weapon heat, no quantum fuel on LIVE, and no vehicle data for ground vehicles. Some readings above (shield faces, jurisdiction and armistice) have
not yet all been seen on a live ship; check each in game before building on it.

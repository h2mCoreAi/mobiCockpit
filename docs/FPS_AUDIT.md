# FPS combat: what the app has and what could be added (2026-12-22)

> **History:** the owner chose seven items, built in v0.6.12 (`docs/FPS_CONTRACT.md`); "nothing is built" below is out of date.

Sources: the On foot code, the SDK 5.0.4 protos and about 50 minutes of 5.0 telemetry logs; 623 `Game.log` files (July to December, 4.8 to 4.10); a read-only DataCore query. Nothing here is built.

## Today

On foot visor (place, contract, air and temperature, health, heart rate, drugs, damage trace, downed and dead banners), vitals alerts with HUD lines and overlays, the Loadout drawer (spawn-time gear), the death log, and five on-foot buttons (helmet, flashlight, visor wipe, mobiGlas, star map).

## Proposed, best first

| # | Addition | What the player gets | From | How far to trust it |
|---|---|---|---|---|
| 1 | **Taking damage** alert | Flash, sound, HUD line, popup when health is dropping fast; a louder step when health is critical | telemetry health (6.1.1), heart rate | Good. Cannot tell gunfire from a fall, and gives no direction |
| 2 | **Injuries** | "Left arm, tier 1" with a HUD line and popup; cleared by med bed, respawn or a tap | `Game.log` "Severe Injury Detected" notice | Last seen in a log 2026-12-02: check in game first. No "healed" line except the med bed |
| 3 | **Combat kit** card | Weapon, fire modes, fire rate, magazine size, spare magazines, med pens, grenades; a popup window | `AttachmentReceived` ports the app now drops, plus item data from `Data.p4k` | Weapon data: good. Counts: from spawn and restock, may go stale. Weapon in hand: unreliable for some rifles |
| 4 | **Kit check** reminder | Like RRR: leaving an armistice zone with no med pens or few magazines | 3 | As good as the counts in 3 |
| 5 | **Trespass / restricted area** alert | Warning when you enter or leave one, and when CrimeStat or a crime is logged | `Game.log` notices | Good |
| 6 | **Armour and weather** | Armour weight class and protection; warning when the outside temperature is past what the set covers | item data + telemetry 6.3.1 | Needs a rule for combining pieces, not yet established |
| 7 | **Combat contract** popup | "Hostiles Remaining" objective large, on foot | telemetry contract, already read | Text only: the game gives no enemy count |

## Not available from the game

Rounds in the magazine or a reload state, fire mode selected, grenades used (not logged), stamina, stance, per-limb health, hit direction, who or what killed you (`Actor Death` lines are gone), enemy positions, a party roster.

## Buttons

The game lists no weapon, reload, grenade, fire mode or heal action for dashboards. Reload, heal or grenade buttons are possible only with simulated key presses (approved 2026-12-21 as a separate opt-in, `AGENTS.md` rule 1, not built). A job of its own.

## In-game tests that would settle the unknowns

1. Reload a few times, use a med pen, throw a grenade: does `Game.log` show any of it?
2. Take a hit hard enough to be injured: is the notice still logged?
3. Draw your usual rifle: does a `weapon_attach_hand_right` line appear?

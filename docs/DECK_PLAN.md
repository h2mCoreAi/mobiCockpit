# Deck tab (mobiDeck): scope (2026-12-31)

Status: **scope approved by the owner 2026-12-31; nothing is built.** Mockup of the Pilot page, made-up state only: `docs/mockups/deck-pilot.html` (waits for the owner's opinion). Feature name mobiDeck, tab label Deck. Rules: `docs/HANDBOOK.md` section 2, rule 1. UI: `docs/UI_STANDARD.md`.

## 1. Goal

What CIG's StarDeck plugin does on an Elgato Stream Deck, on a touch screen instead, with buttons that react to the game as much as possible.
The owner's example: a missile warning makes the countermeasure buttons flash, and a tap launches them.

Part of mobiCockpit, not a separate app: the game connection, tablet pairing, action buttons and their switches are already here. A tablet can show only the deck (`/?tab=deck&bare=1`).
Keep the deck's code and saved layouts in their own files where possible, so it could be split off later.

## 2. The owner's answers (2026-12-31)

| Question | Answer |
|---|---|
| Device | Tablet, landscape |
| Customizing | Ready-made pages, then edit: swap, move and resize buttons |
| Extra actions | Countermeasures, mining and salvage, emotes, other combat keys |
| Combat keys | Targeting; missiles; shield and power balance; countermeasure controls |
| Urgent alerts | Flash in place, plus an alert strip on every page |
| Grid | Up to 32 buttons, as many as the situation needs |
| Page switching | Automatic, with a pin; never during an alert |
| Risky buttons | Press and hold; countermeasures always a single tap |
| Feedback | Visual flash and a sound on the PC |
| Live values | Gauges on the buttons; few display-only tiles |
| Look | Matches mobiCockpit |
| First version | Pilot page and countermeasures |

## 3. Behaviour

- **Off by default.** A setting shows the tab. Without the action switches it is a live display only.
- **Fixed places.** A page's grid does not change with the situation; buttons never move or swap under a finger. Simple pages have fewer, larger buttons.
- **Alert strip:** reserved space on every page for the buttons that fit the current emergency.
- **Three levels:** lit = on, amber = attention, flashing red = danger.
- **Press and hold** (about half a second) is a guard on the page for risky buttons such as all power off and doors. It still sends one plain tap, never `hold_ms`.
  Proposed in the mockup: power, shields and thrusters need the hold only to switch **off**; on is a single tap. A short tap says "Keep holding"; sliding off cancels.
- **Low shields that are on** show red but do not flash and get no strip button: a tap would switch them off (proposed in the mockup).
- **Feedback:** pressed, then sent or refused with the reason; the PC plays a sound for sent and for refused. Countermeasures count as launched only when the count falls.
- **Connection lost:** buttons grey out and taps are discarded, never queued.
- **Nothing fires by itself:** telemetry changes only how a button looks (rule 1; the SDK licence forbids more).

Reactions proposed for the Pilot page (thresholds are settled when it is built):

| When | Button | Tap |
|---|---|---|
| Missile lamp (`3.2.7.10`) lit | Decoy and Noise flash red with the count left | Presses the player's key |
| Shields switched off | Shields flashes red | Switches them on |
| Shields low but on | Shields shows its level, red, not flashing | Hold switches them off |
| Gear moving | Gear pulses, then shows up or down | Gear toggle |
| Low and slow with gear up | Gear flashes amber | Gear toggle |
| Quantum spooling or ready | Quantum fills, then glows | Engage |
| Limiter or decoupled on | Stays lit | Toggle |

## 4. How a tap reaches the game

1. **The game's own action calls** (`cockpit/actions.py`): ship systems, on foot, mining, salvage and emotes. Always used when the game lists the action.
2. **Simulated key presses** (`SendInput`, rule 1; not built): only for what the calls lack: countermeasures and their controls, targeting, missile selection, shield and power balance.
   The player's own binding; only while Star Citizen is the window in front; switches `keys_on` and `keys_lan`. No keyboard binding: the button says "No key set".

## 5. Releases

1. Pilot page, alert strip, countermeasures (needs the simulated key press). Tested by the owner in the real game.
2. Combat page: targeting, missile selection, shield and power balance.
3. On foot, Mining, Salvage and Emotes pages, with automatic switching and the pin.
4. Editing: swap, move and resize buttons, reset to default.

## 6. Not included

Weapon fire, launching missiles, macros or sequences, anything automatic, a phone layout.
No StarDeck code, icons or name: its licence allows free Star Citizen projects only, and this project is MIT. Ideas only; own code and icons.

## 7. To check

- Which of the wanted keys have a default or player keyboard binding (`cockpit/keybinds.py`).
- Whether the missile lamp means a lock, a launch or both: it was never seen lit in the real game (`docs/TELEMETRY.md`).
- Whether the game accepts `SendInput`, and whether the count falls as `cmTrack` expects.
- The game sends no incoming missile type, target, selected missile, or shield and power balance, so those buttons cannot show a current setting.
- CIG's developer terms (section 4) allow "only documented commands". StarDeck has keyboard shortcut keys too, but that is not permission for us. Open risk, known to the owner.

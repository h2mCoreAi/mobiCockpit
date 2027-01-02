# Deck tab (mobiDeck): scope (2026-12-31)

Status: **scope approved by the owner 2026-12-31; release 1 is built (parts A to D), not yet tried in the game.** Mockup of the Pilot page, made-up state only: `docs/mockups/deck-pilot.html` (the owner, 2026-12-31: "Looks good"). Build plan for release 1: section 8, approved and built the same day. Feature name mobiDeck, tab label Deck. Rules: `docs/HANDBOOK.md` section 2, rule 1. UI: `docs/UI_STANDARD.md`.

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
- **One size (owner, 2026-12-31):** every key, Decoy, Noise and the alert strip's included, has the same size; the grid and the text scale to fill any screen.
- **Alert strip:** reserved space on every page for the buttons that fit the moment (widened 2027-01-01). Four places, first match wins in each; the key also stays and flashes in its own place:
  1. Gear (low and slow, gear up), Quantum (nose on a jump target; brighter when ready), Flight ready (no power).
  2. Shields (wrongly off), Shield power (on, under 50 %, key set).
  3. Decoy, 4. Noise (missile lamp).
- **Three levels:** lit = on, amber = attention, flashing red = danger.
- **Press and hold** (about half a second) is a guard on the page for risky buttons such as all power off and doors. It still sends one plain tap, never `hold_ms`.
  Proposed in the mockup: power, shields and thrusters need the hold only to switch **off**; on is a single tap. A short tap says "Keep holding"; sliding off cancels.
- **Low shields that are on:** the Shields key shows red but does not flash, a tap would switch them off. Since 2027-01-01 Shield power comes up instead, if the player has a key for it.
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
   The player's own binding; only while Star Citizen is the window in front; on with the one switch "Let buttons control my ship". No keyboard binding: the button says "No key set".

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

## 8. Build plan for release 1 (approved by the owner 2026-12-31; built the same day, before the test in the game: the owner's choice)

**Result:** on the tablet, the Deck tab shows the Pilot page of the mockup with the real game state; its buttons send the game's own actions, and Decoy and Noise press the player's own keys.

### What is already there

- All 28 other buttons of the mockup are in `actions.BUTTONS`, with `/api/action`, the switches, the press log, the 350 ms gap and the tablet gate.
- A tablet's tap is already heard on the PC (`tap_sound` in `cockpit/runner.py`), and pairing and the touch layout are released.
- The state behind most buttons (`BDEF`), the count tracking (`cmTrack`) and the launch keys (`cmKeys`) are in `index.html`.

### Found while planning

- **Launching needs a keyboard key.** The owner's decoy launch is on the joystick only and noise launch is not bound at all, so both would say "No key set" today. The owner adds a keyboard key to each in the game; whether the joystick button stays beside it is checked at that moment.
- **Toggles can go wrong on old data.** "Switch shields on" as a toggle could switch them off if the state just changed. On and off use the game's explicit actions (`v_power_set_shields_on` and `_off`, same for all power, weapons and thrusters), if the live list has them; else the toggle.
- **A game started as administrator ignores key presses from a normal program**, and mobiCockpit as administrator has no tablet access. So the key presses need a game started normally. We may not open the game's process to check (H1); the button can only say "No launch seen".
- **The page allows only its own inline scripts** (`page_csp`), so the deck's own file is put into the page by the server when it is served; the security rule stays as it is.

### Parts

| Part | Files | What |
|---|---|---|
| A. Key presses | new `cockpit/keypress.py`, new `tests/test_keypress.py`, `cockpit/runner.py`, `cockpit/web.py`, `cockpit/settings.py` | **Built.** `POST /api/key {"key": "decoy" or "noise"}` (its own endpoint, so the ship buttons' tablet switch cannot open it): a fixed list of two ids, never a key name from the page. Reads the player's binding, refuses without a keyboard one, unless Star Citizen is in front, out of a ship, with the pause menu open, or with `keys_on` off; a tablet also needs `keys_lan`. One chord down and up with `SendInput` scan codes, always released, 350 ms gap, logged in `actions.log`. Switches from the PC only, off by default |
| B. Explicit on and off | `cockpit/actions.py`, `tests/test_actions.py` | The eight `v_power_set_*` actions, allowed only if the game lists them |
| C. The Deck tab | new `cockpit/static/deck.js` and `deck.css`, small hooks in `index.html`, `cockpit/web.py`, `tools/build.ps1`, page tests | Tab "Deck", shown only when switched on (`deck_on`); the Pilot page and alert strip as in the mockup, fed by the real fields; hold, feedback, lost link; a setup window with the three switches, the two keys found and what is missing. Also alone with `/?tab=deck&bare=1` |
| D. Mock and docs | `cockpit/mock.py`, README, `tools/START-HERE.txt`, Help, the docs of the Handover protocol | A scene with a missile warning, falling shields and a count that falls on a launch; what the key presses do and do not do |

**Changed the same day (owner):** `deck_on` is gone, the Deck is a tab like the others (tab picker), and one switch turns the buttons on (`docs/DECISIONS.md`).

**Left for later:** the setup window of part C. The switch is in Settings, and a key without a binding says "No key set".

### The test in the game (part A)

The installed app does not have it: quit mobiCockpit, then from the project folder `.venv\Scripts\python.exe -m cockpit.app` (its own window and HUD, same settings and paired tablets; `-m cockpit` has no window and no HUD). Ask the owner before taking their port.

1. In the game, set a keyboard key for decoy launch and noise launch. Start the game normally, not as administrator.
2. On the PC: Settings, tick "Let buttons control my ship".
3. Sit in the pilot seat of a ship, somewhere launching is allowed, with the game in front. On the tablet open the Deck tab (or the bare `/keytest`) and tap Decoy, then Noise.
4. Write down: did the count fall, by how much, did the page say "Launched", does the joystick button still work, and was the missile lamp ever seen lit.

Do not release before this test: what the README says about Decoy and Noise was never seen to work.

### Order, with a gate

1. **A, then a test in the game before anything else is built:** the owner binds the two keys, and a bare test page on the tablet launches one decoy and one noise. Passes if the count falls by one launch each. If the game does not take the key press, stop and decide again.
2. B and C, each by one `implementer`; then `reviewer` and `verifier` as in `CLAUDE.md` (tier Full).
3. D, a test build, the owner's test in the game. Release only on the owner's word.

### Done when

- Off by default: with the button switch off nothing can be sent, from any device.
- A test proves that telemetry alone never sends anything, that only the two ids are accepted, and that a tablet without `keys_lan` is refused.
- No key is sent, and the button says why, when: no keyboard key, game not in front, connection lost, pressed too fast.
- Keys are released even when sending fails half way; no key stays down.
- "Launched" shows only after the count falls; otherwise "No launch seen" after 1.5 s.
- No button moves during an alert. All controls 44 px or more; nothing clipped at 1024x768, 1180x820, 1280x800 and 1920x1080.
- Buttons without a state in the telemetry show none. Nothing is guessed.
- All tests pass, and the owner launched a decoy from the tablet in the real game.

### Left for later

The other pages, automatic switching, the pin and editing (releases 2 to 4). Until then the page tabs and the pin of the mockup are not shown. Burst size also waits for release 2.

## 9. Screens (researched 2027-01-01; the owner tried the mockup and said "Build them"; all seven built the same day, tried on fake data only)

The owner asked for several screens that switch by themselves, because one screen of thirty keys is not optimized. Compared: GameGlass, CIG's StarDeck, Tablet Deck, SeatDeck, and two more from search results only; the live keybinds and our logs. Nearly all split by **activity**, and none found has a screen of its own for starting, landing or hauling.

| Screen | Shows by itself when | Keys, in order (K = the player's own key, the rest official) |
|---|---|---|
| **Flight** | Pilot seat and no other rule fits | Flight ready, All power, Thrusters, Gear, VTOL, NAV, SCM, Quantum, Star map, Ping, Lights, Doors, Call ATC, Docking, Limiter |
| **Combat** | Pilot, SCM, gear up, not landed, outside armistice, for 3 s | Decoy K, Noise K, Shields, NAV, Gimbals, In view K, Subtarget K, Unlock K, More missiles K, Reset missiles K, Weapon power K, Shield power K, Engine power K, Balance K, Decoupled |
| **Mining** | Operator mode mining, ship data present and powered | Laser type, Consumables 1 to 3, Module, Jettison (hold), Scan, Ping, Gear, Lights |
| **Salvage** | Operator mode salvage, same checks | All heads, Left, Right, Fracture, Disintegrate, Spacing + and -, Axis, Gimbal, Reset gimbal |
| **Scan** | Operator mode scanning, same checks | Scan, Ping, Focus - and +, Hail, NAV, SCM, Quantum, Star map, Lights |
| **On foot** | On foot or EVA | Helmet, Flashlight, Visor wipe, MobiGlas, Star map; Wave, Salute, Point, Agree, Disagree |
| **Systems** | Never; by tap only | Weapons, Shields, Thrusters, Door locks, Night vision; G-safe, ESP, Stability, Proximity, Decoupled; Limiter and - and +, Stagger, Lead / lag |

**Mockup:** `docs/mockups/deck-screens.html` (made-up state). Always five keys in a row, two or three rows, and every row is one named group, so a place means the same kind of thing on every screen.

**Changed from the first idea:** Start / Land and Travel became one Flight screen. No landing signal is reliable (`is_landed` was missing in a hangar), and the two share most keys.

**Rules**
- 15 keys at most on a screen. All keys of one screen have the same size; fewer keys are bigger. At least 22 mm for the frequent ones (about 95 % hits without looking, from a study seen only in quotes).
- A fixed bar with the names of the screens, the lit one, and Auto or pinned. It never moves. The alert strip stays on every screen and still brings Decoy and Noise during a missile warning.
- The first match wins: nothing (offline, loading, menu, downed or dead, a missile warning, a finger on the screen), pinned, on foot, scan / mining / salvage, Combat, Flight. 1 s delay, 3 s into and out of Combat. A screen opened by hand stays until the situation changes (StarDeck does the same).
- Never jump because of a missile warning (decided 2026-12-31).

**Traps found**
- Operator mode says `mining` for about 5 s after sitting down in a ship that cannot mine: wait for the role, the ship's data and `shipPower`.
- In the pilot seat SCM always reads as combat, so the Combat rule also fires on a quiet SCM flight. The weakest rule: the owner judges it in the game.
- **Cycle hostile (5) and attackers (4) share keys with the weapon presets**, one of which can be an EMP: left out until tried safely.
- F5 to F7 and R do something else when held; our press is 60 ms and was never tried on them.
- Mining, salvage and targeting names are not in `actions.BUTTONS` or `keypress.KEYS` yet (rule 1 already allows them, `docs/DECISIONS.md` 2026-12-31).
- A crew and turret screen waits: no crew or gunner seat was ever logged.

**Order:** a mockup of all screens, then Flight, Combat, On foot and Systems with the switching, then Mining, Salvage and Scan.

Sources: gameglass.gg/games/star-citizen, updates.gameglass.gg (the redesign and its complaints), github.com/cig-oss/sc-stardeck-plugin (ideas only), github.com/Julius0054/tablet-deck, github.com/lawnd4rt/SeatDeck. Weak spots: no Reddit or Spectrum thread was read, and nobody publishes how often each button is used, so the order of the keys is a judgment.

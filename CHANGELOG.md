# Changelog

All notable changes. Versions follow [Semantic Versioning](https://semver.org/); the version string lives in
`cockpit/__init__.py`. Targets Star Citizen LIVE 4.10 and 5.0.

## [Unreleased]

## [0.7.20] - 2027-01-02

- **New:** on the Deck more buttons come up at the top by themselves and flash when you need them: Quantum while you line up a jump and when it is ready, Shield power when the shields are low (with a key set for it in the game), and Flight ready while the ship has no power. Decoy, Noise, Shields and Gear already did.
- **Changed:** the Deck's urgent buttons also blink, slowly, when Windows' animation effects are off. Before, they only got a still outline.
- **Fixed:** the HUD no longer stutters while a 3D ship or armor is being built (the first time you use it after a game update).
- **Fixed:** after Quit the app could, rarely, stay behind as a window that did not respond. It now ends as soon as everything is saved.

## [0.7.19] - 2027-01-01

- **Changed:** the Flight and Land tags now go by what the game can send at you, ships or people on foot, where its files list that. Patrols and defend-and-escort contracts get a tag, and ship heists are Flight/Land. The other contracts still go by their internal names.
- **Fixed:** contracts to defend fuel tanks and the like, to destroy outlaw supplies, and some orders for ship mining and ship salvage were tagged Land in the text pack and on the Missions tab; they are Flight. To get the right tags in the game, press Apply again in Settings, Text pack.

## [0.7.18] - 2027-01-01

- **New:** the Missions tab shows the facts of the exact contract you accepted instead of a range over all with that title: the blueprints it can give and their chance, the cargo it can ask for, which contracts come before and after it, and whether it is illegal or cannot be shared. Read from your own game files.
- **Fixed:** on the Missions tab the contract you track showed only its name and objective when the text pack adds tags to titles. It now shows its details too, and is no longer listed a second time under the other contracts.
- **New:** choose which tabs show, with Tabs at the end of the tab bar; each device keeps its own choice.
- **Changed:** one switch for every button that does something in your ship, "Let buttons control my ship", also for your paired tablets. Off until you turn it on; tap a Deck button on the PC and it asks.
- **New:** a Deck button says "No change" when the game accepted the tap and the ship did not react.
- **New:** a tap the Deck turns away is logged with its reason in `actions.log`.
- **New:** the Deck tab: touch buttons on seven screens (Flight, Combat, Mining, Salvage, Scan, On foot, Systems) that switch by themselves with what you do, or stay when you pin one. The buttons show the state of your ship and flash when it matters (missile, shields off, gear up). Decoy, Noise, targeting, missile count and power balance press the keyboard keys you set in the game.
- **New:** the text pack can start from StarStrings, the community text file by MrKraken, and adds mobiCockpit's own extras on top, such as the Flight / Land tag. The app downloads it from its GitHub page when you press Apply, and with "Keep it current" ticked it follows new versions while the game is closed. If you already keep a text pack current, tick "Start from StarStrings" in Settings, Text pack and press Apply.

## [0.7.17] - 2026-12-28

- **New:** the HUD's clock window has an alarm (a time of day) and a timer, each with a note of your own, for a break or the end of the evening. The PC plays a sound three times, and the HUD shows it for a minute. Set them in HUD Manager, General, Clock window, Setup, also from a tablet. The clock format moved there too.
- **Changed:** the missile and hit warning is now two, Missile warning and Hit warning, each with its own switch, sound, HUD line and overlay. In a long fight you can switch the hit warning off and keep the missile warning. What you had set applies to both at first; for new players the hit warning starts switched off.
- **New:** the 3D figure on On foot shows the weapons and tools you carry, where the game puts them: on your back or backpack and at your thighs.
- **Changed:** the figure stands with its arms at its sides, and the backpack sits where the game has it. The 3D shapes are made again once, which takes a little longer than before.

## [0.7.16] - 2026-12-27

- **Changed:** tablet access is switched on and off in Settings (and in the setup guide), on the PC only.
- **Removed:** from the tray menu: Open in browser, Tablet access, Pair a tablet, Pop out and HUD. Pop-outs open with a right-click on a tab, the HUD is in HUD Manager. Click-through for pop-out windows is gone.

## [0.7.15] - 2026-12-27

- **Fixed:** on a tablet, switching between Power, Computer, Ship, Sensors, Aim, Travel and Seat on the Flight tab no longer resizes the page.
- **Changed:** the smallest labels on the Flight tab are bigger, lighter and in a plainer font, on the PC and on a tablet.

## [0.7.14] - 2026-12-27

- **Fixed:** the setup guide now says that the game's telemetry must be switched on once (Options, Comms, FOIP, VR & Head Tracking, Game Telemetry: Yes). It is off by default, and without it the app waited forever. If the game runs and sends nothing for a minute or two, a banner says where the switch is.

## [0.7.13] - 2026-12-27

- **Changed:** the in-game contracts drawer works on its own: it shows and opens with its hotkey also while the In-game HUD is off. A hotkey group hides it only when you put it in that group. If your HUD is off now, the drawer starts switched off; turn it on in the HUD Manager.

## [0.7.12] - 2026-12-27

- **New:** three hotkey groups on the HUD Manager (Hotkeys): pick any HUDs for a group, record a key, and that key hides and shows them together. Each group also has a switch. A HUD in two groups shows while either is on.
- **Changed:** the in-game contracts drawer never takes a click: the mouse always goes to the game, and only its hotkey opens and closes it. It no longer closes by itself. Without a hotkey it stays closed.
- **Changed:** the contracts drawer has its own Setup window on the HUD Manager, with its switch, hotkey and place. It was part of the In-game HUD window.

## [0.7.11] - 2026-12-27

- **Changed:** the MFD shows one page at a time (Flight, Power, Weapons, Gear and doors) with the status lamps on top, in lines instead of cards. Popped-out MFD windows work as before.
- **Changed:** Missions, Haul, Mining, Refinery, Earnings, Server and Activity are drawn in lines instead of cards: the tracked contract with its steps on top, haul stops as a route, refinery orders on one clock, the key server numbers large, and the rest folded away.
- **Changed:** the Hangar is a list of your ships with the chosen one large beside it.
- **New:** the HUD Manager is now a breaker panel: every HUD has a switch, its live value and a Setup button, with a sub-tab for each group. Each group has a main switch, and Mute everything cuts them all, critical warnings too; both give everything back as it was. The bottom bar shows what is off.
- **New:** an overlay can come up only on alerts, or stay up with the live value while the game is open (for example your aUEC balance). Overlays you already use stay as they were.
- **Changed:** a HUD that is switched off shows and sounds nothing; "Alerts on" in its Setup window still turns off only the warnings.
- **Changed:** an overlay with nothing to show, such as the altitude far from the ground, hides instead of showing dashes.

## [0.7.10] - 2026-12-26

- **Fixed:** the colors of your vitals, shields, hull, hydrogen, G-load, radiation, ping, packet loss and server fps now change at the limits you set for their alerts, also the ones set for one ship. Until now they used fixed limits, so a value could look fine while its alert warned.

## [0.7.9] - 2026-12-26

- **Fixed:** a copy unzipped from the download opened in your web browser instead of its own window.

## [0.7.8] - 2026-12-26

- **Changed:** the download is now one zip that updates itself: unzip it, run it, and click Update now when a newer version exists. The installer is no longer offered; copies installed with it keep updating.

## [0.7.7] - 2026-12-26

- **New:** `errors.log` in the logs folder records the app's own errors, so a problem leaves a trace. It holds the kind of error and the place in the app's code, nothing about you or your game, and stays on your PC.
- **Fixed:** a hydrogen reading without a value could freeze the dashboard and the HUD while they still said "streaming".
- **Fixed:** one unexpected error no longer ends the telemetry log, the Hangar or the death log until the next start.
- **Fixed:** a settings, hangar, death log, server history, refinery or loadout file that another program (a virus scanner, a backup) holds for a moment is no longer taken for empty or damaged. The app leaves it alone and reads it again.
- **Fixed:** a damaged file is always kept beside the new one (its name ends in `.bad`), and an older kept copy is not replaced.
- **Fixed:** a power cut right after a save can no longer leave an empty file.
- **Fixed:** window and HUD settings changed in two places at once are both kept.
- **Fixed:** the last minute of flight time and records in the Hangar is saved when you quit.
- **Fixed:** if the app or the PC stopped while the text pack was being written, the pack could later be taken for your own original text. It is now recognized, and the backup of your file is always complete.
- **Fixed:** the text pack says so when `global.ini` is read-only, and a try that fails leaves no extra copies.
- **Fixed:** the Options tab offers its backups also when your options file is missing.
- **Fixed:** a damaged or wrongly edited setting can no longer keep the dashboard from loading. A value of the wrong kind is ignored, and refused when something sends it.
- **Changed:** the dashboard's own web server is stricter: other websites cannot show it inside their pages, and a device that hangs or opens far too many connections cannot slow the app down.
- **Changed:** a tablet is now paired once. Settings and the setup guide on the PC show a QR code and an 8-digit code; scan or type it, and the tablet stays paired. Devices that are not paired see nothing, and Settings can forget a device. **After this update, reload the page on your tablet and pair it.** Tablets are also no longer told your game folder.
- **Changed:** while mobiCockpit runs as administrator, tablet access, Launch Game and installing updates are off, and Settings says why. The drawer hotkey works as before. Your choices return when you start it normally.
- **Changed:** error messages in the app are plain words; the details go to `errors.log`. `actions.log` now has a size limit (one older file is kept).
- **Fixed:** the Options tab always offers the newest backup of both files; many backups of `user.cfg` no longer hide those of your options file.
- **Fixed:** injuries you cleared no longer come back when their file is locked by another program while the app starts.
- **Fixed:** when an option cannot be saved, the message says what really happened, names the backup, and tells a read-only file from a locked one or a full disk. A failed try no longer leaves an extra backup.
- **Fixed:** the Keybindings and Options tabs no longer stay on "reading" or an error until you restart the app; they try again after a minute.
- **Changed:** Settings now shows a problem with the alert overlays or the throttle controller.
- **Changed:** the Feedback form and the privacy policy now say that an approved report is listed in public on GitHub, with the handle you put in Contact. Leave Contact empty to stay unnamed.
- **Changed:** when the game or the dashboard stops answering, the readings on Flight, On foot and MFD are dimmed and marked "Last known readings" instead of looking live. A tablet whose connection hangs now reconnects by itself.
- **Fixed:** a setting changed while the connection is down is kept and sent again, and Activity says so.
- **Fixed:** the message about a failed change on the Options tab stays until your next action.
- **Fixed:** closing the HUD or throttle window while it waits for a hotkey no longer leaves your hotkeys off.
- **Changed:** small gray text, off lamps and empty fields are lighter and easier to read. An amber lamp has a thick bottom edge and a red one is filled in, so you can tell them apart without the color.
- **New:** better use without a mouse or without seeing the screen: the first alert is announced to screen readers, buttons and fields have names and say what is on or open, Lock works with Enter and Space, and Escape closes the menu, a drawer or the setup guide.
- **Changed:** with Windows' or the tablet's "reduce motion" setting on, nothing on the dashboard flashes or pulses.
- **Fixed:** the switches on the Options tab and a few other small buttons are easier to hit on a touch screen.
- **New:** the app's folder now holds its license and the licenses of everything it is built with (`licenses`).
- **Changed:** the privacy policy lists everything a paired tablet can change, including ship buttons when you allow them there.
- **Changed:** after a game update the app reads the game's database for one purpose at a time, which should need much less memory.
- **New:** Display has a Size for the PC layout too: 100 to 150 % for the tabs with lists. Flight, On foot and the MFD always fill the window, so Size is greyed out there and says why.
- **Changed:** ping, packet loss and server fps turn red at the limits you set for the Connection alert.
- **Changed:** the text pack makes a dated copy of `user.cfg` before it adds its one language line, and looks again right before every write whether the game has started.
- **Changed:** the telemetry passphrase is sent only to an address on this PC (matters only with `--target`).
- **Changed:** the app rests while the HUD, the overlays and the throttle bar are off.
- **Changed:** `telemetry.log` lines carry the offset from UTC, so flight time is counted right around a clock change.
- **Fixed:** signing out of Windows or shutting down is no longer held up by the app, and it saves first.
- **Fixed:** a tablet that has the page open stops getting data as soon as tablet access is switched off.
- **Fixed:** when another program answers on the game's first telemetry port, the second one is tried.
- **Fixed:** a value the page cannot read no longer stops the rest of the page.
- **Fixed:** the Keybindings and Options lists no longer lose your place every 10 seconds.

## [0.7.6] - 2026-12-26

- **New:** a touch layout for tablets, landscape and upright, on the Flight and On foot tabs: bigger text and buttons, one status line, no side handles (Loadout and All contracts are buttons), and nothing important below the screen.
- **New:** a side-by-side layout for short, wide screens such as a Corsair Xeneon Edge.
- **New:** Display settings (in the menu, or Settings): Layout, Size and Buttons side, kept per device. Auto needs no setup.
- **Fixed:** the text pack no longer keeps or restores a StarStrings file left by an old version as your original text; it is renamed aside instead.
- **Fixed:** the text pack now refuses to write when it cannot tell whether Star Citizen is running.
- **Fixed:** the bottom bar no longer cuts off the clock; on a phone it takes two rows.
- **Fixed:** the alert banner no longer covers your location and ping on the On foot tab, which shows the warning itself.
- **Fixed:** on a short, wide strip the Flight button column no longer scrolls by a few pixels.
- **Fixed:** a bogus radar altitude no longer shows as tens of thousands of kilometres. The box falls back to sea level and says so.
- **Fixed:** on a tablet or phone the alert banner no longer covers the tab buttons. Phone tab buttons are at least 44 px wide.
- **New:** a red **Feedback** button: report a bug or suggest something from inside the app, no account needed. Nothing is sent until you press Send.
- **Changed:** the name is now just mobiCockpit, without the byline.

## [0.7.5] - 2026-12-24

- **On foot without armor:** the figure is now a person in 3D (the game's standard male body in shorts, from your own game files) instead of a drawing that looked armored. The drawing is gone for good: the person shows first and each piece of armor appears on it when it is ready, with a short note in the first seconds after a game update. It says "No armor worn", empty slots have no label, and an empty kit is one line, "Nothing carried".
- **Fixed:** on the On foot tab the Damage card could be cut off at the bottom. It and the Drug level card now show on the left, under the surroundings; when both show, they keep to the essentials so they fit.
- The Missions tab's tooltip no longer says it shows your server (that is under Ops, Server).

## [0.7.4] - 2026-12-23

- **Setup guide:** the first time you open the app (and once on each tablet) it walks you through the game folder, the telemetry passphrase, tablet access with a QR code, the tabs, alerts and the header buttons, ticking each as it works. Skip it whenever you like; run it again from Help or Settings.
- The RRR reminder shows 1 second after you land instead of 5.
- The Help text for the Flight tab now describes the 3D ship.

## [0.7.3] - 2026-12-23

- On some non-English Windows (German, for one) the check whether the game is running could fail while it was closed, breaking the Launch button and related settings. Fixed.

## [0.7.2] - 2026-12-23

- The 3D armor on the On foot tab now starts facing you, not from behind.

## [0.7.1] - 2026-12-23

- **Your ship on the Flight tab:** the ship you are in now stands in the middle of the view in 3D, with its engine pods and tools: drag to turn it, tap it for the shield and hull settings. The shield arcs turn with it and the maker and model show below. It is made on your PC from your own game files (nothing from the game comes with the app); the first time takes a few seconds (up to half a minute for the largest), with a note under the ship meanwhile. The heading sits in a thinner compass at the top, and the old shields card shows the shield and hull figures in large type.
- **Your kit, as a list:** on the On foot tab it now sits under the tracked contract: weapons with their spare magazines, other gear such as your med gun and multitool, and supplies.
- **Throttle bar only when seated:** it shows while you sit in a ship or ground vehicle (and while you arrange the HUD).
- **Your armor in 3D:** the On foot figure now shows the real shape of what you are wearing, read from your own game files on your PC (nothing from the game comes with the app). Take your helmet off and a standard head shows (not your own face). Drag to turn it; injured parts turn red or amber. The first time takes a few seconds. Without it, the drawn figure shows as before.
- **All your weapons on the On foot kit bar:** each with its spare magazines, not just the first one.
- **A cleaner On foot tab:** your suit is now the centrepiece, with oxygen, water, health, food and heart rate shown once, under it. The surroundings are on the left, the tracked contract and events on the right. The drug level shows only when you are not sober, the damage readout only when you are hurt or were hit lately. The gauge bars, health ring and 60-second graph are gone.
- **Suit figure on the On foot tab:** a figure in the middle shows the armor you are wearing, slot by slot with the item names, and fills an injured body part red (tier 1) or amber. Tap it for the armor settings, or an injured limb for the injury settings. Where it shows, the big INJURED word no longer appears.
- American spelling: "armor" throughout.

## [0.7.0] - 2026-12-23

- **One layout on every tab:** the Loadout drawer on the left, the tab's content in a framed centre and the Contracts drawer on the right, with the same cards and selected buttons everywhere. A drawer stays open or folded as you move between tabs.

## [0.6.13] - 2026-12-23

- **Steadier altitude warning:** it no longer flickers between PULL UP and LOW ALTITUDE over broken ground or buildings. It still sounds at once, and steps down after 3 seconds of higher readings.

- **HUD from your tablet:** with LAN access on, a tablet can now change HUD and overlay settings and arrange overlays. The drawer hotkey, restart as administrator, pop-outs, updates and Launch Game stay on the PC.
- **Better on a tablet:** bigger tabs, buttons, checkboxes and fields; the top bar wraps instead of shrinking; hold a finger on anything to read what it does.
- Fixed: the Options tab could stop with an error when no options file was found.

- **HUD Manager filters:** show Flight, Ship combat, On foot, Industry or General, only what is switched on, or search by name. The clock, location, contracts drawer and combat HUD lines are listed there too.

- **Industry tab** for miners, salvagers and haulers: a hauling board by destination with a "deliver here" popup, a mining guide from the game files that follows your seat (ship, ground vehicle or on foot), refinery order timers, and an earnings ledger.

- **Ship combat HUD line:** in a fight the HUD strip shows hull, weakest shield face, decoys, noise, boost, speed and kills. Switch it in HUD settings.
- **Shield face callout:** the shield warning names the weak face and the strongest one to turn toward the enemy.
- **Target down and score:** ship kills and disables are confirmed from the game log, with a session tally on the Flight tab; a lost ship is reported.
- **Ship check** when you leave armistice low on countermeasures, hull or fuel, and a **fight debrief** after each fight.

## [0.6.12] - 2026-12-22

- **Combat HUD line:** on foot outside armistice zones the HUD strip shows health, med pens, grenades, spare magazines and drug level in place of food, water and temperature. Switch it in HUD settings.
- **My loadout:** save your standard combat kit in the Combat kit dialog; you're told what's missing when you respawn or leave armistice.
- **Death recap:** after a death or knock-down, how fast it went, how many hits, where, and how long you'd been alive.
- **Drug level warning** before another med pen tips you into an overdose.
- **Check log:** `logs\checks.log` records what the combat features showed, on your PC only, to help track down a wrong warning or count.
- **Fixed:** the restricted area warning stayed on after the game moved you out of one ("you've been relocated").
- **Location box on the in-game HUD:** to the right of the strip, like the clock on the left, shows where you are (the last part of the location); long names shrink to fit. Switch it in HUD settings.
- **For FPS combat, seven new warnings** on HUD Manager, each with sound, HUD line and popup window: taking damage, injuries (with a Clear button), your combat kit (weapons, fire modes, magazines, med pens, grenades), a kit check when you leave an armistice zone, restricted areas and crimes, armour against the outside temperature, and combat contract objectives. The On foot tab shows your injuries and a one-line kit. Counts come from the game log, so used pens and grenades may not be subtracted.

## [0.6.11] - 2026-12-22

- **Silence alarm** now also quiets PULL UP and missile warnings (for landing at an outpost), on the PC and the tablet together; the next warning sounds as usual.
- A button tapped on a tablet now ticks on your PC (in your headset) instead of on the tablet.
- The RRR reminder is now a warning like the others, on HUD Manager (or tap its chip on the Flight tab): on/off, sound, HUD line and its own popup window. It blinks when it appears and the app plays its sound on your PC.
- **Fixed:** hydrogen showing 0% with a low-fuel alarm when the game sends no fuel level: it now shows "--".

## [0.6.10] - 2026-12-22

- The Connection overlay lists every connection reading and highlights the ones making the link unstable.
- New **Hints** button: marks everything on the dashboard that can be tapped.
- New **HUD Manager** tab: every warning and popup window in one place, with its settings.
- Overlay windows scale up on screens taller than 1440 and keep their relative place when the resolution or monitor layout changes.
- **Fixed:** Quit in the tray menu could leave the app running with its icon still there.
- **Alerts for almost everything:** gear up, fuel, shields and hull, countermeasures, missile and hit, oxygen, health, food, water, surroundings, G-load, connection, quantum, zones and CrimeStat, contract, aUEC changes and play time. Tap the readout to set on/off, sound, thresholds (separately per ship if you like) and, in the app on your PC, a HUD line or its own overlay window.
- **Settings is one short page:** alerts, the HUD and the throttle bar moved to the HUD Manager tab (with an on/off switch per alert), the text pack has its own window, and the duplicate sound and pop-out controls are gone.
- **Silence alarm button** for critical vitals (tapping a gauge now opens its settings).
- **Altitude warning, rebuilt:** tap the Altitude box on the Flight tab to set it. LOW ALTITUDE below your Warning height, PULL UP with a repeating alarm below your Emergency height (height above the ground), on every tab. The Altitude box now shows that same height above the ground. It stays quiet on take-off until you have climbed to the Warning height once, and when landed, with the gear down or in quantum. Optional: the warnings just above the in-game HUD, or a click-through overlay window (drag and resize it while the settings are open; a slider makes it see-through). It replaces the old "Pull-up alert" switch.
- **StarStrings is no longer used:** the app no longer fetches or updates any game text; your own text pack is the only one. If an earlier version put a text file in your game folder it stays there but is no longer kept current, so after a game patch it can have missing text: open Settings, Text pack and press Apply (your own pack) or "Use the game's own text". The "Use my own text pack instead" tick is gone.
- **Text pack, more in it:** `[!]` before illegal goods, "Silicon (Raw)" instead of "Raw Silicon", and in contract descriptions the ace pilot chance and the scan signature of the ores asked for. Apply again to get them.
- **Text pack, fixed and faster:** building takes about 5 seconds instead of 13; an empty PTU folder no longer makes Apply report a failure; one channel failing no longer hides that the other was written; a different `g_language` in `user.cfg` is pointed out; new button "Use the game's own text".
- **Server:** Bad figures on the Server tab are colored: green is fine, amber is poor, red is bad (server fps under 20 amber, under 10 red). Ping, packet loss and frame times are colored the same way, as are your own fps and video memory.
- **Server is its own sub-tab under Ops** (it left the Debug tab) and shows everything the game exposes about the server: region, shard, build and build date, session environment, time connected, address, last drops, and with Debug Info on, ping, packet loss, data in and out, server fps, frame times and hitches, your fps, frame times, GPU time, video memory, game state and mode, universe time.
- **The On foot visor no longer shows the loadout** (it is in the drawer). Footnotes such as the loadout's "names are the game's own" line, the Server card's player-count note and the Hangar's explanation line are gone.
- **Tabs regrouped:** the tab bar is now Flight, On foot, Missions, Ops and HUD Manager. Flight has the sub-tabs Cockpit and MFD; the new Ops tab holds Activity, Hangar, Options and Debug. Right-click still pops a tab out where that is possible.
- **Loadout drawer replaces the Vehicle drawer.** Items are named the way the game names them ("Arclight Pistol", "Venture Core Executive") instead of tidied class names; the names are read from the game files on your PC.
- **Hangar:** the maker buttons are a drop-down, and the cards have Size (S, M, L) and Columns (Auto, 1 to 4) like the MFD.
- **Activity:** the Deaths card has a Clear all button; it asks before it forgets every recorded death.
- **New look across the dashboard:** the glass vignette and scanlines, corner brackets, a lit header, chamfered tabs with a glowing underline, a sub-tab strip, and glass dialogs, to match the visors.
- **MFD, Missions, Activity and Hangar tabs and the Loadout and Contracts drawers have a glass look, closer to the Flight and On foot visors:** gradient panes with a faint reflection, scanlines and corner brackets, spaced cyan captions with a fading rule, lit status tiles on the MFD, segmented vitals and fuel bars, mission cards with a segmented progress bar (one segment per objective), and Hangar cards with a glowing top edge.
- **HUD: the contracts drawer has the visor look.** Glass panel with a faint reflection and scanlines, curved corner brackets, one card per contract with an accent edge, a segmented progress bar (one segment per objective) and the reputation tag, captioned Location and Server sections, and a tab handle with a count pill and an arrow. As many contract cards as fit are shown, then "+N more in the dashboard".
## [0.6.9] - 2026-12-20

- **HUD: RRR reminder above the HUD.** After you land in an armistice zone, a blue strip above the in-game HUD reminds you to repair, rearm and refuel (about 15 seconds, once per landing). Switch: Settings, HUD, or the tray HUD menu.
- **Options > Comms, FOIP, VR & Head Tracking** now lists your 69 chosen options (microphone and voice, head tracking, Tobii, Faceware, local services and telemetry) with the same switches, drop-downs and sliders.
- **Options now has the game's six sub-tabs** (Game Settings, Graphics, Audio, Controls, Keybindings, Comms, FOIP, VR & Head Tracking). Keybinds moved inside it as Keybindings. Graphics, Audio, Controls and Comms are placeholders until you pick the options you want.
- **Options tab shows your chosen options:** 135 of them in the game's own menu wording and order, as switches (on/off), drop-downs and sliders with the menu's real ranges. A slider cannot go outside what the game's menu allows, and the app refuses such a value even if asked.
- **New Options tab:** every option in the game's Options menu (graphics, audio, controls, flight, head tracking and more) in one searchable list, with the value you have now, the game's default, and the console variable behind it. Passwords, tokens and account ids are never shown. Where the game has no label for an option the page says the name is our guess. **On/off options are switches** (click to flip), and a number far from the game's default (10 times more or less, or the opposite sign) asks before it is saved. **Changing options (off by default):** tick "Let the Options tab change the game's options" in Settings, General, and click a value. It only works while Star Citizen is closed (a banner says so), changes one option at a time in your `attributes.xml` or `user.cfg`, keeps a dated backup copy next to the file first, can restore the last backup with one click, and logs each change. It never edits secrets and never works from a tablet.

- **Flight tab:** the quantum message is now the word QUANTUM with the state, percentage and ETA underneath, and the big warning words are smaller, so none of them spills behind the speed and altitude boxes on a tablet.

- **On foot: the Helmet button shows whether your helmet is on.** It lights up (with a lamp on its right) while the helmet is on. The state is read from `Game.log`, where the game moves the helmet to a hand port when you take it off and back to the helmet port when you put it on. It can lag a moment, and stays unlit until the log has shown the helmet once. (The live telemetry still has no helmet field.) Flashlight has no such record, so it stays a plain button.

- **On foot tab: connection readout and drug level.** The ping, packet loss and server fps pill is now the same as on the Flight tab (same colours and limits), and LINK UNSTABLE shows as the one word when ping is over 250 ms, loss over 5 % or the server under 10 fps. The right edge has a Drug level box: a three-step meter from the game's intoxication level (sober, mildly intoxicated, intoxicated, overdosed), plain advice (stop healing with med pens), how long you have been at this level, the highest level seen and the last three changes. INTOXICATED and OVERDOSED also show as the one word.

- **Flight tab: pull-up alert, RRR reminder, Flight ready button.** A fast descent that would reach the ground in under 4 seconds (gear up, not landed, not in quantum) flashes PULL UP with a repeating alarm; flying below 40 m at speed shows LOW ALTITUDE. After you settle on a pad in an armistice zone, a reminder to repair, rearm and refuel shows for about 15 seconds. Both have a switch at the top left of the Flight tab. FLIGHT READY is now a tall button beside NAV, SCM, Gear and Lights.

- **Flight tab on a tablet:** the group tabs (Power, Computer, Ship, Sensors, Aim, Travel, Seat) are now big, evenly spaced touch targets, and the location has its own row so a long place name is no longer cut off.

## [0.6.8] - 2026-12-20

- **The Flight tab is now a pilot's visor, like the On foot tab:** the same glass and one fixed layout instead of cards. Top: your location, ping, packet loss and server fps (while the game's Debug Info is on), master mode and the ten status lamps. Left: shields (each face in a ring around your ship), hull, hydrogen, boost and G-load. Middle: heading, speed and altitude tapes, empty until something matters, then one big word (missile warning, hit, hull or shields low, quantum, landing, link trouble). Right: weapons and countermeasures (still flashing on a missile warning). Bottom: NAV, SCM, Gear and Lights always in reach, every other button in a tab (Power, Computer, Ship, Sensors, Aim, Travel, Seat) with bigger targets for a tablet. The drag-and-resize cards and "Reset card sizes" are gone.
- **A short tick sounds when you tap a ship or on-foot button** (a low note if the tap was refused; follows the Sound button), the On foot tracked contract is now a card in the middle of the visor (title, giver, the objective wrapped, a progress bar, time left) with the last few game events (Downed, Respawn, vitals warnings) listed under it, and the On foot location no longer names the jurisdiction twice ("microTech" under "... > microTech > New Babbage").

## [0.6.7] - 2026-12-19

- **The On foot tab is now a helmet-visor view:** oxygen, water and food gauges and the suit's surroundings on the left, health, heart rate and a worked-out damage readout on the right, location, Armistice, CrimeStat, connection and your tracked contract along the top, your loadout and recent events along the bottom. The middle stays empty until something matters (DOWNED, DEAD, MENU OPEN, CRITICAL HEALTH, LOW OXYGEN, NO AIR); hits flash the screen edge and low health pulses (a steady tint with reduced motion). The pilot panel is now a drawer on this tab too. The middle now has a location breadcrumb (system, planet, moon, place), your tracked contract's objective, and a 60-second trace of health, oxygen and heart rate with a tick for each hit; the damage box lists your last five hits. With Ship and on-foot buttons switched on (Settings, General) a strip under the loadout taps helmet, flashlight, visor wipe, MobiGlas and star map through the game's own action calls (plain taps: the game says nothing about whether the helmet is on or the flashlight lit).
- **Flight cards can be moved and resized:** drag a card by its title, drag its corner grip to resize, both snap to a grid like the MFD tab (a dashed box shows where it lands, cards in the way move down); double-click a grip to put one card back, Settings > Reset card sizes puts all back. The display-only cards (speed, altitude, heading, G, fuel tiles and Defenses) are smaller by default so the buttons get the room; Countermeasures is unchanged.
- **Launch Game no longer locks the app folder:** the RSI Launcher it starts now gets its own folder as its working folder, so while the launcher runs you can still update or replace mobiCockpit.
- **The Flight tab is now a fighter cockpit:** warning lamps and master mode across the top, power and the flight computer on the left, speed, altitude, heading, G, fuel and Defenses (each shield face, hull) in the middle, weapons, countermeasures and sensors on the right, a switch panel along the bottom. The pilot panel folds into a drawer on the left (open it from the edge or the PILOT chip) so the screen is all ship. The countermeasure card flashes on a missile warning with your own launch key shown (touch it to stop the flashing).
- **Ship buttons (Settings, General; off by default):** every flying button the game allows (power, NAV/SCM, flight computer modes, speed limiter, gear, VTOL, lights, doors and locks, weapon aiming options, radar ping and scan, quantum drive, docking and ATC requests, seat modes), through the game's own telemetry API (turn on Game Telemetry Actions in the game's Options). One tap is one action. The game offers no countermeasure or weapon buttons, so there are none. A tablet can use them only if you tick that too.

## [0.6.6] - 2026-12-19

- **The Hangar shows the game's own ship names** ("Aegis Gladius" instead of AEGS_Gladius), read from the game's text file on your PC; the class stays under the name. Where the game has no text for an exact version, the closest name is shown with a ≈.
- **Contract titles can carry a [Flight] or [Land] tag** (Settings, Text pack, its own tick box): a guess from the contract's type, so you can tell before accepting whether it is in a ship or on foot. About two thirds of contracts get a tag; career boards, courier boxes and some gathering contracts are left untagged. The Missions tab shows the same word.
- **Missions tab shows what an active contract can pay:** a line under each contract with its reputation range, item rewards (like Merc Scrip), cooldown, blueprint chance and rank, read from your own game files. The game log names a contract only by its title and one title covers several contracts, so it is a range, never one contract's exact number; contracts it cannot match show nothing.
- **Your own text pack (Settings, Text pack; off by default):** the app can build the game's English text file on your PC from your own game files, with component names like `Civ/2/D RPEL`, missile tags like `[IR3]`, and contract titles and descriptions showing the reputation paid, blueprint rewards and cooldowns. Each part has its own tick; Preview writes nothing; Apply keeps a backup of the file that was there and refuses while Star Citizen runs; Restore puts it back. When on, the StarStrings updater is paused. Nothing is downloaded.
- **Hangar names are exact, and cards show each ship's role and career** ("Light Fighter · Combat"): the app now reads the game's own database file on your PC once per game update (about 10 seconds in the background). If a future update changes that file's layout, names fall back to the text-file lookup.
- **Aopoa's Nox and Khartu-al get the Xi'an colours** (their class prefix is `XIAN`, which had no entry, so they showed the default blue).

## [0.6.5] - 2026-12-19

- **The contracts drawer shows ping, server fps and client fps** under the server line (the game's own figures, only while Game Telemetry Debug Info is on).
- **The HUD's flight bar is less crowded:** the fuel, quantum and boost cells are wider, so "BOOST 100%" no longer runs into its neighbour (the bar is about 60 px wider).
- **RSI colours revised:** white and a blue-grey lavender (the screen's panels), not orange, which only accents the real display.
- **One shared manufacturer colour table** for the page and the HUD (`cockpit/makers.py`), so a colour is changed in one place.
- **The HUD clock icon is the maker's secondary colour,** and the thin outline is a little thicker (about 1 px, still thinner than the corner ticks).
- **The HUD outline is the maker's full secondary colour** (it was the primary blended a third of the way toward it), brighter than before; the corner ticks stay the primary.
- **The HUD bar's divider lines use the maker's secondary colour**, solid and 2 pixels wide (before, they were the primary, faint and 1 pixel; the secondary only tinted the frame outline).
- **Tumbril colours match the game's own MFD:** orange primary and cyan secondary, sampled from a screenshot of the Tumbril display, on the page and on the in-game HUD. Aopoa ships get their colours on the page now too (the table had the wrong key).
- **Ground vehicles show up in the side panel and the MFD:** in a Nova, Cyclone or Ursa the left panel names the vehicle and its maker instead of "No vehicle", and the MFD Weapons panel lists its weapons (the game does send those, though nothing else).
- **Shows where you are, and where it happened:** the place name from the game (for example "New Babbage, microTech") is a chip in the page header and footer and a Location line in the contracts drawer of the HUD; the star entry that only repeated the system is dropped. Each death and each dropped server connection now records the place you were in.
- **Uses the game's own location, server and contract data (Star Citizen 5.0):** the Zone card shows where you are (system, planet, moon, place), your jurisdiction and armistice from the game, not only the HUD notices. The Server card on the Debug tab shows the game's shard name plus ping, packet loss and server fps (when Game Telemetry Debug Info is on). The Missions tab shows the contract you track (title, giver, objective, progress, time left), and the Status card shows your seat mode (flight, gunnery, mining, scanning and so on). Game.log stays as the fallback.

- **Faster, calmer connection:** the app tries the game's documented port (2942) first, so it connects sooner after the game starts. It counts a resent frame once, tells you when the game's frames stop for 8 seconds (paused, loading or frozen) instead of staying "connected", and retries gently (1 s, doubling to 10 s) instead of every 2 s. A passphrase you just typed is tried immediately.

- **Debug tab server note corrected:** the game does report ping, packet loss and server fps in its stream when Game Telemetry Debug Info is on (not shown here yet); only player counts are never sent. The decoder also reads packed lists of numbers (the shield faces) one value per item, ready for a shield display.

- **Works with the game's new telemetry passphrase:** Star Citizen 5.0.205 (the 2026-12-18 patch) refuses the telemetry stream unless the app sends the passphrase the game shows in Options, Comms, FOIP, VR & Head Tracking. Without it the app showed offline. It now asks for the passphrase in a banner (type it once, it is remembered), reads it from `user.cfg` when you set `server.game.telemetry.passphrase` there, and asks again if the game makes a new one. The passphrase is stored on your PC only and is never shown on the page or sent anywhere but the game.

- **Ground vehicles are recognised:** a Cyclone or Ursa sends no vehicle data, so the app did not know you were in one. It now reads the vehicle from the name of the seat you sit in, so the dashboard and HUD use the maker's colours (Tumbril for a Cyclone), the Hangar counts it when you drive, and the Server card can name it. You are still treated as on foot (no Flight tab or flight HUD), because a ground vehicle sends no speed or altitude; the Flight and MFD tabs now say "Ground vehicle: Cyclone. The game sends no data for ground vehicles" instead of "Not in a vehicle", and the empty MFD panels and the vehicle chip say "No data (ground vehicle)".

## [0.6.4] - 2026-12-16

- **Fix: the Server card's "last ship" is now the ship you piloted:** it used a log line that also fires for NPC ships, so it could name a ship you never flew. It now uses the pilot seat from the live telemetry. Connections recorded earlier lose their stored ship name, and connections read from old logs have none.

- **New Hangar tab:** the ships you have piloted, newest first, counted when you sit in the pilot seat (passenger, co-pilot and turret seats do not count). Each card has a badge in the maker's colours, when you last flew it, your sittings, time piloted and longest sitting, the top speed and peak G seen while you piloted (counted from this version), a star to pin it to the top and a note you can type. Filter by maker; Remove takes a ship off the list (it returns if you pilot it again). History starts from when mobiCockpit first logged your flights.

- **Two colours per ship maker:** each manufacturer now has a primary and a secondary colour (new palette). The primary tints text and highlights as before; the secondary tints the card and panel edges on the dashboard and the HUD frames. Tumbril and Xi'an have colours of their own. On foot, and for unknown ships, both use one default blue on the dashboard and the HUD.

## [0.6.3] - 2026-12-14
### Changed

- **Keybinds opens showing every keybind in one column:** Bound only is now off by default (it hid the actions that have no key) and Columns starts at 1. Both are still yours to change and are remembered.

## [0.6.2] - 2026-12-14
### Fixed

- **Fix: the menu bar never drops Settings to a second row:** in a narrow window (about 900 to 1100 px) the buttons wrapped. The bar now stays on one row and, when the window is too narrow, shrinks as a whole, the same on every tab. (v0.6.0 and v0.6.1 only fixed the size changing between tabs.)

## [0.6.1] - 2026-12-14
### Changed

- **App updates install while the game runs:** the update only replaces mobiCockpit's own files, so the Update button no longer waits for Star Citizen to close. The app restarts for a few seconds (the HUD blinks out), and the banner says so. The StarStrings text update still waits for the game to close, because it writes game files.

### Added

- **Keybinds Columns:** choose Auto, 1, 2, 3 or 4 columns of cards, like the MFD's Columns control; the choice is remembered.

## [0.6.0] - 2026-12-14
### Changed

- **The menu bar keeps one size on every tab:** it grew on some tabs (the page zoom differs per tab) and pushed Settings onto a second row. The header now cancels the tab's zoom, so its size and row are fixed by the window alone.
- **Keybinds tab is organised:** the game's 47 action maps are grouped into nine categories (Flying, Combat, Ship systems, Mining and scanning, On foot, Ground vehicles, Views and cameras, Social and interface, Other), most used first, each foldable, with a button row to jump to one. Rarely needed ones start folded, repeated map names are dropped from the action names, and a new **Bound only** button (on by default) hides the 389 actions that have no key.

### Added

- **Countermeasure burst size:** the Countermeasures panel (Flight and MFD) shows "last launch N" under the decoy or noise count and the Activity log records each launch. The game sends only the count, so the burst size is worked out from how far the count fell (drops within about a second are one launch); it follows your burst setting live, and a refill or a ship change never counts.
- **Help page:** a Help button in the header (or press `?`) opens a short page (about 340 words): what the tab you are on shows, one line for each other tab, what each header button does, windows and tablet, and what to try when something is wrong. Tabs and the MFD Size and Columns controls have hover hints. The README and START-HERE now cover every tab.

## [0.5.3] - 2026-12-13
### Added

- **Death log:** a Deaths card on the Activity tab lists each time you died or were downed (also when the game sends no event and your health simply reaches zero), the last readings before it (ship or on foot, speed, G, oxygen, temperatures, zone) and how long until you respawned or got back up. It never guesses a cause, because the game does not say. Kept on this PC in `deaths.json`.
- **Drag MFD panels to rearrange them:** grab a panel's title and drop it on another panel's slot; it snaps into that slot of the grid (the columns come from Size, Columns and the window) and the others shift along. The order is remembered per window, and a "Reset order" button restores the default.

## [0.5.1] - 2026-12-13
### Added

- **MFD tab and detachable MFD windows:** a new MFD tab shows ship-system panels (flight data, power, status lights, flight computer, weapons, countermeasures, gear and doors, with boost output and the weapon preset number) as large cells that fit any window or screen by themselves. A Size control (Auto, S, M, L) and a Columns control change it by hand. Right-click a panel, or use "New MFD window", to open panels in windows of their own: up to four at once, each remembering its panels, size and place, with an opacity slider and Pin. The tray's Pop out menu can tile them on one monitor.

## [0.5.0] - 2026-12-13
### Added

- **HUD option "keep showing while the game is running"** (Settings, HUD, and the tray): with "Hide unless Star Citizen is in front" on, the HUD no longer hides when you alt-tab to a screenshot tool, as long as the game's window exists. It only looks at window titles and classes; it never opens the game's process.

### Removed

- **Location window removed from the HUD** (and the `location` setting, the Settings and tray toggle, and the Game.log location parsing behind it): it only worked in major cities and near the Stanton bodies, so it was empty or wrong everywhere else.

## [0.4.0] - 2026-12-09
### Added

- **Keybinds tab:** every action in the game with its default keys, plus your own changes on top (keyboard, joystick, gamepad, mouse), searchable and filterable (Unbound, Changed by you). Read-only: the defaults are read once per game update from `Data.p4k` on disk (a few seconds, then cached) and your keybind file; nothing is ever written to the game.
- **Contributing:** `CONTRIBUTING.md` and a README section say plainly that forks, changes, suggestions, corrections and bug reports are welcome (the license stays MIT).

## [0.3.7] - 2026-12-07
### Changed
- Card resizing snaps to a finer grid (twice the columns, rows of 79 px, so half the step it was). New saved-size key; sizes set with the first version are dropped.

### Added
- The pilot/vehicle card on Flight and On foot is resizable too: drag the bar on its right edge (snaps to 50 px steps, 300 to 800); the page scale follows. Double-click the bar to reset.

### Added
- **Resizable cards** on Flight and On foot: drag the grip in a card's bottom-right corner; the size snaps to the grid's columns and rows (a dashed box previews it), other cards repack around it. Double-click the grip to reset one card; Settings, General has Reset card sizes. Sizes are kept per tab on this device.

### Changed
- The pilot/vehicle card on Flight and On foot is about twice as wide (700 instead of 300 design px). The page's scale is set against a wider design width on those tabs, so the other cards shrink to fit beside it; Missions and Activity are unchanged.

### Fixed
- The word CONTRACTS on the drawer handle no longer hangs past the bottom of the window; it sits right under the contract count.

## [0.3.6] - 2026-12-07
### Added
- The HUD (strip, Clock and Location windows, contracts drawer) takes the colour of the ship's manufacturer while you are in a ship, like the dashboard.

### Fixed
- The contracts drawer slides smoothly (it was redrawn at 15 fps, so the 0.18 s slide was about three frames); it now redraws about 60 times a second while moving, and eases into place.

## [0.3.5] - 2026-12-07
### Fixed
- The update banner and Settings now say "Close Star Citizen first" and disable Update now while the game runs; before, the click failed without a word (Velopack could not swap the files and relaunched the old version).

## [0.3.4] - 2026-12-06

### Added
- **Location window** to the right of the HUD strip: place, then SYSTEM > BODY (for example New Babbage, STANTON > MICROTECH), read from `Game.log`. Setting "Location window" (tray and Settings), on by default.
- **Clock window** to the left of the HUD strip: local time, 24-hour or 12-hour (Settings and tray).

### Removed
- The expanded HUD panel. The one-line strip is the only HUD format; the "Collapsed" setting is gone.

## [0.3.3] - 2026-12-06

### Added
- **Launch game** button (app window only): starts the official RSI Launcher, and is shown only while Star Citizen is not running. Only a click on this PC starts it (rule 15).
- The left (vehicle) panel folds to a strip on Missions and Activity, like the contracts panel; both panels have a bold arrow button to fold and open them.

### Changed
- The Server window moved from Missions to the left half of the Debug tab; the raw stream and pins are the right half.
- The telemetry connection text (connecting, streaming, no telemetry) moved from the header to the top of the Debug tab.
- The contracts panel starts folded.
- The Sound button reads "Sound on" from the start instead of "Sound on, click page".

### Removed
- The Classic (free-form card) view, with its layouts and Edit layout, Export and Import controls.


### Changed
- Settings, Updates and the README now say plainly that GitHub sees your IP address when the app checks for an update (no ID, name or setting is sent).
- `mobiCockpit.exe` now has proper file properties (product name, version, publisher), which Windows shows and code-signing programs require.
- Releases are now built by GitHub Actions on a clean runner and scanned with VirusTotal before they are published.
- The release installer is packed for 64-bit Windows (`--runtime win-x64`).

## [0.3.1] - 2026-12-06

### Changed
- Settings, Updates shows when the app last checked for a new version. (This release is also the first in-app update test.)

## [0.3.0] - 2026-12-06

### Added
- **In-app updater** (rule 14). New installer `mobiCockpit-win-Setup.exe` (per user, no admin, settings kept). The app checks GitHub for a
  newer version (on by default, one tick in Settings, Updates turns it off), shows a banner, and installs only when you click Update now:
  it downloads, checks the SHA-256, restarts on the new version, and on any failure keeps the old version running and names the failing stage.
  The plain zip stays available and only shows a notice. Unsigned: see the README.
- **Activity log has its own tab**; the tabbed view scales with the window.

### Changed
- The HUD is always click-through; collapsed or full layout is a Settings toggle.

## [0.2.2] - 2026-12-03

### Changed
- **The HUD snaps to the bottom middle of the screen** by default, whichever version is showing (full or collapsed, flight or on foot), resting
  just above the taskbar and always fully visible. Untick "Snap to the bottom middle" in Settings, HUD, to place it yourself again (Move HUD works
  then, and your saved positions are kept).

## [0.2.1] - 2026-12-03

### Added
- **StarStrings updater.** Settings, General: one button updates the community StarStrings text file (`global.ini`) for LIVE and PTU from the
  StarStrings project on GitHub. It checks the download (size, GitHub's SHA-256, only `.ini` files under `Data/Localization`), keeps a backup of your
  previous file, refuses while Star Citizen is running, and can add `g_language = english` to `user.cfg` if missing. On by default: a check a little after start and every
  six hours (one tick in Settings turns it off), or press the button. This is the app's only network use.

## [0.2.0] - 2026-12-03

### Added
- **Throttle bar.** Shows where your joystick throttle is on a bar over the game, read from your own game controller (read-only: nothing is
  sent to it, no keys, nothing from the game). Pick the controller and axis from a list or let Detect find the axis, reverse and deadzone,
  vertical or horizontal bar, size and opacity, centre-zero colours, two detent marks, two saved places for the bar, hotkeys to hide it and
  swap places, and short sounds (home tick, detent tick, low tone when the controller is lost). Also a throttle readout in the HUD's flight
  panel and collapsed strip. Off by default; costs nothing while off. Settings has a Throttle bar section and an 8-step setup guide.
- **Shard history and last-drop check.** The app now remembers which server each connection was on and how it ended (normal logout,
  dropped by the game or server, or lost: no disconnect in the log), including the last ship you piloted. The Server card tells you whether
  the server you are on now is the one of your last drop (a ship left on another server may not show up), the status chip turns amber when it
  is not, and the HUD drawer has a line for it. Old logs in `logbackups` are read once. Stored on your PC only (`shards.json`), no server
  address. For 30 minutes after a drop the card also shows the community advice (wait about 10 minutes, use Retrieve not Claim), labelled
  as unofficial.

### Changed
- **Simpler Settings.** Three tabs (General, HUD, Throttle) instead of one long page; the everyday controls show and the rest sit in
  collapsed groups that remember being open; every explanation is behind a "? Help" button (off by default).
- Collapsed HUD and the throttle bar each keep their own saved position (the collapsed strip and the full panel snap to their own spots).

### Added (collapsible HUD)
- **Collapsed HUD.** Click the HUD (or tick Collapsed in the HUD settings or the tray's HUD menu) to switch it between the full panel and a one-line strip of icons and values, no bars: on foot health, O2, food, water, heart rate and temperature; in flight speed, altitude, heading, G, H2, QT, boost and the IN FLIGHT/LANDED, GEAR and COUPLED pills. Alerts still show above it. The choice is saved, and the collapsed strip and the full panel each remember their own screen position (switching snaps to the right one). While the HUD is click-through the click is noticed by watching the left button over the panel, and the game receives that click too.

### Fixed
- A text field whose value happened to look like a valid protobuf message (for example a short ship name) could be shown as numbers; the
  schema's type now decides.
- Shard history: a connection that ended back at the menu without a disconnect line now ends at that moment (it took the next log's start
  time), keeps its area, and says "sent back to the menu"; the same/not-your-drop-server check is limited to drops in the last 24 hours.
- Durations such as "1 h 60 min" or "1 h 0 min" for almost two hours are rounded correctly (HUD and dashboard).
- `window.json` is written atomically and a damaged one is ignored; a failing action on the local web API answers with an error instead of
  dropping the connection; changing the game folder while the schema is being read reads the new folder afterwards.
- The HUD no longer copies an unchanged picture 15 times a second (less CPU), and fails cleanly if Windows cannot give it a drawing surface.

## [0.1.1] - 2026-12-03

### Added
- **Server information** (from `Game.log`): a Server card on the Missions tab, a status-strip chip and two lines in the HUD drawer: shard,
  region, game build, connected time, server address (hidden until clicked), last disconnect and the average client fps of past
  connections. The game does not provide server fps, population or ping.
- **HUD (opt-in):** a see-through in-game overlay drawn by the app: a panel that switches between flight and on foot by
  itself, a contracts drawer at a screen edge that expands on click, alerts that always show at full strength. Backdrop,
  outline, labels and values fade separately; fade when calm; size, monitor, edge, click-through, drag to move, hide unless
  the game is in front. Start it from the header, a tab right-click, the tray or Settings. See `docs/HUD.md`.
- **Drawer hotkey:** record a key combination in Settings to open and close the contracts drawer from anywhere. The
  default Compatibility method watches only that combination (a plain F-key such as F10 is allowed, the game still gets
  it); the Standard method registers it with Windows. Settings shows how often it arrived and which window was in front.
- **Restart as administrator** (Settings, tray) for games run as administrator.
- **Pop-out windows:** Flight, On foot or Missions in their own window (right-click a tab, the tray's Pop out menu, or
  Settings); each remembers its place and reopens at the next start.
- **Window transparency:** opacity slider and Pin for every pop-out and for the main window (Settings), saved per window;
  a tray toggle makes pop-outs click-through.
- Dark, header-coloured title bar and a new "mC" app icon (window, taskbar, tray, exe).
- "by TheRealKestryl" in the window titles, tray tooltip, page title and header, Settings and START-HERE (as on the splash).
- Settings shows the tablet address and state, offers pop-outs, and explains refusals.
- `--mock-scene demo|foot|flight|alerts` for the built-in fake telemetry; README screenshots.

### Changed
- Starting the app is 0.6 s faster (the port is bound first; a running copy is looked for only if that fails).
- Windows 11 dark title bar colours; the dashboard draws only what is on screen and only changed values.

### Fixed
- HUD contracts drawer: with no accepted contracts, "No active contracts" and the Server block overlapped.
- Telemetry showed "offline" on LIVE 4.10: the game now serves it on `127.0.0.1:50051` instead of `2942`. The app tries both ports.
- The tabbed header jumped between one and two rows when the status text changed length (the Classic button wrapped): it is now
  always one row and the status text shrinks with an ellipsis.
- Tray menu: the tray thread now works in real pixels, and the menu is opened at the cursor converted for its own window
  (each open is logged to `tray.log`); it popped up far from the cursor on a 125 % display.
- The drawer hotkey did not reach the app while the game had focus with the registered method: Compatibility is now the default.
- Window positions from a minimised or closing window are no longer saved (at 125 % scaling Windows reports -25600).
- Pages opened for one tab (pop-outs, `/?tab=` links) no longer auto-switch to another tab.
- Long words in the Atmosphere and Zone tiles are no longer cut off; vital rows are easier to tap on tablets.
- The build refuses to produce an exe whose modules did not import (a broken exe used to be possible).
- Code review: the `Game.log` reader no longer dies after 50 finished contracts, on odd lines or on a changed game folder;
  two copies can no longer share the port; a damaged `settings.json` is kept as `.bad`; and more (see `docs/PROGRESS.md`).

### Security
- Tablet mode: the game folder and window actions can only be changed on the PC itself; requests must address this PC
  directly (stops DNS rebinding).

## [0.1.0] - 2026-12-02

First public release.

### Added
- Read-only dashboard fed by the game's local telemetry stream (`127.0.0.1:2942`) and `Game.log`: tabs Flight,
  On foot, Missions and Debug, a left rail (ship, health, heart rate, vitals, loadout), a contracts rail and a
  status strip. Auto-switch between Flight and On foot, cockpit lock, deep links (`/?tab=flight&bare=1`).
- Classic view: free-form draggable and resizable cards, per-ship layouts, opacity sliders.
- Contracts, loadout, zone and session summary read from `Game.log`.
- Alerts: critical-vital alarm (click to silence), missile/hit warnings, "no breathable air".
- Native window with tray icon (WebView2), browser fallback, opt-in tablet access on the home network.
- Standalone Windows build (`tools/build.ps1`): no Python needed, no game data shipped; each player generates their
  own field-name map from their own `StarCitizen.exe` on first start and after each game patch.
- Settings dialog (game folder, sound), version in the header, window title and tray tooltip.
- Startup splash and header wordmark in the mobiOverlay / mobiThrottle style.
- Logs in `%APPDATA%\mobiCockpit\logs` for the packaged app; `START-HERE.txt` in the package.

### Safety and robustness
- One copy per port: starting the app again brings the running one forward; a port used by another program gives a
  clear message.
- Tablet mode: the game folder can only be changed on the PC itself; requests must address this PC directly
  (stops DNS rebinding); public-internet clients are refused.
- The `Game.log` reader and the telemetry client survive bad lines and unexpected errors; saved window positions
  are validated; damaged settings are kept as `settings.json.bad`.

### Notes
- The executable is unsigned: Windows SmartScreen shows "unknown publisher" (More info, Run anyway).
- Unofficial; not affiliated with Cloud Imperium Games. The telemetry API is unannounced and may change.

[0.7.20]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.20
[0.7.19]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.19
[0.7.18]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.18
[0.7.17]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.17
[0.7.16]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.16
[0.7.15]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.15
[0.7.14]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.14
[0.7.13]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.13
[0.7.12]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.12
[0.7.11]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.11
[0.7.10]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.10
[0.7.9]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.9
[0.7.8]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.8
[0.7.7]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.7
[0.7.6]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.6
[0.7.5]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.5
[0.7.4]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.4
[0.7.3]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.3
[0.7.2]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.2
[0.7.1]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.1
[0.7.0]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.7.0
[0.6.13]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.13
[0.6.12]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.12
[0.6.11]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.11
[0.6.10]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.10
[0.6.9]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.9
[0.6.8]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.8
[0.6.7]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.7
[0.6.6]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.6
[0.6.5]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.5
[0.6.4]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.4
[0.6.3]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.3
[0.6.2]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.2
[0.6.1]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.1
[0.6.0]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.6.0
[0.5.3]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.5.3
[0.5.1]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.5.1
[0.5.0]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.5.0
[0.4.0]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.4.0
[0.3.7]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.3.7
[0.3.6]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.3.6
[0.3.5]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.3.5
[0.3.4]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.3.4
[0.3.3]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.3.3
[0.3.1]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.3.1
[0.3.0]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.3.0
[0.2.2]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.2.2
[0.2.1]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.2.1
[0.2.0]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.2.0
[0.1.1]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.1.1
[0.1.0]: https://github.com/h2mCoreAi/mobiCockpit/releases/tag/v0.1.0

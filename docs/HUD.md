# HUD / overlay: review, findings and design

> Design record from 2026-12-02; the code wins. Added since: alert lines and overlay windows (`docs/ALERTS_CONTRACT.md`), the clock and location windows, the on-foot combat line and the in-ship combat line (`ship_combat_line`, `docs/SHIPCOMBAT_CONTRACT.md`). A tablet may change HUD settings except elevation and hotkeys (2026-12-23).

Written 2026-12-02 after the owner's first test of the pop-outs; built the same day (commit `43159dd`, hotkey `d3d6d1b`). Rules in `AGENTS.md` still apply (read-only: the HUD only
draws; it never sends input and never touches the game process).

## 1. What the owner asked for

- A **HUD mode**, started as easily as a pop-out, that **auto-switches** between On foot and Flight.
- **Contracts as a drawer**: minimised at the screen edge until its hotkey is pressed, then it expands to all current contracts.
- **Independent fading**: a single transparency slider that fades everything equally makes the HUD useless. Fade the
  *aspects* separately (backdrop, outline, labels, values) so what matters stays visible.
- Parts of it **at the very edge of the screen**, revealed when selected or moused over.

## 2. CIG policy check (needed before any overlay, `docs/HANDBOOK.md` section 5, item 3)

Searched 2026-12-02. **No published CIG rule allows or bans overlays as such.** What exists: Easy Anti-Cheat; a stated
tougher stance on tools that read or manipulate game data; permanent bans for cheating and for tools that exploit the
game. Community overlays exist (for example "Star Citizen Overlays", a transparent Ops HUD with a compact mode and a
click-through lock). Overwolf-style overlays **hook the game's renderer**; that is the category anti-cheat dislikes.

What the mobiCockpit HUD does and does not do:

| It does | It never does |
|---|---|
| Draw its own separate, always-on-top window (like a second app) | Inject into, hook or read the game process or its renderer |
| Read the game's own local telemetry stream and `Game.log` (already the app's basis) | Send keys, mouse or game actions |
| Pass mouse clicks through to the game (click-through) | Take focus from the game (windows are no-activate) |

This is the same risk class as the existing second-screen dashboard plus a topmost window; it is **not** risk-free and
CIG could change its mind. **Owner accepts that risk by using it; it stays opt-in (off by default).** A HUD only shows over
the game when Star Citizen runs **Borderless/windowed**; over exclusive fullscreen no overlay of this kind can appear.

## 3. What players want from a HUD or overlay (research and common practice)

Sources: Overwolf product guidelines, Discord's overlay redesign, Tobii "clean UI", stream-overlay guides, the Star Citizen
Spectrum threads on overlays/companion apps, GameGlass/Titan ACS reviews.

1. **Glanceable, minimal**: few numbers, big, high contrast; nothing that needs reading. Clutter loses.
2. **Never block play**: click-through by default, no focus stealing, no popups.
3. **Opacity is a design problem, not a slider**: semi-transparent widgets bleed the scene through and hurt legibility
   (Overwolf warns against it). Keep text solid; fade backgrounds/frames/labels; guides suggest backdrops at ~70% or
   less. A uniform fade to invisible is the classic failure.
4. **Fade what is calm, never what is urgent**: "clean UI" fades idle elements (Tobii default 20%) and restores them on
   attention. Alerts must always be full strength.
5. **State-aware**: show what matters now (on foot vs flying); hide the rest.
6. **Edge docking and reveal**: secondary info lives at the screen edge and appears on hover/click.
7. **Position, size, per-element visibility remembered**; an edit/lock mode to move things; hide when the game is not
   focused.
8. **Star Citizen specific**: ship state both ways is impossible (no API for controls), but players want status:
   speed/altitude/heading/G, fuel/hydrogen/quantum, gear, power, missile/hit warnings, and **mission objectives** at a
   glance (mobiGlas is too slow in flight). Contracts as a drawer matches this.

## 4. Review of what existed vs those wants

| Want | State before this work |
|---|---|
| Glanceable HUD mode | Missing: only a full dashboard window |
| Auto context (foot/flight) | Existed in the dashboard (auto-tab), not in a HUD |
| Contracts at a glance | A rail/tab in the dashboard; no edge drawer |
| Window opacity | One whole-window slider: fades text with the background (the owner's complaint) |
| Click-through | Tray toggle for pop-outs only; all-or-nothing (removed 2026-12-27) |
| Fade idle, alerts full | Missing |
| Remembered position, edit/lock | Pop-outs yes; no HUD |
| Hide when game not focused | Missing |
| Edge dock + reveal | Missing |
| Alerts | Existed in the dashboard (banner, alarm) |

## 5. Technical findings (why the HUD is not a web page)

Experiments with the existing window stack (pywebview / WebView2):

- Whole-window alpha works (used for pop-outs) but fades *everything* equally.
- A transparent WebView2 background shows the form's colour, not the desktop (grey 240 measured).
- DWM glass behind it gives a static dark glass, not the game.
- Colour-key transparency is not honoured by WebView2's surface (keyed pixels stayed visible).

So an HTML window cannot be see-through per pixel here. The HUD therefore **draws itself**: Pillow renders each layer and
a layered Win32 window shows it with **true per-pixel alpha** (the same technique as the startup splash). That gives exact
independent fading of backdrop, outline, labels and values, real click-through, and no browser process.

## 6. Design

**Two small windows, no big transparent canvas** (Overwolf's own guidance: several small overlays beat one big one):

0. **Altitude warning** (2026-12-22): two optional pieces from the Altitude box's dialog (rule in `cockpit/altitude.py`): a line in the alert strip above the main HUD (needs the HUD on), and its own small overlay window, independent of the HUD, shown in a ship seat and click-through. While the altitude dialog is open it can be dragged, and resized by its bottom right corner (the page asks every second; the app locks it again 4 s after the asking stops). Opacity (25 to 100%) is a slider in the same dialog.
1. **Main HUD**: one line (the only format since 2026-12-06; the expanded panel was removed) that switches by context. *Flight*: speed, altitude, heading, G, hydrogen/quantum/boost bars,
   gear, landed/flying, coupled, MISL/HIT lights. *On foot*: health, oxygen, food, water, heart rate, body temperature.
   A reserved alert strip above it shows warnings at full strength, flashing. Click-through when locked.
   **Colour:** every HUD piece takes the manufacturer's colour while you are in a ship (`hud.accent_for`, the same table as the dashboard, `cockpit/makers.py`; manufacturers the dashboard leaves at its default keep the HUD's own light blue; on foot it is the default). The throttle bar keeps its own look.
   **Drawer animation:** the HUD loop runs at 15 fps, but while the drawer slides only the drawer is redrawn, about 60 times a second, eased (`_drawer_fast`).
   A **clock window** sits directly to its left (same look: clock icon, the PC's local time, LOCAL TIME below). Settings `clock` (on by default) and `clock24` (24-hour by default; off gives 12-hour with AM/PM), in its own window (`#clkdlg`, Setup on the HUD Manager's Clock window row). It reads the PC's clock, nothing from the game.
   It has one **alarm** (a time of day) and one **timer** (1 to 1440 minutes), each with an optional note, both one-shot (`cockpit/clocktimer.py`). The second line shows the next one instead of LOCAL TIME. When due: the sound (`clock_sound`) three times, 5 s apart, played by the PC also while the HUD is hidden; for 60 s the clock window blinks amber and the alert strip has a line. With the clock window switched off, muted or hidden by a hotkey group, both stay quiet.
The location window (setting `place`) is the same box against the strip's right edge: only the last part of the location, in a fixed width, the name shrinking to fit.
2. **Contracts drawer** at a screen edge: a slim tab (count badge). Its hotkey, and nothing else, slides it out to list
   every active contract with its open objectives, and closes it again. Always click-through (owner, 2026-12-27; before that a click opened it).
   Its settings are its own window on the HUD Manager (`#drwdlg`); since 2026-12-27 it needs no main HUD (`_drawer_frame`), and only its own switch, a main switch or a hotkey group it is in hides it. Size, fade, monitor and "hide unless Star Citizen is in front" are the main HUD's.

**Four independent layers**, each 0 to 100 %: Backdrop, Outline, Labels, Values (text and bars). Alerts ignore all of them.
**Hotkey groups** (owner, 2026-12-27): `hotkey_g1` to `hotkey_g3` each hide or show the HUDs the player put in that group. They are watched also while nothing shows, or a hidden HUD could not come back. State and members: `docs/ALERTS_CONTRACT.md`.
The hotkeys (drawer, groups, throttle bar) share one method: *Compatibility* (default; watches only that combination's key state, takes nothing, works while the game has focus, a plain F-key is allowed) and *Standard* (`RegisterHotKey`; needs a modifier; the game never sees the combination; did not reach us over the owner's game, probably because it is elevated). Plus **Fade when calm**: everything eases toward a chosen level when nothing is wrong and the pointer is away, and returns
at once on an alert or pointer. No layer can go fully invisible by accident (minimum 0 % allowed per layer on purpose,
because "text only" is a real preference, but Values has a 30 % floor and alerts are never faded).

**Start it**: header *HUD* button, right-click a tab, HUD Manager. Everything is configured from Settings (HUD
section) and remembered: layers, size, drawer edge and height, monitor, auto/flight/foot, hide when the game is not in
the foreground, edit (drag to move) and lock.

## Standard for HUD elements and their settings (owner, 2026-12-22)

**The checklist to work from is [UI_STANDARD.md](UI_STANDARD.md).** The text below is how it was first written down.

The owner settled these on the altitude warning and wants them applied to future HUD elements, overlays and settings windows. Reference build: the Altitude box, `#altdlg`,
`cockpit/altitude.py` and the altitude window in `cockpit/hudwin.py`.

**Settings**
1. Tap the readout on the dashboard to open its own settings window. No separate menu entry is needed to find it.
2. The window offers, in this order: an on/off for **alerts only** (the display stays), a **HUD** toggle (a line just above the in-game HUD, warnings only), an **Overlay** toggle (its
   own window; since 2026-12-27 only on alerts, or always while it has a value), an **Overlay opacity** slider, then the element's own thresholds.
3. Every change applies and is saved at once; there is no Save button.
4. Use visible controls. No right-click or other hidden gestures on a window (tried 2026-12-22, rejected).

**Overlay windows**
5. Click-through and never taking focus, except while its settings window is open. Then it can be dragged, and resized by its bottom right corner. No "Move" switch.
6. While it can be dragged, a grip shows in the bottom right corner. The shape is kept and the contents scale with the size.
7. Position, size and opacity are remembered. The unlocked state is not: the open window keeps asking for it, so it can never stay clickable over the game.

**What it shows and says**
8. The number shown is the one the warnings use; another measure appears only as a fallback, labelled.
9. Two thresholds: a soft warning (one tone), and an emergency whose alarm repeats for as long as it lasts, on every tab, until alerts are off.
10. Quiet when it cannot matter (here: landed, gear down, quantum), and no alarm merely for taking off.

Not yet brought in line, and only on the owner's word: the main HUD, the contracts drawer and the throttle bar. When a second overlay is built, move the unlock lease and the
opacity/size/position keys (altitude-only today) into shared code; the drag and resize handling in `hudwin.Overlay` is already general.

## 7. Not done / ideas

- The drawer hotkey (recorded on the HUD Manager; see DECISIONS.md for why it exists and why Compatibility is the default).
- More widgets (power, weapons, loadout), per-widget enable.
- Voice/sound variants for alerts; colour-blind palettes.
- Over exclusive fullscreen nothing can be shown; no workaround is planned.

## Keep showing while the game runs (2026-12-13)

Setting `game_running` (off by default), used with `game_only`: the HUD stays visible while the game's window exists (title starts with `Star Citizen`, window class `CryENGINE`; found by `hudwin.game_window_exists`, an `EnumWindows` pass over titles and classes), so alt-tabbing to a screenshot tool does not hide it. No process is opened (H1).

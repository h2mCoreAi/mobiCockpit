# mobiCockpit UI standard: HUD elements, overlays and settings windows

The owner's rules (settled 2026-12-22 on the altitude warning). Use them for every new HUD element, overlay or settings window, and when the owner asks to bring an
existing one in line ("apply the UI standard to X"). The owner can change any of them; change this file when they do.

## Checklist

**Opening and settings**
- [ ] 1. Tapping the readout on the dashboard opens its own settings window.
- [ ] 2. Order in the window: the HUD's own **switch** (off: no alert, HUD line, overlay or sound; owner, 2026-12-27), on/off for **alerts only** (the display stays), **HUD** toggle (warnings just above the in-game HUD), **Overlay** toggle (own window), **Show** (only on alerts, or always while the game is open and the value applies; not for alerts about a moment), **Overlay opacity** slider, then the element's own thresholds. Leave out what does not apply.
- [ ] 3. Changes apply and are saved at once. No Save button.
- [ ] 4. Visible controls only. No right-click or other hidden gestures (tried, rejected).
- [ ] 5. What only works in the app on the PC is disabled elsewhere, with a short note saying why.

**Overlay windows**
- [ ] 6. Click-through during play, and it never takes focus.
- [ ] 7. Draggable and resizable only while its settings window is open. No "Move" switch.
- [ ] 8. A grip in the bottom right corner while draggable. Resizing keeps the shape and scales the contents.
- [ ] 9. Position, size and opacity are remembered. The unlocked state is not: it must end by itself if the window stops asking.

**What it shows and says**
- [ ] 10. The number shown is the one the warnings use. Another measure appears only as a fallback, labelled.
- [ ] 11. Two levels: a soft warning (one tone), then an emergency alarm that repeats for as long as it lasts, on every tab, until alerts are off.
- [ ] 12. Quiet when it cannot matter (altitude: landed, gear down, quantum), and no alarm merely for taking off.

## Scaling (owner: extremely important, everything must work at any resolution)

- [ ] 13. Draw everything from one scale factor, never fixed screen pixels. Text, bars, grips and gaps scale together.
- [ ] 14. The base size follows Windows display scaling, and grows on screens taller than 1440 (`hudwin.overlay_scale`), so it reads at 4K with 100% scaling.
- [ ] 15. The player's resize is a multiple of that base (0.6 to 3 times), with the shape kept and the contents scaling.
- [ ] 16. A position is saved with the screen it was set on (`hudwin.Spots`). After a change of resolution or monitors it returns to the same relative place, never off every screen.
- [ ] 17. Default places fit 720p to 4K without overlapping where the screen has room.
- [ ] 18. Dashboard views and settings windows work from a 390 px phone to 4K: wrap or scroll, never clip.
- [ ] 19. Before calling it done, check 1080p, 1440p, 4K, 100% and 150% scaling and two monitors, and say which of these were really tried.

Known limit: with monitors at different display scaling, overlays use the primary system scaling. The main HUD, drawer and throttle bar have not been checked against this section.

## Discoverability (owner: nobody should have to click around to find what works)

- [ ] 20. Everything clickable either looks like a button or carries the small corner notch (`[data-tap]`, or class `cue`, in `index.html`), shown only while the header's **Hints** button is on. No notch on anything that does nothing, and none while Lock makes it inert.
- [ ] 21. Every alert or popup window is listed on the HUD Manager tab (automatic for anything in `alerts.REGISTRY`) and opens the same settings dialog from there. **Touch first (owner uses a tablet):** every control at least 44px by a finger, nothing only on hover, right-click, double-click or keyboard (holding shows the `title`). Give a new id its group in `alerts.CATS` and `HM_CATS` (a test checks); a new HUD piece that is not an alert goes in `alerts.PARTS` and `HM_PARTS`. Each is one row there: switch, name, live value, Setup.
- [ ] 22. Keep Settings to one short page (owner: long settings make people give up). A new warning or overlay is configured on the HUD Manager, not in Settings; anything bigger than a row or two gets its own window.
- [ ] 23. Usable without color, mouse or sight: text uses `--dim` or lighter, off states `--off`, and a level also has a mark. A toggle is set with `onOff`, a clickable element that is not a button goes through `asButton`, and every field gets an `aria-label`. A new flashing element needs nothing for reduced motion: one rule stops them all (the Deck's urgent keys are the exception: a slow blink by color alone, owner, 2027-01-01).

- [ ] 24. No box unless it is something you press (owner, 2026-12-27): everything else uses lines, spacing and light. The HUD Manager is the first tab built this way; the others follow `docs/UI_REVAMP_PLAN.md`.

## Page framework (owner, 2026-12-23: every tab feels like one app)

- Every tab is three columns in `#dash`: the Loadout drawer (`#rail`), the centre (`#center`) and the Contracts drawer (`#contracts`). Under 900 px they stack, centre first. Drawers are open or folded the same way on every tab. Detached windows show the content only.
- A new tab puts its body **inside `#center`** and only switches its own `display`. No margins, scrolling, width cap or frame of its own: the centre pane provides them. Flight and On foot fill the centre with their visor instead.
- No cards for new content in the centre (owner, 2026-12-27, item 24): headings, thin divider lines, label left and value right, folds for the extras, as on the HUD Manager, MFD, Hangar and Missions tabs. One fixed width per tab, so nothing jumps. Buttons are `.hbtn`; the selected one takes `.on`.
- Do not repeat the tab's name as a heading: the tab bar says it.

## Reference build: the altitude warning

| Part | Where |
|---|---|
| Settings, limits, the alert rule | `cockpit/altitude.py` |
| Settings window, sounds, unlock requests | `cockpit/static/index.html`: `#altdlg`, `altCfg`, `altPlace`, `altTick` |
| Overlay: drag, resize, click-through, lease | `cockpit/hudwin.py`: `Overlay` (`drag`, `on_sizing`, `on_sized`), `Hud.place_overlay`, `_overlay_frame`, `Spots` |
| Overlay picture and grip | `cockpit/hud.py`: `render_altitude` (every other alert: `render_card`); HUD lines in `alerts()` |
| Saved keys | `altitude` (page may write, from the PC or a tablet), `altitude_spot`, `altitude_size` (app only) |
| Tests | `tests/test_altitude.py` |

The unlock lease, dragging, resizing, positions and sizes are shared by every alert overlay (`hudwin`): a new alert needs no window code.

## Existing UI

Not yet checked against this list, and changed only on the owner's word: the main HUD, the contracts drawer, the throttle bar, and the other settings windows.

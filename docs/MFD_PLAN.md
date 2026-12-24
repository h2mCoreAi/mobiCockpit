# MFD tab: plan (2026-12-13)

> **History:** built and released in v0.5.1, drag-to-reorder in v0.5.3; the owner has tried it. The code and `AGENTS.md` section 8 win.

Status: **built 2026-12-13 (steps 2 and 3 of section 6; the live telemetry audit of section 5 is still open, and the owner has not yet tried it on the game).** Approved in principle by the owner on 2026-12-03 (`docs/DECISIONS.md`); the owner asked for this plan on 2026-12-13. Read `AGENTS.md` first.

## 1. What "MFD" means here, and the honest finding

A multi-function display is a screen of ship-system panels you glance at while flying. What we know of the reference dashboard's MFD tab comes only from its public README (a tab named MFD, panels that can be popped out); we have not seen its pages (rule 9). So this plan is our own design.

**Finding: the telemetry offers no new ship data for an MFD.** The Flight tab already shows speed, altitude, vertical speed, heading, G-load, hydrogen, quantum (always empty on LIVE), the Ship card, Countermeasures, Power, Flight computer (IFCS) and Weapons (`updateFlightTab`, `index.html`). Hull, shield level, ammo, heat, quantum progress, targets and power pips are not sent (`docs/TELEMETRY.md` "Limits"). So an MFD tab is mostly a **different arrangement of data we already have**, built for a small second screen or a pop-out per panel, not a new data source. That is a good fit for "much lighter": no new network, file or input code.

## 2. Goal

Glanceable single-purpose panels the player can put on a second monitor or tablet, each usable alone as a pop-out, at a size that stays readable from a seat. Read-only. Nothing the game does not say (rule 6).

## 2b. Owner's answers (2026-12-13)

- Screens: 1920x1080 now (the 1440p monitor is being repaired), 2560x1440 at 125 % scaling later. Both must look right with no change; Auto defaults are tuned on 1080p first, then checked at 1440p/125 %.
- **Main point: detach several MFDs and show them on one monitor at the same time.** So multiple MFD windows are the core feature, not a follow-up; the MFD tab inside the main window is the "all panels" view and the pop-outs are the product.

## 3. Proposed panels

Each panel is one `mkCard`, fed by fields already decoded. Paths from `docs/TELEMETRY.md`.

| Panel | Fields | Notes |
|---|---|---|
| Power | `3.2.9.1..9` (powerplants, engines, weapons, coolers, life support, gravity, sensors, shield generators and emitters) | Same data as the Flight Power card, larger, on/off only (no pips: not sent) |
| Status lights | `3.2.7.1..10` (PWR WPN THR SHLD COOL QDRV RADR PROX HIT MISL) | The COOL light's meaning is an open question: label it as a guess, as now |
| Flight computer | `3.2.8.2.*` IFCS enabled/active pairs | Already on Flight; MFD can show the unused ones if they carry data (see section 5) |
| Weapons | `4.4[]` name, powered, ready; `4.3` preset name; `4.1.*` settings (gimbals locked, staggered fire and so on) | No ammo or heat on LIVE: do not draw bars |
| Countermeasures | `4.5[]` decoy and noise counts | Real counts, no maximum: no progress bar (rule of thumb in `AGENTS.md` section 8) |
| Gear and doors | `3.2.8.1.2` gear, `.3` VTOL, `.4` transformation, `3.2.6` doors open and lock state, `3.2.5` lights | Doors and transformation may not be used yet; check they actually arrive on the owner's ships |
| Flight data | speed, altitude, radar altitude, vertical speed, heading, G, boost | A "tape" style readout; Flight already has these as tiles |

Default MFD layout: Power, Status lights, Weapons, Countermeasures, Gear and doors in a grid; every panel can also be opened alone.

## 4. How it fits the app (small change)

- New tab id `mfd` next to Flight and On foot, built with `mkCard` in a grid like the other tabs, with an `updateMfdTab()` called from `updateDash()` only while the tab shows (drawing rule in `AGENTS.md` section 8).
- **Several MFD windows at once (core feature):** today a pop-out is a whole tab and there is one window per tab (`runner.POP_TABS`, `/?tab=X&bare=1&pop=1`). Change to: any number of MFD windows, each showing one panel, or a small fixed group of panels the player picks (for example Power + Status lights), opened from a right-click "Pop out this panel" on any MFD card, from the tray and from Settings. Each window is an instance with its own id (`mfd1`, `mfd2`, ...), its panel list (names from a fixed list, never free text), its size, position, opacity and Pin, saved in `window.json` and reopened at start like the pop-outs today (`pop_open`/`pop_close`, `clean_popouts`). `/api/popout` and `/api/window` take the instance id; a test per behaviour in the style of `tests/test_settings.py`. Each window runs the same read-only page against the one local server (extra windows cost a WebView2 view each; measure memory with four open and cap the number of MFD windows at four (owner, 2026-12-13); the open action says so when the cap is reached).
- **Arranging them on one monitor:** a "Tile on this monitor" action (tray and the MFD header) places all open MFD windows in a tidy grid (2x2, 4x1 or a column, chosen by the monitor's shape) on the monitor the player picks, using the existing per-monitor placement code (`winfx`, `runner.on_screen_xy`; the owner's two monitors have different scaling). Windows stay freely draggable and resizable afterwards; tiling is only a helper, never forced. Because the window sizes are small, each panel uses its compact/normal look automatically (section 4b).
- Optional, owner's call later: a "lock layout" that stops accidental drags, and click-through (the existing per-window toggle, never saved) for MFDs placed over the game.
- Shared panel code between the MFD tab and the Flight tab (same builder, two places) so the two cannot drift.
- Auto-switch (`autoTab`) leaves the MFD tab alone, like Missions and Debug.
- Tablet: works through the existing LAN mode with no change.

## 4b. Screen size: adapts by itself, with an easy override (owner requirement, 2026-12-13)

The MFD must fit whatever screen or window it is on (1920x1080 monitor, tablet, wide strip, a small pop-out) without the owner doing anything, and the owner can change it with one easy control.

**Automatic (default, "Auto"):**
- Reuse what the app already does: `fit()` scales the whole page with the window (min of width/1500 and height/860, 0.7 to 2.5) and cards use container queries. The MFD adds its own base size and its own panel reflow on top.
- Panels reflow by the space they get, not by device type: a wide window puts panels in a row of columns, a tall one stacks them, a narrow strip shows one panel at a time or a single column that scrolls. Each panel has three looks chosen by its own width (compact: value only; normal: value and label; large: adds the secondary lines) so text never overflows and never becomes tiny.
- Text and touch targets keep a readable floor (the `fit()` floor of 0.7; touch screens never go below 1, as today). Anything that cannot fit at the floor scrolls instead of shrinking further.
- Re-checked on every window resize, rotation and when a pop-out is dragged to another monitor (monitor scale can differ: the owner has 125 % and 100 %).

**Override (one tap, remembered per device in `localStorage`, like `dash-tab`):** a small control in the MFD tab's own header, not buried in Settings: `Auto | Small | Medium | Large` (sets panel density and scale), plus `Columns: auto | 1 | 2 | 3`. A pop-out has the same control on its quiet hover bar (`#popbar`). The choice is per device and per pop-out, so the tablet and the monitor can differ.

**Checks:** the usual four sizes plus a very wide strip (2560x720) and a pop-out of 400x300; a resize by hand must never leave clipped text or an empty half screen. The pane's resize emulation does not fire `resize` (`AGENTS.md` section 8), so test by firing the event or loading at each size.

## 5. Checks before building (first audit done 2026-12-13, one ship: results in `docs/TELEMETRY.md`, "Audit for the MFD panels"; more ships still to do) (the telemetry audit)

A quick search of `index.html` suggests these decoded fields may not be shown anywhere yet; confirm each by watching the Debug raw table on a live ship, and write the result into `docs/TELEMETRY.md`:

- `3.2.6` doors (open and lock state), `3.2.8.1.4` transformation, `3.2.8.2.17..19` (G-safe disabled by boost, command behaviour, light amplification), `3.2.8.2.12..15` advanced HUD settings, `3.2.8.3.5.2` boost output, `4.1.*` weapon settings, `4.2` preset index, `7.4/7.5` force-feedback gunfire and stick shaker (a "gun firing" hint, if it moves), `8.1` turret light amplification.
- Which of them move on the owner's ships (Constellation, Sabre, Cutlass tested before). Any field that stays zero on every ship is not shown.
- Ground vehicles and boats: `vehicle.state.type` has GROUND, GRAVLEV and BOAT values. We have not recorded a ground vehicle; that belongs to the Ground tab plan, but the MFD panels must not break when flight fields are missing (show a dash, never a fake zero).

## 6. Steps

1. Telemetry audit above (live, owner flying; record with the existing logger, no code).
2. Add the shared card builders, the responsive reflow and the size toggle (section 4b), and the MFD tab with Power, Status lights, Weapons, Countermeasures, Gear and doors; test with `--mock-scene flight` and a mock frame that has doors and gear.
3. Multiple MFD windows (instance ids, per-window panels, geometry, reopen at start), the "Tile on this monitor" helper, tests; measure memory with four open.
4. Verify at 1920x1080, 1024x768, 820x1180, 390x844 (the usual four), 2560x720 and a small pop-out; owner tries it on the second monitor.
5. Docs: `AGENTS.md` (UI structure, tab list), `docs/PROGRESS.md`, `README.md`, `CHANGELOG.md` `[Unreleased]` (one bullet; two features pile up a release, rule 16).

Acceptance: the MFD fits every tested size on its own and the Auto / size toggle works and is remembered; every panel shows only game-reported values; a missing field shows a dash; several MFD windows can be open at once on one monitor, each with its own panel(s), size and place remembered and reopened at start, and Tile on this monitor arranges them; all test files pass; nothing new is read, written or sent.

## 7. Questions for the owner

1. (Answered 2026-12-13: adapt to any screen, automatically, with an easy override, section 4b; tuned on 1080p first, 1440p at 125 % after.)
2. (Answered 2026-12-13: several detached MFDs on one monitor at once is the main point.) Up to four at once (owner, 2026-12-13), so the cap is four and Tile needs only 2x2, 4x1 and a column. Still open: which panels would you group in one window?
3. Should panels be user-arrangeable (drag, resize like the Flight cards, `dash-gsizes`) or fixed? Fixed is much less work; resizable reuses the existing grid code.
4. Anything specific you saw in the reference dashboard's MFD that we should match in intent? We would only match behaviour you describe, not copy its design (rule 9).

## 8. Not planned

Buttons that press keys or trigger actions (held until CIG supports it, rule 1; the owner was told on 2026-12-13 that Star Citizen 5.0 will let telemetry dashboards send inputs such as pips: check the 5.0 patch notes and schema, then rule 1's specification applies), ammo, heat, hull or shield bars (not in the data), a 3D ship model (large files, against the app's size goal), and anything that needs an account or a server.

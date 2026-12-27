# UI revamp: from cards to instruments (owner, 2026-12-27; step 1 built the same day)

The owner finds the card look overdone ("in all current AI designed websites and apps"). This is the agreed plan: read it whole. Step 1 is built and waits for the owner's look; how it was built is in `docs/DECISIONS.md` (2026-12-27).
Working mockups, on the owner's PC only: `local/mockups/hud-breaker-panel.html` (chosen) and `local/mockups/hud-map-and-mixer.html` (made-up values; the look is a guide, `docs/UI_STANDARD.md` rules for touch and contrast win).

**The rule for the whole app:** no box unless it is something you press. Everything else uses lines, spacing and light. One cockpit, not a set of web cards.

## Step 1: the HUD Manager (built 2026-12-27, with the "Show" choice below)

The owner's request: every HUD gets an easy on/off toggle (not a check box) and a small button to configure it, reachable without opening anything; at the top, simple switches for all HUDs and for each group. "My goal is to make configs super easy to access."

**Layout, a breaker panel** (changed 2026-12-27 after the owner saw it: all groups at once was "really messy", so each group is a sub-tab, one list at a time, and a HUD without a reading shows nothing)
- One column per group: Flight, Ship combat, On foot, Industry, General (`HM_CATS`, `HM_PARTS`). Columns side by side on a wide screen, stacked on a tablet or phone.
- One slim row per HUD, divider lines, no card: **switch, name with the live value under it, Setup button**. The switch never opens anything; Setup never switches anything. The live value replaces the description, which moves into the setup window.
- Every HUD gets a switch, also those without one today: Combat kit, Tracked contract, In-game HUD, Throttle bar.
- The button is called **Setup** ("Settings" is already in the top bar). It opens the same window as a tap on the readout.
- Main switches: one per group, and a **Mute everything** button at the top (changed 2026-12-27: the owner found the All HUDs switch with its amber middle state unintuitive). Muted: a banner with "Turn back on".
- Keep the search, "Switched on", Arrange overlays and Reset overlay positions. The group filter buttons are probably not needed any more.

**What the switches mean (owner: yes to all three)**
1. Off is fully off: no overlay, no HUD line, no alert, no sound. On again brings back what that HUD had (its own Alert, HUD, Overlay and Sound choices are never rewritten).
2. A group switch or All HUDs is a main breaker: it cuts what is under it and gives back exactly what was on. It must not write to each HUD's own switch.
3. All HUDs off also silences critical warnings (missile, oxygen). While All HUDs or a group is off, the bottom bar says so clearly.

The dashboard's own readouts stay visible whatever is off. The setup window keeps Alert, HUD, Overlay and Sound as separate choices.

**The overlay "Show" choice** (owner, 2026-12-27: "one fell swoop", not in phases; "be logical about what you display"). Under "Overlay window" in Setup:
- **Only on alerts** (default, as now) or **Always while Star Citizen is open** (running, also when alt-tabbed out; needs the game connected).
- Always shows the live value (aUEC: the balance; a large change for 6 s, then the balance again). With alerts off it is a plain readout without warnings or sounds.
- Nothing where the value does not apply (ship gauges on foot), rather than `--`.
- No "Always" for event-only alerts (target down, death recap, debrief, RRR reminder and the like): they would be empty.

**Where to look:** page: `buildHudManager`, `hmSwitch`, `openAlert` (`tools/dev.py map hudmanager`); `cockpit/alerts.py` (`REGISTRY`, `clean`, the on/off block at the end of the evaluation: `on` false only forces level 0 today, so "fully off" needs its own state); `cockpit/hudwin.py` `_overlay_frame`; `cockpit/hud.py` `clean_config`, `merge_config`.
- The breakers must work in the app, not in the page: overlays, HUD lines and the RRR sound are drawn and played there, and a tablet and the PC must agree.
- Alerts are saved in `settings.json`, the HUD pieces and the throttle bar in `window.json`: the group and main switches span both.
- Settings saved by 0.7.10 must load with everything as it was.
- Today "on" means alerts only (`docs/UI_STANDARD.md` items 2 and 21, `docs/ALERTS_CONTRACT.md`): update them, README, the in-app Help and `tools/START-HERE.txt` in the same change.

Then stop: the owner judges the style in the real app before step 2.

## Step 2: MFD and Hangar (built 2026-12-27; MFD shows one page at a time)
- **Flight, MFD:** about 35 small cards inside 7 bigger ones. Instead real MFD pages: label left, value right, thin divider lines; only on, off or faulty items stand out. Items that are ship buttons stay pressable and look it.
- **Ops, Hangar:** a slim ship roster on the left, the selected ship large on the right with its records and note.

## Step 3: the rest (built 2026-12-27 from an approved sketch)
- **Industry, Haul:** a route line like a flight plan: "You are here" lit, cargo bars that fill as you deliver.
- **Missions:** a mission log: the tracked contract across the top with its objectives as steps, the others as slim rows, finished ones folded away.
- **Industry, Refinery:** a timeline, one bar per order on the same clock.
- **Earnings, Mining, Server, Activity:** lists: take the box away, same divider lines, key numbers larger on top.
- **Flight cockpit and On foot:** leave alone; only match the small Shields, Fuel, Weapons, Damage and Kit panels to the new style.

## Two faults seen on the way (fix with the tab they are on)
- The red warning banner covers the top controls on most tabs (fixed on the HUD Manager) (seen at 1920x1080, mock scene `alerts`).
- Debug: the "pin" button is squeezed into vertical letters (1920x1080).

## Offered, not decided (ask before building)
- A setting to hide overlays unless Star Citizen is in front.
- Take Flight, On foot and Missions out of the tray's Pop out menu (keep Click-through, on-top and the MFD items). The owner finds tray pop-outs not relevant now that the app opens them.
- A screen map (each HUD where it sits on the game screen) for Arrange overlays.

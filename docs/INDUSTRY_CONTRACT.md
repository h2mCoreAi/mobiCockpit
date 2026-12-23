# Industrial tools: the contract (2026-12-23)

> **History:** what was agreed when this was built (2026-12-23). The code and `docs/ARCHITECTURE.md` win where they differ. The Prospect sub-tab is now shown as **Mining** (ids unchanged) and also picks the kind from your seat. Not yet verified in game.

Owner: "take on the profession of an industrial player pursuing mining, salvaging, hauling, etc. The app doesn't have any tools specific to those players ... review all data sources ... and build in additional tools". UI: `docs/UI_STANDARD.md`; clean, at a glance, nothing cluttered.

**Not available, so never invented or implied:** the scanned rock's mass/resistance/composition, laser power, cargo or hopper contents, salvage yield, market prices or stock, refinery order contents, cost and time, ship coordinates. Amounts and names are shown on the owner's screen only: never written to the check log or any other log; player names and ids in log lines are dropped at the parser.

## A. Log and telemetry data (owns gamelog.py, a new cockpit/industry.py if useful, runner.py, web.py, mock.py, tests/test_gamelog.py, tests/test_industry.py)

`snapshot.game.industry`:
```
{"haul": [{"dest": str, "items": [{"what": str, "done": int, "total": int}], "left": int}],      # unfinished hauling objectives, grouped by destination; left = SCU
 "ledger": {"since": epoch, "net": int, "per_hour": int|null, "rows": [{"t": epoch, "amount": int, "kind": "contract"|"fine"|"shop"|"sold"|"bought"|"other", "what": str}]},   # newest first, at most 50
 "refinery": {"orders": [{"id": int, "name": str, "place": str, "due": epoch|null, "done": bool}], "completed_seq": int, "completed": {"count": int, "place": str, "t": epoch}}}
```
- Hauling: notices `New Objective: Deliver <done>/<total> SCU of <what> to <dest>` with their mission id; follow progress notices and objective/contract completion, failure and abandonment so finished or dropped work leaves the list. Not "Collect" (not seen).
- Ledger: every change of telemetry `6.2.4` while connected (not the first reading, not a jump right after a reconnect or server change). Name it from a log line within 15 s: `Awarded N aUEC` (contract), `Fined N UEC`, `SendShopBuyRequest`/success (shop, item name), `SendCommoditySellRequest` (sold) and `SendCommodityBuyRequest` (bought, commodity name from game files if cheap, else "commodity"); else `other`. `per_hour` = net / connected hours, null under 10 minutes. In memory only. `POST /api/industry {"reset": "ledger"}`.
- Refinery: the notice `N Refinery Work Orders have been Completed at <place>` (also singular) raises `completed_seq` (live only, never on replay) and marks matching manual orders done. Manual orders: `POST /api/industry {"add_order": {"name": str<=40, "place": str<=60, "minutes": 0..10000}}` (minutes 0 = no timer) and `{"remove_order": id}`; saved in the app data folder `refinery.json`; at most 20. An order whose `due` passes is `done`.
- POSTs: same guards as `/api/fps` (same-origin, any allowed client).
- `GET /api/mining` returns `mining.view()` from lane B (same access as `/api/state`); wire it, with the game folder and app data folder, in runner/web. `--mock` publishes a lively sample (two destinations, a few ledger rows, one order) and never writes files.

## B. Game files (owns a new cockpit/mining.py and tests/test_mining.py only)

`mining.MiningData(game_dir_callable, data_dir=...)`, `.view()` never blocks (reads Data.p4k in a background thread, caches per game build in the app data folder like `fpsitems.py`):
```
{"state": "ready"|"loading"|"unavailable",
 "ores": [{"name": str, "kind": "ship"|"vehicle"|"fps", "instability": float|null, "resistance": float|null, "places": [{"place": str, "chance": float 0..1}]}],   # places best first
 "places": [{"place": str, "ores": [{"name": str, "kind": str, "chance": float}]}],
 "refining": [{"name": str, "speed": str, "cost": str, "yield": str}]}     # the game's own words; [] if unclear
```
`chance` is the share of that location's deposits of that kind, from the provider presets; `place` in the game's own player-facing name (localisation), e.g. "Hurston", "Aberdeen". Only real numbers from the files; omit what cannot be resolved rather than guess. Test with small made-up records, not game data (no CIG data in the public repo).

## C. Alerts and HUD (owns alerts.py, hud.py, hudwin.py, checklog.py, app.py tray only, their tests)

New ids appended to `alerts.REGISTRY`:
- `haul` (Hauling drop-off, group ship, on, hud, sound chirp): when the telemetry location (`cockpit/place.py` chain) matches a hauling destination with SCU left (names compared loosely: case-insensitive, either contains the other's place part; never match on a bare planet or system name), level 1 for 20 s once per arrival: text `DELIVER HERE: 11 SCU Pressurized Ice`, stats rows per item.
- `refinery` (Refinery order ready, group info, on, hud, sound chirp): when `completed_seq` rises, or a manual order's `due` passes while the app runs: level 1 for 20 s, text `REFINERY READY: <place or name>`.
The check log may record these two ids' level changes but with the text left out.

## D. Page (owns cockpit/static/index.html only)

A new top tab **Industry** (fits the phone tab bar) with four plain sub-tabs:
- **Haul:** one card per destination (current location's first, marked HERE), items `done/total SCU`, total SCU left.
- **Prospect:** pick an ore → where to find it (bars, best first); or pick a place → what is there; defaults to the current location when it matches. Ship/vehicle/FPS filter. One short line: odds come from game files, not from your scanner. Refining methods in a fold.
- **Refinery:** orders with countdown, add (name, place prefilled with the current location, minutes) and remove.
- **Earnings:** net and per hour big, then the rows; Reset button.
Empty states say what will fill them. Text from the game with textContent. The two new alert ids go into the id lists (`haul`, `refinery`: blue info).

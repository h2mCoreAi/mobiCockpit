# Alerts and overlays: the design (2026-12-22)

> **History:** what was agreed when this was built (2026-12-22). The code and `docs/ARCHITECTURE.md` win where they differ. Since 2026-12-23 a tablet may also change HUD, overlay and opacity.
> Since 2026-12-27 each alert also has `power` (its own switch: off means no alert, HUD line, overlay or sound) and `always` (ids in `alerts.LIVE`: the overlay stays up while there is a value; else only on alerts). The settings key `breakers` (`all`, one per group of `alerts.CATS`, and `g1` to `g3` for the hotkey groups, whose names and members are the key `hud_groups`; a HUD in two groups shows while either is on) cuts what is under it without changing it; every state's `cfg` holds what counts after the cut. `/events` also carries `breakers`.

Owner: "implement all findings" of `docs/UI_AUDIT.md`, following `docs/UI_STANDARD.md`. **One rule engine in Python**; the page and the overlay windows only show what it says.
The altitude warning already works to the owner's liking: keep its behaviour, look, saved keys (`altitude`, `altitude_spot`, `altitude_size`) and take-off rule.

## `cockpit/alerts.py` (engine, lane A)

`REGISTRY`: list of definitions, JSON-safe: `{"id","title","group":"ship"|"suit"|"info","note" (one line for the dialog),"params":[{"key","label","unit","min","max","step","default"}],"defaults":{"on","hud","overlay","opacity":100,"sound"}}`.
Sounds: `"none","soft","chirp","triple","low","high"`.

Ids, rule, thresholds (defaults). Defaults: hud and overlay false, except as noted. "Warn" is level 1, "critical/emergency" level 2.

| id | rule | params | notes |
|---|---|---|---|
| `altitude` | `cockpit/altitude.py` | warn 150, emergency 50 | stored under key `altitude` |
| `gearup` | in ship, gear retracted, radar below height, speed below speed, descending, after the take-off rule has armed; level 1 | height 100, speed 120 | |
| `fuel` | hydrogen fraction | warn 25, critical 10 (%) | |
| `shields` | lowest shield face / whole, and hull | shield_warn 30, shield_crit 15, hull_warn 50, hull_crit 25 (%) | `bars` = faces then hull; `ring` true when faces exist |
| `countermeasures` | decoy or noise count low (only types the ship reports) | decoys 6, noise 4 | |
| `threat` | missile lamp (3 and 4 warn, 5 and up critical) | none | hud true; `big` true (large banner card) |
| `hit` | hit lamp, same levels | none | as `threat`, but off for new players; one alert with it up to 0.7.16, `settings.split_hit` carries old settings over once |
| `oxygen`, `health`, `food`, `water` | suit gauges | warn 35, critical 15 (%) | hud true (critical lines were already on the HUD) |
| `surroundings` | radiation or external temperature outside limits (check units in the page code) | radiation, temp_low, temp_high | on false |
| `gload` | current G over limit | limit 6 | on false; `sub` shows peak since boarding |
| `link` | ping / loss / server fps | ping 250, loss 5, fps 10 | level 1; only when the game sends them |
| `quantum` | travelling: `frac` progress; on arrival a transient "ARRIVED" event | none | on false |
| `zones` | transient: left armistice, entered unmonitored space, CrimeStat rose | none | on false |
| `contract` | tracked contract objective (`snap["contract"]`) | none | on false; never alerts, card only |
| `money` | transient: aUEC changed by at least minimum ("+12,500") | minimum 1000 | on false |
| `playtime` | time connected this session; transient reminder every interval | minutes 60 | on false |

`settings_for(all_settings, id, ship_class="") -> cleaned dict` (`on,hud,overlay,opacity,sound,`params, `ships`). Stored in settings key `alerts` = `{id: {...}}`; per-ship values in `ships[class]` override the params for that ship class.
`ENGINE.evaluate(snap, all_settings, labels) -> {id: state}`, thread-safe, safe to call many times a second from several threads:
`{"level":0|1|2, "text": alert line ("LOW FUEL 9%"), "word": short centre word, "value": big card text, "sub": small line, "frac": 0..1|None, "bars": [[label, frac]]|None, "ring": bool, "big": bool,
 "show": whether its overlay belongs on screen now (right seat, connected, has data; transient ones only during the event), "seq": counter that rises on each new event/entry into a level,
 "cfg": {"on","hud","overlay","opacity","sound"} plus the alert's own limits (this ship's, when it has its own; the page colors its readouts by them), "title"}`. `on` false forces level 0 (the card may still show the value). Disconnected: everything level 0 and show false. Transient events last 6 s at level 1.

**Served:** every `/api/state` and `/events` payload gets `"alerts": {id: state}`. `GET /api/alerts` -> `{"defs": REGISTRY, "settings": {id: settings_for(...)}, "ship": current ship class or ""}`.
The page writes through `POST /api/settings` with `{"alerts": {...}}` or `{"altitude": {...}}`. A device on the network may change thresholds, on and sound, never `hud`, `overlay`, `opacity` (keep the stored ones).
`settings.py`: keys `alerts` (page may write), `overlay_spots` (app only, `{id: {"x","y","s"}}`; altitude keeps its two old keys).

## Windows and HUD (lane B: `hud.py`, `hudwin.py`, `app.py`)

- `hudwin.Hud` gets `get_alerts()` (-> the `{id: state}` above), `get_spot(id)`, `set_spot(id, x=None, y=None, size=None)`, `reset_spots(id_or_"*")`.
- One `Overlay` window per id, created when first needed, hidden when not. Visible when `(cfg.overlay and show)` or it is unlocked (unlocked works even if not `show`). Click-through unless unlocked. Alpha from `cfg.opacity`. Drag, corner resize and grip as the altitude window has now, with one shared implementation. Default places must not overlap each other.
- Unlock lease (4 s): `POST /api/hud {"overlay_move": "<id>" | "*" | false}` (`*` = arrange mode, all overlays with overlay on); it replaces `altitude_move`. `{"overlay_reset": "<id>"|"*"}` forgets position and size.
- `hud.render_card(state, move, k, t, layers)`: one generic card (title, big value, state line, bar/bars, a ring for shield faces, a wide banner when `big`), same look as the altitude card, which keeps its own `render_altitude`.
- HUD alert strip: every state with `cfg.hud` and `level>0` adds `(level, text)`; it replaces the built-in missile, hit and vitals lines of `hud.alerts` (keep NO BREATHABLE AIR and the RRR reminder). The strip still shows the two worst.

## Page (lane C: `static/index.html`, `README.md`, `tools/START-HERE.txt`)

- Delete the page's own altitude rule (`altCfg`, `altState`, ...) and its built-in thresholds for hull, shields, vitals and link: the centre word, lamps/gauge alarms and sounds come from `s.alerts` in each state.
- Sound, on every tab, respecting the Sound button: when `seq` rises at level 1, the alert's sound once; level 2 repeats: altitude, threat and hit about every 1.6 s, every other alert every 8 s. The "Silence alarm" button quiets whatever is critical now (`POST /api/silence`, any allowed client; states carry `muted`) until it ends. Nothing when disconnected or the page stops getting states.
- Tap targets (keyboard reachable, off while Lock is on): Altitude box→altitude, Speed box→gearup, Fuel & load card→fuel, G-load figure→gload, Shields card→shields, Countermeasures card→countermeasures (and threat and hit via buttons inside that dialog; its tap-to-stop-flashing keeps working while flashing),
  each On foot gauge→oxygen/health/food/water, surroundings block→surroundings, contract chip→contract, ping/server chips→link, QDRV lamp→quantum, armistice/monitored/CrimeStat chips→zones, aUEC→money, clock→playtime.
- **One dialog** built from `/api/alerts` defs, replacing `#altdlg`, in the standard's order: alerts on, HUD, overlay, opacity, sound (with Test), thresholds, "Separate values for this ship (<class>)" (only when a ship is known and the alert is a ship one). It asks `overlay_move: id` every second while open and visible, and releases on close (as the altitude dialog does now).
- Settings gets an **Alerts** tab: every alert with its on/off and an "Open" button, "Arrange overlays" (asks `overlay_move: "*"` until pressed again or the dialog closes), "Reset overlay positions". HUD and overlay controls only in the app on the PC, as now.
- Help, README and START-HERE say what a player can now do.

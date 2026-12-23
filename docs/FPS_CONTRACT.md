# FPS additions: the contract between the lanes (2026-12-22)

> **History:** what was agreed when this was built (2026-12-22). The code and `docs/ARCHITECTURE.md` win where they differ.

The seven items of `docs/FPS_AUDIT.md`, chosen by the owner ("Build all seven"). Every one is an alert of the existing engine (`docs/ALERTS_CONTRACT.md`), so HUD Manager, the settings dialog, HUD line and overlay window come with it. Standard for UI: `docs/UI_STANDARD.md`.

## Data: `snap["game"]["fps"]` (lane A produces, lanes B and C read)

Every key may be missing; readers must cope with `{}`.

```
{"injuries": [{"part": "Left arm", "severity": "Severe", "tier": 1, "t": epoch}],
 "kit": {"known": bool,                      # a spawn loadout has been seen
         "hand": WEAPON or null,             # only when the log shows it
         "weapons": [WEAPON],                # carried firearms, primary first
         "medpens": int, "oxypens": int, "grenades": int},
 "armor": {"weight": "Light"|"Medium"|"Heavy"|"", "reduction": 0.4, "tmin": -70, "tmax": 100} or null,   # reduction = share of physical damage removed; tmin/tmax may be null
 "area": {"state": "restricted"|"private"|"", "text": "Restricted Area - ...", "seq": int, "t": epoch},
 "crime": {"text": "Crime Committed: Trespassing", "seq": int, "t": epoch}}
WEAPON = {"cls": "...", "name": "P4-AR", "fire": ["Rapid", "Single"], "rpm": 810, "mag": 40, "spare": 5}   # fire/rpm/mag/spare may be missing
```

- Injuries: from the "Severe Injury Detected"-style notices (any severity word); one entry per part, newest wins. Cleared by a med bed heal of that part, by regeneration/respawn, or by `POST /api/fps` `{"clear": "injuries"}` (any allowed client, same-origin).
- Item facts (names, fire modes, rpm, magazine size, armour) are read from the player's `Data.p4k` in the background and cached per game build in the app's data folder, never in the repo.

## Alerts (lane B), appended to `alerts.REGISTRY` in this order

| id | title | group | on / hud / sound | params (default) | level and content |
|---|---|---|---|---|---|
| `damage` | Taking damage | suit | on, hud, high | `drop` % in 5 s (8), `critical` % health (35) | 1: health fell at least `drop` within 5 s. 2: fell and health under `critical`, or fell twice `drop`. Holds 6 s after the last fall. word `TAKING DAMAGE`, value the health %, text `TAKING DAMAGE - health 64%` |
| `injury` | Injuries | suit | on, hud, chirp | none | 1 while any injury. text `INJURED: Left arm T1` (worst first, `+1` for more), word `INJURED`, `stats` rows `[part, "Tier 1", bool worst]` |
| `kit` | Combat kit | suit | on, no hud, none | none | card only (never alerts, level 0). shows on foot when known. value the weapon name, `stats` rows: per weapon `[name, "5 mags", low]`, then fire modes/rpm/mag of the first, med pens, grenades, oxy pens |
| `kitcheck` | Kit check | suit | on, hud, chirp | `medpens` below (2), `mags` below (3) | like `rrr`: on leaving an armistice zone with a known kit that is short; 1 for 15 s. word `CHECK YOUR KIT`, text `CHECK YOUR KIT: 1 med pen, 2 magazines` |
| `trespass` | Restricted area | info | on, hud, low | none | 1 while `area.state` is set (text `RESTRICTED AREA` / `PRIVATE PROPERTY`), and for 6 s after a new `crime` (text the crime) |
| `armor` | Armour and weather | suit | on, hud, soft | `margin` degrees (0) | 1 when on foot and the outside temperature (6.3.1) is beyond the set's range by the margin: `TOO HOT FOR ARMOUR` / `TOO COLD FOR ARMOUR`. Card: value weight class, `stats` rows protection and range. shows on foot when armour is known |
| `combat` | Combat contract | info | on, hud, none | none | 1 while on foot and the tracked contract's objective mentions hostiles or eliminating. word `OBJECTIVE`, value `done / total` or `--`, text and sub the objective. shows then |

`stats` is the list the Connection overlay already draws. All settings, per-ship rules, muted, seq work as for the other alerts. Disconnected: nothing.

## Page (lane C)

Ids as above. `kit` is card-only like `contract`. Blue (info) words: `kit kitcheck trespass armor combat`. On the On foot visor: injuries shown on the suit figure, with a clear button in the Damage card (`POST /api/fps`), one compact kit line (weapon, magazines, med pens, grenades), tap targets for `damage`, `injury`, `kit`, `armor`, `combat`. No full loadout on the visor (owner). Every new tap target follows UI_STANDARD 20.

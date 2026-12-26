# Overnight audit, 2026-12-25

Ranked by survival or mission success divided by effort. Data limits are from `docs/TELEMETRY.md` and tonight's scrubbed capture in `local/offline-2026-12-25/` (untracked).

Product rules used for the ranking, from public statements: question the requirement, delete what does not serve a real need, simplify, then speed, and automate last. No Star Citizen quote from Elon Musk was found; game taste on record is hard FPS and flow, not this title.

A third-party dashboard was used only as a reminder of what players already expect. Its code, names and UI are not copied.

Well-known community sources used, not Reddit threads:
- Avenger__One (Advanced HUD, 2024-12-12): a combat HUD has to be glanceable. Decoy burst size is the player's setting; one decoy press launches that burst. Noise is a separate action.
- BoredGamer (Loupedeck Live, 2024-04-28): Star Citizen has too many binds to remember. A helper is useful only if it does not pull the eyes off the fight.
- Space Tomato (HOSAS bootcamp, 2026-03-07; 5.0 video, 2026-11-27): keybind setup is exhausting, and a panel that follows seat and mode is what players actually use.
- SaltEMike: cargo and mining need clearer information. Prices and scanner rocks are still not in the data we may read, so those stay out.

## Loops

| Loop | What the app already has | Gap |
|---|---|---|
| Ship combat | Flight visor, shields, hull, missiles/hits lamps, countermeasure counts, kill tally, ship check, debrief | No target id in telemetry. Countermeasures are not an official action. Radar can report a bogus height |
| FPS combat | On foot visor, health, injuries, kit, damage, drugs | No weapon fire or med-pen official action |
| Bounty hunting | Missions, tracked contract, combat contract alert, ship combat | No separate bounty board; contracts come from Game.log |
| Mercenary | Same mission and FPS surfaces | Same as FPS and contracts |
| Cargo hauling and trading | Haul list, arrival alert, ledger | Prices are not in telemetry |
| Mining, ship / ROC / hand | Mining tab picks ship, vehicle or FPS from the seat; ore odds from game files | Scanner rock is not in telemetry |
| Salvage | Nothing specific | No salvage fields found in the stream we read |
| Refueling | RRR reminder after landing; fuel gauges | No refuel-session telemetry |
| Medical / rescue | Health, injuries, death recap | No med-gun state |
| Exploration | Location, quantum alert, hangar | No scan results |
| Missions and reputation | Missions tab, tracked contract | Reputation totals are not in the stream |
| Crafting and blueprints | Text pack can tag blueprint contracts | No crafting inventory |
| Base building | Nothing | No base data in the files we read |
| Org / multicrew | Crew role, seat, hangar of ships you piloted | No org roster |

## Improve, simplify, or remove

Ranked. Status is updated as items land.

1. **Radar altitude sentinel.** Live log: real heights of a few metres, then `5.75e10`, then real heights again. The Flight box turned that into about `57474 KM` while the owner was near the planet. The altitude warning also treats a huge number as safe. Effort: small. Status: done. Readings above 250 km are no reading.
2. **Flight strip button column scroll.** A few pixels at 1707x420 and 1280x400. Status: done (`66476de`).
3. **Ship buttons stay opt-in and official.** Do not add combat taps the game does not list. Status: keep.
4. **Mining already picks the seat context.** Leave the override. Status: keep.
5. **Do not add a second settings maze.** New controls go in Settings, off by default. Status: keep.
6. **Alert banner covered the tabs** at 820 and 390, and phone tabs shrank to 31 px. Status: done. Touch already shows the alert in the status line, so the floating banner is hidden there.

## Missing

1. **Treat impossible radar as no reading**, and fall back to sea-level altitude with the existing "Sea level" label. Status: done, same fix as improve item 1.
2. **Salvage, crafting, base building, org roster.** Excluded until the game writes usable data. Building guesses would violate "don't invent game logic".
3. **Targeted-ship identity.** Telemetry has no target id. Status: excluded.

## Deliberately not done

- No gameplay automation. A telemetry change never presses a key.
- No keyboard hook, no game-process read, no screen capture.
- No copy of another dashboard's layout.
- Salvage, base building and org tools wait for real data.

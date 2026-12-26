# Morning report, 2026-12-25

The work below is on `main`.

## 1. What changed

- Flight strip button column no longer scrolls by a few pixels at 1707x420 and 1280x400.
- Radar altitudes above 250 km are treated as no reading. A live jump to `5.75e10` had shown about `57474 KM` near the planet.
- On touch, the duplicate alert banner is hidden so it cannot cover the tabs. Phone tab buttons stay at least 44 px wide.
- Nothing was removed from the player UI except that duplicate banner on the touch layout.

Why: survival first. A wrong altitude can kill a ship. Extra loops without data were left out rather than guessed.

## 2. Test checklist

1. Quit the copy on port 8750 from the tray if it is still open.
2. After a rebuild, open `http://127.0.0.1:8750` or use the window that opens. Quit from the tray when you are done.
3. Near a planet, watch Altitude. A bogus radar jump should fall back to sea level, not tens of thousands of KM.

Live-game checks that still need you: `BLOCKERS.md`.

## 3. Unfinished

- Live radar check: `BLOCKERS.md`.
- Salvage, crafting, base building, org roster: excluded until the game writes usable data. See `AUDIT.md`.
- Choices made while you were away: `docs/DECISIONS.md` (2026-12-25 overnight entry).

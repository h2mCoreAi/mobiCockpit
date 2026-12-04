# Third-party notices

- **Orbitron** font (`cockpit/assets/fonts/Orbitron-Bold.ttf`): SIL Open Font License 1.1, from Google Fonts. See
  `cockpit/assets/fonts/LICENSE.txt`. Bundled and served by the app for the splash and the header wordmark.
- **mobiThrottle** (same author, MIT): the throttle bar's axis auto-detect, deadzone and detent logic, the bar's look and the setup
  steps are ported from it into `cockpit/joy.py`, `cockpit/chirp.py` and `cockpit/hud.py`. No Qt or pygame code is included.
- **StarStrings** (by MrKraken, https://github.com/MrKraken/StarStrings): not bundled. On request the app downloads its published `global.ini`
  from that project's GitHub releases into the player's own game folder (see rule 13 in `AGENTS.md`); see that project for its terms.
- Runtime dependencies of the packaged app (grpcio, pywebview, pystray, Pillow, pythonnet and their dependencies)
  keep their own licenses; they are bundled unmodified by PyInstaller.
- No Cloud Imperium Games files or data are included. Field names are generated on each player's PC from their own
  game files.

# Third-party notices

mobiCockpit is MIT licensed (`LICENSE`). The packaged app also contains the parts below, unmodified. Their full license texts are in the
`licenses` folder beside the app (collected at build time by `tools/licenses.py`).

| Part | License |
|---|---|
| Orbitron font | SIL Open Font License 1.1 (also in `cockpit/assets/fonts/LICENSE.txt`) |
| Python, with the libraries it carries (OpenSSL, libffi, Zstandard and others) | PSF License; OpenSSL 3 is under the Apache License 2.0, whose text is in `grpcio.txt` |
| Microsoft Edge WebView2 SDK | BSD-style, Microsoft (`WebView2.txt`) |
| Microsoft Visual C++ runtime files | redistributed under Microsoft's Visual Studio terms |
| pystray | GNU LGPL 3 (see below) |
| grpcio | Apache License 2.0 |
| pywebview, pycparser | BSD 3-Clause |
| pythonnet, clr_loader, bottle, six, setuptools, proxy_tools, velopack | MIT |
| cffi | MIT-0 |
| pillow | MIT-CMU |
| packaging | Apache License 2.0 or BSD 2-Clause |
| typing_extensions | PSF License 2.0 |
| pyinstaller (the start-up code in the exe) | GPL 2 or later, with an exception that allows any use of the built program |

**Replacing pystray.** The LGPL lets you use the app with your own version of pystray: the full source and build script are public at
https://github.com/h2mCoreAi/mobiCockpit. Install your version in the project's Python environment and run `tools/build.ps1`.

**mobiThrottle** (same author, MIT): the throttle bar's axis auto-detect, deadzone and detent logic, the bar's look and the setup steps are
ported from it into `cockpit/joy.py`, `cockpit/chirp.py` and `cockpit/hud.py`. No Qt or pygame code is included.

No Cloud Imperium Games files or data are included. Field names are generated on each player's PC from their own game files.

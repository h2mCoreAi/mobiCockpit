# Contributing to mobiCockpit

mobiCockpit is open source under the [MIT license](LICENSE), and everyone is welcome to take part.

## You may

- **Fork it** and change it however you like: add features, remove features, make your own version.
- **Share your version**, publish it, and even sell it. The MIT license allows all of this. The one condition is that you keep the
  copyright notice and the license text (see [LICENSE](LICENSE)). You do not need our permission.
- **Send us suggestions, corrections and bug reports.** Open an issue on GitHub: https://github.com/h2mCoreAi/mobiCockpit/issues
- **Send us code** as a pull request. We will look at every one. A change that fits the project may be merged; if it does not fit,
  you are still free to keep it in your own fork.

You do not need to ask first. No contributor agreement is required: by sending a pull request you agree that your change may be
used under the same MIT license as the rest of the project.

## A good bug report

- the mobiCockpit version (shown in the Settings dialog) and the Star Citizen build;
- what you did, what you expected and what happened instead;
- the Debug tab's status line or a screenshot if it helps.

Please do **not** attach `Game.log`, `telemetry.log` or `missions.log` files or screenshots that show your player handle or other
private details. They contain personal information. Describe the problem, or cut the relevant lines and remove your handle first.

A security problem does not belong in a public issue: see [SECURITY.md](SECURITY.md).

## A good pull request

- Keep it focused: one change, with a short description of why.
- Run the tests (`.venv\Scripts\python tools\dev.py test`; plain Python, no framework; the list is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)) and add a test for new behaviour.
- Read [AGENTS.md](AGENTS.md) (one page) and the guide it points to, [docs/HANDBOOK.md](docs/HANDBOOK.md). They explain how the code is laid out and the project's safety lines. Three are absolute because they
  protect your game account: never read the game's memory or open, scan or inject into the game process, never install a keyboard hook,
  and never kill Star Citizen, its launcher or its anti-cheat. The other points there are defaults we follow, not walls.
- Update the docs that describe your change (README for what players see, `docs/ARCHITECTURE.md` for files, `docs/HANDBOOK.md` for structure and rules).

## Star Citizen

mobiCockpit is an unofficial fan project. It is not made, endorsed or supported by Cloud Imperium Games. Star Citizen and all game
content belong to Cloud Imperium Rights LLC and Ltd. Please do not add game assets (models, textures, extracted data files) to the
repository.

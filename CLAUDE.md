# mobiCockpit

**Read `AGENTS.md` first and in full.** It is the single handover file: what this is, the rules and guidelines, current state, roadmap, architecture, commands, gotchas and owner preferences. Then read
`docs/PROGRESS.md`. This file is only a pointer; if it disagrees with `AGENTS.md`, `AGENTS.md` wins.

In one line: a Star Citizen dashboard (telemetry stream + `Game.log`, LIVE 4.10), served as
a web page on `127.0.0.1:8750` and shown in a native window, a browser or a tablet. Read-only by default. Released as v0.6.3 (MIT).

## Hard rules and guidelines (full text in AGENTS.md section 2; owner decision 2026-12-09)

**Only four rules are hard:**
- H1: never read the game's memory, and never open, scan or inject into its process.
- H2: never install a keyboard hook.
- H3: never kill Star Citizen, its launcher or its anti-cheat.
- H4: follow the release rule (AGENTS.md rule 16): releases happen only when the owner says so, with patch version numbers only (0.6.0 to 0.6.1; owner, 2026-12-14). Run `tools/release_check.py` at the end of every task (it prints the tally, never "due"). When the owner says release: rebuild, let the owner test, and once they confirm, do the full release (version, changelog, docs, tests, commit, tag, push) without asking again, then run `tools/verify_release.py vX.Y.Z`: a release is finished only when it prints DELIVERED (CI published it and the update feed lists it, so every installed copy gets the update).

**Everything else is a guideline**: a default the owner can change. If the owner goes beyond one, do it, add a dated entry to `docs/DECISIONS.md`, and move on.
The approved specifications behind each default are in rules 1 to 15 of `AGENTS.md` section 2 (rule 16, the release rule behind H4, is in section 3b).

Defaults to follow unless told otherwise:

1. Read-only: do not call `TriggerGameAction`/`ListTriggerableActions` and do not send input (keys, `SendInput`). Planned exception: keybind buttons through the game's own official action calls, once CIG supports dashboards using them (rule 1).
2. Read game files on disk only (exe schema, `Game.log`, later the keybind file). Writes are limited to the approved ones: StarStrings (rule 13), a saved keybind (rule 2, not built), the app's own updater (rule 14). Game controllers: read-only axis reads (rule 12). Launch Game starts the RSI Launcher only (rule 15).
3. Stop only your own test instance, by port (use 8751). The owner's app owns 8750; avoid rebuilding `dist\` while it runs.
4. Do not leave a test instance running; LAN/tablet access is opt-in, off by default.
5. Commit when the owner says "Commit"; push, tag and release on their word (except releases that H4 orders, once the owner's test passed) (the repo is public: https://github.com/h2mCoreAi/mobiCockpit). Owner wants short replies.
6. **After every commit the docs should be current:** update `docs/PROGRESS.md` (always) and `AGENTS.md`
   (when files, commands, rules or structure change), plus `docs/DECISIONS.md` for choices. See
   "Handover protocol" in `AGENTS.md`. Enable the hook once: `git config core.hooksPath .githooks`.

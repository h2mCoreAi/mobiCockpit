# mobiCockpit

**Read `AGENTS.md` first and in full.** It is the single handover file: what this is, the hard safety
rules, current state, roadmap, architecture, commands, gotchas and owner preferences. Then read
`docs/PROGRESS.md`. This file is only a pointer; if it disagrees with `AGENTS.md`, `AGENTS.md` wins.

In one line: a **read-only** Star Citizen dashboard (telemetry stream + `Game.log`, LIVE 4.10), served as
a web page on `127.0.0.1:8750` and shown in a native window, a browser or a tablet. Released as v0.1.0 (MIT).

## Non-negotiables (full list in AGENTS.md section 2)

1. Read-only: never call `TriggerGameAction`/`ListTriggerableActions`, never send input (no keys, no `SendInput`). One future exception
   (Keybind buttons, owner 2026-12-03): only through the game's OWN official action calls, once CIG officially supports dashboards using them
   (the owner says the next big release); full specification in rule 1 of `AGENTS.md`. Until then the rule is absolute.
2. Never read the running game's memory; only read files on disk (exe schema, `Game.log`; later the player's keybind file), read-only.
   One future write exception (owner, 2026-12-03, not built): saving a keybind the player sets in the dashboard to `actionmaps.xml`, under
   the strict specification in rule 2 of `AGENTS.md` (game closed, one binding, backup, conflict check). No other game file is ever written.
   Game controllers: read-only axis reads are allowed (owner, 2026-12-03; rule 12 of `AGENTS.md`), nothing is ever sent to a device.
   StarStrings updater (owner, 2026-12-03; rule 13): the one other game-file write, `Data\Localization` `.ini` files plus one `g_language` line in
   `user.cfg`, automatic by default (one tick turns it off) or on the player's click, never while the game runs, with GitHub as the only network use; see rule 13 of `AGENTS.md`.
   In-app updater (owner, 2026-12-06; rule 14): checks GitHub for a newer release of this app (on by default, one tick turns it off) and installs it only on
   the player's click, only in the app's own install folder; see rule 14 of `AGENTS.md`.
   Launch Game (owner, 2026-12-06; rule 15): a header button that starts the official RSI Launcher, shown only while the game is not running, loopback click only; see rule 15 of `AGENTS.md`.
3. Never kill Star Citizen processes; stop only your own test instance, by port (use 8751). The owner's
   app owns 8750; never rebuild `dist\` while it runs.
4. Don't leave a test instance running; LAN/tablet access is opt-in, never on by default.
5. Commit only when the owner says "Commit"; push, tag and release only when they explicitly ask (the repo
   is public: https://github.com/h2mCoreAi/mobiCockpit). Owner wants short replies.
6. **After every commit the docs must be current:** update `docs/PROGRESS.md` (always) and `AGENTS.md`
   (when files, commands, rules or structure change), plus `docs/DECISIONS.md` for choices. See
   "Handover protocol" in `AGENTS.md`. Enable the hook once: `git config core.hooksPath .githooks`.

# mobiCockpit

**Read `AGENTS.md` first and in full.** It is the single handover file: what this is, the hard safety
rules, current state, roadmap, architecture, commands, gotchas and owner preferences. Then read
`docs/PROGRESS.md`. This file is only a pointer; if it disagrees with `AGENTS.md`, `AGENTS.md` wins.

In one line: a **read-only** Star Citizen dashboard (telemetry stream + `Game.log`, LIVE 4.10), served as
a web page on `127.0.0.1:8750` and shown in a native window, a browser or a tablet. Released as v0.1.0 (MIT).

## Non-negotiables (full list in AGENTS.md section 2)

1. Read-only: never call `TriggerGameAction`/`ListTriggerableActions`, never send input.
2. Never read the running game's memory; only read files on disk (exe schema, `Game.log`), read-only.
3. Never kill Star Citizen processes; stop only your own test instance, by port (use 8751). The owner's
   app owns 8750; never rebuild `dist\` while it runs.
4. Don't leave a test instance running; LAN/tablet access is opt-in, never on by default.
5. Commit only when the owner says "Commit"; push, tag and release only when they explicitly ask (the repo
   is public: https://github.com/h2mCoreAi/mobiCockpit). Owner wants short replies.
6. **After every commit the docs must be current:** update `docs/PROGRESS.md` (always) and `AGENTS.md`
   (when files, commands, rules or structure change), plus `docs/DECISIONS.md` for choices. See
   "Handover protocol" in `AGENTS.md`. Enable the hook once: `git config core.hooksPath .githooks`.

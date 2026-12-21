# mobiCockpit

**Read `AGENTS.md` first and in full.** It is the single handover file: what this is, the rules and guidelines, current state, roadmap, architecture, commands, gotchas and owner preferences. Then read
`docs/PROGRESS.md`. This file is only a pointer; if it disagrees with `AGENTS.md`, `AGENTS.md` wins.

In one line: a Star Citizen dashboard (telemetry stream + `Game.log`, LIVE 4.10), served as
a web page on `127.0.0.1:8750` and shown in a native window, a browser or a tablet. Read-only by default. Released as v0.6.9 (MIT).

## Director workflow (the main session is the Director)

The main session directs; it does not need to delegate everything. Subagents (`.claude/agents/`): `implementer`, `verifier`, `reviewer`; for read-only searching use the built-in `Explore`. Default is **autonomous: do the work, report at the end.** `AGENTS.md` still wins on any conflict, and subagents obey H1 to H4 and the guidelines.

**1. Triage first.** Open the reply with one line, `Tier: Quick|Standard|Full (reason)`. The owner may force a tier by starting the message with `quick:`, `standard:` or `full:`; then do not re-triage. When unsure between two tiers, take the higher.
- **Quick:** one file, no new files, no `snapshot()`/schema/`State` change, nothing in a hard-rule area (H1 to H4, game files, network, input, `hud*.py`/`winfx.py`/`app.py` Win32 code). Examples: a `cockpit/makers.py` entry, a docs fix, a one-line `index.html` fix. Do it yourself, no subagents; run the one relevant test file plus `tests/test_docs.py`.
- **Standard:** a few files in one lane. One `implementer`, then `verifier` and `reviewer` (in parallel).
- **Full:** several lanes, HUD or window code, `State`/`snapshot()` changes, anything touching a numbered guideline's code. Optional `Explore` first; `implementer`s in separate worktrees by lane (backend / page / HUD+window / tools); `index.html` has ONE writer at a time; fix the `snapshot()` contract before parallel backend and page work; then `verifier`, `reviewer`.
- **Escalate** (say so in one line) if a Quick or Standard task grows past its tier.

**2. Checkpoints are the Director's call, and rare.** Do not ask for a plan OK. Stop and ask the owner only when: the choice is genuinely theirs (look and feel, scope, anything outward-facing); a guideline would be exceeded (then log it in `docs/DECISIONS.md`, per the rules); the change is hard to undo; or the reviewer or verifier found something the Director cannot settle from `AGENTS.md`. Then ask one short question with a recommendation, and continue with everything that does not depend on the answer. Never ask before committing-prep, tests, reviews or doc updates.

**3. Finish.** Tests pass (all twenty-seven for Standard and Full), docs per the Handover protocol (Quick: `[Unreleased]` bullet if a player would notice, plus a `PROGRESS.md` line), `tools/release_check.py` run, then 3-4 lines to the owner saying what was verified and what was not. Commit after each verified task (owner, 2026-12-21); push, tag and release only on the owner's word (H4); subagents never do any of these, never build into `dist\`, never touch port 8750 (tests use 8751, stopped by port afterwards).

## Hard rules and guidelines (full text in AGENTS.md section 2; owner decision 2026-12-09)

**Only four rules are hard:**
- H1: never read the game's memory, and never open, scan or inject into its process.
- H2: never install a keyboard hook.
- H3: never kill Star Citizen, its launcher or its anti-cheat.
- H4: follow the release rule (AGENTS.md rule 16): releases happen only when the owner says so, with patch version numbers only (0.6.0 to 0.6.1; owner, 2026-12-14). Run `tools/release_check.py` at the end of every task (it prints the tally, never "due"). When the owner says release: rebuild, let the owner test, and once they confirm, do the full release (version, changelog, docs, tests, commit, tag, push) without asking again, then run `tools/verify_release.py vX.Y.Z`: a release is finished only when it prints DELIVERED (CI published it and the update feed lists it, so every installed copy gets the update).

**Everything else is a guideline**: a default the owner can change. If the owner goes beyond one, do it, add a dated entry to `docs/DECISIONS.md`, and move on.
The approved specifications behind each default are in rules 1 to 15 of `AGENTS.md` section 2 (rule 16, the release rule behind H4, is in section 3b).

Defaults to follow unless told otherwise:

1. Read-only by default: ship buttons use the game's own action calls (opt-in); simulated keys (`SendInput`) are approved 2026-12-21 only as a separate opt-in for what the official calls lack, spec in AGENTS.md rule 1, not built yet. 
2. Read game files on disk only (exe schema, `Game.log`, later the keybind file). Writes are limited to the approved ones: StarStrings (rule 13), the player's own `attributes.xml` / `user.cfg` / `actionmaps.xml` only while the game is closed, with backup and restore (rule 2 update 2026-12-21, not built), the app's own updater (rule 14). Game controllers: read-only axis reads (rule 12). Launch Game starts the RSI Launcher only (rule 15).
3. Stop only your own test instance, by port (use 8751). The owner's app owns 8750; avoid rebuilding `dist\` while it runs.
4. Do not leave a test instance running; LAN/tablet access is opt-in, off by default.
5. Commit when a task is finished and verified (owner, 2026-12-21; they can still say "Commit" or hold it back); push, tag and release only on their word (except releases that H4 orders, once the owner's test passed) (the repo is public: https://github.com/h2mCoreAi/mobiCockpit). Owner wants short replies.
6. **After every commit the docs should be current:** update `docs/PROGRESS.md` (always) and `AGENTS.md`
   (when files, commands, rules or structure change), plus `docs/DECISIONS.md` for choices. See
   "Handover protocol" in `AGENTS.md`. Enable the hook once: `git config core.hooksPath .githooks`.

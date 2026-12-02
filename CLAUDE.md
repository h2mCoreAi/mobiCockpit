# mobiCockpit

**Read `AGENTS.md` first.** It is the canonical onboarding file: what this is, the
hard safety rules, architecture, how to run and test, and owner preferences. Then
read `docs/PROGRESS.md`. This file is only a pointer; if it disagrees with
`AGENTS.md`, `AGENTS.md` wins.

In one line: a **read-only** dashboard for Star Citizen's local telemetry API
(LIVE 4.10), served as a web page on `127.0.0.1:8750`.

## Safety summary

1. Read-only: never call `TriggerGameAction`/`ListTriggerableActions`, never send input.
2. Never read the running game's memory; only `tools/extract_schema.py` reads the exe file on disk.
3. Never kill Star Citizen processes; stop only your own test instance, by port (use 8751).
4. Don't leave a test instance running; don't enable `--lan` without the owner's OK.
5. Owner wants short replies.

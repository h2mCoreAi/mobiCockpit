# Our own text pack: design, rules and open gaps

**mobiCockpit no longer uses StarStrings** (owner, 2026-12-22): nothing is downloaded from it, bundled or copied, and our own text pack is the only game text.
For future reference only, the project is at https://github.com/MrKraken/StarStrings. It had no licence file when read (2026-12-19), so its text, rules and code are not
copied (rule 9). Older entries in `CHANGELOG.md`, `docs/DECISIONS.md` and `docs/PROGRESS_ARCHIVE.md` that name it are history and no longer describe the app.

Built 2026-12-19 (owner: own generator, in phases); the downloaded community text file it replaced was retired 2026-12-22. Code: `cockpit/textpack.py` (build),
`cockpit/textapply.py` (write, restore, remove), Settings > Text pack, rule 13a. Field-by-field findings and measured match rates: `docs/DCB_SPIKE.md`.

## Design

- **Rules, not text.** The app ships a small rule set and builds the pack on the player's PC from their own vanilla `global.ini` and `Game2.dcb`, both read from `Data.p4k`.
  No CIG text and no one else's text is distributed. No other pack's text or rules are used (rule 9).
- **Never behind a patch.** The pack is rebuilt from the player's current files, so every key exists and new strings stay vanilla. "Rebuild it" does that at app start.
- **Per-player choices.** Each rule is a tick box.
- **One narrow write** (rule 13a): `Data\Localization\english\global.ini`, backup kept once, refused while the game runs.
- CIG's 2023 community localisation post describes a loose `global.ini` plus `g_language` as supported but experimental. No current policy was found, and the SDK licence's
  "do not change game files" tension is still open (`docs/PROGRESS.md`). Only the owner can decide the risk.

## Rules

| Tick | What it changes |
|---|---|
| Component names | `Class/Size/Grade` before the name (class from the description's `Class:` line, size and grade from the database) |
| Missiles | signature and size tag (`[IR3]`), roman numeral dropped |
| Multitool attachments | one-word names |
| Illegal goods | `[!]` before anything a jurisdiction lists as controlled or prohibited (it varies by place) |
| Raw commodities | "Raw Silicon" reads "Silicon (Raw)" |
| Contract titles | reputation amounts, `[BP]` / `[BP]*`, and a guessed `[Flight]` / `[Land]` |
| Contract descriptions | reputation by faction, cooldown, ace pilot chance, scan signatures of the ores asked for, blueprint pools, optionally debug names |

Build time on the owner's PC: about 5 s per channel (2026-12-22).

## Text in the game folder that is not ours

A file another tool wrote (including the community file an older mobiCockpit downloaded) is never kept current. Apply replaces it (the first file ever replaced is kept as
`global.ini.mobicockpit-backup`; a later one that is not ours is copied to a `.mobicockpit-removed-<time>` name), Restore previous file only touches our own file, and Use the game's own text renames any file away, the backup too, without deleting anything.
Restore previous file puts back that backup, which may itself be an old third-party file; the game's own text is the other button.

## Open gaps

See "Open work" in `docs/PROGRESS.md`.

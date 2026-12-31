# Our own text pack: design, rules and open gaps

**StarStrings is the optional base of the pack again** (owner, 2026-12-30; it was dropped 2026-12-22): https://github.com/MrKraken/StarStrings. `cockpit/starstrings.py` downloads it to the
player's PC, `textpack.layer` puts our extras on top. It has no licence file (read 2026-12-30), so nothing of it is bundled, committed or copied into our rules (rule 9).

How the two are joined, per text: StarStrings' value where it changed the text (plus our `[Flight]` / `[Land]` tag on titles and `[!]` where it has none), else our own edit, else the game's text.
Its first line names the game build it was made for. For another build, only its texts that still contain the game's current wording in full are taken. The rule ticks only govern what we add.
Measured on build 5.0.0 13486822: 2,551 texts from StarStrings, 898 with our extras; pretending another build, 2,357 were still usable.

Built 2026-12-19 (owner: own generator, in phases); the downloaded community text file it replaced was retired 2026-12-22. Code: `cockpit/textpack.py` (build),
`cockpit/textapply.py` (write, restore, remove), Settings > Text pack, rule 13a. Field-by-field findings and measured match rates: `docs/DCB_SPIKE.md`.

## Design

- **Rules, not text.** The app ships a small rule set (and no text of StarStrings) and builds the pack on the player's PC from their own vanilla `global.ini` and `Game2.dcb`, both read from `Data.p4k`.
  No CIG text and no one else's text is distributed.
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

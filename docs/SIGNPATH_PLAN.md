# SignPath Foundation: application plan

**Since 2026-12-26 there is no installer:** the zip is Velopack's portable copy and updates itself (`docs/DECISIONS.md`). What this file says about `Setup.exe` is to be read as the zip, until it returns.

Status (2026-12-06): **preparing, not applied.** Read from https://signpath.org/apply (the form) and https://signpath.org/terms (the conditions).
Why: the app and installer are unsigned (decision in `docs/DECISIONS.md`, 2026-12-06); SignPath Foundation gives free code signing to open-source
projects, with the certificate issued to "SignPath Foundation" (so they are the publisher and set the rules). This plan lists what the form asks,
where mobiCockpit stands against each condition, and the work to do before applying. Nothing here changes a rule in `AGENTS.md`.

## Verdict in one paragraph

We meet the licence, "released", "documented" and "maintained" conditions today. Four things are missing: **reputation** (the repo is 4 days old with 0 stars,
0 forks and about 8 downloads per release; SignPath says it will not sign executables from "source code that nobody knows"), **a verifiable CI build** (releases are built
on the owner's PC; SignPath signs artifacts built by a supported CI such as GitHub Actions), **a "Code signing policy" section** on the README/download page, and **version
metadata** in the exe. The owner also needs two-factor authentication on GitHub and SignPath. Recommendation: do the preparation work now (it is useful anyway),
apply only once the reputation line has something to show.

## The application form (fields, and the draft answer for each)

| Field | Draft answer |
|---|---|
| Project Name* (a Google search for it should identify the project) | `mobiCockpit` |
| Repository URL* | https://github.com/h2mCoreAi/mobiCockpit |
| Homepage URL* | the repository page for now (or a GitHub Pages page, see work item 3) |
| Download URL (must say the project uses SignPath Foundation for code signing) | https://github.com/h2mCoreAi/mobiCockpit/releases/latest, plus the README "Code signing policy" section |
| Tagline* | Read-only Star Citizen companion dashboard: ship, flight, vitals, contracts and loadout on a second screen. |
| Category* | the closest game/utility entry in the dropdown (the options are not visible without the form's own UI) |
| Description* | A free, MIT-licensed, unofficial companion for Star Citizen. It reads the game's local telemetry stream and `Game.log` (never sends input, never reads game memory) and shows ship, flight data, vitals, contracts, loadout and zone in a window, a transparent HUD, a browser or on a tablet. Windows installer with a built-in updater that only talks to this project's GitHub releases. |
| Reputation* | the honest facts at application time: GitHub stars, forks, release download counts, issues and any community posts (Spectrum, Reddit, Discord) with links. **Today this field is weak: see "Reputation" below.** |
| Maintainer Type | an individual (single maintainer) |
| Build System* | GitHub Actions (needs work item 2 first) |
| First name*, Last name*, Email* | the owner's, for the SignPath account (the owner types these) |
| Company Name | blank (no organisation) |
| Primary Discovery Channel*, exact source | the owner's honest answer |
| reCAPTCHA | the owner solves it; Claude does not submit the form |

The form is a HubSpot form with reCAPTCHA. Claude prepares the answers and the repository; **the owner submits the application** (it carries the owner's name and email).

## Conditions vs mobiCockpit

| Condition (from /terms) | Status |
|---|---|
| No malware or PUPs | OK. Defender and VirusTotal clean on 0.3.1 `Setup.exe` (`docs/UPDATER_PLAN.md`, open item 3). |
| OSI licence, no commercial dual licensing | OK: MIT. |
| No proprietary code | OK: Orbitron font is OFL, mobiThrottle logic is the owner's own MIT code, the text pack is built from the player's own files, no CIG files (`THIRD_PARTY_NOTICES.md`). |
| Actively maintained | OK (commits daily) but young. |
| Already released in the form to be signed | OK: v0.3.1 installer and zip. |
| Functionality described on the download page | OK: README. |
| Sign own projects / own binaries only | OK for `mobiCockpit.exe`. Open question: Velopack's `Update.exe` and the Setup bundle are upstream-built (MIT) pieces. Plan: sign only `mobiCockpit.exe` and the final `Setup.exe`, leave Python, Qt-less runtime DLLs and Velopack's own files to their vendors; ask SignPath in the application if they accept the Setup bundle. |
| No hacking tools | OK: read-only dashboard. |
| Respect privacy: data sent to systems the user did not specify needs a privacy policy, shown at install, with a way to turn it off | We send **no user data**. The app contacts GitHub only (update check), which can be turned off, and the wire check showed no ID is sent (`docs/UPDATER_PLAN.md`). Needs a short written privacy policy (work item 4). The stock sentence "will not transfer any information unless requested" would be **untrue** here (the check is on by default), so write our own. |
| Announce system changes | The text pack writes `global.ini` and one `g_language` line in the game folder, only on the player's Apply: documented (README, Settings, rule 13a). The installer creates shortcuts and an Add/Remove entry (Velopack standard). Mention both in the policy text. |
| Provide uninstallation | OK: Velopack registers an uninstaller (Add/Remove Programs). |
| Multi-factor authentication for SignPath and the repo host | **Owner action:** confirm two-factor on the GitHub account (also in the signing decision) and enable it on SignPath. |
| Roles: authors, reviewers, approvers | Single maintainer: the owner is author, reviewer and approver. State it plainly on the policy page; GitHub cannot force a second reviewer. Every release needs the owner's manual approval in SignPath (this is by design). |
| "Code signing policy" on the home page and the download/release pages, with the exact line "Free code signing provided by SignPath.io, certificate by SignPath Foundation", the team roles and the privacy policy | **Missing** (work item 3). |
| Binaries built from source in a verifiable way (CI) | **Missing** (work item 2). |
| Metadata: product name and version set on every signed binary, same version in each build | Done in the source (work item 1); shows in the next release build. The Velopack stub `Update.exe` is upstream and not signed by us. |
| Reputation of executable programs | **Weak today.** See below. |

## Reputation (the likely blocker)

SignPath's page says it does "initial verification of project reputation and control" and that executables need "a certain verifiable reputation".
Today: created 2026-12-02, 0 stars, 0 forks, 0 issues, about 8 downloads per release, no coverage. A Google search for "mobiCockpit" will not yet show the project.
What helps, honestly and without gaming it (no fake stars or accounts; SignPath checks and it would end the application):
- Post the project where Star Citizen players are (Spectrum forum, r/starcitizen, the Star Citizen Discord tool channels, community-text communities) and answer the feedback.
- Keep the release cadence and the changelog; keep issues open for questions.
- Give the repo a description and topics (`star-citizen`, `dashboard`), a screenshot-rich README (exists), and a stable project name.
- Apply when there is something real to point at (a few weeks of use, some stars and downloads, a thread or two). If the first answer is no, the page says they listen to arguments about a specific situation.

## Work plan (in order; each its own commit; the owner decides each)

1. **Version metadata (DONE 2026-12-06).** Built into `tools\build.ps1` via `tools/make_version_file.py`; `tools\release.ps1` fails on an exe without it; a test in `tests/test_updater.py`. Checked on a scratch build: ProductName `mobiCockpit`, ProductVersion 0.3.1, publisher `TheRealKestryl`; the built exe passed `--selftest`. Original item: give `mobiCockpit.exe` a Windows version resource (product name `mobiCockpit`, product version = `cockpit/__init__.py`, company/description) through
   PyInstaller's `--version-file` generated in `tools\build.ps1`. Test: `VersionInfo` shows it; a test reads it. Needed anyway for SmartScreen reputation and the exe's properties dialog.
2. **CI build on GitHub Actions (WORKS, manual run 2026-12-06; the tag path is untested).** Result of run 47680726323: tests, build (version resource present), pack, upload and the VirusTotal scan all pass; VirusTotal verdict on the CI `Setup.exe` 0 malicious of 68 engines, the zip 0 of 66. The first run failed only because `vpk` refuses to rebuild an already published version; manual runs now skip the previous-release download. Parity with the local 0.3.1 build: the same files, plus 43 Microsoft `api-ms-win-core-*.dll` (UCRT, picked up on the runner; about 2.3 MB more, harmless) and two byte-level differences (the exe, `index.html` line endings from the checkout). The CI zip's exe passed `--selftest`. The first tag build (v0.3.2, run 47684196467) also worked, including the draft-release job and deltas. An installed 0.3.1 updating in-app to the CI-built 0.3.2 also worked (owner, 2026-12-06). Earlier text:  `.github/workflows/build.yml`: build job (pinned deps via `requirements-lock.txt`, `vpk` 1.2.161, `vpk download github` for deltas, `tools/release.ps1`), a scan job (VirusTotal upload with `crazy-max/ghaction-virustotal` v5.0.0 plus `tools/vt_report.py` for the verdict) and, on a version tag only, a draft-release job. The VirusTotal secret `VT_API_KEY` was added by the owner. Needs a first run to prove it: a manual run (Actions, build, Run workflow) needs the file on the default branch, so it takes a push to `main` (owner's OK). Original description:  A workflow that checks out a tag, installs the pinned requirements, runs the tests, runs `tools\build.ps1` and `vpk pack` on `windows-latest`,
   and uploads the unsigned artifacts. Needs the Python version pinned in CI (we use 3.14 locally; check the runner has it or use `actions/setup-python`), the `vpk` tool pinned to 1.2.161,
   and the workflow action versions pinned by commit SHA. Gate: a CI build whose `Setup.exe` installs and updates like the local one (the scratch install test from `docs/UPDATER_PLAN.md` phase 5).
   This also gives the VirusTotal workflow (`docs/UPDATER_PLAN.md` item 7) a home.
3. **Code signing policy and privacy policy text (DONE 2026-12-06, not yet pushed).** README section "Code signing policy" (honest status: unsigned today, SignPath application in preparation; the SignPath line; what is signed; roles; privacy link; how to verify a download) and `PRIVACY.md` (what stays on the PC, the three GitHub requests with defaults and how to turn each off, what the installer and the text pack change, release builds). The owner confirmed (2026-12-06) that GitHub two-factor authentication is on, as the README states; SignPath needs it on the SignPath account too. After acceptance: change the status line to signed and keep the wording. Original description: A "Code signing policy" section in `README.md` (and the release notes template): the exact SignPath line, roles (the owner as
   author/reviewer/approver), privacy policy link; a `PRIVACY.md` (what the app contacts: GitHub only, no ID, how to turn each off, what the app writes and where). Gate: the text is on the
   default branch before applying, because the reviewers read the page. Optionally a GitHub Pages homepage.
4. **Owner actions (Claude cannot do these):** two-factor authentication on GitHub (check) and SignPath; create the SignPath account when the application is accepted; type and submit the form.
5. **Apply** when reputation has something to show and items 1 to 3 are on `main`. Claude supplies the final answers from the table above, updated with the real numbers.
6. **After acceptance:** SignPath project and signing policy setup; the GitHub Actions trusted-build connector; an artifact configuration that signs `mobiCockpit.exe` first, then packs with
   `vpk`, then signs `Setup.exe` (Velopack can call an external signing command, so test that on a scratch pack first); every release waits for the owner's approval in SignPath.
   Update the README/START-HERE (they currently explain the unsigned warning; keep that text until the first signed release ships), `docs/DECISIONS.md` and `docs/HANDBOOK.md`.

## Paused until there is usage (owner decision, 2026-12-06)

The application would be rejected today (too little usage), so the work stops here. Done and useful without SignPath: exe version metadata, the CI build with the VirusTotal scan and draft release,
the pinned build dependencies, `PRIVACY.md` and the README "Code signing policy" section (it says plainly that releases are unsigned today). **Deliberately not built:** the SignPath signing step in the
workflow (needs an accepted project and SignPath's own setup, and cannot be tested before that).

What happens meanwhile:
1. The next real release goes through the CI tag path (the draft-release job and delta packages are still untested there).
2. The owner lets people know about the project (Spectrum, r/starcitizen, Discord tool channels, community-text communities); optional: repo topics `star-citizen`, `dashboard` (the owner decides, it changes the public repo page).
3. **Re-apply when** there are a few weeks of use, a handful of stars, steady release downloads (about 8 per release on 2026-12-06) and at least one community thread or post to link in the Reputation field.
   Then: refresh the form answers above with the real numbers, the owner submits, and after acceptance do work item 6 (the SignPath project, the GitHub Actions connector, signing `mobiCockpit.exe`, then `Setup.exe`) and change the README status line.
4. Check the plan's facts again before applying: the form fields and `/terms` may have changed.

## Risks and things to expect

- The certificate belongs to SignPath Foundation, so SmartScreen still needs time to learn the new publisher; "unknown publisher" turns into "SignPath Foundation" immediately, but a warning can remain for a while.
- SignPath may pause or revoke the subscription if the project breaks its code of conduct; the repository (including build scripts and CI) is what they verify, so reviews of workflow files matter.
- The in-app updater's hash check stays; signing adds publisher trust, it does not replace it. Velopack checks package SHA-256 only, so the signature of the installer matters for first installs and SmartScreen, not for in-app updates.
- A rejected application costs nothing but time; keep the answers factual.

# Throttle bar in mobiCockpit: plan and verification gates

> **History:** built and released in v0.2.0; "nothing built" below is out of date.

Status: PLAN, nothing built. Written 2026-12-03 after reviewing the standalone mobiThrottle app (owner's, MIT, by TheRealKestryl;
`D:\Documents\Mitch\Star Citizen\mobiThrottle`, v0.2.0). The owner wants all of it inside mobiCockpit: device auto-detect, axis pulldown,
setup guide, the bar, detents, home chirp, disconnect alert, two saved positions, hotkeys.

## What mobiThrottle is (reviewed)

PySide6 (Qt) window and tray + pygame-ce for HID reads and sound, about 3,400 lines in 17 files, 60 Hz poll. Pieces worth carrying over:

| mobiThrottle | What it does | In mobiCockpit |
|---|---|---|
| `devices.py` `_Joysticks`, `list_joysticks`, `find_joystick` | lists sticks, finds the saved one by GUID | `cockpit/joy.py` (new): list devices and axes, find the saved one by name + vid:pid |
| `throttle.py` `_poll` | reads the saved axis, reverses it, feeds the bar and the chirp logic | `joy.Throttle` poll on the HUD thread |
| `detect.py` `pick_axis`, `AxisDetector`, `AxisStats`, `detent_crossed` | 3 s sweep picks the throttle-like axis; rest jitter and deadzone hint; detent crossing | ported as pure functions (they have no Qt in them except the timer) |
| `bar.py` | frameless always-on-top bar, click-through, home flash, centre-zero colours | `hud.render_throttle` (Pillow) on a third `hudwin.Overlay` |
| `setup_guide.py` (11 steps), `settings_window.py` | wizard and settings | a stepper dialog and a section in the page's Settings (web, like the HUD settings) |
| `throttle.py` positions 1 and 2, hotkeys | SCM / NAV spots, two hotkeys | saved positions + the existing hotkey code (`RegisterHotKey` or key-state poll); no keyboard hook |
| chirp / disconnect tone | pygame mixer | `winmm PlaySoundW` from memory (see Phase 5) |

## Why not literally embed the app

- Qt is a second GUI framework and event loop next to pywebview, pystray and the Win32 HUD thread. mobiThrottle's own notes put its slimmed
  build at 55 to 70 MB; mobiCockpit is 51 MB today. Two tray icons, two single-instance locks, two config files.
- pygame's joystick layer is what crashed mobiThrottle on the owner's PC (use-after-free on a stale joystick handle, fixed 2026-10-30 by
  "init once, never re-init"). The Windows joystick API (`joyGetPosEx`) keeps no handle between calls, so that failure class cannot exist.
- mobiCockpit already has what the bar needs: a layered per-pixel-alpha overlay (`hudwin.Overlay`), drag and click-through, saved
  positions, hotkeys, a web settings page, a tray. So the plan ports the features and the tested logic, not the runtime.

## Verification already done (Phase 0, 2026-12-03, read-only, this PC)

| Check | Result |
|---|---|
| winmm sees the owner's device | Yes: id 0, vid:pid 231d:0201 (VKB), 6 axes, 32 buttons, reads ok. |
| SDL (pygame) sees the same device | Yes: "VKBsim Gladiator EVO L", 6 axes, 128 buttons, 1 hat. winmm shows only 32 buttons (irrelevant: we read axes). |
| Device name for the pulldown | winmm reports the generic "Microsoft PC-joystick driver". The real name comes from the registry (`HKCU\System\CurrentControlSet\Control\MediaProperties\PrivateProperties\Joystick\OEM\VID_231D&PID_0201`, value `OEMName`): returned " VKBsim Gladiator EVO L " (trim it). Verified. |
| Cost of a read | 0.5 microseconds per `joyGetPosEx`: 0.002 percent of one core at 30 Hz. |
| Unplugged / absent | An id with no device returns an error (165 for an invalid id); an unplugged device returns 167 (`JOYERR_UNPLUGGED`, documented; not yet seen on hardware). |
| Python `winsound` for the chirp | `SND_MEMORY` with `SND_ASYNC` is refused by Python ("Cannot play asynchronously from memory"). Use a tiny thread with the synchronous call, or call `PlaySoundW` through ctypes directly. Decided in Phase 5. |

Not verified yet (the gates below): that the 6 winmm axes match SDL's axis numbers and ranges on this device while it moves; behaviour
with two or more devices; hot-plug; a device with more than 6 axes (winmm cannot see them: the fallback is raw HID, Phase 1b).

## Phase 1 live comparison result (2026-12-03, owner moved all axes of the VKB Gladiator EVO L for 25 s)

winmm and SDL agree exactly (mean difference 0.000, full -1..1 range on all six axes). The NUMBERING differs for three axes: winmm X, Y, Z
are SDL 0, 1, 2; winmm R is SDL 5, winmm U is SDL 4, winmm V is SDL 3. Consequence: the app saves an axis by its winmm NAME (X, Y, Z, R,
U, V), never by an index, and an `axis_index` imported from the owner's mobiThrottle config needs this device's mapping (SDL 3 -> V, 4 -> U,
5 -> R). Other devices may order theirs differently, which is why the pulldown and Detect show the axis name and a live value. Still not
tested: a second device, hot-plug on hardware, a device with more than six axes (none on this PC).

## Phase 2 gate result (2026-12-03)

Script run of the real service against the owner's VKB, 65 s: off 0.000 percent of a core; on and resting 0.35 percent (with Python's memory tracer
running, which inflates it) and the Python heap grew 3 KB in 40 s (bounded); published 2 messages while resting; off again 0.000; the thread
ends on stop. Unit tests cover unplug (no read of a gone device, found again after 5 s), a saved device that is absent (not swapped for another),
rate limiting without losing the last change, and settings clamping. A junk `throttle` post could have wiped the saved settings (found by a
test, fixed). Not verified: the wiring in `app.py` in a running app (compile-checked only; importing it headless hangs, as it always has, so it needs
the real window: Phase 3), unplug/replug on hardware (owner), a second device.

## Phases, each with a gate that must pass before the next starts

**Phase 1. Input layer, `cockpit/joy.py`, pure and testable. STATUS 2026-12-03: code and unit tests done (8 tests pass); the live comparison PASSED on 2026-12-03 (see the result below).**
Enumerate devices (id, name from the registry, vid:pid, axis count, per-axis range from the caps); read an axis as -1..1; error codes mapped to
"unplugged". Port `pick_axis`, `AxisStats`, `detent_crossed`, deadzone and reverse as pure functions; the device read is injectable.
Gate: unit tests with a fake reader (sweep, spring-back axis versus throttle axis, jitter, unplug); then an owner-assisted live comparison
(`local/joy_compare.py`, to be written, prints winmm and SDL values side by side for 15 s while the owner moves the throttle and stick):
every axis must agree within 1 percent and the mapping (winmm X, Y, Z, R, U, V to SDL index) is recorded in `docs/DECISIONS.md`.
If it does not agree, or a device shows more than 6 axes in SDL, Phase 1b: raw HID (`hid.dll`) before going on.

**Phase 2. Poll engine and state. STATUS 2026-12-03: built and gated (see the result below); only the app wiring awaits a live look in Phase 3.**
A poll thread that idles (a half-second wait, 0 percent CPU) while the feature is off, and runs at 60 Hz while it is on (30 until 2026-12-03: the bar looked choppy); default off so a player
without a stick pays nothing. (Changed from the first draft: no "something shows it" test, it adds nothing at this cost.) The HUD will read the engine directly; the page's stream gets at most 10 updates a second. Publishes `throttle: {value, connected, home}` into the state snapshot (the web page and HUD both read it).
A slow rescan (about 5 s) when no device is found, with no re-init of anything.
Gate: tests; CPU of the running test instance (port 8751) with the feature off, on and idle, on and moving: must stay under 0.5 percent
of a core and add no memory growth over 10 minutes; unplug and replug the stick on the owner's PC (owner-assisted).

**Phase 3. The bar. STATUS 2026-12-03: BUILT and gated (renderers, previews approved, third overlay window, position settings, spots 1/2, home flash; `--selftest` on 8751 passed the real wiring). Owner's live look over the game and the settings UI (Phase 4) remain.**
`hud.render_throttle` (vertical or horizontal, line and background colours and opacity, centre-zero colours, detent marks, home flash,
disconnected look) on a third overlay; click-through, drag in Edit mode, size, positions 1 and 2 ("SCM" / "NAV") with a click or hotkey
to swap, like the two HUD positions. A THR cell in the collapsed flight strip and a row in the full flight panel.
Gate: render tests for every state; preview images the owner approves BEFORE wiring them in; window test on port 8751 with a fake axis.

**Phase 4. Settings and setup guide in the page. STATUS 2026-12-03: built and browser-checked on 8751 with the real VKB (8-step guide; chirp and hotkey steps arrive with Phases 5 and 6); owner's try-out with a moving throttle remains.**
Device pulldown, axis pulldown with a live preview bar and the AxisStats readout, Detect, Reverse, deadzone, orientation, colours,
detents, chirp options. The 11-step guide as a dialog stepper; it opens on first use only when a stick is present and the owner turned the
feature on. Settings saved with the other HUD settings (`clean_config` clamps everything).
Gate: browser-pane run on 8751 with a fake device list (several devices, one with 8 axes, none); every control posts and survives a restart;
tests for the clamping; no setting is read from the network or from outside the settings file.

**Phase 5. Sound. STATUS 2026-12-03: built; the owner's ears over the game remain the gate.**
Home chirp, detent chirp, disconnect tone: 22 kHz mono WAV made in memory (the same sine and fade as mobiThrottle), played through
`PlaySoundW` (shared audio path, works while a game has the window). Cooldown and count as in mobiThrottle.
Gate: owner hears them with Star Citizen in the foreground; no thread left running; silent when the sound setting is off.

**Phase 6. Hotkeys. STATUS 2026-12-03: built; the owner pressing them over the game remains the gate.**
Toggle bar and swap position through the existing hotkey code. No `WH_KEYBOARD_LL` hook, ever. Gate: the existing hotkey tests extended;
owner presses them over the game.

**Phase 7. Rules, docs, build. STATUS 2026-12-03: done except the owner's acceptance on the live game; built exe passed the clean-folder selftest.**
Amend the rules (below), `AGENTS.md` table and layout, `DECISIONS.md`, `PROGRESS.md`, `CHANGELOG.md`, a credit line for mobiThrottle in
`THIRD_PARTY_NOTICES.md` (same owner, MIT). Rebuild; check the size (no Qt, no pygame: expected within a few MB of 51 MB); relaunch.
Gate: all tests, the docs test, the size and a clean-folder start; owner acceptance on the live game. Commit only on the owner's word.

## Rule change (approved by the owner 2026-12-03, now rule 12 in `AGENTS.md`)

Reading a game controller's axis values is passive and read-only, but rules 1 and 2 were written about the game. Proposed wording: "mobiCockpit
may read the position of the player's own game controllers (axis values through the Windows joystick interface), read-only. It never
sends anything to a controller, never remaps, and never reads or writes the game."

## Risks and the answer to each

| Risk | Answer |
|---|---|
| winmm hides axes above the sixth, or numbers them differently from SDL | Phase 1 comparison; Phase 1b raw HID if needed. The owner's VKB shows 6 in both. |
| Some devices are not visible to winmm at all (rare HID-only devices) | The device list says what was found; Phase 1 checks this PC. If the owner's other devices are missing, 1b. |
| Pulldown names are generic | Registry `OEMName`, fallback "Joystick N (vid:pid)". Verified for the VKB. |
| Polling cost on the HUD thread | 0.5 microseconds per read; the thread already ticks at 60 Hz. |
| Click-through bar plus the click-to-collapse polling | The bar is its own window; no click polling on it. |
| Sound fails silently while a game has focus | Phase 5 gate is the owner's ears on the real game. |

r"""Small shared facts about the game folder (rule 2: files only). Read-only."""
import pathlib
import subprocess
import sys
import threading
import time

LANG_LINE = "g_language = english"
BACKUP_SUFFIX = ".mobicockpit-backup"
CHANNELS = ("LIVE", "PTU")


def game_running():
    """True while StarCitizen.exe is in the process list (a read-only look; the process is never touched)."""
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq StarCitizen.exe", "/NH", "/FO", "CSV"], capture_output=True, text=True, errors="replace", timeout=10,
                             creationflags=0x08000000).stdout
        return "starcitizen.exe" in out.lower()
    except (OSError, subprocess.SubprocessError):
        return False


def game_running_strict():
    """Like game_running, but when the process list cannot be read it says True (refuse), never False: a write must not slip through a failed look."""
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq StarCitizen.exe", "/NH", "/FO", "CSV"], capture_output=True, text=True, errors="replace", timeout=10, creationflags=0x08000000)
        return out.returncode != 0 or "starcitizen.exe" in out.stdout.lower()
    except (OSError, subprocess.SubprocessError):
        return True


SHOWN_SECS = 3.0
_shown_lock, _shown = threading.Lock(), [float("-inf"), True]


def running_shown(running):
    """What a page may show for `running`. The real look starts a program each time, so its answer is kept for SHOWN_SECS. Never for a decision before a write."""
    if running is not game_running_strict:
        return bool(running())
    with _shown_lock:
        if time.monotonic() - _shown[0] > SHOWN_SECS:
            _shown[1] = game_running_strict()
            _shown[0] = time.monotonic()
        return _shown[1]


def channel_roots(game_dir):
    """[(name, folder)] of the installed channels: LIVE and PTU next to each other, or just the chosen folder."""
    if not game_dir:
        return []
    g = pathlib.Path(game_dir)
    found = [(n, g.parent / n) for n in CHANNELS if (g.parent / n).is_dir()]
    if found and any(p.resolve() == g.resolve() for _, p in found):
        return found
    return [("LIVE", g)] if g.is_dir() else []


def language_of(root):
    """The value of the `g_language` line in user.cfg (lowercase), or None when there is no such line or the file cannot be read."""
    try:
        text = (pathlib.Path(root) / "user.cfg").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip().lstrip("\ufeff").lower() == "g_language":
            return value.strip().lower()
    return None

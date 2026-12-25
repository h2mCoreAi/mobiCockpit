r"""Small shared facts about the game folder (rule 2: files only). Read-only, except `ensure_language_line`, the one `user.cfg` line rule 13a allows."""
import pathlib
import subprocess
import sys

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


def ensure_language_line(root):
    """Append `g_language = english` to user.cfg when no g_language line exists. Returns True if it added the line. Never edits anything else."""
    cfg = pathlib.Path(root) / "user.cfg"
    try:
        text = cfg.read_text(encoding="utf-8", errors="replace") if cfg.exists() else ""
    except OSError:
        return False
    if language_of(root) is not None:
        return False
    with open(cfg, "a", encoding="utf-8", newline="") as f:
        f.write(("\r\n" if text and not text.endswith(("\n", "\r")) else "") + LANG_LINE + "\r\n")
    return True

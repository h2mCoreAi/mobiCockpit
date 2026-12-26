"""Launch Game (rule 15): start the official RSI Launcher from the dashboard, and only while Star Citizen is not running.

What this does and does not do:
  * It starts `RSI Launcher.exe` (the CIG launcher: login, patching, anti-cheat all stay its business), exactly as double-clicking
    its shortcut would. It never starts StarCitizen.exe itself, passes no arguments and sends no input or keys.
  * "Running" is a read-only look at the process list (`gamefiles.game_running`); the process is never opened or touched.
  * The launcher's path is found on disk (next to the game folder, or under Program Files); nothing is written anywhere.
Code is injectable (process check, file test, opener, clock) so the tests never start anything.
"""
import logging
import os
import pathlib
import threading
import time

from . import elevated, errors, gamefiles

log = logging.getLogger(__name__)

EXE = "RSI Launcher.exe"
RUNNING_TTL = 5.0                    # seconds a "is the game running" answer is reused (the check starts a short tasklist process)
COOLDOWN = 20.0                      # seconds after a click during which another click is ignored (the launcher takes a while to appear)


def find_launcher(game_dir=None, env=None, isfile=os.path.isfile):
    """Path of RSI Launcher.exe, or None. Looks next to the game folder first (<root>\\StarCitizen\\LIVE -> <root>\\RSI Launcher),
    then in the default Program Files folders."""
    cands = []
    if game_dir:
        g = pathlib.Path(game_dir)
        cands += [g.parent.parent / "RSI Launcher" / EXE, g.parent / "RSI Launcher" / EXE]
    env = os.environ if env is None else env
    for var in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        if env.get(var):
            cands.append(pathlib.Path(env[var]) / "Roberts Space Industries" / "RSI Launcher" / EXE)
    for c in cands:
        if isfile(str(c)):
            return str(c)
    return None


def _startfile(path):
    # the shell's "open", like a double click; Windows only. The launcher gets ITS OWN folder as its working folder: by default it would inherit
    # ours, and for as long as it runs Windows would then refuse to replace or delete the app's folder (an update or a rebuild).
    os.startfile(path, cwd=os.path.dirname(os.path.abspath(path)))


class Launcher:
    def __init__(self, get_game_dir, running=gamefiles.game_running, find=find_launcher, opener=_startfile, clock=time.monotonic, admin=elevated.is_admin):
        self.get_game_dir, self.running, self.find, self.opener, self.clock, self.admin = get_game_dir, running, find, opener, clock, admin
        self._lock = threading.Lock()
        self._seen = (-1e9, False)   # (when, running) cache
        self._last_launch = -1e9

    def _is_running(self, fresh=False):
        with self._lock:
            now = self.clock()
            if fresh or now - self._seen[0] >= RUNNING_TTL:
                self._seen = (now, bool(self.running()))
            return self._seen[1]

    def snapshot(self):
        """{"running": the game is in the process list, "available": the launcher was found and may be started from here, "launching": a click was just handled}"""
        return {"running": self._is_running(), "available": not self.admin() and bool(self.find(self.get_game_dir())),
                "launching": self.clock() - self._last_launch < COOLDOWN}

    def launch(self):
        """Start the RSI Launcher. Refuses when this app runs as administrator (the launcher and the game would too), while the game runs, when the launcher is not found, or right after a click.
        Returns the snapshot plus `ok` and, when it did not start, `error`."""
        if self.admin():
            return dict(self.snapshot(), ok=False, error=elevated.why_off("it does not start the launcher"))
        if self._is_running(fresh=True):
            return dict(self.snapshot(), ok=False, error="Star Citizen is already running.")
        path = self.find(self.get_game_dir())
        if not path:
            return dict(self.snapshot(), ok=False, error="RSI Launcher.exe was not found next to the game folder or in Program Files.")
        if self.clock() - self._last_launch < COOLDOWN:
            return dict(self.snapshot(), ok=True)                      # already started a moment ago: do not start a second one
        try:
            self.opener(path)
        except OSError as e:
            log.exception("the RSI Launcher could not be started")
            return dict(self.snapshot(), ok=False, error="Could not start the launcher: %s." % errors.why(e))
        self._last_launch = self.clock()
        return dict(self.snapshot(), ok=True)

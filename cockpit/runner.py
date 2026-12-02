"""Shared startup: used by `python -m cockpit` (browser) and `python -m cockpit.app` (native window)."""
import argparse
import pathlib
import socket
import sys
import threading
import time

from . import client, gamelog, logger, mock
from . import schema
from .settings import Settings, default_dir
from .state import State
from .web import make_server


def default_log_dir():
    """Packaged exe: user data (the package folder may be read-only and is wiped by updates).
    Source runs: `logs` next to the source tree."""
    if getattr(sys, "frozen", False):
        return default_dir() / "logs"
    return pathlib.Path(__file__).resolve().parents[1] / "logs"


def make_parser(prog="mobicockpit"):
    ap = argparse.ArgumentParser(prog=prog, description="Read-only Star Citizen telemetry dashboard")
    ap.add_argument("--target", default="127.0.0.1:2942", help="game telemetry address")
    ap.add_argument("--mock", action="store_true", help="run a fake telemetry server (no game needed)")
    ap.add_argument("--port", type=int, default=8750)
    ap.add_argument("--lan", action="store_true",
                    help="serve on all interfaces so phones/tablets can connect (no auth!)")
    ap.add_argument("--log-dir", default=str(default_log_dir()),
                    help="where logs are written (default: %%APPDATA%%/mobiCockpit/logs when packaged, else ./logs)")
    ap.add_argument("--no-log", action="store_true", help="do not write the telemetry log file")
    ap.add_argument("--game-log", help="path to Game.log (default: look in common install folders)")
    ap.add_argument("--settings-dir", help="folder for settings.json and window.json (default %%APPDATA%%/mobiCockpit)")
    ap.add_argument("--game-dir", help="Star Citizen LIVE folder (the one with Bin64); default: saved setting, then common paths")
    ap.add_argument("--no-gamelog", action="store_true", help="do not read Game.log (no missions)")
    return ap


def _primary_ip():
    """The address this PC uses to reach the router. A UDP connect only picks the route; nothing is sent."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return None


def lan_urls(port):
    """URLs a tablet on the same network can open. Virtual adapters (WSL, Hyper-V, Docker, VPN) also have
    private addresses that no other device can reach, so when the router-facing address is known it is the only one."""
    ips = set()
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if ip.startswith(("192.168.", "10.")) or (ip.startswith("172.") and 16 <= int(ip.split(".")[1]) <= 31):
                ips.add(ip)
    except (OSError, ValueError):
        pass
    main = _primary_ip()
    if main in ips:
        ips = {main}
    return ["http://%s:%d/" % (ip, port) for ip in sorted(ips)]


def running_instance(port, timeout=0.6):
    """Version string of a mobiCockpit already serving this port on this PC, else None. Used so a second launch
    brings the first one forward instead of starting a twin."""
    import json
    import urllib.request
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/state" % port, timeout=timeout) as r:
            d = json.loads(r.read(4 * 1024 * 1024))
    except (OSError, ValueError):
        return None
    if isinstance(d, dict) and (d.get("app") == "mobiCockpit" or {"seq", "fields", "setup"} <= set(d)):
        return str(d.get("version") or "?")           # older builds had no "app" key
    return None


def ask_to_show(port, timeout=1.5):
    """Ask the running copy to show its window. False if it could not (an older build, or browser mode)."""
    import urllib.request
    try:
        req = urllib.request.Request("http://127.0.0.1:%d/api/show" % port, data=b"{}", method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200
    except OSError:
        return False


def clean_window(st, bounds=None):
    """Saved window geometry made safe to reuse. A minimised window reports x/y of -32000 and a tiny size, and a
    monitor can be unplugged: such values are dropped so the window never opens off-screen or unusably small.
    bounds: (left, top, right, bottom) of the whole desktop, when known."""
    def n(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    st = st if isinstance(st, dict) else {}
    out = {"top": bool(st.get("top")), "w": 1300, "h": 850}
    if n(st.get("w")) and 400 <= st["w"] <= 20000:
        out["w"] = int(st["w"])
    if n(st.get("h")) and 300 <= st["h"] <= 20000:
        out["h"] = int(st["h"])
    x, y = st.get("x"), st.get("y")
    if n(x) and n(y) and x > -30000 and y > -30000:
        if bounds is None or (bounds[0] - out["w"] + 120 <= x <= bounds[2] - 120 and bounds[1] - 10 <= y <= bounds[3] - 80):
            out["x"], out["y"] = int(x), int(y)
    return out


def start(a, hooks=None):
    """Start the data threads and build (not run) the HTTP server. Returns (srv, stop_event, info).
    Raises OSError when the port cannot be bound; nothing has been started in that case."""
    state, stop = State(), threading.Event()
    types, labels = {}, {}                      # shared, filled in place by the setup step (and refreshed after a patch)
    settings = Settings(a.settings_dir)
    setup = schema.Setup(state, pathlib.Path(a.settings_dir) if a.settings_dir else default_dir(), labels, types,
                         static_labels=pathlib.Path(__file__).parent / "static" / "labels.json")
    lan = bool(a.lan or settings.get().get("lan"))
    srv = make_server("0.0.0.0" if lan else "127.0.0.1", a.port, state, settings, setup, hooks)   # first: it can fail
    target = a.target
    if a.mock:
        target = "127.0.0.1:2943"
        mock.serve(target)
    found = gamelog.find_game_log(a.game_log)
    game_dir = a.game_dir or settings.get().get("game_dir") or (found.parent if found else None)
    setup.start(game_dir)
    threads = [threading.Thread(target=client.run, args=(target, state, stop, types), daemon=True)]
    log_path = None
    if not a.no_log:
        log_path = pathlib.Path(a.log_dir) / "telemetry.log"
        threads.append(threading.Thread(target=logger.run, args=(state, logger.ChangeLogger(log_path, labels), stop), daemon=True))
    if not a.no_gamelog:                        # an explicit --game-log wins; otherwise the reader follows the game folder
        threads.append(threading.Thread(target=gamelog.run, daemon=True, args=(a.game_log, state, stop, None if a.no_log else a.log_dir),
                                        kwargs={"game_dir": lambda: setup.game_dir}))
    for t in threads:
        t.start()
    print("Dashboard: http://127.0.0.1:%d  (telemetry: %s%s)" % (a.port, target, ", MOCK" if a.mock else ""))
    if lan:
        print("LAN access ON (no login; private networks only): " + (", ".join(lan_urls(a.port)) or "no private address found"))
    print("Log file: %s" % (log_path or "off (--no-log)"))
    return srv, stop, {"state": state, "target": target, "log_path": log_path, "settings": settings, "setup": setup,
                       "lan": lan, "threads": threads}


def finish(stop, info, wait=1.5):
    """Stop the data threads and give them a moment to write their last lines (the log's "session end")."""
    stop.set()
    info["state"].set_status(False, "stopped")      # wakes the threads that wait for the next frame
    end = time.monotonic() + wait
    for t in info.get("threads", ()):
        t.join(max(0, end - time.monotonic()))

"""Shared startup: used by `python -m cockpit` (browser) and `python -m cockpit.app` (native window)."""
import argparse
import pathlib
import socket
import sys
import threading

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


def start(a):
    """Start the data threads and build (not run) the HTTP server. Returns (srv, stop_event, info)."""
    target = a.target
    if a.mock:
        target = "127.0.0.1:2943"
        mock.serve(target)
    state, stop = State(), threading.Event()
    types, labels = {}, {}                      # shared, filled in place by the setup step (and refreshed after a patch)
    settings = Settings(a.settings_dir)
    game_log = pathlib.Path(a.game_log) if a.game_log else None
    found = gamelog.find_game_log(a.game_log)
    game_dir = a.game_dir or settings.get().get("game_dir") or (found.parent if found else None)
    if not a.game_log and game_dir and (pathlib.Path(game_dir) / "Game.log").exists():
        game_log = pathlib.Path(game_dir) / "Game.log"
    setup = schema.Setup(state, pathlib.Path(a.settings_dir) if a.settings_dir else default_dir(), labels, types,
                         static_labels=pathlib.Path(__file__).parent / "static" / "labels.json")
    setup.start(game_dir)
    threading.Thread(target=client.run, args=(target, state, stop, types), daemon=True).start()
    log_path = None
    if not a.no_log:
        log_path = pathlib.Path(a.log_dir) / "telemetry.log"
        threading.Thread(target=logger.run, args=(state, logger.ChangeLogger(log_path, labels), stop), daemon=True).start()
    if not a.no_gamelog:
        threading.Thread(target=gamelog.run, args=(game_log, state, stop, None if a.no_log else a.log_dir),
                         daemon=True).start()
    lan = bool(a.lan or settings.get().get("lan"))
    srv = make_server("0.0.0.0" if lan else "127.0.0.1", a.port, state, settings, setup)
    print("Dashboard: http://127.0.0.1:%d  (telemetry: %s%s)" % (a.port, target, ", MOCK" if a.mock else ""))
    if lan:
        print("LAN access ON (no login; private networks only): " + (", ".join(lan_urls(a.port)) or "no private address found"))
    print("Log file: %s" % (log_path or "off (--no-log)"))
    return srv, stop, {"state": state, "target": target, "log_path": log_path, "settings": settings, "setup": setup, "lan": lan}

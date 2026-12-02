"""Shared startup: used by `python -m cockpit` (browser) and `python -m cockpit.app` (native window)."""
import argparse
import json
import pathlib
import threading

from . import client, gamelog, logger, mock
from .settings import Settings
from .state import State
from .web import make_server


def make_parser(prog="mobicockpit"):
    ap = argparse.ArgumentParser(prog=prog, description="Read-only Star Citizen telemetry dashboard")
    ap.add_argument("--target", default="127.0.0.1:2942", help="game telemetry address")
    ap.add_argument("--mock", action="store_true", help="run a fake telemetry server (no game needed)")
    ap.add_argument("--port", type=int, default=8750)
    ap.add_argument("--lan", action="store_true",
                    help="serve on all interfaces so phones/tablets can connect (no auth!)")
    root = pathlib.Path(__file__).resolve().parents[1]
    ap.add_argument("--log-dir", default=str(root / "logs"), help="where telemetry.log is written")
    ap.add_argument("--no-log", action="store_true", help="do not write the telemetry log file")
    ap.add_argument("--game-log", help="path to Game.log (default: look in common install folders)")
    ap.add_argument("--settings-dir", help="folder for settings.json and window.json (default %%APPDATA%%/mobiCockpit)")
    ap.add_argument("--no-gamelog", action="store_true", help="do not read Game.log (no missions)")
    return ap


def start(a):
    """Start the data threads and build (not run) the HTTP server. Returns (srv, stop_event, info)."""
    target = a.target
    if a.mock:
        target = "127.0.0.1:2943"
        mock.serve(target)
    state, stop = State(), threading.Event()
    types, labels = {}, {}
    try:
        labels = json.loads((pathlib.Path(__file__).parent / "static" / "labels.json").read_text(encoding="utf-8"))
        types = {p: v["type"] for p, v in labels.items()}
    except (OSError, ValueError):
        print("note: no labels.json (run tools/extract_schema.py); decoding without schema types")
    threading.Thread(target=client.run, args=(target, state, stop, types), daemon=True).start()
    log_path = None
    if not a.no_log:
        log_path = pathlib.Path(a.log_dir) / "telemetry.log"
        threading.Thread(target=logger.run, args=(state, logger.ChangeLogger(log_path, labels), stop), daemon=True).start()
    if not a.no_gamelog:
        threading.Thread(target=gamelog.run, args=(a.game_log, state, stop, None if a.no_log else a.log_dir),
                         daemon=True).start()
    host = "0.0.0.0" if a.lan else "127.0.0.1"
    srv = make_server(host, a.port, state, Settings(a.settings_dir))
    print("Dashboard: http://%s:%d  (telemetry: %s%s)" % (
        "<this-pc-ip>" if a.lan else "127.0.0.1", a.port, target, ", MOCK" if a.mock else ""))
    print("Log file: %s" % (log_path or "off (--no-log)"))
    return srv, stop, {"state": state, "target": target, "log_path": log_path}

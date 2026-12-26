"""`mobiCockpit.exe --check --report FILE`: does this copy of the app work at all? (audit finding 6-01)

tools/release.ps1 runs it on the exe inside the finished update package; a failure stops the release. It opens no window, reads no
settings and no game file, and uses no network beyond this PC: it loads every module and library, then serves fake data on a free
port and reads the page back. It does not prove that the window draws. The owner's test covers that.
"""
import argparse
import importlib
import json
import pathlib
import pkgutil
import socket
import sys
import tempfile
import threading
import time
import traceback
import urllib.request

import cockpit

LIBRARIES = ("grpc", "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont", "pystray", "velopack", "webview")
WAIT = 20.0                                       # seconds for the fake telemetry to reach the page


def modules():
    """Every module of the app except the browser-only entry point, which starts the app when imported."""
    return sorted(m.name for m in pkgutil.iter_modules(cockpit.__path__) if m.name != "__main__")


def check_modules():
    from . import splash
    splash.Splash.show = lambda self: self        # cockpit.app puts the start picture up as soon as it is imported
    for name in modules():
        importlib.import_module("cockpit." + name)


def check_libraries():
    for name in LIBRARIES:
        importlib.import_module(name)


def check_window_parts():
    """.NET, the WebView2 assemblies and the loader each window needs. app.py only falls back to the browser when they are missing."""
    import ctypes
    import webview.platforms.edgechromium  # noqa: F401  (loads .NET and both WebView2 assemblies)
    import webview.platforms.winforms  # noqa: F401
    from webview.util import interop_dll_path
    ctypes.WinDLL(str(pathlib.Path(interop_dll_path("win-x64")) / "WebView2Loader.dll"))


def check_drawing():
    from . import brand, splash
    assert brand.icon_image(64).size == (64, 64)
    splash.render("Checking")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def check_server():
    from . import __version__, runner
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = pathlib.Path(tmp)
        (tmp / "game").mkdir()
        port = free_port()
        a = runner.make_parser().parse_args(["--mock", "--mock-scene", "flight", "--no-gamelog", "--no-log", "--port", str(port), "--settings-dir", str(tmp / "settings"),
                                             "--log-dir", str(tmp / "logs"), "--game-dir", str(tmp / "game"), "--game-log", str(tmp / "game" / "Game.log")])
        srv, stop, info = runner.start(a, {})
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        def get(path):
            with opener.open("http://127.0.0.1:%d%s" % (port, path), timeout=10) as r:
                return r.read()
        try:
            page = get("/")
            assert b"<title>" in page and b"</html>" in page, "the page is not complete"
            assert len(get("/fonts/Orbitron-Bold.ttf")) > 1000
            assert json.loads(get("/api/app"))["version"] == __version__
            for path in ("/api/settings", "/api/alerts", "/api/makers", "/api/feedback", "/api/action", "/labels.json"):
                json.loads(get(path))
            end = time.monotonic() + WAIT
            while not json.loads(get("/api/state"))["fields"]:
                assert time.monotonic() < end, "no telemetry reached the page in %d s" % WAIT
                time.sleep(0.2)
        finally:
            runner.finish(stop, info)
            srv.shutdown()
            srv.server_close()


CHECKS = (check_modules, check_libraries, check_window_parts, check_drawing, check_server)


def run(checks=CHECKS):
    """{"ok", "version", "modules", "failed": {check: traceback}}"""
    failed = {}
    for check in checks:
        try:
            check()
        except (Exception, SystemExit):
            failed[check.__name__] = traceback.format_exc()[-2000:]
    return {"ok": not failed, "version": cockpit.__version__, "modules": modules(), "failed": failed}


def main(argv):
    ap = argparse.ArgumentParser(prog="mobiCockpit --check")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--report", help="write the result to this file (the packaged app has no console)")
    a = ap.parse_args(argv)
    text = json.dumps(run(), indent=1)
    if a.report:
        pathlib.Path(a.report).write_text(text, encoding="utf-8")
    if sys.stdout:
        print(text, flush=True)
    return 0 if json.loads(text)["ok"] else 1

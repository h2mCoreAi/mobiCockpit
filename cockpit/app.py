r"""Native window host (spike): the same dashboard page in a WebView2 window plus a tray icon.

`python -m cockpit.app`  (browser-only mode stays `python -m cockpit`). Needs requirements-window.txt.
Window position/size are saved to settings (default %APPDATA%\mobiCockpit\window.json).
"""
import json
import os
import pathlib
import threading
import time

T0 = time.perf_counter()

import webview  # noqa: E402
import pystray  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from . import runner  # noqa: E402


def settings_path(d=None):
    base = pathlib.Path(d) if d else pathlib.Path(os.environ.get("APPDATA", pathlib.Path.home())) / "mobiCockpit"
    return base / "window.json"


def load_settings(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(p, d):
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, indent=1), encoding="utf-8")
    except OSError:
        pass


def tray_image():
    im = Image.new("RGBA", (64, 64), (4, 7, 11, 255))
    d = ImageDraw.Draw(im)
    d.rectangle((6, 6, 57, 57), outline=(53, 208, 238, 255), width=4)
    d.rectangle((20, 20, 43, 43), fill=(53, 208, 238, 255))
    return im


def main():
    ap = runner.make_parser("mobicockpit-window")
    ap.add_argument("--report", help="with --selftest: also write the timings to this file")
    ap.add_argument("--selftest", type=float, metavar="SECS", help="open, report timings, quit after SECS")
    a = ap.parse_args()

    srv, stop, info = runner.start(a)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    t_server = time.perf_counter() - T0

    sp = settings_path(a.settings_dir)
    st = load_settings(sp)
    url = "http://127.0.0.1:%d/" % a.port
    win = webview.create_window("mobiCockpit", url, width=st.get("w", 1300), height=st.get("h", 850),
                                x=st.get("x"), y=st.get("y"), on_top=bool(st.get("top")), background_color="#04070b")
    state = {"quitting": False, "t_loaded": None, "hidden": False}     # hidden is runtime only, never saved

    def remember(**kw):
        st.update(kw)
        save_settings(sp, st)

    win.events.moved += lambda x, y: remember(x=x, y=y)
    win.events.resized += lambda w, h: remember(w=w, h=h)

    def loaded():
        if state["t_loaded"] is None:
            state["t_loaded"] = time.perf_counter() - T0

    win.events.loaded += loaded

    def closing():                       # the close button hides to the tray; Quit in the tray really quits
        if state["quitting"]:
            return True
        win.hide()
        state["hidden"] = True               # keep the tray toggle in step with the close button
        return False

    win.events.closing += closing

    def toggle(icon=None, item=None):
        if state["hidden"]:
            win.show()
        else:
            win.hide()
        state["hidden"] = not state["hidden"]

    def on_top(icon, item):
        st["top"] = not st.get("top")
        win.on_top = bool(st["top"])
        remember(top=st["top"])

    def quit_all(icon=None, item=None):
        state["quitting"] = True
        try:
            tray.stop()
        except Exception:
            pass
        win.destroy()

    tray = pystray.Icon("mobiCockpit", tray_image(), "mobiCockpit", pystray.Menu(
        pystray.MenuItem("Show / hide", toggle, default=True),
        pystray.MenuItem("Always on top", on_top, checked=lambda item: bool(st.get("top"))),
        pystray.MenuItem("Overlay edit / play mode (later)", None, enabled=False),   # placeholder, built in M8
        pystray.MenuItem("Quit", quit_all)))
    tray.run_detached()

    def selftest():
        while state["t_loaded"] is None and time.perf_counter() - T0 < 60:
            time.sleep(0.1)
        time.sleep(1)
        win.move(120, 90); win.resize(1100, 700)        # exercise position saving
        closing()                                        # close button -> hidden to tray
        hid = state["hidden"]
        toggle()                                         # first tray click must bring it back
        shown = not state["hidden"]
        time.sleep(max(a.selftest - 1, 1))
        rep = json.dumps({"server_ready_s": round(t_server, 2), "page_loaded_s": state["t_loaded"] and round(state["t_loaded"], 2),
                          "close_hides": hid, "toggle_shows_after_close": shown, "settings": str(sp)})
        print(rep)
        if a.report:
            pathlib.Path(a.report).write_text(rep, encoding="utf-8")
        quit_all()

    webview.start(selftest if a.selftest else None)
    stop.set()
    srv.shutdown()


main()

r"""Native window host: the same dashboard page in a WebView2 window plus a tray icon.

`python -m cockpit.app` (or the packaged mobiCockpit.exe). Needs requirements-window.txt.
The page is always served over HTTP too, so any browser (including a tablet, see "Tablet access" in the
tray menu) can open it. If WebView2 is missing or the window cannot start, the app opens your default
browser instead and keeps running in the tray. Browser-only mode without any of this: `python -m cockpit`.
Window position/size are saved to %APPDATA%\mobiCockpit\window.json.
"""
import json
import os
import pathlib
import sys
import threading
import time
import webbrowser

T0 = time.perf_counter()

import pystray  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from .splash import Splash  # noqa: E402

_splash = Splash().show()      # first thing on screen; the imports below are the slow part of starting

try:                                    # a missing/broken pywebview must not stop the dashboard
    import webview  # noqa: E402
except Exception as _e:                 # pragma: no cover
    webview, _WEBVIEW_ERR = None, str(_e)
else:
    _WEBVIEW_ERR = ""

from . import __version__, runner  # noqa: E402
from .web import make_server  # noqa: E402

_WV2 = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
BS = chr(92)


def webview2_installed():
    """True when the Edge WebView2 runtime is registered (it ships with Windows 11 and current Windows 10)."""
    if sys.platform != "win32":
        return False
    import winreg
    for hive, path in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients" + BS + _WV2),
                       (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\EdgeUpdate\Clients" + BS + _WV2),
                       (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\EdgeUpdate\Clients" + BS + _WV2)):
        try:
            with winreg.OpenKey(hive, path) as k:
                pv = winreg.QueryValueEx(k, "pv")[0]
                if pv and pv != "0.0.0.0":
                    return True
        except OSError:
            continue
    return False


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


def desktop_bounds():
    """(left, top, right, bottom) of all monitors together in physical pixels, or None when it cannot be asked."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        u = ctypes.windll.user32
        u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        old = u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))      # per-monitor: real pixels, the widest answer
        try:
            x, y, w, h = (u.GetSystemMetrics(i) for i in (76, 77, 78, 79))   # SM_*VIRTUALSCREEN
        finally:
            if old:
                u.SetThreadDpiAwarenessContext(ctypes.c_void_p(old))
        return (x, y, x + w, y + h) if w > 0 and h > 0 else None
    except Exception:
        return None


def tray_image():
    im = Image.new("RGBA", (64, 64), (4, 7, 11, 255))
    d = ImageDraw.Draw(im)
    d.rectangle((6, 6, 57, 57), outline=(53, 208, 238, 255), width=4)
    d.rectangle((20, 20, 43, 43), fill=(53, 208, 238, 255))
    return im


def main():
    ap = runner.make_parser("mobicockpit-window")
    ap.add_argument("--browser", action="store_true", help="do not open the app window; use the default browser")
    ap.add_argument("--no-open", action="store_true", help="with browser mode: do not launch the browser (tests)")
    ap.add_argument("--report", help="with --selftest: also write the timings to this file")
    ap.add_argument("--selftest", type=float, metavar="SECS", help="open, report timings, quit after SECS")
    a = ap.parse_args()

    url = "http://127.0.0.1:%d/" % a.port
    _splash.status("Starting mobiCockpit...")

    def bail(text, extra):
        """Leave before anything was started: tell the user (or the self-test report) why."""
        _splash.close()
        if a.selftest:
            print(json.dumps(extra))
            if a.report:
                pathlib.Path(a.report).write_text(json.dumps(extra), encoding="utf-8")
        elif text and sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, "mobiCockpit", 0x40)

    # ---- already running? Starting the app twice (it hides to the tray) must show the first one, not a twin.
    if runner.running_instance(a.port):
        shown = runner.ask_to_show(a.port)
        if not shown and not a.no_open and not a.selftest:
            webbrowser.open(url)                 # an older build or browser mode: its page is the next best thing
        return bail("", {"already_running": True, "asked_to_show": shown})

    hooks = {}
    try:
        srv, stop, info = runner.start(a, hooks)
    except OSError as e:
        return bail("mobiCockpit cannot use port %d: another program is using it.\n\n%s\n\nClose that program, or start "
                    "mobiCockpit with --port and another number." % (a.port, e), {"port_error": str(e)})
    _splash.status("Opening the window...")
    settings, rstate, rsetup = info["settings"], info["state"], info["setup"]
    holder, lan = {"srv": srv}, {"on": info["lan"]}
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    t_server = time.perf_counter() - T0

    # ---- window or browser?
    reason = ""
    if a.browser:
        reason = "browser mode requested"
    elif webview is None:
        reason = "pywebview unavailable: " + _WEBVIEW_ERR
    elif not webview2_installed() or os.environ.get("MOBICOCKPIT_TEST_NO_WEBVIEW2"):      # env var: test hook
        reason = "WebView2 runtime not installed"
    use_window = not reason

    sp = settings_path(a.settings_dir)
    st = runner.clean_window(load_settings(sp), desktop_bounds())      # never off-screen, minimised or tiny
    state = {"quitting": False, "t_loaded": None, "hidden": False}     # hidden is runtime only, never saved
    quit_evt = threading.Event()
    win = None
    saver = {"t": None}

    def remember(**kw):
        """Dragging or resizing fires many events: keep the newest values, write the file once things settle."""
        st.update(kw)
        if saver["t"] is not None:
            saver["t"].cancel()
        saver["t"] = t = threading.Timer(0.5, save_settings, (sp, dict(st)))
        t.daemon = True
        t.start()

    # ---- tablet / LAN access (opt-in, no login, private-network clients only)
    def bind_host(on):
        if a.selftest:                    # test hook: a different loopback address proves the socket was swapped
            return "127.0.0.2" if on else "127.0.0.1"
        return "0.0.0.0" if on else "127.0.0.1"

    def rebind(on):
        old = holder["srv"]
        old.shutdown()
        old.server_close()
        new = make_server(bind_host(on), a.port, rstate, settings, rsetup, hooks)
        holder["srv"] = new
        threading.Thread(target=new.serve_forever, daemon=True).start()

    def toggle_lan(icon=None, item=None):
        new = not lan["on"]
        try:
            rebind(new)
        except OSError as e:
            try:
                rebind(lan["on"])
            except OSError:
                pass
            if icon:
                icon.notify("Could not change tablet access: %s" % e, "mobiCockpit")
            return
        lan["on"] = new
        try:
            settings.update({"lan": new}, trusted=True)
        except (OSError, ValueError):                      # it is on for this run even if it could not be saved
            pass
        if icon:
            icon.update_menu()

    def lan_text(item):
        urls = runner.lan_urls(a.port)
        return "Tablet address: " + (", ".join(urls) if urls else "no private network address found")

    def open_browser(icon=None, item=None):
        webbrowser.open(url)

    def quit_all(icon=None, item=None):
        state["quitting"] = True
        try:
            tray.stop()
        except Exception:
            pass
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass
        quit_evt.set()

    def toggle(icon=None, item=None):
        if win is None:
            return open_browser()
        if state["hidden"]:
            win.show()
        else:
            win.hide()
        state["hidden"] = not state["hidden"]

    def show(icon=None, item=None):
        """Bring the dashboard forward: the tray is not involved (a second launch of the app asks for this)."""
        if win is None:
            return open_browser()
        try:
            win.show()
            win.restore()
        except Exception:
            pass
        state["hidden"] = False

    hooks["show"] = show

    def on_top(icon, item):
        st["top"] = not st.get("top")
        if win is not None:
            win.on_top = bool(st["top"])
        remember(top=st["top"])

    items = []
    if use_window:
        items += [pystray.MenuItem("Show / hide", toggle, default=True),
                  pystray.MenuItem("Always on top", on_top, checked=lambda item: bool(st.get("top")))]
    items += [pystray.MenuItem("Open in browser", open_browser, default=not use_window),
              pystray.MenuItem("Tablet access (LAN, no login)", toggle_lan, checked=lambda item: lan["on"]),
              pystray.MenuItem(lan_text, None, enabled=False, visible=lambda item: lan["on"])]
    if use_window:
        items += [pystray.MenuItem("Overlay edit / play mode (later)", None, enabled=False)]   # placeholder, built in M8
    items += [pystray.MenuItem("Quit", quit_all)]
    tray = pystray.Icon("mobiCockpit", tray_image(), "mobiCockpit " + __version__,pystray.Menu(*items))
    tray.run_detached()

    def report(extra=None):
        rep = {"mode": "window" if use_window else "browser", "fallback_reason": reason or None,
               "server_ready_s": round(t_server, 2),
               "page_loaded_s": state["t_loaded"] and round(state["t_loaded"], 2), "settings": str(sp)}
        rep.update(extra or {})
        print(json.dumps(rep))
        if a.report:
            pathlib.Path(a.report).write_text(json.dumps(rep), encoding="utf-8")

    def reachable(host):
        import urllib.request
        try:
            return urllib.request.urlopen("http://%s:%d/api/state" % (host, a.port), timeout=2).status == 200
        except OSError:
            return False

    def lan_selftest():
        out = {}
        toggle_lan()                                       # on: bound to the test address, no longer to 127.0.0.1
        out["lan_on_reachable"] = reachable("127.0.0.2") and not reachable("127.0.0.1")
        out["lan_saved"] = bool(settings.get().get("lan"))
        toggle_lan()                                       # off again
        out["lan_off_reachable"] = reachable("127.0.0.1") and not reachable("127.0.0.2")
        out["lan_off_saved"] = not settings.get().get("lan")
        return out

    # ---- run
    if use_window:
        try:
            win = webview.create_window("mobiCockpit " + __version__, url, width=st["w"], height=st["h"],
                                        x=st.get("x"), y=st.get("y"), on_top=st["top"], background_color="#04070b")

            def moved(x, y):                 # a minimised window reports -32000: never remember that
                if x > -30000 and y > -30000:
                    remember(x=x, y=y)

            def resized(w, h):
                if w >= 400 and h >= 300:
                    remember(w=w, h=h)

            win.events.moved += moved
            win.events.resized += resized

            def loaded():
                _splash.close()
                if state["t_loaded"] is None:
                    state["t_loaded"] = time.perf_counter() - T0

            win.events.loaded += loaded

            def closing():                   # the close button hides to the tray; Quit in the tray really quits
                if state["quitting"]:
                    return True
                win.hide()
                state["hidden"] = True       # keep the tray toggle in step with the close button
                return False

            win.events.closing += closing

            def selftest():
                while state["t_loaded"] is None and time.perf_counter() - T0 < 60:
                    time.sleep(0.1)
                time.sleep(1)
                win.move(120, 90)
                win.resize(1100, 700)        # exercise position saving
                closing()                    # close button -> hidden to tray
                hid = state["hidden"]
                toggle()                     # first tray click must bring it back
                shown = not state["hidden"]
                extra = {"close_hides": hid, "toggle_shows_after_close": shown}
                extra.update(lan_selftest())
                time.sleep(max(a.selftest - 1, 1))
                report(extra)
                quit_all()

            webview.start(selftest if a.selftest else None, gui="edgechromium")   # never the old IE engine
            if not state["quitting"]:
                raise RuntimeError("the window closed without Quit")
        except Exception as e:
            if state["quitting"]:
                pass
            else:                            # no usable window: carry on in the browser
                reason = "window failed: %s" % e
                use_window, win = False, None

    _splash.close()
    if not use_window and not state["quitting"]:
        if not a.no_open:
            webbrowser.open(url)
        try:
            tray.notify("Dashboard opened in your browser (%s). Use this icon to quit." % reason, "mobiCockpit")
        except Exception:
            pass
        if a.selftest:
            def selftest_browser():
                time.sleep(a.selftest)
                report(lan_selftest())
                quit_all()
            threading.Thread(target=selftest_browser, daemon=True).start()
        quit_evt.wait()

    if saver["t"] is not None:               # a move in the last half second: write it now
        saver["t"].cancel()
        save_settings(sp, st)
    runner.finish(stop, info)
    holder["srv"].shutdown()


main()

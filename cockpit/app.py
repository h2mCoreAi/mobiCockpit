r"""Native window host: the same dashboard page in a WebView2 window plus a tray icon.

`python -m cockpit.app` (or the packaged mobiCockpit.exe). Needs requirements-window.txt.
The page is always served over HTTP too, so any browser (including a tablet, see "Tablet access" in the
tray menu) can open it. If WebView2 is missing or the window cannot start, the app opens your default
browser instead and keeps running in the tray. Browser-only mode without any of this: `python -m cockpit`.
Window position/size are saved to %APPDATA%\mobiCockpit\window.json.
"""
import json
import logging
import os
import pathlib
import sys
import threading
import time
import webbrowser

T0 = time.perf_counter()

import pystray  # noqa: E402

from .splash import Splash  # noqa: E402

_splash = Splash().show()      # first thing on screen; the imports below are the slow part of starting

try:                                    # a missing/broken pywebview must not stop the dashboard
    import webview  # noqa: E402
except Exception as _e:                 # pragma: no cover
    webview, _WEBVIEW_ERR = None, _e
else:
    _WEBVIEW_ERR = None

from . import BRAND, __version__, alerts, applog, brand, chirp, elevated, gamefiles, hud, hudwin, joy, launcher, runner, textapply, updater, winfx  # noqa: E402
from .settings import WindowSettings  # noqa: E402
from .web import make_server  # noqa: E402

log = logging.getLogger("cockpit.app")        # by name: started from source this module is called __main__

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


def desktop_bounds():
    """(left, top, right, bottom) of all monitors together in physical pixels, or None when it cannot be asked."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        u = ctypes.WinDLL("user32")                      # private handle: argtypes on the shared windll.user32 break pywebview (Gotchas)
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
    return brand.icon_image(64)


def main():
    ap = runner.make_parser("mobicockpit-window")
    ap.add_argument("--browser", action="store_true", help="do not open the app window; use the default browser")
    ap.add_argument("--no-open", action="store_true", help="with browser mode: do not launch the browser (tests)")
    ap.add_argument("--report", help="with --selftest: also write the timings to this file")
    ap.add_argument("--selftest", type=float, metavar="SECS", help="open, report timings, quit after SECS")
    ap.add_argument("--after-restart", action="store_true", help="used by the elevated restart: wait for the old copy to exit first")
    a = ap.parse_args()
    applog.catch_unhandled()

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
            ctypes.windll.user32.MessageBoxW(None, text, BRAND, 0x40)

    if a.after_restart:                      # started by "Restart as administrator": the old copy is closing
        _splash.status("Restarting...")
        runner.wait_until_port_free(a.port)
    hooks = {}
    try:
        srv, stop, info = runner.start(a, hooks)
    except OSError as e:
        # The port is taken. Probe only now (Windows needs 0.6 s to refuse a connection to a free port, which would slow every
        # launch): a copy of this app means "show it, do not start a twin"; anything else is somebody else's port.
        if runner.running_instance(a.port):
            shown = runner.ask_to_show(a.port)
            if not shown and not a.no_open and not a.selftest:
                webbrowser.open(url)             # an older build or browser mode: its page is the next best thing
            return bail("", {"already_running": True, "asked_to_show": shown})
        log.exception("the app could not start: its port is not free")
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
        reason = "pywebview unavailable: %s" % _WEBVIEW_ERR
        log.error("the window library could not be loaded", exc_info=(type(_WEBVIEW_ERR), _WEBVIEW_ERR, _WEBVIEW_ERR.__traceback__))
    elif not webview2_installed() or os.environ.get("MOBICOCKPIT_TEST_NO_WEBVIEW2"):      # env var: test hook
        reason = "WebView2 runtime not installed"
        log.warning("no window: the WebView2 runtime is not installed")
    use_window = not reason

    sp = settings_path(a.settings_dir)
    bounds = desktop_bounds()

    def clean(raw):
        out = runner.clean_window(raw, bounds)                         # never off-screen, minimised or tiny
        out.update(runner.clean_popouts(raw, bounds))                  # same rules for each pop-out window
        out["mfd"] = runner.clean_mfd(raw)                             # which panels each MFD window (mfd1..mfd4) shows
        out["hud"] = hud.clean_config(raw.get("hud"))                  # the HUD (hud.py): layers, drawer, position
        out["textpack"] = textapply.clean_store(raw.get("textpack"))        # our own text pack (rule 13a): off unless the player turns it on
        out["update"] = updater.clean_store(raw.get("update"))             # in-app updater (rule 14): the auto-check tick and a skipped version
        return out

    def new_pop(tab):
        return runner.clean_window({}, None, *runner.pop_size(tab))

    def seed(before, now):                                             # a pop-out first moved while window.json could not be read: only what changed counts
        for tab in set(now["pop"]) - set(before["pop"]):
            before["pop"][tab] = new_pop(tab)

    windows = WindowSettings(sp, clean, parts=("textpack", "update"), seed=seed)
    st = windows.data                                                  # read it anywhere; change it only through `remember`, which holds the lock
    remember = windows.change
    state = {"quitting": False, "t_loaded": None, "hidden": False}     # hidden is runtime only, never saved
    quit_evt = threading.Event()
    win = None

    # ---- tablet / LAN access (opt-in, paired devices on a private network only)
    def bind_host(on):
        if a.selftest:                    # test hook: a different loopback address proves the socket was swapped
            return "127.0.0.2" if on else "127.0.0.1"
        return "0.0.0.0" if on else "127.0.0.1"

    def rebind(on):
        old = holder["srv"]
        old.shutdown()
        old.server_close()
        rstate.nudge()                                             # a tablet's open stream ends now, not at the next change
        new = make_server(bind_host(on), a.port, rstate, settings, rsetup, hooks)
        holder["srv"] = new
        threading.Thread(target=new.serve_forever, daemon=True).start()

    no_lan = elevated.is_admin() and not a.selftest                # running as administrator: nothing on the network may reach this copy

    def toggle_lan(icon=None, item=None):
        if no_lan:
            return
        new = not lan["on"]
        try:
            rebind(new)
        except OSError as e:
            log.exception("tablet access could not be changed")
            try:
                rebind(lan["on"])
            except OSError:
                log.exception("the page could not be served again after that")
            if icon:
                icon.notify("Could not change tablet access: %s" % e, BRAND)
            return
        lan["on"] = new
        try:
            settings.update({"lan": new}, trusted=True)
        except (OSError, ValueError):                      # it is on for this run even if it could not be saved
            pass
        if icon:
            icon.update_menu()
        if new and not a.selftest and not hooks["pairing"].listed():
            show_pair()                                    # nothing can connect before it is paired

    def show_pair(icon=None, item=None):
        """Bring up Settings with the pairing code (the page listens for #pair)."""
        if win is None:
            webbrowser.open(url + "#pair")
            return
        show()
        threading.Thread(target=lambda: win.run_js("location.hash = 'pair'"), daemon=True).start()

    def lan_text(item):
        urls = runner.lan_urls(a.port)
        return "Tablet address: " + (", ".join(urls) if urls else "no private network address found")

    def open_browser(icon=None, item=None):
        webbrowser.open(url)

    def windows_ends(args):
        """A native FormClosing or FormClosed event because of a sign-out or shutdown, not because someone closed the window."""
        return str(args.CloseReason) == "WindowsShutDown"

    def save_all():
        windows.close()                          # a move in the last half second: write it now
        runner.finish(stop, info)

    def quit_all(icon=None, item=None):
        """Quit is picked on the tray icon's own thread. Closing windows waits on other threads and handles messages while it
        waits, which could swallow the icon's order to stop: the app then stayed running with a dead icon. So it runs apart."""
        if state["quitting"]:
            return
        state["quitting"] = True
        threading.Thread(target=close_all).start()

    def close_all():
        try:
            tray.stop()
        except Exception:
            pass
        hud_ctl.stop()
        throttle_svc.stop()
        for w in list(pops.values()):
            try:
                w.destroy()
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
            log.exception("the window could not be brought forward")
        state["hidden"] = False

    hooks["show"] = show
    hooks["lan_on"] = lambda: lan["on"]

    # ---- pop-out windows (M8a): one tab per window, each with its own remembered geometry
    pops, pop_lock = {}, threading.Lock()              # tab -> open pywebview window
    pop_label = dict(runner.POP_TABS)
    pop_label.update({i: "MFD" for i in runner.MFD_IDS})
    ghost = {"on": False}                              # pop-outs ignore the mouse (runtime only, never saved)

    def geo(wid):
        """The saved settings of one window: "main" or a pop-out tab."""
        if wid == "main":
            return st
        return st["pop"].get(wid) or dict(new_pop(wid), top=st["pop_top"])

    def fx(w, wid):
        """Title bar in the dashboard's colours, the saved opacity, and click-through for ghosted pop-outs."""
        h = winfx.hwnd_of(w)
        if not h:
            return False
        winfx.style_titlebar(h)
        op = geo(wid).get("opacity", 1.0)
        winfx.set_click_through(h, ghost["on"] and wid != "main", op)       # off also clears a leftover click-through
        return True

    def pop_url(tab):
        if tab in runner.MFD_IDS:                  # an MFD window: the instance id and its panels (names from a fixed list)
            return url + "?tab=mfd&inst=%s&panel=%s&bare=1&pop=1" % (tab, ",".join(runner.clean_panels(st["mfd"].get(tab))))
        return url + "?tab=%s&bare=1&pop=1" % tab

    def pop_title(tab):
        if tab in runner.MFD_IDS:
            return BRAND + " - MFD: " + ", ".join(runner.MFD_LABELS[p] for p in runner.clean_panels(st["mfd"].get(tab)))
        return BRAND + " - " + pop_label[tab]

    def remember_pop(tab, **kw):
        def put(d):
            g = dict(d["pop"].get(tab) or new_pop(tab), **kw)
            d["pop"] = dict(d["pop"], **{tab: g})
        remember(put)

    def remember_mfd(inst, panels):
        remember(lambda d: d.update(mfd=dict(d["mfd"], **{inst: runner.clean_panels(panels)})))

    def pop_changed():
        """The set of open pop-outs changed: remember it (they reopen next start) and refresh the tray ticks."""
        if state["quitting"]:
            return                                 # Quit closes them all: keep the list as it was
        remember(pop_open=[t for t in [t for t, _ in runner.POP_TABS] + list(runner.MFD_IDS) if t in pops])
        try:
            tray.update_menu()
        except Exception:
            pass

    def mfd_slot(panels):
        """Which MFD window id a request for `panels` means: a window already showing exactly those panels, else the first free id, else None (all four are open)."""
        want = runner.clean_panels(panels)
        for i in runner.MFD_IDS:
            if i in pops and runner.clean_panels(st["mfd"].get(i)) == want:
                return i
        return next((i for i in runner.MFD_IDS if i not in pops), None)

    def pop_open(tab, panels=None):
        """Open (or bring forward) the pop-out for one tab. Returns True when a window is showing it.
        tab "mfd" (from the page) opens an MFD window for `panels` in the first free slot (at most four); an id mfd1..mfd4 reopens that slot."""
        with pop_lock:                             # from choosing the slot until its window is listed: two requests at once must not take the same one
            if tab == "mfd":
                tab = mfd_slot(panels)
                if tab is None:
                    return False                   # four MFD windows are open: the cap
                if tab not in pops:
                    remember_mfd(tab, panels)
            if tab not in pop_label or state["quitting"]:
                return False
            if not use_window:                     # browser mode: a tab of its own is the nearest thing
                webbrowser.open(pop_url(tab))
                return True
            w = pops.get(tab)
            if w is not None:
                try:
                    w.show()
                    w.restore()
                except Exception:
                    log.exception("a pop-out window could not be brought forward")
                return True
            g = geo(tab)
            w = webview.create_window(pop_title(tab), pop_url(tab), width=g["w"], height=g["h"],
                                      x=g.get("x"), y=g.get("y"), on_top=bool(g.get("top")), background_color="#04070b",
                                      min_size=runner.pop_size(tab)[1])
            pops[tab] = w

        live = {"v": True, "max": False}             # a closing or maximised window reports sizes not worth keeping
        w._mc_live = live

        def keep():
            return live["v"] and not live["max"] and not state["quitting"]

        def moved(x, y):
            if keep() and runner.on_screen_xy(x, y):
                remember_pop(tab, x=x, y=y)

        def resized(ww, hh):
            if keep() and ww >= runner.pop_size(tab)[1][0] and hh >= runner.pop_size(tab)[1][1]:
                remember_pop(tab, w=ww, h=hh)

        def closing():
            live["v"] = False

        def closed():                              # its close button really closes it (unlike the main window)
            live["v"] = False
            if live.get("ending"):                 # Windows is shutting down: it stays in the list and comes back at the next start
                return
            with pop_lock:
                if pops.get(tab) is w:
                    del pops[tab]
            pop_changed()

        def native_closing(sender, args):
            live["ending"] = windows_ends(args)

        def watch_shutdown():
            if w.native is not None and "ending" not in live:
                live["ending"] = False
                w.native.FormClosing += native_closing

        w.events.moved += moved
        w.events.resized += resized
        w.events.closing += closing
        w.events.closed += closed
        w.events.shown += watch_shutdown
        w.events.loaded += watch_shutdown
        w.events.shown += lambda: fx(w, tab)
        w.events.loaded += lambda: fx(w, tab)
        w.events.maximized += lambda: live.update(max=True)
        w.events.restored += lambda: live.update(max=False)
        w.events.minimized += lambda: live.update(max=True)       # the restore event clears it again
        pop_changed()
        return True

    def pop_close(tab):
        with pop_lock:
            w = pops.pop(tab, None)
        if w is not None:
            getattr(w, "_mc_live", {})["v"] = False   # its last move/resize events while closing are not kept
            try:
                w.destroy()
            except Exception:
                pass
            pop_changed()

    def mfd_open_ids():
        return [i for i in runner.MFD_IDS if i in pops]

    def mfd_tile(layout="auto"):
        """Arrange the open MFD windows on the monitor of the first one (winfx.tile, our own windows only). Returns how many were placed."""
        ids = mfd_open_ids()
        hs = [h for h in (winfx.hwnd_of(pops[i]) for i in ids) if h]
        return winfx.tile(hs, lambda area, n: runner.tile_rects(area, n, layout)) if hs else 0

    def mfd_close_all():
        for i in mfd_open_ids():
            pop_close(i)

    def mfd_set(inst, panels):
        """Change which panels an open MFD window shows (the page then reloads itself with the new list). False when that window is not open."""
        if inst not in runner.MFD_IDS or inst not in pops:
            return False
        remember_mfd(inst, panels)
        try:
            pops[inst].set_title(pop_title(inst))
        except Exception:
            log.exception("the title of an MFD window could not be changed")
        return True

    hooks["popout"] = pop_open
    hooks["mfd_tile"] = mfd_tile
    hooks["mfd_set"] = mfd_set

    def window_hook(wid, want):
        """GET/POST /api/window: read or change one window's opacity and always-on-top. None = no such window."""
        w = win if wid == "main" else pops.get(wid)
        if w is None:
            return None
        if want:
            def keep(**kw):
                remember(**kw) if wid == "main" else remember_pop(wid, **kw)
            if "opacity" in want:
                keep(opacity=winfx.clamp_opacity(want["opacity"], geo(wid).get("opacity", 1.0)))
            if "top" in want:
                keep(top=bool(want["top"]))
                try:
                    w.on_top = bool(want["top"])
                except Exception:
                    log.exception("always on top could not be changed")
            fx(w, wid)
        g = geo(wid)
        return {"opacity": g.get("opacity", 1.0), "top": bool(g.get("top")), "min": winfx.OPACITY_MIN,
                "click_through": bool(ghost["on"] and wid != "main")}

    hooks["window"] = window_hook

    # ---- HUD: drawn by hudwin.Hud on its own thread; this is its configuration and the page's handle on it
    def hud_set(patch):
        remember(lambda d: d.update(hud=hud.merge_config(d["hud"], patch)))

    throttle_svc = joy.Service(lambda: st["hud"]["throttle"], rstate.set_throttle, sound=chirp.play)     # idle while the feature is off (the default)
    throttle_svc.start()
    spots = hudwin.Spots(settings)
    hud_ctl = hudwin.Hud(rstate.snapshot, lambda: st["hud"], hud_set, lambda: rsetup.labels, lambda: throttle_svc.engine,
                         get_alerts=lambda: alerts.ENGINE.evaluate(rstate.snapshot(), settings.get(), rsetup.labels),
                         get_spot=spots.get, set_spot=spots.set, reset_spots=spots.reset,
                         ring=lambda kind: chirp.play(kind) if settings.get().get("sound", True) else None)

    def restart_elevated(icon=None, item=None):
        """Start this app again as administrator (a UAC prompt), then close this copy. Needed only when the game itself runs as
        administrator: Windows then keeps a normal program from seeing hotkeys and key state while the game has focus.
        That copy has no tablet access, Launch Game or update installation (elevated.py)."""
        if hudwin.is_admin() or sys.platform != "win32":
            return False
        import ctypes
        prog, params = runner.relaunch_command(sys.argv[1:])
        shell = ctypes.WinDLL("shell32")
        shell.ShellExecuteW.restype = ctypes.c_void_p
        shell.ShellExecuteW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int]
        r = shell.ShellExecuteW(None, "runas", prog, params, os.getcwd(), 1)
        if (r or 0) <= 32:                   # the user said no to the prompt, or it failed: stay as we are
            return False
        threading.Timer(1.0, quit_all).start()
        return True

    hooks["restart_admin"] = restart_elevated

    tp_pack = textapply.TextPack(lambda: rsetup.game_dir, st["textpack"], remember)

    def textpack_hook(want):
        """GET/POST /api/textpack (rule 13a): our own text pack. `action` preview / apply / restore / remove runs on a background thread; `options`,
        `keep` (rebuild after a game update) and `language` are saved settings."""
        if want:
            for k in ("keep", "language"):
                if k in want:
                    st["textpack"][k] = want[k] is True
            if any(k in want for k in ("keep", "language")):
                remember()
            if want.get("action"):
                tp_pack.start(want["action"], want.get("options"))
            elif "options" in want:
                st["textpack"]["options"] = textapply.clean_options(want["options"])
                remember()
        return tp_pack.snapshot()

    hooks["textpack"] = textpack_hook

    if not a.selftest:                                           # the selftest must not touch the game folder
        t1 = threading.Timer(30.0, tp_pack.refresh_if_stale)          # our own pack: rebuilt after a game update when "keep it current" is ticked (never while the game runs)
        t1.daemon = True
        t1.start()

    iroot = updater.installed_root()
    app_up = updater.Updater(st["update"], remember, quit_app=quit_all, log_path=str(pathlib.Path(sp).parent / "updater.log"), restart_args=sys.argv[1:], running=gamefiles.game_running,
                             packages_dir=os.path.join(iroot, "packages") if iroot else None)

    def update_hook(want):
        """GET/POST /api/update (rule 14, loopback only): the updater's status; `action` check / install (the player's click) / skip, `auto` is the option."""
        out = None
        if want:
            if "auto" in want:
                out = app_up.set_auto(want["auto"])
            act = want.get("action")
            if act == "check":
                out = app_up.check()
            elif act == "install":
                out = app_up.install()
            elif act == "skip":
                out = app_up.skip(want.get("version"))
        return out if out is not None else app_up.snapshot()

    hooks["update"] = update_hook

    game_launch = launcher.Launcher(lambda: rsetup.game_dir)

    def launch_hook(want):
        """GET/POST /api/launch (rule 15, loopback only): whether the game is running and the launcher found; `action: launch` starts the RSI Launcher."""
        return game_launch.launch() if want and want.get("action") == "launch" else game_launch.snapshot()

    hooks["launch"] = launch_hook

    def up_auto():
        """Check for a newer version 5 seconds after start, then every hour (on unless the player switched it off). A check only reads the release list.
        The page also asks again when the window comes back into view (see paintUpdate in index.html)."""
        if state["quitting"]:
            return
        if st["update"]["auto"]:
            app_up.check()
        t = threading.Timer(3600.0, up_auto)
        t.daemon = True
        t.start()

    if not a.selftest:                                           # the selftest must not touch the network
        t1 = threading.Timer(5.0, up_auto)
        t1.daemon = True
        t1.start()

    def hud_hook(want):
        """GET/POST /api/hud: read or change the HUD settings; drawer_open opens or closes the contracts drawer."""
        if want:
            if "drawer_open" in want:
                hud_ctl.toggle_drawer(bool(want["drawer_open"]))
            if "overlay_move" in want:                       # an alert's dialog is open (asked again every second), "*" arranging, or closed
                hud_ctl.place_overlay(want["overlay_move"])
            if "overlay_reset" in want:                      # forget the saved place and size
                hud_ctl.reset_overlay(want["overlay_reset"])
            if want.get("restart_admin"):
                return {"restart_admin": restart_elevated(), **dict(st["hud"]), **hud_ctl.info}
            if isinstance(want.get("throttle_save"), int) and not isinstance(want.get("throttle_save"), bool):   # remember where the bar is now
                hud_ctl.save_throttle_spot(want["throttle_save"])
            if want.get("throttle_ask") in ("preview", "scan", "detect"):      # the settings page: keep reading, refresh the list, find the axis
                throttle_svc.engine.ask(want["throttle_ask"])
            if want.get("throttle_test") in ("home", "detent", "lost"):     # the page's Test buttons: play it once, as it would sound
                chirp.play(want["throttle_test"], st["hud"]["throttle"]["chirp_count"] if want["throttle_test"] == "home" else 1)
            if "throttle_goto" in want:                       # jump to saved spot 1 or 2 (null = the other one)
                g = want["throttle_goto"]
                hud_ctl.toggle_throttle_spot(g if g in (1, 2) else None)
            if "hotkey_pause" in want:                       # the page is recording a new combination: let go of the old one
                hud_ctl.hotkey_paused = bool(want["hotkey_pause"])
            hud_set({k: v for k, v in want.items() if k not in ("drawer_open", "hotkey_pause", "restart_admin", "throttle_save", "throttle_goto", "throttle_ask", "throttle_test", "overlay_move", "overlay_reset")})
        out = dict(st["hud"])
        out.update(hud_ctl.info, throttle_status=dict(throttle_svc.engine.detail(), error=throttle_svc.error), titles=hud.LAYER_TITLES, scale_range=hud.SCALE_RANGE, idle_range=hud.IDLE_RANGE,
                   values_floor=hud.VALUES_FLOOR)
        return out

    hooks["hud"] = hud_hook
    hud_ctl.start()

    def hud_item(label, key):
        def act(icon, item):
            remember(lambda d: d.update(hud=hud.merge_config(d["hud"], {key: not d["hud"][key]})))
            try:
                tray.update_menu()
            except Exception:
                pass
        return pystray.MenuItem(label, act, checked=lambda item: bool(st["hud"][key]))

    def pop_item(tab):
        def act(icon, item):
            pop_close(tab) if tab in pops else pop_open(tab)

        def ticked(item):
            return tab in pops
        return pystray.MenuItem(pop_label[tab], act, checked=ticked)

    def pops_on_top(icon, item):
        remember(lambda d: d.update(pop_top=not d["pop_top"]))
        for tab, w in list(pops.items()):
            try:
                w.on_top = st["pop_top"]
            except Exception:
                pass
            remember_pop(tab, top=st["pop_top"])

    def pops_ghost(icon=None, item=None):
        """Click-through: the pop-outs become a see-through overlay the mouse passes through. Undo it here."""
        ghost["on"] = not ghost["on"]
        for tab, w in list(pops.items()):
            fx(w, tab)
        try:
            tray.update_menu()
        except Exception:
            pass

    def on_top(icon, item):
        remember(lambda d: d.update(top=not d.get("top")))
        if win is not None:
            win.on_top = bool(st["top"])

    items = []
    if use_window:
        items += [pystray.MenuItem("Show / hide", toggle, default=True),
                  pystray.MenuItem("Always on top", on_top, checked=lambda item: bool(st.get("top")))]
    items += [pystray.MenuItem("Open in browser", open_browser, default=not use_window),
              pystray.MenuItem("Tablet access (LAN)", toggle_lan, checked=lambda item: lan["on"], enabled=not no_lan),
              pystray.MenuItem("Off while running as administrator", None, enabled=False, visible=no_lan),
              pystray.MenuItem("Pair a tablet...", show_pair, visible=lambda item: lan["on"]),
              pystray.MenuItem(lan_text, None, enabled=False, visible=lambda item: lan["on"])]
    pop_items = [pop_item(t) for t, _ in runner.POP_TABS]
    if use_window:
        pop_items += [pystray.Menu.SEPARATOR,
                      pystray.MenuItem("New MFD window (all panels)", lambda icon, item: pop_open("mfd", list(runner.MFD_PANELS))),
                      pystray.MenuItem("Tile MFD windows on their monitor", lambda icon, item: mfd_tile(), enabled=lambda item: len(mfd_open_ids()) > 1),
                      pystray.MenuItem("Close all MFD windows", lambda icon, item: mfd_close_all(), enabled=lambda item: bool(mfd_open_ids())),
                      pystray.Menu.SEPARATOR,
                      pystray.MenuItem("Pop-outs always on top", pops_on_top, checked=lambda item: st["pop_top"]),
                      pystray.MenuItem("Click-through (mouse passes through)", pops_ghost, checked=lambda item: ghost["on"])]
    items += [pystray.MenuItem("Pop out", pystray.Menu(*pop_items))]
    items += [pystray.MenuItem("HUD", pystray.Menu(
        hud_item("Show HUD", "enabled"), hud_item("Edit position (drag it)", "edit"),
        hud_item("Clock window (left of the HUD)", "clock"), hud_item("24-hour clock (off: 12-hour)", "clock24"),
        hud_item("Location window (right of the HUD)", "place"),
        hud_item("Combat line outside armistice zones", "combat_line"),
        hud_item("Combat line in your ship during a fight", "ship_combat_line"),
        hud_item("Click-through (mouse passes to the game)", "locked"), hud_item("Contracts drawer", "drawer"),
        hud_item("Hide unless Star Citizen is in front", "game_only"),
        hud_item("...but keep showing while the game is running", "game_running"),
        pystray.MenuItem("Restart as administrator (if the hotkey fails in the game)", restart_elevated, visible=lambda item: not hudwin.is_admin())))]
    items += [pystray.MenuItem("Quit", quit_all)]
    class Tray(pystray.Icon):
        """The tray icon with a DPI-aware message thread. pystray starts that thread before the window toolkit sets the
        process DPI mode, so on a scaled display (125 %) its menu popped up far from the cursor: GetCursorPos returned real
        pixels while the menu window was still treated as scaled. One consistent mode for the whole thread fixes it."""
        aware = None

        def _run_detached(self):
            def target():
                self.aware = winfx.per_monitor_aware()
                self._run()
            self.thread = threading.Thread(target=target, daemon=True)      # it can never keep a finished app alive
            self.thread.start()

        def _on_notify(self, wparam, lparam):
            """pystray's handler with one change: the menu is opened at the cursor converted for the menu window (see
            winfx.menu_anchor) instead of the raw GetCursorPos value, and the numbers are logged to tray.log."""
            from pystray._util import win32 as pw
            if lparam == pw.WM_LBUTTONUP:
                self()
            elif self._menu_handle and lparam == pw.WM_RBUTTONUP:
                pw.SetForegroundWindow(self._hwnd)
                x, y, info = winfx.menu_anchor(self._menu_hwnd)
                info["dpi"] = winfx.dpi_report(self._menu_hwnd)
                try:
                    tlog = pathlib.Path(sp).parent / "tray.log"
                    if tlog.exists() and tlog.stat().st_size > 64 * 1024:
                        tlog.unlink()
                    with open(tlog, "a", encoding="utf-8") as fh:
                        fh.write("%s menu at (%d, %d) from %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), x, y, info))
                except OSError:
                    pass
                def log_where():                              # a moment after it opens: where did Windows really put the menu?
                    try:
                        with open(pathlib.Path(sp).parent / "tray.log", "a", encoding="utf-8") as fh:
                            fh.write("    menu window (real pixels): %s" % (winfx.popup_menu_rect(),) + chr(10))
                    except OSError:
                        pass
                threading.Timer(0.35, log_where).start()
                hmenu, descriptors = self._menu_handle
                index = pw.TrackPopupMenuEx(hmenu, pw.TPM_RIGHTALIGN | pw.TPM_BOTTOMALIGN | pw.TPM_RETURNCMD, x, y, self._menu_hwnd, None)
                if index > 0:
                    descriptors[index - 1](self)

    tray = Tray("mobiCockpit", tray_image(), BRAND + " " + __version__, pystray.Menu(*items))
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
            win = webview.create_window(BRAND + " " + __version__, url, width=st["w"], height=st["h"],
                                        x=st.get("x"), y=st.get("y"), on_top=st["top"], background_color="#04070b")

            main_max = {"v": False}            # maximised or minimised: its size is not the one to come back to

            def moved(x, y):                 # a minimised window reports -32000 (scaled): never remember that
                if not state["quitting"] and not main_max["v"] and runner.on_screen_xy(x, y):
                    remember(x=x, y=y)

            def resized(w, h):
                if not state["quitting"] and not main_max["v"] and w >= 400 and h >= 300:
                    remember(w=w, h=h)

            win.events.moved += moved
            win.events.resized += resized
            win.events.shown += lambda: fx(win, "main")
            win.events.loaded += lambda: fx(win, "main")
            win.events.maximized += lambda: main_max.update(v=True)
            win.events.minimized += lambda: main_max.update(v=True)
            win.events.restored += lambda: main_max.update(v=False)

            def loaded():
                _splash.close()
                if state["t_loaded"] is None:
                    state["t_loaded"] = time.perf_counter() - T0

            win.events.loaded += loaded

            def closing():                   # the close button hides to the tray; Quit in the tray really quits
                if state["quitting"]:
                    return True
                win.hide()
                hud_ctl.place_overlay(False)                  # the overlays lock again; the dialog that was asking closes too
                threading.Thread(target=lambda: win.run_js("document.querySelectorAll('dialog[open]').forEach(d => d.close())"), daemon=True).start()
                state["hidden"] = True       # keep the tray toggle in step with the close button
                return False

            win.events.closing += closing

            def native_closing(sender, args):  # after pywebview's own: `closing` keeps the app for the tray, but a sign-out or shutdown must not wait for us
                if windows_ends(args):
                    args.Cancel = False

            def native_closed(sender, args):   # Windows may end the process as soon as this returns: save here, not after the window loop
                if windows_ends(args):
                    state["quitting"] = True
                    save_all()

            def watch_shutdown():
                form = win.native
                if form is not None and not getattr(win, "_mc_ends", False):
                    win._mc_ends = True
                    form.FormClosing += native_closing
                    form.FormClosed += native_closed

            win.events.shown += watch_shutdown
            win.events.loaded += watch_shutdown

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
                extra.update(pop_selftest())
                extra.update(mfd_selftest())
                extra.update(hud_selftest())
                extra["tray_dpi_aware"] = tray.aware is True                  # the tray menu pops up at the cursor on scaled displays
                extra.update(lan_selftest())
                time.sleep(max(a.selftest - 1, 1))
                report(extra)
                quit_all()

            def hud_selftest():
                out = {}
                before = dict(st["hud"])
                hud_hook({"enabled": True, "locked": True, "edit": False, "game_only": False, "mode": "auto"})
                time.sleep(2.0)
                i = hud_hook(None)
                out["hud_running"] = bool(i["running"] and i["visible"] and not i["error"])
                out["hud_context"] = i["context"] in ("flight", "foot")
                out["hud_click_through"] = hud_ctl.main.is_click_through() is True
                out["hud_snap_default_on"] = st["hud"]["snap_bottom"] is True
                hud_hook({"edit": True})
                time.sleep(0.6)
                out["hud_snapped_is_not_draggable"] = hud_ctl.main.drag is False and hud_ctl.main.is_click_through() is True
                hud_hook({"edit": True, "snap_bottom": False})
                time.sleep(0.6)
                out["hud_edit_unlocks"] = hud_ctl.main.is_click_through() is False and hud_ctl.main.drag is True
                hud_hook({"edit": False, "snap_bottom": before["snap_bottom"]})
                hud_hook({"drawer_open": True})
                time.sleep(0.9)
                out["hud_drawer_opens"] = hud_hook(None)["drawer_open"] is True and hud_ctl.openness > 0.99
                hud_hook({"drawer_open": False})
                time.sleep(0.9)
                out["hud_drawer_closes"] = hud_ctl.openness < 0.01
                hud_hook({"hotkey": "Ctrl+Alt+Shift+F11", "drawer": True, "hotkey_mode": "system"})
                time.sleep(0.5)
                i = hud_hook(None)
                out["hud_hotkey_registered"] = bool(i["hotkey_active"] and not i["hotkey_error"])
                hud_ctl.main.on_hotkey()                          # what WM_HOTKEY does: the same code path, no key is sent
                time.sleep(0.9)
                out["hud_hotkey_toggles_drawer"] = hud_hook(None)["drawer_open"] is True
                hud_hook({"hotkey": "F10", "hotkey_mode": "poll"})                      # compatibility method, a plain key: no registration
                time.sleep(0.5)
                i = hud_hook(None)
                out["hud_hotkey_poll_mode"] = bool(i["hotkey_active"] and hud_ctl.main.hotkey is None and hud_ctl.poller is not None)
                hud_hook({"hotkey_mode": "system"})                                  # the standard method refuses a plain key
                time.sleep(0.5)
                out["hud_plain_key_refused_in_standard"] = hud_ctl.main.hotkey is None and "Compatibility" in (hud_hook(None)["hotkey_error"] or "")
                hud_hook({"hotkey": "Ctrl+Alt+Shift+F11"})
                time.sleep(0.5)
                out["hud_hotkey_back_to_system"] = hud_ctl.main.hotkey is not None and hud_ctl.poller is None
                out["hud_press_counted"] = hud_hook(None)["hotkey_presses"] >= 1 and hud_hook(None)["hotkey_last"] is not None
                out["hud_admin_flag"] = isinstance(hud_hook(None)["admin"], bool)
                hud_hook({"hotkey_pause": True})
                time.sleep(0.4)
                out["hud_hotkey_paused"] = hud_hook(None)["hotkey_active"] is False and hud_ctl.main.hotkey is None
                hud_hook({"hotkey_pause": False, "drawer_open": False})
                time.sleep(0.4)
                hud_hook({"hotkey": "not a hotkey"})
                out["hud_bad_hotkey_dropped"] = st["hud"]["hotkey"] == ""
                hud_hook({"layers": {"values": 0.0, "panel": 0.0}})      # values may not be faded away; the backdrop may
                out["hud_layers_clamped"] = st["hud"]["layers"]["values"] == hud.VALUES_FLOOR and st["hud"]["layers"]["panel"] == 0.0
                tb = dict(st["hud"]["throttle"])
                hud_hook({"enabled": True, "game_only": False, "throttle": {"enabled": True, "bar_visible": True, "click_through": True}})
                time.sleep(1.5)
                ts = throttle_svc.engine.snapshot()
                out["thr_engine_ran"] = bool(ts.get("enabled", True)) and not throttle_svc.error
                out["thr_window_shown"] = hud_ctl.thr.shown is True and hud_ctl.thr.is_click_through() is True
                hud_hook({"edit": True})
                time.sleep(0.5)
                out["thr_edit_unlocks"] = hud_ctl.thr.is_click_through() is False and hud_ctl.thr.drag is True
                hud_hook({"edit": False, "throttle": {"bar_visible": False}})
                time.sleep(0.5)
                out["thr_hides"] = hud_ctl.thr.shown is False
                hud_hook({"throttle": tb})
                time.sleep(0.5)
                hud_hook({"enabled": before["enabled"], "layers": before["layers"], "edit": False})
                time.sleep(0.5)
                out["hud_restored"] = st["hud"]["enabled"] == before["enabled"] and not hud_hook(None)["error"]
                return out

            def pop_selftest():
                out = {"pop_restored": [t for t in restore if t in pops]}
                out["pop_opened"] = pop_open("missions") and "missions" in pops
                time.sleep(2.5)
                try:
                    pops["missions"].move(200, 150)
                    pops["missions"].resize(500, 640)
                except Exception:
                    pass
                time.sleep(1)
                g = st["pop"].get("missions") or {}
                out["pop_geometry_saved"] = g.get("w") == 500 and g.get("h") == 640
                out["pop_reopen_listed"] = "missions" in st["pop_open"]
                h = winfx.hwnd_of(pops["missions"])
                out["fx_titlebar"] = winfx.style_titlebar(h)
                got = window_hook("missions", {"opacity": 0.6, "top": True})
                out["fx_opacity"] = abs((winfx.get_opacity(h) or 0) - 0.6) < 0.02 and got["opacity"] == 0.6 and got["top"]
                out["fx_saved"] = st["pop"]["missions"]["opacity"] == 0.6 and st["pop"]["missions"]["top"] is True
                window_hook("missions", {"opacity": 0.1})          # below the minimum: clamped, never invisible
                out["fx_clamped"] = abs((winfx.get_opacity(h) or 0) - winfx.OPACITY_MIN) < 0.02
                pops_ghost()
                out["fx_ghost_on"] = winfx.is_click_through(h) is True
                pops_ghost()
                out["fx_ghost_off"] = winfx.is_click_through(h) is False and ghost["on"] is False
                hm = winfx.hwnd_of(win)
                window_hook("main", {"opacity": 0.8})
                out["fx_main_opacity"] = abs((winfx.get_opacity(hm) or 0) - 0.8) < 0.02 and st["opacity"] == 0.8
                window_hook("main", {"opacity": 1.0})
                out["fx_main_reset"] = winfx.get_opacity(hm) == 1.0
                pops["missions"].destroy()       # the close button
                time.sleep(1.5)
                out["pop_closed"] = "missions" not in pops and "missions" not in st["pop_open"]
                out["main_alive_after_pop_close"] = not state["quitting"] and win is not None
                return out

            def mfd_selftest():
                """MFD windows (docs/MFD_PLAN.md): several at once, the cap of four, panels changed, tiled on one monitor, saved for the next start, closed."""
                out = {}
                out["mfd_open_three"] = all(pop_open("mfd", [p]) for p in ("power", "lights", "weapons")) and mfd_open_ids() == ["mfd1", "mfd2", "mfd3"]
                out["mfd_same_panels_reuse"] = pop_open("mfd", ["power"]) and mfd_open_ids() == ["mfd1", "mfd2", "mfd3"]      # already showing those panels: no fourth window
                out["mfd_fourth"] = pop_open("mfd", ["gear"]) and len(mfd_open_ids()) == 4
                out["mfd_cap"] = pop_open("mfd", ["cm"]) is False and len(mfd_open_ids()) == 4                              # a fifth is refused
                time.sleep(2.5)
                out["mfd_panels_saved"] = st["mfd"].get("mfd1") == ["power"] and st["mfd"].get("mfd4") == ["gear"] and st["pop_open"][-4:] == list(runner.MFD_IDS)
                out["mfd_set_panels"] = mfd_set("mfd2", ["lights", "ifcs"]) and st["mfd"]["mfd2"] == ["lights", "ifcs"]
                out["mfd_tiled"] = mfd_tile("grid") == 4
                time.sleep(1.0)
                hs = [winfx.hwnd_of(pops[i]) for i in runner.MFD_IDS]
                out["mfd_have_handles"] = all(hs)
                rc = [winfx.window_rect(h) for h in hs]
                out["mfd_tiles_apart"] = all(rc) and all(rc[i][0] >= rc[j][2] - 40 or rc[j][0] >= rc[i][2] - 40 or rc[i][1] >= rc[j][3] - 40 or rc[j][1] >= rc[i][3] - 40
                                                         for i in range(4) for j in range(i + 1, 4))         # no two overlap by more than the invisible resize borders
                out["mfd_rects"] = rc
                window_hook("mfd3", {"opacity": 0.7})
                out["mfd_opacity"] = abs((winfx.get_opacity(hs[2]) or 0) - 0.7) < 0.02 and st["pop"]["mfd3"]["opacity"] == 0.7
                mfd_close_all()
                time.sleep(1.0)
                out["mfd_closed"] = not mfd_open_ids() and not any(i in st["pop_open"] for i in runner.MFD_IDS)
                out["main_alive_after_mfd"] = not state["quitting"] and win is not None
                return out

            restore = list(st["pop_open"])     # pop-outs that were open at the last Quit come back
            for t in restore:
                pop_open(t)
            try:
                ico = str(brand.write_ico(pathlib.Path(sp).parent / "app.ico"))
            except OSError:
                ico = None
            webview.start(selftest if a.selftest else None, gui="edgechromium", icon=ico)   # never the old IE engine
            if not state["quitting"]:
                raise RuntimeError("the window closed without Quit")
        except Exception as e:
            if state["quitting"]:
                pass
            else:                            # no usable window: carry on in the browser
                reason = "window failed: %s" % e
                log.exception("the window failed, the app goes on in the browser")
                use_window, win = False, None

    _splash.close()
    if not use_window and not state["quitting"]:
        if not a.no_open:
            webbrowser.open(url)
        try:
            tray.notify("Dashboard opened in your browser (%s). Use this icon to quit." % reason, BRAND)
        except Exception:
            pass
        if a.selftest:
            def selftest_browser():
                time.sleep(a.selftest)
                report(lan_selftest())
                quit_all()
            threading.Thread(target=selftest_browser, daemon=True).start()
        quit_evt.wait()

    save_all()
    holder["srv"].shutdown()
    tray.thread.join(3)                      # let it take its icon away


if __name__ == "__main__":            # the packaged app calls main() from mobicockpit_window.py
    main()

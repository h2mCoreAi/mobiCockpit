"""The parts of the window host (app.py) that need no real window, tray or HUD, so that they can be tested alone (tests/test_host.py).

What window.json holds and how it is changed, which pop-out a request means, swapping the web server for tablet access, and the
handlers behind /api/window, /api/hud, /api/textpack, /api/update and /api/launch. app.py wires them to the real things.
"""
import logging
import os
import sys
import threading
import time

from . import hud, runner, textapply, updater, winfx

log = logging.getLogger("cockpit.app")        # these messages belong to the window host


# ---- window.json
def clean_settings(raw, bounds):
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


def geo(st, wid):
    """The saved settings of one window: "main" or a pop-out tab."""
    if wid == "main":
        return st
    return st["pop"].get(wid) or dict(new_pop(wid), top=st["pop_top"])


def put_pop(d, tab, kw):
    g = dict(d["pop"].get(tab) or new_pop(tab), **kw)
    d["pop"] = dict(d["pop"], **{tab: g})


def put_mfd(d, inst, panels):
    d.update(mfd=dict(d["mfd"], **{inst: runner.clean_panels(panels)}))


# ---- pop-outs. `pops` is anything that knows which ids are open; `mfd` is the saved panels of each MFD window
def pop_url(url, tab, mfd):
    if tab in runner.MFD_IDS:                  # an MFD window: the instance id and its panels (names from a fixed list)
        return url + "?tab=mfd&inst=%s&panel=%s&bare=1&pop=1" % (tab, ",".join(runner.clean_panels(mfd.get(tab))))
    return url + "?tab=%s&bare=1&pop=1" % tab


def open_tabs(pops):
    """The open pop-outs in their fixed order, as they are saved for the next start."""
    return [t for t in [t for t, _ in runner.POP_TABS] + list(runner.MFD_IDS) if t in pops]


def mfd_slot(panels, pops, mfd):
    """Which MFD window id a request for `panels` means: a window already showing exactly those panels, else the first free id, else None (all four are open)."""
    want = runner.clean_panels(panels)
    for i in runner.MFD_IDS:
        if i in pops and runner.clean_panels(mfd.get(i)) == want:
            return i
    return next((i for i in runner.MFD_IDS if i not in pops), None)


def windows_ends(args):
    """A native FormClosing or FormClosed event because of a sign-out or shutdown, not because someone closed the window."""
    return str(args.CloseReason) == "WindowsShutDown"


# ---- the end
def end_process(code=0):
    """End this process (never another one) at once. Call it last, when everything is saved: Python's, .NET's and the libraries' own
    clean-up is skipped, because a Quit once got stuck in it and left a dead window behind (docs/DECISIONS.md, 2027-01-01)."""
    for s in (sys.stdout, sys.stderr):
        try:
            s.flush()
        except Exception:                                          # the packaged app has no console, or nobody reads it any more
            pass
    if sys.platform == "win32":
        import ctypes
        k = ctypes.WinDLL("kernel32")
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        k.TerminateProcess(k.GetCurrentProcess(), code)            # os._exit would still wait for every DLL's own clean-up
    os._exit(code)


# ---- tablet access
class Lan:
    """The running web server and whether it is open to the network. make(on) binds a new one; nudge() ends the open streams."""

    def __init__(self, srv, on, make, nudge, settings):
        self.srv, self.on, self.make, self.nudge, self.settings = srv, on, make, nudge, settings
        self.lock, self.error = threading.Lock(), None             # error: why the last change failed, for the page

    def rebind(self, on):
        old = self.srv
        old.shutdown()
        old.server_close()
        self.nudge()                                               # a tablet's open stream ends now, not at the next change
        new = self.make(on)
        self.srv = new
        threading.Thread(target=new.serve_forever, daemon=True).start()

    def set(self, new):
        """Switch it on or off and save that. Returns the error when it could not be changed (then it serves as before, if it can)."""
        with self.lock:
            return self._set(new)

    def _set(self, new):
        if new == self.on:
            return None
        try:
            self.rebind(new)
        except OSError as e:
            log.exception("tablet access could not be changed")
            try:
                self.rebind(self.on)
            except OSError:
                log.exception("the page could not be served again after that")
            self.error = "Tablet access could not be changed: %s" % (e.strerror or e)
            return e
        self.on = new
        try:
            self.settings.update({"lan": new}, trusted=True)
        except (OSError, ValueError):                      # it is on for this run even if it could not be saved
            pass
        return None


# ---- the handlers behind the page's requests. Each returns the function that web.py calls with the request's body (None = only read)
def window_hook(st, window_of, keep, fx):
    """window_of(wid): the open window or None. keep(wid, **kw) saves. fx(w, wid) applies the looks."""
    def hook(wid, want):
        """GET/POST /api/window: read or change one window's opacity and always-on-top. None = no such window."""
        w = window_of(wid)
        if w is None:
            return None
        if want:
            if "opacity" in want:
                keep(wid, opacity=winfx.clamp_opacity(want["opacity"], geo(st, wid).get("opacity", 1.0)))
            if "top" in want:
                keep(wid, top=bool(want["top"]))
                try:
                    w.on_top = bool(want["top"])
                except Exception:
                    log.exception("always on top could not be changed")
            fx(w, wid)
        g = geo(st, wid)
        return {"opacity": g.get("opacity", 1.0), "top": bool(g.get("top")), "min": winfx.OPACITY_MIN}
    return hook


def textpack_hook(st, remember, pack):
    def hook(want):
        """GET/POST /api/textpack (rule 13a): our own text pack. `action` preview / apply / restore / remove runs on a background thread; `options`,
        `keep` (rebuild after a game update), `language` and `starstrings` (the base) are saved settings."""
        if want:
            for k in ("keep", "language", "starstrings"):
                if k in want:
                    st["textpack"][k] = want[k] is True
            if any(k in want for k in ("keep", "language", "starstrings")):
                remember()
            if want.get("action"):
                pack.start(want["action"], want.get("options"))
            elif "options" in want:
                st["textpack"]["options"] = textapply.clean_options(want["options"])
                remember()
        return pack.snapshot()
    return hook


def update_hook(app_up):
    def hook(want):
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
    return hook


def launch_hook(game_launch):
    def hook(want):
        """GET/POST /api/launch (rule 15, loopback only): whether the game is running and the launcher found; `action: launch` starts the RSI Launcher."""
        return game_launch.launch() if want and want.get("action") == "launch" else game_launch.snapshot()
    return hook


def hud_hook(st, hud_ctl, throttle_svc, hud_set, restart_elevated, play):
    def hook(want):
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
                play(want["throttle_test"], st["hud"]["throttle"]["chirp_count"] if want["throttle_test"] == "home" else 1)
            if "throttle_goto" in want:                       # jump to saved spot 1 or 2 (null = the other one)
                g = want["throttle_goto"]
                hud_ctl.toggle_throttle_spot(g if g in (1, 2) else None)
            if "hotkey_pause" in want:                       # the page is recording a new combination: let go of the old one
                hud_ctl.hotkey_paused = bool(want["hotkey_pause"])
            hud_set({k: v for k, v in want.items() if k not in ("drawer_open", "hotkey_pause", "restart_admin", "throttle_save", "throttle_goto", "throttle_ask", "throttle_test", "overlay_move", "overlay_reset")})
        out = dict(st["hud"])
        out.update(hud_ctl.info, throttle_status=dict(throttle_svc.engine.detail(), error=throttle_svc.error), titles=hud.LAYER_TITLES, scale_range=hud.SCALE_RANGE, idle_range=hud.IDLE_RANGE,
                   values_floor=hud.VALUES_FLOOR, now=time.time())          # now: the page counts the clock window's timer by this PC's clock
        return out
    return hook

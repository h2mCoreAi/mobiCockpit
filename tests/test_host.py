r"""The window host's own logic (cockpit/host.py) with stand-ins for the windows, HUD and server. Run: .venv\Scripts\python tests\test_host.py"""
import pathlib
import subprocess
import sys
import threading

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import host, hud, runner, textapply, winfx  # noqa: E402

BOUNDS = (0, 0, 1920, 1080)


class Rec:
    """Records every method call; a call returns what `answers` holds for it."""

    def __init__(self, **answers):
        self.calls, self.answers = [], answers

    def __getattr__(self, name):
        def call(*a, **kw):
            self.calls.append((name,) + a + tuple(sorted(kw.items())))
            return self.answers.get(name)
        return call


def settings():
    return host.clean_settings({}, BOUNDS)


def test_an_empty_window_file_gives_every_part_and_a_window_off_screen_is_not_kept():
    st = settings()
    for k in ("w", "h", "pop", "pop_open", "pop_top", "mfd", "hud", "textpack", "update"):
        assert k in st, k
    saved = {"hud": {"enabled": not st["hud"]["enabled"]}, "textpack": {"keep": not st["textpack"]["keep"]}, "update": {"auto": not st["update"]["auto"]}, "mfd": {"mfd1": ["gear"]}}
    got = host.clean_settings(saved, BOUNDS)                                  # what was saved comes back, for every part
    assert got["mfd"]["mfd1"] == ["gear"] and all(got[p][k] == v for p in ("hud", "textpack", "update") for k, v in saved[p].items())
    assert host.clean_settings({"x": 99999, "y": 99999, "w": 900, "h": 700}, BOUNDS).get("x") is None


def test_changing_one_pop_out_keeps_the_rest():
    st = settings()
    host.put_pop(st, "foot", {"opacity": 0.5})
    host.put_pop(st, "missions", {"w": 640})
    host.put_pop(st, "foot", {"top": True})
    assert host.geo(st, "foot")["opacity"] == 0.5 and host.geo(st, "foot")["top"] is True and host.geo(st, "missions")["w"] == 640
    assert host.geo(st, "main") is st
    st["pop_top"] = True
    assert host.geo(st, "flight") == dict(host.new_pop("flight"), top=True) and "flight" not in st["pop"]
    host.put_mfd(st, "mfd1", ["power"])
    host.put_mfd(st, "mfd2", ["gear"])
    assert st["mfd"]["mfd1"] == ["power"] and st["mfd"]["mfd2"] == ["gear"]


def test_seed_fills_in_only_the_pop_outs_made_since_the_start():
    before, now = {"pop": {"foot": {"w": 1}}}, {"pop": {"foot": {"w": 2}, "flight": {"w": 3}}}
    host.seed(before, now)
    assert before["pop"] == {"foot": {"w": 1}, "flight": host.new_pop("flight")}


def test_an_mfd_request_reuses_its_window_then_takes_a_free_one_up_to_four():
    mfd = {"mfd1": ["power"], "mfd2": ["gear"]}
    assert host.mfd_slot(["gear"], {"mfd1", "mfd2"}, mfd) == "mfd2"
    assert host.mfd_slot(["lights"], {"mfd1", "mfd2"}, mfd) == "mfd3"
    assert host.mfd_slot(["gear"], {"mfd1"}, mfd) == "mfd2"                 # saved panels of a closed window do not count as showing them
    assert host.mfd_slot(["lights"], set(runner.MFD_IDS), mfd) is None


def test_pop_out_addresses_and_the_saved_order():
    assert host.pop_url("http://x/", "foot", {}) == "http://x/?tab=foot&bare=1&pop=1"
    assert host.pop_url("http://x/", "mfd2", {"mfd2": ["power", "gear", "<b>"]}) == "http://x/?tab=mfd&inst=mfd2&panel=power,gear&bare=1&pop=1"
    assert host.open_tabs({"mfd2": 1, "missions": 1, "mfd1": 1, "flight": 1}) == ["flight", "missions", "mfd1", "mfd2"]


def test_only_a_sign_out_counts_as_windows_ending():
    args = type("Args", (), {})()
    args.CloseReason = "WindowsShutDown"
    assert host.windows_ends(args)
    args.CloseReason = "UserClosing"
    assert not host.windows_ends(args)


class Server:
    def __init__(self, on):
        self.on, self.log, self.served = on, [], threading.Event()

    def serve_forever(self):
        self.served.set()

    def shutdown(self):
        self.log.append("shutdown")

    def server_close(self):
        self.log.append("close")


def lan(fail=()):
    made, saved = [], Rec()

    def make(on):
        made.append(on)
        if on in fail:
            raise OSError("port busy")
        return Server(on)
    return host.Lan(Server(False), False, make, lambda: saved.calls.append("nudge"), saved), made, saved


def test_tablet_access_swaps_the_server_and_is_saved():
    x, made, saved = lan()
    old = x.srv
    assert x.set(True) is None
    assert x.on is True and x.srv.on is True and x.srv.served.wait(5) and old.log == ["shutdown", "close"]
    assert saved.calls == ["nudge", ("update", {"lan": True}, ("trusted", True))]
    assert x.set(True) is None and made == [True]                             # a double click changes nothing more
    assert x.set(False) is None and x.on is False and x.srv.on is False


def test_tablet_access_that_cannot_open_serves_locally_again():
    x, made, saved = lan(fail=(True,))
    e = x.set(True)
    assert isinstance(e, OSError) and made == [True, False] and "port busy" in x.error
    assert x.on is False and x.srv.on is False and x.srv.served.wait(5)
    assert not [c for c in saved.calls if c != "nudge"]                       # nothing saved


def test_a_server_that_cannot_come_back_is_logged():
    import logging
    x, made, _ = lan(fail=(True, False))
    seen = []
    h = logging.Handler()
    h.emit = lambda r: seen.append(r.getMessage())
    host.log.addHandler(h)
    host.log.propagate = False
    try:
        assert isinstance(x.set(True), OSError)
    finally:
        host.log.removeHandler(h)
        host.log.propagate = True
    assert len(seen) == 2 and "could not be served again" in seen[1] and x.on is False


def test_window_request():
    st, looks, saved = settings(), [], []
    pops = {"foot": type("W", (), {})(), "main": type("W", (), {})()}
    hook = host.window_hook(st, pops.get, lambda wid, **kw: (saved.append(kw), host.put_pop(st, wid, kw)), lambda w, wid: looks.append(wid))
    assert hook("flight", {"top": True}) is None and not saved                # not open
    assert hook("foot", None)["top"] is not None and not looks                # only read
    got = hook("foot", {"opacity": 0.01, "top": True})
    assert got["opacity"] == winfx.OPACITY_MIN and got["top"] is True and pops["foot"].on_top is True and looks == ["foot"]


def test_text_pack_request():
    st, saves, pack = settings(), [], Rec(snapshot={"s": 1})
    hook = host.textpack_hook(st, lambda: saves.append(1), pack)
    assert hook(None) == {"s": 1} and not saves
    hook({"keep": True, "language": "yes"})
    assert st["textpack"]["keep"] is True and st["textpack"]["language"] is False and len(saves) == 1
    hook({"action": "preview", "options": {"x": 1}})
    assert ("start", "preview", {"x": 1}) in pack.calls and len(saves) == 1   # the action takes the options along; they are not saved here
    hook({"options": {}})
    assert st["textpack"]["options"] == textapply.clean_options({}) and len(saves) == 2


def test_update_and_launch_requests_do_only_what_was_asked():
    up = Rec(snapshot="now", check="checking", install="installing", skip="skipped", set_auto="auto")
    hook = host.update_hook(up)
    assert hook(None) == "now" and hook({"action": "other"}) == "now"
    assert hook({"action": "check"}) == "checking" and hook({"action": "skip", "version": "1.2.3"}) == "skipped" and hook({"auto": False}) == "auto"
    assert ("skip", "1.2.3") in up.calls and not [c for c in up.calls if c[0] == "install"]
    assert hook({"action": "install"}) == "installing"
    go = Rec(snapshot="idle", launch="started")
    hook = host.launch_hook(go)
    assert hook(None) == "idle" and hook({"action": "x"}) == "idle" and not [c for c in go.calls if c[0] == "launch"]
    assert hook({"action": "launch"}) == "started"


def test_hud_request():
    st, ctl, svc = settings(), Rec(), Rec()
    ctl.info, svc.error = {"running": True}, None
    svc.engine = Rec(detail={"axis": 1})
    patches, played = [], []
    hook = host.hud_hook(st, ctl, svc, patches.append, lambda: "asked", lambda *a: played.append(a))
    out = hook(None)
    assert out["running"] is True and out["throttle_status"] == {"axis": 1, "error": None} and out["values_floor"] == hud.VALUES_FLOOR and not patches
    hook({"enabled": True, "drawer_open": 1, "hotkey_pause": True, "throttle_ask": "scan", "throttle_goto": 7, "throttle_save": True})
    assert patches == [{"enabled": True}]                                     # one-off orders never reach the saved settings
    assert ("toggle_drawer", True) in ctl.calls and ("toggle_throttle_spot", None) in ctl.calls and ctl.hotkey_paused is True
    assert not [c for c in ctl.calls if c[0] == "save_throttle_spot"] and ("ask", "scan") in svc.engine.calls      # True is not spot 1
    hook({"throttle_save": 1, "overlay_move": "*", "overlay_reset": "fuel"})
    assert patches[1:] == [{}] and [c for c in ctl.calls if c[0] in ("save_throttle_spot", "place_overlay", "reset_overlay")] == [("place_overlay", "*"), ("reset_overlay", "fuel"), ("save_throttle_spot", 1)]
    hook({"throttle_test": "home"})
    hook({"throttle_test": "lost"})
    assert played == [("home", st["hud"]["throttle"]["chirp_count"]), ("lost", 1)]
    n = len(patches)
    assert hook({"restart_admin": True, "enabled": False})["restart_admin"] == "asked" and len(patches) == n


def test_starting_shortens_the_thread_switch_time_so_a_3d_build_does_not_hold_up_the_hud():
    before, real = sys.getswitchinterval(), runner.applog.setup

    def halt(_dir):                                  # the first step after it: nothing else of the app starts
        raise OSError("halt")
    runner.applog.setup = halt
    try:
        runner.start(runner.make_parser().parse_args(["--no-log"]), {})
    except OSError as e:
        assert str(e) == "halt"
        assert abs(sys.getswitchinterval() - runner.SWITCH_SECONDS) < 1e-6 and runner.SWITCH_SECONDS <= 0.001
    else:
        raise AssertionError("start went on")
    finally:
        runner.applog.setup = real
        sys.setswitchinterval(before)


def test_the_end_of_the_app_does_not_wait_for_a_stuck_clean_up():
    code = ("import atexit, sys, threading; sys.path.insert(0, sys.argv[1]); from cockpit import host; atexit.register(threading.Event().wait); "
            "threading.Thread(target=threading.Event().wait).start(); print('saved'); host.end_process(7)")
    r = subprocess.run([sys.executable, "-c", code, str(pathlib.Path(__file__).resolve().parents[1])], capture_output=True, text=True, timeout=30)
    assert (r.returncode, r.stdout.strip()) == (7, "saved"), r
    # os._exit alone would pass the lines above too; it waits for every DLL's clean-up, which a test cannot make stuck
    src = (pathlib.Path(host.__file__).parent / "app.py").read_text(encoding="utf-8")
    end = src[src.index("\n    save_all()\n"):src.index("\nif __name__")].rstrip().splitlines()
    assert end[-1].strip().startswith("host.end_process()"), "the last line of app.main()"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

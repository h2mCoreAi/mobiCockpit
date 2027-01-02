"""Shared startup: used by `python -m cockpit` (browser) and `python -m cockpit.app` (native window)."""
import argparse
import pathlib
import queue
import socket
import sys
import threading
import time

from . import actions, alerts, applog, armormesh, checklog, chirp, client, deaths, elevated, fpsitems, gamelog, gamesettings, hangar, industry, keypress, logger, mock, optionedit, pairing, passphrase, place, shards, winfx
from . import schema
from .settings import Settings, default_dir
from .state import State
from .web import make_server

try:
    from . import mining                        # game files (lane B)
except ImportError:
    mining = None                               # /api/mining then answers "unavailable"


# How long a busy Python thread may keep the others waiting. Python's own 5 ms is waited out again at every drawing call, so while
# a 3D ship was being built one HUD frame could take a quarter of a second (docs/DECISIONS.md, 2027-01-01).
SWITCH_SECONDS = 0.0005


def default_log_dir():
    """Packaged exe: user data (the package folder may be read-only and is wiped by updates).
    Source runs: `logs` next to the source tree."""
    if getattr(sys, "frozen", False):
        return default_dir() / "logs"
    return pathlib.Path(__file__).resolve().parents[1] / "logs"


def make_parser(prog="mobicockpit"):
    ap = argparse.ArgumentParser(prog=prog, description="Read-only Star Citizen telemetry dashboard")
    ap.add_argument("--target", default="127.0.0.1:2942,127.0.0.1:50051",
                    help="game telemetry address; a comma-separated list is tried in turn (5.0 uses 2942, CIG's documented port; 4.10 used 50051)")
    ap.add_argument("--mock", action="store_true", help="run a fake telemetry server (no game needed)")
    ap.add_argument("--mock-scene", choices=mock.SCENES, default="demo",
                    help="what the fake telemetry shows: demo (on foot, then flying), foot, flight, alerts, ground, fight")
    ap.add_argument("--port", type=int, default=8750)
    ap.add_argument("--lan", action="store_true",
                    help="serve on all interfaces so phones/tablets can connect (each is paired once with a code that Settings shows on this PC)")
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


MAIN_SIZE, MAIN_MIN = (1300, 850), (400, 300)
POP_SIZE, POP_MIN = (560, 760), (280, 200)
POP_TABS = (("flight", "Flight"), ("foot", "On foot"), ("missions", "Missions"))
# MFD windows (docs/MFD_PLAN.md): up to MFD_MAX detached windows, each an instance id showing its own panels of the MFD tab
MFD_IDS = ("mfd1", "mfd2", "mfd3", "mfd4")
MFD_MAX = len(MFD_IDS)
MFD_SIZE, MFD_MIN = (420, 320), (240, 160)
MFD_PANELS = ("flight", "power", "lights", "ifcs", "weapons", "cm", "gear")          # keep in step with MFD_PANELS in index.html
MFD_LABELS = {"flight": "Flight data", "power": "Power", "lights": "Status lights", "ifcs": "Flight computer", "weapons": "Weapons",
              "cm": "Countermeasures", "gear": "Gear and doors"}


def is_mfd(wid):
    return wid in MFD_IDS


def pop_size(wid):
    """(default size, minimum size) for a pop-out window id."""
    return (MFD_SIZE, MFD_MIN) if wid in MFD_IDS else (POP_SIZE, POP_MIN)


def clean_panels(panels):
    """A list of MFD panel names made safe: only known names, no repeats, in the tab's own order. Junk or empty gives all panels."""
    want = panels if isinstance(panels, (list, tuple)) else []
    got = [p for p in MFD_PANELS if p in want]
    return got or list(MFD_PANELS)


def clean_mfd(saved):
    """window.json's "mfd" part: {instance id: [panel names]} for the open or remembered MFD windows."""
    saved = saved if isinstance(saved, dict) else {}
    mfd = saved.get("mfd") if isinstance(saved.get("mfd"), dict) else {}
    return {i: clean_panels(mfd[i]) for i in MFD_IDS if i in mfd}


def tile_rects(area, n, layout="auto"):
    """Where to put n windows on a monitor's work area (left, top, right, bottom): [(x, y, w, h)]. layout: "grid", "row", "column" or "auto"
    (a very wide screen gets a row, a tall one a column, anything else a grid). A short last row stretches over the full width."""
    if n <= 0:
        return []
    l, t, r, b = area
    W, H = max(1, r - l), max(1, b - t)
    if layout == "auto":
        layout = "row" if W >= 2.2 * H and n >= 3 else "column" if H >= 1.25 * W and n >= 3 else "grid"
    if layout == "row":
        cols = [n]
    elif layout == "column":
        cols = [1] * n
    else:
        per = 1 if n == 1 else 2 if n <= 4 else 3                   # windows per row; rows stretch to fill
        if n == 2 and W < H:
            per = 1                                                  # two windows on a portrait screen stack
        cols = [per] * (n // per) + ([n % per] if n % per else [])
    out, rows, y0 = [], len(cols), 0
    for ri, c in enumerate(cols):
        y1 = t + round(H * (ri + 1) / rows)
        for ci in range(c):
            x0, x1 = l + round(W * ci / c), l + round(W * (ci + 1) / c)
            out.append((x0, t + y0, x1 - x0, y1 - t - y0))
        y0 = y1 - t
    return out


def on_screen_xy(x, y):
    """False for the parking spot Windows gives a minimised window: -32000, which pywebview reports scaled by the
    display (-25600 at 125 %, -16000 at 200 %). No real desktop reaches -10000."""
    return x > -10000 and y > -10000


def relaunch_command(argv, frozen=None, executable=None):
    """(program, parameter string) that starts this app again with the same options plus --after-restart, for an elevated restart.
    A packaged exe is run directly; from source it is `python -m cockpit.app`."""
    import subprocess
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    exe = executable or sys.executable
    args = [x for x in argv if x != "--after-restart"] + ["--after-restart"]
    if frozen:
        return exe, subprocess.list2cmdline(args)
    return exe, subprocess.list2cmdline(["-m", "cockpit.app"] + args)


def wait_until_port_free(port, seconds=20.0, step=0.4):
    """After an elevated restart the old copy is still shutting down: wait for it instead of mistaking it for a twin."""
    end = time.monotonic() + seconds
    while True:
        if running_instance(port) is None:
            return True
        if time.monotonic() >= end:
            return False
        time.sleep(step)


def clean_window(st, bounds=None, default=MAIN_SIZE, minimum=MAIN_MIN):
    """Saved window geometry made safe to reuse. A minimised window reports x/y of -32000 and a tiny size, and a
    monitor can be unplugged: such values are dropped so the window never opens off-screen or unusably small.
    bounds: (left, top, right, bottom) of the whole desktop, when known."""
    def n(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    st = st if isinstance(st, dict) else {}
    out = {"top": bool(st.get("top")), "w": default[0], "h": default[1], "opacity": winfx.clamp_opacity(st.get("opacity"))}
    if n(st.get("w")) and minimum[0] <= st["w"] <= 20000:
        out["w"] = int(st["w"])
    if n(st.get("h")) and minimum[1] <= st["h"] <= 20000:
        out["h"] = int(st["h"])
    x, y = st.get("x"), st.get("y")
    if n(x) and n(y) and on_screen_xy(x, y):
        if bounds is None or (bounds[0] - out["w"] + 120 <= x <= bounds[2] - 120 and bounds[1] - 10 <= y <= bounds[3] - 80):
            out["x"], out["y"] = int(x), int(y)
    return out


def clean_popouts(saved, bounds=None):
    """window.json's pop-out part made safe: {"pop": {tab: geometry}, "pop_open": [tabs], "pop_top": bool}.
    Unknown tabs and junk are dropped; every geometry goes through clean_window with the pop-out size limits."""
    saved = saved if isinstance(saved, dict) else {}
    tabs = [t for t, _ in POP_TABS] + list(MFD_IDS)
    pop = saved.get("pop") if isinstance(saved.get("pop"), dict) else {}
    geo = {t: clean_window(pop[t], bounds, *pop_size(t)) for t in tabs if isinstance(pop.get(t), dict)}
    opened = saved.get("pop_open") if isinstance(saved.get("pop_open"), list) else []
    return {"pop": geo, "pop_open": [t for t in tabs if t in opened],
            "pop_top": bool(saved.get("pop_top", True))}


def safe_console(*streams):
    """A name the console's code page cannot write (a non-English user folder, output saved to a file) is printed with marks, not a crash."""
    for s in streams or (sys.stdout, sys.stderr):
        if s is not None and hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")


def start(a, hooks=None):
    """Start the data threads and build (not run) the HTTP server. Returns (srv, stop_event, info).
    Raises OSError when the port cannot be bound; nothing has been started in that case."""
    sys.setswitchinterval(SWITCH_SECONDS)
    applog.setup(None if a.no_log else a.log_dir)          # first, so that a failed start is in it too
    state, stop = State(), threading.Event()
    types, labels = {}, {}                      # shared, filled in place by the setup step (and refreshed after a patch)
    settings = Settings(a.settings_dir)
    setup = schema.Setup(state, pathlib.Path(a.settings_dir) if a.settings_dir else default_dir(), labels, types,
                         static_labels=pathlib.Path(__file__).parent / "static" / "labels.json")
    wanted = bool(a.lan or settings.get().get("lan"))
    lan = wanted and not elevated.is_admin()    # the saved choice stays: tablet access is back at the next normal start
    if hooks is not None:
        hooks.setdefault("lan_urls", lambda: lan_urls(a.port))      # shown read-only in the Settings dialog
        hooks.setdefault("lan_on", lambda: lan)                     # the window host replaces it (the switch in Settings)
    ships = hangar.Hangar((pathlib.Path(a.settings_dir) if a.settings_dir else default_dir()) / "hangar.json", lambda: state.set_hangar(ships.view()))
    state.set_hangar(ships.view())
    hooks = hooks if hooks is not None else {}
    hooks["pairing"] = pairing.Pairing((pathlib.Path(a.settings_dir) if a.settings_dir else default_dir()) / "paired.json")      # the tablets that may connect
    pw = passphrase.Passphrase(pathlib.Path(a.settings_dir) / "telemetry.json" if a.settings_dir else default_dir() / "telemetry.json", lambda: setup.game_dir)
    hooks["passphrase"] = pw.act                                       # POST /api/passphrase (loopback only): the player types the game's telemetry passphrase
    hooks["hangar"] = ships.act                                       # POST /api/hangar (loopback only): remove a ship from the list
    acts = actions.Actions(lambda k: settings.get().get(k), lambda d: settings.update(d, trusted=True), pw,
                           None if a.no_log else pathlib.Path(a.log_dir) / "actions.log")
    hooks["action"] = acts.act                                         # /api/action (rule 1): GET the allowed buttons, POST one tap (a tablet only if the player allowed it)
    hooks["action_lan"] = acts.lan_ok
    keys = keypress.for_app(settings, state, lambda: hooks["keybinds"](), acts._log, mock.launch if a.mock else None)
    hooks["key"] = keys.act                                            # /api/key (rule 1): GET the keys found, POST one tap of the player's own countermeasure key
    hooks["key_lan"] = keys.lan_ok
    hooks["tapnote"] = lambda name, why: actions.tap_note(acts, name, why)      # POST /api/tapnote: why the Deck turned a tap away, for actions.log
    hooks["control"] = lambda want=None: actions.control(acts, want)   # /api/control: both of them, here and on paired tablets, with one switch (changed on this PC only)
    hooks["tap_sound"] = lambda ok: chirp.play("tap" if ok else "tapfail") if settings.get().get("sound", True) else None
    gset = gamesettings.GameSettings(lambda: setup.game_dir, data_dir=getattr(setup, "data", None))
    hooks["gamesettings"] = gset.snapshot                              # GET /api/gamesettings: the game's options, read-only
    editor = optionedit.OptionEditor(lambda: setup.game_dir, lambda k: settings.get().get(k), lambda d: settings.update(d, trusted=True), lambda: gset.snapshot()["rows"],
                                     None if a.no_log else pathlib.Path(a.log_dir) / "options.log")
    hooks["optionedit"] = editor.act                                   # /api/optionedit (rule 2 update 2026-12-21): loopback only, off until the player ticks it, never while the game runs
    fake_industry = mock.fake_industry() if a.mock else None
    works = fake_industry or industry.Industry(None if a.no_gamelog else (pathlib.Path(a.settings_dir) if a.settings_dir else default_dir()) / "refinery.json")
    if a.mock:
        hooks["mining"] = mock.mining_view                             # GET /api/mining
        hooks["mesh"] = armormesh.mock_lookup                          # GET /api/mesh: solids for the demo_ armor
        if a.no_gamelog:
            hooks["contractinfo"] = mock.contract_view                 # GET /api/contractinfo for the mock's own contracts
    elif mining is not None:
        hooks["mining"] = mining.MiningData(lambda: setup.game_dir, data_dir=getattr(setup, "data", None)).view
    srv = make_server("0.0.0.0" if lan else "127.0.0.1", a.port, state, settings, setup, hooks)   # first: it can fail
    target = a.target
    if a.mock:
        target = "127.0.0.1:2943"
        srv.mock_server = mock.serve(target, a.mock_scene)         # keep it: a server nobody holds is collected and its listening socket closes (new calls, such as an action, get UNAVAILABLE)
    found = gamelog.find_game_log(a.game_log)
    game_dir = a.game_dir or settings.get().get("game_dir") or (found.parent if found else None)
    setup.start(game_dir)
    if not a.mock:
        threading.Thread(target=armormesh.warm, args=(hooks["mesh"], stop), daemon=True, name="mesh-warm").start()      # the bare figure, ready before the On foot tab asks
    threads = [threading.Thread(target=client.run, args=(target, state, stop, types), kwargs={"passphrase": pw}, daemon=True)]
    log_path = None
    if not a.no_log:
        log_path = pathlib.Path(a.log_dir) / "telemetry.log"
        threads.append(threading.Thread(target=logger.run, args=(state, logger.ChangeLogger(log_path, labels), stop), daemon=True))
    threads.append(threading.Thread(target=hangar.run, daemon=True, name="hangar", args=(state, ships, stop, log_path)))
    dlog = deaths.DeathLog((pathlib.Path(a.settings_dir) if a.settings_dir else default_dir()) / "deaths.json")
    hooks["deaths"] = lambda changes: dlog.act(state.set_deaths)                               # POST /api/deaths (loopback only): {"clear": true} empties the death log
    threads.append(threading.Thread(target=deaths.run, daemon=True, name="deaths", args=(state, dlog, stop)))
    fps_clear, fake_fps = threading.Event(), mock.FakeFps(a.mock_scene) if a.mock else None
    fake_fight = mock.FakeFight(a.mock_scene) if a.mock else None

    fake_missions = mock.fake_missions() if a.mock else None

    def mock_game():                                                  # --mock --no-gamelog: there is no Game.log thread to publish these
        state.set_game({"missions": fake_missions, "fps": fake_fps.view(), "loadout": fake_fps.loadout(), "fight": fake_fight.view(), "industry": fake_industry.view()})

    loadout_requests = queue.SimpleQueue()

    def change_fps(changes):                                          # POST /api/fps (web.py has checked the body)
        if changes == {"clear": "injuries"}:
            fps_clear.set()                                           # the Game.log thread owns the list
            if fake_fps is not None:
                fake_fps.clear()
        elif fake_fps is None:
            loadout_requests.put("save" if "save" in changes else "clear")    # and the standard loadout
        else:                                                         # --mock never touches the saved file
            fake_fps.save() if "save" in changes else fake_fps.forget()
        if fake_fps is not None and a.no_gamelog:
            mock_game()
    hooks["fps"] = change_fps

    def change_industry(changes):                                     # POST /api/industry
        got = works.act(changes)
        if fake_industry is not None and a.no_gamelog:
            mock_game()
        return got
    if fake_industry is not None or not a.no_gamelog:
        hooks["industry"] = change_industry
    if a.no_gamelog and fake_fps is not None:
        mock_game()

        def mock_fight_run():                                         # the fight events arrive over time
            seen = None
            while not stop.wait(0.5):
                got = (fake_fight.view(), fake_industry.view())
                if got != seen:
                    seen = got
                    mock_game()
        threads.append(threading.Thread(target=mock_fight_run, daemon=True, name="mock-fight"))
    if not a.no_gamelog:                        # an explicit --game-log wins; otherwise the reader follows the game folder
        history = shards.ShardHistory((pathlib.Path(a.settings_dir) if a.settings_dir else default_dir()) / "shards.json")
        threads.append(threading.Thread(target=gamelog.run, daemon=True, args=(a.game_log, state, stop, None if a.no_log else a.log_dir),
                                        kwargs={"game_dir": lambda: setup.game_dir, "history": history, "pilot": ships.last_pilot,
                                                "where": lambda: place.now(state.snapshot()["fields"])[1],
                                                "facts": fpsitems.FpsItems(lambda: setup.game_dir, data_dir=getattr(setup, "data", None)).facts,
                                                "clear": fps_clear, "fake": fake_fps, "fake_fight": fake_fight,
                                                "names": lambda classes, **kw: hooks["shipnames"](classes, **kw), "industry": works,
                                                "cleared_file": (pathlib.Path(a.settings_dir) if a.settings_dir else default_dir()) / "injuries_cleared.txt",
                                                "loadout": loadout_requests,
                                                "loadout_file": (pathlib.Path(a.settings_dir) if a.settings_dir else default_dir()) / "loadout.json"}))
    check = None if a.no_log or a.mock else checklog.CheckLog(pathlib.Path(a.log_dir) / "checks.log")
    threads.append(threading.Thread(target=alerts.run, daemon=True, name="alerts", args=(state, settings, labels, stop, check)))
    for t in threads:
        t.start()
    print("Dashboard: http://127.0.0.1:%d  (telemetry: %s%s)" % (a.port, target, ", MOCK" if a.mock else ""))
    if lan:
        print("LAN access ON (pair a device with the code in Settings; private networks only): " + (", ".join(lan_urls(a.port)) or "no private address found"))
    elif wanted:
        print("LAN access is off: " + elevated.why_off("tablet access is off"))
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
    applog.settle()

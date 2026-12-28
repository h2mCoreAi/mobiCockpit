"""Our own saved files (cockpit/store.py and everything that saves through it): missing, unreadable and damaged are told apart, a crash halfway through a
save keeps the old file, files from v0.7.6 load, and the window settings lose no change. Everything happens in temp folders on made-up files."""
import contextlib
import json
import os
import pathlib
import queue
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from cockpit import applog, deaths, gamelog, hangar, industry, passphrase, shards, store  # noqa: E402
from cockpit.settings import Settings, WindowSettings  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402

assert applog.log                 # importing it keeps the logged failures off the console
store.WAIT = store.RETRY_SECS = hangar.RETRY = 0.02
store.patiently.__kwdefaults__["wait"] = 0.01


@contextlib.contextmanager
def held(path):
    """Another program holds the file and lets nobody else read, replace or rename it."""
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = ctypes.c_void_p
    k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.CreateFileW(str(path), 0x80000000, 0, None, 3, 0, None)
    assert h not in (None, ctypes.c_void_p(-1).value)
    try:
        yield
    finally:
        k.CloseHandle(h)


def folder():
    return pathlib.Path(tempfile.mkdtemp())


def until(ok, secs=5):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        try:
            if ok():
                return True
        except PermissionError:          # Windows refuses a read while the file is being swapped in
            pass
        time.sleep(0.01)
    return False


def raises(kind, fn, *a, **k):
    try:
        fn(*a, **k)
    except kind as e:
        return e
    raise AssertionError("no %s" % kind.__name__)


def names(d):
    return sorted(p.name for p in d.iterdir())


# what v0.7.6 wrote, one file each
SHIP = {"first": 100.0, "last": 200.0, "count": 3, "secs": 60.5, "longest": 30.0, "vmax": 210.4, "since": 100.0, "fav": True, "note": "mine"}
OLD = {
    "settings.json": {"pins": ["1.1"], "sound": False, "ui": 2, "_imported": True, "lan": True, "alerts": {"x": {"on": True}}},
    "hangar.json": {"version": 3, "ships": {"AEGS_Gladius": SHIP}, "removed": {"MISC_Prospector": 50.0}, "seen": ["100|AEGS_Gladius"]},
    "deaths.json": {"version": 1, "deaths": [{"id": 5000, "t": 5.0, "kind": "died", "before": {"ship": "X"}, "back_at": 9.0, "respawned": True}]},
    "shards.json": {"version": 2, "connections": [{"id": "a", "shard": "s", "joined_at": 1.0, "left_at": 2.0, "uptime": None, "avg_fps": None, "cause": None,
                                                   "reason": None, "kind": "normal", "ship": None, "area": None, "place": None, "menu": False}], "done": ["old.log:5"]},
    "refinery.json": {"orders": [{"id": 4, "name": "Gold", "place": "ARC-L1", "due": 99.0, "done": False, "added": 1.0}]},
    "loadout.json": {"weapons": [{"cls": "c", "name": "n", "mags": 2}], "medpens": 1, "oxypens": 0, "grenades": 0, "t": 5.0},
    "telemetry.json": {"passphrase": "made-up"},
}
LOADED = dict(OLD["settings.json"], alerts=dict(OLD["settings.json"]["alerts"], hit={"on": True}))      # what is read of it: settings.split_hit


def old_file(d, name):
    p = d / name
    p.write_text(json.dumps(OLD[name], indent=1 if name == "settings.json" else None), encoding="utf-8")
    return p


# how each owner reads and changes its file
def kept_by(d, name):
    """(what the owner shows, a change that saves) for the file `name` in folder d."""
    p = d / name
    if name == "settings.json":
        o = Settings(d)
        return o.get, lambda: o.update({"sound": True})
    if name == "hangar.json":
        o = hangar.Hangar(p)
        return lambda: (o.ready(), o.ships)[1], lambda: o.feed(5000.0, "ANVL_Arrow")
    if name == "deaths.json":
        o = deaths.DeathLog(p)

        def die():
            o.feed({"fields": {"6.1.1.2": 100, "6.1.1.1": 100}, "events": []}, now=50.0)
            o.feed({"fields": {"6.1.1.2": 100}, "events": []}, now=51.0)
        return lambda: o.recs, die
    if name == "shards.json":
        o = shards.ShardHistory(p)
        return lambda: (o.view(), o.recs)[1], lambda: o.merge([dict(OLD[name]["connections"][0], id="b")])
    if name == "refinery.json":
        o = industry.Industry(p)
        return lambda: (o.view(), o.orders)[1], lambda: o.add_order("Iron", "HUR-L1", 5)
    if name == "telemetry.json":
        o = passphrase.Passphrase(p)
        return o.get, lambda: o.set("another")
    o = gamelog.standard_file(p)
    return lambda: o.load(), lambda: gamelog.write_standard(o, dict(OLD[name], medpens=9))


def test_files_from_v076_load_and_are_not_touched_by_loading():
    for name in OLD:
        d = folder()
        p = old_file(d, name)
        before = p.read_bytes()
        got = kept_by(d, name)[0]()
        want = {"settings.json": LOADED, "hangar.json": {"AEGS_Gladius": SHIP}, "deaths.json": OLD["deaths.json"]["deaths"], "shards.json": OLD["shards.json"]["connections"],
                "refinery.json": OLD["refinery.json"]["orders"], "loadout.json": OLD[name], "telemetry.json": "made-up"}[name]
        assert got == want, name
        assert p.read_bytes() == before and names(d) == [name]


def test_a_missing_file_starts_empty_and_is_made_by_the_first_save():
    for name in OLD:
        d = folder()
        got, change = kept_by(d, name)
        assert not got() and names(d) == []
        change()
        assert names(d) == [name], name


def test_an_unreadable_file_is_neither_written_nor_moved_and_nothing_is_lost():
    if sys.platform != "win32":
        print("skipped: file locks need Windows")
        return
    for name in OLD:
        d = folder()
        p = old_file(d, name)
        before = p.read_bytes()
        with held(p):
            got, change = kept_by(d, name)
            assert not got() or name == "settings.json", name
            with contextlib.suppress(OSError):
                change()
            assert names(d) == [name], (name, names(d))
        assert p.read_bytes() == before, name
        time.sleep(0.05)
        got()
        with contextlib.suppress(OSError):
            change()
        text = p.read_text(encoding="utf-8")
        assert names(d) == [name], (name, names(d))
        if name not in ("loadout.json", "telemetry.json"):                   # those two hold one thing, and the player replaced it
            for part in {"settings.json": ('"1.1"', '"lan": true', '"alerts"'), "hangar.json": ('"mine"', "210.4", "ANVL_Arrow", "MISC_Prospector"), "deaths.json": ("5000",),
                         "shards.json": ('"a"', '"b"', "old.log:5"), "refinery.json": ("Gold", "Iron")}[name]:
                assert part in text, (name, part)


def test_a_damaged_file_is_kept_and_an_older_copy_is_never_replaced():
    for name in OLD:
        for i, junk in enumerate((b"", b"\0" * 40, b"{not json", b"[1, 2]", b"\xff\xfe\x00")):
            d = folder()
            p = d / name
            p.write_bytes(junk)
            (d / (name + ".bad")).write_bytes(b"an older one")
            got, change = kept_by(d, name)
            assert not got(), (name, junk)
            assert (d / (name + ".bad")).read_bytes() == b"an older one" and (d / (name + ".bad-2")).read_bytes() == junk, (name, junk)
            change()
            assert p.exists() and (name == "telemetry.json" or (d / (name + ".bad-2")).read_bytes() == junk)
            if name == "telemetry.json":                                     # a damaged copy may still hold the old secret
                assert names(d) == [name]


def test_a_damaged_file_that_cannot_be_set_aside_is_not_overwritten():
    d = folder()
    p = d / "settings.json"
    p.write_bytes(b"{not json")
    real = os.rename

    def refuse(a, b):
        raise PermissionError("in use")
    os.rename = refuse
    try:
        s = Settings(d)
        raises(OSError, s.update, {"pins": []})
    finally:
        os.rename = real
    assert p.read_bytes() == b"{not json" and names(d) == ["settings.json"]
    raises(OSError, s.update, {"pins": []})                                  # set aside now; this change was made without the settings in view
    assert (d / "settings.json.bad").read_bytes() == b"{not json" and s.update({"pins": []}) == 1


def test_a_failure_at_any_step_of_a_save_keeps_the_old_file():
    p = folder() / "a.json"
    store.write_file(p, b"old")
    for step in ("fsync", "replace"):
        real = getattr(os, step)

        def fail(*a):
            raise OSError(28, "disk full")
        setattr(os, step, fail)
        try:
            raises(OSError, store.write_file, p, b"new")
        finally:
            setattr(os, step, real)
        assert p.read_bytes() == b"old" and names(p.parent) == ["a.json"], step
    raises(ValueError, store.write_file, p, b"new", before=lambda: (_ for _ in ()).throw(ValueError()))
    assert p.read_bytes() == b"old" and names(p.parent) == ["a.json"]


def test_a_crash_halfway_through_a_save_keeps_the_old_file():
    d = folder()
    p = old_file(d, "settings.json")
    before = p.read_bytes()
    code = ("import os, sys; sys.path.insert(0, sys.argv[1])\n"
            "from cockpit.settings import Settings\n"
            "s = Settings(sys.argv[2])\n"
            "os.replace = lambda a, b: os._exit(7)\n"
            "s.update({'pins': []})\n")
    assert subprocess.run([sys.executable, "-c", code, ROOT, str(d)], timeout=60).returncode == 7
    assert p.read_bytes() == before and names(d) == ["settings.json", "settings.json.tmp"]
    s = Settings(d)
    assert s.get() == LOADED and s.update({"sound": True}) == 1 and names(d) == ["settings.json"]


def test_the_new_content_is_flushed_before_the_old_file_goes():
    p, steps = folder() / "a.json", []
    real = os.fsync, os.replace
    os.fsync, os.replace = lambda fd: steps.append("flush") or real[0](fd), lambda a, b: steps.append("swap") or real[1](a, b)
    try:
        store.write_file(p, b"x")
    finally:
        os.fsync, os.replace = real
    assert steps == ["flush", "swap"]


def test_the_page_is_not_told_that_unreadable_settings_are_empty():
    import urllib.error
    import urllib.request
    if sys.platform != "win32":
        print("skipped: file locks need Windows")
        return
    d = folder()
    p = old_file(d, "settings.json")
    with held(p):
        s = Settings(d)
        srv = make_server("127.0.0.1", 0, State(), s)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d/api/settings" % srv.server_address[1]
        try:
            assert raises(urllib.error.HTTPError, urllib.request.urlopen, url, timeout=5).code == 503
            assert raises(urllib.error.HTTPError, urllib.request.urlopen, urllib.request.Request(url, data=b'{"pins": []}'), timeout=5).code == 503
        except BaseException:
            srv.shutdown()
            srv.server_close()
            raise
    try:
        assert json.loads(urllib.request.urlopen(url, timeout=5).read()) == LOADED
    finally:
        srv.shutdown()
        srv.server_close()


def test_settings_are_in_place_before_the_file_counts_as_readable():
    s, seen = Settings(folder()), []
    s.file.blocked, s.data = True, {}
    s.path.write_text('{"pins": ["a"], "hit_split": true}', encoding="utf-8")
    real = s.file.parse
    s.file.parse = lambda d: seen.append(s.file.blocked) or real(d)
    take = s.file.on_open
    s.file.on_open = lambda got: take(got) or seen.append((s.file.blocked, dict(s.data)))
    assert s.ready() and seen == [True, (True, {"pins": ["a"]})]


def test_a_loadout_request_waits_until_the_saved_one_can_be_read():
    if sys.platform != "win32":
        print("skipped: file locks need Windows")
        return
    d = folder()
    p = old_file(d, "loadout.json")
    (d / "Game.log").write_text("", encoding="utf-8")
    state, stop, requests = State(), threading.Event(), queue.SimpleQueue()
    th = threading.Thread(target=gamelog.run, args=(str(d / "Game.log"), state, stop), kwargs={"loadout": requests, "loadout_file": p}, daemon=True)
    with held(p):
        requests.put("clear")
        th.start()
        time.sleep(0.5)
        assert p.exists() and not requests.empty()
    assert until(lambda: not p.exists() and requests.empty())
    stop.set()
    th.join(5)


# ---------------------------------------------------------------- the window settings
def clean(raw):
    hud = raw.get("hud") if isinstance(raw.get("hud"), dict) else {}
    return {"w": raw.get("w", 1300), "pop": dict(raw.get("pop") or {}), "hud": {"on": False, "scale": 1.0, **hud}, "update": {"auto": True, "skip": "", **(raw.get("update") or {})}}


def test_changes_from_many_threads_are_all_kept_and_saves_never_overlap():
    p = folder() / "window.json"
    w = WindowSettings(p, clean, delay=0.001)
    inside, overlaps, saves, real = [], [], [], w.file.save

    def save(data):
        if inside:
            overlaps.append(1)
        inside.append(1)
        time.sleep(0.002)
        real(data)
        inside.pop()
        saves.append(1)
    w.file.save = save

    def work(n):
        for i in range(40):
            w.change(lambda d: d.update(hud=dict(d["hud"], **{"t%d" % n: i, "sum": d["hud"].get("sum", 0) + 1})))
            w.change(lambda d: d.update(pop=dict(d["pop"], **{"p%d_%d" % (n, i): i})))
    threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
    savers = [threading.Thread(target=lambda: [w.save() for _ in range(20)]) for _ in range(3)]
    for t in threads + savers:
        t.start()
    for t in threads + savers:
        t.join(60)
    w.close()
    got = json.loads(p.read_text(encoding="utf-8"))
    assert got["hud"]["sum"] == 320 and len(got["pop"]) == 320 and all(got["hud"]["t%d" % n] == 39 for n in range(8))
    assert saves and not overlaps and w.timer is None and names(p.parent) == ["window.json"]


def test_window_settings_are_written_once_things_settle_and_at_quit():
    p = folder() / "window.json"
    w = WindowSettings(p, clean, delay=0.05)
    w.close()
    assert not p.exists()                                                     # nothing changed, nothing written
    w.change(w=900)
    assert not p.exists() and until(p.exists) and json.loads(p.read_text())["w"] == 900
    w.change(w=901)
    w.close()
    assert json.loads(p.read_text())["w"] == 901


def test_unreadable_window_settings_come_back_with_the_changes_made_since():
    if sys.platform != "win32":
        print("skipped: file locks need Windows")
        return
    p = folder() / "window.json"
    p.write_text(json.dumps({"w": 1000, "pop": {"a": {"x": 5, "opacity": 0.6}}, "hud": {"on": True, "scale": 2.0}, "update": {"auto": False, "skip": "1.2.3"}}), encoding="utf-8")
    before = p.read_bytes()
    with held(p):
        w = WindowSettings(p, clean, parts=("update",), delay=0.01, seed=lambda before, now: before["pop"].setdefault("a", {"x": 0, "opacity": 1.0}))
        part = w.data["update"]                                               # the updater holds on to this one
        assert w.data["w"] == 1300 and part["auto"] is True
        w.change(lambda d: d.update(hud=dict(d["hud"], scale=1.5)))
        w.change(lambda d: d.update(pop={"a": {"x": 77, "opacity": 1.0}}))      # moved: a full entry made from the defaults
        part["skip"] = "9.9.9"
        w.change()
        time.sleep(0.1)
        assert w.dirty
    assert p.read_bytes() == before or not w.dirty
    assert until(lambda: not w.dirty)
    want = {"w": 1000, "pop": {"a": {"x": 77, "opacity": 0.6}}, "hud": {"on": True, "scale": 1.5}, "update": {"auto": False, "skip": "9.9.9"}}
    assert w.data == want and json.loads(p.read_text()) == want and w.data["update"] is part
    w.close()


def test_a_damaged_window_file_is_kept_and_a_failed_save_is_tried_again():
    d = folder()
    p = d / "window.json"
    p.write_bytes(b'{"w": 1')
    w = WindowSettings(p, clean, delay=0.01)
    assert w.data["w"] == 1300 and (d / "window.json.bad").read_bytes() == b'{"w": 1'
    real, left = os.fsync, [2]

    def full(fd):
        if left[0]:
            left[0] -= 1
            raise OSError(28, "disk full")
        real(fd)
    os.fsync = full
    try:
        w.change(w=950)
        assert until(lambda: not w.dirty)
    finally:
        os.fsync = real
    assert json.loads(p.read_text())["w"] == 950
    w.close()


# ---------------------------------------------------------------- quitting
def test_hangar_time_and_records_are_saved_when_the_app_quits():
    p = folder() / "hangar.json"
    h, state, stop = hangar.Hangar(p), State(), threading.Event()
    flying = {"3.2.2": "AEGS_Gladius_967467874913", "6.2.2": 1}
    h.frame(flying, 1000.0)
    for i in range(1, 21):
        h.frame(dict(flying, **{hangar.SPEED: 100.0 + i}), 1000.0 + i)
    assert hangar.Hangar(p).ships["AEGS_Gladius"]["secs"] == 0.0              # the start was saved, the minute since not yet
    th = threading.Thread(target=hangar.run, args=(state, h, stop), daemon=True)
    th.start()
    stop.set()
    state.set_status(False, "stopped")
    th.join(5)
    rec = hangar.Hangar(p).ships["AEGS_Gladius"]
    assert rec["secs"] == 20.0 and rec["longest"] == 20.0 and rec["vmax"] == 120.0 and rec["count"] == 1
    before = p.stat().st_mtime_ns
    h.flush()
    assert p.stat().st_mtime_ns == before                                     # nothing new: not written again


def test_the_hangar_waits_for_its_file_before_it_counts():
    if sys.platform != "win32":
        print("skipped: file locks need Windows")
        return
    d = folder()
    p = old_file(d, "hangar.json")
    state, stop = State(), threading.Event()
    state.set_status(True, "streaming")
    state.update({"3.2.2": "ANVL_Arrow_967467874913", "6.2.2": 1})
    with held(p):
        h = hangar.Hangar(p)
        th = threading.Thread(target=hangar.run, args=(state, h, stop), daemon=True)
        th.start()
        time.sleep(0.1)
        assert h.ships == {} and h.view()["error"]
    assert until(lambda: len(h.ships) == 2) and h.ships["AEGS_Gladius"] == SHIP and h.view()["error"] is None
    stop.set()
    state.set_status(False, "stopped")
    th.join(5)


def _injured(d):
    """A made-up log with two injuries, an old and a newer one."""
    line = ('<2026-12-02T00:%s:00.000Z> [Notice] <SHUDEvent_OnNotification> Added notification "Severe Injury Detected - %s - Tier 1 Treatment Required : " [7] '
            'to queue. New queue size: 1, MissionId: [00000000-0000-0000-0000-000000000000], ObjectiveId: [] [Team_X]\n')
    path = d / "Game.log"
    path.write_text("<2026-12-02T00:47:48.204Z> Log started on Wed Dec  2 00:47:48 2026\n" + line % ("48", "Torso") + line % ("50", "Head"), encoding="utf-8")
    return path, gamelog.parse_line(line % ("49", "Torso"))["t"]


def _reader(log, saved, clear=None):
    state, stop = State(), threading.Event()
    th = threading.Thread(target=gamelog.run, args=(str(log), state, stop), kwargs={"cleared_file": saved, "clear": clear}, daemon=True)
    th.start()

    def parts():
        fps = state.snapshot()["game"].get("fps")
        return None if fps is None else sorted(i["part"] for i in fps["injuries"])

    def end():
        stop.set()
        th.join(5)
    return parts, end


def test_cleared_injuries_stay_cleared_when_their_file_was_locked_at_the_start():
    if sys.platform != "win32":
        print("skipped: file locks need Windows")
        return
    d = folder()
    log, between = _injured(d)
    saved = d / "injuries_cleared.txt"
    saved.write_text(str(between), encoding="utf-8")
    with held(saved):
        parts, end = _reader(log, saved)
        try:
            assert until(lambda: parts() == ["Head", "Torso"])            # nobody can know yet which ones were cleared
        except BaseException:
            end()
            raise
    try:
        assert until(lambda: parts() == ["Head"])                         # the newer one stays
        assert float(saved.read_text(encoding="utf-8")) == between
    finally:
        end()


def test_clearing_injuries_while_their_file_is_locked_is_saved_later():
    if sys.platform != "win32":
        print("skipped: file locks need Windows")
        return
    d = folder()
    log, between = _injured(d)
    saved, clear = d / "injuries_cleared.txt", threading.Event()
    saved.write_text(str(between), encoding="utf-8")
    with held(saved):
        parts, end = _reader(log, saved, clear)
        try:
            assert until(lambda: parts() == ["Head", "Torso"])
            clear.set()
            assert until(lambda: parts() == [])
        except BaseException:
            end()
            raise
    try:
        assert until(lambda: float(saved.read_text(encoding="utf-8")) > between)
        assert parts() == []                                              # the older time in the file did not bring any back
    finally:
        end()
    parts, end = _reader(log, saved)                                      # and after a restart
    try:
        assert until(lambda: parts() == [])
    finally:
        end()


def test_a_log_moves_aside_at_its_limit_and_is_still_written_when_it_cannot():
    p = pathlib.Path(tempfile.mkdtemp()) / "logs" / "x.log"
    store.append(p, "a" * 20 + "\n", 10)
    store.append(p, "b\n", 10)
    assert p.read_text() == "b\n" and p.with_name("x.log.1").read_text().startswith("aaa")
    p.with_name("x.log.1").unlink()
    p.with_name("x.log.1").mkdir()                                 # the old copy cannot be replaced
    store.append(p, "c" * 20 + "\n", 10)
    store.append(p, "d\n", 10)
    assert p.read_text().endswith("d\n")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

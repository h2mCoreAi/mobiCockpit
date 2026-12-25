"""Writing and restoring our own text pack (cockpit/textapply.py, rule 13a): a backup of what was there, a note that tells our file from another tool's,
Restore that only removes our file, refusal while the game runs, the background job and 'keep it current'. Everything happens in temp folders with a fake builder."""
import os
import pathlib
import sys
import tempfile
import threading
import time
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import textapply, textpack  # noqa: E402


def game(existing=None):
    root = pathlib.Path(tempfile.mkdtemp())
    with zipfile.ZipFile(root / "Data.p4k", "w") as z:
        z.writestr("Data/x.txt", b"x")
    if existing is not None:
        d = root / "Data" / "Localization" / "english"
        d.mkdir(parents=True)
        (d / "global.ini").write_bytes(existing)
    return root


def make(root, running=False, saved=None):
    store = textapply.clean_store({})
    calls = []
    store_saves = saved if saved is not None else []

    def builder(archive, options):
        calls.append((archive, dict(options)))
        return "key=TEXT\r\n", {"changed": 1, "items": 1}
    tp = textapply.TextPack(lambda: str(root), store, lambda: store_saves.append(1), running=lambda: running, builder=builder)
    return tp, store, calls


def wait(tp, tries=200):
    for _ in range(tries):
        if tp.status["state"] != "running":
            return tp.status
        time.sleep(0.02)
    raise AssertionError("never finished")


def test_write_makes_a_backup_once_and_a_note_that_identifies_our_file():
    root = game(b"original")
    note = textapply.write_pack(root, "first=1\r\n", {"items": True}, {"changed": 1}, "stamp1")
    ini = textapply.ini_path(root)
    assert ini.read_bytes() == b"first=1\r\n" and (ini.with_name("global.ini.mobicockpit-backup")).read_bytes() == b"original"
    assert textapply.file_state(root) == "ours" and note["stamp"] == "stamp1"
    textapply.write_pack(root, "second=2\r\n", {}, {}, "stamp2")
    assert ini.with_name("global.ini.mobicockpit-backup").read_bytes() == b"original"                     # the first original is kept, not our own earlier pack
    assert not list(ini.parent.glob("*.mobicockpit-tmp"))
    ini.write_bytes(b"changed by another tool")
    assert textapply.file_state(root) == "other"
    assert textapply.file_state(game()) == "none"


def test_restore_puts_the_original_back_or_removes_our_file_and_never_touches_another_tools():
    root = game(b"original")
    textapply.write_pack(root, "ours\r\n", {}, {}, "s")
    assert "before" in textapply.restore(root) and textapply.ini_path(root).read_bytes() == b"original"
    assert textapply.file_state(root) == "other" or textapply.read_note(root) is None                       # the note is gone with the pack
    fresh = game()                                                                                        # nothing was there before: restore removes our file
    textapply.write_pack(fresh, "ours\r\n", {}, {}, "s")
    assert "removed" in textapply.restore(fresh) and not textapply.ini_path(fresh).exists()
    assert textapply.restore(fresh) == "nothing to restore"
    other = game(b"someone else's")
    textapply.write_pack(other, "ours\r\n", {}, {}, "s")
    textapply.ini_path(other).write_bytes(b"another tool wrote this")
    try:
        textapply.restore(other)
        raise AssertionError("restored over another tool's file")
    except textapply.TextPackError:
        pass
    assert textapply.ini_path(other).read_bytes() == b"another tool wrote this"


def test_apply_twice_from_no_file_never_backs_up_our_own_pack():
    root = game()
    textapply.write_pack(root, "a=1\r\n", {}, {}, "s1")
    textapply.write_pack(root, "b=2\r\n", {}, {}, "s2")
    assert not textapply.ini_path(root).with_name("global.ini.mobicockpit-backup").exists()
    assert "removed" in textapply.restore(root) and not textapply.ini_path(root).exists()


def test_apply_runs_in_the_background_writes_and_adds_the_language_line_once():
    root = game(b"orig")
    saves = []
    tp, store, calls = make(root, saved=saves)
    assert tp.start("apply", {"items": False, "contract_debug": True})["state"] in ("running", "done")
    st = wait(tp)
    assert st["state"] == "done" and textapply.ini_path(root).read_bytes() == b"key=TEXT\r\n" and st["report"] == {"changed": 1, "items": 1}
    assert calls and calls[0][1]["items"] is False and calls[0][1]["contract_debug"] is True and store["options"]["items"] is False and saves
    assert (root / "user.cfg").read_text(encoding="utf-8").count("g_language") == 1
    tp.start("apply")
    wait(tp)
    assert (root / "user.cfg").read_text(encoding="utf-8").count("g_language") == 1
    snap = tp.snapshot()
    assert snap["channels"]["LIVE"]["file"] == "ours" and snap["channels"]["LIVE"]["stale"] is False


def test_preview_writes_nothing_and_everything_is_refused_while_the_game_runs():
    root = game(b"orig")
    tp, _, calls = make(root)
    tp.start("preview")
    st = wait(tp)
    assert st["state"] == "done" and st["report"]["changed"] == 1 and textapply.ini_path(root).read_bytes() == b"orig"
    busy, _, calls2 = make(root, running=True)
    for action in ("apply", "restore"):
        r = busy.start(action)
        assert r["state"] == "refused" and "running" in r["message"]
    assert not calls2 and textapply.ini_path(root).read_bytes() == b"orig"
    nofolder = textapply.TextPack(lambda: None, textapply.clean_store({}), lambda: None, running=lambda: False)
    assert nofolder.start("apply")["state"] == "refused"


def test_an_unreadable_process_list_refuses_the_write():
    import subprocess
    import sys
    root = game()
    tp = textapply.TextPack(lambda: str(root), textapply.clean_store({}), lambda: None, builder=lambda a, o: ("x=1\r\n", {}))     # the real running check
    real, platform = subprocess.run, sys.platform
    try:
        def fail(*a, **k):
            raise subprocess.TimeoutExpired("tasklist", 10)
        subprocess.run, sys.platform = fail, "win32"
        r = tp.start("apply")
    finally:
        subprocess.run, sys.platform = real, platform
    assert r["state"] == "refused" and textapply.file_state(root) == "none"


def test_a_game_that_starts_during_the_build_stops_the_write_and_errors_are_reported():
    root = game(b"orig")
    tp = textapply.TextPack(lambda: str(root), textapply.clean_store({}), lambda: None, running=lambda: threading.current_thread().name == "textpack", builder=lambda a, o: ("x=1\r\n", {}))
    tp.start("apply")
    st = wait(tp)
    assert st["state"] == "error" and "started" in st["message"] and textapply.ini_path(root).read_bytes() == b"orig"
    boom = textapply.TextPack(lambda: str(root), textapply.clean_store({}), lambda: None, running=lambda: False, builder=lambda a, o: (_ for _ in ()).throw(ValueError("bad data")))
    boom.start("apply")
    assert wait(boom)["state"] == "error" and "bad data" in boom.status["message"]


def test_keep_current_rebuilds_only_our_own_file_after_a_game_update():
    root = game(b"orig")
    tp, store, calls = make(root)
    store["keep"] = True
    assert tp.refresh_if_stale() is False                                                                # nothing of ours is there yet
    tp.start("apply")
    wait(tp)
    n = len(calls)
    assert tp.refresh_if_stale() is False and len(calls) == n                                            # the game has not been updated
    with zipfile.ZipFile(root / "Data.p4k", "a") as z:
        z.writestr("Data/more.txt", b"an update")
    assert tp.snapshot()["channels"]["LIVE"]["stale"] is True
    assert tp.refresh_if_stale() is True
    wait(tp)
    assert len(calls) == n + 1 and tp.snapshot()["channels"]["LIVE"]["stale"] is False
    store["keep"] = False
    with zipfile.ZipFile(root / "Data.p4k", "a") as z:
        z.writestr("Data/again.txt", b"another")
    assert tp.refresh_if_stale() is False                                                                # off means off


def two_channels():
    base = pathlib.Path(tempfile.mkdtemp())
    for name in ("LIVE", "PTU"):
        (base / name).mkdir()
    with zipfile.ZipFile(base / "LIVE" / "Data.p4k", "w") as z:
        z.writestr("Data/x.txt", b"x")
    return base


def test_a_left_over_channel_folder_is_skipped_and_one_channel_failing_does_not_stop_the_other():
    base = two_channels()
    tp = textapply.TextPack(lambda: str(base / "LIVE"), textapply.clean_store({}), lambda: None, running=lambda: False, builder=lambda a, o: ("x=1\r\n", {"changed": 1}))
    tp.start("apply")
    st = wait(tp)
    assert st["state"] == "done" and "(LIVE)" in st["message"] and not (base / "PTU" / "Data").exists()        # an empty PTU folder is not an error
    assert list(tp.snapshot()["channels"]) == ["LIVE"]
    with zipfile.ZipFile(base / "PTU" / "Data.p4k", "w") as z:
        z.writestr("Data/x.txt", b"x")

    def builder(archive, options):
        if "PTU" in str(archive):
            raise ValueError("unknown database version")
        return "y=2\r\n", {"changed": 2}
    tp.builder = builder
    tp.start("apply")
    st = wait(tp)
    assert st["state"] == "error" and "(LIVE)" in st["message"] and "PTU: unknown database version" in st["message"] and st["report"] == {"changed": 2}
    assert textapply.ini_path(base / "LIVE").read_bytes() == b"y=2\r\n"


def test_another_language_in_user_cfg_is_pointed_out():
    root = game()
    (root / "user.cfg").write_text("g_language = french_(france)\r\n", encoding="utf-8")
    tp, _, _ = make(root)
    tp.start("apply")
    assert "another language" in wait(tp)["message"]


def test_the_games_own_text_renames_any_file_aside_and_deletes_nothing():
    root = game(b"an older pack from another tool")
    ini = textapply.ini_path(root)
    assert textapply.file_state(root) == "other"
    msg = textapply.set_aside(root, now=lambda: 0)
    kept = list(ini.parent.glob("global.ini.mobicockpit-removed-*"))
    assert not ini.exists() and len(kept) == 1 and kept[0].name in msg and kept[0].read_bytes() == b"an older pack from another tool"
    assert textapply.set_aside(root) == "nothing to remove"
    textapply.write_pack(root, "ours\r\n", {}, {}, "s")
    textapply.set_aside(root, now=lambda: 0)                                                              # same second: the first copy is not overwritten
    assert len(list(ini.parent.glob("global.ini.mobicockpit-removed-*"))) == 2 and textapply.read_note(root) is None
    tp, _, _ = make(root)
    ini.write_bytes(b"again")
    tp.start("remove")
    assert wait(tp)["state"] == "done" and not ini.exists()
    busy, _, _ = make(root, running=True)
    ini.write_bytes(b"again")
    assert busy.start("remove")["state"] == "refused" and ini.exists()


def test_a_file_left_by_another_tool_is_replaced_and_restore_puts_it_back():
    root = game(b"their pack")
    ini = textapply.ini_path(root)
    ini.with_name("global.ini.mobicockpit-backup").write_bytes(b"the first original")                     # an older updater's backup stays the backup
    textapply.write_pack(root, "ours\r\n", {}, {}, "s")
    assert textapply.file_state(root, cached=True) == "ours" and ini.with_name("global.ini.mobicockpit-backup").read_bytes() == b"the first original"
    assert [p.read_bytes() for p in ini.parent.glob("global.ini.mobicockpit-removed-*")] == [b"their pack"]       # the newer foreign file is kept too
    ini.write_bytes(b"changed again, longer")
    assert textapply.file_state(root, cached=True) == "other"                                             # the cache notices a changed file
    textapply.write_pack(root, "ours\r\n", {}, {}, "s")
    textapply.restore(root)
    assert ini.read_bytes() == b"the first original"


def test_the_endpoint_takes_only_text_pack_requests_from_this_pc():
    import json
    import urllib.error
    import urllib.request
    from cockpit.state import State
    from cockpit.web import make_server
    seen = []
    srv = make_server("127.0.0.1", 0, State(), hooks={"textpack": lambda want: seen.append(want) or {"state": "idle"}})
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def req(body=None, headers=None):
        r = urllib.request.Request("http://127.0.0.1:%d/api/textpack" % srv.server_address[1], data=None if body is None else json.dumps(body).encode(), headers=headers or {})
        try:
            with urllib.request.urlopen(r, timeout=3) as x:
                return x.status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        assert req() == 200 and req({"action": "remove"}) == 200 and req({"keep": True, "language": False}) == 200
        for bad in ({"action": "delete"}, {"enabled": True}, {"path": "C:/x"}, {"options": {"items": "no"}}, ["apply"]):
            assert req(bad) == 400, bad
        assert req({"action": "apply"}, {"Origin": "http://evil.example"}) == 403
        assert len(seen) == 3
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_games_own_text_takes_the_old_backup_out_of_the_way_too():
    root = game(b"old original")
    ini = textapply.ini_path(root)
    textapply.write_pack(root, "ours\r\n", {}, {}, "s")
    textapply.set_aside(root, now=lambda: 0)
    assert not ini.with_name("global.ini.mobicockpit-backup").exists()
    assert sorted(p.read_bytes() for p in ini.parent.glob("global.ini.mobicockpit-removed-*")) == [b"old original", b"ours\r\n"]
    textapply.write_pack(root, "new\r\n", {}, {}, "s")
    textapply.restore(root)
    assert not ini.exists()                                                                                # nothing was there before that apply


def test_a_starstrings_file_is_never_kept_as_the_original_or_restored():
    old = b"Frontend_play_star_citizen,P=Remember: Update StarStrings if you see broken text!!!\r\n"
    root = game(old)                                                  # a StarStrings file is in the game folder
    ini = textapply.ini_path(root)
    backup = ini.with_name("global.ini.mobicockpit-backup")
    textapply.write_pack(root, "ours\r\n", {}, {}, "s")
    assert not backup.exists() and [p.read_bytes() for p in ini.parent.glob("global.ini.mobicockpit-removed-*")] == [old]

    root = game(b"ours-before")                                       # an earlier version already made it the backup
    ini = textapply.ini_path(root)
    backup = ini.with_name("global.ini.mobicockpit-backup")
    textapply.write_pack(root, "ours\r\n", {}, {}, "s")
    backup.write_bytes(old)
    assert "set aside" in textapply.restore(root) and not ini.exists() and not backup.exists()
    assert [p.read_bytes() for p in ini.parent.glob("global.ini.mobicockpit-removed-*")] == [old]

    root = game(b"hand edited")                                       # a StarStrings backup gives way to a real file
    ini = textapply.ini_path(root)
    backup = ini.with_name("global.ini.mobicockpit-backup")
    backup.write_bytes(old)
    textapply.write_pack(root, "ours\r\n", {}, {}, "s")
    assert backup.read_bytes() == b"hand edited"


def test_a_file_held_for_a_moment_is_tried_again():
    calls = []

    def held(n):
        calls.append(n)
        if len(calls) < 3:
            raise PermissionError("in use")
        return "done"
    assert textapply._patiently(held, 1, wait=0) == "done" and len(calls) == 3
    calls.clear()
    try:
        textapply._patiently(held, 1, tries=2, wait=0)
        raise AssertionError("gave no error")
    except PermissionError:
        pass


def test_stored_settings_are_made_safe():
    s = textapply.clean_store({"enabled": True, "keep": 1, "options": {"items": False, "contract_debug": True, "evil": 1}})
    assert "enabled" not in s and s["keep"] is False and s["options"]["items"] is False and s["options"]["contract_debug"] is True and "evil" not in s["options"]
    d = textapply.clean_store(None)
    assert d["keep"] is False and d["language"] is True and all(d["options"][k] for k in textpack.OPTIONS) and d["options"]["contract_debug"] is False


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

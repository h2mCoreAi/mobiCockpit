"""Writing and restoring our own text pack (cockpit/textapply.py, rule 13a): a backup of what was there, a note that tells our file from another tool's,
Restore that only removes our file, refusal while the game runs, the background job and 'keep it current'. Everything happens in temp folders with a fake builder."""
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import applog, textapply, textpack  # noqa: E402

assert applog.log                 # importing it keeps the logged failures off the console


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


CUT_OFF = """
import os, sys
sys.path.insert(0, sys.argv[1])
from cockpit import textapply
left, after, real = [int(sys.argv[3])], sys.argv[4] == "after", os.replace
def swap(a, b):
    left[0] -= 1
    if left[0] == 0 and not after:
        os._exit(7)
    real(a, b)
    if left[0] == 0:
        os._exit(7)
os.replace = swap
textapply.write_pack(sys.argv[2], "new pack\\r\\n", {}, {}, "s2")
"""


def names(root):
    return sorted(p.name[len("global.ini"):] for p in textapply.ini_path(root).parent.glob("global.ini*"))


def test_an_apply_cut_off_at_any_step_never_takes_our_pack_for_the_original():
    """The app is killed right before or after each swap of a file. Afterwards the next Apply and Restore must still end with what the player had."""
    runs = []
    for start in ("nothing", "original", "our pack", "our pack over an original"):
        for step in range(1, 5):
            for when in ("before", "after"):
                root = game(b"original" if "original" in start else None)
                if "pack" in start:
                    textapply.write_pack(root, "old pack\r\n", {}, {}, "s1")
                runs.append((start, step, when, root, subprocess.Popen([sys.executable, "-c", CUT_OFF, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), str(root), str(step), when])))
        for r in runs[-8:]:
            r[4].wait(60)
    cut = 0
    for start, step, when, root, child in runs:
        at, ini = (start, step, when), textapply.ini_path(root)
        cut += child.returncode == 7
        assert child.returncode in (0, 7), at
        backup, orig = ini.with_name("global.ini.mobicockpit-backup"), b"original" if "original" in start else None
        assert not backup.exists() or backup.read_bytes() == orig, at                                     # whole, and the player's
        if ini.exists():
            assert textapply.file_state(root) == ("other" if ini.read_bytes() == orig else "ours"), at
        else:
            assert start == "nothing", at
        if step % 2:                                                                                      # half of them: Restore at once
            try:
                textapply.restore(root)
            except textapply.TextPackError:
                assert ini.read_bytes() == orig, at
        else:
            textapply.write_pack(root, "third\r\n", {}, {}, "s3")
            assert not list(ini.parent.glob("*.tmp")), at
            textapply.restore(root)
        assert (ini.read_bytes() if ini.exists() else None) == orig, at
        assert not list(ini.parent.glob("*mobicockpit-removed*")), at                                     # no needless copies either
    assert cut >= 26


def test_a_pack_whose_apply_was_cut_off_counts_as_out_of_date():
    root = game()
    tp, store, calls = make(root)
    tp.start("apply")
    wait(tp)
    path = textapply.ini_path(root).with_name("global.ini.mobicockpit-pack.json")
    note = json.loads(path.read_text(encoding="utf-8"))
    assert "pending" not in note and "before" not in note and tp.snapshot()["channels"]["LIVE"]["stale"] is False
    path.write_text(json.dumps(dict(note, sha256="0" * 64, before=note["sha256"], pending=True)), encoding="utf-8")       # the new pack never got there
    assert textapply.file_state(root) == "ours" and tp.snapshot()["channels"]["LIVE"]["stale"] is True
    store["keep"] = True
    assert tp.refresh_if_stale() is True and wait(tp)["state"] == "done" and tp.snapshot()["channels"]["LIVE"]["stale"] is False


def test_a_failed_write_leaves_everything_as_it_was():
    for existing in (None, b"original"):
        for packed in (False, True):
            root = game(existing)
            textapply.ini_path(root).parent.mkdir(parents=True, exist_ok=True)
            if packed:
                textapply.write_pack(root, "old pack\r\n", {}, {}, "s1")
            before = {p.name: p.read_bytes() for p in textapply.ini_path(root).parent.iterdir()}
            real = os.replace

            def locked(a, b):
                if pathlib.Path(b).name == "global.ini":
                    raise OSError(5, "in use")
                real(a, b)
            for _ in range(2):
                os.replace = locked
                try:
                    textapply.write_pack(root, "new\r\n", {}, {}, "s2")
                    raise AssertionError("was written")
                except OSError:
                    pass
                finally:
                    os.replace = real
                assert {p.name: p.read_bytes() for p in textapply.ini_path(root).parent.iterdir()} == before
            try:
                textapply.write_pack(root, "new\r\n", {}, {}, "s2", running=lambda: True)                  # the game starts right before the swap
                raise AssertionError("was written")
            except textapply.TextPackError:
                pass
            assert {p.name: p.read_bytes() for p in textapply.ini_path(root).parent.iterdir()} == before


def test_a_read_only_file_is_left_alone_and_the_message_says_so():
    root = game(b"original")
    ini = textapply.ini_path(root)
    os.chmod(ini, stat.S_IREAD)
    try:
        tp, _, _ = make(root)
        tp.start("apply")
        st = wait(tp)
        assert st["state"] == "error" and "read-only" in st["message"] and names(root) == [""] and ini.read_bytes() == b"original"
    finally:
        os.chmod(ini, stat.S_IWRITE | stat.S_IREAD)


def test_a_locked_file_is_named_so_and_a_read_only_user_cfg_does_not_hide_that_the_pack_is_in():
    root = game(b"original")
    tp, _, _ = make(root)
    real = os.replace

    def locked(a, b):
        raise PermissionError(13, "x", str(b))
    os.replace = locked
    wait_, textapply._patiently.__kwdefaults__["wait"] = textapply._patiently.__kwdefaults__["wait"], 0
    try:
        tp.start("apply")
        st = wait(tp)
    finally:
        os.replace, textapply._patiently.__kwdefaults__["wait"] = real, wait_
    assert st["state"] == "error" and "locked" in st["message"] and str(root) not in st["message"] and names(root) == [""]
    cfg = root / "user.cfg"
    cfg.write_text("g_x = 1\r\n", encoding="utf-8")
    os.chmod(cfg, stat.S_IREAD)
    try:
        tp.start("apply")
        st = wait(tp)
        assert st["state"] == "done" and "written (LIVE)" in st["message"] and "no g_language" in st["message"] and textapply.file_state(root) == "ours"
    finally:
        os.chmod(cfg, stat.S_IWRITE | stat.S_IREAD)


def test_a_note_that_cannot_be_read_stops_the_write_and_a_damaged_one_is_no_proof():
    root = game()
    textapply.write_pack(root, "old pack\r\n", {}, {}, "s1")
    ini = textapply.ini_path(root)
    note = ini.with_name("global.ini.mobicockpit-pack.json")
    real, wait_ = pathlib.Path.read_bytes, textapply._patiently.__kwdefaults__["wait"]

    def refuse(self):
        if self.name == note.name:
            raise PermissionError("in use")
        return real(self)
    pathlib.Path.read_bytes, textapply._patiently.__kwdefaults__["wait"] = refuse, 0
    try:
        for act in (lambda: textapply.write_pack(root, "new\r\n", {}, {}, "s2"), lambda: textapply.restore(root)):
            try:
                act()
                raise AssertionError("went on without the note")
            except PermissionError:
                pass
    finally:
        pathlib.Path.read_bytes, textapply._patiently.__kwdefaults__["wait"] = real, wait_
    assert ini.read_bytes() == b"old pack\r\n" and names(root) == ["", ".mobicockpit-pack.json"]
    note.write_bytes(b"")                                                                                 # a power cut under an older version
    textapply.write_pack(root, "new\r\n", {}, {}, "s2")
    assert not ini.with_name("global.ini.mobicockpit-backup").exists()                                      # kept aside, not as the original
    assert [p.read_bytes() for p in ini.parent.glob("global.ini.mobicockpit-removed-*")] == [b"old pack\r\n"]
    textapply.restore(root)
    assert not ini.exists()


def test_a_job_that_cannot_start_does_not_stay_on_running():
    root = game()
    tp, _, _ = make(root)
    tp.save = lambda: (_ for _ in ()).throw(RuntimeError("no"))
    assert tp.start("apply", {})["state"] == "error"
    tp.save = lambda: None
    tp.start("apply", {})
    assert wait(tp)["state"] == "done"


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
    boom = textapply.TextPack(lambda: str(root), textapply.clean_store({}), lambda: None, running=lambda: False, builder=lambda a, o: (_ for _ in ()).throw(textapply.TextPackError("bad data")))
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
            raise textapply.TextPackError("unknown database version")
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

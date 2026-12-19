"""Writing and restoring our own text pack (cockpit/textapply.py, rule 13a): a backup of what was there, a note that tells our file from another tool's,
Restore that only removes our file, refusal while the game runs, the background job and 'keep it current'. Everything happens in temp folders with a fake builder."""
import os
import pathlib
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import starstrings, textapply, textpack  # noqa: E402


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
    store = textapply.clean_store({"enabled": True})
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
    textapply.ini_path(other).write_bytes(b"StarStrings wrote this")
    try:
        textapply.restore(other)
        raise AssertionError("restored over another tool's file")
    except starstrings.StarStringsError:
        pass
    assert textapply.ini_path(other).read_bytes() == b"StarStrings wrote this"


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
    assert snap["channels"]["LIVE"]["file"] == "ours" and snap["channels"]["LIVE"]["stale"] is False and snap["enabled"] is True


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


def test_a_game_that_starts_during_the_build_stops_the_write_and_errors_are_reported():
    root = game(b"orig")
    flips = iter([False, False, True, True, True])
    tp = textapply.TextPack(lambda: str(root), textapply.clean_store({}), lambda: None, running=lambda: next(flips, True), builder=lambda a, o: ("x=1\r\n", {}))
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
    store["enabled"] = False
    with zipfile.ZipFile(root / "Data.p4k", "a") as z:
        z.writestr("Data/again.txt", b"another")
    assert tp.refresh_if_stale() is False                                                                # off means off


def test_stored_settings_are_made_safe():
    s = textapply.clean_store({"enabled": "yes", "keep": 1, "options": {"items": False, "contract_debug": True, "evil": 1}})
    assert s["enabled"] is False and s["keep"] is False and s["options"]["items"] is False and s["options"]["contract_debug"] is True and "evil" not in s["options"]
    d = textapply.clean_store(None)
    assert d["enabled"] is False and d["language"] is True and all(d["options"][k] for k in textpack.OPTIONS) and d["options"]["contract_debug"] is False


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

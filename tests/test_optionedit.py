"""Editing the game's options (rule 2, update 2026-12-21): off by default, never while the game runs (and re-checked before the swap), only the one entry
changes (every other byte is kept), a backup before every write, restore, secrets refused, values checked, the log, and the loopback-only endpoint.
Everything happens in temp folders; no real game file is touched."""
import json
import os
import pathlib
import stat
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import test_gamesettings as tg  # noqa: E402
from cockpit import applog, gamefiles, gamesettings as gs, optionedit as oe, store  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402

assert applog.log                 # importing it keeps the logged failures off the console


class Rig:
    def __init__(self, on=True, running=False):
        self.root = tg.game_with()
        self.cfg = {"options_edit": on}
        self.run = [running]
        self.log = pathlib.Path(tempfile.mkdtemp()) / "options.log"
        self.gset = gs.GameSettings(lambda: self.root, data_dir=tempfile.mkdtemp(), running=lambda: False)
        for _ in range(80):
            if self.gset.snapshot()["defaults"]["state"] == "ready":
                break
            threading.Event().wait(0.1)
        self.ed = oe.OptionEditor(lambda: self.root, self.cfg.get, lambda d: self.cfg.update(d), lambda: self.gset.snapshot()["rows"], self.log, running=lambda: self.run[0])
        self.attr = self.root.joinpath(*gs.REL)

    def files(self):
        return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file() and p.name != "Data.p4k"}


def refused(fn, *a):
    try:
        r = fn(*a)
    except oe.EditError as e:                                                             # change() and restore() raise; act() turns that into {"ok": False, "error": ...}
        return str(e)
    raise AssertionError("was not refused: %r" % (r,))


def test_text_edits_touch_only_one_entry():
    t = '<Attributes Version="35">\r\n <Attr name="A" value="1"/>\r\n <Attr name="B" value="2"/>\r\n</Attributes>\r\n'
    new, old = oe.edit_attributes(t, "B", 'x"<y')
    assert old == "2" and new == t.replace('value="2"', "value='x\"&lt;y'") and gs.parse_attributes(new)["B"] == 'x"<y'
    new, old = oe.edit_attributes(t, "C", "9")
    assert old is None and new == t.replace("</Attributes>", ' <Attr name="C" value="9"/>\r\n</Attributes>')
    c = "g_language = english\n-- note\n  g_x=1\nlast = 2"
    assert oe.edit_cfg(c, "G_X", "5") == ("g_language = english\n-- note\n  g_x = 5\nlast = 2", "1")
    assert oe.edit_cfg(c, "new", "7")[0] == c + "\nnew = 7\n" and oe.edit_cfg("", "a", "1")[0] == "a = 1\n"


def test_off_by_default_and_never_while_the_game_runs():
    r = Rig(on=False)
    before = r.files()
    assert "switched off" in refused(r.ed.change, "attributes", "AudioMasterVolume", "0.9")
    r.cfg["options_edit"] = True
    r.run[0] = True
    assert "running" in refused(r.ed.change, "attributes", "AudioMasterVolume", "0.9")
    assert "running" in refused(r.ed.restore, "attributes")
    assert r.files() == before and not r.log.exists()                                   # nothing written, nothing logged
    r2 = Rig()
    state = iter([False, True])                                                           # the game starts between the first look and the swap
    r2.ed.running = lambda: next(state, True)
    before2 = r2.files()
    assert "started" in refused(r2.ed.change, "attributes", "AudioMasterVolume", "0.9")
    assert r2.files() == before2                                                          # no change, no stray temp file, no backup left half done... the backup copy is allowed
    assert not list(r2.root.rglob("*.tmp"))


def test_a_change_writes_one_entry_after_a_backup_and_logs_it():
    r = Rig()
    before = r.files()
    res = r.ed.change("attributes", "AudioMasterVolume", "0.9")
    assert res["ok"] and res["changed"]
    after = r.files()
    new_files = set(after) - set(before)
    assert len(new_files) == 1 and next(iter(new_files)).name.startswith("attributes.xml.mobicockpit-") and after[next(iter(new_files))] == before[r.attr]      # the backup is the old file
    old = before[r.attr].decode().replace('"AudioMasterVolume" value="0.6"', '"AudioMasterVolume" value="0.9"')
    assert after[r.attr].decode() == old                                                  # every other byte is kept
    for p in before:
        if p != r.attr:
            assert after[p] == before[p]                                                  # user.cfg and the rest untouched
    assert "AudioMasterVolume: 0.6 -> 0.9" in r.log.read_text() and "SECRET" not in r.log.read_text()
    assert r.ed.change("attributes", "AudioMasterVolume", "0.9")["changed"] is False       # the same value again: nothing written
    assert gs.parse_attributes(r.attr.read_text())["AudioMasterVolume"] == "0.9"
    new = r.ed.change("attributes", "GameTelemetryEnabled", "1")                          # an option still at its default gets a new line
    assert new["ok"] and gs.parse_attributes(r.attr.read_text())["GameTelemetryEnabled"] == "1"


def test_refusals_secrets_unknowns_bad_values():
    r = Rig()
    before = r.files()
    assert "Secrets" in refused(r.ed.change, "attributes", "GameTelemetryPassphrase", "x")
    assert "Secrets" in refused(r.ed.change, "cfg", "server.token", "x")
    assert "does not list" in refused(r.ed.change, "attributes", "NoSuchOption", "1")
    assert "number" in refused(r.ed.change, "attributes", "AudioMasterVolume", "loud")
    assert "number" in refused(r.ed.change, "attributes", "AudioMasterVolume", "nan")
    assert "cannot be used" in refused(r.ed.change, "attributes", "AudioMasterVolume", "1\n<Evil/>")
    assert "cannot be used" in refused(r.ed.change, "attributes", "AudioMasterVolume", "x" * 300)
    assert "cannot be used" in refused(r.ed.change, "somewhere", "AudioMasterVolume", "1")
    assert "cannot be used" in refused(r.ed.change, "cfg", "bad name; rm", "1")
    assert "does not list" in refused(r.ed.change, "cfg", "made_up_cvar", "1")
    assert r.files() == before


def test_cfg_change_and_restore_are_undoable():
    r = Rig()
    cfg = r.root / "user.cfg"
    orig = cfg.read_bytes()
    assert r.ed.change("cfg", "g_gsafe", "1")["ok"]
    assert gs.parse_cfg(cfg.read_text())["g_gsafe"][1] == "1" and "g_language = english" in cfg.read_text()
    assert r.ed.change("attributes", "AudioMasterVolume", "0.9")["ok"]
    view = r.ed.view()
    assert view["on"] and view["can_edit"] and {b["file"] for b in view["backups"]} == {"cfg", "attributes"}
    res = r.ed.restore("cfg")
    assert res["ok"] and cfg.read_bytes() == orig                                         # back to the file before the first change
    assert len([b for b in r.ed.backups() if b["file"] == "cfg"]) == 2                    # the restore kept the file it replaced
    assert "no backup" in refused(Rig().ed.restore, "attributes")
    assert "no backup" in refused(r.ed.restore, "cfg", "user.cfg.mobicockpit-20000101-000000.bak")


def test_encoding_bom_missing_file_and_failures_keep_every_other_byte():
    r = Rig()
    cfg = r.root / "user.cfg"
    cfg.write_bytes(b"-- caf\xe9\ng_gsafe = 0\n")                                   # not UTF-8: refused, never rewritten with replacement characters
    before = r.files()
    assert "UTF-8" in refused(r.ed.change, "cfg", "g_gsafe", "1") and r.files() == before
    cfg.write_bytes(b"\xef\xbb\xbfg_gsafe = 0\n")
    assert r.ed.change("cfg", "g_gsafe", "1")["ok"] and cfg.read_bytes() == b"\xef\xbb\xbfg_gsafe = 1\n"       # the BOM is kept
    t = '<Attributes>\n <Attr name="A" value="1"/>\n</Attributes>\n'
    new, _ = oe.edit_attributes(t.replace('value="1"', 'value="a>b"'), "A", "z")
    assert 'value="z"' in new and gs.parse_attributes(new)["A"] == "z"                    # a > inside a value does not cut the tag
    r.attr.unlink()
    assert "does not exist" in refused(r.ed.change, "attributes", "AudioMasterVolume", "0.9")
    r2 = Rig()
    r2.ed.change("attributes", "AudioMasterVolume", "0.8")                                 # an earlier edit, with its backup
    after1 = r2.attr.read_bytes()
    real = os.replace
    try:
        def boom(a, b):
            raise PermissionError(13, "in use")
        oe.os.replace = boom
        assert "locked" in refused(r2.ed.change, "attributes", "AudioMasterVolume", "0.7")
    finally:
        oe.os.replace = real
    assert r2.attr.read_bytes() == after1 and not list(r2.root.rglob("*.tmp"))             # the earlier edit was NOT rolled back, no temp file left


def broken(rig, writes=(), reads=(), kind=None):
    """Make the n-th swaps onto the options files fail (writes), or the n-th reads of them return something else (reads). Returns the undo."""
    real, count = (os.replace, pathlib.Path.read_bytes), {"w": 0, "r": 0}
    targets = {rig.attr.name, "user.cfg"}

    def replace(a, b):
        if pathlib.Path(b).name in targets:
            count["w"] += 1
            if count["w"] in writes:
                raise kind or OSError(5, "refused")
        real[0](a, b)

    def read(self):
        got = real[1](self)
        if self.name in targets and count["w"]:                                            # only after the first swap: the read-back
            count["r"] += 1
            if count["r"] in reads:
                return got + b"x"
        return got

    def undo():
        os.replace, pathlib.Path.read_bytes = real
    os.replace, pathlib.Path.read_bytes = replace, read
    return undo


def test_backups_are_offered_and_restored_when_the_options_file_is_missing():
    r = Rig()
    orig = r.attr.read_bytes()
    r.ed.change("attributes", "AudioMasterVolume", "0.9")
    r.attr.unlink()
    view = r.ed.view()
    assert [b["file"] for b in view["backups"]] == ["attributes"]
    assert "restore a backup" in refused(r.ed.change, "attributes", "AudioMasterVolume", "0.8")
    r.run[0] = True
    assert "running" in refused(r.ed.restore, "attributes") and not r.attr.exists()
    r.run[0] = False
    res = r.ed.restore("attributes")
    assert res["ok"] and r.attr.read_bytes() == orig and res["note"] == "Restored." and len(r.ed.backups()) == 1
    assert Rig().ed.view()["backups"] == []


def test_a_file_that_reads_back_wrong_is_put_back_and_the_message_is_true():
    r = Rig()
    orig = r.attr.read_bytes()
    undo = broken(r, reads=(1,))
    try:
        said = refused(r.ed.change, "attributes", "AudioMasterVolume", "0.9")
    finally:
        undo()
    bak = r.ed.backups()[0]["name"]
    assert "was put back" in said and bak in said and r.attr.read_bytes() == orig and not r.log.exists()

    r = Rig()
    undo = broken(r, reads=(1,), writes=(2,))                                              # putting it back fails too
    try:
        said = refused(r.ed.change, "attributes", "AudioMasterVolume", "0.9")
    finally:
        undo()
    bak = r.ed.backups()[0]["name"]
    assert "NOT be put back" in said and "was put back" not in said and bak in said and r.attr.with_name(bak).read_bytes() == orig

    r = Rig()
    cfg = r.root / "user.cfg"
    cfg.unlink()                                                                           # there was no file: nothing to put back
    undo = broken(r, reads=(1,))
    try:
        said = refused(r.ed.change, "cfg", "g_gsafe", "1")
    finally:
        undo()
    assert "removed again" in said and "put back" not in said and not cfg.exists()

    r = Rig()
    state = iter([False, False, True])                                                     # the game starts right after the swap: hands off
    r.ed.running = lambda: next(state, True)
    undo = broken(r, reads=(1,))
    try:
        said = refused(r.ed.change, "attributes", "AudioMasterVolume", "0.9")
    finally:
        undo()
    assert "left as it is" in said and r.ed.backups()[0]["name"] in said and b'"AudioMasterVolume" value="0.9"' in r.attr.read_bytes()


def test_a_read_only_or_locked_file_says_so_and_failed_tries_leave_no_backup():
    r = Rig()
    before = r.files()
    os.chmod(r.attr, stat.S_IREAD)
    try:
        for _ in range(3):
            assert "read-only" in refused(r.ed.change, "attributes", "AudioMasterVolume", "0.9")
    finally:
        os.chmod(r.attr, stat.S_IREAD | stat.S_IWRITE)
    assert r.files() == before
    for kind, word in ((PermissionError(13, "x"), "locked"), (OSError(28, "x"), "disk is full")):
        for _ in range(2):
            undo = broken(r, writes=range(1, 20), kind=kind)
            wait, store.patiently.__kwdefaults__["wait"] = store.patiently.__kwdefaults__["wait"], 0
            try:
                said = refused(r.ed.change, "attributes", "AudioMasterVolume", "0.9")
            finally:
                undo()
                store.patiently.__kwdefaults__["wait"] = wait
            assert word in said and "Nothing was changed" in said and r.files() == before


def test_old_backups_are_pruned_only_after_a_write_that_worked():
    r = Rig()
    for i in range(oe.KEEP + 2):
        p = r.attr.with_name("attributes.xml.mobicockpit-20200101-0000%02d.bak" % i)
        p.write_bytes(b"<Attributes/>")
        os.chmod(p, stat.S_IREAD)                                                          # as versions up to 0.7.6 left them
    undo = broken(r, writes=(1,))
    try:
        refused(r.ed.change, "attributes", "AudioMasterVolume", "0.9")
    finally:
        undo()
    assert len(r.ed.backups()) == oe.KEEP + 2
    r.ed.change("attributes", "AudioMasterVolume", "0.9")
    left = r.ed.backups()
    assert len(left) == oe.KEEP and not left[0]["name"].startswith("attributes.xml.mobicockpit-2020")


def test_a_failed_process_list_counts_as_running():
    import subprocess
    real = subprocess.run
    try:
        def fail(*a, **k):
            raise OSError("no tasklist")
        subprocess.run = fail
        assert gamefiles.game_running_strict() is (sys.platform == "win32")
    finally:
        subprocess.run = real


def test_the_switch_and_the_endpoint_are_loopback_only_and_strict():
    r = Rig(on=False)
    class S:
        game_dir, data = r.root, tempfile.mkdtemp()
    srv = make_server("127.0.0.1", 8788, State(), setup=S(), hooks={"optionedit": r.ed.act})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:8788/api/optionedit"

    def post(body):
        req = urllib.request.Request(base, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, None
    try:
        assert json.loads(urllib.request.urlopen(base, timeout=5).read())["on"] is False
        st, d = post({"change": {"file": "attributes", "name": "AudioMasterVolume", "value": "0.9"}})
        assert st == 200 and d["ok"] is False                                              # off by default
        assert post({"set": {"options_edit": True}})[1]["on"] is True
        st, d = post({"change": {"file": "attributes", "name": "AudioMasterVolume", "value": "0.9"}})
        assert st == 200 and d["ok"] and d["changed"]
        assert post({"change": {"file": "attributes", "name": "A", "value": 1}})[0] == 400  # wrong types
        assert post({"change": {"file": "attributes", "name": "A", "value": "1"}, "set": {"options_edit": True}})[0] == 400
        assert post({"set": {"options_edit": "yes"}})[0] == 400
        assert post({"restore": {"file": "attributes", "extra": "x"}})[0] == 400
        assert json.loads(urllib.request.urlopen("http://127.0.0.1:8788/api/app", timeout=5).read())["optionedit"] is True
    finally:
        srv.shutdown()
        srv.server_close()


def test_many_backups_of_one_file_do_not_hide_the_other():
    r = Rig()
    at = lambda name, when: r.root.joinpath(*(gs.REL if name == "attributes.xml" else ("user.cfg",))).with_name("%s.mobicockpit-%s.bak" % (name, when)).write_bytes(b"x")
    at("attributes.xml", "20260101-000000")
    at("attributes.xml", "20260102-000000")
    for i in range(12):
        at("user.cfg", "20260201-0000%02d" % i)
    got = r.ed.view()["backups"]
    assert [b["when"] for b in got if b["file"] == "attributes"] == ["20260102-000000"]
    assert [b["when"][-2:] for b in got if b["file"] == "cfg"] == ["%02d" % i for i in range(11, 1, -1)]
    at("attributes.xml", "20260301-000000")
    for n in (1, 2, 10):                                                                   # several within one second: the highest number is the newest
        at("attributes.xml", "20260301-000000-%d" % n)
    assert r.ed.view()["backups"][0]["name"].endswith("-20260301-000000-10.bak")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

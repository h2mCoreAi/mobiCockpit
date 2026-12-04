r"""StarStrings updater tests (rule 13): path safety, zip planning, install with backup, hash and size checks, the user.cfg line,
the channel update and the background updater. No network and no game folder: a fake opener serves a built zip, and every write goes
to a temp folder. Run: .venv\Scripts\python tests\test_starstrings.py"""
import hashlib
import io
import json
import pathlib
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from cockpit import starstrings as ss  # noqa: E402


def make_zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


GOOD = {"Data/Localization/english/global.ini": "hello=world\n"}


class Resp:
    def __init__(self, data):
        self.b = io.BytesIO(data)

    def read(self, n=-1):
        return self.b.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake(zip_bytes, updated="2026-11-13T00:00:00Z", digest=True, host="github.com", tag_error=None, log=None):
    h = hashlib.sha256(zip_bytes).hexdigest()

    def opener(url, timeout):
        if log is not None:
            log.append(url)
        if tag_error:
            raise tag_error
        if "/releases/tags/" in url:
            asset = {"name": "StarStrings-LIVE.zip", "browser_download_url": "https://%s/x/StarStrings-LIVE.zip" % host, "updated_at": updated,
                     "size": len(zip_bytes)}
            if digest:
                asset["digest"] = "sha256:" + h
            return Resp(json.dumps({"name": "StarStrings LIVE", "assets": [asset, {"name": "other.zip"}]}).encode())
        return Resp(zip_bytes)
    return opener


def tmp():
    return pathlib.Path(tempfile.mkdtemp(prefix="ss-test-"))


def test_only_localisation_ini_files_inside_the_folder_are_allowed():
    root = tmp()
    ok = ss.safe_target(root, "Data/Localization/english/global.ini")
    assert ok == root / "Data" / "Localization" / "english" / "global.ini"
    for bad in ("Data/Localization/../../evil.ini", "../Data/Localization/x.ini", "/Data/Localization/x.ini", "C:/Data/Localization/x.ini",
                "Data\\Localization\\x.ini", "Data/Localization/english/global.exe", "Data/Other/global.ini", "Data/Localization//x.ini",
                "Data/Localization/./x.ini", "Data/Localization/x.ini\x00.txt", "", None, 5, "Bin64/StarCitizen.exe"):
        assert ss.safe_target(root, bad) is None, bad


def test_a_zip_is_planned_completely_before_anything_is_written():
    root = tmp()
    z = zipfile.ZipFile(io.BytesIO(make_zip(dict(GOOD, **{"Data/Localization/../../evil.ini": "x", "Data/notes.txt": "x", "readme.md": "x",
                                                             "Data/Localization/french_(france)/global.ini": "y"}))))
    plan = ss.plan_zip(z, root)
    assert sorted(d.relative_to(root).as_posix() for _, d in plan) == ["Data/Localization/english/global.ini", "Data/Localization/french_(france)/global.ini"]
    try:
        ss.plan_zip(zipfile.ZipFile(io.BytesIO(make_zip({"Data/Localization/english/other.ini": "x"}))), root)
        raise AssertionError("a zip without global.ini must be refused")
    except ss.StarStringsError:
        pass
    old = ss.MAX_UNPACKED
    ss.MAX_UNPACKED = 5
    try:
        ss.plan_zip(zipfile.ZipFile(io.BytesIO(make_zip(GOOD))), root)
        raise AssertionError("an oversized unpack must be refused")
    except ss.StarStringsError:
        pass
    finally:
        ss.MAX_UNPACKED = old


def test_install_swaps_files_in_keeps_one_backup_and_writes_nothing_else():
    root = tmp()
    ini = root / "Data" / "Localization" / "english" / "global.ini"
    ini.parent.mkdir(parents=True)
    ini.write_text("vanilla", encoding="utf-8")
    z = root / "a.zip"
    z.write_bytes(make_zip(dict(GOOD, **{"Data/Localization/../../evil.ini": "x", "Data/other.txt": "x"})))
    written = ss.install(z, root)
    assert written == [ini] and ini.read_text() == "hello=world\n"
    backup = ini.with_name("global.ini" + ss.BACKUP_SUFFIX)
    assert backup.read_text() == "vanilla"                                       # what was there is kept
    z.write_bytes(make_zip({"Data/Localization/english/global.ini": "second\n"}))
    ss.install(z, root)
    assert ini.read_text() == "second\n" and backup.read_text() == "vanilla"     # the first backup is never overwritten
    names = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
    assert names == ["Data/Localization/english/global.ini", "Data/Localization/english/global.ini" + ss.BACKUP_SUFFIX, "a.zip"], names
    assert not (root.parent / "evil.ini").exists() and not (root / "Data" / "other.txt").exists()
    z.write_bytes(b"not a zip")
    try:
        ss.install(z, root)
        raise AssertionError("a damaged download must be refused")
    except Exception as e:
        assert isinstance(e, (ss.StarStringsError, ss.zipfile.BadZipFile))
    assert ini.read_text() == "second\n"                                         # still intact


def test_release_metadata_is_checked_and_downloads_are_verified():
    data = make_zip(GOOD)
    a = ss.fetch_release("latest", "StarStrings-LIVE.zip", fake(data))
    assert a["url"].startswith("https://github.com/") and a["digest"] == hashlib.sha256(data).hexdigest() and a["updated_at"].startswith("2026")
    assert ss.fetch_release("latest", "StarStrings-LIVE.zip", fake(data, digest=False))["digest"] is None
    for call, why in ((lambda: ss.fetch_release("latest", "missing.zip", fake(data)), "an asset that is not there"),
                      (lambda: ss.fetch_release("latest", "StarStrings-LIVE.zip", fake(data, host="evil.example")), "a download host that is not GitHub's")):
        try:
            call()
            raise AssertionError(why)
        except ss.StarStringsError:
            pass
    dest = tmp() / "d.zip"
    assert ss.download(a, dest, fake(data)) == a["digest"] and dest.read_bytes() == data
    bad = dict(a, digest="0" * 64)
    try:
        ss.download(bad, dest, fake(data))
        raise AssertionError("a hash mismatch must be refused")
    except ss.StarStringsError:
        pass
    old = ss.MAX_ZIP
    ss.MAX_ZIP = 10
    try:
        ss.download(a, dest, fake(data))
        raise AssertionError("an oversized download must be refused")
    except ss.StarStringsError:
        pass
    finally:
        ss.MAX_ZIP = old
    for url in ("http://api.github.com/x", "https://evil.example/x", "https://github.com.evil.example/x", "file:///c:/x"):
        try:
            ss._open(url, 1)
            raise AssertionError(url)
        except ss.StarStringsError:
            pass
    h = ss._Redirects()
    try:
        h.redirect_request(None, None, 302, "", {}, "https://evil.example/x")
        raise AssertionError("a redirect off GitHub must be refused")
    except ss.StarStringsError:
        pass


def test_user_cfg_gets_one_line_and_nothing_else_changes():
    root = tmp()
    assert ss.ensure_language_line(root) is True and (root / "user.cfg").read_bytes() == b"g_language = english\r\n"
    assert ss.ensure_language_line(root) is False                                  # already there
    cfg = root / "user.cfg"
    cfg.write_text("r_width = 3840\r\ng_language = french_(france)\r\nr_height = 2160", encoding="utf-8")
    before = cfg.read_bytes()
    assert ss.ensure_language_line(root) is False and cfg.read_bytes() == before   # the player's own language is respected, nothing rewritten
    cfg.write_text("r_width = 3840", encoding="utf-8")                             # no trailing newline
    assert ss.ensure_language_line(root) is True
    assert cfg.read_bytes() == b"r_width = 3840\r\ng_language = english\r\n"


def test_channel_update_current_forced_and_failures():
    root = tmp()
    data = make_zip(GOOD)
    log = []
    r = ss.update_channel("LIVE", root, None, fake(data, log=log), tmpdir=str(tmp()))
    assert r["state"] == "updated" and "g_language" in r["message"] and r["version"].startswith("2026")
    assert (root / "Data" / "Localization" / "english" / "global.ini").exists()
    n = len(log)
    r2 = ss.update_channel("LIVE", root, r["version"], fake(data, log=log), tmpdir=str(tmp()))
    assert r2["state"] == "current" and len(log) == n + 1                           # one metadata call, no download
    r3 = ss.update_channel("LIVE", root, r["version"], fake(data, log=log), tmpdir=str(tmp()), force=True)
    assert r3["state"] == "updated"
    r4 = ss.update_channel("LIVE", tmp(), "x", fake(data, tag_error=OSError("offline")), tmpdir=str(tmp()))
    assert r4["state"] == "failed" and "offline" in r4["message"]
    r5 = ss.update_channel("LIVE", tmp(), None, fake(make_zip({"Data/Localization/english/other.ini": "x"})), tmpdir=str(tmp()))
    assert r5["state"] == "failed" and "global.ini" in r5["message"]
    r6 = ss.update_channel("LIVE", tmp(), None, fake(data), tmpdir=str(tmp()), language=False)
    assert r6["state"] == "updated" and "g_language" not in r6["message"]
    leftovers = [p for p in pathlib.Path(tempfile.gettempdir()).glob("mobicockpit-ss-*")]
    assert leftovers == []                                                          # the temp zip is always removed


def test_channels_come_from_the_folders_that_exist():
    base = tmp()
    (base / "LIVE").mkdir()
    assert ss.channel_roots(base / "LIVE") == [("LIVE", base / "LIVE")]
    (base / "PTU").mkdir()
    assert [n for n, _ in ss.channel_roots(base / "LIVE")] == ["LIVE", "PTU"]
    assert ss.channel_roots(None) == [] and ss.channel_roots(base / "nope") == []
    other = tmp()
    assert ss.channel_roots(other) == [("LIVE", other)]                             # a folder with another name is treated as the one to update


def test_updater_refuses_while_the_game_runs_runs_in_the_background_and_saves():
    base = tmp()
    (base / "LIVE").mkdir()
    data = make_zip(GOOD)
    store, saved = {}, []
    up = ss.Updater(lambda: str(base / "LIVE"), store, lambda: saved.append(dict(store)), fake(data), running=lambda: True)
    s = up.start()
    assert s["state"] == "refused" and "running" in s["message"] and not (base / "LIVE" / "Data").exists()
    up = ss.Updater(lambda: None, store, lambda: None, fake(data), running=lambda: False)
    assert up.start()["state"] == "refused" and "game folder" in up.snapshot()["message"]
    up = ss.Updater(lambda: str(base / "LIVE"), store, lambda: saved.append(dict(store)), fake(data), running=lambda: False)
    assert up.start()["state"] == "running"
    for _ in range(100):
        if up.snapshot()["state"] != "running":
            break
        time.sleep(0.05)
    s = up.snapshot()
    assert s["state"] == "done" and s["channels"]["LIVE"]["state"] == "updated" and store["LIVE"].startswith("2026") and saved
    assert s["installed"] == {"LIVE": store["LIVE"]} and s["language"] is True and s["auto"] is True      # automatic is the default
    # the game starts between channels: the rest is left alone
    (base / "PTU").mkdir()
    calls = {"n": 0}

    def running():
        calls["n"] += 1
        return calls["n"] > 2                                                       # the start check and LIVE pass; then the game "starts"
    up = ss.Updater(lambda: str(base / "LIVE"), {}, lambda: None, fake(data), running=running)
    up.start(force=True)
    for _ in range(100):
        if up.status["state"] != "running":
            break
        time.sleep(0.05)
    ch = up.status["channels"]
    assert up.status["state"] == "error" and ch["LIVE"]["state"] == "updated" and ch["PTU"]["state"] == "failed" and "started" in ch["PTU"]["message"]
    assert not (base / "PTU" / "Data").exists()                                     # PTU was never touched
    # a thread that blows up still ends in a state the page can show
    boom = ss.Updater(lambda: str(base / "LIVE"), {}, lambda: (_ for _ in ()).throw(RuntimeError("disk")), fake(data), running=lambda: False)
    boom.start()
    for _ in range(100):
        if boom.status["state"] != "running":
            break
        time.sleep(0.05)
    assert boom.status["state"] == "error" and "disk" in boom.status["message"]


def test_automatic_updates_are_on_unless_switched_off_and_saved_state_is_cleaned():
    d = ss.clean_store(None)
    assert d == {"auto": True, "language": True}                                    # a new install updates automatically
    assert ss.clean_store({"auto": False})["auto"] is False and ss.clean_store({"auto": 0})["auto"] is True   # only an explicit false switches it off
    assert ss.clean_store({"language": False})["language"] is False
    c = ss.clean_store({"LIVE": "2026-11-12T17:31:50Z", "PTU": 5, "evil": "x", "auto": "no"})
    assert c == {"LIVE": "2026-11-12T17:31:50Z", "auto": True, "language": True}   # junk and unknown keys dropped
    assert ss.clean_store({"LIVE": "x" * 500})["LIVE"] == "x" * 40
    up = ss.Updater(lambda: None, {"auto": False}, lambda: None, running=lambda: False)
    assert up.snapshot()["auto"] is False and ss.Updater(lambda: None, {}, lambda: None, running=lambda: False).snapshot()["auto"] is True


def test_the_endpoint_accepts_only_the_updater_requests_from_this_pc():
    import threading
    import urllib.error
    import urllib.request
    from cockpit.state import State
    from cockpit.web import make_server
    seen = []

    def hook(want):
        seen.append(want)
        return {"state": "idle"}
    srv = make_server("127.0.0.1", 8778, State(), hooks={"starstrings": hook})
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def req(body=None, headers=None):
        r = urllib.request.Request("http://127.0.0.1:8778/api/starstrings", data=None if body is None else json.dumps(body).encode(), headers=headers or {})
        try:
            with urllib.request.urlopen(r, timeout=3) as x:
                return x.status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        assert req() == 200 and seen == [None]
        assert req({"action": "update", "force": True}) == 200 and req({"auto": True, "language": False}) == 200
        for bad in ({"action": "delete"}, {"url": "https://evil.example/x.zip"}, {"path": "C:/x"}, ["update"], "update"):
            assert req(bad) == 400, bad
        assert req({"action": "update"}, {"Origin": "http://evil.example"}) == 403                # another website cannot start it
        assert len(seen) == 3                                                                      # only the three good calls reached the hook
    finally:
        srv.shutdown()
        srv.server_close()
    srv = make_server("127.0.0.1", 8779, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        r = urllib.request.Request("http://127.0.0.1:8779/api/starstrings", data=b"{}")
        try:
            urllib.request.urlopen(r, timeout=3)
            raise AssertionError("no hook: no endpoint")
        except urllib.error.HTTPError as e:
            assert e.code == 404
    finally:
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

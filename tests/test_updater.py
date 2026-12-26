"""In-app updater (rule 14): versions, options, every stage and its error code, the loopback-only endpoint. No network, no Velopack, no real install:
the manager, the release lookup and the clock are fakes."""
import json
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import updater  # noqa: E402


class Rel:
    def __init__(self, v):
        self.Version = v


class Info:
    def __init__(self, v):
        self.TargetFullRelease = Rel(v)


class FakeManager:
    """Stands in for velopack.UpdateManager."""
    def __init__(self, current="0.2.2", latest=None, download_error=None, apply_error=None, gate=None, partial_dir=None):
        self.current, self.latest, self.download_error, self.apply_error, self.gate, self.partial_dir = current, latest, download_error, apply_error, gate, partial_dir
        self.calls = []

    def get_current_version(self):
        return self.current

    def check_for_updates(self):
        self.calls.append("check")
        if self.gate:
            self.gate.wait(5)
        return Info(self.latest) if self.latest else None

    def download_updates(self, info, progress=None):
        self.calls.append("download")
        if progress:
            progress(50)
        if self.partial_dir:
            open(os.path.join(self.partial_dir, "mobiCockpit-0.3.0-full.partial"), "wb").write(b"x")
        if self.download_error:
            raise self.download_error
        if progress:
            progress(100)

    def wait_exit_then_apply_updates(self, info, silent=False, restart=True, restart_args=None):
        self.calls.append(("apply", info.TargetFullRelease.Version, silent, restart))
        self.restart_args = restart_args
        if self.apply_error:
            raise self.apply_error


def make(mgr=None, **kw):
    saved = []
    quit_calls = []
    store = updater.clean_store(None)
    kw.setdefault("admin", lambda: False)                                          # the build machine runs as administrator
    u = updater.Updater(store, lambda: saved.append(dict(store)), quit_app=lambda: quit_calls.append(1),
                        factory=(lambda: mgr) if mgr is not None else kw.pop("factory"), **kw)
    return u, saved, quit_calls


def wait(u):
    if u.thread:
        u.thread.join(5)
        assert not u.thread.is_alive()
    return u.snapshot()


def test_nothing_is_installed_while_this_app_runs_as_administrator():
    m = FakeManager(latest="0.3.0")
    u, saved, quits = make(m, current="0.2.2", admin=lambda: True)
    u.check()
    s = wait(u)
    assert s["state"] == "available" and s["installable"] is False and "administrator" in s["blocked"]      # it still says there is one
    assert "administrator" in u.install()["refused"]
    assert m.calls == ["check"] and not quits
    u.admin = lambda: False
    s = u.snapshot()
    assert s["installable"] is True and s["blocked"] == ""
    u.install()
    wait(u)
    assert "download" in m.calls and quits


def test_versions_compare_numbers_not_text():
    assert updater.parse_version("v0.2.10") == (0, 2, 10) and updater.parse_version("1.0.0") == (1, 0, 0)
    for bad in ("", None, "1.0", "1.0.0-beta", "a.b.c", "1.2.3.4", 5):
        assert updater.parse_version(bad) is None, bad
    assert updater.is_newer("0.2.10", "0.2.9") and updater.is_newer("0.3.0", "0.2.99") and updater.is_newer("1.0.0", "0.9.9")
    assert not updater.is_newer("0.2.2", "0.2.2") and not updater.is_newer("0.2.1", "0.2.2") and not updater.is_newer("junk", "0.2.2")


def test_saved_options_are_made_safe():
    assert updater.clean_store(None) == {"auto": True, "skip": ""}                 # automatic checking is the default
    assert updater.clean_store({"auto": False, "skip": "0.3.0"}) == {"auto": False, "skip": "0.3.0"}
    assert updater.clean_store({"auto": "no", "skip": "evil; rm"}) == {"auto": True, "skip": ""}
    assert updater.clean_store({"skip": ["0.3.0"]})["skip"] == "" and updater.clean_store("x") == {"auto": True, "skip": ""}


def test_check_finds_a_newer_version_or_says_up_to_date():
    u, _, _ = make(FakeManager(latest="0.3.0"))
    u.check()
    s = wait(u)
    assert s["state"] == "available" and s["latest"] == "0.3.0" and s["current"] == "0.2.2" and s["installable"] and s["error"] is None
    u, _, _ = make(FakeManager(latest=None))
    u.check()
    s = wait(u)
    assert s["state"] == "current" and not s["installable"]


def test_a_skipped_version_is_marked_and_options_are_saved():
    u, saved, _ = make(FakeManager(latest="0.3.0"))
    u.skip("v0.3.0")
    assert saved[-1]["skip"] == "0.3.0"
    u.check()
    assert wait(u)["skipped"] is True                                              # the page hides the banner for it
    u.store["skip"] = "0.2.9"
    assert u.snapshot()["skipped"] is False                                        # a newer one than the skipped version shows again
    for bad in ("", "latest", "1.2", "../x"):
        try:
            u.skip(bad)
            raise AssertionError("accepted " + bad)
        except ValueError:
            pass
    assert u.set_auto(False)["auto"] is False and saved[-1]["auto"] is False and u.set_auto(True)["auto"] is True


def test_a_failing_check_reports_check_failed_and_the_thread_survives():
    class Boom(FakeManager):
        def check_for_updates(self):
            raise OSError("offline")
    with tempfile.TemporaryDirectory() as d:
        log = os.path.join(d, "updater.log")
        u, _, _ = make(Boom(), log_path=log)
        u.check()
        s = wait(u)
        assert s["state"] == "error" and s["error"] == "check_failed" and s["message"] and "offline" not in s["message"]
        assert "[check_failed] OSError: offline" in open(log, encoding="utf-8").read()      # the text stays in the log on this PC
        u.check()                                                                  # and it can be tried again
        assert wait(u)["error"] == "check_failed"


def test_a_copy_that_was_not_installed_only_reports_a_newer_version():
    def not_installed():
        raise updater.NotInstalled("not properly installed")
    u, _, _ = make(factory=not_installed, notice=lambda: {"version": "0.3.0", "url": updater.RELEASES_URL}, current="0.2.2")
    u.check()
    s = wait(u)
    assert s["state"] == "notice" and s["latest"] == "0.3.0" and s["url"] == updater.RELEASES_URL and not s["installable"]
    u.install()                                                                    # and it never installs anything
    assert u.snapshot()["state"] == "notice"
    u, _, _ = make(factory=not_installed, notice=lambda: {"version": "0.2.2", "url": updater.RELEASES_URL}, current="0.2.2")
    u.check()
    assert wait(u)["state"] == "not_installed"
    def nope():
        raise OSError("offline")
    u, _, _ = make(factory=not_installed, notice=nope)
    u.check()
    assert wait(u)["error"] == "check_failed"


def test_install_is_allowed_while_the_game_runs_and_the_status_only_informs():
    game = {"on": True}
    m = FakeManager(latest="0.3.0")
    u, _, q = make(m, running=lambda: game["on"])
    u.check()
    wait(u)
    assert u.snapshot()["game_running"] is True
    assert not u.install().get("refused")                          # the update only touches the app's own folder, so the game running is no reason to wait
    game["on"] = False
    assert u.snapshot()["game_running"] is False
    wait(u)
    assert make(FakeManager(latest="0.3.0"))[0].snapshot()["game_running"] is False


def test_install_is_refused_unless_an_update_is_waiting():
    m = FakeManager(latest="0.3.0")
    u, _, q = make(m)
    s = u.install()
    assert s.get("refused") and s["state"] == "idle" and m.calls == [] and q == []
    u.check()
    wait(u)
    u.store["auto"] = True
    s = u.install()
    assert s["state"] in ("downloading", "applying") and not s.get("refused")


def test_install_downloads_then_hands_over_to_velopack_then_quits():
    with tempfile.TemporaryDirectory() as d:
        log = os.path.join(d, "updater.log")
        m = FakeManager(latest="0.3.0")
        u, _, q = make(m, log_path=log, restart_args=["--port", "8751"])
        u.check()
        wait(u)
        u.install()
        s = wait(u)
        assert m.calls == ["check", "download", ("apply", "0.3.0", True, True)]    # silent, restart; order matters
        assert m.restart_args == ["--port", "8751"]                                # the new version starts with the same arguments
        assert q == [1] and s["state"] == "applying" and s["progress"] == 100
        text = open(log, encoding="utf-8").read()
        assert "[download] start 0.3.0" in text and "[apply]" in text
        assert u.install().get("refused")                                          # a second click does not start a second install


def test_a_bad_download_is_refused_cleaned_up_and_never_applied():
    with tempfile.TemporaryDirectory() as d:
        m = FakeManager(latest="0.3.0", download_error=RuntimeError("Checksum did not match for x.partial (expected A, actual B)"), partial_dir=d)
        u, _, q = make(m, packages_dir=d)
        u.check()
        wait(u)
        u.install()
        s = wait(u)
        assert s["state"] == "error" and s["error"] == "verify_failed" and q == [] and not any(c[0] == "apply" for c in m.calls if isinstance(c, tuple))
        assert not [n for n in os.listdir(d) if n.endswith(".partial")]            # the partial file is gone
        m2 = FakeManager(latest="0.3.0", download_error=OSError("connection reset"))
        u, _, q = make(m2)
        u.check()
        wait(u)
        u.install()
        assert wait(u)["error"] == "download_failed" and q == []


def test_a_failing_apply_keeps_the_app_running():
    m = FakeManager(latest="0.3.0", apply_error=OSError("Update.exe missing"))
    u, _, q = make(m)
    u.check()
    wait(u)
    u.install()
    s = wait(u)
    assert s["state"] == "error" and s["error"] == "apply_failed" and q == []      # nobody closed the app


def test_a_second_check_while_one_runs_does_not_start_another():
    gate = threading.Event()
    m = FakeManager(latest="0.3.0", gate=gate)
    u, _, _ = make(m)
    u.check()
    s = u.check()
    assert s["state"] == "checking"
    gate.set()
    wait(u)
    assert m.calls.count("check") == 1


def test_the_log_stays_small():
    with tempfile.TemporaryDirectory() as d:
        log = os.path.join(d, "updater.log")
        u, _, _ = make(FakeManager(), log_path=log)
        for i in range(3000):
            u._log("check", "x" * 60 + str(i))
        assert os.path.getsize(log) <= updater.LOG_MAX + 200
        u2, _, _ = make(FakeManager(), log_path=os.path.join(d, "no", "such", "dir", "u.log"))
        u2._log("check", "must not raise")


def test_a_source_run_cannot_update_itself_and_the_release_lookup_is_checked():
    assert updater.installed_root() is None                                        # not a packaged exe
    try:
        updater.real_manager()
        raise AssertionError("a source run must not get a manager")
    except updater.NotInstalled:
        pass
    ok = json.dumps({"tag_name": "v0.3.0"}).encode()
    assert updater.latest_release(lambda url: ok) == {"version": "0.3.0", "url": updater.RELEASES_URL}
    for bad in (json.dumps({"tag_name": "nightly"}).encode(), json.dumps({}).encode(), b"x" * (updater.MAX_JSON + 5)):
        try:
            updater.latest_release(lambda url, b=bad: b)
            raise AssertionError("accepted a bad answer")
        except (ValueError, KeyError):
            pass
    assert updater.API_LATEST.startswith("https://api.github.com/repos/h2mCoreAi/mobiCockpit/")


def test_the_endpoint_is_for_this_pc_only_and_validates_its_input():
    import urllib.error
    import urllib.request
    from cockpit.state import State
    from cockpit.web import make_server
    seen = []

    def hook(want):
        seen.append(want)
        return {"state": "idle"}
    srv = make_server("127.0.0.1", 8780, State(), hooks={"update": hook})
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def req(path, body=None, headers=None):
        r = urllib.request.Request("http://127.0.0.1:8780" + path, data=None if body is None else json.dumps(body).encode(), headers=headers or {})
        try:
            with urllib.request.urlopen(r, timeout=3) as x:
                return x.status, x.read()
        except urllib.error.HTTPError as e:
            return e.code, b""
    try:
        assert req("/api/update")[0] == 200 and seen == [None]
        assert json.loads(req("/api/app")[1])["update"] is True
        for good in ({"action": "check"}, {"action": "install"}, {"action": "skip", "version": "0.3.0"}, {"auto": False}):
            assert req("/api/update", good)[0] == 200, good
        for bad in ({"action": "download"}, {"action": "apply"}, {"url": "https://evil.example/x"}, {"action": "skip"}, {"action": "skip", "version": 3},
                    {"auto": "yes"}, ["install"], "install", {"action": "install", "path": "C:/x"}):
            assert req("/api/update", bad)[0] == 400, bad
        assert req("/api/update", {"action": "install"}, {"Origin": "http://evil.example"})[0] == 403          # another website cannot press it
        assert len(seen) == 5                                                                                  # only the good calls reached the hook
    finally:
        srv.shutdown()
        srv.server_close()
    srv = make_server("127.0.0.1", 8781, State())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        r = urllib.request.Request("http://127.0.0.1:8781/api/update", data=b"{}")
        try:
            urllib.request.urlopen(r, timeout=3)
            raise AssertionError("no hook: no endpoint")
        except urllib.error.HTTPError as e:
            assert e.code == 404
        assert json.loads(urllib.request.urlopen("http://127.0.0.1:8781/api/app", timeout=3).read())["update"] is False
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_page_banner_only_asks_the_app_and_only_on_the_pc_itself():
    html = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cockpit", "static", "index.html"), encoding="utf-8").read()
    assert 'id="upd"' in html and "body.bare #upd" in html                         # a banner, never in a pop-out
    assert html.count('fetch("/api/update"') == 1                                  # one way to talk to the app
    import re
    actions = set(re.findall(r'upCall\(\{ action: "(\w+)"', html))
    assert actions == {"check", "install", "skip"}, actions                        # the page cannot ask for anything else
    assert "appInfo.update" in html and 'WIN === "main"' in html                  # polled only when this PC's app offers it, and only by the main window
    assert 'const fail = s.state === "error" && s.error !== "check_failed"' in html   # a failed check is silent, a failed install is not
    assert "!s.skipped" in html and "Skip this version" in html and "Later" in html
    assert 'id="setupdsec"' in html and "Check for updates automatically" in html


def test_the_test_feed_switch_only_accepts_this_pc():
    for good in ("http://127.0.0.1:8752/", "http://localhost/", "http://127.0.0.1:1/x/"):
        assert updater._LOCAL_FEED.match(good), good
    for bad in ("https://github.com/x/", "http://evil.example/", "http://127.0.0.1.evil.example/", "http://localhost.evil.example/", "ftp://127.0.0.1/", "http://user@127.0.0.1/", ""):
        assert not updater._LOCAL_FEED.match(bad), bad


def test_the_packaged_app_never_reads_the_test_feed():
    env = {updater.TEST_FEED_ENV: "http://127.0.0.1:8752/"}
    assert updater.feed_url(env) == env[updater.TEST_FEED_ENV]                     # from source: allowed
    assert updater.feed_url({updater.TEST_FEED_ENV: "https://example.com/"}) == "" and updater.feed_url({}) == ""
    had = getattr(sys, "frozen", None)
    sys.frozen = True
    try:
        assert updater.feed_url(env) == ""
    finally:
        if had is None:
            del sys.frozen
        else:
            sys.frozen = had


def test_a_folder_that_cannot_be_read_does_not_hide_the_real_download_error():
    real = os.listdir

    def denied(path):
        raise PermissionError(5, "Access is denied", path)
    m = FakeManager(latest="0.3.0", download_error=OSError("Access is denied (os error 5)"))
    with tempfile.TemporaryDirectory() as d:
        u, _, q = make(m, packages_dir=d)
        u.check()
        wait(u)
        os.listdir = denied
        try:
            u.install()
            s = wait(u)
        finally:
            os.listdir = real
        assert s["state"] == "error" and s["error"] == "download_failed" and s["message"] and q == []     # not apply_failed


def test_the_exe_version_resource_carries_the_product_name_and_the_app_version():
    import importlib.util
    spec = importlib.util.spec_from_file_location("make_version_file", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "make_version_file.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.read_version() == tuple(int(x) for x in updater.__version__.split("."))
    text = mod.build((1, 2, 3))
    assert "filevers=(1, 2, 3, 0)" in text and "StringStruct('ProductName', 'mobiCockpit')" in text and "StringStruct('ProductVersion', '1.2.3')" in text
    assert "StringStruct('OriginalFilename', 'mobiCockpit.exe')" in text and "StringStruct('CompanyName'" in text
    compile(text.replace("VSVersionInfo(", "dict(", 1).replace("FixedFileInfo(", "dict(").replace("StringFileInfo(", "list(").replace("StringTable(", "tuple(").replace("StringStruct(", "tuple(").replace("VarFileInfo(", "list(").replace("VarStruct(", "tuple("), "v", "eval")      # parses as Python


def _vt_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("vt_report", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "vt_report.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_virustotal_report_waits_for_the_analysis_and_never_fails_the_build():
    vt = _vt_module()
    ready = {"data": {"attributes": {"last_analysis_stats": {"malicious": 0, "suspicious": 0, "undetected": 60, "harmless": 0}}}}
    answers = [None, {"data": {"attributes": {"last_analysis_stats": {"malicious": 0, "undetected": 0}}}}, ready]      # not found, no engines yet, done
    calls, naps = [], []

    def fetch(sha, key):
        calls.append((sha, key))
        return answers.pop(0)
    now = [0.0]
    got = vt.wait_for_verdict("ab" * 32, "K", minutes=15, interval=45, fetch=fetch, sleep=lambda s: (naps.append(s), now.__setitem__(0, now[0] + s)), clock=lambda: now[0])
    assert got["undetected"] == 60 and len(calls) == 3 and naps == [45, 45] and calls[0] == ("ab" * 32, "K")
    never = vt.wait_for_verdict("cd" * 32, "K", minutes=1, interval=45, fetch=lambda s, k: None, sleep=lambda s: now.__setitem__(0, now[0] + s), clock=lambda: now[0])
    assert never is None                                                                                       # gives up quietly
    assert vt.wait_for_verdict("ef" * 32, "K", minutes=0, fetch=lambda s, k: (_ for _ in ()).throw(OSError("net")), sleep=lambda s: None) is None


def test_the_virustotal_report_flags_a_detection_with_an_annotation_and_writes_notes():
    vt = _vt_module()
    flagged = {"data": {"attributes": {"last_analysis_stats": {"malicious": 2, "suspicious": 0, "undetected": 58, "harmless": 0}}}}
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "Setup.exe")
        open(f, "wb").write(b"abc")
        notes, summary, lines = os.path.join(d, "n.md"), os.path.join(d, "s.md"), []
        rc = vt.main(["--notes", notes, "--wait", "0", f], env={"VT_API_KEY": "K", "GITHUB_STEP_SUMMARY": summary}, out=lines.append,
                     fetch=lambda s, k: flagged, sleep=lambda s: None)
        text = open(notes, encoding="utf-8").read()
        assert rc == 0 and "2 malicious" in text and "FLAGGED" in text and vt.sha256_of(f) in text and "::warning::" in " ".join(lines)
        assert "VirusTotal" in open(summary, encoding="utf-8").read()
        quiet = []
        assert vt.main([f], env={}, out=quiet.append) == 0 and "skipped" in quiet[0]                              # no key: skipped, not failed


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

"""tools/dev.py: the helper the sessions and subagents share (plain asserts). Starts no server and runs no other test."""
import contextlib
import io
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, os.path.join(str(ROOT), "tools"))
import dev  # noqa: E402
import look  # noqa: E402


def test_names_are_picked_in_any_spelling_and_a_typo_is_reported():
    files = [pathlib.Path("tests/test_hud.py"), pathlib.Path("tests/test_docs.py")]
    assert dev.pick([], files) == (files, [])
    assert dev.pick(["hud", "tests\\test_docs.py", "test_hud"], files) == (files, [])
    assert dev.pick(["hudd"], files) == ([], ["hudd"])


def test_files_that_share_a_port_or_the_screen_never_overlap():
    need = {f.name: dev.resources(f) for f in (ROOT / "tests").glob("test_*.py")}
    assert need["test_settings.py"] >= {"8778", "8779"}, "the ports a file names are what makes tests take turns"
    assert need["test_hud.py"] & need["test_winfx.py"] == {"screen"}
    assert not need["test_dcb.py"]
    assert not need["test_setup_guide.py"], "the owner's port is only text in tests: naming it must not make them wait"
    assert all((ROOT / "tests" / n).exists() for n in dev.SLOW)


def test_start_says_what_to_do_about_incoming_commits_and_prints_the_handoff():
    assert dev.incoming([], False) == "incoming: nothing"
    assert "pull --ff-only" in dev.incoming(["docs/ISSUES.md"], False) and "first read" not in dev.incoming(["docs/ISSUES.md"], False)
    assert "first read" in dev.incoming(["tools/dev.py"], False), "changed rules or tools are read before they are pulled"
    assert "do not pull" in dev.incoming(["tools/dev.py"], True)
    assert "unknown" in dev.incoming(None, False), "no upstream must not read as nothing new"
    many = ["tools/t%d.py" % i for i in range(12)]
    assert all(f in dev.incoming(many, False).split("first read", 1)[1] for f in many), "every changed rule or tool file is named"
    assert dev.heading("# P\n## A\nx\n## Next action (now)\ny\n## B\n", "Next action") == "## Next action (now)\ny"
    assert "missing" in dev.heading("# P\n", "Current Handoff")


def test_a_skipped_test_is_shown_and_fails_a_ci_run():
    keep = dev.ROOT, os.environ.get("CI")
    with tempfile.TemporaryDirectory() as tmp:
        (pathlib.Path(tmp) / "tests").mkdir()
        (pathlib.Path(tmp) / "tests" / "test_one.py").write_text("print('skipped: no Node on this PC')\nprint('ok')\n", encoding="utf-8")
        (pathlib.Path(tmp) / "tests" / "test_two.py").write_text("print('a skipped: b')\n", encoding="utf-8")

        def run(*names):
            with contextlib.redirect_stdout(io.StringIO()) as said:
                return dev.run_tests(names), said.getvalue()
        try:
            dev.ROOT = pathlib.Path(tmp)
            os.environ.pop("CI", None)
            code, said = run()
            assert code == 0 and "SKIP test_one.py: skipped: no Node on this PC" in said and "2 of 2 test files pass" in said and "1 skipped" in said, said
            os.environ["CI"] = "true"
            code, said = run()
            assert code == 1 and "1 skipped, which fails a CI run" in said, said
            code, said = run("two")
            assert code == 0 and "skipped" not in said, said
        finally:
            dev.ROOT = keep[0]
            os.environ.pop("CI", None)
            if keep[1] is not None:
                os.environ["CI"] = keep[1]


def test_the_mock_can_only_use_its_own_port_and_folders():
    assert dev.PORT == 8751
    for bad in (["--port", "8750"], ["--por=8750"], ["--lan"], ["--settings-dir", "x"], ["--", "--port", "8750"]):     # no way to pass app options through
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                dev.main(["mock", "start"] + bad)
        except SystemExit as e:
            assert e.code == 2, bad
        else:
            raise AssertionError(bad)
    assert dev.refuse({"lan": True}, None) and dev.refuse({"game_dir": "x"}, None)
    assert dev.refuse({"options_edit": True}, "C:/x") and not dev.refuse({"options_edit": True}, None) and not dev.refuse({"actions_on": True}, "C:/x")
    assert dev.parse_set(["actions_on=true", "n=3", "name=abc"]) == {"actions_on": True, "n": 3, "name": "abc"}


def test_map_gives_line_ranges_for_sections_and_names():
    page = "// ---- One\nfunction a() {\n}\nconst B = 1;\n// ---- Two: more\nasync function c() {}\n"
    assert dev.page_map(page) == [("section", 1, 4, "One"), ("section", 5, 6, "Two: more"),
                                  ("name", 2, 3, "a"), ("name", 4, 5, "B"), ("name", 6, 6, "c")]
    real = dev.page_map(dev.PAGE.read_text(encoding="utf-8"))
    names = {t for k, _, _, t in real if k == "name"}
    assert {"setTab", "updateFlightTab", "TABS"} <= names and sum(k == "section" for k, *_ in real) > 25


def test_doc_prints_one_section_or_only_the_matching_bullets():
    text = "## 1. A\n\nintro\n\n## 11. Got\n\n- **One** x\n  more\n- two hangar\n  tail\n\n## 12. C\nz\n"
    assert dev.section(text, "11").startswith("## 11. Got") and "## 12" not in dev.section(text, "11")
    assert dev.section(text, "9") is None
    assert dev.matching(dev.section(text, "11"), "HANGAR") == "## 11. Got\n- two hangar\n  tail"
    guide = dev.GUIDE.read_text(encoding="utf-8")
    for n in ("2", "3b", "8", "10", "11"):                       # the sections the subagent files send people to
        assert dev.section(guide, n), n


def test_the_check_log_review_flags_what_looks_wrong():
    import time
    now = time.mktime(time.strptime("2026-12-22 12:00:00", "%Y-%m-%d %H:%M:%S"))
    line = lambda at, what, text: "%s %-10s %s" % (at, what, text)                        # noqa: E731
    good = [line("2026-12-22 11:00:00", "kit", "medpens 4, oxypens 0, grenades 3, in hand None"),
            line("2026-12-22 11:01:00", "event", "died"), line("2026-12-22 11:01:01", "alert", "recap level 1 DOWN IN 2.3 s")]
    out = dev.review(good, now)
    assert "raised: recap 1" in out[0] and out[1:] == ["  nothing looks wrong"]
    bad = [line("2026-12-22 11:02:00", "weapons", "P4-AR: None spare"), line("2026-12-22 11:10:00", "event", "died"),
           line("2026-12-22 11:20:00", "druglevel", "3")]
    bad += [line("2026-12-22 11:30:%02d" % i, "combatline", "on" if i % 2 else "off") for i in range(8)]
    found = "\n".join(dev.review(bad, now))
    assert all(x in found for x in ("None spare", "no death recap", "no warning", "combatline changed 6 times")), found
    assert dev.review(good, now + 3 * 86400) == []
    swaps = [line("2026-12-22 11:40:%02d" % i, "kit", "medpens 3, oxypens 0, grenades 3, in hand %s" % ("None" if i % 2 else "P4-AR Rifle"))
             for i in range(12)]                                           # drawing and holstering
    swaps += [line("2026-12-22 11:45:%02d" % i, "alert", "damage level %d" % lv)         # two bursts of hits, each getting worse
              for i, lv in enumerate((1, 2, 0, 1, 2, 0))]
    assert dev.review(swaps, now)[1:] == ["  nothing looks wrong"]
    bounce = [line("2026-12-22 11:50:%02d" % i, "kit", "medpens %d, oxypens 0, grenades 3, in hand None" % (2 + i % 2)) for i in range(6)]
    bounce += [line("2026-12-22 11:55:%02d" % i, "alert", "damage level %d Hull %d %%" % (i % 2 == 0, 90 - i)) for i in range(6)]
    refill = [line("2026-12-22 11:35:%02d" % i, "weapons", "CQ7 Rifle: %d spare" % n) for i, n in enumerate((4, 3, 2, 1, 0, 1, 2, 3, 4))]
    assert dev.review(refill, now)[1:] == ["  nothing looks wrong"], "emptying and refilling magazines at a kiosk is play"
    found = "\n".join(dev.review(bounce, now))
    assert "kit changed 6 times" in found and "alert damage changed 6 times" in found, found


def test_look_talks_websocket_and_groups_what_it_finds():
    class Pipe:                                                # what the browser would send: a ping, then one message in two parts
        f = io.BytesIO(b"\x89\x00" + b"\x01\x05" + b'{"id"' + b"\x80\x04" + b": 7}")
    assert look.Page.read(Pipe) == {"id": 7}
    for n in (5, 300, 70000):
        out, mask = look.frame(b"x" * n, b"abcd"), b"abcd"
        size = {5: 6, 300: 8, 70000: 14}[n]
        assert out[0] == 0x81 and out[1] & 128 and len(out) == size + n
        assert bytes(b ^ mask[i & 3] for i, b in enumerate(out[size:])) == b"x" * n
    found = [("1024x768", "foot", "hidden-scroll", "div.a", "94px"), ("390x844", "foot", "hidden-scroll", "div.a", "90px"), ("390x844", "foot", "cut", "footer#bottom", "9px")]
    lines, known = look.summary(found, [("cut", "footer#bottom", ("390x844",))])
    assert known == 1 and len(lines) == 1 and "94px" in lines[0] and "1024x768 (foot), 390x844 (foot)" in lines[0]
    assert len(look.summary(found, [])[0]) == 2
    assert look.summary([("1920x1080", "foot", "cut", "footer#bottom", "9px")])[1] == 0, "known at small sizes only: at 1920 it is news"


def test_look_stops_only_its_own_mock_and_never_calls_a_failure_clean():
    keep = dev.listener, dev.mock_start, dev.mock_stop, look.run, look.edge, look.visit, look.subprocess
    did = []
    try:
        dev.mock_start, dev.mock_stop = lambda *a: did.append("start") or 0, lambda: did.append("stop")
        look.run = lambda *a: did.append("run") or 2
        with contextlib.redirect_stdout(io.StringIO()) as said:
            dev.listener = lambda: 1234                        # somebody's mock runs
            assert dev.main(["look"]) == 2 and did == ["run"]
            assert dev.main(["look", "--scene", "foot"]) == 2 and did == ["run"], "never report on another scene than the one asked for"
            dev.listener, did[:] = lambda: None, []
            assert dev.main(["look"]) == 2 and did == ["start", "run", "stop"]

            class Browser:                                     # an Edge that starts; one of the two sizes fails
                DEVNULL, pid, wait = None, 4321, lambda self: 0

                def Popen(self, args, **kw):                   # noqa: N802
                    did.append(args)
                    (pathlib.Path(next(a for a in args if a.startswith("--user-data-dir=")).split("=", 1)[1]) / "DevToolsActivePort").write_text("1")
                    return self

                def run(self, args, **kw):
                    did.append(args)

            def visit(port, base, size, tabs, shots):
                if size == "2x2":
                    raise OSError("no data")
                return []
            look.run, look.edge, look.visit, look.subprocess, did[:] = keep[3], lambda: "edge", visit, Browser(), []
            assert look.run("http://127.0.0.1:1/", "1x1,2x2") == 2
        assert "look failed: no data" in said.getvalue() and "0 layout findings" not in said.getvalue()
        assert did[-1][:3] == ["taskkill", "/PID", "4321"] and not pathlib.Path(did[0][3].split("=", 1)[1]).exists()
        look.edge = lambda: None
        with contextlib.redirect_stdout(io.StringIO()):
            assert look.run("http://127.0.0.1:1/") == 2
    finally:
        dev.listener, dev.mock_start, dev.mock_stop, look.run, look.edge, look.visit, look.subprocess = keep


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

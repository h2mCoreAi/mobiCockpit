"""tools/dev.py: the helper the sessions and subagents share (plain asserts). Starts no server and runs no other test."""
import contextlib
import io
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, os.path.join(str(ROOT), "tools"))
import dev  # noqa: E402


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
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    for n in ("2", "3b", "8", "10", "11"):                       # the sections the subagent files send people to
        assert dev.section(agents, n), n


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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

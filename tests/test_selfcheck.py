r"""`--check` (cockpit/selfcheck.py), run from source as the packaged exe runs it (plain asserts). Run: .venv\Scripts\python tests\test_selfcheck.py

The fake telemetry uses port 2943.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cockpit import selfcheck  # noqa: E402


def test_the_whole_check_passes_and_writes_its_report():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    with tempfile.TemporaryDirectory() as tmp:
        report = pathlib.Path(tmp) / "report.json"
        r = subprocess.run([sys.executable, str(ROOT / "mobicockpit_window.py"), "--check", "--report", str(report)], capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-1000:]
        got = json.loads(report.read_text(encoding="utf-8"))
    assert got["ok"] is True and got["failed"] == {}
    assert got["modules"] == sorted(p.stem for p in (ROOT / "cockpit").glob("*.py") if not p.stem.startswith("__"))


def test_one_failure_is_reported_and_the_rest_still_runs():
    ran = []

    def check_broken():
        raise ImportError("No module named 'gone'")

    def check_leaves():
        raise SystemExit("no")
    got = selfcheck.run((check_broken, check_leaves, lambda: ran.append(1)))
    assert got["ok"] is False and ran == [1] and set(got["failed"]) == {"check_broken", "check_leaves"}
    assert "No module named 'gone'" in got["failed"]["check_broken"]


def test_the_release_runs_it_on_the_finished_package():
    text = (ROOT / "tools" / "release.ps1").read_text(encoding="utf-8")
    stage = text[text.index("# ---- 5 start the finished package"):text.index("# ---- 6 the download")]
    for word in ("ZipFile", "$full", '"--check"', "WaitForExit", "ExitCode", "throw", "modules"):
        assert word in stage, word


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

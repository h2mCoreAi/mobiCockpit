r"""ESLint on the script in index.html (plain asserts): a misspelled or missing name in a rarely opened tab passes every other test.
Run: .venv\Scripts\python tests\test_page_lint.py

Needs Node and, once per clone: npm ci --ignore-scripts --prefix tools/lint. Skipped without them (which fails on GitHub).
"""
import pathlib
import re
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
LINT = ROOT / "tools" / "lint"
PAGE = ROOT / "cockpit" / "static" / "index.html"
ESLINT = LINT / "node_modules" / "eslint" / "bin" / "eslint.js"


def ready():
    if shutil.which("node") and ESLINT.exists():
        return True
    print("skipped: ESLint is not installed (npm ci --ignore-scripts --prefix tools/lint)")
    return False


def lint(script):
    r = subprocess.run([shutil.which("node"), str(ESLINT), "--stdin", "--stdin-filename", "page.js"], input=script, cwd=LINT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode in (0, 1), "ESLint did not run: " + r.stderr[-1500:]
    return r.stdout


def test_the_page_script_has_no_slips():
    if not ready():
        return
    page = PAGE.read_text(encoding="utf-8")
    found = list(re.finditer(r"<script[^>]*>(.*?)</script>", page, re.S))
    assert found
    for m in found:
        said = lint("\n" * page.count("\n", 0, m.start(1)) + m.group(1))            # the same line numbers as in index.html
        assert not said, "cockpit/static/index.html:\n" + said


def test_it_would_catch_one():
    if not ready():
        return
    said = lint("function a() { return missingName + document.title; }\n")
    assert "'missingName' is not defined" in said and "document" not in said, said


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

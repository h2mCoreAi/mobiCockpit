r"""ruff on every Python file (plain asserts): an undefined or doubled name on a rarely taken path passes every other test. Rules: ruff.toml.
Run: .venv\\Scripts\\python tests\\test_python_lint.py

Needs, once per clone: .venv\\Scripts\\python -m pip install --require-hashes -r tools/lint/requirements.txt. Skipped without it (which fails on GitHub).
"""
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def ruff(*args, text=None):
    return subprocess.run([sys.executable, "-m", "ruff", "check", "--no-cache", "--output-format", "concise", *args], input=text, cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)


def test_the_code_has_no_slips():
    if importlib.util.find_spec("ruff") is None:
        print("skipped: ruff is not installed (pip install --require-hashes -r tools/lint/requirements.txt)")
        return
    r = ruff(".")
    assert r.returncode == 0, r.stdout + r.stderr
    bad = ruff("--stdin-filename", "cockpit/x.py", "-", text="def a():\n    return missing_name\n")
    assert bad.returncode == 1 and "F821" in bad.stdout, bad.stdout + bad.stderr


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

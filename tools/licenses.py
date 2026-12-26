"""Collects the license texts that go into the package: python tools/licenses.py <package folder>  (tools/build.ps1 runs it).

Writes LICENSE.txt, THIRD_PARTY_NOTICES.md and licenses/<component>.txt. A component without a text stops the build, so a new
library in requirements-lock.txt cannot ship without its license.
"""
import importlib.metadata
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
OWN = pathlib.Path(__file__).resolve().parent / "licenses"          # texts that a library's own package does not bring along
BUILD_ONLY = {"altgraph", "pefile", "pyinstaller-hooks-contrib", "pywin32-ctypes"}      # used to build, not in the package
FILE = re.compile(r"(?i)^(licen[sc]e|copying|notice|authors)")


def locked():
    text = (ROOT / "requirements-lock.txt").read_text(encoding="utf-8")
    return re.findall(r"(?m)^([A-Za-z0-9_.-]+)==", text)


def texts(name):
    """The license files a library brings along (not those of what it carries inside), else our own copy."""
    dist = importlib.metadata.distribution(name)
    found = [f for f in dist.files or [] if f.parts[0].endswith(".dist-info") and FILE.match(f.name)]
    if found:
        return [pathlib.Path(dist.locate_file(f)).read_text(encoding="utf-8", errors="replace") for f in found]
    own = OWN / (name + ".txt")
    return [own.read_text(encoding="utf-8")] if own.exists() else []


def collect(out):
    out = pathlib.Path(out)
    (out / "licenses").mkdir(parents=True, exist_ok=True)
    python = pathlib.Path(sys.base_prefix) / "LICENSE.txt"          # also holds the terms of the libraries inside Python
    parts = {"Python": [python.read_text(encoding="utf-8", errors="replace")], "WebView2": [(OWN / "webview2.txt").read_text(encoding="utf-8")],
             "Orbitron": [(ROOT / "cockpit" / "assets" / "fonts" / "LICENSE.txt").read_text(encoding="utf-8")]}
    parts.update((n, texts(n)) for n in locked() if n.lower() not in BUILD_ONLY)
    missing = [n for n, t in parts.items() if not any(x.strip() for x in t)]
    if missing:
        raise SystemExit("no license text for: %s (add tools/licenses/<name>.txt)" % ", ".join(missing))
    for name, t in parts.items():
        (out / "licenses" / (name + ".txt")).write_text(("\n\n" + "-" * 70 + "\n\n").join(t), encoding="utf-8")
    for source, target in (("LICENSE", "LICENSE.txt"), ("THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.md")):
        (out / target).write_text((ROOT / source).read_text(encoding="utf-8"), encoding="utf-8")
    return sorted(parts)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print("licenses: " + ", ".join(collect(sys.argv[1])))

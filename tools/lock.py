"""Write requirements-lock.txt: the exact versions in this venv, each with the SHA-256 of its files on PyPI (stdlib only).

    .venv/Scripts/python tools/lock.py            after changing a requirement and testing with it; look at the diff before committing

Only files that Python on 64-bit Windows can use are listed, and a source archive only where a package has no wheel.
Install from it:  python -m pip install --require-hashes --build-constraint requirements-lock.txt -r requirements-lock.txt
"""
import json
import pathlib
import subprocess
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOCK = ROOT / "requirements-lock.txt"
HEAD = """\
# Exact versions and file hashes for the release build, the test run on GitHub and a developer's venv (Python 3.14, 64-bit Windows).
# Written by tools/lock.py from a working venv: do not edit by hand. pip refuses a file whose hash is not listed.
# Install: python -m pip install --require-hashes --build-constraint requirements-lock.txt -r requirements-lock.txt
"""


def usable(files):
    """The files a 64-bit Windows PC can install: wheels, else the source archive. `files` is PyPI's list for one version."""
    files = [f for f in files if not f.get("yanked")]
    wheels = [f for f in files if f["packagetype"] == "bdist_wheel" and f["filename"].endswith(("-any.whl", "-win_amd64.whl"))]
    return wheels or [f for f in files if f["packagetype"] == "sdist"]


def entry(name, version, files):
    hashes = sorted({f["digests"]["sha256"] for f in usable(files)})
    if not hashes:
        raise SystemExit("%s %s has no file for 64-bit Windows on PyPI" % (name, version))
    return "%s==%s" % (name, version) + "".join(" \\\n    --hash=sha256:" + h for h in hashes) + "\n"


def main():
    frozen = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True, check=True).stdout.split()
    out = []
    for line in frozen:
        name, sep, version = line.partition("==")
        if not sep:
            raise SystemExit("not a plain release from PyPI: " + line)
        with urllib.request.urlopen("https://pypi.org/pypi/%s/%s/json" % (name, version), timeout=30) as r:
            out.append(entry(name, version, json.load(r)["urls"]))
    LOCK.write_text(HEAD + "".join(out), encoding="utf-8", newline="\n")
    print("%d packages written to %s" % (len(out), LOCK.name))


if __name__ == "__main__":
    main()

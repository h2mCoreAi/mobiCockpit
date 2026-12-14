"""Release tally (AGENTS.md rule 16, as changed by the owner on 2026-12-14). Prints the tally and always exits 0.

Run it at the end of every task and after every commit:  .venv\\Scripts\\python tools\\release_check.py
Stdlib only; reads CHANGELOG.md and git, writes nothing.

Releases happen only when the owner says so; nothing becomes "due" by itself (the old triggers, two entries or seven days, are gone).
Version numbers are patch bumps only (0.6.0 -> 0.6.1); a minor or major bump happens only when the owner asks for it.
The tally lists what is waiting in the [Unreleased] section of CHANGELOG.md and the next patch version.
"""
import re
import subprocess
import sys
import time


def unreleased(changelog):
    """-> list of (is_fix, text) for the bullets under [Unreleased]."""
    m = re.search(r"^## \[Unreleased\]\s*\n(.*?)(?=^## \[|\Z)", changelog, re.S | re.M)
    if not m:
        return []
    out, fixed = [], False
    for line in m.group(1).splitlines():
        h = re.match(r"^###\s+(.*)", line)
        if h:
            fixed = h.group(1).strip().lower().startswith("fix")
        elif re.match(r"^\s*[-*]\s+\S", line):
            text = re.sub(r"^\s*[-*]\s+", "", line)
            out.append((fixed or text.lower().startswith("**fix"), text))
    return out


def next_version(current, entries=None):
    """Patch bumps only (owner, 2026-12-14); the entries no longer change the number."""
    a, b, c = (int(x) for x in current.split("."))
    return "%d.%d.%d" % (a, b, c + 1)


def decide(entries, days_since_tag):
    """-> (due, [reasons]). Never due on its own: the owner decides when to release."""
    return False, []


def _git(*args):
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def main():
    try:
        changelog = open("CHANGELOG.md", encoding="utf-8").read()
        version = re.search(r'__version__\s*=\s*"([\d.]+)"', open("cockpit/__init__.py", encoding="utf-8").read()).group(1)
    except (OSError, AttributeError) as e:
        print("release_check: run this from the project folder (%s)" % e)
        return 2
    entries = unreleased(changelog)
    tag = _git("describe", "--tags", "--abbrev=0")
    ts = _git("log", "-1", "--format=%ct", tag) if tag else ""
    days = int((time.time() - int(ts)) // 86400) if ts.isdigit() else None
    ahead = _git("rev-list", "--count", tag + "..HEAD") if tag else "?"
    dirty = bool(_git("status", "--porcelain"))
    due, why = decide(entries, days)
    print("version %s | last tag %s (%s days ago) | %s commits since | %d unreleased entries%s" % (version, tag or "none", days if days is not None else "?", ahead, len(entries), " | UNCOMMITTED CHANGES" if dirty else ""))
    for fix, text in entries:
        print("  %s %s" % ("fix " if fix else "new ", text[:100]))
    print("No release due: releases happen only when the owner says. %d entries waiting; next version would be %s (patch bump)." % (len(entries), next_version(version)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

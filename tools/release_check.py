"""Is a release due? (AGENTS.md rule 16.) Prints the tally and exits 0 when nothing is due, 10 when a release is due.

Run it at the end of every task and after every commit:  .venv\\Scripts\\python tools\\release_check.py
Stdlib only; reads CHANGELOG.md and git, writes nothing.

A release is DUE when the [Unreleased] section of CHANGELOG.md has user-visible entries and any one of these holds:
  1. FIX      an entry is a fix (listed under "### Fixed" or starting with "**Fix"): fixes ship promptly;
  2. FEATURES two or more entries have piled up (MIN_ENTRIES);
  3. AGE      the newest tag is MAX_DAYS (7) or more days old.
Docs-only work, rule changes and tests never count (they are not in [Unreleased] unless a player would notice them).
The next version is a minor bump (0.x.0) when any entry is not a fix, otherwise a patch bump (0.x.y).
"""
import re
import subprocess
import sys
import time

MIN_ENTRIES = 2
MAX_DAYS = 7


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


def next_version(current, entries):
    a, b, c = (int(x) for x in current.split("."))
    return "%d.%d.0" % (a, b + 1) if any(not f for f, _ in entries) else "%d.%d.%d" % (a, b, c + 1)


def decide(entries, days_since_tag):
    """-> (due, [reasons])."""
    if not entries:
        return False, []
    why = []
    if any(f for f, _ in entries):
        why.append("a fix is waiting")
    if len(entries) >= MIN_ENTRIES:
        why.append("%d changes have piled up (limit %d)" % (len(entries), MIN_ENTRIES))
    if days_since_tag is not None and days_since_tag >= MAX_DAYS:
        why.append("the last release is %d days old (limit %d)" % (days_since_tag, MAX_DAYS))
    return bool(why), why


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
    if due:
        print("RELEASE DUE (%s). Next version: %s. Follow AGENTS.md rule 16." % ("; ".join(why), next_version(version, entries)))
        return 10
    print("No release due.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

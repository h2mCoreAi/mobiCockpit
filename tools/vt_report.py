"""Waits for VirusTotal's verdict on release files and reports it (used by .github/workflows/build.yml, docs/SIGNPATH_PLAN.md item 7).

Usage: python tools/vt_report.py [--notes FILE] [--wait MINUTES] FILE [FILE ...]      (key in the environment variable VT_API_KEY)
The files must already have been uploaded (the workflow's upload step does that). For each file this looks the SHA-256 up at
www.virustotal.com until the analysis exists, prints the engine counts and a link, appends a Markdown table to --notes and to the
Actions job summary, and raises a warning annotation when any engine says malicious or suspicious. It never fails the build because of
a verdict (unsigned installers get false positives: it only informs; the release is published either way, owner, 2026-12-06) nor because VirusTotal is slow.
Only the one fixed host is ever contacted; the key is sent only as the x-apikey header.
"""
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

HOST = "https://www.virustotal.com"


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_file_report(sha, key, timeout=30):
    """The parsed JSON of GET /api/v3/files/<sha256>, or None while VirusTotal has no analysis for it (404)."""
    req = urllib.request.Request("%s/api/v3/files/%s" % (HOST, sha), headers={"x-apikey": key, "accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read(4_000_000))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def stats_of(report):
    """(stats dict, engines that answered) from a report, or None when the analysis has no results yet."""
    try:
        s = report["data"]["attributes"]["last_analysis_stats"]
    except (KeyError, TypeError):
        return None
    done = sum(int(s.get(k, 0)) for k in ("malicious", "suspicious", "undetected", "harmless"))
    return (s, done) if done > 0 else None


def wait_for_verdict(sha, key, minutes=15, interval=45, fetch=fetch_file_report, sleep=time.sleep, clock=time.monotonic):
    """The stats of a finished analysis, or None after `minutes` (slow queue) or on an API error."""
    end = clock() + minutes * 60
    while True:
        try:
            got = stats_of(fetch(sha, key) or {})
        except (urllib.error.URLError, OSError, ValueError):
            got = None
        if got:
            return got[0]
        if clock() >= end:
            return None
        sleep(interval)


def row(name, sha, stats):
    link = "%s/gui/file/%s" % (HOST, sha)
    if stats is None:
        return "| %s | not finished in time | [report](%s) |" % (name, link)
    bad = int(stats.get("malicious", 0)) + int(stats.get("suspicious", 0))
    return "| %s | %s malicious, %s suspicious, %s undetected, %s harmless | [report](%s) |" % (
        name, stats.get("malicious", 0), stats.get("suspicious", 0), stats.get("undetected", 0), stats.get("harmless", 0), link) + ("  FLAGGED" if bad else "")


def main(argv, env=os.environ, out=print, **kw):
    notes = None
    minutes = 15
    files = []
    it = iter(argv)
    for a in it:
        if a == "--notes":
            notes = next(it)
        elif a == "--wait":
            minutes = float(next(it))
        else:
            files.append(a)
    key = env.get("VT_API_KEY", "")
    if not files or not key:
        out("::warning::VirusTotal report skipped: no files or no VT_API_KEY")
        return 0
    lines = ["| File | VirusTotal verdict | Link |", "|---|---|---|"]
    for f in files:
        sha = sha256_of(f)
        stats = wait_for_verdict(sha, key, minutes=minutes, **kw)
        name = os.path.basename(f)
        lines.append(row(name, sha, stats))
        out("%s  sha256 %s  %s" % (name, sha, stats))
        if stats is None:
            out("::warning::VirusTotal had no finished analysis for %s yet; open the report link later" % name)
        elif int(stats.get("malicious", 0)) + int(stats.get("suspicious", 0)):
            out("::warning::VirusTotal engines flagged %s: look at the report now, the release goes out anyway (unsigned installers get false positives; withdrawing one: docs/HANDBOOK.md 3b)" % name)
    text = "\n".join(lines) + "\n"
    if notes:
        with open(notes, "a", encoding="utf-8") as fh:
            fh.write("\nVirusTotal\n\n" + text)
    if env.get("GITHUB_STEP_SUMMARY"):
        with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write("### VirusTotal\n\n" + text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

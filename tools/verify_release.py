"""Did the release reach everyone? (AGENTS.md rule 16, delivery check.)  Usage: python tools\\verify_release.py v0.4.1 [--wait MINUTES]

After the tag is pushed, CI builds, scans and publishes the release. Installed copies update from the release's feed (`releases.win.json`),
so this waits for CI, then checks that the release is published (not a draft), that the files an installed app needs are attached, and that
the feed lists the new version as a full package whose file is attached. Exit 0 = delivered, 1 = not (the reason is printed).
Needs the `gh` command line tool, signed in. Writes nothing outside a temp folder.
"""
import json
import re
import subprocess
import sys
import tempfile
import time


def gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def check_assets(version, names):
    """-> list of problems with the attached file names (empty when the release has what an install, an update and a plain zip need)."""
    need = ["mobiCockpit-win-Setup.exe", "mobiCockpit-%s-full.nupkg" % version, "releases.win.json", "mobiCockpit-%s-win64.zip" % version]
    return ["missing file: " + n for n in need if n not in names]


def check_feed(version, feed, names):
    """-> list of problems with the update feed an installed app reads. `feed` is the parsed releases.win.json."""
    assets = feed.get("Assets") if isinstance(feed, dict) else None
    if not isinstance(assets, list):
        return ["the feed has no Assets list"]
    full = [a for a in assets if a.get("Version") == version and str(a.get("Type", "")).lower() == "full"]
    if not full:
        return ["the feed does not list %s as a full package (installed apps would never see it)" % version]
    out = []
    for a in full:
        if a.get("FileName") not in names:
            out.append("the feed names %s but that file is not attached to the release" % a.get("FileName"))
    return out


def main(argv):
    if not argv or not re.match(r"^v\d+\.\d+\.\d+$", argv[0]):
        print(__doc__)
        return 2
    tag, version, wait = argv[0], argv[0][1:], 25
    if "--wait" in argv:
        wait = int(argv[argv.index("--wait") + 1])
    deadline = time.time() + wait * 60
    while True:
        code, out, err = gh("release", "view", tag, "--json", "isDraft,assets,publishedAt")
        if code == 0:
            info = json.loads(out)
            break
        rc, runs, _ = gh("run", "list", "--branch", tag, "--limit", "1", "--json", "status,conclusion,url")
        if rc == 0 and runs:
            run = json.loads(runs)
            if run and run[0].get("status") == "completed" and run[0].get("conclusion") != "success":
                print("NOT DELIVERED: the CI run for %s ended as %s: %s" % (tag, run[0].get("conclusion"), run[0].get("url")))
                return 1
        if time.time() > deadline:
            print("NOT DELIVERED: no published release for %s after %d minutes (CI may still be running or failed)." % (tag, wait))
            return 1
        time.sleep(20)
    names = [a["name"] for a in info.get("assets", [])]
    problems = []
    if info.get("isDraft"):
        problems.append("the release is still a draft")
    problems += check_assets(version, names)
    if "releases.win.json" in names:
        with tempfile.TemporaryDirectory() as d:
            code, _, err = gh("release", "download", tag, "--pattern", "releases.win.json", "--dir", d, "--clobber")
            try:
                feed = json.load(open(d + "/releases.win.json", encoding="utf-8-sig"))
                problems += check_feed(version, feed, names)
            except (OSError, ValueError):
                problems.append("could not read the update feed (%s)" % (err or "bad JSON"))
    if problems:
        print("NOT DELIVERED:")
        for p in problems:
            print("  - " + p)
        return 1
    print("DELIVERED: %s is published with %d files; the update feed lists %s, so installed copies will offer it (they check 5 s after start, hourly, and when the window returns)." % (tag, len(names), version))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

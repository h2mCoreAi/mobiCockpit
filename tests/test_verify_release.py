"""The delivery check (rule 16): what a release must contain for installed apps to receive it. No network, no gh."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import verify_release as vr  # noqa: E402

NAMES = ["mobiCockpit-win-Setup.exe", "mobiCockpit-1.2.3-full.nupkg", "mobiCockpit-1.2.3-delta.nupkg", "releases.win.json", "mobiCockpit-1.2.3-win64.zip"]
FEED = {"Assets": [{"Version": "1.2.2", "Type": "Full", "FileName": "mobiCockpit-1.2.2-full.nupkg"},
                   {"Version": "1.2.3", "Type": "Full", "FileName": "mobiCockpit-1.2.3-full.nupkg"},
                   {"Version": "1.2.3", "Type": "Delta", "FileName": "mobiCockpit-1.2.3-delta.nupkg"}]}


def test_a_complete_release_passes():
    assert vr.check_assets("1.2.3", NAMES) == []
    assert vr.check_feed("1.2.3", FEED, NAMES) == []


def test_missing_files_are_named():
    assert vr.check_assets("1.2.3", [n for n in NAMES if n != "releases.win.json"]) == ["missing file: releases.win.json"]
    assert len(vr.check_assets("1.2.3", [])) == 4
    assert vr.check_assets("1.2.4", NAMES)                                          # files of another version do not count


def test_a_feed_that_would_hide_the_update_fails():
    assert vr.check_feed("1.2.4", FEED, NAMES)                                      # the new version is not in the feed
    only_delta = {"Assets": [a for a in FEED["Assets"] if a["Type"] == "Delta"]}
    assert vr.check_feed("1.2.3", only_delta, NAMES)                                # a delta alone is not enough: a full package is required
    assert vr.check_feed("1.2.3", FEED, [n for n in NAMES if "full" not in n])      # the feed names a file that is not attached
    assert vr.check_feed("1.2.3", {}, NAMES) and vr.check_feed("1.2.3", [], NAMES)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

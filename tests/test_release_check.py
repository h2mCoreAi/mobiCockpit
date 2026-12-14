"""The release-due check (AGENTS.md rule 16): reading [Unreleased], the three triggers, the next version number. No git, no network."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import release_check as rc  # noqa: E402

LOG = """# Changelog

## [Unreleased]

- **Keybinds:** a new tab.
- **Fix:** the clock no longer drifts.

### Fixed
- Search ignored upper case.

## [0.4.0] - 2026-12-09
### Added
- **Old thing:** not counted.
"""


def test_reads_only_the_unreleased_section():
    e = rc.unreleased(LOG)
    assert [(f, t[:12]) for f, t in e] == [(False, "**Keybinds:*"), (True, "**Fix:** the"), (True, "Search ignor")]
    assert rc.unreleased("## [Unreleased]\n\n## [0.1.0] - x\n- a\n") == []
    assert rc.unreleased("no sections at all") == []


def test_a_release_is_never_due_on_its_own():
    new, fix = (False, "x"), (True, "y")
    for entries in ([], [new], [fix], [new, new, fix]):
        for days in (0, 30, None):
            assert rc.decide(entries, days) == (False, [])                    # the owner says when (2026-12-14)


def test_next_version_is_always_a_patch_bump():
    assert rc.next_version("0.4.0", [(False, "a"), (True, "b")]) == "0.4.1"
    assert rc.next_version("0.6.0") == "0.6.1"
    assert rc.next_version("0.4.9", [(False, "a")]) == "0.4.10"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

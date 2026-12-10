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


def test_when_a_release_is_due():
    new, fix = (False, "x"), (True, "y")
    assert rc.decide([], 30) == (False, [])                                   # nothing to ship, however old
    assert rc.decide([new], 1) == (False, [])                                 # one feature, fresh: wait
    assert rc.decide([fix], 0)[0] and "fix" in rc.decide([fix], 0)[1][0]      # a fix ships promptly
    assert rc.decide([new, new], 0)[0]                                        # two changes piled up
    assert rc.decide([new], rc.MAX_DAYS)[0] and not rc.decide([new], rc.MAX_DAYS - 1)[0]
    assert rc.decide([new], None) == (False, [])                              # no tag yet: age cannot trigger


def test_next_version_is_minor_for_features_and_patch_for_fixes_only():
    assert rc.next_version("0.4.0", [(False, "a"), (True, "b")]) == "0.5.0"
    assert rc.next_version("0.4.0", [(True, "b")]) == "0.4.1"
    assert rc.next_version("0.4.3", [(False, "a")]) == "0.5.0"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

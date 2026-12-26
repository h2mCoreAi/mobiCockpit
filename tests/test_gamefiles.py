r"""Game folder helpers (cockpit/gamefiles.py): the one user.cfg line, the language it names and which channel folders exist. Temp folders only.
Run: .venv\Scripts\python tests\test_gamefiles.py"""
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import gamefiles, optionedit  # noqa: E402


def tmp():
    return pathlib.Path(tempfile.mkdtemp())


def test_user_cfg_gets_one_line_and_nothing_else_changes():
    root = tmp()
    assert optionedit.ensure_language_line(root, lambda: False) is True and (root / "user.cfg").read_bytes() == b"g_language = english\r\n"
    assert optionedit.ensure_language_line(root, lambda: False) is False                                  # already there
    cfg = root / "user.cfg"
    cfg.write_text("r_width = 3840\r\ng_language = french_(france)\r\nr_height = 2160", encoding="utf-8")
    before = cfg.read_bytes()
    assert optionedit.ensure_language_line(root, lambda: False) is False and cfg.read_bytes() == before   # the player's own language is respected, nothing rewritten
    cfg.write_text("r_width = 3840", encoding="utf-8")                             # no trailing newline
    assert optionedit.ensure_language_line(root, lambda: False) is True
    assert cfg.read_bytes() == b"r_width = 3840\r\ng_language = english\r\n"


def test_the_language_line_is_added_with_a_backup_and_never_while_the_game_runs():
    root = tmp()
    cfg = root / "user.cfg"
    cfg.write_bytes(b"; caf\xe9\r\nr_width = 3840\r\n")                                   # not UTF-8: every byte before the line stays
    before = cfg.read_bytes()
    try:
        optionedit.ensure_language_line(root, lambda: True)
        raise AssertionError("written while the game runs")
    except optionedit.EditError:
        pass
    assert cfg.read_bytes() == before and [p.name for p in root.iterdir()] == ["user.cfg"]
    assert optionedit.ensure_language_line(root, lambda: False) is True
    assert cfg.read_bytes() == before + b"g_language = english\r\n"
    assert [p.read_bytes() for p in root.glob("user.cfg.mobicockpit-*.bak")] == [before]
    cfg.write_bytes("r_width = 1".encode("utf-16"))
    before = cfg.read_bytes()
    try:
        optionedit.ensure_language_line(root, lambda: False)
        raise AssertionError("a UTF-16 file was changed")
    except optionedit.EditError:
        pass
    assert cfg.read_bytes() == before


def test_channels_come_from_the_folders_that_exist():
    base = tmp()
    (base / "LIVE").mkdir()
    assert gamefiles.channel_roots(base / "LIVE") == [("LIVE", base / "LIVE")]
    (base / "PTU").mkdir()
    assert [n for n, _ in gamefiles.channel_roots(base / "LIVE")] == ["LIVE", "PTU"]
    assert gamefiles.channel_roots(None) == [] and gamefiles.channel_roots(base / "nope") == []
    other = tmp()
    assert gamefiles.channel_roots(other) == [("LIVE", other)]                             # a folder with another name is treated as the one to update


def test_the_language_named_in_user_cfg():
    root = tmp()
    assert gamefiles.language_of(root) is None
    (root / "user.cfg").write_bytes(b"\xef\xbb\xbfg_Language = English\r\n")
    assert gamefiles.language_of(root) == "english"
    (root / "user.cfg").write_bytes(b"r_width = 1\r\ng_language = german_(germany)\r\n")
    assert gamefiles.language_of(root) == "german_(germany)"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

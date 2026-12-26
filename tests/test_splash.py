r"""Splash tests (plain asserts, no display needed). Run: .venv\Scripts\python tests\test_splash.py"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import splash  # noqa: E402


def test_font_is_bundled():
    assert splash.FONT.is_file(), "Orbitron-Bold.ttf missing"
    assert (splash.FONT.parent / "LICENSE.txt").is_file()


def test_render_matches_the_sibling_apps():
    im = splash.render("Starting up...")
    assert im.size == (320, 150) and im.mode == "RGBA"
    assert im.getpixel((0, 0))[3] == 0                    # rounded corner is transparent
    assert im.getpixel((160, 5))[:3] == (4, 8, 13)        # void background inside the border
    assert im.getpixel((160, 0))[3] > 0                   # border row is drawn
    assert splash.LEFT + splash.RIGHT == "mobiCockpit"
    assert splash.render("").tobytes() != im.tobytes()    # the status line is drawn


def test_wordmark_is_two_tone():
    im = splash.render("")
    cols = {im.getpixel((x, y))[:3] for x in range(60, 260) for y in range(51, 83)}
    assert any(abs(c[0] - 0xe4) < 12 and abs(c[2] - 0xf5) < 12 for c in cols), "no white text"
    assert any(abs(c[0] - 0x6e) < 12 and abs(c[2] - 0xff) < 12 for c in cols), "no accent text"


def test_the_window_opens_and_goes_without_an_error():
    if sys.platform != "win32":
        return
    from cockpit import layered
    a = layered.load()
    assert a["k"].GetModuleHandleW.restype is a["w"].HMODULE                 # else ctypes cuts the handle to 32 bits
    for _ in range(2):                                    # twice: the window class of the first is really gone
        s = splash.Splash()
        s.show()
        s.status("Testing")
        s._q.put(("close", None))
        s._t.join(5)
        assert not s._t.is_alive() and s._error is None, s._error


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

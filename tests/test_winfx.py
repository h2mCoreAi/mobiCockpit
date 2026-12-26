r"""Window effect tests: opacity, click-through, title-bar styling and the app icon, on a real (hidden) Win32 window.
Run: .venv\Scripts\python tests\test_winfx.py"""
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import brand, winfx  # noqa: E402


def test_opacity_is_clamped():
    c = winfx.clamp_opacity
    assert c(1) == 1.0 and c(0.5) == 0.5 and c(0) == winfx.OPACITY_MIN and c(-3) == winfx.OPACITY_MIN and c(7) == 1.0
    assert c("0.7") == 0.7 and c(None) == 1.0 and c("x", 0.8) == 0.8 and c(float("nan"), 0.9) == 0.9


def _make_window():
    import ctypes
    from ctypes import wintypes as w
    u = ctypes.windll.user32
    u.CreateWindowExW.restype = w.HWND
    u.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    h = u.CreateWindowExW(0, "STATIC", "t", 0x80000000, 0, 0, 200, 100, None, None, None, None)     # WS_POPUP, never shown
    assert h
    return u, h


def test_opacity_and_click_through_on_a_real_window():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    u, h = _make_window()
    try:
        assert winfx.get_opacity(h) == 1.0 and winfx.is_click_through(h) is False
        assert winfx.set_opacity(h, 0.6) and abs(winfx.get_opacity(h) - 0.6) < 0.02
        assert winfx.set_opacity(h, 0.05) and abs(winfx.get_opacity(h) - winfx.OPACITY_MIN) < 0.02      # never invisible
        assert winfx.set_click_through(h, True, 0.5) and winfx.is_click_through(h) is True
        assert abs(winfx.get_opacity(h) - 0.5) < 0.02                                                    # alpha survives ghosting
        assert winfx.set_opacity(h, 1.0) and winfx.is_click_through(h) is True and winfx.get_opacity(h) == 1.0   # still ghosted
        assert winfx.set_click_through(h, False, 0.8) and winfx.is_click_through(h) is False
        assert abs(winfx.get_opacity(h) - 0.8) < 0.02
        assert winfx.set_opacity(h, 1.0) and winfx.get_opacity(h) == 1.0                                  # layered style removed again
        assert isinstance(winfx.style_titlebar(h), bool)                                                  # accepted or not, never raises
    finally:
        u.DestroyWindow(h)


def test_effects_are_quiet_without_a_window():
    for f in (lambda: winfx.set_opacity(None, 0.5), lambda: winfx.set_opacity(0, 0.5), lambda: winfx.style_titlebar(None),
              lambda: winfx.set_click_through(None, True), lambda: winfx.get_opacity(None), lambda: winfx.hwnd_of(object())):
        assert f() in (False, None)
    if sys.platform == "win32":
        assert winfx.set_opacity(0x7FFF0, 0.5) is False                                                   # a handle that is no window


def test_tray_thread_dpi_awareness():
    if sys.platform != "win32":
        print("skipped: needs Windows")
        return
    import threading
    got = {}
    t = threading.Thread(target=lambda: got.update(aware=winfx.per_monitor_aware()))
    t.start()
    t.join()
    assert got["aware"] is True                                  # the tray's thread reads and draws in real pixels


def test_app_icon():
    from PIL import Image
    im = brand.icon_image(64)
    assert im.size == (64, 64) and im.getpixel((0, 0))[3] == 0                    # rounded: the corner is transparent
    with tempfile.TemporaryDirectory() as d:
        p = brand.write_ico(pathlib.Path(d) / "x" / "app.ico")
        with Image.open(p) as ico:
            assert ico.format == "ICO" and set(brand.SIZES) <= {s[0] for s in ico.info["sizes"]}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

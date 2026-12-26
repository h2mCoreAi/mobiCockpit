"""Startup splash: the same look as the mobiOverlay / mobiThrottle splash (320x150, void background, ice-blue
border, rounded corners, two-tone Orbitron wordmark, muted status line), with the text "mobiCockpit".

Those apps draw it with Qt; this app has no Qt, so the picture is drawn with Pillow (already a dependency) and
shown in a plain layered Win32 window (per-pixel alpha, so the rounded corners are transparent). Windows only;
anywhere else, or if anything fails, the splash is silently skipped. It never takes focus. Click it to hide it.
Orbitron is bundled (SIL Open Font License), see cockpit/assets/fonts/LICENSE.txt.
"""
import logging
import pathlib
import queue
import sys
import threading

from PIL import Image, ImageDraw, ImageFont

from . import BRAND

log = logging.getLogger(__name__)

WIDTH, HEIGHT, RADIUS = 320, 150, 10
BG_VOID, ACCENT, TEXT_PRIMARY, TEXT_MUTED = "#04080d", "#6ec8ff", "#e4e9f5", "#8194a6"
LEFT, RIGHT = "mobi", "Cockpit"
MAX_SECONDS = 30                                         # the splash closes by itself after this long
_SS = 3                                                 # supersampling factor for smooth edges
FONT = pathlib.Path(__file__).with_name("assets") / "fonts" / "Orbitron-Bold.ttf"


def _font(px, k=1.0):
    try:
        return ImageFont.truetype(str(FONT), round(px * _SS * k))
    except OSError:
        return ImageFont.load_default()


def _ui_font(px, k=1.0):
    for name in ("segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, round(px * _SS * k))
        except OSError:
            continue
    return ImageFont.load_default()


def _two_tone(d, font, left, right, cy, k):
    """One horizontally centred line: `left` in white, `right` in the accent colour."""
    lw, rw = d.textlength(left, font=font), d.textlength(right, font=font)
    x = (WIDTH * _SS * k - (lw + rw)) / 2
    d.text((x, cy * _SS * k), left, font=font, fill=TEXT_PRIMARY, anchor="lm")
    d.text((x + lw, cy * _SS * k), right, font=font, fill=ACCENT, anchor="lm")


def render(message="", k=1.0):
    """The splash as an RGBA image, WIDTH x HEIGHT times `k` (the display scale), transparent outside the corners."""
    W, H = round(WIDTH * k), round(HEIGHT * k)
    big = Image.new("RGBA", (W * _SS, H * _SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle((0, 0, W * _SS - 1, H * _SS - 1), radius=round(RADIUS * _SS * k), fill=BG_VOID,
                        outline=ACCENT, width=max(1, round(_SS * k)))
    _two_tone(d, _font(24, k), LEFT, RIGHT, 66, k)       # 18 pt in the Qt originals
    if message:
        d.text((W * _SS / 2, (H - 8 * k) * _SS), message, font=_ui_font(12, k), fill=TEXT_MUTED, anchor="mb")
    return big.resize((W, H), Image.LANCZOS)


class Splash:
    """show() it first thing, status() to change the bottom line, close() when the real window is up."""

    def __init__(self):
        self._q = queue.Queue()
        self._t = None
        self._error = None                                 # why it could not show; close() logs it (the log is not open yet when the splash starts)

    def show(self):
        if sys.platform != "win32":
            return self
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()
        return self

    def status(self, text):
        self._q.put(("msg", text))

    def close(self):
        self._q.put(("close", None))
        if self._t:
            self._t.join(2)
        e, self._error = self._error, None
        if e is not None:
            log.error("the start picture hit an error", exc_info=(type(e), e, e.__traceback__))

    # ---- Win32 (all on the splash thread)
    def _run(self):
        try:
            self._loop()
        except Exception as e:                             # a splash must never stop the app
            self._error = e

    def _loop(self):
        import ctypes
        import time
        from ctypes import wintypes as w
        u32, g32, k32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("kernel32")   # private: argtypes stay ours
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, ctypes.c_uint, w.WPARAM, w.LPARAM)

        class WNDCLASS(ctypes.Structure):
            _fields_ = [("style", ctypes.c_uint), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", w.HINSTANCE), ("hIcon", w.HICON),
                        ("hCursor", w.HANDLE), ("hbrBackground", w.HBRUSH), ("lpszMenuName", w.LPCWSTR),
                        ("lpszClassName", w.LPCWSTR)]

        class BLEND(ctypes.Structure):
            _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("fmt", ctypes.c_ubyte)]

        class BMIH(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint32), ("w", ctypes.c_int32), ("h", ctypes.c_int32), ("planes", ctypes.c_uint16),
                        ("bpp", ctypes.c_uint16), ("comp", ctypes.c_uint32), ("img", ctypes.c_uint32), ("xppm", ctypes.c_int32),
                        ("yppm", ctypes.c_int32), ("used", ctypes.c_uint32), ("imp", ctypes.c_uint32)]

        u32.DefWindowProcW.argtypes = [w.HWND, ctypes.c_uint, w.WPARAM, w.LPARAM]
        u32.DefWindowProcW.restype = LRESULT
        u32.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
        u32.CreateWindowExW.restype = w.HWND
        u32.UpdateLayeredWindow.argtypes = [w.HWND, w.HDC, ctypes.POINTER(w.POINT), ctypes.POINTER(w.SIZE), w.HDC,
                                            ctypes.POINTER(w.POINT), w.COLORREF, ctypes.POINTER(BLEND), w.DWORD]
        u32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        u32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        u32.GetDpiForSystem.restype = ctypes.c_uint
        u32.SystemParametersInfoW.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        u32.GetDC.argtypes = [w.HWND]
        u32.GetDC.restype = w.HDC
        u32.ReleaseDC.argtypes = [w.HWND, w.HDC]
        g32.CreateCompatibleDC.argtypes = [w.HDC]
        g32.CreateCompatibleDC.restype = w.HDC
        g32.CreateDIBSection.argtypes = [w.HDC, ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p), w.HANDLE, w.DWORD]
        g32.CreateDIBSection.restype = w.HBITMAP
        g32.SelectObject.argtypes = [w.HDC, w.HGDIOBJ]
        g32.SelectObject.restype = w.HGDIOBJ
        g32.DeleteObject.argtypes = [w.HGDIOBJ]
        g32.DeleteDC.argtypes = [w.HDC]

        try:
            u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))      # per-monitor v2: crisp, not bitmap-stretched
            k = max(1.0, u32.GetDpiForSystem() / 96)
        except (AttributeError, OSError):
            k = 1.0
        PW, PH = round(WIDTH * k), round(HEIGHT * k)
        hidden = {"v": False}

        def proc(hwnd, msg, wp, lp):
            if msg == 0x0201:                              # WM_LBUTTONDOWN: click hides it
                hidden["v"] = True
                u32.ShowWindow(hwnd, 0)
                return 0
            return u32.DefWindowProcW(hwnd, msg, wp, lp)

        wndproc = WNDPROC(proc)                            # keep a reference for the life of the window
        cls = WNDCLASS()
        cls.lpfnWndProc, cls.hInstance, cls.lpszClassName = wndproc, k32.GetModuleHandleW(None), "mobiCockpitSplash"
        u32.RegisterClassW(ctypes.byref(cls))
        WS_POPUP, EX = 0x80000000, 0x80000 | 0x8 | 0x80 | 0x8000000      # layered, topmost, toolwindow, noactivate
        area = w.RECT()
        u32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)          # SPI_GETWORKAREA
        x, y = (area.left + area.right - PW) // 2, (area.top + area.bottom - PH) // 2
        hwnd = u32.CreateWindowExW(EX, cls.lpszClassName, BRAND, WS_POPUP, x, y, PW, PH, None, None,
                                   cls.hInstance, None)
        if not hwnd:
            return
        screen = u32.GetDC(None)
        mem = g32.CreateCompatibleDC(screen)
        bmi = BMIH(ctypes.sizeof(BMIH), PW, -PH, 1, 32, 0, 0, 0, 0, 0, 0)   # top-down BGRA
        bits = ctypes.c_void_p()
        bmp = g32.CreateDIBSection(screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        g32.SelectObject(mem, bmp)

        def paint(message):
            r, g, b, a = render(message, k).split()
            from PIL import ImageChops
            pre = Image.merge("RGBA", (ImageChops.multiply(b, a), ImageChops.multiply(g, a), ImageChops.multiply(r, a), a))
            ctypes.memmove(bits, pre.tobytes(), PW * PH * 4)                  # premultiplied BGRA
            u32.UpdateLayeredWindow(hwnd, screen, ctypes.byref(w.POINT(x, y)), ctypes.byref(w.SIZE(PW, PH)), mem,
                                    ctypes.byref(w.POINT(0, 0)), 0, ctypes.byref(BLEND(0, 0, 255, 1)), 2)   # ULW_ALPHA

        paint("Starting up...")
        u32.ShowWindow(hwnd, 4)                            # SW_SHOWNOACTIVATE
        msg, running, end = w.MSG(), True, time.monotonic() + MAX_SECONDS
        while running and time.monotonic() < end:          # never sits on top for ever if the app stalls
            while u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                u32.TranslateMessage(ctypes.byref(msg))
                u32.DispatchMessageW(ctypes.byref(msg))
            try:
                while True:
                    kind, text = self._q.get_nowait()
                    if kind == "close":
                        running = False
                    elif not hidden["v"]:
                        paint(text)
            except queue.Empty:
                pass
            time.sleep(0.02)
        u32.DestroyWindow(hwnd)
        g32.DeleteObject(bmp)
        g32.DeleteDC(mem)
        u32.ReleaseDC(None, screen)
        u32.UnregisterClassW(cls.lpszClassName, cls.hInstance)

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
        import time
        from . import layered
        api = layered.load()
        ctypes, w, u32 = api["ctypes"], api["w"], api["u"]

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

        wndproc, name = api["WNDPROC"](proc), "mobiCockpitSplash"         # keep a reference for the life of the window
        module = layered.register(name, wndproc)
        WS_POPUP, EX = 0x80000000, 0x80000 | 0x8 | 0x80 | 0x8000000      # layered, topmost, toolwindow, noactivate
        area = w.RECT()
        u32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)          # SPI_GETWORKAREA
        x, y = (area.left + area.right - PW) // 2, (area.top + area.bottom - PH) // 2
        hwnd = u32.CreateWindowExW(EX, name, BRAND, WS_POPUP, x, y, PW, PH, None, None,
                                   module, None)
        if not hwnd:
            raise OSError("could not create the start picture (error %d)" % ctypes.get_last_error())
        canvas = layered.Canvas()

        def paint(message):
            canvas.draw(hwnd, render(message, k), (x, y))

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
        canvas.close()
        u32.UnregisterClassW(name, module)

"""The HUD's windows: layered, always-on-top, never-activating Win32 windows with per-pixel alpha, driven by one thread.

The windows (several small overlays beat one big transparent one; also the throttle bar, the clock and one overlay per alert):
  main     the context panel (flight / on foot) with the alert strip; click-through while locked, draggable in edit mode
  drawer   the contracts drawer at a screen edge: a slim tab that expands on click; the only clickable part when locked

No window takes focus (WS_EX_NOACTIVATE, MA_NOACTIVATE), so the game keeps keyboard and mouse. The thread only reads
this app's own state and the cursor position; it sends no input and touches no other process. Windows only.
"""
import datetime
import logging
import sys
import threading
import time

from PIL import Image, ImageChops

from . import BRAND, altitude, hud

log = logging.getLogger(__name__)

MOVE_LEASE = altitude.MOVE_LEASE                # seconds: an overlay takes clicks only while a settings window keeps asking

FPS = 15
DRAWER_SECONDS = 0.18

WS_POPUP = 0x80000000
EX_LAYERED, EX_TRANSPARENT, EX_TOPMOST, EX_TOOLWINDOW, EX_NOACTIVATE = 0x80000, 0x20, 0x8, 0x80, 0x8000000
WM_NCHITTEST, WM_MOUSEACTIVATE, WM_LBUTTONUP, WM_EXITSIZEMOVE, WM_HOTKEY = 0x84, 0x21, 0x202, 0x232, 0x312
MOD_NOREPEAT, HOTKEY_ID = 0x4000, 0x4D43
THR_HOTKEY_IDS = {"hotkey_toggle": 0x4D44, "hotkey_spot": 0x4D45}      # the throttle bar's two, registered on its own window
HTCLIENT, HTCAPTION, MA_NOACTIVATE = 1, 2, 3
WM_SETCURSOR, WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_CAPTURECHANGED, IDC_SIZENWSE = 0x20, 0x200, 0x201, 0x215, 32642
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10
HWND_TOPMOST = -1

_windows = {}                                  # hwnd -> Overlay (the window procedure finds its object here)
_api = {}


def _load():
    """ctypes setup, once, on first use."""
    if _api:
        return _api
    import ctypes
    from ctypes import wintypes as w
    # private DLL handles: setting argtypes on the shared ctypes.windll objects would change calls made by other code
    # in this process (pywebview's own user32 calls broke that way)
    u, g, k = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("kernel32")
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, ctypes.c_uint, w.WPARAM, w.LPARAM)

    class WNDCLASS(ctypes.Structure):
        _fields_ = [("style", ctypes.c_uint), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", w.HINSTANCE), ("hIcon", w.HICON), ("hCursor", w.HANDLE), ("hbrBackground", w.HBRUSH),
                    ("lpszMenuName", w.LPCWSTR), ("lpszClassName", w.LPCWSTR)]

    class BLEND(ctypes.Structure):
        _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("fmt", ctypes.c_ubyte)]

    class BMIH(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("w", ctypes.c_int32), ("h", ctypes.c_int32), ("planes", ctypes.c_uint16),
                    ("bpp", ctypes.c_uint16), ("comp", ctypes.c_uint32), ("img", ctypes.c_uint32), ("xppm", ctypes.c_int32),
                    ("yppm", ctypes.c_int32), ("used", ctypes.c_uint32), ("imp", ctypes.c_uint32)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("monitor", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]

    u.DefWindowProcW.argtypes = [w.HWND, ctypes.c_uint, w.WPARAM, w.LPARAM]
    u.DefWindowProcW.restype = LRESULT
    u.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    u.CreateWindowExW.restype = w.HWND
    u.UpdateLayeredWindow.argtypes = [w.HWND, w.HDC, ctypes.POINTER(w.POINT), ctypes.POINTER(w.SIZE), w.HDC,
                                      ctypes.POINTER(w.POINT), w.COLORREF, ctypes.POINTER(BLEND), w.DWORD]
    u.GetDC.argtypes, u.GetDC.restype = [w.HWND], w.HDC
    u.ReleaseDC.argtypes = [w.HWND, w.HDC]
    u.GetWindowLongPtrW.restype, u.GetWindowLongPtrW.argtypes = ctypes.c_ssize_t, [w.HWND, ctypes.c_int]
    u.SetWindowLongPtrW.restype, u.SetWindowLongPtrW.argtypes = ctypes.c_ssize_t, [w.HWND, ctypes.c_int, ctypes.c_ssize_t]
    u.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    u.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    u.GetCursorPos.argtypes = [ctypes.POINTER(w.POINT)]
    u.SetCapture.argtypes, u.SetCapture.restype = [w.HWND], w.HWND
    u.LoadCursorW.argtypes, u.LoadCursorW.restype = [w.HINSTANCE, ctypes.c_void_p], w.HANDLE
    u.SetCursor.argtypes, u.SetCursor.restype = [w.HANDLE], w.HANDLE
    u.GetAsyncKeyState.argtypes, u.GetAsyncKeyState.restype = [ctypes.c_int], ctypes.c_short
    k.GetCurrentProcessId.restype = w.DWORD
    u.RegisterHotKey.argtypes, u.RegisterHotKey.restype = [w.HWND, ctypes.c_int, ctypes.c_uint, ctypes.c_uint], w.BOOL
    u.UnregisterHotKey.argtypes = [w.HWND, ctypes.c_int]
    u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    u.GetForegroundWindow.restype = w.HWND
    u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    u.GetDpiForSystem.restype = ctypes.c_uint
    g.CreateCompatibleDC.argtypes, g.CreateCompatibleDC.restype = [w.HDC], w.HDC
    g.CreateDIBSection.argtypes = [w.HDC, ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p), w.HANDLE, w.DWORD]
    g.CreateDIBSection.restype = w.HBITMAP
    g.SelectObject.argtypes, g.SelectObject.restype = [w.HDC, w.HGDIOBJ], w.HGDIOBJ
    g.DeleteObject.argtypes = [w.HGDIOBJ]
    g.DeleteDC.argtypes = [w.HDC]
    _api.update(ctypes=ctypes, w=w, u=u, g=g, k=k, WNDPROC=WNDPROC, WNDCLASS=WNDCLASS, BLEND=BLEND, BMIH=BMIH,
                MONITORINFO=MONITORINFO, MONITORENUMPROC=ctypes.WINFUNCTYPE(ctypes.c_int, w.HANDLE, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM))
    return _api


def _wndproc(hwnd, msg, wp, lp):
    o = _windows.get(hwnd)
    if o is not None:
        if msg == WM_MOUSEACTIVATE:
            return MA_NOACTIVATE                           # a click never takes focus from the game
        if msg == WM_NCHITTEST and o.drag:
            if o.on_sizing and o.in_grip():
                return HTCLIENT                            # the corner resizes: its clicks come to us
            return HTCAPTION                               # edit mode: the whole window drags
        if o.on_sizing and o.drag:
            if msg == WM_SETCURSOR and (o.sizing or o.in_grip()):
                u = _api["u"]
                u.SetCursor(u.LoadCursorW(None, IDC_SIZENWSE))
                return 1
            if msg == WM_LBUTTONDOWN and o.in_grip():
                o.start_sizing()
                return 0
            if msg == WM_MOUSEMOVE and o.sizing:
                o.size_step()
                return 0
        if msg in (WM_LBUTTONUP, WM_CAPTURECHANGED) and o.sizing:
            o.end_sizing()
            return 0
        if msg == WM_LBUTTONUP and o.on_click:
            o.on_click()
            return 0
        if msg == WM_EXITSIZEMOVE and o.on_moved:
            o.on_moved()
            return 0
        if msg == WM_HOTKEY and wp == HOTKEY_ID and o.on_hotkey:
            o.on_hotkey()
            return 0
        if msg == WM_HOTKEY and o.on_extra_hotkey and wp in o.extra:
            o.on_extra_hotkey(wp)
            return 0
    return _api["u"].DefWindowProcW(hwnd, msg, wp, lp)


_proc = None
_class = "mobiCockpitHud"


def _register():
    global _proc
    a = _load()
    if _proc is None:
        _proc = a["WNDPROC"](_wndproc)
        cls = a["WNDCLASS"]()
        cls.lpfnWndProc, cls.hInstance, cls.lpszClassName = _proc, a["k"].GetModuleHandleW(None), _class
        a["u"].RegisterClassW(a["ctypes"].byref(cls))
    return a


class Overlay:
    """One layered window showing an RGBA image with per-pixel alpha."""

    def __init__(self, on_click=None, on_moved=None, on_hotkey=None, on_sizing=None, on_sized=None):
        self.on_sizing, self.on_sized, self.sizing = on_sizing, on_sized, None     # resizing by the bottom right corner (drag only)
        self.on_click, self.on_moved, self.on_hotkey, self.drag = on_click, on_moved, on_hotkey, False
        self.hotkey = None                          # the combination currently registered for this window
        self.extra, self.on_extra_hotkey = {}, None   # more registered combinations by id (the throttle bar's), and who hears them
        self.hwnd, self.pos, self.size, self.shown = None, (0, 0), (0, 0), False
        self._mem = self._bmp = self._bits = None
        self._last = None                           # (size, alpha, position) and pixels of the last picture shown

    def create(self):
        a = _register()
        c = a["ctypes"]
        ex = EX_LAYERED | EX_TOPMOST | EX_TOOLWINDOW | EX_NOACTIVATE
        self.hwnd = a["u"].CreateWindowExW(ex, _class, BRAND + " HUD", WS_POPUP, 0, 0, 10, 10, None, None,
                                           a["k"].GetModuleHandleW(None), None)
        if not self.hwnd:
            raise OSError("could not create the HUD window")
        _windows[self.hwnd] = self
        self._screen = a["u"].GetDC(None)
        self._mem = a["g"].CreateCompatibleDC(self._screen)
        return self

    def _surface(self, w, h):
        a = _load()
        c = a["ctypes"]
        if self._bmp is not None and self.size == (w, h):
            return
        if self._bmp is not None:
            a["g"].SelectObject(self._mem, self._old)
            a["g"].DeleteObject(self._bmp)
        bmi = a["BMIH"](c.sizeof(a["BMIH"]), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = c.c_void_p()
        bmp = a["g"].CreateDIBSection(self._screen, c.byref(bmi), 0, c.byref(bits), None, 0)
        if not bmp or not bits.value:                    # out of GDI memory: never copy pixels to a null pointer (it would kill the app)
            self._bmp, self.size = None, (0, 0)
            raise OSError("could not create a %dx%d HUD surface" % (w, h))
        self._bmp = bmp
        self._old = a["g"].SelectObject(self._mem, self._bmp)
        self._bits, self.size = bits, (w, h)

    def present(self, img, x=None, y=None, alpha=255):
        """Show `img` (straight-alpha RGBA). x/y None keeps the window where it is (while the user drags it)."""
        a = _load()
        c, w = a["ctypes"], a["w"]
        iw, ih = img.size
        raw = img.tobytes()
        key = (iw, ih, alpha, int(x), int(y)) if x is not None else None    # x None: the user may be dragging it, never skip
        if key and self.shown and self._last == (key, raw):  # a calm HUD draws the same picture 15 times a second: skip the copy
            return
        self._surface(iw, ih)
        r, g, b, al = img.split()
        pm = Image.merge("RGBA", (ImageChops.multiply(b, al), ImageChops.multiply(g, al), ImageChops.multiply(r, al), al))
        c.memmove(self._bits, pm.tobytes(), iw * ih * 4)
        if x is not None:
            self.pos = (int(x), int(y))
        dst = w.POINT(*self.pos) if x is not None else None
        a["u"].UpdateLayeredWindow(self.hwnd, self._screen, c.byref(dst) if dst else None, c.byref(w.SIZE(iw, ih)), self._mem,
                                   c.byref(w.POINT(0, 0)), 0, c.byref(a["BLEND"](0, 0, alpha, 1)), 2)
        if not self.shown:
            a["u"].ShowWindow(self.hwnd, 4)               # SW_SHOWNOACTIVATE
            self.shown = True
        self._last = (key, raw) if key else None

    def register_extra(self, hid, mods, vk):
        """Same as register_hotkey, for one more combination with its own id. Returns (ok, error text)."""
        a = _load()
        self.unregister_extra(hid)
        if not a["u"].RegisterHotKey(self.hwnd, hid, mods | MOD_NOREPEAT, vk):
            code = a["ctypes"].GetLastError()
            return False, "another program already uses that combination" if code == 1409 else "Windows refused it (error %d)" % code
        self.extra[hid] = (mods, vk)
        return True, None

    def unregister_extra(self, hid):
        if hid in self.extra and self.hwnd:
            _load()["u"].UnregisterHotKey(self.hwnd, hid)
        self.extra.pop(hid, None)

    def register_hotkey(self, mods, vk):
        """Ask Windows to send this window WM_HOTKEY when the combination is pressed anywhere. It is a plain RegisterHotKey:
        no keyboard hook, no key logging; the system delivers only this one combination (and the game then does not get
        it). Returns (ok, error text)."""
        a = _load()
        self.unregister_hotkey()
        if not a["u"].RegisterHotKey(self.hwnd, HOTKEY_ID, mods | MOD_NOREPEAT, vk):
            code = a["ctypes"].GetLastError()
            return False, "another program already uses that combination" if code == 1409 else "Windows refused it (error %d)" % code
        self.hotkey = (mods, vk)
        return True, None

    def unregister_hotkey(self):
        if self.hotkey and self.hwnd:
            _load()["u"].UnregisterHotKey(self.hwnd, HOTKEY_ID)
        self.hotkey = None

    def hide(self):
        if self.shown and self.hwnd:
            _load()["u"].ShowWindow(self.hwnd, 0)
            self.shown = False

    def cursor(self):
        a = _load()
        p = a["w"].POINT()
        a["u"].GetCursorPos(a["ctypes"].byref(p))
        return p.x, p.y

    def in_grip(self):
        """Is the cursor on the bottom right corner?"""
        x, y = self.cursor()
        left, top, right, bottom = self.rect()
        side = max(16, (bottom - top) // 4)
        return right - side <= x < right and bottom - side <= y < bottom

    def start_sizing(self):
        left, top, right, bottom = self.rect()
        self.sizing = (self.cursor(), right - left, (right - left) / max(1, bottom - top))
        _load()["u"].SetCapture(self.hwnd)

    def size_step(self):
        """The width the corner has been dragged to; the shape stays, so either direction of the drag counts."""
        (x0, y0), width, ratio = self.sizing
        x, y = self.cursor()
        self.on_sizing(width + ((x - x0) + (y - y0) * ratio) / 2)

    def end_sizing(self):
        self.sizing = None                                  # first: ReleaseCapture sends WM_CAPTURECHANGED back here
        _load()["u"].ReleaseCapture()
        if self.on_sized:
            self.on_sized()

    def click_through(self, on):
        a = _load()
        u = a["u"]
        ex = u.GetWindowLongPtrW(self.hwnd, -20)
        want = (ex | EX_TRANSPARENT) if on else (ex & ~EX_TRANSPARENT)
        if want != ex:
            u.SetWindowLongPtrW(self.hwnd, -20, want)

    def is_click_through(self):
        return bool(_load()["u"].GetWindowLongPtrW(self.hwnd, -20) & EX_TRANSPARENT)

    def rect(self):
        a = _load()
        r = a["w"].RECT()
        a["u"].GetWindowRect(self.hwnd, a["ctypes"].byref(r))
        return r.left, r.top, r.right, r.bottom

    def destroy(self):
        a = _load()
        self.unregister_hotkey()
        for hid in list(self.extra):
            self.unregister_extra(hid)
        if self.hwnd:
            _windows.pop(self.hwnd, None)
            a["u"].DestroyWindow(self.hwnd)
            self.hwnd = None
        if self._bmp is not None:
            a["g"].SelectObject(self._mem, self._old)
            a["g"].DeleteObject(self._bmp)
            self._bmp = None
        if self._mem:
            a["g"].DeleteDC(self._mem)
            self._mem = None
        if getattr(self, "_screen", None):
            a["u"].ReleaseDC(None, self._screen)
            self._screen = None


def monitors(work=False):
    """[(left, top, right, bottom)] of every monitor, primary first, in physical pixels (call from a DPI-aware thread). With work=True each
    rectangle is the monitor's work area: the screen without the taskbar, in the same order."""
    a = _load()
    c, w = a["ctypes"], a["w"]
    out = []

    def cb(hmon, hdc, rect, data):
        mi = a["MONITORINFO"]()
        mi.size = c.sizeof(mi)
        if a["u"].GetMonitorInfoW(hmon, c.byref(mi)):
            m, wk = mi.monitor, mi.work
            out.append((bool(mi.flags & 1), (m.left, m.top, m.right, m.bottom), (wk.left, wk.top, wk.right, wk.bottom)))
        return 1
    fn = a["MONITORENUMPROC"](cb)
    a["u"].EnumDisplayMonitors(None, None, fn, 0)
    out.sort(key=lambda t: (not t[0], t[1][0], t[1][1]))
    return [t[2 if work else 1] for t in out] or [(0, 0, 1920, 1080)]


def foreground_title():
    a = _load()
    buf = a["ctypes"].create_unicode_buffer(256)
    a["u"].GetWindowTextW(a["u"].GetForegroundWindow(), buf, 256)
    return buf.value


def game_window_exists():
    """True while Star Citizen's window exists (any state, also behind other windows). Looks at window titles and classes only; never opens the game's process."""
    a = _load()
    ctypes, w, u = a["ctypes"], a["w"], a["u"]
    found = []
    proto = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

    def cb(h, _):
        t = ctypes.create_unicode_buffer(64)
        u.GetWindowTextW(h, t, 64)
        if t.value.startswith("Star Citizen"):
            c = ctypes.create_unicode_buffer(64)
            u.GetClassNameW(h, c, 64)
            if c.value == "CryENGINE":
                found.append(h)
                return False
        return True
    u.EnumWindows(proto(cb), 0)
    return bool(found)


def cursor():
    a = _load()
    p = a["w"].POINT()
    a["u"].GetCursorPos(a["ctypes"].byref(p))
    return p.x, p.y


def inside(pt, rect):
    return rect[0] <= pt[0] < rect[2] and rect[1] <= pt[1] < rect[3]


def placement(cfg, mon, size, k):
    """Screen position of the main panel: saved offset from its monitor, else top centre; kept on its monitor. `cfg` needs x and y (hud.position_of)."""
    ml, mt, mr, mb = mon
    w, h = size
    if cfg.get("x") is None:
        x, y = ml + (mr - ml - w) // 2, mt + int(8 * k)
    else:
        x, y = ml + cfg["x"], mt + cfg["y"]
    return max(ml - w + 40, min(x, mr - 40)), max(mt - 10, min(y, mb - 40))


def bottom_middle(work, size, k):
    """Where the HUD goes when it snaps: centred on the monitor's work area, resting just above the bottom edge (above the taskbar), and
    never off the area, whatever the size (flight or on foot)."""
    wl, wt, wr, wb = work
    w, h = size
    x = wl + (wr - wl - w) // 2
    y = wb - h - int(6 * k)
    return max(wl, min(x, wr - w)), max(wt, y)


def drawer_position(cfg, mon, size):
    ml, mt, mr, mb = mon
    w, h = size
    y = mt + int(cfg.get("drawer_y", 0.3) * (mb - mt))
    return (mr - w) if cfg.get("drawer_edge") == "right" else ml, max(mt, min(y, mb - h))


def overlay_position(spot, mons, default, size):
    """Where an alert's overlay goes: the saved spot, else `default`. A saved spot whose centre is on no monitor is brought fully back
    onto the nearest one."""
    if spot is None:
        return default
    w, h = size
    x, y = spot
    cx, cy = x + w // 2, y + h // 2
    if any(inside((cx, cy), m) for m in mons):
        return x, y
    ml, mt, mr, mb = min(mons, key=lambda m: (cx - min(max(cx, m[0]), m[2])) ** 2 + (cy - min(max(cy, m[1]), m[3])) ** 2)
    return max(ml, min(x, mr - w)), max(mt, min(y, mb - h))


# The alerts in the order their default places are handed out, and the logical height each card may need (130 unless listed).
PLACE_ORDER = ("altitude", "threat", "shields", "gearup", "fuel", "countermeasures", "oxygen", "health", "food", "water",
               "surroundings", "gload", "link", "quantum", "zones", "contract", "money", "playtime", "rrr",
               "damage", "injury", "kit", "kitcheck", "trespass", "armor", "combat", "drugs", "recap",
               "target", "shipcheck", "debrief", "haul", "refinery")
PLACE_HEIGHT = {"shields": 182, "surroundings": 143, "link": 162, "injury": 162, "kit": 194, "combat": 134,
                "damage": 114, "kitcheck": 162, "trespass": 104, "armor": 104,
                "quantum": 114, "zones": 104, "money": 104, "playtime": 104, "rrr": 104, "gearup": 104, "countermeasures": 104,
                "recap": 162, "drugs": 104, "target": 104, "shipcheck": 162, "debrief": 162,
                "haul": 162, "refinery": 104}


def overlay_scale(k, screen):
    """The overlays' base scale: Windows' display scaling (`k`), and on screens taller than 1440 at least as much again as they are
    taller, so a card is not tiny on 4K at 100%. (The player's own resize is a multiple of this.)"""
    return max(k, (screen[3] - screen[1]) / 1440.0)


def moved_to_screen(spot, saved, screens):
    """A spot saved on a screen that is no longer there as it was (other resolution or monitor layout): the same relative place on the
    screen with the same top left corner, else on the primary one."""
    if spot is None or not saved or tuple(saved) in [tuple(s) for s in screens]:
        return spot
    sl, st, sr, sb = saved
    if sr <= sl or sb <= st:
        return spot
    l, t, r, b = next((s for s in screens if tuple(s[:2]) == (sl, st)), screens[0])
    return int(l + (spot[0] - sl) / (sr - sl) * (r - l)), int(t + (spot[1] - st) / (sb - st) * (b - t))


def default_places(work, k, ids=()):
    """{id: (x, y)} on the primary monitor's work area, none overlapping: altitude centred about 15% down (as ever), the threat banner under
    it, the rest in columns filled from both sides inward so the middle of the view stays clear. (A screen too small for all of them
    at this scale stacks the rest in the corner.)"""
    wl, wt, wr, wb = work
    g, w = int(8 * k), int(hud.CARD_SIZE[0] * k)
    aw, ah = hud.altitude_size(k)
    bw, bh = hud.card_size({"big": True}, k)
    ax, ay = wl + (wr - wl - aw) // 2, wt + int((wb - wt) * 0.15)
    bx, by = wl + (wr - wl - bw) // 2, ay + ah + g
    out = {"altitude": (ax, ay), "threat": (bx, by)}
    taken = [(ax, ay, ax + aw, ay + ah), (bx, by, bx + bw, by + bh)]
    cols = max(1, (wr - wl - g) // (w + g))
    xs = [wl + g + (i // 2) * (w + g) if i % 2 == 0 else wr - (i // 2 + 1) * (w + g) for i in range(cols)]
    ys = [wt + g] * cols
    for aid in list(PLACE_ORDER[2:]) + [i for i in ids if i not in PLACE_ORDER]:
        h = int(PLACE_HEIGHT.get(aid, 130) * k)
        out[aid] = (wl + g, wt + g)
        for c, x in enumerate(xs):
            y = ys[c]
            for tl, tt, tr, tb in sorted(taken, key=lambda r: r[1]):
                if x < tr and x + w > tl and y < tb and y + h > tt:
                    y = tb + g
            if y + h <= wb:
                out[aid], ys[c] = (x, y), y + h + g
                break
    return out


class Spots:
    """The overlays' saved places and sizes in the settings: `overlay_spots` = {id: {"x","y","s"}}; the altitude overlay keeps its two
    old keys (`altitude_spot`, `altitude_size`). A failed save only means the window goes back to the last saved place."""

    def __init__(self, settings, screens=None):
        self.settings, self.lock = settings, threading.Lock()
        self.screens = screens or monitors                  # the screen a spot was set on is kept with it

    def _all(self):
        v = self.settings.get().get("overlay_spots")
        return dict(v) if isinstance(v, dict) else {}

    def _write(self, changes):
        try:
            self.settings.update(changes, trusted=True)
        except (OSError, ValueError):
            pass

    def get(self, aid):
        """((x, y) or None, size as a multiple of the normal one)."""
        if aid == "altitude":
            data = self.settings.get()
            raw, size = data.get("altitude_spot"), data.get("altitude_size")
        else:
            raw = self._all().get(aid)
            size = raw.get("s") if isinstance(raw, dict) else None
        spot, scr = altitude.clean_spot(raw), raw.get("scr") if isinstance(raw, dict) else None
        if isinstance(scr, list) and len(scr) == 4 and all(isinstance(v, int) for v in scr):
            spot = moved_to_screen(spot, scr, self.screens())
        return spot, altitude.clean_size(size)

    def _screen_of(self, x, y):
        """The monitor the spot is on (else the primary one), to keep with it."""
        all_ = self.screens()
        return list(next((s for s in all_ if inside((x, y), s)), all_[0]))

    def set(self, aid, x=None, y=None, size=None):
        with self.lock:
            if not self.settings.ready():                    # the other saved spots are not in view: writing now would drop them
                return
            if aid == "altitude":
                changes = {}
                if x is not None:
                    changes["altitude_spot"] = {"x": x, "y": y, "scr": self._screen_of(x, y)}
                if size is not None:
                    changes["altitude_size"] = size
            else:
                every = self._all()
                one = dict(every[aid]) if isinstance(every.get(aid), dict) else {}
                if x is not None:
                    one.update(x=x, y=y, scr=self._screen_of(x, y))
                if size is not None:
                    one["s"] = size
                changes = {"overlay_spots": dict(every, **{aid: one})}
            self._write(changes)

    def reset(self, aid):
        """Forget the place and size of one overlay, or of all of them ("*")."""
        with self.lock:
            if not self.settings.ready():
                return
            changes = {}
            if aid in ("altitude", "*"):
                changes.update(altitude_spot=None, altitude_size=None)
            if aid == "*":
                changes["overlay_spots"] = None
            elif aid != "altitude":
                every = self._all()
                if every.pop(aid, None) is None:
                    return
                changes["overlay_spots"] = every
            self._write(changes)


def is_admin():
    """True when this app runs elevated (as administrator). Windows lets a normal program neither receive hotkeys nor read key
    state while an elevated window, such as a game started as administrator, has the keyboard."""
    try:
        import ctypes
        return bool(ctypes.WinDLL("shell32").IsUserAnAdmin())
    except Exception:
        return False


class HotkeyPoller:
    """Compatibility method: watch the state of the hotkey's own keys (modifiers exact, so Ctrl+F10 does not fire on
    Ctrl+Shift+F10). Nothing is registered, hooked or taken from the game, which still receives the keys; only this one combination
    is looked at. `keystate` is injectable for tests. update() is True once per press."""
    MODS = ((0x2, (0x11,)), (0x1, (0x12,)), (0x4, (0x10,)), (0x8, (0x5B, 0x5C)))

    def __init__(self, mods, vk, keystate=None):
        self.mods, self.vk, self.down = mods, vk, False
        self.keystate = keystate or (lambda v: _load()["u"].GetAsyncKeyState(v))

    def _is_down(self, vks):
        return any(self.keystate(v) & 0x8000 for v in vks)

    def update(self):
        now = self._is_down((self.vk,)) and all(self._is_down(vks) == bool(self.mods & bit) for bit, vks in self.MODS)
        fired, self.down = now and not self.down, now
        return fired


class Hud:
    """Owns the windows and the 15 fps loop. Everything it needs comes through callables so the app stays in charge of
    configuration and state:
        get_snapshot()   latest State.snapshot()         get_cfg()  live HUD settings (hud.clean_config)
        get_labels()     schema labels (enum names)      set_cfg(d) persist a change (position)
        get_alerts()     {id: state} from the alert engine
        get_spot(id)     ((x, y) or None, size)          set_spot(id, x=None, y=None, size=None) / reset_spots(id or "*")  (see Spots)"""

    def __init__(self, get_snapshot, get_cfg, set_cfg, get_labels=lambda: {}, get_throttle=lambda: None,
                 get_alerts=lambda: {}, get_spot=lambda aid: (None, 1.0), set_spot=lambda aid, x=None, y=None, size=None: None,
                 reset_spots=lambda aid: None, ring=lambda kind: None):
        self.ring, self._rrr_on = ring, False
        self.get_snapshot, self.get_cfg, self.set_cfg, self.get_labels = get_snapshot, get_cfg, set_cfg, get_labels
        self.get_throttle = get_throttle                # the joy.Engine (value read directly: smoother than the 10 Hz stream)
        self.get_alerts, self.get_spot, self.set_spot, self.reset_spots = get_alerts, get_spot, set_spot, reset_spots
        self.leases = {}                                    # overlay id or "*" -> until when it takes clicks
        self._sizing, self._widths, self._replace = {}, {}, set()       # by id: size while being resized, normal width; windows to put back
        self._stop = threading.Event()
        self._thread = None
        self.main = self.drawer = self.thr = self.clk = self.loc = None
        self.overlays = {}                                  # alert id -> its window, made when first needed
        self.drawer_open, self.openness, self.fade = False, 0.0, 1.0
        self._dr, self._dr_t = None, time.monotonic()                    # the last drawer frame's inputs, and when it last moved
        self.hotkey_paused = False                      # True while the page records a new combination
        self._leave = None                              # when the pointer left the open drawer
        self.info = {"running": False, "visible": False, "context": None, "monitors": 1, "error": None,
                     "hotkey_active": False, "hotkey_error": None, "hotkey_presses": 0, "hotkey_last": None, "admin": is_admin()}
        self.poller = None
        self._thr_ctx, self._thr_sig = None, None        # monitors and scale of the last full frame; what the bar last drew
        self._seated = False                            # sitting in a ship or ground vehicle, as of the last frame
        self.thr_pollers = {}                           # throttle hotkey name -> HotkeyPoller (compatibility method)
        self.info["thr_hotkeys"] = {k: {"active": False, "error": None, "presses": 0} for k in THR_HOTKEY_IDS}
        self._cmd = []

    # ---- control (any thread)
    def start(self):
        if sys.platform != "win32" or self._thread:
            return
        self._thread = threading.Thread(target=self._run, daemon=True, name="hud")
        self._thread.start()

    def stop(self, wait=2.0):
        self._stop.set()
        if self._thread:
            self._thread.join(wait)
        self._thread = None

    def toggle_drawer(self, to=None):
        self._cmd.append(("drawer", to))

    # ---- thread
    def _run(self):
        try:
            a = _load()
            a["u"].SetThreadDpiAwarenessContext(a["ctypes"].c_void_p(-4))   # physical pixels: crisp, and cursor maths agree
            self.main = Overlay(on_moved=self._moved, on_hotkey=self._hotkey_fired).create()
            self.drawer = Overlay(on_click=lambda: self._cmd.append(("drawer", None))).create()
            self.thr = Overlay(on_moved=self._thr_moved).create()
            self.clk = Overlay().create()                   # the clock window, kept against the strip's left edge
            self.loc = Overlay().create()                   # the location window, against its right edge
            self.thr.on_extra_hotkey = lambda hid: self._thr_key_fired(next(k for k, v in THR_HOTKEY_IDS.items() if v == hid))        # the throttle bar: its own window, shown only when the feature is on
            self.info["running"] = True
            msg, last = a["w"].MSG(), time.monotonic()
            while not self._stop.is_set():
                now = time.monotonic()
                try:
                    while a["u"].PeekMessageW(a["ctypes"].byref(msg), None, 0, 0, 1):
                        a["u"].TranslateMessage(a["ctypes"].byref(msg))
                        a["u"].DispatchMessageW(a["ctypes"].byref(msg))
                    self._frame(now, now - last)
                    self.info["error"] = None
                except Exception as e:                      # one bad frame must not end the HUD
                    self.info["error"] = "%s: %s" % (type(e).__name__, e)
                    log.exception("a HUD frame failed")
                last = now
                while not self._stop.is_set() and time.monotonic() - now < 1.0 / FPS:      # between frames: watch the hotkey (60 Hz)
                    if self.poller is not None and self.poller.update():
                        self._hotkey_fired()
                    for name, pl in list(self.thr_pollers.items()):
                        if pl.update():
                            self._thr_key_fired(name)
                    try:
                        self._thr_fast(time.monotonic())
                        self._drawer_fast(time.monotonic())
                    except Exception as e:
                        self.info["error"] = "%s: %s" % (type(e).__name__, e)
                        log.exception("the throttle bar or the drawer could not be drawn")
                    self._stop.wait(0.016)
        except Exception as e:
            self.info["error"] = "%s: %s" % (type(e).__name__, e)
            log.exception("the HUD stopped")
        finally:
            self.info["running"] = False
            for o in [self.main, self.drawer, self.thr, self.clk, self.loc] + list(self.overlays.values()):
                try:
                    o and o.destroy()
                except Exception:
                    pass
            self.overlays = {}

    def _moved(self):
        """The user dropped the HUD somewhere: remember it as an offset from its monitor."""
        cfg = self.get_cfg()
        mons = monitors()
        r = self.main.rect()
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        cur = hud.position_of(cfg)
        idx = next((i for i, m in enumerate(mons) if inside((cx, cy), m)), min(cur["monitor"], len(mons) - 1))
        self.set_cfg(hud.position_patch(cfg, idx, r[0] - mons[idx][0], r[1] - mons[idx][1]))

    def _hotkey_fired(self):
        """The combination was pressed (either method). Remember when and over which window, for the Settings diagnostics."""
        try:
            front = foreground_title()[:60]
        except Exception:
            front = ""
        self.info["hotkey_presses"] += 1
        self.info["hotkey_last"] = {"at": time.time(), "front": front}
        self._cmd.append(("hotkey", None))

    def _sync_hotkey(self, cfg):
        """Register the drawer hotkey only while the HUD is showing (and not while the page is recording a new one), so
        the combination is never taken from other programs when it has no use."""
        want = hud.parse_hotkey(cfg["hotkey"], bare=True) if cfg and cfg.get("hotkey") else None
        have = self.main.hotkey
        poll = bool(want and cfg.get("hotkey_mode") == "poll")
        if poll:                                          # compatibility: no registration, just watch the keys
            if have:
                self.main.unregister_hotkey()
            if self.poller is None or (self.poller.mods, self.poller.vk) != (want[0], want[1]):
                self.poller = HotkeyPoller(want[0], want[1])
            self.info.update(hotkey_active=True, hotkey_error=None)
            return
        self.poller = None
        if want and not hud.system_ok(want):              # a plain key: the standard method would take it away from the game
            if have:
                self.main.unregister_hotkey()
            self.info.update(hotkey_active=False, hotkey_error="%s: the standard method needs Ctrl, Alt or Shift (it would take the key from the game). Switch the method to Compatibility" % want[2])
            return
        if not want:
            if have:
                self.main.unregister_hotkey()
            self.info.update(hotkey_active=False, hotkey_error=None if cfg is None or not cfg.get("hotkey") else self.info["hotkey_error"])
            return
        if have == (want[0], want[1]):
            return
        ok, err = self.main.register_hotkey(want[0], want[1])
        self.info.update(hotkey_active=ok, hotkey_error=None if ok else "%s: %s" % (want[2], err))

    def _thr_key_fired(self, name):
        """A throttle hotkey was pressed (either method): hide or show the bar, or jump to the other saved spot."""
        self.info["thr_hotkeys"][name]["presses"] += 1
        if name == "hotkey_toggle":
            self._cmd.append(("thr_toggle", None))
        else:
            self._cmd.append(("thr_goto", None))

    def _sync_thr_hotkeys(self, cfg):
        """Register (or watch) the throttle bar's two hotkeys while the feature is on and the page is not recording one. Same two
        methods as the drawer hotkey, chosen by the same setting. Nothing is hooked; the standard method takes only the combination."""
        t = cfg["throttle"] if cfg and not self.hotkey_paused and cfg["throttle"]["enabled"] else None
        for name, hid in THR_HOTKEY_IDS.items():
            slot = self.info["thr_hotkeys"][name]
            want = hud.parse_hotkey(t[name], bare=True) if t and t.get(name) else None
            have = self.thr.extra.get(hid)
            poll = bool(want and cfg.get("hotkey_mode") == "poll")
            if poll:
                if have:
                    self.thr.unregister_extra(hid)
                pl = self.thr_pollers.get(name)
                if pl is None or (pl.mods, pl.vk) != (want[0], want[1]):
                    self.thr_pollers[name] = HotkeyPoller(want[0], want[1])
                slot.update(active=True, error=None)
                continue
            self.thr_pollers.pop(name, None)
            if not want:
                if have:
                    self.thr.unregister_extra(hid)
                slot.update(active=False, error=slot["error"] if t and t.get(name) else None)
            elif not hud.system_ok(want):
                if have:
                    self.thr.unregister_extra(hid)
                slot.update(active=False, error="%s: the standard method needs Ctrl, Alt or Shift. Switch the method to Compatibility" % want[2])
            elif have != (want[0], want[1]):
                ok, err = self.thr.register_extra(hid, want[0], want[1])
                slot.update(active=ok, error=None if ok else "%s: %s" % (want[2], err))

    def _front_ok(self, cfg):
        """False when "only while Star Citizen is in front" is on and it is not."""
        if cfg["game_only"]:
            t = foreground_title()
            if t.startswith("Star Citizen") or t.startswith("mobiCockpit"):
                return True
            return bool(cfg.get("game_running")) and game_window_exists()
        return True

    def _visible(self, cfg):
        return bool(cfg["enabled"]) and self._front_ok(cfg)

    # ---- throttle bar
    def _thr_spot(self, tcfg, mons):
        """(monitor rect, x or None, y or None) of the bar. No saved spot: 100 px in from the corner of a second monitor if there is one
        (the first is the game's), else of the only one."""
        if tcfg["x"] is None:
            mon = mons[1] if len(mons) > 1 else mons[0]
            return mon, mon[0] + 100, mon[1] + 100
        mon = mons[min(tcfg["monitor"], len(mons) - 1)]
        return mon, mon[0] + tcfg["x"], mon[1] + tcfg["y"]

    def _thr_moved(self):
        """The user dropped the bar (Edit mode): remember the spot, in the active saved slot too if one is in use."""
        cfg = self.get_cfg()
        mons = monitors()
        r = self.thr.rect()
        cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        idx = next((i for i, m in enumerate(mons) if inside((cx, cy), m)), 0)
        spot = {"monitor": idx, "x": r[0] - mons[idx][0], "y": r[1] - mons[idx][1]}
        patch = dict(spot)
        active = cfg["throttle"]["pos_active"]
        if active:
            patch["pos%d" % active] = dict(spot)
        self.set_cfg({"throttle": patch})

    def save_throttle_spot(self, n):
        """Remember where the bar is now as saved spot 1 or 2 and make it the active one."""
        if n in (1, 2) and self.thr is not None and self.thr.shown:
            self._cmd.append(("thr_save", n))

    def toggle_throttle_spot(self, n=None):
        """Jump to saved spot n (1 or 2), or to the other one when n is None."""
        self._cmd.append(("thr_goto", n))

    def _thr_commands(self, cfg, kind, arg):
        t = cfg["throttle"]
        if kind == "thr_save" and self.thr.shown:
            mons = monitors()
            r = self.thr.rect()
            cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
            idx = next((i for i, m in enumerate(mons) if inside((cx, cy), m)), 0)
            spot = {"monitor": idx, "x": r[0] - mons[idx][0], "y": r[1] - mons[idx][1]}
            self.set_cfg({"throttle": {"pos%d" % arg: spot, "pos_active": arg}})
        elif kind == "thr_toggle":
            self.set_cfg({"throttle": {"bar_visible": not t["bar_visible"]}})
        elif kind == "thr_goto":
            order = [n for n in (1, 2) if t["pos%d" % n]]
            if not order:
                return
            n = arg if arg in order else (order[(order.index(t["pos_active"]) + 1) % len(order)] if t["pos_active"] in order else order[0])
            s = t["pos%d" % n]
            self.set_cfg({"throttle": {"monitor": s["monitor"], "x": s["x"], "y": s["y"], "pos_active": n}})

    def _throttle_frame(self, cfg, now, mons, k):
        t = cfg["throttle"]
        eng = self.get_throttle()
        if not (t["enabled"] and t["bar_visible"] and eng is not None and self._front_ok(cfg)
                and (cfg["edit"] or self._seated)):                 # arranging the HUD shows it anywhere, so it can be placed
            self.thr.hide()
            return
        look = {"orientation": t["orientation"], "w": t["bar_w"], "h": t["bar_h"], "bg_opacity": t["bg_opacity"],
                "line_opacity": t["line_opacity"], "centre_zero": t["centre_zero"], "detents": t["detents"]}
        self._thr_sig = (round(eng.value, 3), eng.connected, now < eng.flash_until)
        img = hud.render_throttle(eng.value if eng.connected else 0.0, look, k, connected=eng.connected, flash=now < eng.flash_until)
        self.thr.drag = cfg["edit"]
        self.thr.click_through(t["click_through"] and not cfg["edit"])
        mon, x, y = self._thr_spot(t, mons)
        if cfg["edit"] and self.thr.shown:
            self.thr.present(img)                           # the system is moving it: do not fight the position
        else:
            self.thr.present(img, max(mon[0] - img.size[0] + 40, min(x, mon[2] - 40)), max(mon[1] - 10, min(y, mon[3] - 40)))

    # ---- alert overlays
    def place_overlay(self, aid):
        """A settings window is open for this alert ("*": arranging all of them), asked again while it is; False: closed. Only then can
        an overlay be moved and resized."""
        if isinstance(aid, str) and 0 < len(aid) <= 40:
            self.leases[aid] = time.monotonic() + MOVE_LEASE
        else:
            self.leases = {}

    def reset_overlay(self, aid):
        """Forget the saved place and size of one overlay, or of all ("*")."""
        if isinstance(aid, str) and 0 < len(aid) <= 40:
            self.reset_spots(aid)
            self._replace.add(aid)

    def _leased(self, aid):
        now, leases = time.monotonic(), self.leases
        return now < leases.get(aid, 0.0) or now < leases.get("*", 0.0)

    def _lock(self, o):
        o.drag = False
        o.click_through(True)
        if o.sizing:
            o.end_sizing()

    def _lock_expired(self):
        """First thing in a frame: nothing that fails later may leave a window taking clicks over the game."""
        for aid, o in list(self.overlays.items()):
            if not self._leased(aid):
                self._lock(o)

    def _new_overlay(self, aid):
        return Overlay(on_moved=lambda: self._overlay_moved(aid), on_sizing=lambda width: self._overlay_sizing(aid, width),
                       on_sized=lambda: self._overlay_sized(aid)).create()

    def _overlay_moved(self, aid):
        """The user dropped an overlay: remember the spot."""
        r = self.overlays[aid].rect()
        self.set_spot(aid, r[0], r[1])

    def _overlay_sizing(self, aid, width):
        self._sizing[aid] = altitude.clean_size(width / max(1, self._widths.get(aid, 1)))

    def _overlay_sized(self, aid):
        size = self._sizing.get(aid)
        if size is not None:
            r = self.overlays[aid].rect()                   # the spot too, or a never-dragged overlay would re-centre, and jump
            self.set_spot(aid, r[0], r[1], round(size, 3))
        self._sizing.pop(aid, None)

    def _overlay_frame(self, cfg, now, mons, k, states):
        """Independent of the HUD being on and of "only while the game is in front": one window per alert, on screen while its overlay
        is on and it belongs there, or while it is being placed."""
        replace, self._replace = self._replace, set()
        k = overlay_scale(k, mons[0])
        snap = places = None
        for aid in list(self.overlays):
            if aid not in states:
                self._lock(self.overlays[aid])
                self.overlays[aid].hide()
        for aid, state in states.items():
            o = self.overlays.get(aid)
            try:
                acfg = state.get("cfg") or {}
                move = bool(acfg.get("overlay")) and self._leased(aid)
                if o is not None and not move:
                    self._lock(o)
                if not (acfg.get("overlay") and (move or state.get("show"))):
                    if o is not None:
                        o.hide()
                    continue
                if o is None:
                    o = self.overlays[aid] = self._new_overlay(aid)
                if snap is None:
                    snap, places = self.get_snapshot(), default_places(monitors(work=True)[0], k, list(states))
                spot, saved = self.get_spot(aid)
                size = self._sizing.get(aid) or saved
                if aid == "altitude":                       # its own picture, as it has always looked
                    metres = altitude.radar_metres((snap.get("fields") or {}).get(altitude.RADAR))
                    self._widths[aid] = hud.altitude_size(k)[0]
                    img = hud.render_altitude(snap, state.get("level", 0), metres, {"on": acfg.get("on", True), "move": move},
                                              k * size, now, cfg["layers"])
                else:
                    self._widths[aid] = hud.card_size(state, k)[0]
                    img = hud.render_card(state, move, k * size, now, cfg["layers"], snap)
                alpha = round(max(altitude.OPACITY_RANGE[0], min(altitude.OPACITY_RANGE[1], acfg.get("opacity", 100))) * 2.55)
                o.drag = move
                o.click_through(not move)
                if move and o.shown and aid not in replace and "*" not in replace:
                    o.present(img, alpha=alpha)             # the system is moving it: do not fight the position
                else:
                    default = places[aid]
                    if aid == "altitude":                   # centred at whatever size it has
                        wl, _, wr, _ = monitors(work=True)[0]
                        default = (wl + (wr - wl - img.size[0]) // 2, default[1])
                    o.present(img, *overlay_position(spot, mons, default, img.size), alpha=alpha)
            except Exception as e:                          # one bad state must not stop the others, nor stay clickable
                self.info["alerts_error"] = "%s: %s: %s" % (aid, type(e).__name__, e)
                log.exception("the overlay %s could not be drawn", aid)
                if o is not None:
                    self._lock(o)
                    o.hide()

    def _drawer_step(self, now, snap, cfg, k, mon, over_drawer):
        """Move the drawer toward open or shut by the real time since its last step, draw it, and remember what is needed to draw it
        again between the HUD's frames (`_drawer_fast`). Eased, so it starts and ends gently."""
        step = max(0.0, now - self._dr_t) / DRAWER_SECONDS
        self._dr_t = now
        self.openness = min(1.0, self.openness + step) if self.drawer_open else max(0.0, self.openness - step)
        o = 1.0 - (1.0 - self.openness) ** 3                                   # ease-out: fast at first, slowing into place
        dimg, _ = hud.render_drawer(snap, cfg, k, o, over_drawer, self.fade, time.time())
        dx, dy = drawer_position(cfg, mon, dimg.size)
        self.drawer.present(dimg, dx, dy)
        self._dr = (snap, cfg, k, mon, over_drawer)

    def _drawer_fast(self, now):
        """Between the HUD's 15 fps frames: while the drawer slides, draw only the drawer again (about 60 times a second), so the
        slide is smooth. Draws nothing while it is still."""
        d = self._dr
        if d is None or not self.drawer.shown or self.openness == (1.0 if self.drawer_open else 0.0):
            return
        self._drawer_step(now, *d)

    def _thr_fast(self, now):
        """Between the HUD's 15 fps frames: draw the throttle bar again the moment its value changes (the loop wakes about 60 times a
        second anyway), so the bar moves as smoothly as the stick. Draws nothing while the value is still."""
        eng = self.get_throttle()
        if self._thr_ctx is None or eng is None or not self.thr.shown:
            return
        if (round(eng.value, 3), eng.connected, now < eng.flash_until) != self._thr_sig:
            self._throttle_frame(self.get_cfg(), now, *self._thr_ctx)

    def _rrr_sound(self, states):
        """The RRR reminder's chosen sound, once when it appears. Played here, not by the page: it needs no click and no open window."""
        s = states.get("rrr") or {}
        on, sound = bool(s.get("level")), (s.get("cfg") or {}).get("sound", "none")
        if on and not self._rrr_on and sound != "none":
            self.ring(sound)
        self._rrr_on = on

    def _frame(self, now, dt):
        self._lock_expired()
        cfg = self.get_cfg()
        for kind, arg in self._cmd[:]:
            self._cmd.remove((kind, arg))
            if kind == "drawer" or (kind == "hotkey" and cfg["drawer"] and self.info["visible"]):
                self.drawer_open = (not self.drawer_open) if arg is None else bool(arg)
                self._leave = None
            elif kind in ("thr_save", "thr_goto", "thr_toggle"):
                self._thr_commands(cfg, kind, arg)
                cfg = self.get_cfg()
        mons = monitors()
        k = max(0.5, _load()["u"].GetDpiForSystem() / 96.0) * cfg["scale"]
        self._thr_ctx = (mons, k)
        self._sync_thr_hotkeys(cfg)
        self._seated = hud.in_vehicle_seat(self.get_snapshot())
        self._throttle_frame(cfg, now, mons, k)             # the bar is independent of the HUD panel: it can show without it
        try:
            states = self.get_alerts() or {}                # every frame, shown or not: the take-off rule follows the whole flight
            self.info["alerts_error"] = None
        except Exception as e:                              # no states: the overlays go, the rest of the HUD stays
            states = {}
            self.info["alerts_error"] = "%s: %s" % (type(e).__name__, e)
            log.exception("the alerts for the overlays failed")
        self._overlay_frame(cfg, now, mons, k, states)      # and so are the alert overlays
        self._rrr_sound(states)                             # nor does the reminder's sound need the panel
        visible = self._visible(cfg)
        self._sync_hotkey(cfg if visible and cfg["drawer"] and not self.hotkey_paused else None)
        if not visible:
            self.main.hide()
            self.clk.hide()
            self.loc.hide()
            self.drawer.hide()
            self.info["visible"] = False
            return
        pos = hud.position_of(cfg)
        mon = mons[min(pos["monitor"], len(mons) - 1)]
        snapped = cfg["snap_bottom"]
        snap = self.get_snapshot()
        pt = cursor()
        labels = self.get_labels()
        shown_cfg = dict(cfg, alerts=states, labels=labels)      # what the alert strip also needs
        al = hud.alerts(snap, shown_cfg)
        ctx = hud.context(snap, cfg)

        # main panel
        img = hud.render_main(snap, shown_cfg, k, now, self.fade, labels)
        self.main.drag = cfg["edit"] and not snapped        # snapped to the bottom middle: there is nothing to drag
        self.main.click_through(cfg["locked"] and not (cfg["edit"] and not snapped))
        over_main = inside(pt, self.main.rect()) if self.main.shown else False
        if snapped:
            wk = monitors(work=True)
            self.main.present(img, *bottom_middle(wk[min(pos["monitor"], len(wk) - 1)], img.size, k))
        elif cfg["edit"] and self.main.shown:
            self.main.present(img)                          # the system is moving it: do not fight the position
        else:
            x, y = placement(pos, mon, img.size, k)
            self.main.present(img, x, y)

        # clock window: directly to the left of the strip
        if cfg["clock"] and self.main.shown:
            cimg = hud.render_clock(datetime.datetime.now(), cfg, k, self.fade, ctx, hud.accent_for(snap), hud.accent2_for(snap))
            ml, mt, mr, mb = self.main.rect()
            self.clk.click_through(True)
            self.clk.present(cimg, ml - int(hud.CLK_GAP * k) - cimg.size[0], mb - cimg.size[1])
        else:
            self.clk.hide()

        # location window: directly to the right of the strip
        if cfg["place"] and self.main.shown:
            pimg = hud.render_place(hud.place_name(snap), cfg, k, self.fade, ctx, hud.accent_for(snap), hud.accent2_for(snap))
            ml, mt, mr, mb = self.main.rect()
            self.loc.click_through(True)
            self.loc.present(pimg, mr + int(hud.CLK_GAP * k), mb - pimg.size[1])
        else:
            self.loc.hide()

        # drawer
        over_drawer = False
        if cfg["drawer"]:
            over_drawer = self.drawer.shown and inside(pt, self.drawer.rect())
            if self.drawer_open:
                if over_drawer:
                    self._leave = None
                elif cfg["close_after"]:
                    self._leave = self._leave or now
                    if now - self._leave > cfg["close_after"]:
                        self.drawer_open, self._leave = False, None
            self._drawer_step(now, snap, cfg, k, mon, over_drawer)
        else:
            self.drawer.hide()
            self.drawer_open = False

        # calm fade: everything eases to the idle level unless something needs you or the pointer is here
        calm = not al and not over_main and not over_drawer and not cfg["edit"] and not self.drawer_open
        target = cfg["idle"] if calm else 1.0
        self.fade += (target - self.fade) * 0.18
        self.info.update(visible=True, context=ctx, monitors=len(mons), drawer_open=self.drawer_open, fade=round(self.fade, 2))

"""Windows drawn from one picture with per-pixel transparency ("layered" windows): the start picture and the HUD share this.

Only the Win32 calls and the drawing surface live here, with nothing heavy imported, so the start picture stays quick. Every call that takes or returns a
handle has its types declared: without them ctypes cuts a handle to 32 bits.
"""
import functools
import threading

from PIL import Image, ImageChops


@functools.cache
def _build():
    import ctypes
    from ctypes import wintypes as w
    # private DLL handles: setting argtypes on the shared ctypes.windll objects would change calls made by other code
    # in this process (pywebview's own user32 calls broke that way)
    u, g, k = (ctypes.WinDLL(n, use_last_error=True) for n in ("user32", "gdi32", "kernel32"))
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
    k.GetModuleHandleW.argtypes, k.GetModuleHandleW.restype = [w.LPCWSTR], w.HMODULE
    u.RegisterClassW.argtypes, u.RegisterClassW.restype = [ctypes.POINTER(WNDCLASS)], w.ATOM
    u.UnregisterClassW.argtypes = [w.LPCWSTR, w.HINSTANCE]
    u.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
    u.DestroyWindow.argtypes = [w.HWND]
    u.PeekMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint]
    u.TranslateMessage.argtypes = [ctypes.POINTER(w.MSG)]
    u.DispatchMessageW.argtypes, u.DispatchMessageW.restype = [ctypes.POINTER(w.MSG)], LRESULT
    u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    u.SystemParametersInfoW.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
    MONITORENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_int, w.HANDLE, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
    u.EnumDisplayMonitors.argtypes = [w.HDC, ctypes.POINTER(w.RECT), MONITORENUMPROC, w.LPARAM]
    u.GetMonitorInfoW.argtypes = [w.HANDLE, ctypes.POINTER(MONITORINFO)]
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
    return dict(ctypes=ctypes, w=w, u=u, g=g, k=k, WNDPROC=WNDPROC, WNDCLASS=WNDCLASS, BLEND=BLEND, BMIH=BMIH,
                MONITORINFO=MONITORINFO, MONITORENUMPROC=MONITORENUMPROC)


_lock = threading.Lock()


def load():
    """The ctypes setup, made once: the start picture and the HUD run on threads of their own."""
    with _lock:
        return _build()


def register(name, proc):
    """Register a window class. Returns the module handle that windows of it are made with. Keep `proc` alive as long as the class."""
    a = load()
    cls = a["WNDCLASS"]()
    cls.lpfnWndProc, cls.hInstance, cls.lpszClassName = proc, a["k"].GetModuleHandleW(None), name
    if not a["u"].RegisterClassW(a["ctypes"].byref(cls)):
        raise OSError("could not register a window class (error %d)" % a["ctypes"].get_last_error())
    return cls.hInstance


class Canvas:
    """The memory picture behind one layered window. Used, and closed, on the thread that made it."""

    def __init__(self):
        a = load()
        self.size, self._bmp, self._bits, self._old = (0, 0), None, None, None
        self._screen = a["u"].GetDC(None)
        self._mem = a["g"].CreateCompatibleDC(self._screen)

    def _resize(self, w, h):
        a = load()
        c = a["ctypes"]
        if self._bmp is not None and self.size == (w, h):
            return
        self._drop()
        bmi = a["BMIH"](c.sizeof(a["BMIH"]), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)          # top-down BGRA
        bits = c.c_void_p()
        bmp = a["g"].CreateDIBSection(self._screen, c.byref(bmi), 0, c.byref(bits), None, 0)
        if not bmp or not bits.value:                    # out of GDI memory: never copy pixels to a null pointer (it would kill the app)
            raise OSError("could not create a %dx%d window surface" % (w, h))
        self._bmp, self._bits, self.size = bmp, bits, (w, h)
        self._old = a["g"].SelectObject(self._mem, bmp)

    def draw(self, hwnd, img, pos=None, alpha=255):
        """Show `img` (straight-alpha RGBA) in the window; pos None leaves the window where it is. Returns False when Windows did not take it."""
        a = load()
        c, w = a["ctypes"], a["w"]
        iw, ih = img.size
        self._resize(iw, ih)
        r, g, b, al = img.split()
        pre = Image.merge("RGBA", (ImageChops.multiply(b, al), ImageChops.multiply(g, al), ImageChops.multiply(r, al), al))
        c.memmove(self._bits, pre.tobytes(), iw * ih * 4)
        return bool(a["u"].UpdateLayeredWindow(hwnd, self._screen, c.byref(w.POINT(*pos)) if pos else None, c.byref(w.SIZE(iw, ih)), self._mem,
                                               c.byref(w.POINT(0, 0)), 0, c.byref(a["BLEND"](0, 0, alpha, 1)), 2))          # ULW_ALPHA

    def _drop(self):
        a = load()
        if self._bmp is not None:
            a["g"].SelectObject(self._mem, self._old)
            a["g"].DeleteObject(self._bmp)
            self._bmp, self.size = None, (0, 0)

    def close(self):
        a = load()
        self._drop()
        if self._mem:
            a["g"].DeleteDC(self._mem)
            self._mem = None
        if self._screen:
            a["u"].ReleaseDC(None, self._screen)
            self._screen = None

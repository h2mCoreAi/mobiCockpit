"""Small Windows window effects for the native host (all through ctypes; every function is a quiet no-op when the
platform or the window does not support it, so the dashboard never depends on them).

  style_titlebar   dark title bar in the dashboard's colours (Windows 10 2004+ dark mode, Windows 11 caption colours)
  set_opacity      whole-window transparency, 0.3..1.0 (layered window)
  set_click_through  mouse clicks pass through the window to whatever is behind it
  hwnd_of          the native handle of a pywebview window
"""
import sys

OPACITY_MIN = 0.3

GWL_EXSTYLE = -20
WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x80000, 0x20
LWA_ALPHA = 0x2
# DwmSetWindowAttribute ids
DWMWA_DARK_MODE, DWMWA_BORDER, DWMWA_CAPTION, DWMWA_TEXT = 20, 34, 35, 36
# the dashboard header's colours, as COLORREF (0x00BBGGRR)
CAPTION_RGB, TEXT_RGB, BORDER_RGB = (7, 17, 26), (143, 166, 182), (26, 43, 58)


def per_monitor_aware():
    """Make the CALLING THREAD per-monitor DPI aware (v2). Do this at the start of a thread that creates windows or reads the cursor
    for them (the tray icon): its windows and GetCursorPos then agree on real pixels. Returns True when the thread is aware."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        u = _user32()
        u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        u.GetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        u.AreDpiAwarenessContextsEqual.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        return bool(u.AreDpiAwarenessContextsEqual(u.GetThreadDpiAwarenessContext(), ctypes.c_void_p(-4)))
    except Exception:
        return False


def menu_anchor(hwnd):
    """Where a popup menu owned by `hwnd` must be opened so that it appears at the mouse: (x, y, info). The cursor is read in
    real screen pixels (GetPhysicalCursorPos, whatever DPI mode this thread is in) and converted into the coordinate space of the
    window that owns the menu, which is the space TrackPopupMenuEx wants. `info` holds the raw numbers for the tray log."""
    import ctypes
    from ctypes import wintypes as w
    u = _user32()
    u.GetCursorPos.argtypes = [ctypes.POINTER(w.POINT)]
    u.GetPhysicalCursorPos.argtypes = [ctypes.POINTER(w.POINT)]
    u.PhysicalToLogicalPointForPerMonitorDPI.argtypes = [w.HWND, ctypes.POINTER(w.POINT)]
    logical, phys = w.POINT(), w.POINT()
    u.GetCursorPos(ctypes.byref(logical))
    info = {"GetCursorPos": (logical.x, logical.y)}
    point = w.POINT(logical.x, logical.y)
    try:
        if u.GetPhysicalCursorPos(ctypes.byref(phys)):
            info["GetPhysicalCursorPos"] = (phys.x, phys.y)
            point = w.POINT(phys.x, phys.y)
            if u.PhysicalToLogicalPointForPerMonitorDPI(hwnd, ctypes.byref(point)):
                info["for_menu_window"] = (point.x, point.y)
            else:
                point = w.POINT(logical.x, logical.y)
    except Exception as e:                                   # an old Windows without these calls: the plain cursor position
        info["error"] = type(e).__name__
        point = w.POINT(logical.x, logical.y)
    return point.x, point.y, info


def dpi_report(hwnd):
    """DPI state of the calling thread and of `hwnd` (awareness 0 unaware, 1 system, 2 per-monitor; DPI values), for tray.log.
    Quiet: returns {} when unsupported."""
    if sys.platform != "win32":
        return {}
    out = {}
    try:
        import ctypes
        u = _user32()
        u.GetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        u.GetAwarenessFromDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        u.GetWindowDpiAwarenessContext.restype = ctypes.c_void_p
        u.GetWindowDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        u.GetDpiForWindow.argtypes = [ctypes.c_void_p]
        out["thread_awareness"] = u.GetAwarenessFromDpiAwarenessContext(u.GetThreadDpiAwarenessContext())
        out["window_awareness"] = u.GetAwarenessFromDpiAwarenessContext(u.GetWindowDpiAwarenessContext(hwnd))
        out["window_dpi"] = u.GetDpiForWindow(hwnd)
        out["system_dpi"] = u.GetDpiForSystem()
    except Exception as e:
        out["error"] = type(e).__name__
    return out


def popup_menu_rect():
    """(left, top, right, bottom) in real pixels of the popup menu that is open right now, or None. Called from a helper thread (it
    makes itself per-monitor aware first) to log where Windows really put a tray menu."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes as w
        per_monitor_aware()
        u = _user32()
        u.FindWindowW.restype = w.HWND
        u.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
        u.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
        h = u.FindWindowW("#32768", None)
        if not h:
            return None
        r = w.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom
    except Exception:
        return None


def clamp_opacity(v, default=1.0):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    if v != v:                                           # NaN
        return default
    return min(1.0, max(OPACITY_MIN, v))


def _ref(rgb):
    return rgb[0] | rgb[1] << 8 | rgb[2] << 16


def hwnd_of(win):
    """Native window handle of a pywebview window, or None (not shown yet, or not the WinForms backend)."""
    try:
        h = int(win.native.Handle.ToInt64())
        return h or None
    except Exception:
        return None


_dll = {}


def _user32():
    import ctypes
    if "u" in _dll:
        return _dll["u"]
    u = _dll["u"] = ctypes.WinDLL("user32")        # private handle: argtypes here must not leak into other code
    u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    u.SetLayeredWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_ubyte, ctypes.c_uint]
    u.GetLayeredWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    return u


def style_titlebar(hwnd):
    """Dark title bar whose colour is the dashboard header's, so the window reads as one surface. Returns True when
    the dark mode attribute was accepted (Windows 11 also takes the caption, text and border colours)."""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        import ctypes
        dwm = ctypes.WinDLL("dwmapi")
        dwm.DwmSetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]

        def attr(i, v):
            val = ctypes.c_uint(v)
            return dwm.DwmSetWindowAttribute(hwnd, i, ctypes.byref(val), 4) == 0
        ok = attr(DWMWA_DARK_MODE, 1)
        attr(DWMWA_CAPTION, _ref(CAPTION_RGB))           # Windows 11 only: older builds return an error, which is fine
        attr(DWMWA_TEXT, _ref(TEXT_RGB))
        attr(DWMWA_BORDER, _ref(BORDER_RGB))
        return ok
    except Exception:
        return False


def set_opacity(hwnd, opacity):
    """Whole-window transparency (the page and the title bar). 1.0 removes the layered style again."""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        u = _user32()
        a = clamp_opacity(opacity)
        ex = u.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        if a >= 0.999 and not ex & WS_EX_TRANSPARENT:
            u.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex & ~WS_EX_LAYERED)
            return True
        u.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex | WS_EX_LAYERED)
        return bool(u.SetLayeredWindowAttributes(hwnd, 0, round(a * 255), LWA_ALPHA))
    except Exception:
        return False


def get_opacity(hwnd):
    """The opacity set on the window (1.0 when it is not layered). For tests and self-checks."""
    if sys.platform != "win32" or not hwnd:
        return None
    try:
        import ctypes
        u = _user32()
        if not u.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_LAYERED:
            return 1.0
        alpha = ctypes.c_ubyte()
        if not u.GetLayeredWindowAttributes(hwnd, None, ctypes.byref(alpha), None):
            return None
        return round(alpha.value / 255, 2)
    except Exception:
        return None


def is_click_through(hwnd):
    if sys.platform != "win32" or not hwnd:
        return None
    try:
        return bool(_user32().GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_TRANSPARENT)
    except Exception:
        return None


def set_click_through(hwnd, on, opacity=1.0):
    """While on, mouse clicks fall through to the window behind (a layered, transparent window). The window must
    stay layered, so a full-opacity ghost keeps alpha 255 instead of dropping the style."""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        u = _user32()
        ex = u.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        if on:
            u.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex | WS_EX_LAYERED | WS_EX_TRANSPARENT)
            return bool(u.SetLayeredWindowAttributes(hwnd, 0, round(clamp_opacity(opacity) * 255), LWA_ALPHA))
        u.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex & ~WS_EX_TRANSPARENT)
        return set_opacity(hwnd, opacity)
    except Exception:
        return False


def work_area(hwnd):
    """(left, top, right, bottom) of the work area (screen without the taskbar) of the monitor that holds `hwnd`, in the coordinate space
    of the calling thread's DPI mode, or None."""
    if sys.platform != "win32" or not hwnd:
        return None
    try:
        import ctypes
        from ctypes import wintypes as w
        u = _user32()

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", w.DWORD), ("rcMonitor", w.RECT), ("rcWork", w.RECT), ("dwFlags", w.DWORD)]
        u.MonitorFromWindow.restype = ctypes.c_void_p
        u.MonitorFromWindow.argtypes = [ctypes.c_void_p, w.DWORD]
        u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(mi)
        if not u.GetMonitorInfoW(u.MonitorFromWindow(hwnd, 2), ctypes.byref(mi)):       # 2 = the nearest monitor
            return None
        r = mi.rcWork
        return (r.left, r.top, r.right, r.bottom)
    except Exception:
        return None


def tile(hwnds, rects_for):
    """Place our own windows in a tidy layout on the monitor of the first one. `rects_for(area, n)` gives [(x, y, w, h)]. Everything is done in the
    first window's own DPI mode (the thread borrows it for the call), so its coordinates and the monitor's agree even with mixed scaling.
    Moves and resizes our own windows only; returns how many were placed."""
    if sys.platform != "win32" or not hwnds:
        return 0
    try:
        import ctypes
        u = _user32()
        u.GetWindowDpiAwarenessContext.restype = ctypes.c_void_p
        u.GetWindowDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
        u.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        old = u.SetThreadDpiAwarenessContext(u.GetWindowDpiAwarenessContext(hwnds[0]))
        try:
            area = work_area(hwnds[0])
            if not area:
                return 0
            placed = 0
            for h, (x, y, w, hh) in zip(hwnds, rects_for(area, len(hwnds))):
                u.ShowWindow(h, 9)                                  # SW_RESTORE: a minimised or maximised window cannot be placed
                if u.SetWindowPos(h, None, x, y, w, hh, 0x4 | 0x10):  # SWP_NOZORDER | SWP_NOACTIVATE
                    placed += 1
            return placed
        finally:
            if old:
                u.SetThreadDpiAwarenessContext(old)
    except Exception:
        return 0


def window_rect(hwnd):
    """(left, top, right, bottom) of a window as the calling thread's DPI mode sees it, or None. For self-checks."""
    if sys.platform != "win32" or not hwnd:
        return None
    try:
        from ctypes import wintypes as w
        import ctypes
        u = _user32()
        r = w.RECT()
        u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.RECT)]
        return (r.left, r.top, r.right, r.bottom) if u.GetWindowRect(hwnd, ctypes.byref(r)) else None
    except Exception:
        return None

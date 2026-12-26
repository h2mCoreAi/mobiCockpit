"""Running as administrator (owner, 2026-12-26, audit 1-07): it exists for the drawer hotkey over a game that itself runs as administrator, so everything
else that such a copy could be used for is off: tablet access, Launch Game and installing updates. The saved choices stay as they are."""


def is_admin():
    """True when this app runs elevated (as administrator). Windows lets a normal program neither receive hotkeys nor read key
    state while an elevated window, such as a game started as administrator, has the keyboard."""
    try:
        import ctypes
        return bool(ctypes.WinDLL("shell32").IsUserAnAdmin())
    except Exception:
        return False


def why_off(what):
    """The line the player reads where something is off for this reason."""
    return "mobiCockpit is running as administrator, so %s. Quit it and start it normally." % what

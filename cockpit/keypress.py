"""One tap = one press of the player's OWN key, for what the game's official calls do not offer (handbook rule 1, owner 2026-12-21 and 2026-12-31).

Only the ids in `KEYS`. The page names an id, never a key: the key is the player's own keyboard binding, read from their keybinds (read-only).
All required: off by default (`keys_on`; a tablet needs `keys_lan` too), one tap = one chord (no hold, repeat, macro, sequence or timing), only while the
Star Citizen window is in front (refused otherwise, focus is never taken) and the player is in a ship without the pause menu open, every press logged (id and result only). Chat and the other in-game
screens are not in the telemetry: with one of them open the key goes there, as it would from the keyboard.
Nothing in the telemetry ever causes a press: `press` is called by the web request of a tap and by nothing else.

It uses the plain Windows `SendInput` call. No keyboard hook (H2), and the game's process is never opened (H1). Windows throws such a press away without
saying so when the game runs as administrator and this app does not: the page then sees that the count did not fall.
"""
import ctypes
import logging
import threading
import time
from ctypes import wintypes as w

from . import keybinds

log = logging.getLogger(__name__)

# id -> the game's action. What the official calls do not offer: countermeasures, and since 2027-01-01 the Combat screen's targeting, missile count and power balance
# (owner, docs/DECISIONS.md 2026-12-31 and docs/DECK_PLAN.md section 9). No weapon fire and no missile launch.
KEYS = {"decoy": "v_weapon_countermeasure_decoy_launch", "noise": "v_weapon_countermeasure_noise_launch",
        "target_view": "v_target_cycle_in_view_fwd", "subtarget": "v_target_cycle_subitem_fwd", "target_unlock": "v_target_unlock",
        "missiles_more": "v_weapon_increase_max_missiles", "missiles_reset": "v_weapon_reset_max_missiles",
        "power_weapons": "v_engineering_assignment_weapons_increase", "power_shields": "v_engineering_assignment_shields_increase",
        "power_engines": "v_engineering_assignment_engine_increase", "power_balance": "v_engineering_assignment_reset"}
COUNT_TYPE = {"decoy": 1, "noise": 2}                   # weapons.countermeasures.type
MIN_GAP = 0.35                                          # seconds between two presses of the same button, as for the official actions
DOWN_SECONDS = 0.06                                     # how long the key is down: a few game frames, as a finger's tap
SAY = {"ok": "Sent", "off": "Key presses are off", "unknown_key": "Not a key this app presses", "rate_limited": "Too fast", "no_game": "No game connection",
       "not_in_ship": "Not in a ship", "menu": "The pause menu is open", "no_key": "No key set", "not_front": "Star Citizen is not in front", "error": "Windows refused the key"}

# the game's own key names -> (scan code, extended). Scan codes are places on the keyboard, as the game reads them, so the language of the keyboard does not matter.
_ROWS = (("1234567890", 0x02), ("qwertyuiop", 0x10), ("asdfghjkl", 0x1E), ("zxcvbnm", 0x2C))
SCAN = {ch: (first + i, False) for row, first in _ROWS for i, ch in enumerate(row)}
SCAN.update({"f%d" % n: (0x3A + n, False) for n in range(1, 11)})
SCAN.update({"f11": (0x57, False), "f12": (0x58, False), "minus": (0x0C, False), "equals": (0x0D, False), "backspace": (0x0E, False), "tab": (0x0F, False),
             "lbracket": (0x1A, False), "rbracket": (0x1B, False), "enter": (0x1C, False), "semicolon": (0x27, False), "apostrophe": (0x28, False),
             "grave": (0x29, False), "backslash": (0x2B, False), "comma": (0x33, False), "period": (0x34, False), "slash": (0x35, False), "space": (0x39, False),
             "np_0": (0x52, False), "np_1": (0x4F, False), "np_2": (0x50, False), "np_3": (0x51, False), "np_4": (0x4B, False), "np_5": (0x4C, False),
             "np_6": (0x4D, False), "np_7": (0x47, False), "np_8": (0x48, False), "np_9": (0x49, False), "np_add": (0x4E, False), "np_subtract": (0x4A, False),
             "np_multiply": (0x37, False), "np_period": (0x53, False), "np_divide": (0x35, True), "np_enter": (0x1C, True),
             "insert": (0x52, True), "delete": (0x53, True), "home": (0x47, True), "end": (0x4F, True), "pgup": (0x49, True), "pgdn": (0x51, True),
             "up": (0x48, True), "down": (0x50, True), "left": (0x4B, True), "right": (0x4D, True)})
MODIFIERS = {"lctrl": (0x1D, False), "rctrl": (0x1D, True), "lshift": (0x2A, False), "rshift": (0x36, False), "lalt": (0x38, False), "ralt": (0x38, True)}
# the keybinds come as readable text ("Left Alt + S"), made by keybinds.pretty_token: the same function gives the way back
_KEY_OF = {keybinds.pretty_token(t, "keyboard"): v for t, v in SCAN.items()}
_MOD_OF = {keybinds.pretty_token(t, "keyboard"): v for t, v in MODIFIERS.items()}


def chord(text):
    """`Left Alt + S` -> [(scan, extended), ...], modifiers first; None for anything that is not one key with modifiers before it."""
    parts = (text or "").split(" + ")
    mods, key = [_MOD_OF.get(p) for p in parts[:-1]], _KEY_OF.get(parts[-1])
    return None if key is None or None in mods else mods + [key]


class _MOUSE(ctypes.Structure):                         # never sent: it is the biggest member, so it gives INPUT the size Windows checks
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("data", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]


class _KEY(ctypes.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]


class _UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSE), ("ki", _KEY)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("u", _UNION)]


EXTENDED, KEYUP, SCANCODE = 0x1, 0x2, 0x8
_dll = None


def _user32():
    global _dll
    if _dll is None:
        u = ctypes.WinDLL("user32", use_last_error=True)        # a private handle: argtypes on the shared one break pywebview (handbook section 11)
        u.SendInput.argtypes, u.SendInput.restype = [w.UINT, ctypes.POINTER(INPUT), ctypes.c_int], w.UINT
        u.GetForegroundWindow.argtypes, u.GetForegroundWindow.restype = [], w.HWND
        u.GetWindowTextW.argtypes = u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
        _dll = u
    return _dll


def send_key(key, up):
    """One key down or up. True when Windows took it."""
    i = INPUT(type=1)
    i.u.ki = _KEY(0, key[0], SCANCODE | (EXTENDED if key[1] else 0) | (KEYUP if up else 0), 0, 0)
    return _user32().SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT)) == 1


def game_in_front():
    """True while Star Citizen's window has the keyboard. Window title and class only, as in hudwin.game_window_exists."""
    u = _user32()
    h = u.GetForegroundWindow()
    title, cls = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
    u.GetWindowTextW(h, title, 64)
    u.GetClassNameW(h, cls, 64)
    return title.value.startswith("Star Citizen") and cls.value == "CryENGINE"


def tap(keys, send=None, sleep=time.sleep):
    """Press the chord once and let go of everything that went down, whatever happens in between. True when Windows took every key."""
    send = send or send_key                             # looked up now, so that the tests' guard against a real key works
    down, ok = [], True
    try:
        for k in keys:
            down.append(k)                              # before sending: a key that may be down is always let go
            if not send(k, False):
                ok = False
                break
        if ok:
            sleep(DOWN_SECONDS)
    finally:
        for k in reversed(down):
            try:
                ok = send(k, True) and ok
            except Exception:
                ok = False
                log.exception("a key could not be let go")
    return ok


class KeyPress:
    """`get`/`put`: settings. `binds()`: the keybinds snapshot. `fields()`: the live telemetry values, None while offline. `note(name, status)`: the press log."""

    def __init__(self, get, put, binds, fields, note=None, front=game_in_front, press=tap, now=time.monotonic):
        self.get, self.put, self.binds, self.fields, self.note, self.front, self._tap, self.now = get, put, binds, fields, note, front, press, now
        self.lock, self.last = threading.Lock(), {}

    def enabled(self):
        return bool(self.get("keys_on"))

    def lan_ok(self):
        return self.enabled() and bool(self.get("keys_lan"))

    def bound(self, which):
        """(readable key, chord) of the player's first keyboard binding that is a plain key; ("", None) without one."""
        for row in self.binds()["actions"]:
            if row["action"] == KEYS[which]:
                for b in row["binds"]:
                    keys = chord(b["input"]) if b["kind"] == "keyboard" else None
                    if keys:
                        return b["input"], keys
        return "", None

    def counts(self):
        """{"decoy": n, "noise": n} as the game sends them; None for one it does not send."""
        f, out = self.fields() or {}, dict.fromkeys(COUNT_TYPE)
        for base in ["4.5"] + ["4.5[%d]" % i for i in range(8)]:
            for which, t in COUNT_TYPE.items():
                if f.get(base + ".1") == t:
                    out[which] = (out[which] or 0) + int(f.get(base + ".2") or 0)
        return out

    def view(self):
        on = self.enabled()
        return {"on": on, "lan": bool(self.get("keys_lan")), "keys": {k: self.bound(k)[0] for k in KEYS} if on else {}, "counts": self.counts() if on else {}}

    def press(self, which):
        """One tap. Returns {ok, status, say}; "ok" means Windows took the key, not that the game launched anything (the count tells)."""
        if not self.enabled():
            return self._res("off")
        if which not in KEYS:
            return self._res("unknown_key")
        with self.lock:                                 # one chord at a time: two taps together must not mix their modifiers
            t = self.now()
            if t - self.last.get(which, -1e9) < MIN_GAP:
                return self._res("rate_limited")
            self.last[which] = t
            return self._res(self._try(which), which)

    def _try(self, which):
        try:
            f = self.fields()
            if f is None:
                return "no_game"
            if not (f.get("3.2.1") or f.get("3.2.2")):
                return "not_in_ship"
            if f.get("9.2"):
                return "menu"
            keys = self.bound(which)[1]
            if not keys:
                return "no_key"
            if not self.front():                        # last, right before the press
                return "not_front"
            return "ok" if self._tap(keys) else "error"
        except Exception:
            log.exception("a key press failed")
            return "error"

    def _res(self, status, which=None):
        if which and self.note:
            self.note("key_" + which, status)
        return {"ok": status == "ok", "status": status, "say": SAY[status]}

    def act(self, want):
        """The /api/key hook. GET (want None): the view. POST: {"key": id} or {"set": {"keys_on": bool, "keys_lan": bool}}."""
        if want is None:
            return self.view()
        if "key" in want:
            return self.press(want["key"])
        self.put(dict(want["set"]))
        return self.view()


def for_app(settings, state, binds, note, mock=None):
    """The app's one KeyPress. With made-up telemetry (`mock`: what a launch does there, mock.launch) no real key is ever pressed, whatever window is in
    front, and the player's own keybinds are not used: F1 is the first of KEYS, and so on; a tap on the decoy or noise lowers the made-up count."""
    def live():
        s = state.snapshot()
        return s["fields"] if s["connected"] else None
    fake = {}
    if mock:
        rows = [{"action": action, "binds": [{"kind": "keyboard", "input": "F%d" % n}]} for n, action in enumerate(KEYS.values(), 1)]
        ids = {str([SCAN["f%d" % n]]): which for n, which in enumerate(KEYS, 1)}

        def made_up(keys):
            which = ids[str(keys)]
            if which in COUNT_TYPE:
                mock(COUNT_TYPE[which])
            return True
        binds = lambda: {"actions": rows}  # noqa: E731
        fake = {"front": lambda: True, "press": made_up}
    return KeyPress(lambda k: settings.get().get(k), lambda d: settings.update(d, trusted=True), binds, live, note, **fake)

"""One tap = one press of the player's own countermeasure key (rule 1, owner 2026-12-21 and 2026-12-31): off by default, two ids only, every refusal,
the keys always let go, and the endpoint's gates. Nothing here sends a real key: `send` is always a fake."""
import ctypes
import json
import os
import pathlib
import re
import sys
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import keybinds, keypress, settings, web  # noqa: E402
import paired  # noqa: E402  (tests/paired.py)
from cockpit.state import State  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHIP = {"3.2.2": "RSI_Aurora_MR", "4.5[0].1": 1, "4.5[0].2": 24, "4.5[1].1": 2, "4.5[1].2": 6}


def refuse_real_keys(*a):
    raise AssertionError("a test tried to send a real key")


keypress.send_key = refuse_real_keys


def row(which, *binds):
    return {"action": keypress.KEYS[which], "binds": [{"kind": k, "input": t} for k, t in binds]}


def make(on=True, lan=False, rows=None, fields=SHIP, front=True):
    cfg, t, sent, notes = {"keys_on": on, "keys_lan": lan}, [100.0], [], []
    rows = rows if rows is not None else [row("decoy", ("joystick", "Button 15"), ("keyboard", "Left Alt + F9")), row("noise", ("joystick", "Button 3"))]
    k = keypress.KeyPress(cfg.get, cfg.update, lambda: {"actions": rows}, lambda: fields, lambda n, s: notes.append((n, s)),
                          lambda: front, lambda keys: sent.append(keys) or True, lambda: t[0])
    return k, sent, notes, t, cfg


def test_off_by_default_and_nothing_is_pressed_while_off():
    assert "keys_on" not in settings.BROWSER.pattern and "keys_lan" not in settings.BROWSER.pattern        # the page's settings call cannot switch it on
    k, sent, notes, _, _ = make(on=None)
    assert k.press("decoy")["status"] == "off" and not sent and not notes and not k.lan_ok()
    assert k.view() == {"on": False, "lan": False, "keys": {}, "counts": {}}


def test_a_tap_presses_the_player_s_own_keyboard_key_once():
    k, sent, notes, _, _ = make()
    assert k.press("decoy")["ok"] and sent == [[keypress.MODIFIERS["lalt"], keypress.SCAN["f9"]]] and notes == [("key_decoy", "ok")]
    assert {a: b for a, b in k.view()["keys"].items() if b} == {"decoy": "Left Alt + F9"} and set(k.view()["keys"]) == set(keypress.KEYS) and k.view()["counts"] == {"decoy": 24, "noise": 6}


def test_only_our_own_ids_are_accepted():
    k, sent, _, _, _ = make()
    assert len(keypress.KEYS) == 11 and all(len(k) <= 16 for k in keypress.KEYS)                # web.py takes ids of up to 16 characters
    assert not any(w in a for a in keypress.KEYS.values() for w in ("launch_missile", "fire", "attack", "eject", "destruct", "emp"))      # no weapon fire, nothing that ends the flight
    for bad in ("", "f9", "v_eject", "Left Alt + F4", keypress.KEYS["decoy"]):
        assert k.press(bad)["status"] == "unknown_key", bad
    assert not sent


def test_every_refusal_says_why_and_presses_nothing():
    for status, kw in (("no_game", {"fields": None}), ("not_in_ship", {"fields": {"6.2.1": 1}}), ("menu", {"fields": {**SHIP, "9.2": True}}),
                       ("not_front", {"front": False}), ("no_key", {"rows": []}), ("no_key", {"rows": [row("decoy", ("keyboard", "Wheel Up"))]})):
        k, sent, notes, _, _ = make(**kw)
        r = k.press("decoy")
        assert r["status"] == status and not r["ok"] and r["say"] and not sent and notes == [("key_decoy", status)], status
    k, sent, _, _, _ = make()
    assert k.press("noise")["status"] == "no_key" and not sent                       # a joystick button is not a key


def test_a_quick_second_tap_is_refused():
    k, sent, _, t, _ = make()
    assert k.press("decoy")["ok"] and k.press("decoy")["status"] == "rate_limited" and len(sent) == 1
    t[0] += 0.4
    assert k.press("decoy")["ok"] and len(sent) == 2


def test_the_readable_keys_lead_back_to_the_right_ones():
    assert len(keypress._KEY_OF) == len(keypress.SCAN) and len(keypress._MOD_OF) == 6           # no two keys share a text
    for raw in ("f9", "np_5", "lbracket", "a", "pgup", "np_divide", "ralt+np_8", "lalt+lctrl+s", "minus", "x"):
        *mods, key = raw.split("+")
        assert keypress.chord(keybinds.pretty_token(raw, "keyboard")) == [keypress.MODIFIERS[m] for m in mods] + [keypress.SCAN[key]], raw
    for bad in ("", None, "Left Alt", "Mouse 4", "Left Alt + Wheel Up", "A + S", "Button 15"):
        assert keypress.chord(bad) is None, bad


def test_every_key_that_went_down_is_let_go():
    chord, log = [("alt", 0), ("x", 0)], []

    def send(key, up, fail=None):
        log.append((key[0], up))
        if fail and key[0] == fail and not up:
            raise OSError("no")
        return True
    naps = []
    assert keypress.tap(chord, send, naps.append) and log == [("alt", False), ("x", False), ("x", True), ("alt", True)] and naps == [keypress.DOWN_SECONDS]
    log.clear()
    try:
        keypress.tap(chord, lambda k, up: send(k, up, "x"), naps.append)
        raise AssertionError("the error must be reported")
    except OSError:
        pass
    assert ("alt", True) in log and ("x", True) in log
    log.clear()
    assert keypress.tap(chord, lambda k, up: send(k, up) and (up or k[0] != "alt"), naps.append) is False         # Windows refused the first key
    assert ("x", False) not in log and log[-1] == ("alt", True)


def test_the_windows_structure_has_the_size_windows_checks():
    assert ctypes.sizeof(keypress.INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)


def test_only_a_web_tap_can_press_a_key():
    """Telemetry never presses anything: no other file of the app calls KeyPress.press or the sender."""
    for p in (ROOT / "cockpit").glob("*.py"):
        text = p.read_text(encoding="utf-8")
        if p.name != "keypress.py":
            assert "SendInput" not in text and "send_key" not in text and "keys.press" not in text and "keypress.tap" not in text, p.name
        assert "SetWindowsHookEx" not in text and "keybd_event" not in text, p.name
    page = (ROOT / "cockpit" / "static" / "keytest.html").read_text(encoding="utf-8")
    assert len(re.findall(r"call\(\{ key:", page)) == 1 and ".onclick = async () => {" in page


def test_the_app_s_wiring_never_presses_a_real_key_with_made_up_telemetry():
    class Store:
        cfg = {"keys_on": True}

        def get(self):
            return self.cfg

    state, rows = State(), lambda: {"actions": [row("decoy", ("keyboard", "F9"))]}
    real_front, asked, launched = keypress.game_in_front, [], []
    keypress.game_in_front = lambda: asked.append(1) or True
    try:
        mock, game = (keypress.for_app(Store(), state, rows, None, m) for m in (lambda kind: launched.append(kind), None))
        assert mock.press("decoy")["status"] == game.press("decoy")["status"] == "no_game"       # not connected
        state.update(dict(SHIP))
        state.set_status(True, "streaming")
        mock.last.clear()
        assert mock.press("decoy")["ok"] and mock.press("noise")["ok"] and mock.press("power_balance")["ok"] and launched == [1, 2]      # the guard at the top would have failed this if it reached the sender
        assert game._tap is keypress.tap and mock._tap is not keypress.tap
        state.set_status(False, "offline")
        mock.last.clear()
        assert mock.press("decoy")["status"] == "no_game"                            # the last values are kept, but the connection is gone
    finally:
        keypress.game_in_front = real_front
    try:
        keypress.tap([keypress.SCAN["f9"]])
        raise RuntimeError("the guard against real keys does not work")
    except AssertionError:
        pass


def test_the_endpoint_s_gates():
    k, sent, _, t, cfg = make()
    heard, real = [], web.is_loopback
    srv = web.make_server("127.0.0.1", 0, State(), hooks={"key": k.act, "key_lan": k.lan_ok, "tap_sound": heard.append, "pairing": paired.everyone()})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_address[1]

    def req(body=None, origin=None, path="/api/key"):
        r = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                   headers={"Content-Type": "application/json", **({"Origin": origin} if origin else {})})
        try:
            with urllib.request.urlopen(r, timeout=5) as f:
                return f.status, f.read()
        except urllib.error.HTTPError as e:
            return e.code, b""
    try:
        for bad in ({}, {"key": 5}, {"key": "decoy", "hold": 1}, {"key": "a" * 17}, {"set": {}}, {"set": {"actions_on": True}}, {"set": {"keys_on": 1}}, ["key"]):
            assert req(bad)[0] == 400, bad
        assert req({"key": "decoy"}, origin="http://evil.example")[0] == 403 and not sent
        assert json.loads(req({"key": "decoy"})[1])["ok"] and len(sent) == 1 and heard == []
        assert b"Key press test" in req(path="/keytest")[1]
        web.is_loopback = lambda ip: False                                           # from here on as a paired tablet
        cfg["actions_on"] = cfg["actions_lan"] = True
        t[0] += 1
        assert req({"key": "decoy"})[0] == 403 and len(sent) == 1                     # the ship buttons' tablet switch does not count here
        cfg["keys_lan"] = True
        assert json.loads(req({"key": "decoy"})[1])["ok"] and len(sent) == 2 and heard == [True]
        assert req({"set": {"keys_on": True}})[0] == 403                              # the switches: on the PC only
        cfg["keys_on"] = False
        assert req({"key": "decoy"})[0] == 403 and len(sent) == 2
    finally:
        web.is_loopback = real
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

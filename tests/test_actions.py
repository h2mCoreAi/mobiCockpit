"""Tap-to-act buttons (rule 1, owner 2026-12-19): the wire encoding, the allowlist, off by default, one tap = one action, the press log and the
endpoint's loopback / tablet gating. The game is a fake transport: nothing is ever sent to a real game."""
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import actions  # noqa: E402
import paired  # noqa: E402  (tests/paired.py)
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402


def item(name, cat="spaceship_power", hold=False):
    inner = b"\x0a" + bytes([len(name)]) + name.encode() + b"\x12" + bytes([len(cat)]) + cat.encode() + (b"\x18\x01" if hold else b"")
    return b"\x0a" + bytes([len(inner)]) + inner


LIST = b"".join(item(n) for n in ("v_power_toggle_shields", "v_master_mode_set_scm", "v_self_destruct", "v_eject")) + item("foip_viewownplayer", hold=True)


class Game:
    """A fake game: lists some actions, records what is pressed, answers with a status number."""

    def __init__(self, status=1):
        self.pressed, self.listed, self.status = [], 0, status

    def __call__(self, method, payload):
        if method == "ListTriggerableActions":
            self.listed += 1
            return LIST
        assert method == "TriggerGameAction"
        self.pressed.append(payload)
        return b"\x08" + bytes([self.status]) + b"\x12\x02hi"


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def make(on=True, lan=False, status=1, log=None):
    cfg, game, clock = {"actions_on": on, "actions_lan": lan}, Game(status), Clock()
    return actions.Actions(cfg.get, lambda d: cfg.update(d), None, log, game, clock), game, clock, cfg


def test_the_request_is_a_tap_never_a_hold():
    assert actions.encode_trigger("v_vtol_toggle") == b"\x0a\x0dv_vtol_toggle"                       # only field 1; no hold_ms (field 2) is ever sent
    assert actions.decode_trigger(b"\x08\x04\x12\x02hi") == ("rate_limited", "hi")
    assert actions.decode_list(LIST)["foip_viewownplayer"] == ("spaceship_power", True)


def test_off_by_default_and_nothing_is_sent_while_off():
    a, game, _, _ = make(on=False)
    assert a.press("v_power_toggle_shields")["status"] == "off" and game.pressed == [] and game.listed == 0
    assert a.view()["on"] is False and a.view()["buttons"] == [] and game.listed == 0   # the game is not even asked while off


def test_only_listed_allowlisted_names_can_be_pressed():
    a, game, clock, _ = make()
    assert [b["name"] for b in a.view()["buttons"]] == ["v_power_toggle_shields", "v_master_mode_set_scm"]   # listed by the game and on our allowlist
    for bad in ("v_self_destruct", "v_eject", "foip_viewownplayer", "v_salvage_toggle_gimbal_mode", "v_enter_remote_turret_1", "nonsense", ""):
        clock.t += 1
        assert a.press(bad)["status"] == "unknown_action", bad
    assert game.pressed == []
    assert a.press("v_master_mode_set_scm")["ok"] and game.pressed == [actions.encode_trigger("v_master_mode_set_scm")]
    a2, game2, _, _ = make()
    game2.__class__ = type("Empty", (Game,), {"__call__": lambda s, m, p: b"" if m == "ListTriggerableActions" else b"\x08\x01"})
    assert a2.press("v_power_toggle_shields")["status"] == "not_listed"                              # the game does not offer it now: nothing is sent


def test_one_tap_is_one_action_and_a_quick_second_is_refused():
    a, game, clock, _ = make()
    assert a.press("v_power_toggle_shields")["ok"]
    assert a.press("v_power_toggle_shields")["status"] == "rate_limited" and len(game.pressed) == 1
    clock.t += 1
    assert a.press("v_power_toggle_shields")["ok"] and len(game.pressed) == 2


def test_the_game_s_answer_is_passed_on_and_every_press_is_logged_by_name_only():
    with tempfile.TemporaryDirectory() as d:
        log = os.path.join(d, "logs", "actions.log")
        a, game, clock, _ = make(status=7, log=__import__("pathlib").Path(log))
        r = a.press("v_power_toggle_shields")
        assert not r["ok"] and r["status"] == "filtered" and "menu" in r["say"]
        clock.t += 1
        a.press("v_nope")
        lines = open(log, encoding="utf-8").read().splitlines()
        assert len(lines) == 1 and lines[0].endswith("v_power_toggle_shields filtered")                  # a name that is not ours never reaches the game and is not logged


def test_a_lost_game_or_a_refusal_is_reported_not_raised():
    def gone(method, payload):
        raise ConnectionError("no_game")
    cfg = {"actions_on": True}
    a = actions.Actions(cfg.get, None, None, None, gone, Clock())
    assert a.press("v_power_toggle_shields")["status"] == "no_game" and a.view()["error"] == "no_game"


def test_endpoint_taps_for_the_pc_and_for_a_tablet_only_when_allowed():
    a, game, clock, cfg = make()
    srv = make_server("127.0.0.1", 8788, State(), hooks={"action": a.act, "action_lan": a.lan_ok})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    u = "http://127.0.0.1:8788/api/action"
    def req(body=None, origin=None):
        r = urllib.request.Request(u, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json", **({"Origin": origin} if origin else {})})
        try:
            with urllib.request.urlopen(r, timeout=5) as f:
                return f.status, json.loads(f.read())
        except urllib.error.HTTPError as e:
            return e.code, None
    try:
        code, view = req()
        assert code == 200 and view["on"] and len(view["buttons"]) == 2
        for bad in ({}, {"press": 5}, {"press": "x", "hold": 1}, {"press": "a" * 65}, {"set": {"other": True}}, {"set": {"actions_on": "yes"}}, ["press"]):
            assert req(bad)[0] == 400, bad
        assert req({"press": "v_vtol_toggle"}, origin="http://evil.example")[0] == 403                # another website cannot tap
        assert req({"press": "v_power_toggle_shields"})[1]["ok"]
        code, view = req({"set": {"actions_on": False}})
        assert code == 200 and not view["on"] and cfg["actions_on"] is False and not a.lan_ok()
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_allowlist_has_only_flying_and_fighting_taps():
    foot = ("toggleEquipHelmet", "toggle_flashlight", "visor_wipe", "mobiglas", "v_starmap")
    for name in actions.BUTTONS:
        assert (name.startswith("v_") or name in foot) and not any(w in name.lower() for w in ("eject", "self_destruct", "emergency", "remote_turret", "salvage", "mining", "emote", "countermeasure")), name
    assert len(actions.BUTTONS) == 73 and all(len(v) == 2 for v in actions.BUTTONS.values())
    assert sorted(n for n, v in actions.BUTTONS.items() if v[1] == "foot") == sorted(foot)                        # the five on-foot taps, and only those, are the "foot" group
    import re                                                                                                       # the page's on-foot strip lists exactly the same names
    page = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cockpit", "static", "index.html"), encoding="utf-8").read()
    m = re.search(r"const FOOT_BTNS = \[([^\]]*)\]", page)
    assert m and sorted(re.findall(r'"(\w+)"', m.group(1))) == sorted(foot)


def test_a_tablet_needs_its_own_switch():
    a, _, _, cfg = make(lan=False)
    assert not a.lan_ok()
    cfg["actions_lan"] = True
    assert a.lan_ok()
    cfg["actions_on"] = False
    assert not a.lan_ok()                                                                           # the tablet switch means nothing while the buttons are off


def test_a_tablet_s_tap_ticks_on_the_pc_and_the_pc_s_own_does_not():
    from cockpit import web
    a, game, clock, cfg = make()
    heard, real = [], web.is_loopback
    srv = make_server("127.0.0.1", 8788, State(), hooks={"action": a.act, "action_lan": a.lan_ok, "tap_sound": heard.append, "pairing": paired.everyone()})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    def tap(name):
        r = urllib.request.Request("http://127.0.0.1:8788/api/action", data=json.dumps({"press": name}).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=5) as f:
            return json.loads(f.read())
    try:
        assert tap("v_power_toggle_shields")["ok"] and heard == []                       # the PC's page makes its own tick
        cfg["actions_lan"] = True
        web.is_loopback = lambda ip: False                                                # as if the tap came from a tablet
        assert not tap("no_such_button")["ok"] and heard == [False]
    finally:
        web.is_loopback = real
        srv.shutdown()
        srv.server_close()


def test_a_tablet_may_silence_the_alarms_and_another_website_may_not():
    from cockpit import web
    real = web.is_loopback
    srv = make_server("127.0.0.1", 8788, State(), hooks={"pairing": paired.everyone()})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    def post(origin=None):
        r = urllib.request.Request("http://127.0.0.1:8788/api/silence", data=b"", method="POST", headers={"Origin": origin} if origin else {})
        try:
            with urllib.request.urlopen(r, timeout=5) as f:
                return f.status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        web.is_loopback = lambda ip: False
        assert post() == 200 and post("http://evil.example") == 403
    finally:
        web.is_loopback = real
        srv.shutdown()
        srv.server_close()


def test_one_switch_turns_every_button_on_or_off_and_only_on_the_pc():
    from cockpit import settings, web
    a, game, _, cfg = make(on=False)
    assert actions.control(a) == {"on": False, "some": False} and game.listed == 0
    cfg["actions_on"] = True                                                              # a file from before the switches became one
    assert actions.control(a) == {"on": False, "some": True}
    assert all(settings.ALLOWED.match(k) and not settings.BROWSER.match(k) for k in actions.CONTROL)         # saved, but never by the page's settings call
    real = web.is_loopback
    srv = make_server("127.0.0.1", 0, State(), hooks={"action": a.act, "action_lan": a.lan_ok, "control": lambda want=None: actions.control(a, want), "pairing": paired.everyone()})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    def req(body=None, origin=None):
        r = urllib.request.Request("http://127.0.0.1:%d/api/control" % srv.server_address[1], data=None if body is None else json.dumps(body).encode(),
                                   headers={"Content-Type": "application/json", **({"Origin": origin} if origin else {})})
        try:
            with urllib.request.urlopen(r, timeout=5) as f:
                return f.status, json.loads(f.read())
        except urllib.error.HTTPError as e:
            return e.code, None
    try:
        for bad in ({}, {"set": 1}, {"set": "true"}, {"set": True, "x": 1}, [True]):
            assert req(bad)[0] == 400, bad
        assert req({"set": True}, origin="http://evil.example")[0] == 403 and not cfg.get("keys_on")
        assert req({"set": True}) == (200, {"on": True, "some": True}) and all(cfg[k] is True for k in actions.CONTROL)
        web.is_loopback = lambda ip: False                                                # a paired tablet may look, not switch, though taps are allowed
        assert a.lan_ok() and req()[1]["on"] and req({"set": False})[0] == 403 and cfg["keys_on"]
        web.is_loopback = real
        assert req({"set": False}) == (200, {"on": False, "some": False}) and not any(cfg[k] for k in actions.CONTROL)
    finally:
        web.is_loopback = real
        srv.shutdown()
        srv.server_close()


def test_a_tap_the_deck_turned_away_is_logged_in_our_own_words_only():
    import pathlib
    import re
    from cockpit import web
    path = pathlib.Path(tempfile.mkdtemp()) / "actions.log"
    a, game, _, _ = make(on=False, log=path)
    assert actions.tap_note(a, "v_lights", "Not in a ship") and actions.tap_note(a, "decoy", "No launch seen")
    for name, why in (("v_eject", "Locked"), ("v_lights", "my own text"), ("v_lights\nfake ok", "Locked"), ("", "")):
        assert not actions.tap_note(a, name, why), (name, why)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert [x[20:] for x in lines] == ["v_lights turned away: Not in a ship", "decoy after sending: No launch seen"] and game.pressed == [] and game.listed == 0
    deck = (web.STATIC / "deck.js").read_text(encoding="utf-8")                         # every reason the Deck can give is one the log takes
    said = set(re.findall(r'turnAway\([\w.]+, "([^"]+)"\)', deck)) | set(re.findall(r'"([A-Z][^"]+)"', deck[deck.index("const OFF = "):deck.index("// ---- feedback")]))
    said |= set(re.findall(r'armistice\(\) \? "([^"]+)" : "([^"]+)"', deck)[0])
    said |= set(re.findall(r'"([^"]+)"', re.search(r"const UNLOGGED = \[([^\]]+)\]", deck).group(1)))
    known = set(actions.TURNED_AWAY + actions.NO_RESULT)
    assert {"Locked", "Keep holding", "Not in a ship", "No key set", "Too fast", "No answer"} <= said <= known, said - known
    from cockpit import keypress
    assert {actions.SAY["off"], actions.SAY["rate_limited"], keypress.SAY["off"], keypress.SAY["rate_limited"]} <= known      # what the server refuses without a line of its own
    real = web.is_loopback
    srv = make_server("127.0.0.1", 0, State(), hooks={"tapnote": lambda n, w: actions.tap_note(a, n, w), "pairing": paired.everyone()})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    def post(body, origin=None):
        r = urllib.request.Request("http://127.0.0.1:%d/api/tapnote" % srv.server_address[1], data=json.dumps(body).encode(),
                                   headers={"Content-Type": "application/json", **({"Origin": origin} if origin else {})})
        try:
            with urllib.request.urlopen(r, timeout=5) as f:
                return f.status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        web.is_loopback = lambda ip: False                                                # a paired tablet may
        assert post({"name": "v_lights", "why": "Locked"}) == 200 and post({"name": "v_lights", "why": "Locked"}, "http://evil.example") == 403
        for bad in ({}, {"name": "v_lights"}, {"name": "v_lights", "why": 1}, {"name": "x", "why": "Locked"}, {"name": "v_lights", "why": "Locked", "z": 1}, []):
            assert post(bad) == 400, bad
        assert len(path.read_text(encoding="utf-8").splitlines()) == 3
    finally:
        web.is_loopback = real
        srv.shutdown()
        srv.server_close()


def test_the_page_s_on_and_off_names_are_ours_and_the_right_way_round():
    import re
    from cockpit import web
    page = (web.STATIC / "index.html").read_text(encoding="utf-8")
    body = re.search(r"const ONOFF = \{(.*?)\};", page, re.S).group(1)
    pairs = {k: (b + "_on", b + "_off") for k, b in re.findall(r'(\w+): onOffOf\("(\w+)"\)', body)}
    assert re.search(r'v_toggle_all_doorlocks: \["v_lock_all_doors", "v_unlock_all_doors"\]', body)                # on means locked
    assert len(pairs) == 6 and all(k in actions.BUTTONS and set(v) <= set(actions.BUTTONS) for k, v in pairs.items()), pairs
    assert page.count("actTap.has(n)) return") == 1 and page.count("pressName(n)") == 3 and "ONOFF" not in (web.STATIC / "deck.js").read_text(encoding="utf-8")        # both tabs go through pressName; only the on-foot buttons, which have no on and off, do not


def test_the_log_has_a_size_limit():
    import pathlib
    import tempfile
    path, keep = pathlib.Path(tempfile.mkdtemp()) / "actions.log", actions.LOG_MAX
    actions.LOG_MAX = 200
    try:
        a = actions.Actions({}.get, log_path=path)
        for i in range(60):
            a._log("press_%02d" % i, "ok")
    finally:
        actions.LOG_MAX = keep
    assert sorted(p.name for p in path.parent.iterdir()) == ["actions.log", "actions.log.1"]
    assert all(p.stat().st_size < 260 for p in path.parent.iterdir()) and "press_59 ok" in path.read_text(encoding="utf-8")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

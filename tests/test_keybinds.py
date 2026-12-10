"""The read-only keybind list (rule 2): parsing a synthetic action map, readable names, cleared binds, device names, the cache,
a damaged or oversized file, and the read-only endpoint. No real game file is touched; everything is a temp folder."""
import json
import os
import pathlib
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import keybinds  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402

XML = """<ActionMaps>
 <ActionProfiles version="1" optionsVersion="2" rebindVersion="2" profileName="default">
  <deviceoptions name=" Test Stick    {0201231D-0000-0000-0000-504944564944}"><option input="y" deadzone="0.2"/></deviceoptions>
  <options type="keyboard" instance="1" Product="Keyboard  {6F1D2B61-D5A0-11CF-BFC7-444553540000}"/>
  <options type="gamepad" instance="1" Product="Controller (Gamepad)"/>
  <options type="joystick" instance="1" Product=" Test Stick    {0201231D-0000-0000-0000-504944564944}"/>
  <options type="joystick" instance="2"/>
  <actionmap name="spaceship_general">
   <action name="v_close_all_doors"><rebind input="kb1_rctrl+lbracket"/><rebind input="js2_ "/></action>
   <action name="v_flightready"><rebind input="js1_button29"/></action>
   <action name="v_self_destruct"><rebind input="js2_ "/></action>
  </actionmap>
  <actionmap name="spaceship_movement">
   <action name="v_strafe_lateral"><rebind input="js1_x"/><rebind input="gp1_shoulderl+a"/></action>
   <action name="v_toggle_landing_system"><rebind input="kb1_f4"/><rebind input="mo1_mouse4"/></action>
  </actionmap>
 </ActionProfiles>
</ActionMaps>
"""


def game_with(text=XML):
    root = pathlib.Path(tempfile.mkdtemp())
    p = root.joinpath(*keybinds.REL)
    p.parent.mkdir(parents=True)
    if text is not None:
        p.write_text(text, encoding="utf-8")
    return root, p


def test_parse_names_inputs_devices_and_cleared_binds():
    d = keybinds.parse(XML)
    acts = {a["action"]: a for a in d["actions"]}
    assert len(acts) == 5
    doors = acts["v_close_all_doors"]
    assert doors["label"] == "Close all doors" and doors["map_label"] == "Spaceship general"
    assert [(b["kind"], b["input"]) for b in doors["binds"]] == [("keyboard", "Right Ctrl + [")]        # the blank js2_ is a cleared bind, not shown
    assert acts["v_self_destruct"]["cleared"] and acts["v_self_destruct"]["binds"] == []
    fr = acts["v_flightready"]["binds"][0]
    assert (fr["kind"], fr["input"], fr["device"]) == ("joystick", "Button 29", "Test Stick")       # the product name, without the GUID
    assert acts["v_strafe_lateral"]["binds"][0]["input"] == "X axis"
    assert acts["v_toggle_landing_system"]["binds"][1] == {"kind": "mouse", "instance": 1, "device": "", "input": "Mouse 4"}
    assert acts["v_toggle_landing_system"]["binds"][0]["input"] == "F4"
    assert [(x["kind"], x["name"]) for x in d["devices"]] == [("gamepad", "Controller (Gamepad)"), ("joystick", "Test Stick"), ("keyboard", "Keyboard")]
    keys = [(a["map_label"].lower(), a["label"].lower()) for a in d["actions"]]
    assert keys == sorted(keys)


def test_pretty_helpers_invent_nothing():
    assert keybinds.pretty("v_toggle_all_doorlocks") == "Toggle all doorlocks"
    assert keybinds.pretty("fps_mfd_next") == "MFD next"
    assert keybinds.pretty("") == ""
    assert keybinds.pretty_input("js1_hat1_up") == ("joystick", 1, "Hat1_up")
    assert keybinds.pretty_input("kb1_np_5") == ("keyboard", 1, "Numpad 5")
    assert keybinds.pretty_input("js3_ ")[2] == ""
    assert keybinds.pretty_input("weird")[2] == "weird"


def test_parse_refuses_things_that_are_not_action_maps():
    for bad in ("not xml at all", "<Other/>", ""):
        try:
            keybinds.parse(bad)
        except ValueError:
            continue
        raise AssertionError("accepted %r" % bad)


def test_snapshot_found_missing_cached_and_damaged():
    kb = keybinds.Keybinds(lambda: None)
    assert kb.snapshot()["found"] is False                      # no game folder
    root, p = game_with()
    kb = keybinds.Keybinds(lambda: root)
    s = kb.snapshot()
    assert s["found"] and s["error"] is None and s["count"] == 4 and len(s["actions"]) == 5
    first = kb._data
    assert kb.snapshot()["count"] == 4 and kb._data is first     # unchanged file: not parsed again
    p.write_text(XML.replace("v_flightready", "v_flight_ready_two"), encoding="utf-8")
    os.utime(p, ns=(1, 1))
    assert any(a["action"] == "v_flight_ready_two" for a in kb.snapshot()["actions"])
    p.write_text("<ActionMaps><oops", encoding="utf-8")
    os.utime(p, ns=(2, 2))
    bad = kb.snapshot()
    assert bad["found"] and bad["error"] and bad["actions"] == []
    root2, _ = game_with(None)                                  # the folder exists, the file does not
    assert keybinds.Keybinds(lambda: root2).snapshot()["found"] is False


def test_oversized_file_is_refused_without_parsing():
    root, p = game_with("<ActionMaps>" + " " * (keybinds.MAX_BYTES + 10) + "</ActionMaps>")
    s = keybinds.Keybinds(lambda: root).snapshot()
    assert s["found"] and "too large" in s["error"]


def test_the_file_is_never_written():
    root, p = game_with()
    before = (p.read_bytes(), p.stat().st_mtime_ns)
    kb = keybinds.Keybinds(lambda: root)
    kb.snapshot()
    kb.snapshot()
    assert (p.read_bytes(), p.stat().st_mtime_ns) == before
    assert sorted(x.name for x in p.parent.iterdir()) == ["actionmaps.xml"]      # no backup, no temp file


class FakeSetup:
    def __init__(self, game_dir):
        self.game_dir = game_dir


def _get(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.status, r.read()


def test_endpoint_is_get_only_and_reports_the_binds():
    root, _ = game_with()
    srv = make_server("127.0.0.1", 8784, State(), setup=FakeSetup(root))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        st, body = _get("http://127.0.0.1:8784/api/keybinds")
        d = json.loads(body)
        assert st == 200 and d["found"] and d["count"] == 4
        assert json.loads(_get("http://127.0.0.1:8784/api/app")[1])["keybinds"] is True
        req = urllib.request.Request("http://127.0.0.1:8784/api/keybinds", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(req, timeout=5)
            raise AssertionError("POST was accepted")
        except urllib.error.HTTPError as e:
            assert e.code == 404                               # nothing can be written through the page
    finally:
        srv.shutdown()
        srv.server_close()
    srv2 = make_server("127.0.0.1", 8785, State())
    threading.Thread(target=srv2.serve_forever, daemon=True).start()
    try:
        try:
            _get("http://127.0.0.1:8785/api/keybinds")
            raise AssertionError("offered without a setup")
        except urllib.error.HTTPError as e:
            assert e.code == 404
    finally:
        srv2.shutdown()
        srv2.server_close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

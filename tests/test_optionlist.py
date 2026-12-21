"""The owner's chosen option list (cockpit/optionlist.py): it parses, every option has one entry, the value rules are real (on/off, the choices, the slider's range),
they reach the rows and the editor refuses what the game's menu would not allow. Temp folders only."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import gamesettings as gs, optionlist as ol  # noqa: E402


def test_the_list_parses_and_is_unique():
    assert len(ol.LIST) > 100 and len({e["name"] for e in ol.LIST}) == len(ol.LIST)
    assert {e["kind"] for e in ol.LIST} == {"toggle", "choice", "slider"}
    assert [e["order"] for e in ol.LIST] == list(range(len(ol.LIST)))
    assert ol.BY_NAME["CrosshairMode"]["labels"] == ["Always Off", "Always On"] and ol.BY_NAME["CrosshairOpacity"]["scale"] == 100
    try:
        ol.parse("A | B | zzz")
        raise AssertionError("a bad spec must be refused")
    except ValueError:
        pass


def test_value_rules():
    t, c, s = ol.BY_NAME["SprintToggle"], ol.BY_NAME["VJoyVisibility"], ol.BY_NAME["CrosshairOpacity"]
    assert ol.check(t, "0") == "" and ol.check(t, "1") == "" and ol.check(t, "2") and ol.check(t, "0.5") and ol.check(t, "yes") and ol.check(t, "nan")
    assert ol.check(c, "0") == "" and ol.check(c, "2") == "" and ol.check(c, "3") and ol.check(c, "-1") and ol.check(c, "1.5")
    assert ol.check(s, "1") == "" and ol.check(s, "0.5") == "" and ol.check(s, "1.2") and ol.check(s, "-0.1") and ol.check(s, "inf")      # menu 0-100 over stored 0-1
    f = ol.BY_NAME["TextInputRepeatDelay"]
    assert ol.check(f, "0.1") == "" and ol.check(f, "5") == "" and ol.check(f, "0.05") and ol.check(f, "5.5")


def test_explicit_choice_numbers_and_inverted_switch():
    h = ol.BY_NAME["InteractionHighlightMode"]
    assert h["labels"] == ["Interaction Mode", "Always"] and h["values"] == [2, 1]
    assert ol.check(h, "2") == "" and ol.check(h, "1") == "" and ol.check(h, "0") and ol.check(h, "3")
    assert ol.BY_NAME["VJoyVisibility"]["values"] == [0, 1, 2]
    assert ol.BY_NAME["MissilesIncreaseCountLoop"]["labels"] == ["Yes", "No"]                    # stored 0 = Yes, stored 1 = No
    assert ol.BY_NAME["FlightRelativeThrottleTrapThreshold"]["scale"] == 200


def test_comms_tab_and_negative_ranges():
    tabs = {e["tab"] for e in ol.LIST}
    assert tabs == {"game", "comms"} and sum(1 for e in ol.LIST if e["tab"] == "comms") > 50
    v = ol.BY_NAME["VoiceLevelOnThreshold"]
    assert (v["min"], v["max"]) == (-96, 0) and ol.check(v, "-96") == "" and ol.check(v, "-18") == "" and ol.check(v, "0") == "" and ol.check(v, "1") and ol.check(v, "-97")
    h = ol.BY_NAME["HeadtrackingSource"]
    assert h["labels"][2] == "Tobii" and h["values"][2] == 3 and ol.check(h, "3") == "" and ol.check(h, "4")       # Tobii is stored as 3 (from the owner's file)
    assert ol.BY_NAME["AudioVOIPVolume"]["scale"] == 100 and ol.check(ol.BY_NAME["AudioVOIPVolume"], "1") == ""


def test_rows_carry_the_rules_and_the_editor_enforces_them():
    import test_optionedit as to
    r = to.Rig()
    r.cfg["options_edit"] = True
    rows = {x["name"]: x for x in r.gset.snapshot()["rows"]}
    assert "my" not in rows["AudioMasterVolume"] and "AudioMasterVolume" not in ol.BY_NAME
    present = [n for n in ol.BY_NAME if n in rows]
    for n in present:
        assert rows[n]["my"]["kind"] == ol.BY_NAME[n]["kind"] and rows[n]["label_src"] == "list"
    order = [x["name"] for x in r.gset.snapshot()["rows"] if "my" in x]
    assert order == sorted(order, key=lambda n: ol.BY_NAME[n]["order"])                                  # the owner's order
    assert "IFCS_Setting_GSafeEnabled" in present and rows["IFCS_Setting_GSafeEnabled"]["my"]["kind"] == "toggle"
    assert "on/off" in to.refused(r.ed.change, "attributes", "IFCS_Setting_GSafeEnabled", "2")             # the fixture's G-Safe option is in the list
    assert "on/off" in to.refused(r.ed.change, "attributes", "IFCS_Setting_GSafeEnabled", "0.5")
    assert r.ed.change("attributes", "IFCS_Setting_GSafeEnabled", "0")["ok"]
    assert gs.parse_attributes(r.attr.read_text())["IFCS_Setting_GSafeEnabled"] == "0"

if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

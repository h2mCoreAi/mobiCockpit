"""The read-only keybind list (rule 2, H1): the player's action map, the game's defaults read from a (synthetic) Data.p4k with the
CryXmlB decoder, merging the two, the per-build cache, damaged and oversized files, and the GET-only endpoint.
No real game file is touched; everything is built in temp folders."""
import json
import os
import pathlib
import struct
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import cryxml, gamecache, keybinds, keydefaults, p4k  # noqa: E402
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
   <action name="v_self_destruct"><rebind input="kb1_ "/></action>
  </actionmap>
  <actionmap name="spaceship_movement">
   <action name="v_strafe_lateral"><rebind input="js1_x"/><rebind input="gp1_shoulderl+a"/></action>
   <action name="v_toggle_landing_system"><rebind input="kb1_f4"/><rebind input="mo1_mouse4"/></action>
  </actionmap>
 </ActionProfiles>
</ActionMaps>
"""

# the same shape as the real defaultProfile.xml (plain XML here; the decoder accepts both)
DEFAULT_XML = b"""<profile version="1"><actionmap name="spaceship_general" UILabel="@ui_CGSpace">
 <action name="v_close_all_doors" activationMode="press" keyboard="lalt+c" gamepad=" " joystick=" " UILabel="@ui_CICloseDoors"/>
 <action name="v_flightready" activationMode="press" keyboard="ralt+r" joystick=" " UILabel="@ui_CIFlightReady"/>
 <action name="v_self_destruct" activationMode="delayed_press_medium" keyboard="backspace" joystick=" " UILabel="@ui_CISelfDestruct"/>
 <action name="v_never_bound" activationMode="tap" keyboard=" " joystick=" "/>
</actionmap><actionmap name="spaceship_movement" UILabel="@ui_CGMove">
 <action name="v_toggle_landing_system" activationMode="tap" keyboard="n" gamepad="dpad_down" joystick="button12" UILabel="@ui_CILand"/>
 <action name="v_strafe_lateral" keyboard="a" joystick="x"/>
</actionmap></profile>"""


def game_with(text=XML, p4k_entries=None):
    root = pathlib.Path(tempfile.mkdtemp())
    p = root.joinpath(*keybinds.REL)
    p.parent.mkdir(parents=True)
    if text is not None:
        p.write_text(text, encoding="utf-8")
    if p4k_entries is not None:
        with zipfile.ZipFile(root / "Data.p4k", "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in p4k_entries.items():
                z.writestr(name, data)
    return root, p


def cry_blob(tags):
    """A minimal CryXmlB file: tags = [(tag, {attr: value}, parent index or -1)], children listed in order."""
    strings, offs = bytearray(), {}

    def s(x):
        if x not in offs:
            offs[x] = len(strings)
            strings.extend(x.encode() + b"\x00")
        return offs[x]
    kids = [[i for i, t in enumerate(tags) if t[2] == p] for p in range(len(tags))]
    nodes, attrs, child_tab = b"", b"", b""
    for i, (tag, at, parent) in enumerate(tags):
        first_attr, first_child = len(attrs) // 8, len(child_tab) // 4
        for k, v in at.items():
            attrs += struct.pack("<II", s(k), s(v))
        for c in kids[i]:
            child_tab += struct.pack("<I", c)
        nodes += struct.pack("<IIHHIIII", s(tag), s(""), len(at), len(kids[i]), parent & 0xFFFFFFFF, first_attr, first_child, 0)
    noff = 44
    coff = noff + len(nodes)
    aoff = coff + len(child_tab)
    soff = aoff + len(attrs)
    head = cryxml.MAGIC + struct.pack("<9I", soff + len(strings), noff, len(tags), aoff, len(attrs) // 8, coff, len(child_tab) // 4, soff, len(strings))
    return head + nodes + child_tab + attrs + bytes(strings)


def test_cryxml_decodes_binary_and_plain():
    blob = cry_blob([("profile", {"version": "1"}, -1), ("actionmap", {"name": "m1"}, 0), ("action", {"name": "a1", "keyboard": "n"}, 1), ("action", {"name": "a2"}, 1)])
    root = cryxml.parse(blob)
    assert root.tag == "profile" and root.get("version") == "1"
    acts = [(a.get("name"), a.get("keyboard")) for a in root.iter("action")]
    assert acts == [("a1", "n"), ("a2", None)]
    assert cryxml.parse(b"<a><b x='1'/></a>").find("b").get("x") == "1"
    for bad in (b"", b"CryXmlB\x00", b"NotCry" + b"\x00" * 60, blob[:60]):
        try:
            cryxml.parse(bad)
        except cryxml.CryXmlError:
            continue
        raise AssertionError("accepted a damaged file")


def test_p4k_finds_and_unpacks_entries_without_writing():
    root, _ = game_with(None, {"Data/Libs/Config/defaultProfile.xml": DEFAULT_XML, "Data/other.txt": b"x" * 100})
    archive = root / "Data.p4k"
    before = (archive.read_bytes(), archive.stat().st_mtime_ns)
    found = p4k.find_entries(archive, [r"Data\Libs\Config\defaultProfile.xml", "Data/missing.xml"])
    assert list(found) == [r"Data\Libs\Config\defaultProfile.xml"]                   # backslashes and case do not matter; a missing name is just absent
    e = found[r"Data\Libs\Config\defaultProfile.xml"]
    assert p4k.read_entry(archive, e) == DEFAULT_XML
    for bad in (dict(e, usize=10 ** 9), dict(e, flags=1)):                           # over the size limit, or encrypted: refused
        try:
            p4k.read_entry(archive, bad)
            raise AssertionError("read what it should refuse")
        except p4k.P4kError:
            pass
    assert (archive.read_bytes(), archive.stat().st_mtime_ns) == before


def test_p4k_finds_an_entry_whose_index_record_crosses_two_chunks():
    names = ["Data/filler/%03d.txt" % i for i in range(40)]
    root, _ = game_with(None, dict({n: b"x" for n in names}, **{"Data/Wanted/File.txt": b"here", "Data/Wanted/File.txt.bak": b"no"}))
    old = p4k.CHUNK, p4k.OVERLAP
    try:
        for chunk in range(64, 200, 7):                                              # every way a record can fall across a boundary
            p4k.CHUNK, p4k.OVERLAP = chunk, 160
            found = p4k.find_entries(root / "Data.p4k", ["data\\wanted\\file.txt", names[0], names[-1]])
            assert len(found) == 3 and p4k.read_entry(root / "Data.p4k", found["data\\wanted\\file.txt"]) == b"here", chunk
    finally:
        p4k.CHUNK, p4k.OVERLAP = old


def test_pretty_helpers_invent_nothing():
    assert keybinds.pretty("v_toggle_all_doorlocks") == "Toggle all doorlocks"
    assert keybinds.pretty("fps_mfd_next") == "MFD next"
    assert keybinds.pretty("") == ""
    assert keybinds.pretty_input("js1_hat1_up") == ("joystick", 1, "Hat1_up")
    assert keybinds.pretty_input("kb1_np_5") == ("keyboard", 1, "Numpad 5")
    assert keybinds.pretty_input("js3_ ")[2] == ""
    assert keybinds.pretty_input("weird")[2] == "weird"
    assert keybinds.pretty_token("ralt+y", "keyboard") == "Right Alt + Y"                 # a letter on a keyboard is the key, not an axis
    assert keybinds.pretty_token("y", "joystick") == "Y axis"
    assert keybinds.pretty_token("dpad_down", "gamepad") == "D-pad down"
    assert keybinds.pretty_token(" ") == ""


def test_parse_player_file():
    d = keybinds.parse(XML)
    acts = {a["action"]: a for a in d["actions"]}
    assert len(acts) == 5
    doors = acts["v_close_all_doors"]
    assert [(b["kind"], b["input"], b["source"]) for b in doors["binds"]] == [("keyboard", "Right Ctrl + [", "yours")]
    assert doors["touched"] == ["joystick", "keyboard"]                                   # the blank js2_ still counts as touched: the player cleared it
    assert acts["v_self_destruct"]["binds"] == [] and acts["v_self_destruct"]["touched"] == ["keyboard"]
    fr = acts["v_flightready"]["binds"][0]
    assert (fr["kind"], fr["input"], fr["device"]) == ("joystick", "Button 29", "Test Stick")       # the product name, without the GUID
    assert acts["v_strafe_lateral"]["binds"][0]["input"] == "X axis"
    assert acts["v_toggle_landing_system"]["binds"][1]["input"] == "Mouse 4"
    assert [(x["kind"], x["name"]) for x in d["devices"]] == [("gamepad", "Controller (Gamepad)"), ("joystick", "Test Stick"), ("keyboard", "Keyboard")]
    for bad in ("not xml at all", "<Other/>", ""):
        try:
            keybinds.parse(bad)
        except ValueError:
            continue
        raise AssertionError("accepted %r" % bad)


def _defaults():
    root = cryxml.parse(DEFAULT_XML)
    labels = {"v_close_all_doors": "Close All Doors", "v_toggle_landing_system": "Landing System (Toggle)"}
    maps = []
    for am in root.iter("actionmap"):
        acts = []
        for a in am.findall("action"):
            binds = {k: [a.get(k).strip()] for k in keydefaults.KINDS if a.get(k) and a.get(k).strip()}
            acts.append({"name": a.get("name"), "label": labels.get(a.get("name"), ""), "activation": a.get("activationMode") or "", "binds": binds})
        maps.append({"name": am.get("name"), "label": {"spaceship_general": "Vehicles - Cockpit"}.get(am.get("name"), ""), "actions": acts})
    return {"maps": maps}


def test_merge_defaults_with_the_players_changes():
    rows = keybinds.merge(keybinds.parse(XML), _defaults())
    by = {r["action"]: r for r in rows}
    doors = by["v_close_all_doors"]
    assert [(b["kind"], b["input"], b["source"]) for b in doors["binds"]] == [("keyboard", "Right Ctrl + [", "yours")]       # the player's keyboard bind replaces the default Left Alt + C
    assert doors["label"] == "Close All Doors" and doors["map_label"] == "Vehicles - Cockpit" and doors["changed"] and not doors["unbound"]
    fr = by["v_flightready"]
    assert [(b["kind"], b["input"], b["source"]) for b in fr["binds"]] == [("keyboard", "Right Alt + R", "default"), ("joystick", "Button 29", "yours")]   # untouched keyboard keeps its default
    sd = by["v_self_destruct"]
    assert sd["binds"] == [] and sd["unbound"] and sd["changed"]                         # the player cleared the keyboard default: nothing is left
    land = by["v_toggle_landing_system"]
    assert [(b["kind"], b["input"], b["source"]) for b in land["binds"]] == [("keyboard", "F4", "yours"), ("mouse", "Mouse 4", "yours"), ("joystick", "Button 12", "default"), ("gamepad", "D-pad down", "default")]
    assert by["v_never_bound"]["unbound"] and not by["v_never_bound"]["changed"] and by["v_never_bound"]["label"] == "Never bound"
    assert by["v_close_all_doors"]["activation"] == "Press" and by["v_self_destruct"]["activation"] == "Delayed press medium"
    keys = [(r["map_label"].lower(), r["label"].lower()) for r in rows]
    assert keys == sorted(keys)
    only_player = keybinds.merge(keybinds.parse(XML), None)                              # no defaults available: just the player's own
    assert {r["action"] for r in only_player} == {"v_close_all_doors", "v_flightready", "v_self_destruct", "v_strafe_lateral", "v_toggle_landing_system"}
    assert [r["action"] for r in keybinds.merge(None, _defaults()) if r["changed"]] == []
    extra = keybinds.parse(XML.replace("v_flightready", "v_removed_in_this_build"))      # an action the defaults do not know is still shown
    assert "v_removed_in_this_build" in {r["action"] for r in keybinds.merge(extra, _defaults())}


def test_defaults_build_from_the_archive_and_are_cached_per_build():
    blob = cry_blob([("profile", {}, -1), ("actionmap", {"name": "m1", "UILabel": "@ui_CGOne"}, 0), ("action", {"name": "v_a", "keyboard": "n", "UILabel": "@ui_CIA"}, 1)])
    root, _ = game_with(None, {"Data/Libs/Config/defaultProfile.xml": blob, "Data/Localization/english/global.ini": "ui_CGOne=Group One\nui_CIA=Action A\n"})
    data = keydefaults.build(root)
    assert data["maps"][0]["label"] == "Group One" and data["maps"][0]["actions"][0] == {"name": "v_a", "label": "Action A", "activation": "", "binds": {"keyboard": ["n"]}}
    (root / "Data" / "Localization" / "english").mkdir(parents=True)                    # a global.ini on disk (a changed file) wins over the archive copy
    (root / "Data" / "Localization" / "english" / "global.ini").write_text("ui_CIA=Better Name\n", encoding="utf-8")
    assert keydefaults.build(root)["maps"][0]["actions"][0]["label"] == "Better Name"
    cache = tempfile.mkdtemp()
    d = keydefaults.Defaults(lambda: root, cache)
    got, st = d.get()
    assert got is None and st["state"] == "building"
    for _ in range(100):
        got, st = d.get()
        if st["state"] != "building":
            break
        time.sleep(0.05)
    assert st["state"] == "ready" and got["maps"][0]["actions"][0]["name"] == "v_a" and (pathlib.Path(cache) / keydefaults.CACHE_NAME).is_file()
    calls = []
    d2 = keydefaults.Defaults(lambda: root, cache, builder=lambda g, a: calls.append(1) or {"maps": []})
    got2, st2 = d2.get()
    assert st2["state"] == "ready" and got2 == got and not calls                      # a fresh start reads the cache, it does not rebuild
    os.utime(root / "Data.p4k", ns=(5, 5))                                           # the game was patched: the archive changed
    d2.get()
    for _ in range(100):
        if calls:
            break
        time.sleep(0.05)
    assert calls
    nogame = keydefaults.Defaults(lambda: tempfile.mkdtemp(), None).get()
    assert nogame[0] is None and nogame[1]["state"] == "missing"
    bad_root, _ = game_with(None, {"Data/other.txt": b"x"})
    d3 = keydefaults.Defaults(lambda: bad_root, None)
    d3.get()
    for _ in range(100):
        got3, st3 = d3.get()
        if st3["state"] != "building":
            break
        time.sleep(0.05)
    assert got3 is None and st3["state"] == "error" and "not in this build" in st3["message"]


def test_the_loader_recovers_from_any_error_without_a_restart():
    import struct
    import zlib
    root, _ = game_with(None, {"Data/other.txt": b"x"})
    fails = [zlib.error("damaged"), struct.error("short"), MemoryError(), RuntimeError("odd"), PermissionError("locked")]

    def builder(g, a):
        if fails:
            raise fails.pop(0)
        return {"maps": []}
    cache = pathlib.Path(tempfile.mkdtemp())
    (cache / keydefaults.CACHE_NAME).write_text("[1]", encoding="utf-8")                  # a damaged cache is no reason to stop either
    d = keydefaults.Defaults(lambda: root, cache, builder=builder)

    def settled():
        for _ in range(200):
            got, st = d.get()
            if st["state"] != "building":
                return got, st
            time.sleep(0.01)
        raise AssertionError("still building")
    for left in range(4, -1, -1):
        got, st = settled()
        assert got is None and st["state"] == "error" and st["message"] and len(fails) == left
        d.get()
        assert len(fails) == left                                                         # not again at once
        d._err_t -= gamecache.RETRY_SECS + 1
    assert settled()[1]["state"] == "ready"


def test_snapshot_found_missing_cached_damaged_and_never_writes():
    fake = type("D", (), {"get": lambda self: (None, {"state": "missing", "message": "no archive"})})()
    kb = keybinds.Keybinds(lambda: None, defaults=fake)
    s = kb.snapshot()
    assert s["found"] is False and s["actions"] == [] and s["defaults"]["state"] == "missing"
    root, p = game_with()
    before = (p.read_bytes(), p.stat().st_mtime_ns)
    kb = keybinds.Keybinds(lambda: root, defaults=fake)
    s = kb.snapshot()
    assert s["found"] and s["error"] is None and s["count"] == 4 and s["total"] == 5 and s["changed"] == 5
    first = kb._data
    assert kb.snapshot()["count"] == 4 and kb._data is first                              # unchanged file: not parsed again
    assert (p.read_bytes(), p.stat().st_mtime_ns) == before and sorted(x.name for x in p.parent.iterdir()) == ["actionmaps.xml"]
    p.write_text(XML.replace("v_flightready", "v_flight_ready_two"), encoding="utf-8")
    os.utime(p, ns=(1, 1))
    assert any(a["action"] == "v_flight_ready_two" for a in kb.snapshot()["actions"])
    p.write_text("<ActionMaps><oops", encoding="utf-8")
    os.utime(p, ns=(2, 2))
    bad = kb.snapshot()
    assert bad["found"] and bad["error"] and bad["actions"] == []
    p.write_text("<ActionMaps>" + " " * (keybinds.MAX_BYTES + 10) + "</ActionMaps>", encoding="utf-8")
    assert "too large" in kb.snapshot()["error"]
    root2, _ = game_with(None)                                                           # the folder exists, the file does not
    assert keybinds.Keybinds(lambda: root2, defaults=fake).snapshot()["found"] is False


class FakeSetup:
    def __init__(self, game_dir, data=None):
        self.game_dir, self.data = game_dir, data


def _get(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.status, r.read()


def test_endpoint_is_get_only_and_reports_the_binds():
    root, _ = game_with()
    srv = make_server("127.0.0.1", 8784, State(), setup=FakeSetup(root, tempfile.mkdtemp()))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        st, body = _get("http://127.0.0.1:8784/api/keybinds")
        d = json.loads(body)
        assert st == 200 and d["found"] and d["count"] == 4 and d["defaults"]["state"] == "missing"       # no Data.p4k in this folder: only the player's file
        assert json.loads(_get("http://127.0.0.1:8784/api/app")[1])["keybinds"] is True
        req = urllib.request.Request("http://127.0.0.1:8784/api/keybinds", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(req, timeout=5)
            raise AssertionError("POST was accepted")
        except urllib.error.HTTPError as e:
            assert e.code == 404                                                         # nothing can be written through the page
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


def test_a_looped_node_table_and_a_wrong_size_are_refused():
    blob = bytearray(cry_blob([("a", {}, -1), ("b", {}, 0), ("c", {}, 1)]))
    coff = 44 + 28 * 3
    for kid in (0, 1):                                              # the child of "b" becomes the root, or "b" itself
        struct.pack_into("<I", blob, coff + 4, kid)
        try:
            cryxml.parse(bytes(blob))
            raise AssertionError("accepted a loop")
        except cryxml.CryXmlError:
            pass
    from compression import zstd
    data = b"x" * 5000
    f = pathlib.Path(tempfile.mkdtemp()) / "Data.p4k"
    for method, packed in ((8, zlib.compress(data)[2:-4]), (100, zstd.compress(data)), (100, zstd.compress(data[:3000]) + zstd.compress(data[3000:]))):
        f.write_bytes(struct.pack("<IHHHHHIIIHH", 0x04034B50, 0, 0, method, 0, 0, 0, 0, 0, 0, 0) + packed)
        e = {"flags": 0, "method": method, "offset": 0, "csize": len(packed), "usize": len(data)}
        assert p4k.read_entry(f, e) == data
        for bad in (dict(e, usize=100), dict(e, usize=6000), dict(e, offset=30 + len(packed))):
            try:
                p4k.read_entry(f, bad)
                raise AssertionError("read what it should refuse")
            except p4k.P4kError:
                pass


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

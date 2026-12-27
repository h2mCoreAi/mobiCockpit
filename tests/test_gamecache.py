r"""The shared loader and text reader (cockpit/gamecache.py): saved files of v0.7.6 still load. Run: .venv\Scripts\python tests\test_gamecache.py
What each user does with them (disk copy first, rebuild, retry) is in test_keybinds, test_shipnames, test_contractinfo, test_dcb and test_fpsitems."""
import json
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import contractinfo, fpsitems, gamecache, gamesettings, keydefaults, mining, shipnames  # noqa: E402


def test_the_saved_files_of_v0_7_6_load_without_a_new_build():
    root = pathlib.Path(tempfile.mkdtemp())
    (root / "Data.p4k").write_bytes(b"made up")
    st = os.stat(root / "Data.p4k")
    p4k = [st.st_size, st.st_mtime_ns]
    keys, names, contracts = {"v": 2, "size": p4k[0], "mtime": p4k[1]}, {"v": 3, "p4k": p4k, "ini": None}, {"v": 3, "p4k": p4k}      # as v0.7.6 wrote them

    def never(game_dir, archive):
        raise AssertionError("built again")
    for name, fp, data, loader in (
            ("keybind_defaults.json", keys, {"maps": [], "labels_found": 0}, keydefaults.Defaults(lambda: root, root, builder=never)),
            ("gamesettings_defaults.json", keys, {"attrs": []}, gamesettings.keydefaults.Defaults(lambda: root, root, builder=never, cache_name=gamesettings.CACHE_NAME, what="options")),
            ("shipnames.json", names, {"names": {"a": "A"}, "ships": {}, "items": {}}, shipnames.ShipNames(lambda: root, root, never)),
            ("mining.json", names, {"v": 1, "names": {}, "ores": [], "places": [], "refining": []}, mining.MiningData(lambda: root, root, never)),
            ("fpsitems.json", names, {"v": 1, "names": {}, "items": {}}, fpsitems.FpsItems(lambda: root, root, never)),
            ("contractinfo.json", contracts, {"exact": {}, "patterns": []}, contractinfo.ContractInfo(lambda: root, root, never))):
        (root / name).write_text(json.dumps({"fp": fp, "data": data}), encoding="utf-8")
        got, state = loader._get()
        assert got == data and state["state"] == "ready", name


def test_text_lines():
    got = list(gamecache.ini_lines("\nno sign\n Key_A,P = one=two \nkey_b=\n"))
    assert got == [("key_a", " one=two "), ("key_b", "")]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

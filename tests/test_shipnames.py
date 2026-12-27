"""Ship names for the Hangar (rule 2, H1: files on disk only): the lookup (whole class, then shorter prefixes, flagged approximate), reading
the English text file from Data.p4k or from disk (the disk copy wins), the per-build cache, and the GET-only endpoint.
No real game file is touched; everything is built in temp folders."""
import json
import os
import pathlib
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import gamecache, p4k, shipnames  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402

INI = """\ufeffui_something=not a ship
vehicle_NameAEGS_Gladius=Aegis Gladius
vehicle_NameAEGS_Sabre_Firebird=Aegis Sabre Firebird
vehicle_NameRSI_Zeus_Mk2_ES,P=RSI Zeus Mk II ES
vehicle_NameTMBL_Nova=<EM4>Tumbril</EM4> Nova\\nTank
vehicle_Name=empty suffix is not a ship
vehicle_NameDRAK_Cutlass_Black=
vehicle_DescAEGS_Gladius=a description, not a name
"""


def game_with(ini_in_p4k=INI, ini_on_disk=None):
    root = pathlib.Path(tempfile.mkdtemp())
    with zipfile.ZipFile(root / "Data.p4k", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Data/Other/x.txt", b"x")
        if ini_in_p4k is not None:
            z.writestr("Data/Localization/english/global.ini", ini_in_p4k.encode("utf-8"))
    if ini_on_disk is not None:
        d = root / "Data" / "Localization" / "english"
        d.mkdir(parents=True)
        (d / "global.ini").write_text(ini_on_disk, encoding="utf-8")
    return root


def wait_ready(sn, tries=100):
    for _ in range(tries):
        r = sn.lookup(["AEGS_Gladius"])
        if r["state"] != "building":
            return r
        time.sleep(0.05)
    raise AssertionError("never finished building")


def test_resolve_whole_class_then_shorter_and_flags_approximate():
    names = {"aegs_gladius": "Aegis Gladius", "aegs_sabre_firebird": "Aegis Sabre Firebird", "rsi_zeus": "RSI Zeus"}
    assert shipnames.resolve(names, "AEGS_Gladius") == {"name": "Aegis Gladius", "approx": False}
    assert shipnames.resolve(names, "aegs_gladius") == {"name": "Aegis Gladius", "approx": False}          # keys are not case sensitive
    assert shipnames.resolve(names, "AEGS_Sabre_Firebird_Collector_Milt") == {"name": "Aegis Sabre Firebird", "approx": True}
    assert shipnames.resolve(names, "RSI_Zeus_Mk2_ES_Pad") == {"name": "RSI Zeus", "approx": True}
    ext = {"anvl_c8r_pisces_rescue": "Anvil C8R Pisces Rescue", "anvl_c8r_pisces_rescue_short": "C8R", "rsi_con_a": "A", "rsi_con_b": "B"}
    assert shipnames.resolve(ext, "ANVL_C8R_Pisces") == {"name": "Anvil C8R Pisces Rescue", "approx": True}      # one longer text: used, flagged
    assert shipnames.resolve(ext, "RSI_Con") is None                                                              # two longer texts: no guess
    assert shipnames.resolve(names, "DRAK_Cutlass_Black") is None                                          # nothing matches: no name, the page keeps the class
    assert shipnames.resolve(names, "AEGS") is None                                                         # a maker alone is never a ship
    for bad in (None, 5, "", "a b", "AEGS_Gladius\n", "x" * 200, "../etc", "AEGS-Gladius"):
        assert shipnames.resolve(names, bad) is None, bad


def test_build_reads_only_ship_names_and_cleans_them():
    root = game_with()
    data = shipnames.build(str(root))
    n = data["names"]
    assert n["aegs_gladius"] == "Aegis Gladius" and n["aegs_sabre_firebird"] == "Aegis Sabre Firebird"
    assert n["rsi_zeus_mk2_es"] == "RSI Zeus Mk II ES"                      # the ",P" suffix of a key is dropped
    assert n["tmbl_nova"] == "Tumbril Nova Tank"                            # markup removed, a literal \n becomes a space
    assert "drak_cutlass_black" not in n and "" not in n                   # empty text and an empty suffix are skipped
    assert "vehicle_descaegs_gladius" not in n and len(n) == 4


def test_the_file_on_disk_wins_over_the_archive_copy_and_nothing_is_written():
    root = game_with("vehicle_NameAEGS_Gladius=From the archive\n", "vehicle_NameAEGS_Gladius=From the disk (a changed file)\n")
    before = [(p, p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()]
    assert shipnames.build(str(root))["names"]["aegs_gladius"] == "From the disk (a changed file)"
    only_archive = game_with("vehicle_NameAEGS_Gladius=From the archive\n")
    assert shipnames.build(str(only_archive))["names"]["aegs_gladius"] == "From the archive"
    assert before == [(p, p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()]


def test_missing_archive_and_missing_text_are_reported_not_raised():
    r = shipnames.ShipNames(lambda: None).lookup(["AEGS_Gladius"])
    assert r["state"] == "missing" and r["names"] == {}
    r = shipnames.ShipNames(lambda: tempfile.mkdtemp()).lookup(["AEGS_Gladius"])               # a folder with no Data.p4k
    assert r["state"] == "missing"
    root = game_with(None)                                                                      # an archive without the text file
    r = wait_ready(shipnames.ShipNames(lambda: str(root)))
    assert r["state"] == "error" and r["names"] == {} and r["message"]
    try:
        shipnames.build(str(root))
        raise AssertionError("built without a text file")
    except p4k.P4kError:
        pass


def test_cached_per_build_and_rebuilt_when_the_text_file_changes():
    root, data = game_with(INI), pathlib.Path(tempfile.mkdtemp())
    calls = []

    def counting(game_dir, archive):
        calls.append(1)
        return shipnames.build(game_dir, archive)
    sn = shipnames.ShipNames(lambda: str(root), data, counting)
    first = sn.lookup(["AEGS_Gladius", "AEGS_Sabre_Firebird_X", "NOPE_Ship"])
    assert first["state"] == "building" and first["names"] == {}                                # never blocks: the first answer is "building"
    r = wait_ready(sn)
    assert r["state"] == "ready" and calls == [1]
    got = sn.lookup(["AEGS_Gladius", "AEGS_Sabre_Firebird_X", "NOPE_Ship"])["names"]
    assert got == {"AEGS_Gladius": {"name": "Aegis Gladius", "approx": False}, "AEGS_Sabre_Firebird_X": {"name": "Aegis Sabre Firebird", "approx": True}}
    assert (data / shipnames.CACHE_NAME).is_file()
    def boom(*a):
        raise AssertionError("rebuilt although nothing changed")
    again = shipnames.ShipNames(lambda: str(root), data, boom)                                  # a new run: loads the cache, builds nothing
    assert again.lookup(["AEGS_Gladius"])["state"] == "ready"
    d = root / "Data" / "Localization" / "english"                                              # a text pack writes an improved text file
    d.mkdir(parents=True)
    (d / "global.ini").write_text("vehicle_NameAEGS_Gladius=Improved name\n", encoding="utf-8")
    sn2 = shipnames.ShipNames(lambda: str(root), data, counting)
    sn2.lookup(["AEGS_Gladius"])
    r2 = wait_ready(sn2)
    assert r2["names"]["AEGS_Gladius"]["name"] == "Improved name" and len(calls) == 2
    (data / shipnames.CACHE_NAME).write_text("{not json", encoding="utf-8")                     # a damaged cache is just rebuilt
    sn3 = shipnames.ShipNames(lambda: str(root), data, counting)
    sn3.lookup(["AEGS_Gladius"])
    assert wait_ready(sn3)["state"] == "ready"


def test_lookup_answers_at_most_a_limited_number_of_classes():
    sn = shipnames.ShipNames(lambda: None)
    sn._get = lambda: ({"names": {"aaa_bbb": "X"}}, {"state": "ready", "message": ""})
    ask = ["AAA_BBB"] + ["Z%d_Q" % i for i in range(500)]
    assert sn.lookup(ask)["names"] == {"AAA_BBB": {"name": "X", "approx": False}}
    ask2 = ["Z%d_Q" % i for i in range(shipnames.MAX_ASK)] + ["AAA_BBB"]
    assert sn.lookup(ask2)["names"] == {}                                                       # past the limit nothing is answered


def test_a_damaged_archive_ends_in_error_not_in_building_and_is_retried_later():
    root = game_with(None)

    def explode(game_dir, archive):
        import zlib
        raise zlib.error("damaged")                                                              # not an OSError or ValueError
    sn = shipnames.ShipNames(lambda: str(root), None, explode)
    sn.lookup(["AEGS_Gladius"])
    r = wait_ready(sn)
    assert r["state"] == "error" and "damaged" not in r["message"] and "errors.log" in r["message"]
    calls = []
    sn.builder = lambda g, a: (calls.append(1), {"names": {"aegs_gladius": "Aegis Gladius"}})[1]
    assert sn.lookup(["AEGS_Gladius"])["state"] == "error"                                       # still failed inside the retry window
    sn._err_t -= gamecache.RETRY_SECS + 1                                                        # the window has passed
    sn.lookup(["AEGS_Gladius"])
    r = wait_ready(sn)
    assert r["state"] == "ready" and calls == [1] and r["names"]["AEGS_Gladius"]["name"] == "Aegis Gladius"


def _get(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


class FakeSetup:
    def __init__(self, game_dir, data=None):
        self.game_dir, self.data = game_dir, data


def test_endpoint_is_get_only_and_answers_for_the_classes_asked():
    root = game_with(INI)
    srv = make_server("127.0.0.1", 8790, State(), setup=FakeSetup(str(root), tempfile.mkdtemp()))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        d = {}
        for _ in range(100):
            _, d = _get("http://127.0.0.1:8790/api/shipnames?c=AEGS_Gladius,RSI_Zeus_Mk2_ES_X,NOPE_Ship")
            if d["state"] != "building":
                break
            time.sleep(0.05)
        assert d["state"] == "ready", d
        assert d["names"] == {"AEGS_Gladius": {"name": "Aegis Gladius", "approx": False}, "RSI_Zeus_Mk2_ES_X": {"name": "RSI Zeus Mk II ES", "approx": True}}
        assert _get("http://127.0.0.1:8790/api/shipnames")[1]["names"] == {}                    # no classes asked, none answered
        req = urllib.request.Request("http://127.0.0.1:8790/api/shipnames", data=b"{}", method="POST", headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=5)
            raise AssertionError("a POST was accepted")
        except urllib.error.HTTPError as e:
            assert e.code == 404                                                               # nothing can be written through the page
    finally:
        srv.shutdown()
        srv.server_close()
    srv2 = make_server("127.0.0.1", 8791, State())
    threading.Thread(target=srv2.serve_forever, daemon=True).start()
    try:
        try:
            _get("http://127.0.0.1:8791/api/shipnames?c=AEGS_Gladius")
            raise AssertionError("offered without a setup")
        except urllib.error.HTTPError as e:
            assert e.code == 404
    finally:
        srv2.shutdown()
        srv2.server_close()


def test_item_lookup_answers_from_item_names_only_and_never_with_a_ship_name():
    data = {"names": {"aegs_gladius": "Aegis Gladius"}, "ships": {}, "items": {"klwe_pistol_energy_01": {"name": "Arclight Pistol", "type": "WeaponPersonal", "sub": "Small"}}}
    root = game_with(INI)
    sn = shipnames.ShipNames(lambda: str(root), None, lambda g, a: dict(data))
    r = wait_ready(sn)
    r = sn.lookup(["KLWE_Pistol_Energy_01", "AEGS_Gladius_Special", "grin_unknown_item"], items=True)
    assert r["names"] == {"KLWE_Pistol_Energy_01": {"name": "Arclight Pistol", "type": "WeaponPersonal", "sub": "Small", "approx": False}}, r      # case-insensitive; no ship prefix guess
    r = sn.lookup(["AEGS_Gladius_Special"])
    assert r["names"]["AEGS_Gladius_Special"]["approx"] is True                                                                                        # the ship lookup is unchanged


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

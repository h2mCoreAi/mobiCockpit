"""cockpit/checklog.py: lines only on change, old events not replayed, the file is capped. Run: python tests/test_checklog.py"""
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cockpit import checklog, hud                       # noqa: E402


def test_lines_only_on_change():
    with tempfile.TemporaryDirectory() as d:
        path = pathlib.Path(d) / "checks.log"
        log, cfg = checklog.CheckLog(path), hud.clean_config({})
        kit = {"known": True, "medpens": 3, "oxypens": 1, "grenades": 2, "hand": None, "weapons": [{"name": "P4-AR", "spare": 4}]}
        snap = {"connected": True, "fields": {"6.2.1": 1}, "events": [{"t": 5.0, "type": 2}], "game": {"fps": {"kit": kit, "missing": []}}}
        states = {"recap": {"level": 0, "text": ""}}
        log.feed(snap, states, cfg)
        n = len(path.read_text(encoding="utf-8").splitlines())
        log.feed(snap, states, cfg)
        text = path.read_text(encoding="utf-8")
        assert len(text.splitlines()) == n and "died" not in text and "medpens 3" in text and "P4-AR: 4 spare" in text
        kit["medpens"] = 2
        snap["events"].append({"t": 9.0, "type": 2})
        log.feed(snap, {"recap": {"level": 1, "text": "DOWN IN 2.3 s - 4 hits"}}, cfg)
        added = path.read_text(encoding="utf-8").splitlines()[n:]
        assert [x.split()[2] for x in added] == ["event", "kit", "alert"] and "DOWN IN 2.3 s" in added[-1]


def test_the_file_is_capped():
    with tempfile.TemporaryDirectory() as d:
        path = pathlib.Path(d) / "checks.log"
        path.write_text("x" * (checklog.MAX_BYTES + 1), encoding="utf-8")
        checklog.CheckLog(path)
        assert path.stat().st_size < 200 and path.with_name("checks.log.1").exists()


def test_ship_fight_lines_carry_no_names():
    with tempfile.TemporaryDirectory() as d:
        path = pathlib.Path(d) / "checks.log"
        log, cfg = checklog.CheckLog(path), hud.clean_config({})
        fight = {"kills": 2, "pvp_kills": 0, "disabled": 1, "losses": 0}
        snap = {"connected": True, "fields": {}, "game": {"fight": fight}}
        log.feed(snap, {}, cfg)
        log.feed(snap, {}, cfg)
        fight = dict(fight, losses=1, last={"seq": 4, "kind": "loss", "by": "SecretName"})
        log.feed(dict(snap, game={"fight": fight}), {"target": {"level": 2, "text": "SHIP LOST to SecretName"},
                                                     "shipcheck": {"level": 1, "text": "CHECK SHIP: shields off"},
                                                     "debrief": {"level": 1, "text": "FIGHT 1:42 - 2 kills"},
                                                     "haul": {"level": 1, "text": "DELIVER HERE: SecretCargo"},
                                                     "refinery": {"level": 1, "text": "REFINERY READY: SecretPlace"}}, cfg)
        text = path.read_text(encoding="utf-8")
        assert text.count("kills 2, pvp 0, disabled 1, losses 0") == 1 and "losses 1" in text and "SecretName" not in text
        assert "target level 2 SHIP LOST" in text and "shipcheck level 1 CHECK SHIP" in text and "debrief level 1 FIGHT" in text
        assert "haul level 1" in text and "refinery level 1" in text and "SecretCargo" not in text and "SecretPlace" not in text


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

"""The read-only Options list (rule 2, H1): the game's default options read from a (synthetic) Data.p4k, the player's attributes.xml and user.cfg,
label matching, secrets never leaving the server, damaged files, the per-build cache, and the GET-only endpoint.
No real game file is touched; everything is built in temp folders."""
import json
import os
import pathlib
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cockpit import gamesettings as gs, keydefaults  # noqa: E402
from cockpit.state import State  # noqa: E402
from cockpit.web import make_server  # noqa: E402

DEFAULTS = b"""<Attributes Version="35">
 <Attr name="AudioMasterVolume" cvar="s_MixLevelMaster" value="1.0"/>
 <Attr name="ChromaticAberration" cvar="r_ChromaticAberration" value="0.5"/>
 <Attr name="IFCS_Setting_GSafeEnabled" cvar="g_gsafe" value="1"/>
 <Attr name="Height" cvar="r_height" value="720" platform="pc"/>
 <Attr name="Height" cvar="r_height" value="1080" platform="ps5|xbox_x"/>
 <Attr name="GameTelemetryPassphrase" cvar="g_pass" value="x"/>
 <Attr name="GameTelemetryEnabled" cvar="g_tel" value="0"/>
</Attributes>"""
INI = "pause_OptionsMasterVolume=Master Volume\npause_ChromaticAberration=Chromatic Aberration\nui_Other=Other\n"
MINE = """<Attributes Version="35">
 <Attr name="AudioMasterVolume" value="0.6"/>
 <Attr name="ChromaticAberration" value="0.50"/>
 <Attr name="GameTelemetryPassphrase" value="SECRET-PASSPHRASE-123"/>
 <Attr name="selectedShipURN_EA_Duel" value="urn:sc:platform:entitlement:uuid:abc"/>
 <Attr name="SomethingNew" value="7"/>
</Attributes>"""
CFG = "g_language = english\n-- a comment\ng_gsafe = 0\nserver.token = SECRET-TOKEN\n"


def game_with(mine=MINE, cfg=CFG, p4k=True):
    root = pathlib.Path(tempfile.mkdtemp())
    if mine is not None:
        p = root.joinpath(*gs.REL)
        p.parent.mkdir(parents=True)
        p.write_text(mine, encoding="utf-8")
    if cfg is not None:
        (root / "user.cfg").write_text(cfg, encoding="utf-8")
    if p4k:
        with zipfile.ZipFile(root / "Data.p4k", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(gs.DEFAULTS_ENTRY, DEFAULTS)
            z.writestr(keydefaults.GLOBAL_INI, INI)
    return root


def test_secret_words_match_whole_words_only():
    for n in ("GameTelemetryPassphrase", "server.token", "selectedShipURN_EA_Duel", "PreferredAudioInputDeviceHash", "QRCode", "api_key_secret"):
        assert gs.secret_name(n), n
    for n in ("ReturnToCockpit", "PassengerView", "Author", "TurnRate", "Journal", "grpc.client.server.address"):
        assert not gs.secret_name(n), n
    assert gs.noise_name("selectedShipURN") and gs.noise_name("QRCode") and not gs.noise_name("ReturnToCockpit")


def test_names_and_labels_invent_nothing():
    assert gs.words("IFCS_Setting_GSafeEnabled") == "IFCS Setting G-safe Enabled"
    assert gs.words("MuteMicrophoneVoIP") == "Mute Microphone VoIP"
    by = gs.parse_ini("pause_OptionsMasterVolume=Master Volume\npause_ChromaticAberration,P=Chromatic Aberration\nui_X=y\nother_key=no\n")
    assert gs.find_label("AudioMasterVolume", by)[0] == "Master Volume"          # the "audio" prefix is dropped as a variant
    assert gs.find_label("ChromaticAberration", by)[0] == "Chromatic Aberration"
    assert gs.find_label("Nope", by) == ("", "")
    assert gs.group_of("MSAAMode") == "Graphics and display" and gs.group_of("Zzz") == "Other"
    assert gs.same("1", "1.0") and gs.same("0.5", "0.50") and not gs.same("1", "0")


def test_build_keeps_pc_rows_and_marks_where_a_label_is_our_guess():
    root = game_with()
    d = gs.build(root)
    names = [a["name"] for a in d["attrs"]]
    assert names.count("Height") == 1 and [a for a in d["attrs"] if a["name"] == "Height"][0]["default"] == "720"       # the console-only default is not ours
    by = {a["name"]: a for a in d["attrs"]}
    assert by["AudioMasterVolume"]["label"] == "Master Volume" and by["AudioMasterVolume"]["label_src"] == "close"          # matched with the "audio" prefix dropped: a looser match, marked as such
    assert by["ChromaticAberration"]["label_src"] == "game"
    assert by["IFCS_Setting_GSafeEnabled"]["label_src"] == "name" and by["IFCS_Setting_GSafeEnabled"]["cvar"] == "g_gsafe"
    assert d["labels_found"] == 2


def test_merge_shows_secrets_as_hidden_and_never_carries_their_value():
    root = game_with()
    d = gs.build(root)
    mine = gs.parse_attributes((root.joinpath(*gs.REL)).read_text())
    rows = gs.merge(d, mine, gs.parse_cfg((root / "user.cfg").read_text()))
    blob = json.dumps(rows)
    assert "SECRET" not in blob and "urn:sc" not in blob                                  # neither the passphrase, the token nor the entitlement ids
    by = {r["name"]: r for r in rows}
    assert by["GameTelemetryPassphrase"]["masked"] is True and by["GameTelemetryPassphrase"]["value"] == ""
    assert "selectedShipURN_EA_Duel" not in by                                            # not even a row
    assert by["server.token"]["masked"] is True                                           # a secret in user.cfg is hidden too
    assert by["AudioMasterVolume"]["changed"] and by["AudioMasterVolume"]["value"] == "0.6" and by["AudioMasterVolume"]["default"] == "1.0"
    assert by["ChromaticAberration"]["changed"] is False and by["ChromaticAberration"]["source"] == "yours"        # 0.50 is the default 0.5
    assert by["GameTelemetryEnabled"]["source"] == "default" and by["GameTelemetryEnabled"]["value"] == "0"
    assert by["IFCS_Setting_GSafeEnabled"]["cfg"] == "0"                                    # user.cfg overrides this one's cvar
    assert by["SomethingNew"]["group"].startswith("Not in") and by["g_language"]["group"].startswith("user.cfg")


def test_snapshot_found_missing_cached_damaged_and_never_writes():
    root = game_with()
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}
    data = tempfile.mkdtemp()
    s = gs.GameSettings(lambda: root, data_dir=data, running=lambda: True)
    snap = {}
    for _ in range(60):
        snap = s.snapshot()
        if snap["defaults"]["state"] == "ready":
            break
        threading.Event().wait(0.1)
    assert snap["defaults"]["state"] == "ready" and snap["found"] and snap["read_only"] is True and snap["running"] is True
    assert snap["total"] >= 7 and snap["changed"] >= 3 and "SECRET" not in json.dumps(snap)
    assert (pathlib.Path(data) / gs.CACHE_NAME).is_file()                                  # per game build, in our own folder
    s2 = gs.GameSettings(lambda: root, data_dir=data, running=lambda: False)
    assert s2.snapshot()["defaults"]["state"] == "ready" and s2.snapshot()["running"] is False          # the second time comes from the cache
    root.joinpath(*gs.REL).write_text("<oops", encoding="utf-8")                           # a damaged player file: an error, not a crash
    s3 = gs.GameSettings(lambda: root, data_dir=data, running=lambda: False)
    d3 = s3.snapshot()
    assert d3["found"] is False and d3["error"]
    root.joinpath(*gs.REL).write_text("<Other/>", encoding="utf-8")
    assert gs.GameSettings(lambda: root, data_dir=data, running=lambda: False).snapshot()["error"]
    none = gs.GameSettings(lambda: None, running=lambda: False).snapshot()
    assert none["found"] is False and none["defaults"]["state"] == "missing" and none["rows"] == []
    after = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}
    for p, v in before.items():
        if p.name != "attributes.xml":                                                      # the test itself rewrote that one
            assert after[p] == v                                                           # nothing in the game folder was written


class FakeSetup:
    def __init__(self, game_dir, data=None):
        self.game_dir, self.data = game_dir, data


def _get(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.status, r.read()


def test_endpoint_is_get_only():
    root = game_with()
    srv = make_server("127.0.0.1", 8786, State(), setup=FakeSetup(root, tempfile.mkdtemp()))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        st, body = _get("http://127.0.0.1:8786/api/gamesettings")
        d = json.loads(body)
        assert st == 200 and d["found"] and d["read_only"] is True and "SECRET" not in body.decode()
        assert json.loads(_get("http://127.0.0.1:8786/api/app")[1])["gamesettings"] is True
        req = urllib.request.Request("http://127.0.0.1:8786/api/gamesettings", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(req, timeout=5)
            raise AssertionError("POST was accepted")
        except urllib.error.HTTPError as e:
            assert e.code == 404                                                            # nothing can be written through the page
    finally:
        srv.shutdown()
        srv.server_close()
    srv2 = make_server("127.0.0.1", 8787, State())
    threading.Thread(target=srv2.serve_forever, daemon=True).start()
    try:
        try:
            _get("http://127.0.0.1:8787/api/gamesettings")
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

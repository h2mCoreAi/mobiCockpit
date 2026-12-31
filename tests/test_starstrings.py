"""StarStrings as the base of the text pack: the download and its checks (a fake GitHub), the layering, the background job. No network, no game."""
import hashlib
import io
import json
import os
import sys
import tempfile
import urllib.error
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cockpit import applog, contractinfo, starstrings, textapply, textpack  # noqa: E402
from test_textapply import game, wait  # noqa: E402
from test_textpack import contract, rep  # noqa: E402

assert applog.log                 # importing it keeps the logged failures off the console

VANILLA = "\ufeffa_title=Haul Boxes\r\nb_title=Kill Bugs\r\nc_title=Old Words\r\nore=Iron\r\nbad=Neon\r\nbad2=Maze\r\nempty=\r\nplain=Same\r\nd_title=Mine It\r\ne=Raw\r\n"
THEIRS = ("\ufeffstarstrings_for_version=sc-alpha-5.0.0_live_77\r\n" + VANILLA[1:]).replace("a_title=Haul Boxes", "a_title=Haul Boxes <EM4>[5 Rep]</EM4>").replace(
    "c_title=Old Words", "c_title=New | Words").replace("ore=Iron", "ore=Iron (RS 10)").replace("bad=Neon", "bad=<EM3>[!]</EM3> Neon").replace("bad2=Maze", "bad2=Maze Mk").replace("empty=", "empty=x")
BUILD = ("sc-alpha-5.0.0", "77")


def zipped(text=b"key=THEIRS\r\n", name="Data/Localization/english/global.ini"):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(name, text)
        z.writestr("../evil.ini", b"x")
    return b.getvalue()


class GitHub:
    """Stands in for `_open`."""

    def __init__(self, data, version="v1"):
        self.data, self.version, self.calls, self.down = data, version, [], False
        self.digest, self.url = None, "https://github.com/MrKraken/StarStrings/releases/download/latest/StarStrings-LIVE.zip"

    def __call__(self, url, timeout):
        self.calls.append(url)
        if self.down:
            raise urllib.error.URLError("offline")
        if "api.github.com" in url:
            digest = self.digest or "sha256:" + hashlib.sha256(self.data).hexdigest()
            return io.BytesIO(json.dumps({"assets": [{"name": "StarStrings-LIVE.zip", "updated_at": self.version, "browser_download_url": self.url, "digest": digest}]}).encode())
        return io.BytesIO(self.data)


def source(data=None, **kw):
    gh = GitHub(zipped() if data is None else data, **kw)
    return starstrings.StarStrings(tempfile.mkdtemp(), opener=gh), gh


def test_the_text_is_downloaded_once_and_the_kept_copy_serves_when_github_cannot():
    s, gh = source()
    assert s.get("LIVE") == (b"key=THEIRS\r\n", "v1", "") and len(gh.calls) == 2
    assert s.get("LIVE")[2] == "" and len(gh.calls) == 3                          # the same version: only looked up
    gh.down = True
    data, version, message = s.get("LIVE")
    assert (data, version) == (b"key=THEIRS\r\n", "v1") and "last time" in message
    (s.folder / "starstrings-LIVE.ini").write_bytes(b"changed")                    # not the file we saved
    assert s.get("LIVE")[0] is None
    assert sorted(p.name for p in s.folder.iterdir()) == ["starstrings-LIVE.ini", "starstrings-LIVE.json"]


def test_a_bad_download_is_never_used():
    s, gh = source()
    gh.digest = "sha256:" + "0" * 64
    assert s.get("LIVE")[0] is None
    for data in (b"not a zip", zipped(name="Data/other.ini"), zipped(name="../Data/Localization/english/global.ini")):
        assert source(data)[0].get("LIVE")[0] is None
    s, gh = source()
    gh.url = "https://evil.example/x.zip"
    assert s.get("LIVE")[0] is None and len(gh.calls) == 1
    for url in ("http://github.com/x", "https://evil.example/x"):
        try:
            starstrings._open(url, 1)
            raise AssertionError("contacted " + url)
        except starstrings.StarStringsError:
            pass


def build(base=THEIRS, options=None, game_build=BUILD):
    a, b, c = (dict(contract(t, None, [rep("One", "ReputationScope_Hauling", 100)]), mode=m) for t, m in (("a_title", "flight"), ("b_title", "land"), ("c_title", "flight")))
    text, report = textpack.generate(VANILLA, {}, [a, b, c], dict(textpack.DEFAULTS, **(options or {})), ["@bad", "@bad2"], base=base, build=game_build)
    return textpack.IniText(text), report, text


def test_starstrings_comes_first_and_our_extras_go_on_top():
    ini, report, text = build()
    assert ini.value("a_title") == "Haul Boxes <EM4>[Flight] [5 Rep]</EM4>"        # their tags, our mode inside them
    assert ini.value("b_title") == "Kill Bugs <EM4>[Land] [100 Rep]</EM4>"         # they left it alone: all ours
    assert ini.value("c_title") == "New | Words <EM4>[Flight]</EM4>"
    assert ini.value("ore") == "Iron (RS 10)" and ini.value("bad") == "<EM3>[!]</EM3> Neon" and ini.value("bad2") == "[!] Maze Mk"
    assert ini.value("plain") == "Same" and text.startswith("\ufeffa_title") and "starstrings_for_version" not in text
    assert report["same_build"] is True and report["starstrings"] == 6 and report["extras"] == 4
    ini, _, _ = build(options={"contract_mode": False, "illegal": False})
    assert ini.value("a_title") == "Haul Boxes <EM4>[5 Rep]</EM4>" and ini.value("bad2") == "Maze Mk"


def test_for_another_game_build_only_texts_that_hold_the_current_wording_are_taken():
    for other in (("sc-alpha-5.0.0", "78"), ("sc-alpha-5.0.1", "77"), None):
        ini, report, _ = build(game_build=other)
        assert report["same_build"] is False and ini.value("ore") == "Iron (RS 10)"
        assert ini.value("c_title") == "Old Words <EM4>[Flight] [100 Rep]</EM4>" and ini.value("empty") == ""
    ini, report, _ = build(base="x=1\r\ny=2\r\n")                                   # not a text file for this game
    assert report["starstrings"] == 0 and ini.value("b_title") == "Kill Bugs <EM4>[Land] [100 Rep]</EM4>"


def pack(root, src, **saved):
    calls = []

    def builder(archive, options, base=None, game_build=None):
        calls.append(base)
        return "key=TEXT %d StarStrings\r\n" % len(calls), {"changed": 1, "starstrings": 1 if base else 0, "same_build": True}
    clock = [1000.0]
    tp = textapply.TextPack(lambda: str(root), textapply.clean_store(saved), lambda: None, running=lambda: False, builder=builder, source=src, now=lambda: clock[0])
    return tp, calls, clock


def test_apply_uses_it_and_keep_current_follows_its_releases():
    root = game(b"mine")
    s, gh = source()
    tp, calls, clock = pack(root, s)
    tp.start("apply")
    assert wait(tp)["state"] == "done" and calls == [b"key=THEIRS\r\n"] and textapply.read_note(root)["starstrings"] == "v1"
    assert tp.refresh_if_stale() is False                                          # not ticked: GitHub is not asked
    n = len(gh.calls)
    tp.store["keep"] = True
    assert tp.refresh_if_stale() is False and len(gh.calls) == n + 1               # nothing newer
    gh.version = "v2"
    assert tp.refresh_if_stale() is False and len(gh.calls) == n + 1               # looked a moment ago
    clock[0] += textapply.CHECK_EVERY
    assert tp.refresh_if_stale() is True and wait(tp)["state"] == "done" and textapply.read_note(root)["starstrings"] == "v2"
    tp.start("restore")
    assert wait(tp)["state"] == "done" and textapply.ini_path(root).read_bytes() == b"mine"       # our pack holds their name, and is still known as ours


def test_offline_the_players_apply_still_works_but_an_automatic_one_keeps_the_pack():
    root = game()
    s, gh = source()
    gh.down = True
    tp, calls, _ = pack(root, s)
    tp.start("apply")
    assert wait(tp)["state"] == "done" and calls == [None] and "could not be downloaded" in tp.status["message"]
    gh.down = False
    tp.start("apply")
    wait(tp)
    before = textapply.ini_path(root).read_bytes()
    gh.down = True
    (s.folder / "starstrings-LIVE.ini").unlink()                                  # and no kept copy either
    tp.start("apply", only_ours=True)
    assert wait(tp)["state"] == "error" and textapply.ini_path(root).read_bytes() == before


def test_a_failing_or_unfit_file_does_not_rebuild_the_pack_over_and_over():
    root = game()
    s, gh = source()
    tp, calls, clock = pack(root, s, keep=True, starstrings=True)
    tp.start("apply")
    wait(tp)
    gh.version, gh.digest = "v2", "sha256:" + "0" * 64                              # a newer one is listed but cannot be fetched
    assert tp.refresh_if_stale() is False and len(calls) == 1
    gh.digest = None
    tp.builder = lambda archive, options, **kw: calls.append(1) or ("key=OURS\r\n", {"changed": 1, "starstrings": 0, "same_build": False})
    clock[0] += textapply.CHECK_EVERY
    assert tp.refresh_if_stale() is True and wait(tp)["state"] == "done" and "does not fit" in tp.status["message"]
    clock[0] += textapply.CHECK_EVERY
    assert tp.refresh_if_stale() is False and len(calls) == 2                       # the same unfit file is not tried again

    os.utime(root / "Data.p4k", (1, 1))                                             # a game update, offline, and no copy kept
    gh.down = True
    (s.folder / "starstrings-LIVE.ini").unlink()
    assert tp.refresh_if_stale() is True and wait(tp)["state"] == "error"
    n = len(gh.calls)
    clock[0] += 1800
    assert tp.refresh_if_stale() is False and len(gh.calls) == n                    # not again half an hour later
    clock[0] += textapply.CHECK_EVERY
    assert tp.refresh_if_stale() is True and wait(tp)["state"] == "error"


def test_a_pack_made_without_starstrings_is_still_rebuilt_when_it_cannot_be_had():
    root = game()
    s, gh = source()
    gh.down = True
    tp, calls, _ = pack(root, s, keep=True, starstrings=True)
    tp.start("apply")
    wait(tp)
    os.utime(root / "Data.p4k", (1, 1))
    assert tp.refresh_if_stale() is True and wait(tp)["state"] == "done" and calls == [None, None]


def test_a_reworded_title_that_also_fits_the_games_wording_finds_its_contracts():
    a, b = {"n": 1}, {"n": 2}
    data = {"exact": {}, "patterns": [["^cargo haul to [^~]{1,60}$", a], ["^cargo haul to [^~]{1,60} \\| from [^~]{1,60}$", dict(a)]]}
    assert contractinfo.find(data, "Cargo haul to Lorville | from Area18") == a
    data["patterns"][1][1] = b
    assert contractinfo.find(data, "Cargo haul to Lorville | from Area18") is None


def test_it_is_ticked_at_first_but_not_for_a_pack_already_kept_current():
    assert textapply.clean_store({})["starstrings"] is True and textapply.clean_store({"keep": True})["starstrings"] is False
    assert textapply.clean_store({"keep": True, "starstrings": True})["starstrings"] is True and textapply.clean_store({"starstrings": "x"})["starstrings"] is False
    root = game()
    s, gh = source()
    tp, calls, _ = pack(root, s, starstrings=False)
    tp.start("apply")
    assert wait(tp)["state"] == "done" and calls == [None] and gh.calls == []       # unticked: nothing is contacted


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

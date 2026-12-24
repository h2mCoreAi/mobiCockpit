"""Localization: flat UTF-8 catalogs, key/placeholder parity, fallback, locale detection, HTTP serving and packaging."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cockpit import i18n, web  # noqa: E402
from cockpit.state import State  # noqa: E402

LOCALES = ROOT / "cockpit" / "locales"
PH = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _pairs(path):
    """Load a flat catalog and refuse duplicate keys."""
    def hook(pairs):
        out = {}
        for k, v in pairs:
            assert k not in out, "duplicate key in %s: %s" % (path.name, k)
            out[k] = v
        return out
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=hook)


def test_catalogs_are_flat_utf8_and_index_lists_them():
    index = json.loads((LOCALES / "index.json").read_text(encoding="utf-8"))
    codes = [x["code"] for x in index["languages"]]
    assert codes[:2] == ["en", "ru"] and len(codes) == len(set(codes))
    for code in codes:
        data = _pairs(LOCALES / (code + ".json"))
        assert data, "empty catalog: " + code
        for key, text in data.items():
            assert isinstance(key, str) and isinstance(text, str) and key and text, (code, key)
            assert "\x00" not in text and key.strip() == key


def test_en_and_ru_have_the_same_keys_and_placeholders():
    en, ru = _pairs(LOCALES / "en.json"), _pairs(LOCALES / "ru.json")
    assert set(en) == set(ru), "key mismatch: missing in ru %s, missing in en %s" % (sorted(set(en) - set(ru))[:10], sorted(set(ru) - set(en))[:10])
    for key in en:
        assert set(PH.findall(en[key])) == set(PH.findall(ru[key])), "placeholder mismatch: " + key


def test_no_same_english_with_different_russian():
    en, ru = _pairs(LOCALES / "en.json"), _pairs(LOCALES / "ru.json")
    seen = {}
    for key, text in en.items():
        if PH.search(text) or "[[" in text:
            continue                       # templates are matched by their own literal words
        if text in seen:
            assert ru[seen[text]] == ru[key], "context conflict: %s / %s (%r)" % (seen[text], key, text)
        else:
            seen[text] = key


def test_python_helper_and_fallbacks():
    assert i18n.tr("common.close", lang="en") == "Close"
    assert i18n.tr("common.close", lang="ru") == "Закрыть"
    assert i18n.tr("no.such.key", lang="ru") == "no.such.key"
    assert i18n.tr("fv.tap_alert_settings", {"name": "Zone"}, lang="ru") == "Настройки тревоги «Zone»."
    # a language that misses a key falls back to English, then to the key
    old_cache, old_languages = i18n._cache, i18n._languages
    try:
        i18n._cache = {"en": {"only.en": "English only"}, "ru": {"only.ru": "Только русский"}}
        i18n._languages = [("en", "English"), ("ru", "Русский")]
        assert i18n.tr("only.en", lang="ru") == "English only"
        assert i18n.tr("only.ru", lang="ru") == "Только русский"
        assert i18n.tr("absent", lang="ru") == "absent"
        assert i18n.resolve_language("ru-RU") == "ru"
        assert i18n.resolve_language("de-DE") == "en"
    finally:
        i18n._cache, i18n._languages = old_cache, old_languages


def test_detect_language_uses_env_then_falls_back():
    old = os.environ.get("MOBICOCKPIT_LANG")
    try:
        os.environ["MOBICOCKPIT_LANG"] = "ru-RU"
        assert i18n.detect_language() == "ru"
        os.environ["MOBICOCKPIT_LANG"] = "en"
        assert i18n.detect_language() == "en"
    finally:
        if old is None:
            os.environ.pop("MOBICOCKPIT_LANG", None)
        else:
            os.environ["MOBICOCKPIT_LANG"] = old


def test_catalog_path_blocks_traversal_and_unknown_names():
    assert i18n.catalog_path("en.json") == LOCALES / "en.json"
    assert i18n.catalog_path("ru.json") == LOCALES / "ru.json"
    assert i18n.catalog_path("index.json") == LOCALES / "index.json"
    assert i18n.catalog_path("pt-BR.json") == LOCALES / "pt-BR.json"
    for bad in ("../en.json", "..\\en.json", "sub/ru.json", "ru.txt", "", "RU.json", "ru.json\0"):
        assert i18n.catalog_path(bad) is None, bad


def test_web_serves_catalogs_and_selector():
    srv = web.make_server("127.0.0.1", 0, State())
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        base = "http://127.0.0.1:%d" % port
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # never send local requests through a system proxy
        page = opener.open(base + "/", timeout=5).read().decode("utf-8")
        assert 'id="langsel"' in page and "i18nInit()" in page and "data-i18n-skip" in page
        for name in ("index.json", "en.json", "ru.json"):
            with opener.open(base + "/locales/" + name, timeout=5) as r:
                assert r.status == 200 and r.headers.get_content_type() == "application/json"
                assert r.read() == (LOCALES / name).read_bytes()
        for name in ("nope.json", "../en.json", "ru.txt"):
            try:
                opener.open(base + "/locales/" + name, timeout=5)
            except urllib.error.HTTPError as e:
                assert e.code in (400, 404), (name, e.code)
            else:
                raise AssertionError("served " + name)
    finally:
        srv.shutdown()
        srv.server_close()


def test_page_script_parses_and_uses_catalog_keys():
    html = (ROOT / "cockpit" / "static" / "index.html").read_text(encoding="utf-8")
    m = re.search(r"<script>([\s\S]*)</script>", html)
    assert m and "globalThis" not in m.group(1)[:10]
    node = shutil.which("node")
    if node:
        with tempfile.TemporaryDirectory() as d:
            js = pathlib.Path(d) / "page.js"
            js.write_text(m.group(1), encoding="utf-8")
            r = subprocess.run([node, "--check", str(js)], capture_output=True, text=True)
            assert r.returncode == 0, r.stderr
    # static tr("key") calls in the page and app.py must exist in both catalogs
    en = _pairs(LOCALES / "en.json")
    keys = set(re.findall(r'(?:window\.)?tr\("([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+)"', html))
    keys |= set(re.findall(r'\btr\("([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+)"', (ROOT / "cockpit" / "app.py").read_text(encoding="utf-8")))
    keys = {k for k in keys if not k.endswith((".", "_"))}       # dynamic prefixes such as "mission.status." + state
    missing = sorted(k for k in keys if k not in en)
    assert not missing, "keys used in code but missing from en.json: %s" % missing


def test_new_075_screens_have_catalog_text():
    """The 0.7.5 setup guide, 3D views and cards must keep their new text in both catalogs."""
    en, ru = _pairs(LOCALES / "en.json"), _pairs(LOCALES / "ru.json")
    for key in ("setup.guide", "setup.run", "setup.tour.flight", "setup.auth_step_options", "foot.no_armor",
                "foot.nothing_carried", "foot.drug_change", "foot.recovery_full", "foot.deaths_downed",
                "fv.building_3d", "fv.no_shield_data", "fv.face_front", "alerts.title.armor"):
        assert key in en and key in ru, key
    assert len(en) == 1270 and len(ru) == 1270


def test_pyinstaller_build_includes_catalogs():
    build = (ROOT / "tools" / "build.ps1").read_text(encoding="utf-8")
    assert '--add-data "$root\\cockpit\\locales;cockpit/locales"' in build
    for need in ("_internal\\cockpit\\locales\\index.json", "_internal\\cockpit\\locales\\en.json", "_internal\\cockpit\\locales\\ru.json"):
        assert need in build, need


def test_manifest_mentions_every_language():
    for code in (x["code"] for x in json.loads((LOCALES / "index.json").read_text(encoding="utf-8"))["languages"]):
        assert (LOCALES / (code + ".json")).is_file(), code


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

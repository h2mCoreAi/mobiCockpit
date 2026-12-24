"""Small stdlib-only localization helper for mobiCockpit's own interface text.

Catalogues live in ``cockpit/locales/<lang>.json``: flat ``{"key": "text"}`` objects in UTF-8,
with ``{name}`` placeholders.  ``index.json`` lists the languages the web selector offers.
The web page uses the same files through ``/locales/<lang>.json``; this module covers the
tray, native window labels and other Python-side messages.

Fallback order: requested language -> English -> the key itself.
Add a language without touching code: copy ``en.json`` to ``<code>.json``, translate the values
(same keys and placeholders), add ``{"code": "<code>", "label": "Native name"}`` to index.json.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import sys

LOCALES = pathlib.Path(__file__).with_name("locales")
DEFAULT = "en"
_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
_NAME = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*\.json")
_cache: dict[str, dict[str, str]] = {}
_languages: list[tuple[str, str]] | None = None


def languages() -> list[tuple[str, str]]:
    """[(code, native label), ...] from index.json, with English as the fallback."""
    global _languages
    if _languages is None:
        try:
            raw = json.loads((LOCALES / "index.json").read_text(encoding="utf-8"))
            got = [(str(item["code"]), str(item["label"])) for item in raw.get("languages", [])
                   if isinstance(item, dict) and item.get("code") and item.get("label")]
        except (OSError, ValueError, TypeError, KeyError):
            got = []
        _languages = got or [(DEFAULT, "English")]
    return _languages


def catalog_path(name: str) -> pathlib.Path | None:
    """The catalogue file for a static-server name, or None for anything unsafe or unknown."""
    if name == "index.json":
        return LOCALES / name
    if not name or not _NAME.fullmatch(name):
        return None
    return LOCALES / name


def catalog(lang: str) -> dict[str, str]:
    """Flat key -> text map for lang (empty for a missing or damaged file)."""
    if lang in _cache:
        return _cache[lang]
    out: dict[str, str] = {}
    path = catalog_path(str(lang) + ".json")
    if path is not None:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                out = {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, str)}
        except (OSError, ValueError):
            pass
    _cache[lang] = out
    return out


def detect_language() -> str:
    """UI language from MOBICOCKPIT_LANG, then the OS user language; English otherwise."""
    override = os.environ.get("MOBICOCKPIT_LANG", "").strip().lower()
    if override:
        return override.replace("_", "-").split("-")[0] or DEFAULT
    if sys.platform == "win32":
        try:
            import ctypes
            lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "ru" if (lcid & 0x3FF) == 0x19 else DEFAULT
        except Exception:
            pass
    try:
        import locale
        name = locale.getlocale()[0] or ""
        return "ru" if name.lower().startswith("ru") else DEFAULT
    except Exception:
        return DEFAULT


def resolve_language(lang: str | None = None) -> str:
    """Pick the best available catalogue: exact tag, then primary tag, then English."""
    wanted = str(lang or detect_language()).strip().replace("_", "-")
    codes = [code for code, _ in languages()]
    if wanted in codes:
        return wanted
    base = wanted.lower().split("-")[0]
    for code in codes:
        if code.lower().split("-")[0] == base:
            return code
    return DEFAULT


def tr(key: str, vars: dict | None = None, lang: str | None = None) -> str:
    """Translate key with {name} placeholders; fall back lang -> English -> key."""
    chosen = resolve_language(lang)
    text = catalog(chosen).get(key)
    if text is None:
        text = catalog(DEFAULT).get(key)
    if text is None:
        text = key
    if not vars:
        return text
    return _PLACEHOLDER.sub(lambda m: str(vars[m.group(1)]) if m.group(1) in vars else m.group(0), text)

# Localization

mobiCockpit's own interface can be shown in English or Russian. The dictionaries are plain files
in `cockpit/locales/`; no extra dependency, build step or service is needed.

## A simple format, like `global.ini`

Star Citizen keeps its own text in `Data\Localization\<lang>\global.ini`: UTF-8, one `key=value`
entry per line, one file per language. This repository uses the same idea for the dashboard:
one UTF-8 file per language, flat key -> text entries, placeholders instead of grammar embedded
in code. The files are JSON rather than INI because the web page reads them directly and Python
uses the same source, so a translator edits one file and both sides follow.

- `cockpit/locales/index.json` lists the offered languages: `{"code": "ru", "label": "Русский"}`.
  `label` is the language's own name and is never translated.
- `cockpit/locales/en.json` is the source catalog and the fallback. `ru.json` is the Russian one.
- Each catalog is one flat JSON object: `{"key": "text"}`. No nesting, comments or markup. Keys are
  stable identifiers such as `header.settings` or `hangar.no_ships`, not the English sentence.
- `{name}` is a placeholder. Names must match between `en.json` and `ru.json`; word order may
  differ. Example: `"fv.tap_alert_settings": "Tap for {name} alert settings."` and
  `"Настройки тревоги «{name}»."`. Unknown placeholders are left untouched.
- Text is plain text: it is written with `textContent` in the page, never as HTML. Apostrophes
  and typographic characters are UTF-8 in the JSON. Keep trailing spaces out of the values; the
  page preserves a text node's surrounding whitespace itself.
- No game text is shipped or copied here: this catalog contains only labels and messages written
  for mobiCockpit. Ship, item, station, commodity and contract names, `Game.log`/telemetry content,
  units, abbreviations and trademarks stay as the game or the code produces them.

## How the page chooses and applies a language

The header has a language selector (`#langsel`) with three modes:

- **Auto** (the default): Russian when the first non-empty browser language starts with `ru`,
  English otherwise. This keeps existing English-locale installations unchanged.
- **English**
- **Русский**

The choice is saved per browser/device in `localStorage` under `dash-lang` (`auto`, `en` or `ru`).
It is applied immediately without a reload: the page keeps each translated node's original text
and the last value it wrote, restores the originals when switching to English, and translates
existing nodes again when switching to Russian. Pop-out windows share the same origin and storage
and listen to `storage` events, so they follow a change made in another window.

The selector is client-side only; it is not sent to the server and does not change `settings.json`.
A tablet or a second browser can therefore keep its own language.

### Python side

`cockpit/i18n.py` uses the same JSON catalogs for the tray menu, notifications, splash status and
startup error dialog in `cockpit/app.py`. The language is chosen once at process start:
`MOBICOCKPIT_LANG` (for example `ru-RU` or `en`) wins, otherwise the Windows user UI language
(`GetUserDefaultUILanguage`) or the POSIX locale is checked, and English is the fallback.
Changing the web selector does not re-language the already running tray menu; restart the app to
pick it up.

## Fallback and errors

Lookup order for every key is: requested language -> English -> the key itself. If a catalog file
is missing, empty or damaged, the page stays usable in English. An untranslated new key therefore
shows its English text, never a blank label. A missing placeholder in a translation leaves
`{name}` visible, which makes the mistake easy to spot; `tests/test_i18n.py` catches it first.

## How existing code is covered

The page is one large file with many string-building functions. The localization layer has two
parts in `cockpit/static/index.html`:

1. `tr(key, vars)` for explicit keys (native dialogs such as `confirm`/`prompt`, help text, options
   and other code-built messages). `i18nTranslate()`/`i18nMsg()` use the same catalogs for English
   source phrases that come from the server.
2. A DOM pass that translates rendered English in text nodes and `title`, `placeholder` and
   `aria-label` attributes by matching the English values in `en.json`: exact phrases first, then
   `{name}` templates. It starts after the catalogs are loaded and observes later DOM changes, so
   values that change every frame are translated without touching every render function. Only
   templates with real literal words are used for matching; generic building blocks such as
   `{count} {status}` are reserved for explicit `tr()` calls, so they cannot reorder unrelated text.
   Nodes with `data-i18n-skip` (the wordmark and byline) are left alone.

When adding UI text, prefer `tr("your.key", {name: value})` (Python: `i18n.tr("your.key", {...})`)
and add the same key to `en.json` and `ru.json`. For an existing English string that is built in
legacy code, add its exact English text (or a `{name}` template) to both catalogs. A new language
does not require either: only a new catalog and an `index.json` entry.

## Adding or correcting a language

1. Copy `cockpit/locales/en.json` to `cockpit/locales/<code>.json` (for example `de.json`).
2. Translate the values. Keep every key and every `{name}` placeholder; leave code identifiers,
   URLs, game names and abbreviations that the source catalog leaves in English.
3. Add `{"code": "<code>", "label": "<native name>"}` to `cockpit/locales/index.json`.
4. Run `python tests/test_i18n.py` (and the project's other tests). The selector is built from
   `index.json`, so no JavaScript or Python change is needed. `label` is shown as-is; the `Auto`
   option is translated by the catalog.

Keys are grouped by area in the authoring history, not in the JSON (which is flat):
`header.*`/`nav.*` for the shell, `flight.*`/`fv.*`/`btn.*` for the pilot visor, `foot.*`/`vital.*`
for on foot, `mfd.*`, `mission.*`, `industry.*`, `hangar.*`, `server.*`, `hudsettings.*`,
`throttle.*`, `hudmgr.*`, `options.*`, `keybinds.*`, `textpack.*`, `update.*`, `help.*`, and
`common.*` for shared words.

## Wiring, serving and packaging

- `cockpit/web.py` serves `GET /locales/<name>.json` (catalogs and `index.json`, read-only, no
  query needed). `i18n.catalog_path()` allows only `index.json` or a
  `xx.json`/`xx-YY.json`-style name, so path traversal and arbitrary files are refused.
- `tools/build.ps1` passes `--add-data "$root\cockpit\locales;cockpit/locales"` to PyInstaller
  (the repository has no checked-in `.spec`; the build script generates it) and checks that
  `_internal\cockpit\locales\index.json`, `en.json` and `ru.json` exist in the package.
  `tests/test_i18n.py` asserts both the `--add-data` line and the package checks.
- `cockpit/i18n.py` locates its catalogs relative to the module
  (`pathlib.Path(__file__).with_name("locales")`), which works both in a source run and in the
  one-folder PyInstaller build.

## Covered now

The English + Russian catalogs rebased onto upstream 0.7.5 contain **1,270 keys**. Counts by key prefix (the flat catalog groups text by area):

| Prefix | Keys |
|---|---:|
| `foot.*` | 120 |
| `setup.*` | 80 |
| `throttle.*` | 80 |
| `help.*` | 67 |
| `hudsettings.*` | 66 |
| `fv.*` | 59 |
| `hudmgr.*` | 57 |
| `options.*` | 55 |
| `server.*` | 52 |
| `alerts.*` | 48 |
| `misc.*` | 47 |
| `industry.*` | 46 |
| `keybinds.*` | 43 |
| `btn.*` | 41 |
| `mfd.*` | 40 |
| `settings.*` | 28 |
| `tray.*` | 28 |
| `mission.*` | 26 |
| `update.*` | 26 |
| `alertword.*` | 25 |
| `hangar.*` | 25 |
| `nav.*` | 25 |
| `textpack.*` | 23 |
| `header.*` | 22 |
| `common.*` | 21 |
| `loadout.*` | 18 |
| `power.*` | 13 |
| `debug.*` | 10 |
| `ifcs.*` | 8 |
| `vital.*` | 8 |
| `contract.*` | 7 |
| `rail.*` | 7 |
| `telemetry.*` | 7 |
| `auth.*` | 6 |
| `deaths.*` | 6 |
| `thrguide.*` | 4 |
| `window.*` | 4 |
| `contracts.*` | 3 |
| `msg.*` | 3 |
| `popbar.*` | 3 |
| `splash.*` | 3 |
| `time.*` | 3 |
| `bottom.*` | 2 |
| `hud.*` | 2 |
| `launch.*` | 2 |
| `app.*` | 1 |
| **Total** | **1270** |

Verified in a **mock** run with a headless Edge in Russian: the setup guide was walked through every step and the whole tab tour, all 14 tabs, the Settings/Help dialogs and five alert dialogs were opened, and the rendered DOM was checked against the phrase pass in the `foot` and `flight` scenes (no script errors). New 0.7.5 coverage includes the setup guide and its optional extras, the 3D armor and ship hints, bare/no-armor and empty-kit states, the Damage/Drug level cards, kit names and missing list, the new alert titles and the `ARMOR` spelling. The probe is a development aid kept only in gitignored `logs/`, not a committed test; `tests/test_i18n.py` guards catalogs, key/placeholder parity, fallbacks, HTTP serving, JS syntax, key use in code and the new 0.7.5 key families. Not verified: native WebView2/tray, packaged PyInstaller build, real game/tablet, the mock `bare` scene probe (interrupted).

## Game terminology glossary (RU)

Russian flight, ship-system and industry labels are checked against the game's
English and Russian `global.ini` (the Russian one is the community VERSiKit
translation, not a CIG official file). Sources, the English term → Russian game
value → applied app strings table and the remaining limits are in
[GAME_GLOSSARY.ru.md](GAME_GLOSSARY.ru.md). The game files are not distributed with
the repository and are not read at runtime for these UI labels.

## Known limits and what is still English

- **Native in-game HUD/overlay drawing** in `cockpit/hud.py`/`hudwin.py` (Pillow text drawn
  over the game) is not routed through the catalogs yet; it remains English. The web HUD Manager
  settings that edit it are translated.
- **Live alert sentences** built by `cockpit/alerts.py` from telemetry and `Game.log` stay
  English unless an exact phrase is in a catalog (common alert words and all alert titles/notes
  are translated). The alert engine's own logs and check messages are English.
- **Alert parameter labels and units** come from `cockpit/alerts.py` (`alerts.REGISTRY`): dialogs can still show English labels such as `Margin past the range (°C)` even though alert titles and notes are translated.
- **Python backend validation/error strings** and console/log output are not fully localized.
  The tray menu, notifications, splash statuses, port error and startup folder state are covered;
  messages that come from arbitrary server exceptions remain as the server produced them.
- **Tray/OS messages** take the language at process start; the web selector changes only the page.
- **Intentionally not translated:** game data and player/game text (`Game.log`, telemetry,
  `global.ini` text, item/ship/station/commodity/contract names, player notes), units and
  abbreviations, brand names and the wordmark, file paths, `user.cfg`/`Data.p4k` identifiers.
- No plural/gender engine and no right-to-left layout work. Russian wording uses neutral count
  phrases where English has a plural; adding a language with complex plural rules may need
  placeholders or separate keys rather than a template change.
- Only English and Russian catalogs ship. `tests/test_i18n.py` requires the two to have equal keys
  and placeholders; future languages should be added to the same checks.
- The native WebView2/tray window and a packaged PyInstaller build were not launched for this
  localization pass. Everything above was checked with Python tests/compile checks and the
  headless browser against the mock on a private port; the PyInstaller resource wiring is
  checked statically, not by a full build.

## Request to the maintainers

This is proposed as a small, dependency-free foundation rather than a final translation service.
Would you accept catalogs under `cockpit/locales/` and the `--add-data` addition in
`tools/build.ps1`? The web layer deliberately translates legacy strings through the English
catalog so the large single-file page did not need a risky rewrite; if you prefer, new code can
migrate to explicit `tr("key", vars)` calls one screen at a time without changing the files or
the fallback. Community help is welcome for Russian wording and for further languages: copy
`en.json`, translate values, add one `index.json` line, and run `python tests/test_i18n.py`. A
maintainer decision is also welcome on whether Python-side strings should eventually move to
`key=value` files of the `global.ini` shape; sharing the flat JSON keeps one source for both
sides today. `LICENSE` and `THIRD_PARTY_NOTICES.md` are intentionally untouched.

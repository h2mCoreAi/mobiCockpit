r"""The game's own options (Options menu), read-only and searchable (owner, 2026-12-21; AGENTS.md rule 2: files on disk, never the process, H1).

Three sources, all read-only:
  * `Data.p4k` entry `Data/Libs/Config/Profiles/default/attributes.xml` (CryXmlB): every option the game knows, its default value and the console
    variable (cvar) behind it. Read once per game build and cached in our own data folder (`gamesettings_defaults.json`), like the keybind defaults.
  * the player's `<game folder>/user/client/0/Profiles/default/attributes.xml`: only the options the player changed.
  * `<game folder>/user.cfg`: console variables the player set by hand.
Labels come from the game's own text file (`Data/Localization/english/global.ini`; the file on disk when there is one, else the copy inside `Data.p4k`).
The game has no list that pairs an option's internal name with its menu label, so a label is found by matching names ("pause_" and "ui_" keys); where
none matches, the label is the internal name split into words and the row says so (`label_src: "name"`). The groups are our own, from name prefixes.
Nothing here writes a game file. Values whose name suggests a secret (the telemetry passphrase, tokens, account ids) are never sent to the page.
"""
import logging
import os
import pathlib
import re
import threading
import time
import xml.etree.ElementTree as ET

from . import cryxml, errors, gamefiles, keydefaults, optionlist, p4k

log = logging.getLogger(__name__)

DEFAULTS_ENTRY = "Data/Libs/Config/Profiles/default/attributes.xml"
CACHE_NAME = "gamesettings_defaults.json"
REL = ("user", "client", "0", "Profiles", "default", "attributes.xml")
MAX_BYTES = 8 * 1024 * 1024
SECRET_WORDS = {"pass", "passphrase", "password", "passwd", "token", "secret", "auth", "urn", "hash", "session", "cookie", "login", "email", "account", "handle", "credential", "credentials", "qrcode", "qr"}
_TOKENS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")


def secret_name(name):
    """True when a whole WORD of the name says secret (`GameTelemetryPassphrase`, `server.token`, `selectedShipURN_x`), never a part of a word (`Return`, `Passenger`)."""
    return any(t.lower() in SECRET_WORDS for t in _TOKENS.findall(name or ""))


def noise_name(name):
    """Account entitlement ids and a session QR code: nothing to show, so not even a row."""
    return "qrcode" in norm(name) or any(t.lower() == "urn" for t in _TOKENS.findall(name or ""))


PREFIXES = ("", "pause", "pauseoptions", "ui", "uioptions", "options", "uipause", "pausesettings", "uisettings")
GROUPS = (                                                                   # (group, name pattern), first match wins; our own sorting, not the game's
    ("Network and telemetry", r"^(GameTelemetry|PreferredRegion|LocalServices)"),
    ("Head tracking", r"^(Headtracking|HeadTracking|Tobii|EnableFaceware|FoIPCamera)"),
    ("Audio and voice", r"^(Audio|SFXVolume|DialogueVolume|MuteMicrophone|EnableLevelActivated|PreferredAudioInput|Subtitles|CockpitAudio|ContextualDialog)"),
    ("Graphics and display", r"^(SysSpec|MSAA|Resolution|Width|Height|WindowMode|FOV|Brightness|Contrast|Gamma|HDR|Overscan|AspectModifier|Stereo|Anisotropic|MotionBlur|FilmGrain|ChromaticAberration|VSync|AutoDetect|Preset|DepthOfField|Sharpen|Antialias|Upscal|Dlss|Fsr|GlobalIllumination|Fog|Particles|Shadow|Texture|Water|Planet|Object|Shading|PostProcess|GasCloud|VideoComms)"),
    ("Flight and ship controls", r"^(IFCS|FlightController|Flight|Weapon_Setting|Pilot|Turret|ManualGimbal|LookAhead|VJoy|Missiles|SpeedThrottle|Engineering|LightGroup|VelocityIndicator|ShowScanWave|LockVehicle|VehicleSeat|Salvage|Tractor|GForce|ShowSelectedTarget|AutoZoom|CameraSpring|ShakeScale)"),
    ("Mouse, stick and gamepad", r"(Sensitivity|^Invert|^Controller|^Aim|^ADS|^Zoom|^HoldToggle|^Mouse|Vibration|Deadzone|^Interaction|Toggle$|^Sprint|^Crouch|^Prone)"),
    ("Interface and HUD", r"^(Show|Crosshair|ControlHints|InputPrompt|ShipEntry|StarMap|Restrict|Hint|Hud|Notification)"),
)
_GROUPS = [(g, re.compile(p)) for g, p in GROUPS]


# ------------------------------------------------------------------ names and labels
def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def words(name):
    """`IFCS_Setting_GSafeEnabled` -> `IFCS Setting G Safe Enabled` (a readable stand-in when the game has no label)."""
    s = (name or "").replace("_", " ").replace("/", " / ")
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s)
    s = re.sub(r"\s+", " ", s).strip()
    for bad, good in (("Vo IP", "VoIP"), ("Fo IP", "FoIP"), ("M S A A", "MSAA"), ("H D R", "HDR"), ("A D S", "ADS"), ("F O V", "FOV"), ("V Joy", "VJoy"), ("Mgv", "MGV"), ("G Force", "G-force"), ("G Safe", "G-safe")):
        s = s.replace(bad, good)
    return s


def group_of(name):
    for g, rx in _GROUPS:
        if rx.search(name):
            return g
    return "Other"


def variants(name):
    b = norm(name)
    out = [b]
    for suf in ("enabled", "setting", "default"):
        if b.endswith(suf) and len(b) > len(suf):
            out.append(b[:-len(suf)])
    for pre in ("ifcssetting", "flightcontrollersetting", "weaponsetting", "audio", "headtracking", "tobii"):
        if b.startswith(pre) and len(b) > len(pre):
            out.append(b[len(pre):])
    return list(dict.fromkeys(out))


def parse_ini(text):
    """{normalised key: (key, text)} for the keys an option label can live under (`pause_...` and `ui_...`)."""
    by = {}
    for line in text.splitlines():
        k, sep, v = line.partition("=")
        if not sep:
            continue
        k = k.strip().lstrip("\ufeff")
        if k.lower().endswith(",p"):
            k = k[:-2]
        kl = k.lower()
        if kl.startswith(("pause_", "ui_")):
            by.setdefault(norm(kl), (k, v.strip().replace("\\n", " ")))
    return by


def find_label(name, by, exact=None):
    """(label, help) from the text keys, or ("", ""). `exact` (a list) gets True when the match used the full name, False for a looser variant."""
    for i, v in enumerate(variants(name)):
        for p in PREFIXES:
            hit = by.get(p + v)
            if hit:
                tt = by.get(norm(hit[0]) + "tt") or by.get(norm(hit[0]) + "tooltip") or by.get(norm(hit[0]) + "desc")
                if exact is not None:
                    exact.append(i == 0)
                return hit[1], tt[1] if tt else ""
    return "", ""


def read_ini_text(game_dir, archive, entries):
    disk = pathlib.Path(game_dir) / "Data" / "Localization" / "english" / "global.ini"
    try:
        if disk.is_file() and disk.stat().st_size < 64 * 1024 * 1024:
            return disk.read_bytes().decode("utf-8-sig", "replace")
    except OSError:
        pass
    if keydefaults.GLOBAL_INI in entries:
        return p4k.read_entry(archive, entries[keydefaults.GLOBAL_INI], limit=200 * 1024 * 1024).decode("utf-8-sig", "replace")
    return ""


# ------------------------------------------------------------------ the game's defaults (built once per game build)
def build(game_dir, archive=None):
    """-> {"attrs": [{name, cvar, default, label, help, group, flags}]} from Data.p4k."""
    archive = archive or keydefaults.p4k_path(game_dir)
    if archive is None:
        raise p4k.P4kError("Data.p4k not found")
    entries = p4k.find_entries(archive, [DEFAULTS_ENTRY, keydefaults.GLOBAL_INI])
    if DEFAULTS_ENTRY not in entries:
        raise p4k.P4kError("the default options are not in this build of the game")
    root = cryxml.parse(p4k.read_entry(archive, entries[DEFAULTS_ENTRY]))
    by = parse_ini(read_ini_text(game_dir, archive, entries))
    attrs, seen = [], {}
    for a in root.iter("Attr"):
        name = a.get("name") or ""
        plat = a.get("platform") or ""
        if not name or (plat and "pc" not in plat.lower().split("|")):                    # a console-only default is not ours
            continue
        if name in seen and not plat:
            continue
        ex = []
        label, hlp = find_label(name, by, ex)
        row = {"name": name, "cvar": a.get("cvar") or "", "default": a.get("value") or "", "label": label or words(name), "label_src": ("game" if ex and ex[0] else "close") if label else "name",
               "help": hlp, "group": group_of(name),
               "vr": a.get("separateVR") == "1", "preview": a.get("preview") == "1", "game_only": a.get("gameOnly") == "1"}
        if name in seen:
            attrs[seen[name]] = row
        else:
            seen[name] = len(attrs)
            attrs.append(row)
    return {"attrs": attrs, "labels_found": sum(1 for r in attrs if r["label_src"] != "name")}


# ------------------------------------------------------------------ the player's files
def attributes_file(game_dir):
    """Where the player's attributes.xml belongs, there or not (its backups are beside it)."""
    return pathlib.Path(game_dir).joinpath(*REL) if game_dir else None


def attributes_path(game_dir):
    p = attributes_file(game_dir)
    return p if p and p.is_file() else None


def parse_attributes(text):
    """The player's attributes.xml -> {name: value}. Raises ValueError for anything that is not one."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise errors.Refused("not a readable attributes file") from e
    if root.tag != "Attributes":
        raise errors.Refused("not an attributes file")
    return {a.get("name"): a.get("value", "") for a in root.iter("Attr") if a.get("name")}


def parse_cfg(text):
    """user.cfg -> {cvar (lowercase): (cvar, value)}; `--` and `;` start a comment line."""
    out = {}
    for line in text.splitlines():
        t = line.strip()
        if not t or t.startswith(("--", ";", "//", "#")):
            continue
        k, sep, v = t.partition("=")
        if sep and k.strip():
            out[k.strip().lower()] = (k.strip(), v.strip())
    return out


def same(a, b):
    """`1` and `1.0` are the same value."""
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return str(a).strip().lower() == str(b).strip().lower()


def _read(path, limit=MAX_BYTES):
    st = os.stat(path)
    if st.st_size > limit:
        raise errors.Refused("file is too large")
    with open(path, "rb") as f:                                                 # read-only; the game may be writing it, a half file is retried next time
        return f.read(limit + 1).decode("utf-8-sig", "replace"), (st.st_size, st.st_mtime_ns)


def merge(defaults, mine, cfg):
    """Every option the game knows, with the player's value; then what only the player's files hold. Secrets are hidden, never sent."""
    cfg = cfg or {}
    rows, known = [], set()
    for d in (defaults or {}).get("attrs", []):
        name = d["name"]
        known.add(name)
        have = name in (mine or {})
        value = mine[name] if have else d["default"]
        row = dict(d, value=value, source="yours" if have else "default", changed=have and not same(value, d["default"]))
        c = cfg.get(d["cvar"].lower()) if d["cvar"] else None
        if c:
            row["cfg"] = c[1]
        rows.append(row)
    for name, value in (mine or {}).items():
        if name not in known and not noise_name(name):
            rows.append({"name": name, "cvar": "", "default": "", "label": words(name), "label_src": "name", "help": "", "group": "Not in the game's default list",
                         "value": value, "source": "yours", "changed": True, "vr": False, "preview": False, "game_only": False})
    cvars = {r["cvar"].lower() for r in rows if r["cvar"]}
    for key, (k, v) in sorted(cfg.items()):
        if key not in cvars:
            rows.append({"name": k, "cvar": k, "default": "", "label": k, "label_src": "name", "help": "", "group": "user.cfg (console variables)",
                         "value": v, "source": "user.cfg", "changed": True, "vr": False, "preview": False, "game_only": False})
    for r in rows:
        if secret_name(r["name"]) or secret_name(r["cvar"]) or str(r["value"]).lower().startswith("urn:"):
            r["value"], r["default"], r["masked"] = "", "", True
            r.pop("cfg", None)
    for r in rows:                                                              # the owner's chosen list (cockpit/optionlist.py): their wording, their order, real value rules
        e = optionlist.BY_NAME.get(r["name"])
        if e and not r.get("masked") and r["source"] != "user.cfg":
            r["my"] = {k: v for k, v in e.items() if k != "name"}
            r["label"], r["label_src"], r["group"] = e["label"], "list", e["group"]
    rows.sort(key=lambda r: (("my" not in r), r["my"]["order"] if "my" in r else 0, r["group"] == "Other", r["group"].startswith(("Not in", "user.cfg")), r["group"].lower(), r["label"].lower()))
    return rows


class GameSettings:
    """Cached, read-only view. `snapshot()` rereads the player's two files only when their size or time changed."""

    def __init__(self, get_game_dir, data_dir=None, defaults=None, running=gamefiles.game_running, clock=time.monotonic):
        self.get_game_dir, self.running, self.clock = get_game_dir, running, clock
        self.defaults = defaults if defaults is not None else keydefaults.Defaults(get_game_dir, data_dir, builder=build, cache_name=CACHE_NAME, what="options")
        self._lock = threading.Lock()
        self._keys, self._mine, self._cfg, self._merged = {}, None, None, None
        self._run_at, self._run = -1e9, False

    def _file(self, tag, path, parser):
        if path is None:
            self._keys[tag] = None
            return None, None
        try:
            st = os.stat(path)
            key = (str(path), st.st_size, st.st_mtime_ns)
            if self._keys.get(tag) != key or getattr(self, "_v_" + tag, None) is None:
                text, _ = _read(path)
                setattr(self, "_v_" + tag, parser(text))
                self._keys[tag] = key
                self._merged = None
            return getattr(self, "_v_" + tag), None
        except (OSError, ValueError) as e:
            self._keys[tag] = None
            setattr(self, "_v_" + tag, None)
            self._merged = None
            log.exception("a game options file could not be read")
            return None, errors.plain(e)

    def _running_now(self):
        now = self.clock()
        if now - self._run_at > 5:
            self._run, self._run_at = bool(self.running()), now                # a slow process list must not hold the lock
        return self._run

    def snapshot(self):
        running = self._running_now()
        with self._lock:
            gd = self.get_game_dir()
            mine, err1 = self._file("attr", attributes_path(gd), parse_attributes)
            cfgp = pathlib.Path(gd) / "user.cfg" if gd else None
            cfg, err2 = self._file("cfg", cfgp if cfgp and cfgp.is_file() else None, parse_cfg)
            dflt, dstate = self.defaults.get()
            sig = (id(dflt), id(mine), id(cfg))
            if self._merged is None or self._merged[0] != sig:
                self._merged = (sig, merge(dflt, mine, cfg))
            rows = self._merged[1]
            return {"found": mine is not None, "error": err1 or err2, "defaults": dstate, "rows": rows, "total": len(rows), "changed": sum(1 for r in rows if r["changed"]),
                    "running": running, "read_only": True,
                    "note": "Read only. Changing options is not built yet; when it is, it will only work while Star Citizen is closed."}

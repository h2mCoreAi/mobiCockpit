r"""StarStrings updater (rule 13): keeps the community localisation file `Data\Localization\english\global.ini` current.

Ported from the owner's own PowerShell launcher, with the gaps closed. It runs automatically (a little after the app starts and every few hours
after; the player can switch that off in Settings) or when the player clicks Update, never while Star Citizen is running, and it touches only:
  * `Data\Localization\**\*.ini` under the LIVE / PTU folder (a backup of the file that was there is kept next to it, once), and
  * one line, `g_language = english`, appended to `user.cfg` when it is missing (never rewritten, never removed).
The only network use is HTTPS to api.github.com and GitHub's release-asset hosts, for the one fixed repository, with a generic User-Agent
and nothing about the player. The download is size-capped, checked against GitHub's published SHA-256 when there is one, and every path in the
zip is validated before a byte is written (no `..`, no absolute paths, only `.ini` under `Data/Localization/`).
Everything that touches the network, the clock or the process list is injectable, so the tests need none of them.
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = "MrKraken/StarStrings"
CHANNELS = (("LIVE", "latest", "StarStrings-LIVE.zip"), ("PTU", "latest-ptu", "StarStrings-PTU.zip"))
API_HOST = "api.github.com"
DOWNLOAD_HOSTS = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
USER_AGENT = "mobiCockpit-starstrings"                       # generic: no name, no version of the player's PC
MAX_JSON = 512 * 1024
MAX_ZIP = 64 * 1024 * 1024
MAX_UNPACKED = 192 * 1024 * 1024
ALLOWED_PREFIX = "Data/Localization/"
LANG_LINE = "g_language = english"
BACKUP_SUFFIX = ".mobicockpit-backup"


class StarStringsError(Exception):
    pass


# ------------------------------------------------------------------ paths and zip entries
def safe_target(root, name):
    """The file a zip entry would be written to, or None when the entry is not allowed. Nothing outside `root\\Data\\Localization`,
    only `.ini` files, no absolute or drive paths, no `..`, no backslashes."""
    if not isinstance(name, str) or not name or "\\" in name or "\x00" in name or name.startswith("/") or ":" in name:
        return None
    parts = name.split("/")
    if not name.startswith(ALLOWED_PREFIX) or any(p in ("", ".", "..") for p in parts) or not name.lower().endswith(".ini"):
        return None
    root = pathlib.Path(root)
    dest = root.joinpath(*parts)
    base = (root / "Data" / "Localization").resolve()
    try:
        dest.resolve().relative_to(base)
    except ValueError:
        return None
    return dest


def plan_zip(zf, root):
    """[(ZipInfo, destination)] for the allowed entries; raises StarStringsError for a zip that must not be used."""
    out, total = [], 0
    for e in zf.infolist():
        if e.is_dir():
            continue
        dest = safe_target(root, e.filename)
        if dest is None:
            continue                                         # not ours to write: skipped, never extracted
        total += e.file_size
        if e.file_size > MAX_UNPACKED or total > MAX_UNPACKED:
            raise StarStringsError("the download unpacks to an unreasonable size")
        out.append((e, dest))
    if not any(d.name.lower() == "global.ini" for _, d in out):
        raise StarStringsError("the download has no Data/Localization/.../global.ini")
    return out


# ------------------------------------------------------------------ network (HTTPS to GitHub only)
class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlparse(newurl)
        if u.scheme != "https" or u.hostname not in DOWNLOAD_HOSTS + (API_HOST,):
            raise StarStringsError("refused a redirect to %s" % (u.hostname or "an unknown host"))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url, timeout):
    u = urllib.parse.urlparse(url)
    if u.scheme != "https" or u.hostname not in DOWNLOAD_HOSTS + (API_HOST,):
        raise StarStringsError("refused to contact %s" % (u.hostname or "an unknown host"))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    return urllib.request.build_opener(_Redirects).open(req, timeout=timeout)


def fetch_release(tag, asset_name, opener=_open):
    """{name, url, updated_at, size, digest, release} for one channel's asset (metadata only; nothing is downloaded)."""
    with opener("https://%s/repos/%s/releases/tags/%s" % (API_HOST, REPO, urllib.parse.quote(tag)), 15) as r:
        raw = r.read(MAX_JSON + 1)
    if len(raw) > MAX_JSON:
        raise StarStringsError("GitHub's answer is too large")
    rel = json.loads(raw)
    asset = next((a for a in rel.get("assets", []) if isinstance(a, dict) and a.get("name") == asset_name), None)
    if not asset:
        raise StarStringsError("%s is not in release %s" % (asset_name, tag))
    url = asset.get("browser_download_url")
    if not isinstance(url, str) or urllib.parse.urlparse(url).hostname not in DOWNLOAD_HOSTS:
        raise StarStringsError("the release points somewhere unexpected")
    digest = asset.get("digest") if isinstance(asset.get("digest"), str) and asset["digest"].startswith("sha256:") else None
    return {"name": asset_name, "url": url, "updated_at": str(asset.get("updated_at") or ""), "size": asset.get("size"),
            "digest": digest[7:].lower() if digest else None, "release": str(rel.get("name") or tag)}


def download(asset, dest, opener=_open):
    """Fetch the zip to `dest` (size-capped), and check its SHA-256 against the one GitHub published, when there is one."""
    h, n = hashlib.sha256(), 0
    with opener(asset["url"], 120) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            n += len(chunk)
            if n > MAX_ZIP:
                raise StarStringsError("the download is larger than expected")
            h.update(chunk)
            f.write(chunk)
    if asset.get("digest") and h.hexdigest() != asset["digest"]:
        raise StarStringsError("the download does not match the hash GitHub published")
    return h.hexdigest()


# ------------------------------------------------------------------ writing
def install(zip_path, root):
    """Write the allowed entries of the zip under `root`. Each file goes to a temp name first and is swapped in, and what was there is kept
    once as `<name>.mobicockpit-backup`. Returns the list of files written."""
    written = []
    with zipfile.ZipFile(zip_path) as zf:
        if zf.testzip() is not None:
            raise StarStringsError("the download is damaged")
        plan = plan_zip(zf, root)                            # validated completely before anything is written
        for e, dest in plan:
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".mobicockpit-tmp")
            try:
                with zf.open(e) as src, open(tmp, "wb") as out:
                    shutil.copyfileobj(src, out)
                backup = dest.with_name(dest.name + BACKUP_SUFFIX)
                if dest.exists() and not backup.exists():
                    shutil.copy2(dest, backup)
                os.replace(tmp, dest)
            finally:
                try:
                    tmp.unlink()
                except OSError:
                    pass
            written.append(dest)
    return written


def ensure_language_line(root):
    """Append `g_language = english` to user.cfg when no g_language line exists. Returns True if it added the line. Never edits anything else."""
    cfg = pathlib.Path(root) / "user.cfg"
    try:
        text = cfg.read_text(encoding="utf-8", errors="replace") if cfg.exists() else ""
    except OSError:
        return False
    for line in text.splitlines():
        if line.strip().lower().startswith("g_language") and "=" in line:
            return False
    with open(cfg, "a", encoding="utf-8", newline="") as f:
        f.write(("\r\n" if text and not text.endswith(("\n", "\r")) else "") + LANG_LINE + "\r\n")
    return True


# ------------------------------------------------------------------ the whole job
def game_running():
    """True while StarCitizen.exe is in the process list (a read-only look; the process is never touched)."""
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq StarCitizen.exe", "/NH", "/FO", "CSV"], capture_output=True, text=True, timeout=10,
                             creationflags=0x08000000).stdout
        return "starcitizen.exe" in out.lower()
    except (OSError, subprocess.SubprocessError):
        return False


def channel_roots(game_dir):
    """[(name, folder)] of the installed channels: LIVE and PTU next to each other, or just the chosen folder."""
    if not game_dir:
        return []
    g = pathlib.Path(game_dir)
    found = [(n, g.parent / n) for n, _, _ in CHANNELS if (g.parent / n).is_dir()]
    if found and any(p.resolve() == g.resolve() for _, p in found):
        return found
    return [("LIVE", g)] if g.is_dir() else []


def update_channel(name, root, current, opener=_open, tmpdir=None, language=True, force=False):
    """One channel. `current` is the version stamp stored after the last update. Returns {state, message, version}:
    state is 'updated', 'current' or 'failed'."""
    tag, asset_name = next((t, a) for n, t, a in CHANNELS if n == name)
    ini = pathlib.Path(root) / "Data" / "Localization" / "english" / "global.ini"
    try:
        asset = fetch_release(tag, asset_name, opener)
        if not force and asset["updated_at"] == current and ini.exists():
            res = {"state": "current", "message": "up to date", "version": asset["updated_at"]}
        else:
            fd, zpath = tempfile.mkstemp(suffix=".zip", prefix="mobicockpit-ss-", dir=tmpdir)
            os.close(fd)
            try:
                download(asset, zpath, opener)
                files = install(zpath, root)
            finally:
                try:
                    os.unlink(zpath)
                except OSError:
                    pass
            res = {"state": "updated", "message": "updated to %s (%d file%s)" % (asset["release"], len(files), "" if len(files) == 1 else "s"),
                   "version": asset["updated_at"]}
        if language and ensure_language_line(root):
            res["message"] += "; added g_language to user.cfg"
        return res
    except (StarStringsError, urllib.error.URLError, OSError, ValueError, zipfile.BadZipFile) as e:
        return {"state": "failed", "message": str(e)[:160] or type(e).__name__, "version": current}


def clean_store(raw):
    """The saved state made safe: the version stamp of each channel, 'auto' (check when the app starts) and 'language' (add the user.cfg line)."""
    raw = raw if isinstance(raw, dict) else {}
    out = {n: raw[n][:40] for n, _, _ in CHANNELS if isinstance(raw.get(n), str) and raw[n]}
    out["auto"] = raw.get("auto") is not False                 # automatic updates are the default; only an explicit false turns them off
    out["language"] = raw.get("language") is not False
    return out


class Updater:
    """Runs the update on a background thread and keeps the status the page reads. `versions` is a dict that the caller saves."""

    def __init__(self, get_game_dir, versions, save, opener=_open, running=game_running):
        self.get_game_dir, self.versions, self.save, self.opener, self.running = get_game_dir, versions, save, opener, running
        self.lock = threading.Lock()
        self.status = {"state": "idle", "message": "", "channels": {}, "at": None}

    def snapshot(self):
        with self.lock:
            s = dict(self.status, channels=dict(self.status["channels"]))
        s["game_running"] = bool(self.running())
        s["installed"] = {n: self.versions.get(n) for n, _ in channel_roots(self.get_game_dir())}
        s["auto"] = self.versions.get("auto") is not False
        s["language"] = self.versions.get("language") is not False
        return s

    def start(self, force=False):
        """Begin an update. Returns the status (state 'running', or 'refused' with the reason)."""
        with self.lock:
            if self.status["state"] == "running":
                return dict(self.status)
        if self.running():
            return self._set(state="refused", message="Star Citizen is running. Close it first: its files are in use.", channels={})
        roots = channel_roots(self.get_game_dir())
        if not roots:
            return self._set(state="refused", message="Set the game folder first (General, Game folder).", channels={})
        self._set(state="running", message="Checking...", channels={})
        threading.Thread(target=self._run, args=(roots, force), daemon=True, name="starstrings").start()
        return self.snapshot()

    def _set(self, **kw):
        with self.lock:
            self.status.update(kw, at=time.time())
            return dict(self.status)

    def _run(self, roots, force):
        results = {}
        try:
            for name, root in roots:
                if self.running():                           # the game started meanwhile: stop before touching more files
                    results[name] = {"state": "failed", "message": "Star Citizen started; nothing more was changed", "version": self.versions.get(name)}
                    break
                res = update_channel(name, root, self.versions.get(name), self.opener, language=self.versions.get("language") is not False, force=force)
                results[name] = res
                if res["state"] in ("updated", "current") and res["version"]:
                    self.versions[name] = res["version"]
                self._set(channels=dict(results))
            self.save()
            bad = [n for n, r in results.items() if r["state"] == "failed"]
            self._set(state="error" if bad else "done", channels=results,
                      message=("Failed for " + ", ".join(bad)) if bad else "Done")
        except Exception as e:                               # never leave the page waiting on a thread that died
            self._set(state="error", message="%s: %s" % (type(e).__name__, e))

"""The in-app updater (rule 14, plan: docs/UPDATER_PLAN.md, phase 3).

One path, each stage logs one line to `updater.log` and has its own error code, so a report says which stage broke:

    check  -> available / current / notice / not_installed      (`check_failed`)
    install: download (checked against the feed's SHA-256)      (`download_failed`, `verify_failed`)
             apply: Velopack's Update.exe waits for us to quit, switches versions and restarts us   (`apply_failed`)

Network: HTTPS to GitHub for this one repository only (the Velopack client's `GithubSource`; a plain-zip or source copy only
reads the latest release's version through `api.github.com`). Nothing about the player is sent. Nothing is installed without the
player's click (`install`), and the web layer only lets a loopback client press it. Everything Velopack, the clock and the network
is injectable so the tests need none of them.
"""
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import __version__, elevated, errors

REPO = "h2mCoreAi/mobiCockpit"
REPO_URL = "https://github.com/" + REPO
RELEASES_URL = REPO_URL + "/releases/latest"
API_LATEST = "https://api.github.com/repos/%s/releases/latest" % REPO
USER_AGENT = "mobiCockpit-update"                       # generic: no version of the PC, nothing about the player
MAX_JSON = 512 * 1024
LOG_MAX = 64 * 1024
FAILED = {"check_failed": "Could not check for updates. Are you online?", "download_failed": "The download did not finish.",
          "verify_failed": "The download was damaged, so it was thrown away.", "apply_failed": "The update could not be installed."}      # the page's words; updater.log has the details
BUSY = ("checking", "downloading", "applying")
TEST_FEED_ENV = "MOBICOCKPIT_TEST_UPDATE_FEED"          # tests from source only: a feed on THIS PC (http://127.0.0.1:port/ or localhost); any other value is ignored, and the packaged app never reads it
_LOCAL_FEED = re.compile(r"^http://(127\.0\.0\.1|localhost)(:\d{1,5})?/")


class NotInstalled(Exception):
    """This copy was not installed by the installer (a source run or a plain zip): it cannot update itself."""


# ------------------------------------------------------------------ versions and saved options
def parse_version(text):
    """'v0.2.3' or '0.2.3' -> (0, 2, 3); anything else (including a prerelease suffix) -> None."""
    t = str(text or "").strip().lstrip("vV")
    parts = t.split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)


def is_newer(latest, current):
    a, b = parse_version(latest), parse_version(current)
    return a is not None and b is not None and a > b


def clean_store(raw):
    """The saved options made safe: 'auto' (check on its own, on unless explicitly false) and 'skip' (a version the player said no to)."""
    raw = raw if isinstance(raw, dict) else {}
    skip = raw.get("skip")
    return {"auto": raw.get("auto") is not False, "skip": skip[:20] if isinstance(skip, str) and parse_version(skip) else ""}


# ------------------------------------------------------------------ the real Velopack manager and the plain-copy notice
def installed_root():
    """The install folder when this is a packaged exe started by the installer (Update.exe sits next to `current`), else None."""
    if not getattr(sys, "frozen", False):
        return None
    root = os.path.dirname(os.path.dirname(sys.executable))
    return root if os.path.isfile(os.path.join(root, "Update.exe")) else None


def feed_url(environ=None):
    """The local test feed, or "" for the real one. The packaged app always uses the real one, whatever the environment says."""
    if getattr(sys, "frozen", False):
        return ""
    feed = (os.environ if environ is None else environ).get(TEST_FEED_ENV, "")
    return feed if _LOCAL_FEED.match(feed) else ""


def real_manager():
    """A Velopack UpdateManager reading this repository's GitHub releases. Raises NotInstalled for a copy the installer did not make."""
    try:
        import velopack
    except ImportError as e:
        raise NotInstalled("the updater module is not available in this copy") from e
    feed = feed_url()
    source = velopack.HttpSource(feed) if feed else velopack.GithubSource(REPO_URL)     # never any other host
    try:
        return velopack.UpdateManager(source)
    except RuntimeError as e:
        if "not properly installed" in str(e) or "locate" in str(e):
            raise NotInstalled(str(e)) from e
        raise


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise OSError("refused a redirect")


def latest_release(opener=None):
    """{'version', 'url'} of the newest published release (metadata only). Used by copies that cannot install an update themselves."""
    if opener is None:
        req = urllib.request.Request(API_LATEST, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
        with urllib.request.build_opener(_Redirects).open(req, timeout=15) as r:
            raw = r.read(MAX_JSON + 1)
    else:
        raw = opener(API_LATEST)
    if len(raw) > MAX_JSON:
        raise ValueError("GitHub's answer is too large")
    tag = json.loads(raw).get("tag_name")
    if parse_version(tag) is None:
        raise ValueError("the latest release has no usable version")
    return {"version": str(tag).lstrip("vV"), "url": RELEASES_URL}


# ------------------------------------------------------------------ the updater
class Updater:
    """Keeps the status the page reads (`snapshot()`); `check()` and `install()` run on a background thread.
    `store` is the dict from `clean_store`, `save()` writes it; `quit_app()` closes the app after the apply is handed to Velopack."""

    def __init__(self, store, save, quit_app=None, factory=real_manager, notice=latest_release, current=__version__,
                 log_path=None, packages_dir=None, clock=time.time, restart_args=None, running=None, admin=elevated.is_admin):
        self.store, self.save, self.quit_app, self.factory, self.notice = store, save, quit_app, factory, notice
        self.current, self.log_path, self.packages_dir, self.clock = current, log_path, packages_dir, clock
        self.restart_args = list(restart_args) if restart_args else None          # the new version starts with the arguments this one had
        self.running = running                                                      # () -> True while Star Citizen runs (a read-only process-list look); None = never
        self.admin = admin                                                          # () -> True when this copy runs as administrator: it then installs nothing
        self.lock = threading.Lock()
        self.status = {"state": "idle", "message": "", "error": None, "latest": None, "current": current, "url": RELEASES_URL, "progress": 0, "at": None}
        self.manager = None
        self.info = None
        self.thread = None

    # ---- status
    def snapshot(self):
        with self.lock:
            s = dict(self.status)
        s["auto"] = self.store.get("auto") is not False
        s["skip"] = self.store.get("skip") or ""
        s["skipped"] = bool(s["latest"] and s["skip"] == s["latest"])
        s["blocked"] = elevated.why_off("it does not install updates") if s["state"] == "available" and self.admin() else ""
        s["installable"] = s["state"] == "available" and not s["blocked"]
        s["game_running"] = bool(self.running and s["state"] == "available" and self.running())   # only informs: an update touches the app's own folder, never the game, so it may install while the game runs (the app restarts for a few seconds)
        return s

    def _set(self, **kw):
        with self.lock:
            self.status.update(kw, at=self.clock())
            return dict(self.status)

    def _log(self, stage, msg):
        if not self.log_path:
            return
        try:
            line = "%s  [%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.clock())), stage, msg)
            if os.path.isfile(self.log_path) and os.path.getsize(self.log_path) > LOG_MAX:
                with open(self.log_path, "rb") as f:
                    f.seek(-LOG_MAX // 2, os.SEEK_END)
                    tail = f.read()
                with open(self.log_path, "wb") as f:
                    f.write(tail)
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass                                             # a log that cannot be written must never stop an update

    def _fail(self, code, e):
        self._log(code, ("%s: %s" % (type(e).__name__, e))[:200])          # updater.log, on this PC only: network and install errors need their text
        return self._set(state="error", error=code, message=FAILED[code] + " The details are in updater.log.", progress=0)

    # ---- options
    def set_auto(self, on):
        self.store["auto"] = on is True
        self.save()
        return self.snapshot()

    def skip(self, version):
        if parse_version(version) is None:
            raise errors.Refused("expected a version like 1.2.3")
        self.store["skip"] = str(version).lstrip("vV")
        self.save()
        self._log("skip", "player skipped %s" % self.store["skip"])
        return self.snapshot()

    # ---- check
    def check(self):
        """Look for a newer release on a background thread. Returns the status (state 'checking', or whatever is already going on)."""
        with self.lock:
            if self.status["state"] in BUSY:
                return dict(self.status)
        self._set(state="checking", message="Checking...", error=None, progress=0)
        self.thread = threading.Thread(target=self._check, daemon=True, name="updater-check")
        self.thread.start()
        return self.snapshot()

    def _check(self):
        try:
            try:
                self.manager = self.factory()
            except NotInstalled as e:
                return self._check_notice(str(e))
            cur = self.manager.get_current_version() or self.current
            info = self.manager.check_for_updates()
            if info is None:
                self._log("check", "up to date (%s)" % cur)
                return self._set(state="current", current=cur, latest=cur, message="You have the latest version.")
            self.info = info
            latest = info.TargetFullRelease.Version
            self._log("check", "update available: %s (this is %s)" % (latest, cur))
            self._set(state="available", current=cur, latest=latest, message="Version %s is available." % latest)
        except Exception as e:                               # never leave the page waiting on a thread that died
            self._fail("check_failed", e)

    def _check_notice(self, why):
        self.manager = self.info = None
        try:
            rel = self.notice()
        except Exception as e:
            return self._fail("check_failed", e)
        if is_newer(rel["version"], self.current):
            self._log("check", "not an installed copy (%s); newer version %s exists" % (why, rel["version"]))
            return self._set(state="notice", latest=rel["version"], url=rel["url"], current=self.current,
                             message="Version %s is available. This copy was not installed with the installer, so it cannot update itself." % rel["version"])
        self._log("check", "not an installed copy (%s); up to date" % why)
        return self._set(state="not_installed", latest=rel["version"], current=self.current,
                         message="This copy was not installed with the installer, so it cannot update itself. It is up to date.")

    # ---- install (the player's click)
    def install(self):
        """Download, check and apply the update found by `check()`. Refused unless one is waiting, and when running as administrator. Returns the status."""
        if self.admin():
            return dict(self.snapshot(), refused=elevated.why_off("it does not install updates"))
        with self.lock:
            if self.status["state"] != "available" or self.info is None or self.manager is None:
                return dict(self.status, refused="No update is waiting. Check for updates first.")
        self._set(state="downloading", message="Downloading...", error=None, progress=0)
        self.thread = threading.Thread(target=self._install, daemon=True, name="updater-install")
        self.thread.start()
        return self.snapshot()

    def _install(self):
        info, mgr = self.info, self.manager
        target = info.TargetFullRelease.Version
        try:
            self._log("download", "start %s" % target)
            try:
                mgr.download_updates(info, lambda p: self._set(progress=int(p) if isinstance(p, (int, float)) else 0))
            except Exception as e:
                self._clean_partials()
                code = "verify_failed" if "checksum" in str(e).lower() or "hash" in str(e).lower() else "download_failed"
                return self._fail(code, e)
            self._log("download", "done and verified %s" % target)
            self._set(state="applying", message="Installing %s and restarting..." % target, progress=100)
            try:
                self._log("apply", "handing over to Update.exe, then closing")
                mgr.wait_exit_then_apply_updates(info, True, True, self.restart_args)          # silent, restart: Velopack waits for this process to end
            except Exception as e:
                return self._fail("apply_failed", e)
            if self.quit_app:
                self.quit_app()
        except Exception as e:
            self._fail("apply_failed", e)

    def _clean_partials(self):
        """A failed or refused download leaves *.partial files in the packages folder: remove them."""
        d = self.packages_dir
        try:
            if not d or not os.path.isdir(d):
                return
            for n in os.listdir(d):
                if n.endswith(".partial"):
                    try:
                        os.remove(os.path.join(d, n))
                    except OSError:
                        pass
        except OSError:
            pass                                             # a read-only or locked folder: the real error is the download's, not this clean-up

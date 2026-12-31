r"""Fetches the community text file StarStrings (by MrKraken, https://github.com/MrKraken/StarStrings) as the base of our text pack (rule 13a).

mobiCockpit ships none of it: the player's own PC downloads it from its author's GitHub release, when the player presses Apply or Preview, or when a pack
that is kept current looks for a newer one. This module only downloads, checks and keeps one copy per channel in the app's settings folder;
`textpack.py` layers our extras on it and `textapply.py` writes the result. Network: HTTPS to GitHub for this one repository, nothing about the player.
Only `global.ini` is read out of the zip, into memory: no path in the zip is ever used to write a file. The opener is injectable for the tests.
"""
import hashlib
import io
import json
import logging
import pathlib
import urllib.parse
import urllib.request
import zipfile

from . import errors, store

log = logging.getLogger(__name__)

REPO = "MrKraken/StarStrings"
CHANNELS = {"LIVE": ("latest", "StarStrings-LIVE.zip"), "PTU": ("latest-ptu", "StarStrings-PTU.zip")}
API_HOST = "api.github.com"
DOWNLOAD_HOSTS = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
USER_AGENT = "mobiCockpit-starstrings"                       # generic: nothing about the player or the PC
MAX_JSON = 512 * 1024
MAX_ZIP = 32 * 1024 * 1024
MAX_TEXT = 64 * 1024 * 1024
MEMBER = "data/localization/english/global.ini"


class StarStringsError(errors.OwnWords):
    pass


def _allowed(url, hosts):
    u = urllib.parse.urlparse(url)
    if u.scheme != "https" or u.hostname not in hosts:
        raise StarStringsError("refused to contact %s" % (u.hostname or "an unknown host"))


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _allowed(newurl, DOWNLOAD_HOSTS + (API_HOST,))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url, timeout):
    _allowed(url, DOWNLOAD_HOSTS + (API_HOST,))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.build_opener(_Redirects).open(req, timeout=timeout)


def _read(response, limit):
    data = response.read(limit + 1)
    if len(data) > limit:
        raise StarStringsError("the StarStrings download is larger than expected")
    return data


def text_of(zipped):
    """The bytes of the one `global.ini` in the release zip."""
    try:
        with zipfile.ZipFile(io.BytesIO(zipped)) as z:
            found = [e for e in z.infolist() if e.filename.lower() == MEMBER]
            if len(found) != 1 or found[0].file_size > MAX_TEXT:
                raise StarStringsError("the StarStrings download does not hold the expected text file")
            with z.open(found[0]) as f:
                return _read(f, MAX_TEXT)
    except zipfile.BadZipFile:
        raise StarStringsError("the StarStrings download is damaged") from None


class StarStrings:
    def __init__(self, folder, opener=_open):
        self.folder, self.opener = pathlib.Path(folder), opener

    def newest(self, channel):
        """{version, url, digest} of the channel's release file. Metadata only; nothing is downloaded."""
        tag, name = CHANNELS[channel]
        with self.opener("https://%s/repos/%s/releases/tags/%s" % (API_HOST, REPO, tag), 15) as r:
            rel = json.loads(_read(r, MAX_JSON))
        assets = rel.get("assets") if isinstance(rel, dict) else None
        asset = next((a for a in assets or () if isinstance(a, dict) and a.get("name") == name), None)
        if not asset or not asset.get("updated_at"):
            raise StarStringsError("StarStrings has no file for %s right now" % channel)
        url, digest = str(asset.get("browser_download_url")), str(asset.get("digest") or "")
        _allowed(url, DOWNLOAD_HOSTS)
        return {"version": str(asset["updated_at"])[:40], "url": url, "digest": digest[7:].lower() if digest.startswith("sha256:") else None}

    def _paths(self, channel):
        return self.folder / ("starstrings-%s.ini" % channel), self.folder / ("starstrings-%s.json" % channel)

    def cached(self, channel):
        """(bytes, version) of the kept copy, or None when there is none or it is not the file we saved."""
        text, meta = self._paths(channel)
        try:
            m, data = json.loads(meta.read_text(encoding="utf-8")), text.read_bytes()
            return (data, m["version"]) if m["sha256"] == hashlib.sha256(data).hexdigest() else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def get(self, channel):
        """(bytes or None, version or None, message): the newest text; the kept copy when GitHub cannot be reached; else nothing. Never raises."""
        kept = self.cached(channel)
        try:
            new = self.newest(channel)
            if kept and kept[1] == new["version"]:
                return kept + ("",)
            with self.opener(new["url"], 60) as r:
                zipped = _read(r, MAX_ZIP)
            if new["digest"] and hashlib.sha256(zipped).hexdigest() != new["digest"]:
                raise StarStringsError("the StarStrings download does not match the hash GitHub published")
            data = text_of(zipped)
        except Exception:                                    # offline, rate limited, a changed release: the pack is still built
            log.exception("StarStrings could not be fetched")
            if kept:
                return kept + ("StarStrings could not be checked for a newer version, so the copy from last time was used.",)
            return None, None, "StarStrings could not be downloaded, so only mobiCockpit's own changes are in."
        try:
            text, meta = self._paths(channel)
            self.folder.mkdir(parents=True, exist_ok=True)
            store.write_file(text, data)
            store.write_file(meta, json.dumps({"version": new["version"], "sha256": hashlib.sha256(data).hexdigest()}).encode("utf-8"))
        except OSError:                                       # it is only downloaded again next time
            log.exception("the StarStrings copy could not be kept")
        return data, new["version"], ""

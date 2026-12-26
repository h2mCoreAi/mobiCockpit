"""Pairing tablets (owner, 2026-12-26, audit 1-03). With tablet access on, a device on the network sees nothing until it was paired once.

The PC shows a code (Settings, setup guide), also inside the QR code. A device that sends the right code gets a long random key in a cookie; we keep only
its SHA-256 in paired.json. The code works once, for CODE_SECONDS, and only a few wrong tries are allowed, so eight digits are enough.
The PC itself (loopback) needs no pairing. Traffic is not encrypted, so somebody who can listen on the network could still copy the key: a network you trust.
"""
import datetime
import hashlib
import hmac
import logging
import re
import secrets
import threading
import time

from . import errors, store

log = logging.getLogger(__name__)

CODE_DIGITS = 8
CODE_SECONDS = 600
TRIES_EACH, TRIES_ALL, WAIT_SECONDS = 5, 20, 60     # wrong codes: from one device before it has to wait, from everybody before the code is thrown away
MAX_DEVICES = 32                                    # the one not used for longest makes room
COOKIE_SECONDS = 400 * 24 * 3600                    # the longest a browser keeps one; every visit starts it again
_ID, _KEY, _DAY = re.compile(r"[0-9a-f]{12}"), re.compile(r"[0-9a-f]{64}"), re.compile(r"\d{4}-\d\d-\d\d")
NAMES = (("ipad", "iPad"), ("iphone", "iPhone"), ("android", "Android device"), ("windows", "Windows PC"), ("macintosh", "iPad or Mac"), ("linux", "Linux PC"))


def device_name(agent):
    """A name for the list, from a fixed set: what a device says about itself is never shown or stored."""
    agent = (agent or "").lower()
    return next((name for word, name in NAMES if word in agent), "Other device")


def _digest(token):
    return hashlib.sha256(token.encode("utf-8", "replace")).hexdigest()


def _clean(data):
    """The devices in paired.json; raises for a file we did not write."""
    out = []
    for d in data["devices"]:
        if not (_ID.fullmatch(d["id"]) and _KEY.fullmatch(d["key"]) and _DAY.fullmatch(d["added"]) and _DAY.fullmatch(d["seen"])):
            raise ValueError("not a device")
        out.append({"id": d["id"], "key": d["key"], "name": d["name"] if d["name"] in [n for _, n in NAMES] else "Other device", "added": d["added"], "seen": d["seen"]})
    return out[:MAX_DEVICES]


class Pairing:
    """path: paired.json, or None to remember nothing after the app closes."""

    def __init__(self, path=None, clock=time.monotonic, today=lambda: datetime.date.today().isoformat()):
        self.clock, self.today, self.lock = clock, today, threading.Lock()
        self.file = store.JsonFile(path, _clean) if path is not None else None
        self.devices = (self.file.load(store.READ_TRIES) if self.file else None) or []
        self.code, self.until, self.wrong, self.all_wrong = None, 0.0, {}, 0

    # ---- all of these hold the lock
    def _fresh(self):
        """Read the file again after another program held it at the start."""
        if self.file and self.file.due():
            self.devices = self.file.load() or []

    def _save(self, devices):
        if self.file:
            self.file.save({"devices": devices})

    def _live(self):
        if self.code and self.clock() >= self.until:
            self.code = None
        return self.code

    # ---- the PC
    def show(self):
        """The code to show on the PC (a new one when there is none) and how many seconds it still works."""
        with self.lock:
            if not self._live():
                self.code = "".join(secrets.choice("0123456789") for _ in range(CODE_DIGITS))
                self.until, self.wrong, self.all_wrong = self.clock() + CODE_SECONDS, {}, 0
            return self.code, int(self.until - self.clock())

    def listed(self):
        with self.lock:
            self._fresh()
            return [{k: d[k] for k in ("id", "name", "added", "seen")} for d in self.devices]

    def forget(self, ident):
        """Forget one device, or all of them with "all". It counts at once, also when the file cannot be written; that error is still raised."""
        with self.lock:
            self._fresh()
            if self.file and self.file.blocked:
                raise store.Unreadable()
            self.devices = [d for d in self.devices if ident != "all" and d["id"] != ident]
            self._save(self.devices)

    # ---- the devices
    def pair(self, code, who, agent=""):
        """The key for a device that sent the right code. who: its address. Raises errors.Refused, with words for the person holding it."""
        code = re.sub(r"[\s-]", "", code)
        with self.lock:
            self._fresh()
            now = self.clock()
            tries, wait = self.wrong.get(who, (0, 0.0))
            if now < wait:
                raise errors.Refused("Too many wrong codes. Wait a minute, then try again.")
            if not self._live():
                raise errors.Refused("There is no code right now. Open Settings in mobiCockpit on the PC: it shows a new one.")
            if not hmac.compare_digest(code.encode("utf-8", "replace"), self.code.encode()):
                tries, self.all_wrong = tries + 1, self.all_wrong + 1
                self.wrong[who] = (0, now + WAIT_SECONDS) if tries >= TRIES_EACH else (tries, 0.0)
                if self.all_wrong >= TRIES_ALL:
                    self.code = None
                raise errors.Refused("That is not the code on the PC. Check it and try again.")
            token, day = secrets.token_urlsafe(32), self.today()
            new = {"id": secrets.token_hex(6), "key": _digest(token), "name": device_name(agent), "added": day, "seen": day}
            keep = sorted(self.devices, key=lambda d: d["seen"], reverse=True)[:MAX_DEVICES - 1]
            devices = [d for d in self.devices if d in keep] + [new]
            self._save(devices)
            self.devices, self.code = devices, None                      # it works once
            return token

    def knows(self, token):
        """True for the key of a paired device."""
        if not token:
            return False
        key = _digest(token)
        with self.lock:
            self._fresh()
            return any(hmac.compare_digest(d["key"], key) for d in self.devices)

    def seen(self, token):
        """A paired device opened the page: note the day (one write a day at most)."""
        key, day = _digest(token), self.today()
        with self.lock:
            for d in self.devices:
                if d["key"] == key and d["seen"] != day:
                    d["seen"] = day
                    try:
                        self._save(self.devices)
                    except OSError:
                        log.exception("the list of paired devices could not be saved")

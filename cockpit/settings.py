"""User settings (pins, labels, sound) kept in one JSON file, served at /api/settings.

Replaces browser localStorage so they follow the user into the native window. Only a fixed set of
keys is accepted, each with its own kind of value (`KINDS`): anything else is refused when it is sent and ignored when it is read. `WindowSettings` does the same job for window.json (windows, pop-outs, HUD). Both read and write through `store.JsonFile`:
an unreadable file is never written over, a damaged one is kept.
"""
import copy
import json
import logging
import math
import os
import pathlib
import re
import threading

from . import store
from .errors import Refused

log = logging.getLogger(__name__)

ALLOWED = re.compile(r"^(pins|labels|sound|ui|_imported|game_dir|lan|actions_on|actions_lan|keys_on|keys_lan|deck_on|options_edit|altitude|altitude_spot|altitude_size|alerts|breakers|hud_groups|overlay_spots|setup)$")
# what the web page may write; game_dir, lan and the actions and key press switches are only set by the app itself (setup form, tray menu)
BROWSER = re.compile(r"^(pins|labels|sound|deck_on|ui|_imported|altitude|alerts|breakers|hud_groups|setup)$")
MAX_BYTES = 1024 * 1024
MAX_PINS, MAX_LABELS = 1000, 5000          # far above what the page makes; a list without end would stop it from loading


def _flag(v):
    return isinstance(v, bool)


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _text(v):
    return isinstance(v, str)


def _all_finite(v):
    """No NaN or infinity anywhere inside: Python writes them, but no browser can read such an answer."""
    try:
        json.dumps(v, allow_nan=False)
        return True
    except (ValueError, TypeError, RecursionError):
        return False


def _dict(v):
    return isinstance(v, dict) and _all_finite(v)


def _group(v):
    """A hotkey group of the HUD Manager: {"name": short text, "ids": [HUD ids]}."""
    ids = v.get("ids", []) if isinstance(v, dict) else None
    return isinstance(ids, list) and _all_finite(v) and len(ids) <= 100 and all(map(_text, ids)) and _text(v.get("name", "")) and len(v.get("name", "")) <= 24


# what each setting has to be: (the whole value, the most entries it may have, one entry of it)
KINDS = {"pins": (lambda v: isinstance(v, list), MAX_PINS, _text), "labels": (lambda v: isinstance(v, dict), MAX_LABELS, _text),
         "alerts": (lambda v: isinstance(v, dict), None, _dict), "overlay_spots": (lambda v: isinstance(v, dict), None, _dict),
         "breakers": (lambda v: isinstance(v, dict), 20, _flag), "hud_groups": (lambda v: isinstance(v, dict), 3, _group),
         "altitude": (_dict, None, None), "altitude_spot": (_dict, None, None), "altitude_size": (_num, None, None), "ui": (_num, None, None),
         "setup": (lambda v: _flag(v) or _num(v), None, None), "game_dir": (lambda v: isinstance(v, str), None, None),
         **{k: (_flag, None, None) for k in ("sound", "_imported", "lan", "actions_on", "actions_lan", "keys_on", "keys_lan", "deck_on", "options_edit")}}


def usable(key, value):
    """True when `value` is what the setting `key` has to be."""
    whole, most, one = KINDS[key]
    if not whole(value) or (most is not None and len(value) > most):
        return False
    return one is None or all(map(one, value.values() if isinstance(value, dict) else value))


def readable(saved):
    """What can be used of a saved file. A list or table with an odd entry (edited by hand) loses that entry only, anything else of the wrong kind is
    left out, so that its default counts."""
    out = {}
    for k, v in saved.items():
        if k not in KINDS:
            continue
        whole, most, one = KINDS[k]
        if one is not None and whole(v):
            v = {a: b for a, b in list(v.items())[:most] if one(b)} if isinstance(v, dict) else [x for x in v if one(x)][:most]
        if usable(k, v):
            out[k] = v
        else:
            log.warning("a saved setting of the wrong kind is ignored")
    return out


def split_hit(saved):
    """A file from before the missile and hit alert became two (0.7.16 and older; ours carry "hit_split"): the hit alert starts with what
    was set for both (on, when nothing was: only new players start with it off), and is in the same hotkey groups. `saved` is not changed."""
    if saved.get("hit_split"):
        return saved
    out, al, groups = dict(saved), saved.get("alerts"), saved.get("hud_groups")
    al = al if isinstance(al, dict) else {}
    if "hit" not in al:
        both = al.get("threat")
        out["alerts"] = dict(al, hit=dict({"on": True}, **copy.deepcopy(both if isinstance(both, dict) else {})))
    if isinstance(groups, dict):
        out["hud_groups"] = {k: dict(g, ids=g["ids"] + ["hit"]) if isinstance(g, dict) and isinstance(g.get("ids"), list)
                             and "threat" in g["ids"] and "hit" not in g["ids"] else g for k, g in groups.items()}
    return out


def default_dir():
    return pathlib.Path(os.environ.get("APPDATA", pathlib.Path.home())) / "mobiCockpit"


def _object(d):
    if not isinstance(d, dict):
        raise ValueError("not an object")
    return d


class Settings:
    def __init__(self, folder=None):
        self.path = pathlib.Path(folder or default_dir()) / "settings.json"
        self.lock = threading.Lock()
        self.file = store.JsonFile(self.path, _object, indent=1)
        self.data = {}                          # replaced as a whole, never changed in place: get() needs no lock and never waits for the disk
        self.file.on_open = self._take          # the data is in place before anybody sees the file as readable
        self._take(self.file.load(store.READ_TRIES))

    def _take(self, got):
        if got is not None:
            self.data = readable(split_hit(got))

    def ready(self):
        """False while the saved file cannot be read: what get() returns is then not what the player saved. Tries again first."""
        if self.file.blocked:
            with self.lock:
                if self.file.blocked:
                    self.file.load()
        return not self.file.blocked

    def get(self):
        if self.file.due():
            self.ready()
        return dict(self.data)

    def update(self, changes, trusted=False):
        """changes: {key: value}; value None deletes the key. Returns the number of keys applied."""
        if not isinstance(changes, dict):
            raise Refused("body must be a JSON object")
        bad = [k for k in changes if not (ALLOWED if trusted else BROWSER).match(str(k))]
        if bad:
            raise Refused("key not allowed")
        for k, v in changes.items():
            if v is not None and not usable(k, v):
                raise Refused("wrong kind of value for %s" % k)
        with self.lock:
            if self.file.blocked:               # these changes were made without the saved settings in view: refuse them, even if the file can be read by now
                self.file.load()
                raise store.Unreadable()
            new = dict(self.data)
            for k, v in changes.items():
                if v is None:
                    new.pop(k, None)
                else:
                    new[k] = v
            blob = json.dumps(new, indent=1)
            if len(blob) > MAX_BYTES:
                raise Refused("settings too large")
            self.file.save(dict(new, hit_split=True))      # in the file only (see split_hit)
            self.data = new
        return len(changes)


def _merge(saved, before, now):
    """What changed from `before` to `now`, put into `saved`; dictionaries key by key."""
    out = dict(saved)
    for k in set(before) | set(now):
        if k not in now:
            out.pop(k, None)
        elif k not in before or now[k] != before[k]:
            both = isinstance(now[k], dict) and isinstance(before.get(k), dict) and isinstance(saved.get(k), dict)
            out[k] = _merge(saved[k], before[k], now[k]) if both else now[k]
    return out


class _Part(dict):
    """One part of the window settings that another module keeps and changes itself (the text pack, the updater): each change takes the same lock."""

    def __init__(self, data, lock):
        super().__init__(data)
        self._lock = lock

    def __setitem__(self, key, value):
        with self._lock:
            super().__setitem__(key, value)


class WindowSettings:
    """window.json: the windows, pop-outs and HUD settings. `data` may be read anywhere; every change, copy and write happens under one lock.

    clean: makes safe settings from what the file held ({} when there is none). parts: keys whose dictionary other modules hold on to.
    seed(before, now): adds to `before` the defaults an entry made since the start began with (see `_recover`).
    Changes come in bursts (a window being dragged): the newest values are written once things settle, `delay` seconds after the last one."""

    def __init__(self, path, clean, parts=(), delay=0.5, seed=None):
        self.path, self.clean, self.delay, self.seed = pathlib.Path(path), clean, delay, seed
        self.lock = threading.RLock()
        self.file = store.JsonFile(self.path, _object, indent=1)
        self.dirty, self.timer = False, None
        self.data = clean(self.file.load(store.READ_TRIES) or {})
        for k in parts:
            self.data[k] = _Part(self.data[k], self.lock)
        self._start = self._copy() if self.file.blocked else None        # the defaults we run on until the file can be read
        if self.file.blocked:
            self._later(store.RETRY_SECS)

    def _copy(self):
        return json.loads(json.dumps(self.data))

    def change(self, fn=None, **kw):
        """Apply fn(data) and/or set keys, then save soon. fn sees the current values, so changing one from another loses nothing."""
        with self.lock:
            if fn is not None:
                fn(self.data)
            self.data.update(kw)
            self.dirty = True
            self._later(self.delay)

    def _later(self, secs):
        if self.timer is not None:
            self.timer.cancel()
        self.timer = threading.Timer(secs, self.save)
        self.timer.daemon = True
        self.timer.start()

    def save(self):
        """Write what changed. A file that cannot be read or written is tried again later. Returns True when nothing is left to write."""
        with self.lock:
            if self.timer is not None:
                self.timer.cancel()
                self.timer = None
            try:
                if self.file.blocked:
                    self._recover()
                if self.dirty:
                    self.file.save(self.data)
                    self.dirty = False
            except store.Unreadable:                     # logged where it was read
                self._later(store.RETRY_SECS)
            except OSError:
                log.exception("the window and HUD settings could not be saved")
                self._later(store.RETRY_SECS * 5)
            return not self.dirty

    def _recover(self):
        """The file could not be read at the start: try again, and put what changed since on top of what it holds."""
        got = self.file.load()
        if self.file.blocked:
            raise store.Unreadable()
        try:
            if got is not None:
                now = self._copy()
                if self.seed:
                    self.seed(self._start, now)
                new = self.clean(_merge(got, self._start, now))
                for k in [k for k in self.data if k not in new]:
                    del self.data[k]
                for k, v in new.items():
                    if isinstance(self.data.get(k), _Part):
                        self.data[k].update(v)                # other modules hold this one
                    else:
                        self.data[k] = v
        except BaseException:
            self.file.blocked = True                  # we still run on the defaults: they must not be written over the file
            raise
        self._start = None

    def close(self):
        """The app is closing: write now what is still waiting."""
        self.save()
        with self.lock:
            if self.timer is not None:
                self.timer.cancel()
                self.timer = None

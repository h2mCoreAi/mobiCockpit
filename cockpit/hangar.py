"""Hangar: the ships the player has piloted.

The game has no list of the ships a player owns, so this only knows ships the player actually flew. Source (read-only, already flowing): the
telemetry's ship class (`vehicle.state.class_name`, 3.2.2) together with the crew role (`actor.state.crew_role`, 6.2.2: 1 pilot, 2 gunner, 3 crew).
A ship counts when the role is pilot, so passenger, co-pilot and turret seats never count (owner, 2026-12-16). History from before this ran is rebuilt
once per start from the app's own `telemetry.log` (and `.1`), which records the same two values with a time.

NOT used: `Game.log`'s `ClearDriver ... releasing control token` line. It looks like a pilot-seat line but also fires for NPC and streamed ships
(checked 2026-12-16 against 546 real logs: AI ships such as `MISC_Freelancer_MIS_AI_Super_Crim` showed up with up to 175 releases). Nothing here guesses.

Stored on this PC only, in `hangar.json` next to `settings.json`, per ship class:
  * `first`, `last`, `count`: first and last time piloted, and how many sittings (a time you got into the pilot seat);
  * `secs`, `longest`: seconds spent in the pilot seat, and the longest sitting (the log gives a sitting's length; live play adds it as it goes);
  * `vmax`, `gmax`, `since`: the top speed (m/s) and the peak G the telemetry showed while you piloted it, and when those records began. They are only
    kept live (the log does not hold them), so they say "seen while you piloted since <date>", never a ship's real limit;
  * `fav`, `note`: your own star and a short note (60 characters).
The entity id in the class name is removed. The player can remove a ship; it comes back only when piloted again after the removal. Every piloting
start is remembered by time (a start within 5 s of a known one for the same ship is the same start), so rereading the telemetry log never counts one
twice.
"""
import datetime
import logging
import math
import pathlib
import re
import threading
import time

from . import gamelog, store
from .state import follow

log = logging.getLogger(__name__)

CAP_SHIPS = 300                # ship classes kept
CAP_SEEN = 6000                # piloting starts remembered for the double-count check (newest)
SAME = 5                       # seconds: starts this close for one ship are the same start
RESTART = 600                  # seconds: after an app start, a ship already piloted this recently is the same sitting (the app was restarted)
ROLE_PILOT = 1                 # 6.2.2
SPEED, GLOAD = "3.2.8.3.1", "3.2.8.3.4.1"
GAP = 5.0                      # seconds: a longer gap between two frames is a pause (not piloting time)
SAVE_EVERY = 60.0              # seconds: while piloting, the totals are saved and published this often
NOTE_MAX = 60
RETRY = store.RETRY_SECS        # seconds between two tries to read a hangar.json that cannot be read
VERSION = 3                    # 3: sittings carry their length; older files are rebuilt from the telemetry log
_CLS = re.compile(r"^[A-Za-z0-9_\-]{2,80}$")
_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?:\.\d+)?( [+-]\d{4})? \| (vehicle\.state\.class_name|actor\.state\.crew_role) \| .*? -> (.*)$")


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _clean_ship(rec):
    if not isinstance(rec, dict):
        return None
    if not (_num(rec.get("first")) is not None and _num(rec.get("last")) is not None and _num(rec.get("count")) is not None):
        return None
    out = {"first": rec["first"], "last": rec["last"], "count": max(1, int(rec["count"])),
           "secs": max(0.0, _num(rec.get("secs")) or 0.0), "longest": max(0.0, _num(rec.get("longest")) or 0.0)}
    for k in ("vmax", "gmax", "since"):
        v = _num(rec.get(k))
        if v is not None and v >= 0:
            out[k] = v
    if rec.get("fav") is True:
        out["fav"] = True
    if isinstance(rec.get("note"), str) and rec["note"].strip():
        out["note"] = rec["note"].strip()[:NOTE_MAX]
    return out


def _read_file(data):
    """hangar.json -> (ships, removed, seen). Raises for another shape."""
    ships, removed, seen = {}, {}, []
    if (data.get("version") or 1) >= VERSION:               # an older file has no sitting lengths: start the list again from the telemetry log
        for cls, rec in (data.get("ships") or {}).items():
            r = _clean_ship(rec)
            if r and _CLS.match(cls):
                ships[cls] = r
        seen = [s for s in (data.get("seen") or []) if isinstance(s, str)][-CAP_SEEN:]
    for cls, t in (data.get("removed") or {}).items():
        if _num(t) is not None:
            removed[cls] = t
    return ships, removed, seen


class Hangar:
    """`path=None` keeps it in memory only (tests). Thread safe. `on_change` (optional) is called, with no arguments, after the list changed.
    While the saved file cannot be read the list stays empty and nothing is counted (`ready`); what was flown meanwhile is read back from the telemetry
    log afterwards."""

    def __init__(self, path=None, on_change=None):
        self.path = pathlib.Path(path) if path else None
        self.file = store.JsonFile(path, _read_file) if path else None
        self.on_change = on_change
        self.lock = threading.Lock()
        self.ships = {}                # class name -> record (see the module text)
        self.removed = {}              # class name -> time of the removal
        self.seen = []                 # "time|class" of every piloting start counted (newest last)
        self._seen_set = set()
        self.error = None
        self.cur = None                # the ship being piloted right now (not saved)
        self.last_cls, self.last_t = None, None        # the last ship piloted and when the sitting ended (not saved)
        self._frames = 0
        self._tick = None              # time of the last frame while piloting
        self._sit = 0.0                # seconds of the sitting in progress
        self._saved = 0.0              # when the totals were last saved while piloting
        self._dirty = False            # time or records not saved yet
        if self.file:
            self._load(store.READ_TRIES)

    def _load(self, tries=1):
        self.ships, self.removed, self.seen = self.file.load(tries) or ({}, {}, [])
        self._seen_set = set(self.seen)
        self.error = store.Unreadable.__name__ if self.file.blocked else None

    def ready(self):
        """False while the saved file cannot be read. Tries again first."""
        with self.lock:
            if self.file and self.file.blocked:
                self._load()
            return not (self.file and self.file.blocked)

    def _save(self):
        if not self.file:
            return
        try:
            self.file.save({"version": VERSION, "ships": self.ships, "removed": self.removed, "seen": self.seen})
            self.error, self._dirty = None, False
        except OSError as e:
            if not isinstance(e, store.Unreadable):                # that one is logged where it was read
                log.exception("the hangar could not be saved")
            self.error = type(e).__name__

    def flush(self):
        """The app is closing: save the time and records since the last save (at most a minute's worth)."""
        with self.lock:
            if self._dirty:
                self._save()

    def _add(self, t, cls):
        """Count one piloting start. Returns True when anything changed. The caller holds the lock."""
        if not isinstance(cls, str) or not _CLS.match(cls) or _num(t) is None:
            return False
        if any(("%d|%s" % (int(t) + d, cls)) in self._seen_set for d in range(-SAME, SAME + 1)):
            return False
        key = "%d|%s" % (int(t), cls)
        self.seen.append(key)
        self._seen_set.add(key)
        if len(self.seen) > CAP_SEEN:
            self._seen_set.discard(self.seen.pop(0))
        gone = self.removed.get(cls)
        if gone is not None:
            if t <= gone:                          # piloted before the player removed it: it stays removed
                return True                        # (the seen list changed, so save)
            del self.removed[cls]
        rec = self.ships.get(cls)
        if rec is None:
            if len(self.ships) >= CAP_SHIPS:
                victims = [c for c in self.ships if not self.ships[c].get("fav")] or list(self.ships)
                del self.ships[min(victims, key=lambda c: self.ships[c]["last"])]
            self.ships[cls] = {"first": t, "last": t, "count": 1, "secs": 0.0, "longest": 0.0}
        else:
            rec["first"], rec["last"], rec["count"] = min(rec["first"], t), max(rec["last"], t), rec["count"] + 1
        return True

    def _end(self, cls, t):
        """The player stopped piloting `cls` at `t`: the 'last piloted' time is the end of the sitting. The caller holds the lock."""
        rec = self.ships.get(cls)
        if rec and t > rec["last"]:
            rec["last"] = t
            return True
        return False

    def feed(self, t, cls):
        """One piloting start. Returns True when something was added."""
        with self.lock:
            changed = self._add(t, cls)
            if changed:
                self._save()
        if changed:
            self._notify()
        return changed

    def _tickrec(self, rec, now, fields):
        """While piloting: add the time since the last frame to the totals and keep the records. The caller holds the lock. Returns True when changed."""
        changed = False
        if self._tick is not None and 0 < now - self._tick <= GAP:
            dt = now - self._tick
            rec["secs"] += dt
            self._sit += dt
            if self._sit > rec["longest"]:
                rec["longest"] = self._sit
            changed = True
        self._tick = now
        v, g = _num(fields.get(SPEED)), _num(fields.get(GLOAD))
        for key, val in (("vmax", v), ("gmax", abs(g) if g is not None else None)):
            if val is not None and val >= 0 and val > rec.get(key, -1):
                if "since" not in rec:
                    rec["since"] = now
                rec[key] = round(val, 1)
                changed = True
        return changed

    def frame(self, fields, now=None):
        """The live telemetry (a frame's `fields`): count a sitting when the player is in the pilot seat of a ship, and add the time and records
        while they are. Returns True when the list changed (a start or an end, or the totals when a minute has passed)."""
        now = time.time() if now is None else now
        f = fields or {}
        cls = f.get("3.2.2")
        cls = (gamelog.ship_class(cls) if isinstance(cls, str) else None) or gamelog.seat_vehicle(f)       # a ground vehicle has no 3.2.2: its seat name gives the class
        role = f.get("6.2.2")
        piloting = cls if (cls and role == ROLE_PILOT and not isinstance(role, bool)) else None
        structural, dirty = False, False
        with self.lock:
            self._frames += 1
            if piloting != self.cur:
                structural = True                      # a start or an end: publish (the card shows "piloting now")
                if self.cur:
                    rec = self.ships.get(self.cur)
                    if rec is not None:
                        dirty = self._tickrec(rec, now, {}) or dirty
                        self._end(self.cur, now)
                    self.last_cls, self.last_t = self.cur, now
                self._tick, self._sit = None, 0.0
                if piloting:
                    rec = self.ships.get(piloting)
                    restarted = self._frames == 1 and rec is not None and now - rec["last"] < RESTART        # the app was restarted mid-sitting
                    if not restarted:
                        self._add(now, piloting)
                self.cur = piloting
            if piloting:
                rec = self.ships.get(piloting)
                if rec is not None:
                    dirty = self._tickrec(rec, now, f) or dirty
            self._dirty = self._dirty or dirty
            if structural or (dirty and now - self._saved >= SAVE_EVERY):
                self._saved = now
                self._save()
                structural = True                  # publish too
        if structural:
            self._notify()
        return structural

    def last_pilot(self):
        """(ship class, time) of the ship being piloted right now (the time is now), else of the last one piloted since the app started; (None, None)
        when none. The Server card uses it as the connection's last ship."""
        with self.lock:
            return (self.cur, time.time()) if self.cur else (self.last_cls, self.last_t)

    def remove(self, cls):
        """The player removes a ship from the list. Returns True when it was there."""
        with self.lock:
            if cls not in self.ships:
                return False
            del self.ships[cls]
            self.removed[cls] = time.time()
            self._save()
        self._notify()
        return True

    def star(self, cls, on):
        """Pin a ship to the top of the list, or unpin it."""
        with self.lock:
            rec = self.ships.get(cls)
            if rec is None or bool(rec.get("fav")) == bool(on):
                return False
            if on:
                rec["fav"] = True
            else:
                rec.pop("fav", None)
            self._save()
        self._notify()
        return True

    def note(self, cls, text):
        """Set the player's own short note for a ship (empty clears it). Control characters are dropped, 60 characters kept."""
        text = re.sub(r"[\x00-\x1f\x7f]", " ", text).strip()[:NOTE_MAX] if isinstance(text, str) else ""
        with self.lock:
            rec = self.ships.get(cls)
            if rec is None or rec.get("note", "") == text:
                return False
            if text:
                rec["note"] = text
            else:
                rec.pop("note", None)
            self._save()
        self._notify()
        return True

    def _notify(self):
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                log.exception("the hangar could not be shown")

    def view(self):
        with self.lock:
            ships = [{"cls": c, **r} for c, r in self.ships.items()]
            err, cur = self.error, self.cur
        ships.sort(key=lambda s: (not s.get("fav"), -s["last"]))          # starred first, then newest
        total = sum(s["secs"] for s in ships)
        return {"ships": ships, "count": len(ships), "total_secs": total, "now": cur, "error": err}

    def act(self, want):
        """POST /api/hangar (loopback only): `{"remove": cls}`, `{"fav": cls, "on": bool}` or `{"note": cls, "text": str}`. Returns the view."""
        if isinstance(want, dict):
            if isinstance(want.get("remove"), str):
                self.remove(want["remove"])
            elif isinstance(want.get("fav"), str):
                self.star(want["fav"], want.get("on") is True)
            elif isinstance(want.get("note"), str):
                self.note(want["note"], want.get("text"))
        return self.view()

    def rebuild(self, paths):
        """Read the app's own telemetry log(s), oldest first (read-only): every time the ship class and the pilot role were both set is a start, and
        the line that ended it gives the sitting's length. Returns the number of starts added. Safe to repeat (the double-count check)."""
        added = 0
        for p in paths:
            try:
                sits = _read(p)
            except OSError:
                continue
            with self.lock:
                for start, end, cls in sits:
                    if not self._add(start, cls):
                        continue                           # already known (an earlier read or the live path): its length is already counted
                    added += 1
                    rec = self.ships.get(cls)
                    if rec is not None and end is not None and 0 < end - start < 86400:
                        rec["secs"] += end - start
                        rec["longest"] = max(rec["longest"], end - start)
                        self._end(cls, end)
                self._save()
        if added:
            self._notify()
        return added


def _read(path):
    """[(start, end or None, class)] from one telemetry log: a sitting starts when the pilot role and a ship class are both set and ends when one is
    lost (None when the log has no end for it: the log stopped or the game went offline)."""
    out, cls, role, cur, open_ = [], None, None, None, None
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if "# offline" in line[:60]:
                cls, role, t = None, None, None
            else:
                m = _LINE.match(line.rstrip("\r\n"))
                if not m:
                    continue
                try:
                    if m.group(2):
                        t = datetime.datetime.strptime(m.group(1) + m.group(2), "%Y-%m-%d %H:%M:%S %z").timestamp()
                    else:                                  # up to 0.7.6: the PC's local time without its offset
                        t = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp()
                except ValueError:
                    continue
                val = m.group(4).strip()
                if m.group(3) == "vehicle.state.class_name":
                    cls = gamelog.ship_class(val) if val and val != "(none)" else None
                else:
                    role = val
            now_piloting = cls if (cls and role == "pilot") else None
            if now_piloting != cur:
                if open_ is not None:
                    out.append((open_[0], t, open_[1]))
                    open_ = None
                if now_piloting and t is not None:
                    open_ = (t, now_piloting)
                cur = now_piloting
    if open_ is not None:
        out.append((open_[0], None, open_[1]))
    return out


def run(state, store, stop: threading.Event, telemetry_log=None):
    """Thread body: rebuild the history from the app's own telemetry log once, then follow the live state until the app closes."""
    while not store.ready():                               # another program holds hangar.json: counting without it would lose what it holds
        if stop.wait(RETRY):
            return
    if telemetry_log:
        p = pathlib.Path(telemetry_log)
        try:
            store.rebuild([q for q in (p.with_name(p.name + ".1"), p) if q.exists()])
        except Exception:                              # the history is extra: following the live state matters more
            log.exception("the hangar history could not be rebuilt")
    store._notify()

    def feed(snap):
        if snap.get("connected"):
            store.frame(snap.get("fields"), time.time())
    follow(state, stop, feed, "hangar")
    store.flush()

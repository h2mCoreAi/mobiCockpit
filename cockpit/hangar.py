"""Hangar: the ships the player has piloted.

The game has no list of the ships a player owns, so this only knows ships the player actually flew. Source (read-only, already flowing): the
telemetry's ship class (`vehicle.state.class_name`, 3.2.2) together with the crew role (`actor.state.crew_role`, 6.2.2: 1 pilot, 2 gunner, 3 crew).
A ship counts when the role is pilot, so passenger, co-pilot and turret seats never count (owner, 2026-12-16). History from before this ran is rebuilt
once per start from the app's own `telemetry.log` (and `.1`), which records the same two values with a time.

NOT used: `Game.log`'s `ClearDriver ... releasing control token` line. It looks like a pilot-seat line but also fires for NPC and streamed ships
(checked 2026-12-16 against 546 real logs: AI ships such as `MISC_Freelancer_MIS_AI_Super_Crim` showed up with up to 175 releases). Nothing here guesses.

Stored on this PC only, in `hangar.json` next to `settings.json`: per ship class the first and last time piloted and how many times (a time you got
into the pilot seat). The entity id in the class name is removed. The player can remove a ship; it comes back only when piloted again after the removal.
Every piloting start is remembered by time (a start within 5 s of a known one for the same ship is the same start), so rereading the telemetry log
never counts one twice.
"""
import datetime
import json
import os
import pathlib
import re
import threading
import time

from . import gamelog

CAP_SHIPS = 300                # ship classes kept
CAP_SEEN = 6000                # piloting starts remembered for the double-count check (newest)
SAME = 5                       # seconds: starts this close for one ship are the same start
RESTART = 600                  # seconds: after an app start, a ship already piloted this recently is the same sitting (the app was restarted)
ROLE_PILOT = 1                 # 6.2.2
_CLS = re.compile(r"^[A-Za-z0-9_\-]{2,80}$")
_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:\.\d+)?) \| (vehicle\.state\.class_name|actor\.state\.crew_role) \| .*? -> (.*)$")


def _clean_ship(rec):
    if not isinstance(rec, dict):
        return None
    ok = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)            # noqa: E731
    if not (ok(rec.get("first")) and ok(rec.get("last")) and ok(rec.get("count"))):
        return None
    return {"first": rec["first"], "last": rec["last"], "count": max(1, int(rec["count"]))}


class Hangar:
    """`path=None` keeps it in memory only (tests). Thread safe. `on_change` (optional) is called, with no arguments, after the list changed."""

    def __init__(self, path=None, on_change=None):
        self.path = pathlib.Path(path) if path else None
        self.on_change = on_change
        self.lock = threading.Lock()
        self.ships = {}                # class name -> {"first", "last", "count"}
        self.removed = {}              # class name -> time of the removal
        self.seen = []                 # "time|class" of every piloting start counted (newest last)
        self._seen_set = set()
        self.error = None
        self.cur = None                # the ship being piloted right now (not saved)
        self.last_cls, self.last_t = None, None        # the last ship piloted and when the sitting ended (not saved)
        self._frames = 0
        self._load()

    def _load(self):
        if not self.path or not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not an object")
            for cls, rec in (data.get("ships") or {}).items():
                r = _clean_ship(rec)
                if r and isinstance(cls, str) and _CLS.match(cls):
                    self.ships[cls] = r
            for cls, t in (data.get("removed") or {}).items():
                if isinstance(cls, str) and isinstance(t, (int, float)) and not isinstance(t, bool):
                    self.removed[cls] = t
            self.seen = [s for s in (data.get("seen") or []) if isinstance(s, str)][-CAP_SEEN:]
            self._seen_set = set(self.seen)
        except (OSError, ValueError, AttributeError, TypeError):
            try:
                os.replace(self.path, self.path.with_suffix(".json.bad"))
            except OSError:
                pass
            self.ships, self.removed, self.seen, self._seen_set = {}, {}, [], set()

    def _save(self):
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps({"version": 2, "ships": self.ships, "removed": self.removed, "seen": self.seen}), encoding="utf-8")
            os.replace(tmp, self.path)
            self.error = None
        except OSError as e:
            self.error = type(e).__name__

    def _add(self, t, cls):
        """Count one piloting start. Returns True when anything changed. The caller holds the lock."""
        if not isinstance(cls, str) or not _CLS.match(cls) or not isinstance(t, (int, float)) or isinstance(t, bool):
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
                oldest = min(self.ships, key=lambda c: self.ships[c]["last"])
                del self.ships[oldest]
            self.ships[cls] = {"first": t, "last": t, "count": 1}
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

    def frame(self, fields, now=None):
        """The live telemetry (a frame's `fields`): count a sitting when the player is in the pilot seat of a ship. Returns True when the list changed."""
        now = time.time() if now is None else now
        f = fields or {}
        cls = f.get("3.2.2")
        cls = gamelog.ship_class(cls) if isinstance(cls, str) else None
        role = f.get("6.2.2")
        piloting = cls if (cls and role == ROLE_PILOT and not isinstance(role, bool)) else None
        changed = False
        with self.lock:
            self._frames += 1
            if piloting != self.cur:
                if self.cur:
                    changed = self._end(self.cur, now) or changed
                    self.last_cls, self.last_t = self.cur, now
                if piloting:
                    rec = self.ships.get(piloting)
                    restarted = self._frames == 1 and rec is not None and now - rec["last"] < RESTART        # the app was restarted mid-sitting
                    changed = (False if restarted else self._add(now, piloting)) or changed
                self.cur = piloting
            if changed:
                self._save()
        if changed:
            self._notify()
        return changed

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

    def _notify(self):
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                pass

    def view(self):
        with self.lock:
            ships = [{"cls": c, **r} for c, r in self.ships.items()]
            err = self.error
        ships.sort(key=lambda s: s["last"], reverse=True)
        return {"ships": ships, "count": len(ships), "error": err}

    def act(self, want):
        """POST /api/hangar (loopback only): `{"remove": "AEGS_Gladius"}`. Returns the view."""
        if isinstance(want, dict) and isinstance(want.get("remove"), str):
            self.remove(want["remove"])
        return self.view()

    def rebuild(self, paths):
        """Read the app's own telemetry log(s), oldest first (read-only): every time the ship class and the pilot role were both set is a start.
        Returns the number of starts added. Safe to repeat (the double-count check)."""
        added = 0
        for p in paths:
            try:
                events = _read(p)
            except OSError:
                continue
            with self.lock:
                for kind, t, cls in events:
                    if kind == "start":
                        added += 1 if self._add(t, cls) else 0
                    else:
                        self._end(cls, t)
                self._save()
        if added:
            self._notify()
        return added


def _read(path):
    """[(kind, time, class)] from one telemetry log: 'start' when the pilot role and a ship class are both set, 'end' when one is lost."""
    out, cls, role, cur = [], None, None, None
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if " | # offline" in line[:40] or "# offline" in line[:60]:
                cls, role = None, None
                t = None
            else:
                m = _LINE.match(line.rstrip("\r\n"))
                if not m:
                    continue
                try:
                    t = datetime.datetime.strptime(m.group(1)[:19], "%Y-%m-%d %H:%M:%S").timestamp()       # the log is in the PC's local time
                except ValueError:
                    continue
                val = m.group(3).strip()
                if m.group(2) == "vehicle.state.class_name":
                    cls = gamelog.ship_class(val) if val and val != "(none)" else None
                else:
                    role = val
            now_piloting = cls if (cls and role == "pilot") else None
            if now_piloting != cur:
                if cur and t is not None:
                    out.append(("end", t, cur))
                if now_piloting and t is not None:
                    out.append(("start", t, now_piloting))
                cur = now_piloting
    return out


def run(state, store, stop: threading.Event, telemetry_log=None):
    """Thread body: rebuild the history from the app's own telemetry log once, then follow the live state."""
    if telemetry_log:
        p = pathlib.Path(telemetry_log)
        store.rebuild([q for q in (p.with_name(p.name + ".1"), p) if q.exists()])
    store.on_change and store.on_change()
    seq = -1
    while not stop.is_set():
        snap = state.wait(seq, timeout=2)
        if snap["seq"] == seq:
            continue
        seq = snap["seq"]
        if snap.get("connected"):
            store.frame(snap.get("fields"), time.time())

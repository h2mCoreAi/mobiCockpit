import logging
import re
import threading
import time
from collections import deque

from . import altitude

log = logging.getLogger(__name__)

_EVENT = re.compile(r"5\.1(?:\[\d+\])?\.1$")
_CONTRACT = "6.2.7"                      # actor.state.tracked_contract: revision (.1) and details (.2.x)


class State:
    """Latest decoded frame plus a change counter, shared across threads.

    The events frame (field 5) is transient, so game events are captured here
    as they arrive instead of being left to whichever frame the browser sees.
    """

    def __init__(self):
        self.cond = threading.Condition()
        self.frame = {}
        self.seq = 0
        self.connected = False
        self.status = "starting"
        self.fps = 0.0
        self._times = []
        self.events = deque(maxlen=100)       # {"t": epoch seconds, "type": enum int}
        self._prev_events = ()
        self._ev_t = 0.0
        self.game = {}                        # Game.log tracker output (cockpit/gamelog.py)
        self.setup = {}                       # first-run / schema status (cockpit/schema.py)
        self.throttle = {}                    # throttle axis picture (cockpit/joy.py), empty until the feature runs
        self.deaths = {}                      # death log view (cockpit/deaths.py)
        self.hangar = {}                      # ships piloted (cockpit/hangar.py)
        self._cdetails, self._crev = {}, None  # the tracked contract's details, kept between frames (the game sends them once per revision)
        self.contract = {}                    # what the page shows of it; {} when no contract is tracked
        self._fuel = {}                       # ship class: the last hydrogen level the game sent for it
        self.auth = {"state": "", "source": ""}   # the telemetry passphrase: state '' (fine), 'needed' or 'refused'; source 'user.cfg', 'typed' or ''. Never the passphrase itself

    def set_setup(self, setup):
        with self.cond:
            self.setup = setup
            self.seq += 1
            self.cond.notify_all()

    def set_auth(self, state, source=""):
        with self.cond:
            if self.auth != {"state": state, "source": source}:
                self.auth = {"state": state, "source": source}
                self.seq += 1
                self.cond.notify_all()

    def set_hangar(self, hangar):
        with self.cond:
            self.hangar = hangar
            self.seq += 1
            self.cond.notify_all()

    def set_deaths(self, deaths):
        with self.cond:
            self.deaths = deaths
            self.seq += 1
            self.cond.notify_all()

    def set_throttle(self, throttle):
        with self.cond:
            self.throttle = throttle
            self.seq += 1
            self.cond.notify_all()

    def set_game(self, game):
        with self.cond:
            self.game = game
            self.seq += 1
            self.cond.notify_all()

    def update(self, frame):
        now = time.monotonic()
        cur = tuple(sorted(v for k, v in frame.items() if _EVENT.match(k) and isinstance(v, int) and v))
        with self.cond:
            if cur and cur != self._prev_events:
                for t in cur:                 # readers tell events apart by time, so no two share a timestamp
                    self._ev_t = max(time.time(), self._ev_t + 0.001)
                    self.events.append({"t": self._ev_t, "type": t})
            self._prev_events = cur
            self._track_contract(frame)
            self.frame = altitude.clean_fields(self._fill_fuel(frame))
            self.seq += 1
            self._times = [t for t in self._times if now - t < 3] + [now]
            if len(self._times) > 1:
                self.fps = (len(self._times) - 1) / (now - self._times[0])
            self.cond.notify_all()

    def _fill_fuel(self, f):
        """The stream leaves a zero out, and it also leaves out a level the game never fills in (seen 2026-12-22: a full Cutlass Red with every
        other flight reading and no hydrogen). So a missing level counts as 0 only when this ship's last level was nearly 0; else it stays unknown."""
        ship = f.get("3.2.2")
        if "3.2.8.3.2" in f:
            level = f["3.2.8.3.2"]
            if isinstance(level, (int, float)):   # None is the game's "no value" (cockpit/wire.py): not a level, so the last real one stays
                self._fuel[ship] = level
        elif self._fuel.get(ship, 1.0) <= 0.05 and any(k.startswith("3.2.8.3.") for k in f):
            return dict(f, **{"3.2.8.3.2": 0.0})
        return f

    def _track_contract(self, f):
        """CIG: details are sent in full once for each revision, in the first frame of it or shortly after; keep the last ones until the revision changes.
        A frame with an actor but no tracked_contract means none is tracked now. A frame without an actor (menus, loading) says nothing, so it clears nothing."""
        mine = {k: v for k, v in f.items() if k == _CONTRACT or k.startswith(_CONTRACT + ".")}
        if not mine:
            if any(k.startswith("6.") for k in f):
                self._cdetails, self._crev, self.contract = {}, None, {}
            return
        rev = mine.get(_CONTRACT + ".1", 0)
        if rev != self._crev:
            self._crev, self._cdetails = rev, {}
        det = {k: v for k, v in mine.items() if k.startswith(_CONTRACT + ".2")}
        if det:
            self._cdetails = det
        d = self._cdetails
        g = lambda n, dflt="": d.get("%s.2.%s" % (_CONTRACT, n), dflt)        # noqa: E731
        self.contract = {"revision": rev, "id": g(1), "title": g(2), "giver": g(3), "objective": g("4.1"), "done": g(5, 0), "total": g(6, 0),
                         "ends_ms": g(7, None), "details": bool(d)}

    def set_status(self, connected, status):
        with self.cond:
            self.connected, self.status = connected, status
            if not connected:
                self.fps = 0.0
            self.seq += 1
            self.cond.notify_all()

    def snapshot(self):
        with self.cond:
            return {"seq": self.seq, "connected": self.connected,
                    "status": self.status, "fps": round(self.fps, 1),
                    "fields": dict(self.frame), "events": list(self.events), "game": self.game, "setup": self.setup,
                    "throttle": self.throttle, "deaths": self.deaths, "hangar": self.hangar, "auth": dict(self.auth), "contract": dict(self.contract)}

    def nudge(self):
        """Wake everyone who waits for a change, though nothing changed."""
        with self.cond:
            self.seq += 1
            self.cond.notify_all()

    def wait(self, last_seq, timeout=15):
        with self.cond:
            if self.seq == last_seq:
                self.cond.wait(timeout)
        return self.snapshot()


def follow(state, stop, handle, what, timeout=2, always=False):
    """The loop of every thread that follows the state: `handle(snapshot)` for each new one until `stop` is set. An unexpected error is logged and
    the loop goes on. `what` names the follower in the log. always: also call it when nothing changed for `timeout` seconds (for timers)."""
    seq = -1
    while not stop.is_set():
        try:
            snap = state.wait(seq, timeout=timeout)
            if snap["seq"] == seq and not always:
                continue
            seq = snap["seq"]
            handle(snap)
        except Exception:
            log.exception("the %s thread hit an error and goes on", what)
            stop.wait(1)

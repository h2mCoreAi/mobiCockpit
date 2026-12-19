import re
import threading
import time
from collections import deque

_EVENT = re.compile(r"5\.1(?:\[\d+\])?\.1$")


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
            self.frame = frame
            self.seq += 1
            self._times = [t for t in self._times if now - t < 3] + [now]
            if len(self._times) > 1:
                self.fps = (len(self._times) - 1) / (now - self._times[0])
            self.cond.notify_all()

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
                    "throttle": self.throttle, "deaths": self.deaths, "hangar": self.hangar, "auth": dict(self.auth)}

    def wait(self, last_seq, timeout=15):
        with self.cond:
            if self.seq == last_seq:
                self.cond.wait(timeout)
        return self.snapshot()

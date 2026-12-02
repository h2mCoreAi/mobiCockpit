"""Timestamped, human-readable change log of the telemetry stream.

Runs for as long as the app runs, whether or not a browser is open. One line
per change:  2026-11-29 23:10:05.123 | vehicle.state.power.engines | off -> on
Continuous values (speed, heart rate, ...) are dead-banded so the file stays
readable; a value that settles is still logged once it stops moving.
"""
import pathlib
import re
import threading
import time
from datetime import datetime

MAX_BYTES = 5 * 1024 * 1024
SETTLE = 1.5            # seconds a float must hold still before a small change is logged
MIN_GAP = 0.5           # seconds between big-change lines for one field
_IDX = re.compile(r"\[(\d+)\]")
# absolute dead-bands for noisy fields, matched on the end of the schema name
DEAD = {
    "vitals.heart_rate": 15, "instruments.speed": 5, "instruments.vertical_speed_indicator": 3,
    "instruments.heading": 15, "instruments.g_meter.current": 1.5, "instruments.g_meter.max": 3,
    "vitals.hunger.current": 5, "vitals.thirst.current": 5, "instruments.radar_altitude": 5,
    "instruments.altitude": 10, "instruments.atmospheric_density": 0.2,
}


def _ts(t=None):
    return datetime.fromtimestamp(t or time.time()).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


class ChangeLogger:
    def __init__(self, path, labels=None):
        self.path = pathlib.Path(path)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:                 # an unwritable log folder must not stop the dashboard; _write() stays quiet too
            pass
        self.labels = labels if labels is not None else {}
        self.last = {}          # path -> last value written to the log (None = absent)
        self.logged_at = {}     # path -> monotonic time of last line
        self.seen = {}          # path -> (value, since) for settle detection
        self.status = None
        self.last_ev = 0.0
        self.started = False
        self.fh = None

    # ---- formatting
    def _meta(self, path):
        base = _IDX.sub("", path)
        m = self.labels.get(base, {})
        idx = _IDX.findall(path)
        name = m.get("name", path) + ("".join("[%s]" % i for i in idx) if idx else "")
        return name, m

    def fmt(self, path, v):
        name, m = self._meta(path)
        if v is None:
            return "(none)"
        enum = m.get("enum")
        if enum and str(v) in enum:
            names = list(enum.values())
            pre = names[0]
            for n in names:
                while not n.startswith(pre):
                    pre = pre[:-1]
            pre = pre[:pre.rfind("_") + 1]
            return enum[str(v)][len(pre):].lower().replace("_", " ")
        if m.get("type") == "bool":
            return "on" if v else "off"
        if isinstance(v, float):
            return ("%.2f" % v).rstrip("0").rstrip(".") if abs(v) < 1e6 else "%.3g" % v
        return str(v)

    def _dead(self, name, old):
        for k, d in DEAD.items():
            if name.endswith(k):
                return d
        return max(0.5, 0.05 * abs(old)) if isinstance(old, (int, float)) else 0

    # ---- output
    def _write(self, lines):
        if not lines:
            return
        try:
            if self.path.exists() and self.path.stat().st_size > MAX_BYTES:
                bak = self.path.with_suffix(self.path.suffix + ".1")
                bak.unlink(missing_ok=True)
                self.path.rename(bak)
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
        except OSError:
            pass

    def line(self, path, old, new, t=None):
        name, _ = self._meta(path)
        return "%s | %s | %s -> %s" % (_ts(t), name, self.fmt(path, old), self.fmt(path, new))

    def note(self, text):
        self._write(["%s | # %s" % (_ts(), text)])

    # ---- feed
    def feed(self, snap):
        now = time.monotonic()
        out = []
        status = (snap["connected"], snap["status"])
        if status != self.status:
            self.status = status
            out.append("%s | # %s" % (_ts(), "connected, streaming" if snap["connected"] else "offline: " + snap["status"]))
        fields = snap["fields"]
        if not fields:
            self._write(out)
            return
        if not self.started:                          # first frame: log the starting state
            self.started = True
            out.append("%s | # initial state (%d fields)" % (_ts(), len(fields)))
            for p in sorted(fields, key=lambda s: [int(x) for x in re.findall(r"\d+", s)]):
                out.append("%s | %s | %s" % (_ts(), self._meta(p)[0], self.fmt(p, fields[p])))
                self.last[p] = fields[p]
                self.seen[p] = (fields[p], now)
            self._write(out)
            return
        for p in set(fields) | set(self.last):
            new = fields.get(p)
            old = self.last.get(p)
            if new == old:
                self.seen[p] = (new, now)
                continue
            if isinstance(new, float) and isinstance(old, float):
                name = self._meta(p)[0]
                sv, since = self.seen.get(p, (None, now))
                if sv != new:
                    self.seen[p] = (new, now)
                    since = now
                big = abs(new - old) >= self._dead(name, old) and now - self.logged_at.get(p, 0) >= MIN_GAP
                settled = now - since >= SETTLE
                if not (big or settled):
                    continue
                if self.fmt(p, old) == self.fmt(p, new):       # differs only below display precision
                    self.last[p] = new
                    continue
            else:
                self.seen[p] = (new, now)
            out.append(self.line(p, old, new))
            self.last[p] = new
            self.logged_at[p] = now
        for e in snap.get("events", []):
            if e["t"] > self.last_ev:
                self.last_ev = e["t"]
                out.append("%s | EVENT | %s" % (_ts(e["t"]), self.fmt("5.1.1", e["type"])))
        self._write(out)


def run(state, logger, stop: threading.Event):
    logger.note("session start")
    seq = -1
    while not stop.is_set():
        snap = state.wait(seq, timeout=2)
        if snap["seq"] == seq:
            continue
        seq = snap["seq"]
        logger.feed(snap)
    logger.note("session end")

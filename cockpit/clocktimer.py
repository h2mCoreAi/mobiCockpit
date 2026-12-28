"""The alarm and the timer of the HUD's clock window (owner, 2026-12-27): a heads-up at a time of day, or after some minutes.

No Win32, no drawing, no thread. Each is saved with the HUD settings as the moment it is due (`alarm_at`, `timer_at`: seconds since 1970, 0 = not
set), and everything else follows from that and the PC's clock: before it, it counts down; for RING_SECONDS from it, it is ringing; after that it is
over. So nothing has to be written when one goes off, a running one survives a restart of the app, and one missed while the app was closed stays quiet.
The page never sends the moment itself, only "on" or "off" (a tablet's clock may be wrong): `command` works it out here.
"""
import datetime
import math
import re
import time

SOUNDS = ("none", "soft", "chirp", "triple", "low", "high")      # the same as alerts.SOUNDS (a test compares them)
RING_SECONDS = 60                                   # how long it shows once it is due
RINGS, RING_GAP = 3, 5.0                            # the sound: this many times, this many seconds apart
NOTE_MAX = 32
MINUTES = (1, 1440)
DEFAULTS = {"alarm_time": "21:00", "alarm_at": 0, "alarm_note": "", "timer_min": 60, "timer_at": 0, "timer_note": "", "clock_sound": "triple"}
AT_KEYS = ("alarm_at", "timer_at")
DONE = {"alarm": "ALARM", "timer": "TIMER DONE"}      # without a note of the player's own
_TIME = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def clean(raw):
    """The seven settings made safe; anything odd becomes its default."""
    out = dict(DEFAULTS)
    if isinstance(raw.get("alarm_time"), str) and _TIME.fullmatch(raw["alarm_time"]):
        out["alarm_time"] = raw["alarm_time"]
    if _number(raw.get("timer_min")):
        out["timer_min"] = int(min(MINUTES[1], max(MINUTES[0], round(raw["timer_min"]))))
    for k in AT_KEYS:
        if _number(raw.get(k)) and 0 < raw[k] < 1e10:
            out[k] = int(raw[k])
    for k in ("alarm_note", "timer_note"):
        if isinstance(raw.get(k), str):
            out[k] = " ".join("".join(c if c.isprintable() else " " for c in raw[k]).split())[:NOTE_MAX].rstrip()
    if raw.get("clock_sound") in SOUNDS:
        out["clock_sound"] = raw["clock_sound"]
    return out


def next_time(text, now):
    """The next moment the PC's clock says `text` ("21:30"): today, or tomorrow when that has passed."""
    h, m = (int(x) for x in text.split(":"))
    here = datetime.datetime.fromtimestamp(now)
    then = here.replace(hour=h, minute=m, second=0, microsecond=0)
    if then <= here:
        then += datetime.timedelta(days=1)
    return int(then.timestamp())


def command(cfg, want, now=None):
    """What the page asked for, on cleaned settings: "alarm_on" / "timer_on" true sets it from the saved time or minutes, false ends it (also while it rings)."""
    now = time.time() if now is None else now
    out = {}
    if "alarm_on" in want:
        out["alarm_at"] = next_time(cfg["alarm_time"], now) if want["alarm_on"] is True else 0
    if "timer_on" in want:
        out["timer_at"] = int(round(now)) + cfg["timer_min"] * 60 if want["timer_on"] is True else 0
    return out


def _items(cfg):
    return [(cfg.get(k + "_at") or 0, k) for k in ("alarm", "timer") if cfg.get(k + "_at")]


def ringing(cfg, now):
    """[(due, "alarm" or "timer")] of what is going off now, the latest first."""
    return sorted((i for i in _items(cfg) if i[0] <= now < i[0] + RING_SECONDS), reverse=True)


def pending(cfg, now):
    """The same for what is still to come, the next one first."""
    return sorted(i for i in _items(cfg) if i[0] > now)


def left_text(seconds):
    """'42:10' or '1:42:10'."""
    s = max(0, math.ceil(seconds))
    return "%d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60) if s >= 3600 else "%d:%02d" % (s // 60, s % 60)


def strip_lines(cfg, now):
    """What the HUD's alert strip says while one is going off."""
    return ["%s: %s" % (kind.upper(), cfg[kind + "_note"].upper()) if cfg.get(kind + "_note") else DONE[kind] for _, kind in ringing(cfg, now)]


def window_line(cfg, now, clock_text):
    """(the clock window's second line, is it going off). `clock_text` turns a datetime into the player's 12 or 24 hour format."""
    on = ringing(cfg, now)
    if on:
        return cfg.get(on[0][1] + "_note", "").upper() or DONE[on[0][1]], True
    for at, kind in pending(cfg, now):
        return ("ALARM " + clock_text(datetime.datetime.fromtimestamp(at)) if kind == "alarm" else "TIMER " + left_text(at - now)), False
    return "LOCAL TIME", False


class Bell:
    """Says when the sound is due: RINGS times for each one that goes off, never the same one twice."""

    def __init__(self):
        self.rung = {}

    def due(self, cfg, now):
        on, ring = {}, False
        for item in ringing(cfg, now):
            n = min(RINGS, int((now - item[0]) // RING_GAP) + 1)
            ring = ring or n > self.rung.get(item, 0)
            on[item] = n
        self.rung = on
        return ring and cfg.get("clock_sound", "none") != "none"

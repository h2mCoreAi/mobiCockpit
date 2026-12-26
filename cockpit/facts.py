"""Small facts read from a frame, shared by the alert engine, the altitude rules and the HUD: no drawing, no settings, no imports from the app."""


def val(f, p, zero=False):
    return f[p] if p in f else (0 if zero else None)


def in_ship(f):
    return "3.2.1" in f or "3.2.2" in f


def context(snap, cfg):
    """'flight' or 'foot': pinned by the user, else whatever the telemetry says right now."""
    mode = cfg.get("mode", "auto")
    if mode in ("flight", "foot"):
        return mode
    return "flight" if in_ship(snap.get("fields") or {}) else "foot"


def enum_name(labels, path, v):
    """Enum value to a short lower-case name, like the page does (shared prefix removed)."""
    m = ((labels or {}).get(path) or {}).get("enum")
    if not m or str(v) not in m:
        return str(v)
    names = list(m.values())
    pre = names[0]
    for n in names:
        while not n.startswith(pre):
            pre = pre[:-1]
    pre = pre[:pre.rfind("_") + 1]
    return m[str(v)][len(pre):].lower().replace("_", " ")


def vital_frac(f, cur, mx):
    c, m = f.get(cur), f.get(mx)
    if not isinstance(c, (int, float)) or not isinstance(m, (int, float)) or m <= 0:
        return None
    return max(0.0, min(1.0, c / m))


VITALS = (("HEALTH", "6.1.1.1", "6.1.1.2"), ("OXYGEN", "6.1.2.1", "6.1.2.2"),
          ("FOOD", "6.1.3.1", "6.1.3.2"), ("WATER", "6.1.4.1", "6.1.4.2"))


def fmt_dur(seconds):
    """'under 2 min', '17 min', '1 h 12 min'."""
    if not isinstance(seconds, (int, float)) or seconds != seconds or seconds < 0:
        return "--"
    if seconds < 90:
        return "under 2 min"
    mins = int(round(seconds / 60))                     # round once, then split: 7190 s is 2 h 0 min, not 1 h 0 min
    if mins < 60:
        return "%d min" % mins
    return "%d h %d min" % divmod(mins, 60)


RRR_TEXT = "RRR REMINDER: REPAIR, REARM, REFUEL"


class RrrReminder:
    """Same rule as the Flight tab (owner 2026-12-21): an armistice zone seen in the last 10 minutes arms it; when the ship then settles on a pad
    (landed for 1 s; a hop shorter than HOP_S stays the same landing) the reminder shows for 15 s, once per landing. Needs the clock, so it is a small object, not part of the pure `alerts`."""
    ARM_S, DELAY_S, SHOW_S, HOP_S = 600.0, 1.0, 16.0, 3.0

    def __init__(self):
        self.arm_at, self.landed_at, self.armed, self.done, self.was = -1e9, 0.0, False, False, False
        self.down_at = -1e9

    def update(self, snap, now):
        f = snap.get("fields") or {}
        ship = in_ship(f)
        zone = ((snap.get("game") or {}).get("zone") or {})
        official = any(isinstance(k, str) and k.startswith("6.2.6.") for k in f)
        arm = bool(f.get("6.2.6.3")) if official else zone.get("armistice") is True
        if ship and f.get("3.2.8.1.1"):
            self.down_at = now
        landed = bool(ship and now - self.down_at < self.HOP_S)                # a bounce on the pad is not a take-off
        if ship and arm:
            self.arm_at = now
        if landed and not self.was:
            self.landed_at, self.armed, self.done = now, now - self.arm_at < self.ARM_S, False
        self.was = landed
        if not (landed and self.armed and not self.done and now - self.landed_at >= self.DELAY_S):
            return None
        if now - self.landed_at > self.SHOW_S:
            self.done = True
            return None
        return RRR_TEXT

    def lit(self, now):
        """False during the two off beats that make a new reminder flash; steady afterwards."""
        age = now - self.landed_at - self.DELAY_S
        return age >= 2.0 or int(age / 0.4) % 2 == 0

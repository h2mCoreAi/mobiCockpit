"""Death log: when the player died or was downed, what the telemetry read a moment before, and when they were back.

Sources (read-only, both already flowing): the telemetry's game events (2 dead, 5 respawn, 6 downed, `State.events`) and the health gauge. The game does
not always send the event (a death on 2026-12-13 sent none: health simply disappeared, which proto3 uses for zero), so health going from above zero to
zero while the gauge's maximum is still sent also counts, as "health reached zero". The game does NOT say why: nothing here guesses a cause. The entry
keeps the last readings from the frame before (ship or on foot, speed, G, altitude, oxygen, hunger, thirst, body and outside temperature, breathable
air, zone and server) so the player can judge.

Stored on this PC only, in `deaths.json` next to `settings.json` (newest 200). No handle, address or item id is stored.
"""
import logging
import pathlib
import threading
import time

from . import place, store
from .state import follow

log = logging.getLogger(__name__)

CAP = 200
EV_DEAD, EV_RESPAWN, EV_DOWNED = 2, 5, 6
STALE = 1800.0                 # a death with no sign of coming back for this long is closed without a time
KINDS = ("died", "downed", "health zero")           # strongest first
FIELDS = {"speed": "3.2.8.3.1", "g": "3.2.8.3.4.1", "alt": "3.2.8.3.6", "hunger": "6.1.3.1", "thirst": "6.1.4.1",
          "body_temp": "6.1.5.1", "ext_temp": "6.3.1", "radiation": "6.3.2"}


def _num(f, k):
    v = f.get(k)
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def readings(snap):
    """The last-known facts, only those the frame carried."""
    f = snap.get("fields") or {}
    out = {}
    cls = f.get("3.2.2")
    if isinstance(cls, str) and cls:
        out["ship"] = cls[:80]
    if _num(f, "6.2.1") is not None:
        out["loco"] = int(f["6.2.1"])                           # 1 on foot, 2 EVA, 3 seated
    for name, path in FIELDS.items():
        v = _num(f, path)
        if v is not None:
            out[name] = round(v, 2)
    ox, mx = _num(f, "6.1.2.1"), _num(f, "6.1.2.2")
    if ox is not None and mx:
        out["oxygen"] = round(ox / mx, 2)
    if "6.3.3" in f:
        out["breathable"] = bool(f["6.3.3"])
    where = place.full(place.chain(f))
    if where:
        out["place"] = where[:120]                              # the game's own location, e.g. "Stanton System › microTech › New Babbage"
    g = snap.get("game") or {}
    zone = g.get("zone") or {}
    if zone.get("armistice") is not None:
        out["armistice"] = bool(zone["armistice"])
    if isinstance(zone.get("jurisdiction"), str):
        out["area"] = zone["jurisdiction"][:60]
    sv = g.get("server") or {}
    if isinstance(sv.get("shard"), str) and sv.get("connected"):
        out["shard"] = sv["shard"][:80]
    return out


def _clean(rec):
    if not isinstance(rec, dict) or not isinstance(rec.get("t"), (int, float)) or rec.get("kind") not in KINDS:
        return None
    before = rec.get("before") if isinstance(rec.get("before"), dict) else {}
    keep = {}
    for k, v in before.items():
        if k in ("ship", "area", "shard", "place") and isinstance(v, str):
            keep[k] = v[:120] if k == "place" else v[:80]
        elif k in ("armistice", "breathable") and isinstance(v, bool):
            keep[k] = v
        elif k in ("loco", "oxygen", *FIELDS) and isinstance(v, (int, float)) and not isinstance(v, bool):
            keep[k] = v
    back = rec.get("back_at")
    return {"id": int(rec.get("id") or rec["t"] * 1000), "t": rec["t"], "kind": rec["kind"], "before": keep,
            "back_at": back if isinstance(back, (int, float)) and not isinstance(back, bool) else None,
            "respawned": rec.get("respawned") is True}


def _read(data):
    """deaths.json as a list of entries, oldest first. Raises for another shape."""
    return sorted((r for r in (_clean(r) for r in data.get("deaths", [])) if r), key=lambda r: r["t"])[-CAP:]


class DeathLog:
    """`path=None` keeps it in memory only (tests). `feed()` is called with each State.snapshot(). Thread safe.
    While the saved file cannot be read, new entries stay in memory; they are added to it once it can (store.JsonFile)."""

    def __init__(self, path=None):
        self.path = pathlib.Path(path) if path else None
        self.file = store.JsonFile(path, _read) if path else None
        self.lock = threading.Lock()
        self.recs = []
        self.error = None
        self.last_ev = 0.0
        self.prev = None               # readings from the last frame with health above zero
        self.open = None               # the entry the player is still down in
        if self.file:
            self._load(store.READ_TRIES)

    def _load(self, tries=1):
        """Read the file; entries made while it could not be read stay on top. Returns True when it holds nothing back any more."""
        got = self.file.load(tries) or []
        if self.file.blocked:
            self.error = store.Unreadable.__name__
            return False
        self.error = None
        have = {r["id"] for r in self.recs}
        self.recs = sorted([r for r in got if r["id"] not in have] + self.recs, key=lambda r: r["t"])[-CAP:]
        return True

    def _save(self):
        if not self.file:
            return
        try:
            if self.file.blocked:
                self._load()
            self.file.save({"version": 1, "deaths": self.recs})
            self.error = None
        except OSError as e:
            if not isinstance(e, store.Unreadable):                # that one is logged where it was read
                log.exception("the death log could not be saved")
            self.error = type(e).__name__

    def feed(self, snap, now=None):
        """Returns True when the log changed."""
        now = time.time() if now is None else now
        f = snap.get("fields") or {}
        evs = [e for e in snap.get("events", []) if e.get("t", 0) > self.last_ev]
        if evs:
            self.last_ev = max(e["t"] for e in evs)
        types = {e.get("type") for e in evs}
        hp_max, hp = _num(f, "6.1.1.2"), _num(f, "6.1.1.1") or 0
        live = hp_max is not None                  # the player's gauges are flowing (not a menu, not a lost connection)
        changed = False
        with self.lock:
            if self.file and self.file.due():
                changed = self._load()
            if live and hp > 0:
                if self.open and EV_DEAD not in types and EV_DOWNED not in types:
                    self.open["back_at"], self.open["respawned"] = now, EV_RESPAWN in types
                    self.open, changed = None, True
                self.prev = readings(snap)
            kind = "died" if EV_DEAD in types else "downed" if EV_DOWNED in types else \
                "health zero" if (live and hp <= 0 and self.prev is not None and self.open is None) else None
            if kind:
                if self.open:                      # still down in the same incident: only a stronger word upgrades it (downed, then died)
                    if KINDS.index(kind) < KINDS.index(self.open["kind"]):
                        self.open["kind"], changed = kind, True
                else:
                    rec = {"id": int(now * 1000), "t": now, "kind": kind, "before": self.prev if self.prev is not None else readings(snap),
                           "back_at": None, "respawned": False}
                    self.recs = (self.recs + [rec])[-CAP:]
                    self.open, changed = rec, True
                    self.prev = None
            if EV_RESPAWN in types and self.open:
                self.open["respawned"], self.open["back_at"] = True, now
                self.open, changed = None, True
            if self.open and now - self.open["t"] > STALE:
                self.open, changed = None, True
            if changed:
                self._save()
        return changed

    def clear(self):
        """Forget every recorded death (the player asked, the page confirmed). A death in progress is dropped too, so it is not written back.
        If the file cannot be written nothing is forgotten (it would all be back after a restart) and view()["error"] says why."""
        with self.lock:
            if self.file and self.file.blocked and not self._load():
                return self._view()                # what is in the file cannot be forgotten now
            kept = self.recs, self.open, self.prev
            self.recs, self.open, self.prev = [], None, None
            self._save()
            if self.error:
                self.recs, self.open, self.prev = kept
            return self._view()                    # inside the lock: a feed() save cannot change the outcome we report

    def act(self, publish):
        """POST /api/deaths {"clear": true}: clear, hand the new view to publish(), and say whether it was saved."""
        view = self.clear()
        publish(view)
        return {"ok": not view["error"]}

    def view(self):
        with self.lock:
            return self._view()

    def _view(self):
        return {"recent": list(reversed(self.recs[-40:])), "count": len(self.recs), "error": self.error}


def run(state, log, stop: threading.Event):
    """Thread body: follow the state and keep the death log; publishes its view to `state.deaths` when it changes."""
    state.set_deaths(log.view())

    def feed(snap):
        if log.feed(snap):
            state.set_deaths(log.view())
    follow(state, stop, feed, "death log")

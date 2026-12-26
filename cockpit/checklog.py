"""Check log: what the combat features showed, written when it changes, so they can be checked after a session.

`logs/checks.log`, on this PC only: kit counts, spare magazines, the armistice combat line, injuries, drug level, deaths, ship fight counts and the combat alerts.
No player names, ids, balances or contract text are written."""
import pathlib
import time

from . import __version__, hud

ALERTS = ("damage", "injury", "kit", "kitcheck", "trespass", "armor", "combat", "recap", "drugs", "altitude", "rrr", "target", "shipcheck", "debrief", "haul", "refinery")
UNSAID = ("haul", "refinery")                              # their text holds places and cargo: the level only
EVENTS = {2: "died", 5: "respawned", 6: "downed"}          # game event types (cockpit/deaths.py)
MAX_BYTES = 500_000                                        # then the file moves to checks.log.1


class CheckLog:
    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.was = {}
        self.last_ev = None
        self.write("start", "mobiCockpit %s" % __version__)

    def write(self, what, text, now=None):
        line = "%s %-10s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)), what, " ".join(str(text).split()))
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists() and self.path.stat().st_size > MAX_BYTES:
                self.path.replace(self.path.with_name(self.path.name + ".1"))
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(line)
        except OSError:                                    # a log that cannot be written must never stop the app
            pass

    def _change(self, what, value, now):
        if self.was.get(what) != value:
            self.was[what] = value
            self.write(what, value, now)

    def look(self, snap, states, raw):
        """The same with the HUD settings as they are saved."""
        self.feed(snap, states, hud.clean_config(raw))

    def feed(self, snap, states, cfg, now=None):
        f = snap.get("fields") or {}
        fp = (snap.get("game") or {}).get("fps") or {}
        self._change("link", "connected" if snap.get("connected") else "disconnected", now)
        times = [e.get("t", 0) for e in snap.get("events") or []]
        for e in snap.get("events") or []:                 # the first call only remembers what is already there
            if self.last_ev is not None and e.get("t", 0) > self.last_ev and e.get("type") in EVENTS:
                self.write("event", EVENTS[e["type"]], now)
        self.last_ev = max([self.last_ev or 0.0] + times)
        fight = (snap.get("game") or {}).get("fight")
        if isinstance(fight, dict):                        # counts only: never who or what
            self._change("fight", "kills %s, pvp %s, disabled %s, losses %s"
                         % tuple(fight.get(k, 0) for k in ("kills", "pvp_kills", "disabled", "losses")), now)
        kit = fp.get("kit") or {}
        if kit.get("known"):
            self._change("kit", "medpens %s, oxypens %s, grenades %s, in hand %s" % (kit.get("medpens"), kit.get("oxypens"), kit.get("grenades"),
                                                                              (kit.get("hand") or {}).get("name") if isinstance(kit.get("hand"), dict) else kit.get("hand")), now)
            self._change("weapons", "; ".join("%s: %s spare" % (w.get("name"), w.get("spare")) for w in kit.get("weapons") or []) or "none", now)
        if "missing" in fp:
            self._change("missing", ", ".join("%s %s/%s" % (m.get("what"), m.get("have"), m.get("want")) for m in fp["missing"]) or "nothing", now)
        if "injuries" in fp:
            self._change("injuries", ", ".join("%s %s T%s" % (i.get("severity"), i.get("part"), i.get("tier")) for i in fp["injuries"]) or "none", now)
        if f and snap.get("connected"):
            self._change("druglevel", f.get("6.1.10", 0), now)
            self._change("combatline", "on" if hud.combat_line(snap, cfg, hud.context(snap, cfg)) else "off", now)
        for aid in ALERTS:
            st = (states or {}).get(aid) or {}
            level = st.get("level", 0)
            if level != self.was.get("alert " + aid, 0):   # the level, not the text: distances and timers change every frame
                self.was["alert " + aid] = level
                text = st.get("text", "") if level and aid not in UNSAID else ""
                if aid == "target" and text.startswith("SHIP LOST"):
                    text = "SHIP LOST"                     # the rest may name the player who did it
                self.write("alert", "%s level %s %s" % (aid, level, text), now)

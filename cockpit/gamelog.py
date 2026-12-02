"""Read-only Game.log reader: tailer -> line parser -> mission tracker.

Three layers so each can be tested alone:
  LogTail      open-read-close polling of Game.log (never holds the file open)
  parse_line   one assembled log entry -> small event dict (or None)
  GameTracker  pure state machine (no I/O): missions, objectives, session
Game.log holds the player handle and item ids: it is only read here, never
written, uploaded or copied (see AGENTS.md rule 2).
"""
import os
import pathlib
import re
import threading
from collections import deque
from datetime import datetime, timezone

POLL = 0.5              # seconds between reads while the file exists
POLL_MISSING = 5.0      # seconds between looks while it does not
MAX_BYTES = 1024 * 1024  # missions.log / unknown_events.log rotation
KEEP_FINISHED = 50
ZERO_ID = "00000000-0000-0000-0000-000000000000"

_TS = re.compile(r"^<(\d{4}-\d\d-\d\dT[\d:.]+)Z>")
_TS_PREFIX = re.compile(r"^<\d{4}-[^>]*> ?")
_TAG = re.compile(r"^<[^>]+> (?:\[\w+\] )?<([^>]+)>")
_NOTIF = re.compile(r'<SHUDEvent_OnNotification> Added notification "(.*?)" \[\d+\] to queue.*?'
                    r'MissionId: \[([0-9a-fA-F-]*)\], ObjectiveId: \[([^\]]*)\]', re.S)
_UPSERT = re.compile(r"<ObjectiveUpserted> .*?mission_id (\S+) - objective_id (\S+) - state (\S+)"
                     r"(?: - created (\d+))?(?: - flags=(\S*))?")
_MENDED = re.compile(r"<MissionEnded> .*?mission_id (\S+) - mission_state (\S+)")
_END = re.compile(r"<EndMission> .*?MissionId\[([^\]]*)\].*?CompletionType\[([^\]]*)\] Reason\[([^\]]*)\]")
_LEFT = re.compile(r"<PlayerLeft> .*?mission_id (\S+)")
_EM = re.compile(r"<EM\d+>(.*?)</EM\d+>", re.S)
_REP = re.compile(r"\[(\d+ Rep)\]")
_FLAG = re.compile(r"\[(BP)\]")
_MODE = re.compile(r"Requesting game mode \S*/(\w+)")
_LOAD = re.compile(r"Loading GameModeRecord='(\w+)'")
_RULES =re.compile(r'<Channel Connection Complete> .*?gamerules="(\w+)"')

# tags seen in [Missions] lines that are known noise or handled elsewhere
_QUIET = ("UpdateNotificationItem", "CMissionLogEntry", "CommsNotifications", "SHUDEvent_OnCommsNotification",
          "CObjectiveMarkerComponent", "GenerateLocationProperty", "AddToPlayerDataBank", "ATC_Reset",
          "Subsumption", "SHUDEvent_OnNotification", "CContractGenerator", "CLocalMissionPhaseMarker",
          "SpawnCommsEntity", "LocalPlayerNotifications", "Comms Bindings", "CSCPlayerMissionLog", "CSCItem", "ObjectiveUpserted", "MissionEnded", "EndMission", "PlayerLeft")
KNOWN_END = {"Complete": "completed", "Fail": "failed", "Abandon": "abandoned"}


def _epoch(ts):
    try:
        return datetime.fromisoformat(ts + "+00:00").timestamp()
    except ValueError:
        return None


# ---------------------------------------------------------------- tailer
class LogTail:
    """Yields assembled entries from Game.log. Opens, reads, closes on every poll."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.offset = 0
        self.buf = b""
        self.header = None      # first two lines of the file, to spot a new log
        self.cur = None         # entry being assembled
        self.first = True

    def _open_notif(self):
        c = self.cur
        return c is not None and "<SHUDEvent_OnNotification> Added notification" in c and "to queue" not in c

    def _line(self, line, out):
        if self._open_notif():                  # notification text spans lines; every part is timestamped
            self.cur += "\n" + _TS_PREFIX.sub("", line, 1)
        elif _TS.match(line):
            if self.cur is not None:
                out.append(self.cur)
            self.cur = line
        elif self.cur is not None:              # un-timestamped continuation belongs to the previous entry
            if len(self.cur) < 20000:
                self.cur += "\n" + line

    def poll(self):
        """Returns (entries, reset). reset=True when a new log file was detected."""
        out, reset = [], False
        try:
            with open(self.path, "rb") as f:
                size = os.fstat(f.fileno()).st_size
                head = f.read(512)
                lines = head.split(b"\n")
                hdr = b"\n".join(lines[:2]) if len(lines) > 2 else None
                if size < self.offset or (hdr and self.header and hdr != self.header):
                    self.offset, self.buf, self.cur = 0, b"", None
                    self.header = None
                    reset = True
                if hdr and not self.header:
                    self.header = hdr
                f.seek(self.offset)
                data = f.read()
                self.offset += len(data)
        except OSError:
            return [], False
        data = self.buf + data
        parts = data.split(b"\n")
        self.buf = parts.pop()                  # incomplete last line waits for its newline
        for raw in parts:
            self._line(raw.decode("utf-8", "replace").rstrip("\r"), out)
        if self.cur is not None and not self._open_notif() and not self.buf:
            out.append(self.cur)
            self.cur = None
        return out, reset


# ---------------------------------------------------------------- parser
def _clean(text):
    return re.sub(r"<[^>]+>", "", text)


def parse_line(entry):
    """One assembled entry -> event dict or None. Never raises on odd input."""
    m = _TS.match(entry)
    if not m:
        return None
    t = _epoch(m.group(1))
    if "Log started on" in entry[:80]:
        return {"kind": "log_started", "t": t}
    mm = _MODE.search(entry) or _LOAD.search(entry)
    if mm and ("Requesting game mode" in entry[:80] or "Loading GameModeRecord" in entry[:80]):
        return {"kind": "menu" if mm.group(1) == "SC_Frontend" else "game", "t": t}
    tm = _TAG.match(entry)
    tag = tm.group(1) if tm else None
    if tag is None:
        return None
    if tag == "Channel Connection Complete":
        mm = _RULES.search(entry)
        if mm and 'hostType="Replicant"' in entry:
            return {"kind": "menu" if mm.group(1) == "SC_Frontend" else "game", "t": t}
        return None
    if tag == "SHUDEvent_OnNotification":
        mm = _NOTIF.search(entry)
        if not mm:
            return None
        text, mid, oid = mm.group(1), mm.group(2), mm.group(3)
        mid = None if mid in ("", ZERO_ID) else mid
        for prefix, kind in (("Contract Accepted:", "accepted"), ("Contract Complete:", "contract_complete"),
                             ("Contract Failed:", "contract_failed"), ("New Objective:", "objective_new"),
                             ("Objective Complete:", "objective_done")):
            if text.startswith(prefix) and mid:
                body = text[len(prefix):]
                rep = _REP.search(body)
                flags = _FLAG.findall(body)
                title = re.sub(r"\s+", " ", _clean(_EM.sub("", body)).strip().rstrip(":").strip())
                ev = {"kind": kind, "t": t, "mission_id": mid, "title": title,
                      "rep": rep.group(1) if rep else None, "flags": flags}
                if kind in ("objective_new", "objective_done"):
                    ev["objective_id"] = oid
                    ev["text"] = title
                return ev
        text = re.sub(r"\s+", " ", _clean(text)).strip().rstrip(":").strip()
        return {"kind": "notice", "t": t, "text": text, "mission_id": mid}
    if tag == "ObjectiveUpserted":
        mm = _UPSERT.search(entry)
        if mm:
            return {"kind": "objective_state", "t": t, "mission_id": mm.group(1), "objective_id": mm.group(2),
                    "state": mm.group(3).replace("MISSION_OBJECTIVE_STATE_", "").lower(),
                    "flags": (mm.group(5) or "").split("|")}
        return None
    if tag == "MissionEnded":
        mm = _MENDED.search(entry)
        return {"kind": "mission_state", "t": t, "mission_id": mm.group(1),
                "state": mm.group(2).replace("MISSION_STATE_", "").lower()} if mm else None
    if tag == "EndMission":
        mm = _END.search(entry)
        return {"kind": "end", "t": t, "mission_id": mm.group(1), "completion": mm.group(2),
                "reason": mm.group(3), "raw": entry.split("> ", 1)[-1][:400]} if mm else None
    if tag == "PlayerLeft":
        mm = _LEFT.search(entry)
        return {"kind": "player_left", "t": t, "mission_id": mm.group(1)} if mm else None
    if "[Missions]" in entry and not tag.startswith(_QUIET):
        return {"kind": "unknown_tag", "t": t, "tag": tag, "raw": entry[:300]}
    return None


# --------------------------------------------------------------- tracker
class GameTracker:
    """Pure state machine. handle(event, hist) returns a list of log lines to record."""

    def __init__(self):
        self.missions = {}
        self.finished = deque(maxlen=KEEP_FINISHED)   # mission ids, oldest first
        self.session = None                           # "menu" | "game" | None
        self.feed = deque(maxlen=50)                  # mission start/end lines for the Activity card

    def _get(self, mid, t):
        m = self.missions.get(mid)
        if m is None:
            m = self.missions[mid] = {"id": mid, "title": None, "rep": None, "flags": [], "objectives": {},
                                      "status": "active", "accepted_at": t, "ended_at": None, "end_raw": None}
        return m

    def _finish(self, m, status, t):
        m["status"], m["ended_at"] = status, t
        self.finished.append(m["id"])
        keep = set(self.finished)
        for k in [k for k, v in self.missions.items() if v["status"] != "active" and k not in keep]:
            del self.missions[k]

    def _clear_active(self, t):
        for m in self.missions.values():
            if m["status"] == "active":
                self._finish(m, "cleared_by_logout", t)
                self.feed.append({"t": t, "kind": "cleared", "mission_id": m["id"], "title": m["title"]})

    def _obj(self, m, oid):
        return m["objectives"].setdefault(oid, {"id": oid, "text": None, "state": "inprogress", "hidden": False})

    def handle(self, ev, hist=False):
        k, t, out = ev["kind"], ev.get("t"), []
        mid = ev.get("mission_id")
        if k == "log_started":
            self._clear_active(t)
            self.session = None
        elif k == "log_reset":
            self._clear_active(t)
            self.session = None
        elif k == "menu":
            if self.session != "menu":
                self._clear_active(t)
            self.session = "menu"
        elif k == "game":
            self.session = "game"
        elif k == "accepted":
            m = self.missions.get(mid)
            new = m is None
            if m is not None and m["status"] == "cleared_by_logout":
                m["status"], m["ended_at"] = "active", None   # it was announced again, so it still exists
                self.finished = deque((i for i in self.finished if i != mid), maxlen=KEEP_FINISHED)
                new = True
            m = self._get(mid, t)
            if m["status"] == "active":
                m["title"] = ev["title"] or m["title"]
                m["rep"] = ev["rep"] or m["rep"]
                m["flags"] = ev["flags"] or m["flags"]
            if new:
                self.feed.append({"t": t, "kind": "accepted", "mission_id": mid, "title": m["title"], "hist": hist})
                out.append(("missions", t, "ACCEPTED %s | %s | %s" % (mid, m["title"], m["rep"] or "")))
        elif k in ("objective_new", "objective_done"):
            m = self.missions.get(mid)
            if m and m["status"] == "active":
                o = self._obj(m, ev["objective_id"])
                o["text"] = ev["text"] or o["text"]
                if k == "objective_done":
                    o["state"] = "completed"
        elif k == "objective_state":
            m = self.missions.get(mid)
            if m and m["status"] == "active":
                o = self._obj(m, ev["objective_id"])
                o["state"] = ev["state"]
                o["hidden"] = o["hidden"] or "Hidden" in ev["flags"] or ev["objective_id"].startswith("phase_")
        elif k == "mission_state":
            m = self.missions.get(mid)
            if m:
                m["mission_state"] = ev["state"]
        elif k == "end":
            m = self.missions.get(mid) or self._get(mid, t)
            if m["status"] == "active":
                status = KNOWN_END.get(ev["completion"])
                m["end_raw"] = {"completion": ev["completion"], "reason": ev["reason"]}
                if status is None:
                    status = "ended_unverified"
                    out.append(("unknown", t, "UNKNOWN EndMission %s" % ev["raw"]))
                self._finish(m, status, t)
                self.feed.append({"t": t, "kind": "ended", "mission_id": mid, "title": m["title"],
                                  "status": status, "hist": hist})
                out.append(("missions", t, "END %s | %s | %s | %s" % (mid, m["title"], status, ev["raw"])))
        elif k == "player_left":
            m = self.missions.get(mid)
            if m:
                m["left_at"] = t
        elif k == "unknown_tag":
            out.append(("unknown", t, "UNKNOWN TAG %s | %s" % (ev["tag"], ev["raw"])))
        return out

    def snapshot(self):
        def view(m):
            d = {k: v for k, v in m.items() if k != "objectives"}
            d["objectives"] = [o for o in m["objectives"].values()]
            return d
        active = sorted((m for m in self.missions.values() if m["status"] == "active"),
                        key=lambda m: m["accepted_at"] or 0)
        done = [self.missions[i] for i in reversed(self.finished) if i in self.missions]
        return {"session": self.session, "missions": [view(m) for m in active + done],
                "feed": list(self.feed)}


# ------------------------------------------------------------- file logs
class _SideLog:
    """Append-only log with 1 MB rotation and one backup (same pattern as logger.py)."""

    def __init__(self, path):
        self.path = pathlib.Path(path) if path else None

    def write(self, t, text):
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists() and self.path.stat().st_size > MAX_BYTES:
                bak = self.path.with_suffix(self.path.suffix + ".1")
                bak.unlink(missing_ok=True)
                self.path.rename(bak)
            stamp = datetime.fromtimestamp(t or datetime.now().timestamp()).strftime("%Y-%m-%d %H:%M:%S")
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write("%s | %s\n" % (stamp, text.replace("\n", " ")))
        except OSError:
            pass


def find_game_log(explicit=None):
    """--game-log wins, then common install locations. No process lookup."""
    if explicit:
        return pathlib.Path(explicit)
    tail = pathlib.Path("Roberts Space Industries") / "StarCitizen" / "LIVE" / "Game.log"
    roots = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")]
    roots = [pathlib.Path(r) for r in roots if r]
    for d in "CDEFGH":
        roots += [pathlib.Path(d + ":/"), pathlib.Path(d + ":/Program Files"), pathlib.Path(d + ":/Games")]
    for r in roots:
        if (r / tail).exists():
            return r / tail
    return None


def run(path, state, stop: threading.Event, log_dir=None):
    """Thread body: tail Game.log, keep state.game up to date."""
    missions_log = _SideLog(pathlib.Path(log_dir) / "missions.log" if log_dir else None)
    unknown_log = _SideLog(pathlib.Path(log_dir) / "unknown_events.log" if log_dir else None)
    tracker, tail, seen_tags, last = GameTracker(), None, set(), None
    live = False                                  # False while the initial replay of the file runs

    def publish(status, p):
        nonlocal last
        d = tracker.snapshot()
        d.update({"status": status, "path": str(p) if p else None})
        key = repr(d)
        if key != last:
            last = key
            state.set_game(d)

    while not stop.is_set():
        p = find_game_log(path)
        if not p or not p.exists():
            publish("Game.log not found" + (": %s" % p if p else " (use --game-log PATH)"), p)
            stop.wait(POLL_MISSING)
            continue
        if tail is None or tail.path != p:
            tail, live = LogTail(p), False
        entries, reset = tail.poll()
        if reset:
            tracker.handle({"kind": "log_reset", "t": None})
            live = True
        for e in entries:
            ev = parse_line(e)
            if not ev:
                continue
            if ev["kind"] == "unknown_tag":
                if not live or ev["tag"] in seen_tags:
                    continue
                seen_tags.add(ev["tag"])
            for which, t, text in tracker.handle(ev, hist=not live):
                if live or text.startswith("UNKNOWN EndMission"):
                    (missions_log if which == "missions" else unknown_log).write(t, text)
        live = True
        publish("reading " + str(p), p)
        stop.wait(POLL)

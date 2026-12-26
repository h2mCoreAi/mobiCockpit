"""Shard history: which servers the player was connected to, and how each connection ended.

Why: when the game drops you and you log back in, your ship stays where it was, on the server you were on. If you land on a
different server it is not there. This module remembers the server of every connection (and how it ended) across restarts and
tells the dashboard whether the server you are on now is the one of your last drop.

Everything comes from Game.log and its logbackups folder (read-only). Stored on this PC only, in `shards.json` next to
`settings.json`. The server's IP address is NOT stored (privacy): the shard id (`pub_euw1b_13165946_440`) identifies a server.
"""
import logging
import pathlib
import threading
import time

from . import gamelog, store

log = logging.getLogger(__name__)

CAP = 300                      # connections kept (newest)
DROP_WINDOW = 24 * 3600        # a drop older than this no longer drives the same/different check (a ship left that long ago is a guess)
RECENT = 8                     # connections shown in the dashboard
# lines the backfill needs; every other line of a big old log is skipped without parsing (speed)
_MARKERS = (b"<Join PU>", b"<Update Shard Id>", b"<Channel Disconnected>", b"Log started on",
            b"Jurisdiction", b"Requesting game mode", b"Loading GameModeRecord", b"Channel Connection Complete")
CHUNK = 8 * 1024 * 1024


def _clean(rec):
    """Keep only the known fields, with sane types (the file is user-editable; never trust it)."""
    if not isinstance(rec, dict) or not isinstance(rec.get("shard"), str) or not isinstance(rec.get("id"), str):
        return None
    num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) else None      # noqa: E731
    txt = lambda v, n=120: v[:n] if isinstance(v, str) else None                                  # noqa: E731
    return {"id": rec["id"][:100], "shard": rec["shard"][:80], "joined_at": num(rec.get("joined_at")),
            "left_at": num(rec.get("left_at")), "uptime": num(rec.get("uptime")), "avg_fps": num(rec.get("avg_fps")),
            "cause": txt(str(rec["cause"]) if rec.get("cause") is not None else None, 12), "reason": txt(rec.get("reason")),
            "kind": rec.get("kind") if rec.get("kind") in ("normal", "dropped", "lost") else "dropped",
            "ship": txt(rec.get("ship"), 80), "area": txt(rec.get("area"), 60), "place": txt(rec.get("place"), 120), "menu": rec.get("menu") is True}


def _read(data):
    """shards.json -> (connections, old logs already read, True for an older version). Raises for another shape."""
    recs = [r for r in (_clean(r) for r in data.get("connections", [])) if r]
    old = (data.get("version") or 1) < 2
    if old:                                # v1 took the ship from the ClearDriver log line, which also fires for NPC ships
        for r in recs:
            r["ship"] = None
    return sorted(recs, key=lambda r: r["joined_at"] or 0)[-CAP:], [d for d in data.get("done", []) if isinstance(d, str)][-2000:], old


class ShardHistory:
    """The connection list. `path=None` keeps it in memory only (tests, --no-gamelog). Thread safe.
    While the saved file cannot be read, new connections stay in memory; they are added to it once it can (store.JsonFile)."""

    def __init__(self, path=None):
        self.path = pathlib.Path(path) if path else None
        self.file = store.JsonFile(path, _read) if path else None
        self.lock = threading.Lock()
        self.recs = []
        self.done = []                 # logbackups files already read: "name:size"
        self.error = None
        if self.file and self._load(store.READ_TRIES):
            self._save()

    def _load(self, tries=1):
        """Read the file and add what it holds to what is in memory (nothing, unless it could not be read before). Returns True when it should be
        written again: an older version, or connections it does not have yet."""
        got = self.file.load(tries)
        if self.file.blocked:
            self.error = store.Unreadable.__name__
            return False
        self.error = None
        recs, done, old = got or ([], [], False)
        have, known = {r["id"] for r in recs}, set(done)
        new, fresh = [r for r in self.recs if r["id"] not in have], [d for d in self.done if d not in known]
        self.recs = sorted(recs + new, key=lambda r: r["joined_at"] or 0)[-CAP:]
        self.done = done + fresh
        return old or bool(new or fresh)

    def _save(self):
        if not self.file:
            return
        try:
            if self.file.blocked:
                self._load()
            self.file.save({"version": 2, "connections": self.recs, "done": self.done})
            self.error = None
        except OSError as e:
            if not isinstance(e, store.Unreadable):                # that one is logged where it was read
                log.exception("the server history could not be saved")
            self.error = type(e).__name__

    def merge(self, records, done=None):
        """Add finished connections (duplicates by id are ignored). Returns True when something changed."""
        with self.lock:
            have = {r["id"] for r in self.recs}
            new = [c for c in (_clean(r) for r in records or []) if c and c["id"] not in have]
            fresh = [d for d in (done or []) if d not in self.done]
            if not new and not fresh:
                return False
            self.recs = sorted(self.recs + new, key=lambda r: r["joined_at"] or 0)[-CAP:]
            self.done += fresh
            self._save()
            return True

    def view(self, server=None, now=None):
        """What the dashboard shows. `server` is GameTracker.server_view(). `match` says whether the server you are on now is the
        one of your last drop: 'same', 'different', or None (no drop on record, or not on a server)."""
        with self.lock:
            if self.file and self.file.due() and self._load():
                self._save()
            recs = list(self.recs)
        drops = [r for r in recs if r["kind"] != "normal"]
        last = drops[-1] if drops else None
        now = time.time() if now is None else now
        recent = bool(last and now - (last["left_at"] or last["joined_at"] or 0) <= DROP_WINDOW)
        match = None
        if recent and server and server.get("connected") and server.get("shard"):
            match = "same" if server["shard"] == last["shard"] else "different"
        out = {"recent": [_shown(r) for r in reversed(recs[-RECENT:])], "last_drop": _shown(last) if last else None,
               "match": match, "count": len(recs), "error": self.error}
        if last:
            out["last_drop"]["current"] = bool(server and server.get("connected") and server.get("shard") == last["shard"])
            out["last_drop"]["recent"] = recent
        return out


def _shown(r):
    if not r:
        return None
    d = dict(r)
    info = gamelog.parse_shard(r["shard"])
    d.update({k: (info[k] if info else None) for k in ("region_code", "zone", "number", "region_name")})
    return d


def backfill(logbackups, history, stop=None):
    """Read the old logs in `logbackups` (read-only) once and add their connections to the history. Files are remembered by
    name and size, so each is read once; a new backup (the game was restarted) is picked up on the next start."""
    folder = pathlib.Path(logbackups)
    try:
        files = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".log")
    except OSError:
        return 0
    added = 0
    for p in files:
        if stop is not None and stop.is_set():
            break
        try:
            key = "%s:%d" % (p.name, p.stat().st_size)
        except OSError:
            continue
        if key in history.done:
            continue
        tracker = gamelog.GameTracker()
        try:
            read_file(p, tracker)
        except OSError:
            continue
        tracker.finish()
        recs = tracker.drain_closed()
        if history.merge(recs, [key]):
            added += len(recs)
        time.sleep(0)                      # let the dashboard's own threads run between files
    return added


def read_file(path, tracker, stop=None):
    """Feed one old log through `tracker`, parsing only the lines it needs. Read-only, in chunks."""
    carry = b""
    with open(path, "rb") as f:
        while True:
            if stop is not None and stop.is_set():
                return
            data = f.read(CHUNK)
            if not data:
                break
            parts = (carry + data).split(b"\n")
            carry = parts.pop()
            _feed(parts, tracker)
    if carry:
        _feed([carry], tracker)


def _feed(lines, tracker):
    for raw in lines:
        if any(m in raw for m in _MARKERS):
            try:                                       # one odd line must not end the reading of the old logs
                ev = gamelog.parse_line(raw.decode("utf-8", "replace").rstrip("\r"))
                if ev and ev["kind"] in ("log_started", "join", "shard", "disconnect", "zone", "menu", "game"):
                    tracker.handle(ev, hist=True)
            except Exception:
                log.exception("a line of an old game log could not be read")

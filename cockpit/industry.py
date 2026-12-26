"""Industrial tools, section A of docs/INDUSTRY_CONTRACT.md: hauling drop-offs, the aUEC ledger and refinery orders.

`Industry` is fed by the Game.log thread (parsed events through GameTracker, telemetry readings through `sample`) and by POST /api/industry
(`act`, from a web thread, hence the lock). `view()` is snapshot["game"]["industry"].

The ledger and the hauling list are memory only; the manual refinery orders are saved in refinery.json. Amounts and names are never written
to any log. Player names and ids never reach this module (gamelog.parse_line drops them).
"""
import logging
import pathlib
import re
import threading
import time

from . import errors, store

log = logging.getLogger(__name__)

WINDOW = 15.0           # seconds between a balance change and the log line that names it
SETTLE = 10.0           # seconds after a (re)connect or server change in which a change of balance is not a transaction
MAX_ROWS = 50
MAX_ORDERS = 20
MIN_RATE_TIME = 600.0   # connected seconds before a per-hour figure means anything
MAX_GAP = 5.0           # most connected time one reading may add
_BALANCE = "6.2.4"
_DELIVER = re.compile(r"^Deliver (\d+)/(\d+) SCU of (.+?) to (.+)$")
_AWARD = re.compile(r"^Awarded ([\d,]+) a?UEC\b")
_FINE = re.compile(r"^Fined ([\d,]+) a?UEC\b")
_REFINED = re.compile(r"^(\d+|An?) Refinery Work Orders? (?:has|have) been Completed at (.+)$", re.I)
_SIGN = {"contract": 1, "fine": -1, "shop": -1, "sold": 1, "bought": -1}
_GONE = ("completed", "failed", "cancelled", "canceled", "abandoned", "withdrawn")


def _same_place(a, b):
    """Loose match of two place names: ignoring case and what follows a comma, either contains the other."""
    a, b = (s.split(",")[0].strip().casefold() for s in (a, b))
    return min(len(a), len(b)) >= 3 and (a in b or b in a)


def _item_words(cls):
    """'gmni_rifle_ballistic_01_mag' -> 'rifle ballistic 01 mag': an item class without its maker code."""
    parts = [p for p in cls.split("_") if p]
    return " ".join(parts[1:] or parts)


def _read(data):
    """refinery.json as a list of orders. Raises when it is not the shape we write."""
    return [{"id": int(o["id"]), "name": str(o["name"]), "place": str(o["place"]), "due": None if o["due"] is None else float(o["due"]),
             "done": bool(o["done"]), "added": float(o["added"])} for o in data["orders"]][:MAX_ORDERS]


class Industry:
    def __init__(self, path=None, clock=time.time):
        """path: refinery.json, or None to keep the orders in memory only."""
        self.path = pathlib.Path(path) if path else None
        self.clock = clock
        self.fed = True                  # False: ignore the log and the telemetry (--mock's fixed sample)
        self.lock = threading.RLock()
        self.haul = {}                   # (mission id, objective id): {"dest", "what", "done", "total"}
        self.parked = set()              # mission ids hidden since a logout, until the game mentions them again
        self.file = store.JsonFile(path, _read) if path else None
        self.orders, self.next_id = [], 1
        if self.file:
            self._load(store.READ_TRIES)
        self.completed_seq = 0
        self.completed = {"count": 0, "place": "", "t": None}
        self.balance, self._key, self._online, self._settle, self._last = None, None, False, 0.0, None
        self.reset_ledger()

    # ---------------------------------------------------------- Game.log events
    def park(self):
        """The game session ended: like the missions, the hauling list is hidden until the game announces the mission again."""
        with self.lock:
            self.parked.update(mid for mid, _ in self.haul)

    def handle(self, ev, hist=False):
        if not self.fed:
            return
        k, t, mid = ev.get("kind"), ev.get("t"), ev.get("mission_id")
        with self.lock:
            if k in ("accepted", "objective_new"):
                self.parked.discard(mid)
            if k in ("objective_new", "objective_done"):
                key = (mid, ev.get("objective_id"))
                m = _DELIVER.match(ev.get("text") or "")
                if k == "objective_done":
                    self.haul.pop(key, None)
                elif m:
                    self.haul[key] = {"dest": m.group(4).strip(), "what": m.group(3).strip(), "done": int(m.group(1)), "total": int(m.group(2))}
            elif k == "objective_state" and ev.get("state") in _GONE:
                self.haul.pop((mid, ev.get("objective_id")), None)
            elif (k in ("end", "contract_complete", "contract_failed")) or (k == "mission_state" and ev.get("state") in _GONE):
                for key in [key for key in self.haul if key[0] == mid]:
                    del self.haul[key]
                if k == "contract_complete":
                    self._title = (t, ev.get("title") or "")
            elif k == "notice":
                self._notice(ev.get("text") or "", t, hist)
            elif k == "shop_buy":
                self._hint(t, "shop", cls=ev["item"], qty=ev["quantity"])
            elif k == "shop_failed":
                for h in reversed(self.hints):
                    if h["kind"] == "shop":
                        self.hints.remove(h)
                        break
            elif k in ("sold", "bought"):
                self._hint(t, k, what="commodity")

    def _notice(self, text, t, hist):
        m = _AWARD.match(text) or _FINE.match(text)
        if m:
            kind = "contract" if text.startswith("Awarded") else "fine"
            self._hint(t, kind, amount=_SIGN[kind] * int(m.group(1).replace(",", "")))
            return
        m = _REFINED.match(text)
        if not m:
            return
        count, place = int(m.group(1)) if m.group(1).isdigit() else 1, m.group(2).strip()
        self.completed = {"count": count, "place": place, "t": t}
        changed = False
        for o in self.orders:        # only orders that were already there when the game said so (a replayed notice is older)
            if not o["done"] and t is not None and t >= o["added"] and _same_place(o["place"], place):
                o["done"] = changed = True
        if changed:
            self._save()
        if not hist:
            self.completed_seq += 1

    # ------------------------------------------------------------------- ledger
    def reset_ledger(self):
        with self.lock:
            self.since, self.net, self.online_s = self.clock(), 0, 0.0
            self.rows, self.hints, self._title = [], [], (None, "")

    def _hint(self, t, kind, amount=None, what="", cls=None, qty=None):
        """A log line that may explain a change of balance: it names a waiting 'other' row, else waits for the change."""
        if t is None or self.clock() - t > WINDOW * 4:        # old lines of a replayed log can never match
            return
        h = {"t": t, "kind": kind, "amount": amount, "what": what, "cls": cls, "qty": qty}
        for row in self.rows:
            if row["kind"] == "other" and abs(row["t"] - t) <= WINDOW and self._fits(h, row["amount"]):
                self._name(row, h)
                return
        self.hints = [x for x in self.hints if t - x["t"] <= WINDOW * 4] + [h]

    @staticmethod
    def _fits(h, amount):
        if h["amount"] is not None:              # the game said how much: it must be that much
            return h["amount"] == amount
        return (amount > 0) == (_SIGN[h["kind"]] > 0)

    def _name(self, row, h):
        what = h["what"]
        if h["kind"] == "contract":
            t, title = self._title
            what = title if title and t is not None and abs(t - h["t"]) <= WINDOW else "Contract payment"
        elif h["kind"] == "fine":
            what = "Fine"
        row.update(kind=h["kind"], what=what, cls=h["cls"], qty=h["qty"])

    def sample(self, fields, connected, server=None):
        """One telemetry reading. server: anything that changes when the server connection does."""
        if not self.fed:
            return
        now = self.clock()
        with self.lock:
            if not connected:
                self._online, self._last = False, None
                return
            value = fields.get(_BALANCE)
            if value is None and any(k.startswith("6.2.") for k in fields):      # zero is left out of the stream
                value = 0
            if value is None:
                self._last = None
                return
            if self._last is not None:
                self.online_s += min(max(now - self._last, 0.0), MAX_GAP)
            self._last = now
            if not self._online or server != self._key:
                self._online, self._key, self._settle = True, server, now + SETTLE
            old, self.balance = self.balance, int(value)
            if old is None or now < self._settle or self.balance == old:
                return
            amount = self.balance - old
            row = {"t": now, "amount": amount, "kind": "other", "what": "", "cls": None, "qty": None}
            fits = [h for h in self.hints if abs(now - h["t"]) <= WINDOW and self._fits(h, amount)]
            if fits:
                h = min(fits, key=lambda h: (h["amount"] is None, abs(now - h["t"])))
                self.hints.remove(h)
                self._name(row, h)
            self.net += amount
            self.rows.insert(0, row)
            del self.rows[MAX_ROWS:]

    # ----------------------------------------------------------------- refinery
    def _load(self, tries=1):
        """False while the saved orders cannot be read; no order is added or removed until they were."""
        self.orders = self.file.load(tries) or []
        self.next_id = max((o["id"] for o in self.orders), default=0) + 1
        return not self.file.blocked

    def _ready(self):
        return self.file is None or not self.file.blocked or self._load()

    def _save(self):
        if not self.file:
            return True
        try:
            self.file.save({"orders": self.orders})
            return True
        except OSError:
            log.exception("the refinery orders could not be saved")
            return False

    def add_order(self, name, place, minutes):
        with self.lock:
            if not self._ready() or len(self.orders) >= MAX_ORDERS:
                return False
            now = self.clock()
            self.orders.append({"id": self.next_id, "name": name, "place": place, "due": now + minutes * 60 if minutes else None,
                                "done": False, "added": now})
            self.next_id += 1
            return self._save()

    def remove_order(self, oid):
        with self.lock:
            if not self._ready():
                return False
            left = [o for o in self.orders if o["id"] != oid]
            if len(left) == len(self.orders):
                return False
            self.orders = left
            return self._save()

    def act(self, changes):
        """POST /api/industry. Raises ValueError for any other body."""
        if isinstance(changes, dict) and len(changes) == 1:
            if changes.get("reset") == "ledger":
                self.reset_ledger()
                return {"ok": True}
            oid = changes.get("remove_order")
            if type(oid) is int:
                return {"ok": self.remove_order(oid)}
            o = changes.get("add_order")
            if (isinstance(o, dict) and set(o) == {"name", "place", "minutes"}
                    and isinstance(o["name"], str) and len(o["name"]) <= 40 and isinstance(o["place"], str) and len(o["place"]) <= 60
                    and type(o["minutes"]) in (int, float) and 0 <= o["minutes"] <= 10000 and (o["name"].strip() or o["place"].strip())):
                return {"ok": self.add_order(o["name"].strip(), o["place"].strip(), o["minutes"])}
        raise errors.Refused("expected {\"reset\": \"ledger\"}, {\"add_order\": {name, place, minutes 0-10000}} or {\"remove_order\": id}")

    # --------------------------------------------------------------------- view
    def view(self, names=None):
        """snapshot["game"]["industry"]. names: ShipNames.lookup (never blocks), for the names of bought items."""
        with self.lock:
            if self.file and self.file.due():
                self._load()
            now = self.clock()
            dests = {}
            for (mid, _), h in self.haul.items():
                if mid in self.parked or h["done"] >= h["total"]:
                    continue
                item = dests.setdefault(h["dest"], {}).setdefault(h["what"], {"what": h["what"], "done": 0, "total": 0})
                item["done"] += h["done"]
                item["total"] += h["total"]
            haul = [{"dest": d, "items": list(items.values()), "left": sum(i["total"] - i["done"] for i in items.values())}
                    for d, items in dests.items()]
            wanted = sorted({r["cls"] for r in self.rows if r["cls"]})
            found = names(wanted, items=True)["names"] if names and wanted else {}
            rows = []
            for r in self.rows:
                what = r["what"]
                if r["cls"]:
                    what = (found.get(r["cls"]) or {}).get("name") or _item_words(r["cls"])
                    if r["qty"] and r["qty"] > 1:
                        what += " x%d" % r["qty"]
                rows.append({"t": r["t"], "amount": r["amount"], "kind": r["kind"], "what": what})
            per_hour = round(self.net * 3600 / self.online_s) if self.online_s >= MIN_RATE_TIME else None
            orders = [{"id": o["id"], "name": o["name"], "place": o["place"], "due": o["due"],
                       "done": o["done"] or (o["due"] is not None and now >= o["due"])} for o in self.orders]
            return {"haul": haul, "ledger": {"since": self.since, "net": self.net, "per_hour": per_hour, "rows": rows},
                    "refinery": {"orders": orders, "completed_seq": self.completed_seq, "completed": dict(self.completed)}}

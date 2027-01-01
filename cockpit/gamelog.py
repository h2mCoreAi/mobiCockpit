"""Read-only Game.log reader: tailer -> line parser -> mission tracker.

Three layers so each can be tested alone:
  LogTail      open-read-close polling of Game.log (never holds the file open)
  parse_line   one assembled log entry -> small event dict (or None)
  GameTracker  pure state machine (no I/O): missions, objectives, session
Game.log holds the player handle and item ids: it is only read here, never
written, uploaded or copied (see AGENTS.md rule 2).
"""
import logging
import os
import pathlib
import re
import threading
import time
from collections import deque
from datetime import datetime

from . import store
from .industry import Industry

log = logging.getLogger(__name__)

POLL = 0.5              # seconds between reads while the file exists
POLL_MISSING = 5.0      # seconds between looks while it does not
MAX_BYTES = 1024 * 1024  # missions.log / unknown_events.log rotation
READ_MAX = 4 * 1024 * 1024   # most of Game.log read in one poll
MAX_NOTIF = 8000        # longest multi-line notification we wait for before giving up on it
KEEP_FINISHED = 50
KEEP_DEFS = 100        # contract definition ids remembered for missions not announced yet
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
_DEF = re.compile(r"<CLocalMissionPhaseMarker::CreateMarker> .*?missionId \[([0-9a-fA-F-]+)\].*?contractDefinitionId ?\[([0-9a-fA-F-]{36})\]")
_EM = re.compile(r"<EM\d+>(.*?)</EM\d+>", re.S)
_REP = re.compile(r"\[(\d+ Rep)\]")
_FLAG = re.compile(r"\[(BP)\]")
_MODE = re.compile(r"Requesting game mode \S*/(\w+)")
_NICK = re.compile(r'nickname="([^"]*)"')
_ATTACH = re.compile(r"<AttachmentReceived> Player\[([^\]]*)\] Attachment\[([^,\]]*), ([^,\]]*), (\d+)\] "
                     r"Status\[(\w+)\] Port\[([^\]]*)\]")
_STORE = re.compile(r"<StoreItem> Request\[\d+\] store '[^']*' \[(\d+)\] by '([^']*)'")
_ZONES = (("monitored", True, re.compile(r"^Entered Monitored Space$")), ("monitored", False, re.compile(r"^Exited Monitored Space$")),
          ("armistice", True, re.compile(r"^Entering Armistice Zone")), ("armistice", False, re.compile(r"^Leaving Armistice Zone")),
          ("jurisdiction", None, re.compile(r"^Entered (.+) Jurisdiction$")))
# FPS (docs/FPS_CONTRACT.md): injury notices, restricted areas, crimes, med bed heals, regeneration
_INJURY = re.compile(r"^(\w+) Injury Detected - (.+?) - Tier (\d+)")
_AREAS = (("private", True, "Entering Private Property"), ("private", False, "Leaving Private Property"),
          ("restricted", True, "Restricted Area"), ("restricted", False, "Leaving Restricted Area"))
_HEALED = (("head", "Head"), ("torso", "Torso"), ("leftArm", "Left arm"), ("rightArm", "Right arm"), ("leftLeg", "Left leg"), ("rightLeg", "Right leg"))
# Ship combat (docs/SHIPCOMBAT_CONTRACT.md): the "Vehicle Destroyed" line. Level 1 is disabled, level 2 destroyed
_DESTROYED = re.compile(r"Vehicle '[^']*' \[(\d+)\] class '([^']*)' \(owner (.*?)(?: \[\d+\])?, driver (.*?)(?: \[\d+\])?\) destroyed: "
                        r".*?reason \[([^\]]*)\] level \[(\d+)\] -> \[(\d+)\].*?killer '([^']*)'")
_NPC_CLASS = re.compile(r"_PU_AI|_AI(?:_|$)")
_AI_TAIL = re.compile(r"_(?:(?:PU|EA)_)?AI(?:_.*)?$")
_NPC_KILLER = re.compile(r"_PU_|_AI_|^(?:PU|AI)_|_\d{6,}$")       # an NPC or an entity, not a player's handle
_MEDBED_ACTOR = re.compile(r"Actor: ([^\s(]+)")
_REGEN_TAG = "Adding non kept item [CSCActorCorpseUtils::PopulateItemPortForItemRecoveryEntitlement]"
_KEPT = re.compile(r"KeptId: '(\d+)'")
# firearms by class name, only for when the game's item facts are not (yet) there
_FIREARM = re.compile(r"_(rifle|smg|pistol|shotgun|sniper|lmg|hmg|launcher|glauncher|railgun)_", re.I)
_HAND = "weapon_attach_hand_right"
_LOAD = re.compile(r"Loading GameModeRecord='(\w+)'")
# server / connection facts (docs/GAMELOG.md "Server")
_BUILD = re.compile(r'^<[^>]+> BackupNameAttachment="\s*(?:\w+ )?Build\((\d+)\)')
_BUILT = re.compile(r"^<[^>]+> Built on (.+?)\s*$")
_ENVIRON = re.compile(r"\[Trace\] Environment:\s+(\S+)")
_ENVSESS = re.compile(r"\[Trace\] @env_session:\s+'([^']+)'")
_JOIN = re.compile(r"<Join PU> address\[([\d.]+)\] port\[(\d+)\] shard\[([^\]]+)\](?: locationId\[(\d+)\])?")
_SHARDID = re.compile(r"<Update Shard Id> New Shard Id: (\S+?)\.(?:\s|$)")
_SHARD = re.compile(r"^([a-z]+)_([a-z]+\d)([a-z]?)_(\d+)_(\d+)$")
# money (docs/INDUSTRY_CONTRACT.md A): only the item, quantity and result are taken; the player id, shop id and kiosk id stay behind
_SHOPBUY = re.compile(r"itemName\[([^\]]*)\] quantity\[(\d+)\]")
_SHOPRESULT = re.compile(r"result\[(\w+)\]")
_CAUSE, _REASON, _FRAME, _UPTIME = (re.compile(p) for p in (r"cause=(\d+)", r'reason="([^"]*)"', r"frame=(\d+)", r"uptime_secs=([\d.]+)"))
_HOST, _MAP = re.compile(r'hostType="(\w+)"'), re.compile(r'map="([^"]*)"')
# region code letters -> a readable name. These are GUESSES from the code (the log gives only the code), shown as such.
REGIONS = {"use": "US East", "usw": "US West", "euw": "Europe West", "euc": "Europe Central", "eun": "Europe North",
           "apse": "Asia Pacific South-East", "apne": "Asia Pacific North-East", "aps": "Asia Pacific South", "sae": "South America",
           "cac": "Canada", "afs": "Africa South", "mes": "Middle East"}
MAX_DISCONNECTS = 5
_DRIVER = re.compile(r"ClearDriver: Local client node \[\d+\] releasing control token for '([^']+)'")
# how a connection ended (docs/GAMELOG.md "Dropped connections"): the log's cause number; "normal" is a logout the player asked for. The
# split into normal / dropped is OUR reading of those numbers; the log's own reason text is always kept next to it.
NORMAL_CAUSES = {"30016"}


def ship_class(name):
    """'AEGS_Gladius_967467874913' -> 'AEGS_Gladius' (the trailing number is the entity id)."""
    return re.sub(r"_\d{6,}$", "", name or "") or None


_SEAT = re.compile(r"^([A-Za-z0-9]+_.+?)_SCItem_Seat")


def seat_vehicle(fields):
    """The vehicle class named by the seat the player sits in (telemetry 6.2.3, e.g. 'TMBL_Cyclone_SCItem_Seat_Driver_983224208827' -> 'TMBL_Cyclone'), or None.
    Ground vehicles (Cyclone, Ursa) send no vehicle block at all, so this is the only place their class shows. It is an inference from the seat's name,
    used only for the maker colours, the Hangar and the Server card; whether the player is "in a ship" (the Flight tab, the HUD layout) is unchanged."""
    seat = (fields or {}).get("6.2.3")
    m = _SEAT.match(seat) if isinstance(seat, str) else None
    return m.group(1) if m else None


def ship_words(cls):
    """'AEGS_Vanguard_Harbinger' -> 'Vanguard Harbinger': a ship class without its maker code."""
    parts = [p for p in cls.split("_") if p]
    return " ".join(parts[1:] or parts)


def end_kind(cause, reason=None):
    """'normal' (the player asked to leave), 'lost' (the log shows no disconnect line at all: a crash or a closed game) or 'dropped'
    (the game or server ended it: Nub destroyed, player inactive, duplicate login, server restart ...)."""
    if cause is None and not reason:
        return "lost"
    return "normal" if str(cause) in NORMAL_CAUSES else "dropped"
_RULES =re.compile(r'<Channel Connection Complete> .*?gamerules="(\w+)"')

# tags seen in [Missions] lines that are known noise or handled elsewhere
_QUIET = ("UpdateNotificationItem", "CMissionLogEntry", "CommsNotifications", "SHUDEvent_OnCommsNotification",
          "CObjectiveMarkerComponent", "GenerateLocationProperty", "AddToPlayerDataBank", "ATC_Reset",
          "Subsumption", "SHUDEvent_OnNotification", "CContractGenerator", "CLocalMissionPhaseMarker",
          "SpawnCommsEntity", "LocalPlayerNotifications", "Comms Bindings", "CSCPlayerMissionLog", "CSCItem", "ObjectiveUpserted", "MissionEnded", "EndMission", "PlayerLeft")
# loadout: ports that hold one item at a time, ports worth showing, and the burst size that means "full respawn"
_SINGLE = re.compile(r"^(Armor_|backpack$|wep_|utility_attach|medPen_attach|oxyPen_attach|grenade_attach|magazine_attach_\d|Body_ItemPort$)")
_SHOW = re.compile(r"^(Armor_|backpack$|wep_|utility_attach|medPen_attach|oxyPen_attach|grenade_attach)")
_ORDER = ("Armor_Helmet", "Armor_Torso", "Armor_Arms", "Armor_Legs", "Armor_Undersuit", "backpack", "wep_sidearm", "wep_")
RESYNC_MIN = 15
KNOWN_END = {"Complete": "completed", "Fail": "failed", "Abandon": "abandoned"}


def parse_shard(shard):
    """'pub_euw1b_13165946_440' -> {env, region_code ('euw1'), zone ('b'), build, number, region_name (a guess)} or None."""
    m = _SHARD.match(shard) if isinstance(shard, str) else None
    if not m:
        return None
    env, loc, zone, build, num = m.groups()
    letters = re.sub(r"\d+$", "", loc)
    return {"env": env, "region_code": loc, "zone": zone, "build": build, "number": int(num), "region_name": REGIONS.get(letters)}


def _order(port):
    for i, p in enumerate(_ORDER):
        if port.startswith(p):
            return i
    return len(_ORDER)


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
        self.more = False       # True when the last poll stopped at READ_MAX with data still unread

    def _open_notif(self):
        c = self.cur
        return c is not None and "<SHUDEvent_OnNotification> Added notification" in c and "to queue" not in c

    def _line(self, line, out):
        if self._open_notif():                  # notification text spans lines; every part is timestamped
            if len(self.cur) < MAX_NOTIF:
                self.cur += "\n" + _TS_PREFIX.sub("", line, 1)
                return
            out.append(self.cur)                # it never closed (format change?): give up on it, do not eat the log
            self.cur = None
        if _TS.match(line):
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
                data = f.read(READ_MAX)         # a long session's log is large: take it in pieces
                self.offset += len(data)
                self.more = self.offset < size
        except OSError:
            self.more = False
            return [], False
        data = self.buf + data
        parts = data.split(b"\n")
        self.buf = parts.pop()                  # incomplete last line waits for its newline
        for raw in parts:
            self._line(raw.decode("utf-8", "replace").rstrip("\r"), out)
        if self.cur is not None and not self._open_notif() and not self.buf and not self.more:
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
    if "BackupNameAttachment" in entry[:60]:
        mm = _BUILD.match(entry)
        if mm:
            return {"kind": "header", "t": t, "build": mm.group(1)}
    elif "Built on " in entry[:60]:
        mm = _BUILT.match(entry)
        if mm:
            return {"kind": "header", "t": t, "built": mm.group(1)}
    elif "[Trace]" in entry[:60]:
        mm = _ENVIRON.search(entry)
        if mm:
            return {"kind": "header", "t": t, "environment": mm.group(1)}
        mm = _ENVSESS.search(entry)
        if mm:
            return {"kind": "header", "t": t, "env_session": mm.group(1)}
    tm = _TAG.match(entry)
    tag = tm.group(1) if tm else None
    if tag is None:
        return None
    if tag == "Join PU":
        mm = _JOIN.search(entry)
        return {"kind": "join", "t": t, "address": mm.group(1), "port": int(mm.group(2)), "shard": mm.group(3)} if mm else None
    if tag == "Vehicle Control Flow":
        mm = _DRIVER.search(entry)
        return {"kind": "ship_left", "t": t, "cls": ship_class(mm.group(1))} if mm else None
    if tag == "Update Shard Id":
        mm = _SHARDID.search(entry)
        return {"kind": "shard", "t": t, "shard": mm.group(1)} if mm else None
    if tag == "Channel Disconnected":
        host = _HOST.search(entry)
        if not host or host.group(1) != "Replicant":               # the same connection is logged twice (GameClient + Replicant): keep one
            return None
        g = lambda rx: (rx.search(entry) or [None, None])[1]            # noqa: E731
        up, fr = g(_UPTIME), g(_FRAME)
        mm = _RULES.search(entry) or re.search(r'gamerules="(\w+)"', entry)
        return {"kind": "disconnect", "t": t, "cause": g(_CAUSE), "reason": g(_REASON), "map": g(_MAP),
                "gamerules": mm.group(1) if mm else None, "uptime": float(up) if up else None, "frames": int(fr) if fr else None}
    if tag == "Channel Connection Complete":
        mm = _RULES.search(entry)
        if mm and 'hostType="Replicant"' in entry:
            nick = _NICK.search(entry)
            return {"kind": "menu" if mm.group(1) == "SC_Frontend" else "game", "t": t,
                    "player": nick.group(1) if nick else None}
        return None
    if tag == "AttachmentReceived":
        mm = _ATTACH.search(entry)
        return {"kind": "attach", "t": t, "player": mm.group(1), "cls": mm.group(3), "id": mm.group(4),
                "status": mm.group(5), "port": mm.group(6)} if mm else None
    if tag == "MED BED HEAL":
        parts = [name for key, name in _HEALED if re.search(r"\b%s: true\b" % key, entry)]
        mm = _MEDBED_ACTOR.search(entry)
        return {"kind": "medbed", "t": t, "parts": parts, "actor": mm.group(1) if mm else None} if parts and "Success" in entry else None
    if tag == _REGEN_TAG:
        mm = _KEPT.search(entry)
        return {"kind": "regen", "t": t, "id": mm.group(1)} if mm else None
    if tag == "Vehicle Destroyed":
        mm = _DESTROYED.search(entry)
        if not mm:
            return None
        vid, cls, owner, driver, reason, was, level, killer = mm.groups()
        return {"kind": "destroyed", "t": t, "id": vid, "cls": ship_class(cls), "owner": owner, "driver": driver,
                "reason": reason, "was": int(was), "level": int(level), "killer": killer}
    if tag.endswith("::SendShopBuyRequest"):
        mm = _SHOPBUY.search(entry)
        return {"kind": "shop_buy", "t": t, "item": mm.group(1), "quantity": int(mm.group(2))} if mm else None
    if tag.endswith("::RmShopFlowResponse"):
        mm = _SHOPRESULT.search(entry)
        return {"kind": "shop_failed", "t": t} if mm and mm.group(1) != "Success" else None
    if tag.endswith("::SendCommoditySellRequest"):
        return {"kind": "sold", "t": t}
    if tag.endswith("::SendCommodityBuyRequest"):
        return {"kind": "bought", "t": t}
    if tag == "StoreItem":
        mm = _STORE.search(entry)
        return {"kind": "store", "t": t, "id": mm.group(1), "player": mm.group(2)} if mm else None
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
        for what, val, rx in _ZONES:
            zm = rx.match(text)
            if zm:
                return {"kind": "zone", "t": t, "what": what, "value": zm.group(1) if val is None else val, "text": text}
        im = _INJURY.match(text)
        if im:
            return {"kind": "injury", "t": t, "severity": im.group(1), "part": im.group(2), "tier": int(im.group(3))}
        if text.startswith("Crime Committed:"):
            return {"kind": "crime", "t": t, "text": text}
        for what, entered, prefix in _AREAS:
            if text.startswith(prefix):
                if "relocated" in text:                     # "Restricted Area: ... you've been relocated": you were just put outside it
                    entered = False
                return {"kind": "area", "t": t, "what": what, "entered": entered, "text": text}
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
    if tag.startswith("CLocalMissionPhaseMarker"):           # an objective marker: it names the accepted contract's definition
        mm = _DEF.search(entry)
        if mm:
            return {"kind": "mission_def", "t": t, "mission_id": mm.group(1), "def": mm.group(2).lower()} if mm.group(2) != ZERO_ID else None
        return {"kind": "unknown_tag", "t": t, "tag": tag, "raw": entry[:300]} if "::CreateMarker" in tag else None      # a patch changed the line: say so in the log
    if "[Missions]" in entry and not tag.startswith(_QUIET):
        return {"kind": "unknown_tag", "t": t, "tag": tag, "raw": entry[:300]}
    return None


# --------------------------------------------------------------- tracker
def standard_from(kit, now):
    """The kit as a saved standard loadout (docs/FPS2_CONTRACT.md 1), or None when no kit is known."""
    if not kit.get("known"):
        return None
    weapons = list(kit["weapons"])
    hand = kit.get("hand")
    if hand and all(w["cls"] != hand["cls"] for w in weapons):
        weapons.append(hand)
    return {"weapons": [{"cls": w["cls"], "name": w["name"], "mags": w["spare"]} for w in weapons],
            "medpens": kit["medpens"], "oxypens": kit["oxypens"], "grenades": kit["grenades"], "t": now}


def kit_missing(standard, kit, weapon_of):
    """What `kit` has less of than `standard`: [{"what", "have", "want"}]. weapon_of(cls) -> {"name", "spare"} for the kit now."""
    out = [{"what": what, "have": kit[key], "want": standard[key]}
           for what, key in (("Med pens", "medpens"), ("Grenades", "grenades"), ("Oxy pens", "oxypens")) if kit[key] < standard[key]]
    have = [w["cls"] for w in kit["weapons"]]
    if kit.get("hand") and kit["hand"]["cls"] not in have:
        have.append(kit["hand"]["cls"])
    mags = {}                                              # magazines are counted per class, so two of one weapon share them
    for w in standard["weapons"]:
        now = weapon_of(w["cls"])
        name = now["name"] if now["name"] != w["cls"] else w["name"]
        if w["cls"] in have:
            have.remove(w["cls"])
        else:
            out.append({"what": name, "have": 0, "want": 1})
        want = max(w["mags"], mags.get(w["cls"], (None, 0, 0))[2])
        mags[w["cls"]] = (name, now["spare"], want)
    out += [{"what": name + " magazines", "have": spare, "want": want} for name, spare, want in mags.values() if spare < want]
    return out


def _standard(s):
    """loadout.json made safe. Raises when it is not the shape we write."""
    return {"weapons": [{"cls": str(w["cls"]), "name": str(w["name"]), "mags": int(w["mags"])} for w in s["weapons"]],
            "medpens": int(s["medpens"]), "oxypens": int(s["oxypens"]), "grenades": int(s["grenades"]), "t": float(s["t"])}


def standard_file(path):
    """The saved standard loadout, as a store.JsonFile."""
    return store.JsonFile(path, _standard)


def write_standard(file, standard):
    """Save the standard loadout; None forgets it."""
    try:
        file.save(standard) if standard is not None else file.remove()
    except OSError:
        log.exception("the standard loadout could not be saved")


class GameTracker:
    """Pure state machine. handle(event, hist) returns a list of log lines to record."""

    def __init__(self):
        self.missions = {}
        self.finished = deque(maxlen=KEEP_FINISHED)   # mission ids, oldest first
        self.session = None                           # "menu" | "game" | None
        self.zone = {}                                # from HUD notifications only; unknown until the first one
        self.session_t = None                         # when the current in-game session started
        self.feed = deque(maxlen=100)                  # mission start/end lines for the Activity card
        self.player = None                            # local nickname, only used to filter; never published
        self.items = {}                               # entity id -> {"port", "cls"}: what the player has attached
        self.helmet_id = None                         # the entity last seen on Armor_Helmet: when the game moves it to a hand port the helmet is off
        self._grp = {"t": None, "items": {}}          # attachments arriving in the same instant
        self._resynced = False
        self.server = self._new_server()                  # what the log says about the build, shard and connection
        self.conn = None                                  # the connection to a server that is open right now (see shard history)
        self.closed = []                                  # finished connections not yet handed to the shard history
        self.last_place = None                            # {"text", "t"}: the last place the telemetry reported (`note_place`)
        self.last_ship = None                             # {"cls", "t"}: the last ship the player piloted, noted from the telemetry (`note_ship`)
        self.last_t = None                                # time of the newest event seen
        self.injuries = {}                                # body part: {"part", "severity", "tier", "t"}
        self.cleared_t = 0.0                              # when the player last pressed Clear: older notices in a replayed log stay gone
        self.home = {}                                    # entity id: the carry port an item left for the right hand
        self.hand_id = None                               # the entity last attached to the right hand
        self.area_seq = self.crime_seq = 0                # never reset: readers tell new events by the number
        self.areas, self.area, self.crime = set(), None, None
        self.standard = None                              # the saved standard loadout (POST /api/fps), else None
        self.spawn_seq = 0                                # rises when the fresh loadout after a regeneration arrives; never reset
        self._respawning = False                          # our regeneration was logged and its loadout has not arrived yet
        self.industry = Industry()                        # hauling, ledger, refinery; run() hands in the saved one
        self.defs = {}                                    # mission id: contract definition id, from markers that came before the mission
        self.fight_seq = 0                                # rises with each live fight event; never reset
        self.my_ship = None                               # entity id of the ship the player piloted last (`note_vehicle`)
        self._reset_fight()

    def _reset_fight(self):
        self.tally = {"kills": 0, "pvp_kills": 0, "disabled": 0, "losses": 0}
        self.counted = {}                                 # vehicle id: the kinds already counted for it
        self.fight_last = None                            # the newest live event; may hold a player's name: memory only

    @staticmethod
    def _new_server(keep=None):
        s = {"build": None, "built": None, "environment": None, "env_session": None, "shard": None, "address": None, "port": None,
             "joined_at": None, "connected": False, "disconnects": []}
        for k in ("build", "built", "environment", "env_session"):          # the header lines arrive around "Log started": keep them
            if keep and keep.get(k):
                s[k] = keep[k]
        return s

    def _get(self, mid, t):
        m = self.missions.get(mid)
        if m is None:
            m = self.missions[mid] = {"id": mid, "title": None, "def": self.defs.get(mid), "rep": None, "flags": [], "objectives": {},
                                      "status": "active", "accepted_at": t, "ended_at": None, "end_raw": None}
        return m

    def _finish(self, m, status, t):
        m["status"], m["ended_at"] = status, t
        self.finished.append(m["id"])
        keep = set(self.finished)
        for k in [k for k, v in self.missions.items() if v["status"] != "active" and k not in keep]:
            del self.missions[k]

    def _clear_active(self, t):
        self.industry.park()
        for m in list(self.missions.values()):        # _finish() drops old missions from the dict
            if m["status"] == "active":
                self._finish(m, "cleared_by_logout", t)
                self.feed.append({"t": t, "kind": "cleared", "mission_id": m["id"], "title": m["title"]})

    def _obj(self, m, oid):
        return m["objectives"].setdefault(oid, {"id": oid, "text": None, "state": "inprogress", "hidden": False})

    def _close_conn(self, t, cause=None, reason=None, uptime=None, avg_fps=None):
        """The open connection ended: file it. No address is kept (privacy): only the shard, times, how it ended, and the last
        ship and area the log mentioned."""
        c, self.conn = self.conn, None
        if not c or not c.get("shard"):
            return
        menu_at = c.pop("menu_at", None)                   # the game went back to the menu while still on this server
        lost = cause is None and not reason
        left = menu_at if lost and menu_at is not None else t if t is not None else self.last_t
        ship = self.last_ship["cls"] if self.last_ship and (self.last_ship["t"] or 0) >= (c["joined_at"] or 0) else None
        area = c.pop("area", None) if "area" in c else self.zone.get("jurisdiction")
        place = self.last_place["text"] if self.last_place and (self.last_place["t"] or 0) >= (c["joined_at"] or 0) else None
        c.update(left_at=left, cause=cause, reason=reason, kind=end_kind(cause, reason), uptime=uptime, avg_fps=avg_fps,
                 ship=ship, area=area, place=place, menu=bool(lost and menu_at is not None))
        c["id"] = "%s@%d" % (c["shard"], int(c["joined_at"] or 0))
        self.closed.append(c)

    def note_ship(self, cls, t):
        """The ship the player is piloting now, or piloted last, at time `t` (epoch seconds), from the telemetry (cockpit/hangar.py). A connection
        keeps it only if `t` is not older than the join."""
        if cls and isinstance(t, (int, float)):
            self.last_ship = {"cls": cls, "t": t}

    def note_vehicle(self, fields):
        """Remember the entity id of the ship the player pilots (telemetry 3.2.1 'AEGS_Sabre_123456', 6.2.2 = 1): the log's destroy line
        names no driver, so this is how a lost ship is known to be the player's."""
        name = (fields or {}).get("3.2.1")
        m = re.search(r"_(\d{6,})$", name) if isinstance(name, str) else None
        if m and fields.get("6.2.2") == 1:
            self.my_ship = m.group(1)

    def note_place(self, text, t):
        """The place the telemetry reports now (cockpit/place.py), at time `t`. Empty text keeps the last one: a menu or loading screen sends no location."""
        if text and isinstance(t, (int, float)):
            self.last_place = {"text": text, "t": t}

    def drain_closed(self):
        out, self.closed = self.closed, []
        return out

    def finish(self):
        """The log ended (replay of an old file done, or a new log began) while a connection was still open: it was lost, not logged."""
        self._close_conn(self.last_t)

    def handle(self, ev, hist=False):
        k, t, out = ev["kind"], ev.get("t"), []
        mid = ev.get("mission_id")
        if t is not None and k not in ("log_started", "log_reset") and (self.last_t is None or t > self.last_t):    # a new log's own time says nothing about when the old one ended
            self.last_t = t
        self.industry.handle(ev, hist)
        if ev.get("player"):
            self.player = ev["player"] if k in ("menu", "game") else self.player
        if k == "log_started" or k == "log_reset":
            self._close_conn(None)                    # a connection still open when a new log begins was cut short: the log has no end line
            self.last_ship = None
            self.last_place = None
            if k == "log_reset":
                self.last_t = None
            self._clear_active(t)
            self.session, self.zone, self.session_t = None, {}, None
            self._drop_items()
            self.injuries.clear()
            self._clear_area()
            self.crime = None
            self._respawning = False
            self._reset_fight()
            self.server = self._new_server(self.server if k == "log_started" else None)
        elif k == "header":
            for f in ("build", "built", "environment", "env_session"):
                if ev.get(f):
                    self.server[f] = ev[f]
        elif k == "join":
            sv = self.server
            if self.conn:                             # a new join with no disconnect line before it
                self._close_conn(self.last_t)
            sv.update(address=ev["address"], port=ev["port"], shard=ev["shard"], joined_at=t, connected=True)
            self.conn = {"shard": ev["shard"], "joined_at": t}
            self.zone = {}                            # the areas entered on the previous server say nothing about this one
            self._clear_area()
        elif k == "shard":
            self.server["shard"] = ev["shard"]
            if self.conn:
                self.conn["shard"] = ev["shard"]
        elif k == "ship_left":
            pass                                      # the ClearDriver line also fires for NPC ships: the telemetry's crew role says what the player piloted (note_ship)
        elif k == "disconnect":
            sv, up, fr = self.server, ev.get("uptime"), ev.get("frames")
            sv["disconnects"].append({"t": t, "cause": ev.get("cause"), "reason": ev.get("reason"), "gamerules": ev.get("gamerules"),
                                      "uptime": up, "avg_fps": round(fr / up, 1) if up and up > 1 and fr else None})
            del sv["disconnects"][:-MAX_DISCONNECTS]
            if ev.get("gamerules") != "SC_Frontend":              # leaving the menu's own local connection is not leaving the server
                sv["connected"] = False
                self._close_conn(t, ev.get("cause"), (ev.get("reason") or "")[:120] or None, up,
                                 sv["disconnects"][-1]["avg_fps"])
        elif k == "zone":
            self.zone[ev["what"]] = ev["value"]
            self.feed.append({"t": t, "kind": "zone", "text": ev["text"], "mission_id": None, "hist": hist})
        elif k == "menu":
            if self.conn and "menu_at" not in self.conn:      # back at the menu while still on a server (no disconnect line yet): keep what we knew
                self.conn["menu_at"] = t
                self.conn["area"] = self.zone.get("jurisdiction")
            if self.session != "menu":
                self.server["connected"] = False
                self._clear_active(t)
                self._drop_items()                    # loadout is rebuilt by the burst on the next spawn
                self.zone = {}
                self._clear_area()
            self.session = "menu"
        elif k == "game":
            if self.conn:                                 # joining logs a menu event first, then this: that menu was not a return to it
                self.conn.pop("menu_at", None)
                self.conn.pop("area", None)
            if self.session != "game":
                self.session_t = t
            self.session = "game"
        elif k == "attach":
            self._attach(ev, hist)
        elif k == "store":
            if not self.player or ev["player"] == self.player:
                gone = self.items.pop(ev["id"], None)
                if gone and gone["port"] in ("Armor_Torso", "Armor_Undersuit"):    # its magazines go with it, with no line of their own
                    for i in [i for i, v in self.items.items() if v["port"].startswith("magazine_attach_")]:
                        del self.items[i]
        elif k == "injury":
            if t and t <= self.cleared_t:
                return []
            self.injuries[ev["part"]] = {"part": ev["part"], "severity": ev["severity"], "tier": ev["tier"], "t": t}
        elif k == "medbed":
            if not self.player or not ev["actor"] or ev["actor"] == self.player:
                for part in ev["parts"]:
                    self.injuries.pop(part, None)
        elif k == "regen":
            if ev["id"] in self.items:                # the line also appears for other bodies: only our own items count
                self.injuries.clear()
                self._clear_area()
                self._respawning = True
        elif k == "destroyed":
            self._destroyed(ev, hist)
        elif k == "area":
            if ev["entered"]:
                self.areas.add(ev["what"])
            else:
                self.areas.discard(ev["what"])
            self._set_area(ev["text"] if ev["entered"] else "", t)
        elif k == "crime":
            self.crime_seq += 1
            self.crime = {"text": ev["text"], "seq": self.crime_seq, "t": t}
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
        elif k == "mission_def":                          # never makes a mission by itself; the first id stays
            m = self.missions.get(mid)
            if m:
                m["def"] = m["def"] or ev["def"]
            elif mid not in self.defs:
                self.defs[mid] = ev["def"]
                if len(self.defs) > KEEP_DEFS:
                    del self.defs[next(iter(self.defs))]
        elif k == "player_left":
            m = self.missions.get(mid)
            if m:
                m["left_at"] = t
        elif k == "unknown_tag":
            out.append(("unknown", t, "UNKNOWN TAG %s | %s" % (ev["tag"], ev["raw"])))
        return out

    def _attach(self, ev, hist=False):
        """Persistent attachments are the truth; 'local' ones are provisional placeholders."""
        if ev["status"] != "persistent" or (self.player and ev["player"] != self.player):
            return
        g = self._grp
        if g["t"] is None or ev["t"] is None or abs(ev["t"] - g["t"]) > 1.0:
            g["items"], self._resynced = {}, False
        g["t"] = ev["t"]
        item = {"port": ev["port"], "cls": ev["cls"]}
        g["items"][ev["id"]] = item
        if ev["port"] == _HAND:
            self.hand_id = ev["id"]
            old = self.items.get(ev["id"])
            if old and old["port"].startswith(("wep_", "utility_attach")):
                self.home[ev["id"]] = old["port"]
        if ev["port"] == "Armor_Helmet":
            self.helmet_id = ev["id"]
        if _SINGLE.match(ev["port"]):                 # one item per port: the newest replaces the old
            for i in [i for i, v in self.items.items() if v["port"] == ev["port"]]:
                del self.items[i]
        self.items[ev["id"]] = item
        if len(g["items"]) >= RESYNC_MIN and not self._resynced:
            self._resynced = True                     # a full spawn burst: drop anything it did not list
            self.items = dict(g["items"])
        # about 1-3 s after a regeneration a burst without the body can arrive: the new character is the one that has Body_ItemPort
        if self._respawning and self._resynced and any(v["port"] == "Body_ItemPort" for v in g["items"].values()):
            self._respawning = False
            if not hist:                              # replayed respawns are not news
                self.spawn_seq += 1

    def _destroyed(self, ev, hist):
        """Count a destroyed or disabled ship when it is mine (loss) or my doing (kill, disabled); other people's fights are ignored."""
        me, level = self.player, ev["level"]
        if not me or not ev["cls"] or level <= ev["was"] or level not in (1, 2):
            return
        mine = me in (ev["owner"], ev["driver"]) or ev["id"] == self.my_ship
        if mine:
            kind = "loss" if level == 2 else None             # a hit on my own ship is never my "disabled"
        else:
            kind = ("kill" if level == 2 else "disabled") if ev["killer"] == me else None
        done = self.counted.setdefault(ev["id"], set())
        if not kind or kind in done or (kind == "disabled" and "kill" in done):
            return
        npc = bool(_NPC_CLASS.search(ev["cls"]))
        by, reason = "", ev["reason"]
        if kind == "loss":
            killer = ev["killer"]
            npc = bool(_NPC_KILLER.search(killer))
            if not npc and killer not in (me, "", "unknown"):
                by = killer
            self.tally["losses"] += 1
        elif kind == "kill":
            if "disabled" in done:                            # the ship I disabled is now a kill
                self.tally["disabled"] -= 1
            self.tally["kills"] += 1
            self.tally["pvp_kills"] += not npc
        else:
            self.tally["disabled"] += 1
        done.add(kind)
        if not hist:                                          # replayed fights are counted but are not news
            self.fight_seq += 1
            self.fight_last = {"seq": self.fight_seq, "t": ev["t"], "kind": kind, "cls": _AI_TAIL.sub("", ev["cls"]),
                               "npc": npc, "by": by, "reason": reason}

    def fight(self, names=None):
        """snap["game"]["fight"] (docs/SHIPCOMBAT_CONTRACT.md). `names`: ShipNames.lookup (never blocks); without it, or without a match,
        the ship is named by the words of its class."""
        out = dict(self.tally)
        if self.fight_last:
            last = dict(self.fight_last)
            cls = last.pop("cls")
            hit = names([cls])["names"].get(cls) if names else None
            last["ship"] = hit["name"] if hit else ship_words(cls)
            out["last"] = last
        return out

    def _drop_items(self):
        self.items.clear()
        self.home.clear()
        self.hand_id = None

    def _set_area(self, text, t):
        state = "restricted" if "restricted" in self.areas else "private" if "private" in self.areas else ""
        self.area_seq += 1
        self.area = {"state": state, "text": text, "seq": self.area_seq, "t": t}

    def _clear_area(self):
        if self.areas:
            self.areas.clear()
            self._set_area("", self.last_t)

    def clear_injuries(self):
        self.injuries.clear()
        self.cleared_t = time.time()

    def cleared_before(self, t):
        """The injury list was emptied at `t`, learned only now (the file that says so was locked): the older ones go."""
        self.cleared_t = t
        self.injuries = {part: i for part, i in self.injuries.items() if not i["t"] or i["t"] > t}

    def save_loadout(self, facts=None):
        """Keep the current kit as the standard. False (and nothing changes) when no kit is known."""
        standard = standard_from(self.fps(facts)["kit"], time.time())
        if standard is None:
            return False
        self.standard = standard
        return True

    def _weapon(self, cls, facts, spares):
        f = facts.get(cls.lower()) or {}
        w = {"cls": cls, "name": f.get("name") or cls}
        for key in ("fire", "rpm", "mag"):
            if f.get(key):
                w[key] = f[key]
        base = cls.lower()
        if f.get("magcls"):
            w["spare"] = sum(1 for m in spares if m == f["magcls"])
        else:                                          # no facts: the magazine's name starts like the weapon's
            w["spare"] = sum(1 for m in spares if "_mag" in m and (base + "_").startswith(m.split("_mag")[0] + "_"))
        return w

    def _is_firearm(self, cls, facts):
        f = facts.get(cls.lower())
        if f and f.get("type"):
            return f["type"] == "WeaponPersonal" and bool(f.get("gun"))
        return bool(_FIREARM.search(cls))

    def fps(self, facts=None):
        """snap["game"]["fps"] (docs/FPS_CONTRACT.md). `facts`: {lowercase class: item facts} from cockpit/fpsitems.py; may be empty."""
        facts = facts or {}
        items = self.items
        ports = {v["port"] for v in items.values()}
        known = bool(ports & {"Body_ItemPort", "Armor_Undersuit"})
        of = lambda *p: [v["cls"] for v in items.values() if v["port"].startswith(p)]        # noqa: E731
        spares = [c.lower() for c in of("magazine_attach_")]
        carried = []
        for i, v in items.items():
            port = v["port"]
            if port == _HAND:
                port = self.home.get(i)
                if port in ports:                      # something else is in that holster now
                    continue
            if port and port.startswith("wep_") and self._is_firearm(v["cls"], facts):
                carried.append((port.startswith("wep_sidearm"), port, v["cls"]))
        held = items.get(self.hand_id)
        hand = self._weapon(held["cls"], facts, spares) if held and held["port"] == _HAND and self._is_firearm(held["cls"], facts) else None
        pens = [c.lower() for c in of("medPen_attach", "oxyPen_attach")]
        kit = {"known": known, "hand": hand, "weapons": [self._weapon(c, facts, spares) for _, _, c in sorted(carried)],
               "medpens": sum("healing" in c for c in pens), "oxypens": sum("oxygen" in c for c in pens), "grenades": len(of("grenade_attach"))}
        armor = None
        for port in ("Armor_Torso", "Armor_Undersuit"):      # the torso piece speaks for the set, else the undersuit
            f = next((facts[c.lower()] for c in of(port) if "reduction" in facts.get(c.lower(), {})), None)
            if f:
                armor = {"weight": f["sub"] if port == "Armor_Torso" and f.get("sub") in ("Light", "Medium", "Heavy") else "",
                         "reduction": f["reduction"], "tmin": f.get("tmin"), "tmax": f.get("tmax")}
                break
        out = {"injuries": sorted(self.injuries.values(), key=lambda x: x["t"] or 0), "kit": kit, "armor": armor, "spawn_seq": self.spawn_seq}
        if self.standard:
            out["standard"] = dict(self.standard, weapons=[dict(w) for w in self.standard["weapons"]])
            if known:
                out["missing"] = kit_missing(self.standard, kit, lambda c: self._weapon(c, facts, spares))
        if self.area:
            out["area"] = dict(self.area)
        if self.crime:
            out["crime"] = dict(self.crime)
        return out

    def summary(self):
        """Missions finished since this in-game session started (cleared-by-logout and unverified not counted)."""
        out = {"since": self.session_t, "completed": 0, "failed": 0, "abandoned": 0}
        for i in self.finished:
            m = self.missions.get(i)
            if m and m["status"] in out and m["ended_at"] and (self.session_t or 0) <= m["ended_at"]:
                out[m["status"]] += 1
        return out

    def helmet(self):
        """"on", "off" or None (not known). The game logs the helmet moving to a hand port when you take it off and back to Armor_Helmet when you put it on."""
        it = self.items.get(self.helmet_id) if self.helmet_id else None
        return None if not it else "on" if it["port"] == "Armor_Helmet" else "off"

    def loadout(self):
        rows = [dict(v, id=i) for i, v in self.items.items() if _SHOW.match(v["port"])]
        held, taken = self.items.get(self.hand_id), {r["port"] for r in rows}
        if held and held["port"] == _HAND and self.home.get(self.hand_id) not in taken | {None}:      # in your hand, still carried: listed where it came from
            rows.append(dict(held, id=self.hand_id, port=self.home[self.hand_id]))
        rows.sort(key=lambda r: (_order(r["port"]), r["port"]))
        return rows

    def snapshot(self, facts=None, names=None):
        def view(m):
            d = {k: v for k, v in m.items() if k != "objectives"}
            d["objectives"] = [dict(o) for o in m["objectives"].values()]        # copies: this thread changes them in place later
            return d
        active = sorted((m for m in self.missions.values() if m["status"] == "active"),
                        key=lambda m: m["accepted_at"] or 0)
        done = [self.missions[i] for i in reversed(self.finished) if i in self.missions]
        return {"session": self.session, "missions": [view(m) for m in active + done],
                "feed": list(self.feed), "loadout": self.loadout(), "helmet": self.helmet(),
                "zone": dict(self.zone), "summary": self.summary(), "server": self.server_view(), "fps": self.fps(facts),
                "fight": self.fight(names), "industry": self.industry.view(names)}

    def server_view(self):
        sv = dict(self.server, disconnects=list(self.server["disconnects"]))
        info = parse_shard(sv["shard"])
        sv.update({k: info[k] for k in ("region_code", "zone", "number", "region_name")} if info else
                  {"region_code": None, "zone": None, "number": None, "region_name": None})
        return sv


# ------------------------------------------------------------- file logs
class _SideLog:
    """Append-only log with 1 MB rotation and one backup (store.append)."""

    def __init__(self, path):
        self.path = pathlib.Path(path) if path else None

    def write(self, t, text):
        if self.path:
            stamp = datetime.fromtimestamp(t or datetime.now().timestamp()).strftime("%Y-%m-%d %H:%M:%S")
            store.append(self.path, "%s | %s\n" % (stamp, text.replace("\n", " ")), MAX_BYTES)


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


def run(path, state, stop: threading.Event, log_dir=None, game_dir=None, history=None, pilot=None, where=None,
        facts=None, clear=None, fake=None, cleared_file=None, loadout=None, loadout_file=None, names=None, fake_fight=None, industry=None):
    """Thread body: tail Game.log, keep state.game up to date.

    path: an explicit Game.log (--game-log), else None. game_dir: optional callable returning the game folder
    currently in use (it can change while running, from the setup form); common install folders are the fallback.
    pilot: optional callable returning (ship class, epoch seconds) of the ship the player is piloting or piloted last (cockpit/hangar.py).
    history: a shards.ShardHistory (finished connections are added to it; the old logs in logbackups are read once in the
    background); None keeps a memory-only one.
    facts: optional callable returning the item facts read so far (cockpit/fpsitems.py; never blocks). clear: optional threading.Event,
    set to empty the injury list (POST /api/fps). fake: optional object whose view() replaces the fps block (--mock). loadout: optional
    queue.SimpleQueue of "save" / "clear" requests for the standard loadout, which is kept in loadout_file. names: optional ShipNames.lookup
    for the ship in the fight block. fake_fight: optional object whose view() replaces the fight block (--mock). industry: the
    cockpit/industry.py Industry that POST /api/industry changes (--mock hands in a fixed sample)."""
    from . import shards
    history = history if history is not None else shards.ShardHistory(None)
    backfilled = set()
    missions_log = _SideLog(pathlib.Path(log_dir) / "missions.log" if log_dir else None)
    unknown_log = _SideLog(pathlib.Path(log_dir) / "unknown_events.log" if log_dir else None)
    tracker, tail, seen_tags, last = GameTracker(), None, set(), None
    cleared = store.JsonFile(cleared_file, float) if cleared_file else None       # one number: when the player last emptied the injury list
    kept = standard_file(loadout_file) if loadout_file is not None else None
    if industry is not None:
        tracker.industry = industry
    was = cleared.load(store.READ_TRIES) if cleared else None
    if was is not None:
        tracker.cleared_t = was
    if kept:
        tracker.standard = kept.load(store.READ_TRIES)
    live = False                                  # False while the initial replay of the file runs
    clear_unsaved, clear_next = False, 0.0        # the player emptied the list and the file does not say so yet; when to try again
    auto, errors = None, 0

    def publish(status, p):
        nonlocal last
        history.merge(tracker.drain_closed())
        d = tracker.snapshot(facts() if facts is not None else None, names)
        if fake_fight is not None:
            d["fight"] = fake_fight.view()
        if fake is not None:
            d["fps"] = fake.view()
            d["loadout"] = fake.loadout()
        d.update({"status": status, "path": str(p) if p else None, "shards": history.view(tracker.server_view())})
        key = repr(d)
        if key != last:
            last = key
            state.set_game(d)

    def locate():
        nonlocal auto
        if path:
            return pathlib.Path(path)
        d = game_dir() if game_dir else None
        if d and (pathlib.Path(d) / "Game.log").exists():
            return pathlib.Path(d) / "Game.log"
        if auto is None or not auto.exists():     # the drive scan is only repeated while nothing is found
            auto = find_game_log()
        return auto

    def apply_loadout():
        if kept and (kept.due() or (kept.blocked and loadout is not None and not loadout.empty())):
            tracker.standard = kept.load()
        if kept and kept.blocked:                 # a save or a clear waits until the saved one could be read
            return
        while loadout is not None and not loadout.empty():
            if loadout.get() == "clear":
                tracker.standard = None
            elif not tracker.save_loadout(facts() if facts is not None else None):
                continue
            if kept:
                write_standard(kept, tracker.standard)

    def sync_cleared():
        """Empty the injury list when the player asked, and keep the file and the list in step while the file is locked."""
        nonlocal clear_unsaved, clear_next
        if clear is not None and clear.is_set():
            clear.clear()
            tracker.clear_injuries()
            clear_unsaved, clear_next = cleared is not None, 0.0
        if clear_unsaved:
            if time.monotonic() < clear_next:
                return
            try:
                if cleared.blocked:
                    cleared.load()
                cleared.save(tracker.cleared_t)
                clear_unsaved = False
            except OSError:
                log.exception("the time the injuries were cleared could not be saved")
                clear_next = time.monotonic() + store.RETRY_SECS
        elif cleared and cleared.due():
            got = cleared.load()
            if got is not None:
                tracker.cleared_before(got)

    def money():
        snap, sv = state.snapshot(), tracker.server
        tracker.industry.sample(snap["fields"], snap["connected"], (sv["shard"], sv["joined_at"]))

    while not stop.is_set():
        wait = POLL
        try:
            sync_cleared()
            p = locate()
            if not p or not p.exists():
                apply_loadout()
                step = min(POLL, POLL_MISSING)
                for _ in range(max(1, round(POLL_MISSING / step))):      # the ledger and the refinery orders go on without the log
                    money()
                    publish("Game.log not found" + (": %s" % p if p else " (use --game-log PATH)"), p)
                    if stop.wait(step):
                        break
                continue
            back = p.parent / "logbackups"
            if back not in backfilled and back.is_dir():          # old logs: read once, in the background, read-only
                backfilled.add(back)
                threading.Thread(target=shards.backfill, args=(back, history, stop), daemon=True, name="shard-backfill").start()
            if tail is None or tail.path != p:
                if tail is not None:              # the game folder changed: what we knew belongs to the other log
                    tracker.handle({"kind": "log_reset", "t": None})
                tail, live = LogTail(p), False
            entries, reset = tail.poll()
            if reset:
                tracker.handle({"kind": "log_reset", "t": None})
                live = True
            for e in entries:
                try:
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
                except Exception as ex:           # one odd line must never stop missions for the session
                    log.exception("a game log line could not be read")
                    errors += 1
                    if errors <= 20:
                        private = ("<Vehicle Destroyed>", "UIProvider::", "ShoppingProvider::", "Awarded", "Fined", "Refinery", "SCU of")
                        what = "(line not kept: it holds player names, amounts or cargo)" if any(w in e for w in private) else "%s | %s" % (ex, e[:200])
                        unknown_log.write(None, "PARSER ERROR %s: %s" % (type(ex).__name__, what))
            if pilot is not None:                 # the last ship comes from the telemetry, not from the log (ClearDriver also fires for NPC ships)
                got = pilot()
                if got and got[0]:
                    tracker.note_ship(got[0], got[1])
            tracker.note_vehicle(state.snapshot()["fields"])
            if where is not None:                 # where the player is now, from the telemetry (shown on the connection record if it drops)
                tracker.note_place(where(), time.time())
            if tail.more:                         # still replaying a large file: keep going, publish at the end
                wait = 0
            else:
                live = True
                apply_loadout()                   # only once the log is read through: a half-replayed kit must not be saved
                money()
                publish("reading " + str(p), p)
        except Exception as ex:                   # keep the reader alive whatever happens
            log.exception("the game log reader hit an error and goes on")
            publish("Game.log reader error: %s" % type(ex).__name__, None)
            wait = POLL_MISSING
        stop.wait(wait)

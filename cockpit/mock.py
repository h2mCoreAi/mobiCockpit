"""Fake telemetry server so the UI can be developed and checked without the game.

Frames are shaped like the game's (same field numbers as `docs/TELEMETRY.md`) with invented values. Scenes:
  demo    on foot for 20 s, then flying for 40 s, repeating (the default)
  foot    on foot, healthy
  flight  seated as pilot, flying
  fight   on foot in an 80 s loop: two bursts of hits, health dropping and regenerating, the crime stat, oxygen leaking, a downed event (ACTOR_DOWNED)
          and a respawn, the pause menu, breathable air off for a few seconds and the intoxication steps: everything the On foot visor reacts to
  alerts  25 s flying with a missile warning, a hit warning and critical oxygen, then 15 s on EVA with no breathable
          air (that alert only applies out of a seat), repeating: everything that should flash, sound or show a
          banner, for checking alerts without having to get shot at
Zero and false values are left out, as the game does (proto3).
"""
import math
import time
from concurrent import futures

import grpc

from . import actions, gamelog, industry
from .wire import encode

SCENES = ("demo", "foot", "flight", "alerts", "ground", "fight", "bare", "deck")      # bare: on foot with nothing worn or carried; deck: everything the Deck reacts to, in 60 s
SHIP = "AEGS_Gladius_1234567890123"


class FakeFps:
    """What --mock shows as snap["game"]["fps"] (docs/FPS_CONTRACT.md): one injury, a kit, armor and a saved standard loadout that the kit is short of, so the page and HUD can be checked."""

    def __init__(self, scene="foot"):
        self.t, self.bare = time.time(), scene == "bare"
        self.injuries = [{"part": "Left arm", "severity": "Severe", "tier": 1, "t": self.t}, {"part": "Right leg", "severity": "Moderate", "tier": 2, "t": self.t}]
        self.standard = dict(gamelog.standard_from(self._kit(), self.t), medpens=3)      # two med pens short

    def save(self):
        self.standard = gamelog.standard_from(self._kit(), time.time())

    def forget(self):
        self.standard = None

    def clear(self):
        self.injuries = []

    def _kit(self):
        if self.bare:
            return {"known": True, "hand": None, "weapons": [], "medpens": 0, "oxypens": 0, "grenades": 0}
        rifle = {"cls": "behr_rifle_ballistic_01", "name": "P4-AR", "fire": ["Rapid", "Single"], "rpm": 810, "mag": 40, "spare": 4}
        pistol = {"cls": "klwe_pistol_energy_01", "name": "Arclight", "fire": ["Burst", "Single"], "rpm": 700, "mag": 60, "spare": 1}
        return {"known": True, "hand": None, "weapons": [rifle, pistol], "medpens": 1, "oxypens": 1, "grenades": 2}

    def loadout(self):
        if self.bare:
            return []
        worn = (("Armor_Helmet", "demo_heavy_helmet_01"), ("Armor_Torso", "demo_heavy_core_01"), ("Armor_Arms", "demo_heavy_arms_01"),
                ("Armor_Undersuit", "demo_undersuit_01"), ("backpack", "demo_backpack_01"),
                ("wep_sidearm", "demo_pistol_01"), ("wep_stocked_2", "demo_rifle_01"), ("wep_stocked_3", "demo_rifle_02"))          # no legs: an empty slot to see
        return [{"port": p, "cls": c, "id": str(n)} for n, (p, c) in enumerate(worn)]

    def view(self):
        kit, standard = self._kit(), self.standard
        out = {"injuries": list(self.injuries), "kit": kit, "spawn_seq": 0,
               "armor": {"weight": "Medium", "reduction": 0.3, "tmin": -70, "tmax": 100},
               "area": {"state": "", "text": "", "seq": 0, "t": self.t}}
        if self.bare:
            out["armor"] = None
            return out
        if standard:
            spares = {w["cls"]: w for w in kit["weapons"]}
            out["standard"] = standard
            out["missing"] = gamelog.kit_missing(standard, kit, lambda c: spares.get(c, {"name": c, "spare": 0}))
        return out


FIGHT_EVENTS = ((10.0, "kill", "Gladius", True), (30.0, "kill", "Arrow", True), (50.0, "disabled", "Cutlass Black", True),
                (70.0, "kill", "Hornet F7C", False))      # (second, kind, ship, npc)


class FakeFight:
    """What --mock shows as snap["game"]["fight"] (docs/SHIPCOMBAT_CONTRACT.md): in the flight scene three kills and one disabled ship, once
    each, over the first 70 s; no events in the other scenes."""

    def __init__(self, scene="flight"):
        self.scene, self.t0 = scene, time.time()

    def view(self, now=None):
        dt = (time.time() if now is None else now) - self.t0
        done = [e for e in FIGHT_EVENTS if e[0] <= dt] if self.scene == "flight" else []
        out = {"kills": sum(e[1] == "kill" for e in done), "pvp_kills": sum(e[1] == "kill" and not e[3] for e in done),
               "disabled": sum(e[1] == "disabled" for e in done), "losses": 0}
        if done:
            at, kind, ship, npc = done[-1]
            out["last"] = {"seq": len(done), "t": self.t0 + at, "kind": kind, "ship": ship, "npc": npc, "by": "", "reason": "Combat"}
        return out


def fake_industry(now=None):
    """What --mock shows as snap["game"]["industry"] (docs/INDUSTRY_CONTRACT.md A): two drop-offs, a few ledger rows and one refinery order.
    It has no file and ignores the telemetry and Game.log."""
    now = time.time() if now is None else now
    out = industry.Industry(None)
    out.fed = False
    out.haul = {("mock-1", "a"): {"dest": "HUR-L1 Green Glade Station", "what": "Pressurized Ice", "done": 0, "total": 11},
                ("mock-1", "b"): {"dest": "HUR-L1 Green Glade Station", "what": "Processed Food", "done": 4, "total": 25},
                ("mock-2", "a"): {"dest": "Seraphim Station", "what": "Construction Salvage", "done": 0, "total": 32}}
    out.since, out.online_s, out.net = now - 3600, 3600.0, 96250
    out.rows = [{"t": now - ago, "amount": amount, "kind": kind, "what": what, "cls": None, "qty": None} for ago, amount, kind, what in
                ((120, 41500, "contract", "Small Cargo Haul"), (600, -2000, "fine", "Fine"), (1500, 68000, "sold", "commodity"),
                 (2400, -11250, "bought", "commodity"))]
    out.add_order("Quantanium run", "HUR-L1 Green Glade Station", 42)
    return out


def mining_view():
    """What --mock answers on GET /api/mining (docs/INDUSTRY_CONTRACT.md B): invented odds."""
    ores = [{"name": "Quantanium", "kind": "ship", "instability": 900.0, "resistance": 0.9, "places": [{"place": "Aberdeen", "chance": 0.12}]},
            {"name": "Hadanite", "kind": "fps", "instability": None, "resistance": None, "places": [{"place": "Aberdeen", "chance": 0.3}]}]
    return {"state": "ready", "ores": ores,
            "places": [{"place": "Aberdeen", "ores": [{"name": o["name"], "kind": o["kind"], "chance": o["places"][0]["chance"]} for o in ores]}],
            "refining": [{"name": "Dinyx Solventation", "speed": "Very Slow", "cost": "Low", "yield": "High"}]}


# --mock's contracts: invented titles, ids and facts. (title, contract definition id, objective text)
MOCK_BOUNTY = ("Clear the Wreck Site", "11111111-1111-4111-8111-111111111111", "Eliminate the scavengers")
MOCK_HAUL = ("Off the Books Delivery", "22222222-2222-4222-8222-222222222222", "Deliver the cargo to Seraphim Station")
MOCK_PLAIN = ("Patrol the Shipping Lane", "33333333-3333-4333-8333-333333333333", "Investigate the beacons")      # no facts by id: the title only


def fake_missions(now=None):
    """What --mock --no-gamelog shows as snap["game"]["missions"]."""
    now = time.time() if now is None else now
    return [{"id": "mock-%d" % (n + 1), "title": title, "def": ident, "rep": None, "flags": [], "status": "active",
             "accepted_at": now - 600 + 60 * n, "ended_at": None, "end_raw": None,
             "objectives": [{"id": "a", "text": goal, "state": "inprogress", "hidden": False}]}
            for n, (title, ident, goal) in enumerate((MOCK_BOUNTY, MOCK_HAUL, MOCK_PLAIN))]


def _summary(mode, rep, cool, bp, rank, faction):
    return {"mode": mode, "items": [], "calc": 1, "n": 1, "rep": [rep, rep], "reps": 1, "cool": [cool, cool] if cool else None, "bp": bp,
            "rank": [rank] if rank else [], "factions": [faction]}


def contract_view(titles, ids=()):
    """What --mock answers on GET /api/contractinfo: made-up facts, no game files."""
    bounty = _summary("Flight", 350, 30, 1, "Contractor", "Demo Security")
    haul = _summary("Flight", 500, 60, 0, "Senior Contractor", "Demo Freight")
    info = {MOCK_BOUNTY[0]: bounty, MOCK_HAUL[0]: haul, MOCK_PLAIN[0]: dict(_summary(None, 100, None, 0, None, "Demo Security"), n=3, rep=[100, 300], reps=3)}
    exact = {MOCK_BOUNTY[1]: dict(bounty, blueprints=[{"chance": 0.25, "items": ["Demo Cooler", "Demo Shield"], "more": 3}], orders=[],
                                  after=[{"titles": ["Scout the Wreck Site", "Scan the Debris"], "more": 2, "repeat": False}, {"titles": ["Clear the Lane"], "more": 0, "repeat": True}],
                                  unlocks={"titles": ["Hunt the Salvage Boss"], "more": 0}, illegal=False, share=True, rank_rep=2000),
             MOCK_HAUL[1]: dict(haul, blueprints=[], orders=[{"name": "Processed Food", "min": 4, "max": 8, "unit": "SCU"},
                                                             {"name": "Demo Crate", "min": 2, "max": None, "unit": ""}],
                                after=[], unlocks={"titles": [], "more": 0}, illegal=True, share=False, rank_rep=9500)}
    return {"state": "ready", "message": "", "info": {t: info[t] for t in titles or () if t in info},
            "exact": {i: exact[i] for i in ids or () if i in exact}}


def _drop_zero(d):
    """proto3: defaults are not sent."""
    out = {}
    for k, v in d.items():
        if isinstance(v, dict):
            v = _drop_zero(v)
            if v:
                out[k] = v
        elif isinstance(v, list):
            out[k] = [_drop_zero(i) if isinstance(i, dict) else i for i in v]
        elif v not in (0, 0.0, False, "", None):
            out[k] = v
    return out


def _actor(t, seated, alerts):
    o2 = 8.0 if alerts else 94.0 - (t / 20) % 30
    return {
        1: {1: {1: 100.0 - 15 * (math.sin(t / 30) ** 2), 2: 100.0}, 2: {1: o2, 2: 100.0},
            3: {1: 62.0, 2: 100.0}, 4: {1: 41.0 if not alerts else 71.0, 2: 100.0}, 5: {1: 36.6 + 0.3 * math.sin(t / 9)},
            7: 72.0 + 10 * math.sin(t / 3), 8: 1.0, 9: 1.0},
        2: {1: 3 if seated else 1, 2: 1 if seated else 0, 4: 148250 + int(t) * 3 + (12500 * int(t // 30) if alerts else 0), 5: 2 if seated else 0,
            6: {1: [{1: "StantonSolarSystem", 2: "Stanton System"}, {1: "StantonStar", 2: "Stanton"}, {1: "Stanton2", 2: "Crusader"}, {1: "Stanton2_Seraphim", 2: "Seraphim Station"}],
                2: {1: "UEE", 2: "UEE Jurisdiction"}, 3: int(t // 45) % 2 == 0},
            7: _contract(t)},
        3: {1: 21.0 if not alerts else -180.0, 2: 0.0, 3: not alerts},
    }


FIGHT_PERIOD = 80.0
FIGHT_HITS = ((8.0, 18.0), (10.0, 20.0), (10.5, 16.0), (28.0, 30.0), (29.0, 25.0), (29.4, 22.0), (40.0, 60.0))      # (second, damage): the last one downs the player
FIGHT_DOWNED, FIGHT_RESPAWN = 40.0, 54.0


def _fight_health(tp):
    """Health at second tp of the loop: hits knock it down, it regenerates 3 per second starting 4 s after the last hit, 0 while downed, full again at the respawn."""
    if tp >= FIGHT_RESPAWN:
        return 100.0
    h, last = 100.0, -99.0
    for ts, dmg in FIGHT_HITS:
        if ts > tp:
            break
        if ts > last + 4:
            h = min(100.0, h + (ts - last - 4) * 3.0) if last > -90 else h
        h, last = max(0.0, h - dmg), ts
    if h > 0 and tp > last + 4:
        h = min(100.0, h + (tp - last - 4) * 3.0)
    return h


def _fight(t, msg):
    """The On foot visor's test scene: shapes `msg` (an on-foot frame) into a fight."""
    tp = t % FIGHT_PERIOD
    hp = _fight_health(tp)
    last_hit = max([ts for ts, _ in FIGHT_HITS if ts <= tp] or [-99.0])
    o2 = 100.0                                            # oxygen leaks from second 5 until the respawn refills it, then leaks again from second 56
    if 5 <= tp < FIGHT_RESPAWN:
        o2 = max(4.0, 100.0 - 2.4 * (tp - 5))
    elif tp >= 56:
        o2 = max(4.0, 100.0 - 4.0 * (tp - 56))
    v = msg[6][1]
    v[1] = {1: hp, 2: 100.0}
    v[2] = {1: o2, 2: 100.0}
    v[7] = 74.0 + 6 * math.sin(t / 3) + (46.0 if 0 <= tp - last_hit < 10 else 0.0)
    v[10] = 1 if 20 <= tp < 32 else 2 if 32 <= tp < 40 else 3 if 66 <= tp < 72 else 0
    st, env = msg[6][2], msg[6][3]
    st[6][3] = False                                      # not in an armistice zone
    st[8] = 2 if tp >= 12 else 0                          # CrimeStat
    env[3] = not (60 <= tp < 66)                          # the air turns bad for a few seconds
    msg[9][2] = 74 <= tp < 78                             # the pause menu opens
    if FIGHT_DOWNED <= tp < FIGHT_DOWNED + 0.25:
        msg[5] = {1: {1: 6}}                              # ACTOR_DOWNED
    elif FIGHT_RESPAWN <= tp < FIGHT_RESPAWN + 0.25:
        msg[5] = {1: {1: 5}}                              # ACTOR_RESPAWN


def _contract(t):
    """A tracked contract as the game sends it: the revision every frame, the details only at the start of each revision (here: the first second of every 90)."""
    rev = int(t // 90) + 1
    c = {1: rev}
    if t % 90 < 1:
        c[2] = {1: MOCK_HAUL[1], 2: MOCK_HAUL[0] + " [Flight] [500 Rep]", 3: "Demo Freight", 4: {1: MOCK_HAUL[2]},
                5: rev % 5, 6: 5, 7: int((time.time() + 1800) * 1000)}
    return c


def _game(t, alerts=False):
    return {1: 3, 3: "SC_Default", 5: {1: 59.0, 2: 16.9, 3: 6.2, 4: 7.4, 5: 9.1, 6: {1: 5800, 2: 8192},
                                          7: {1: (300.0 if alerts and t % 20 > 12 else 34.0) + 6 * math.sin(t / 5), 2: 0.4, 3: 480000, 4: 92000},
                                          8: {1: 27.5, 2: 33.0, 3: 41.0, 4: 2}, 10: "demo-shard-0001", 11: "pub-euw1b-9470"}}


def _ship(t, alerts):
    ann = {1: 1, 2: 1, 3: 1, 4: 1, 5: 2, 6: 2, 7: 1, 8: 1, 9: 3 if alerts else 1, 10: 5 if alerts else 1}
    boost = (t % 24) > 20
    return {2: {
        1: SHIP, 2: SHIP, 3: "Aegis Dynamics", 5: True, 6: {1: 2, 2: 2}, 7: ann,
        8: {1: {1: False, 2: 1},
            2: {1: {1: True, 2: True}, 2: {1: True, 2: True}, 3: {1: True}, 4: {1: True, 2: True}, 7: {1: True, 2: True},
                8: {1: True}},
            3: {1: 212.0 + 60 * math.sin(t / 7), 2: 0.09 if alerts else 0.82 - (t % 600) / 2000, 3: 0.64,
                4: {1: 1.0 + 1.6 * abs(math.sin(t / 5)), 2: 4.2},
                5: {1: boost, 3: 0.35 if boost else 0.9, 4: False},
                6: 4200.0 + 300 * math.sin(t / 11), 7: 1830.0 + 300 * math.sin(t / 11), 8: 12.0 * math.cos(t / 11),
                9: 0.71, 10: (t * 6) % 360}},
        9: {1: True, 2: True, 3: True, 4: True, 5: True, 7: True, 8: True, 9: True},
        10: {1: 0.72 + 0.2 * math.sin(t / 6), 2: [0.9, 0.1 if alerts else 0.35 + 0.3 * math.sin(t / 4), 0.8, 0.6]},     # shields: overall level and the four faces (front, back, left, right)
        11: 0.4 if alerts else 0.87,                                                                          # hull health ratio
        12: {1: 2, 2: True},                                                                     # master mode SCM, spooled
    }}


LAUNCHED = {1: 0, 2: 0}                                   # countermeasures the Deck or /keytest "launched" here, by type


def launch(kind):
    """--mock: what a press of the player's countermeasure key does here: the count falls by one. No real key is pressed."""
    LAUNCHED[kind] += 1


def _deck(t, msg):
    """One minute of what the Deck reacts to: calm, a missile (10 to 20 s), shields switched off (22 to 28), shields low (30 to 38), a quantum jump (39 to 58)."""
    tp, ship = t % 60, msg[3][2]
    ship[7][10] = 5 if 10 <= tp < 20 else 1
    ship[9][8] = not 22 <= tp < 28
    ship[10] = {1: 0.0 if 22 <= tp < 28 else 0.18 if 30 <= tp < 38 else 0.9, 2: [0.9, 0.9, 0.9, 0.9]}
    if tp >= 58:                                          # the ship without power, as the game reports it: three groups still say on
        ship[9] = {1: True, 3: True, 4: True}
    q = {1: 2}
    if 39 <= tp < 44:                                     # spooling by itself: the game still says idle
        q = {1: 2, 2: min(1.0, (tp - 39) / 3)}
    elif 49 <= tp < 50:                                   # engaged: seen live for about half a second before the jump
        q = {1: 3, 2: 1.0, 3: 1.0, 4: {1: "Stanton1", 2: "Hurston"}}
    elif 44 <= tp < 49:
        q = {1: 2, 2: 1.0, 3: min(1.0, (tp - 44) / 3)}      # calibrating: still idle, and no destination
    elif 50 <= tp < 55:
        q = {1: 4, 2: 1.0, 3: 1.0, 4: {1: "Stanton1", 2: "Hurston"}, 5: 55 - tp}
    elif 55 <= tp < 58:
        q = {1: 5}
    ship[13] = q
    ship[12] = {1: 1 if tp >= 39 else 2, 2: True}


def _weapons(alerts=False):
    return {1: {8: True}, 3: "Default",
            4: [{1: "KLWE_LaserRepeater_S3", 2: True, 3: True}, {1: "KLWE_LaserRepeater_S3", 2: True, 3: True},
                {1: "BEHR_BallisticGatling_S2", 2: True}],
            5: [{1: 1, 2: max(0, (3 if alerts else 24) - LAUNCHED[1])}, {1: 2, 2: max(0, 18 - LAUNCHED[2])}]}


def frame(t, scene="demo"):
    """One encoded frame for scene time t (seconds)."""
    if scene not in SCENES:
        scene = "demo"
    alerts = scene == "alerts"
    ground = scene == "ground"                            # a Nova, Cyclone or Ursa: the seat name and weapons, no vehicle block
    seated = scene in ("flight", "deck") or ground or (alerts and t % 40 < 25) or (scene == "demo" and t % 60 >= 20)
    msg = {6: _actor(t, seated, alerts), 9: _game(t, alerts)}
    if alerts and not seated:
        msg[6][2][1] = 2                                  # EVA: "no breathable air" only alerts out of a seat
    if scene == "fight":
        _fight(t, msg)
    if ground:
        msg[6][2][3] = "TMBL_Nova_SCItem_Seat_Driver_991000700486"
        msg[4] = {1: {3: True}, 4: [{1: "HRST_Nova_BallisticCannon_S5_991000700444", 2: True, 3: True}], 5: [{1: 1, 2: 96}]}
    elif seated:
        msg[3] = _ship(t, alerts)
        msg[4] = _weapons(alerts)
        if scene == "deck":
            _deck(t, msg)
            msg[6][2][6][3] = False                        # outside armistice, or Combat would never show
    if scene == "demo" and (t % 60 < 0.1 or 20 <= t % 60 < 20.1):      # leave / enter the seat
        msg[5] = {1: {1: 3 if seated else 4}}
    return encode(_drop_zero(msg))


def _header(seq):
    """FrameHeader (field 1) with only the sequence number (its field 1, a varint)."""
    v, out = seq, b""
    while True:
        b, v = v & 0x7F, v >> 7
        out += bytes([b | (0x80 if v else 0)])
        if not v:
            break
    body = b"\x08" + out
    return b"\x0a" + bytes([len(body)]) + body


MOCK_ACTIONS = tuple(actions.BUTTONS) + ("v_self_destruct", "v_eject")      # everything we may offer, plus two the page must never show
PRESSED = []                                              # what a client pressed through TriggerGameAction (tests read this)


def _list_actions():
    out = b""
    for n in MOCK_ACTIONS:
        inner = b"\x0a" + bytes([len(n)]) + n.encode() + b"\x12\x0fspaceship_power"
        out += b"\x0a" + bytes([len(inner)]) + inner
    return out


def _trigger(req, _ctx):
    PRESSED.append(req[2:2 + req[1]].decode() if req[:1] == b"\x0a" else "")
    return b"\x08\x01"


def serve(address="127.0.0.1:2943", scene="demo", passphrase=None, header=False, repeat=1, stall_after=None):
    """`passphrase`: when set, behave like game 5.0: refuse a call without `authorization: Bearer <passphrase>` (UNAUTHENTICATED)."""
    def stream(_req, ctx):
        """header: put a frame number (header.sequence, 1.1) in each frame as game 5.0 does. repeat: send each frame this many times (a resent frame
        has the same number). stall_after: after this many frames keep the stream open but send the last one again and again (a frozen game)."""
        if passphrase is not None and dict(ctx.invocation_metadata()).get("authorization") != "Bearer " + passphrase:
            ctx.abort(grpc.StatusCode.UNAUTHENTICATED, "passphrase missing or wrong")
        t0 = time.time()
        seq, sent, raw = 0, 0, None
        while ctx.is_active():
            if raw is None or stall_after is None or sent < stall_after:
                seq += 1
                sent += 1
                raw = (_header(seq) if header else b"") + frame(time.time() - t0, scene)
            for _ in range(max(1, repeat)):
                yield raw
            time.sleep(1 / 17)

    handler = grpc.method_handlers_generic_handler(
        "sc.game.telemetry.v1.GameTelemetryService",
        {"TelemetryStream": grpc.unary_stream_rpc_method_handler(
            stream, request_deserializer=lambda b: b, response_serializer=lambda b: b),
         "ListTriggerableActions": grpc.unary_unary_rpc_method_handler(
            lambda _req, _ctx: _list_actions(), request_deserializer=lambda b: b, response_serializer=lambda b: b),
         "TriggerGameAction": grpc.unary_unary_rpc_method_handler(
            _trigger, request_deserializer=lambda b: b, response_serializer=lambda b: b)})
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
    server.add_generic_rpc_handlers((handler,))
    port = server.add_insecure_port(address)
    server.start()
    return server, port

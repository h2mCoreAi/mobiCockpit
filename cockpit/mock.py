"""Fake telemetry server so the UI can be developed and checked without the game.

Frames are shaped like the game's (same field numbers as `docs/TELEMETRY.md`) with invented values. Scenes:
  demo    on foot for 20 s, then flying for 40 s, repeating (the default)
  foot    on foot, healthy
  flight  seated as pilot, flying
  alerts  25 s flying with a missile warning, a hit warning and critical oxygen, then 15 s on EVA with no breathable
          air (that alert only applies out of a seat), repeating: everything that should flash, sound or show a
          banner, for checking alerts without having to get shot at
Zero and false values are left out, as the game does (proto3).
"""
import math
import time
from concurrent import futures

import grpc

from .wire import encode

SCENES = ("demo", "foot", "flight", "alerts", "ground")
SHIP = "AEGS_Gladius_1234567890123"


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
        2: {1: 3 if seated else 1, 2: 1 if seated else 0, 4: 148250 + int(t) * 3, 5: 2 if seated else 0,
            6: {1: [{1: "StantonSolarSystem", 2: "Stanton System"}, {1: "StantonStar", 2: "Stanton"}, {1: "Stanton2", 2: "Crusader"}, {1: "Stanton2_Seraphim", 2: "Seraphim Station"}],
                2: {1: "UEE", 2: "UEE Jurisdiction"}, 3: int(t // 45) % 2 == 0},
            7: _contract(t)},
        3: {1: 21.0 if not alerts else -180.0, 2: 0.0, 3: not alerts},
    }


def _contract(t):
    """A tracked contract as the game sends it: the revision every frame, the details only at the start of each revision (here: the first second of every 90)."""
    rev = int(t // 90) + 1
    c = {1: rev}
    if t % 90 < 1:
        c[2] = {1: "contract-demo-%d" % rev, 2: "Cargo run to Area18", 3: "Covalex Shipping", 4: {1: "Deliver %d/5 boxes to Area18" % (rev % 5)},
                5: rev % 5, 6: 5, 7: int((time.time() + 1800) * 1000)}
    return c


def _game(t):
    return {1: 3, 3: "SC_Default", 5: {1: 59.0, 2: 16.9, 3: 6.2, 4: 7.4, 5: 9.1, 6: {1: 5800, 2: 8192},
                                          7: {1: 34.0 + 6 * math.sin(t / 5), 2: 0.4, 3: 480000, 4: 92000},
                                          8: {1: 27.5, 2: 33.0, 3: 41.0, 4: 2}, 10: "demo-shard-0001", 11: "pub-euw1b-9470"}}


def _ship(t, alerts):
    ann = {1: 1, 2: 1, 3: 1, 4: 1, 5: 2, 6: 2, 7: 1, 8: 1, 9: 3 if alerts else 1, 10: 5 if alerts else 1}
    boost = (t % 24) > 20
    return {2: {
        1: SHIP, 2: SHIP, 3: "Aegis Dynamics", 5: True, 6: {1: 2, 2: 2}, 7: ann,
        8: {1: {1: False, 2: 1},
            2: {1: {1: True, 2: True}, 2: {1: True, 2: True}, 3: {1: True}, 4: {1: True, 2: True}, 7: {1: True, 2: True},
                8: {1: True}},
            3: {1: 212.0 + 60 * math.sin(t / 7), 2: 0.82 - (t % 600) / 2000, 3: 0.64,
                4: {1: 1.0 + 1.6 * abs(math.sin(t / 5)), 2: 4.2},
                5: {1: boost, 3: 0.35 if boost else 0.9, 4: False},
                6: 4200.0 + 300 * math.sin(t / 11), 7: 1830.0 + 300 * math.sin(t / 11), 8: 12.0 * math.cos(t / 11),
                9: 0.71, 10: (t * 6) % 360}},
        9: {1: True, 2: True, 3: True, 4: True, 5: True, 7: True, 8: True, 9: True},
        10: {1: 0.72 + 0.2 * math.sin(t / 6), 2: [0.9, 0.35 + 0.3 * math.sin(t / 4), 0.8, 0.6]},     # shields: overall level and the four faces (front, back, left, right)
        11: 0.87,                                                                                # hull health ratio
        12: {1: 2, 2: True},                                                                     # master mode SCM, spooled
    }}


def _weapons():
    return {1: {8: True}, 3: "Default",
            4: [{1: "KLWE_LaserRepeater_S3", 2: True, 3: True}, {1: "KLWE_LaserRepeater_S3", 2: True, 3: True},
                {1: "BEHR_BallisticGatling_S2", 2: True}],
            5: [{1: 1, 2: 24}, {1: 2, 2: 18}]}


def frame(t, scene="demo"):
    """One encoded frame for scene time t (seconds)."""
    if scene not in SCENES:
        scene = "demo"
    alerts = scene == "alerts"
    ground = scene == "ground"                            # a Nova, Cyclone or Ursa: the seat name and weapons, no vehicle block
    seated = scene == "flight" or ground or (alerts and t % 40 < 25) or (scene == "demo" and t % 60 >= 20)
    msg = {6: _actor(t, seated, alerts), 9: _game(t)}
    if alerts and not seated:
        msg[6][2][1] = 2                                  # EVA: "no breathable air" only alerts out of a seat
    if ground:
        msg[6][2][3] = "TMBL_Nova_SCItem_Seat_Driver_991000700486"
        msg[4] = {1: {3: True}, 4: [{1: "HRST_Nova_BallisticCannon_S5_991000700444", 2: True, 3: True}], 5: [{1: 1, 2: 96}]}
    elif seated:
        msg[3] = _ship(t, alerts)
        msg[4] = _weapons()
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


MOCK_ACTIONS = ("v_power_toggle_shields", "v_power_toggle_weapons", "v_power_toggle_thrusters", "v_master_mode_set_nav", "v_master_mode_set_scm",
                "v_ifcs_vector_decoupling_toggle", "v_toggle_landing_system", "v_weapon_gimbals_state_toggle", "v_self_destruct", "v_eject")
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

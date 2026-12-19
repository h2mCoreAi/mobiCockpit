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

SCENES = ("demo", "foot", "flight", "alerts")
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
        2: {1: 3 if seated else 1, 2: 1 if seated else 0, 4: 148250 + int(t) * 3},
        3: {1: 21.0 if not alerts else -180.0, 2: 0.0, 3: not alerts},
    }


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
    seated = scene == "flight" or (alerts and t % 40 < 25) or (scene == "demo" and t % 60 >= 20)
    msg = {6: _actor(t, seated, alerts)}
    if alerts and not seated:
        msg[6][2][1] = 2                                  # EVA: "no breathable air" only alerts out of a seat
    if seated:
        msg[3] = _ship(t, alerts)
        msg[4] = _weapons()
    if scene == "demo" and (t % 60 < 0.1 or 20 <= t % 60 < 20.1):      # leave / enter the seat
        msg[5] = {1: {1: 3 if seated else 4}}
    return encode(_drop_zero(msg))


def serve(address="127.0.0.1:2943", scene="demo", passphrase=None):
    """`passphrase`: when set, behave like game 5.0: refuse a call without `authorization: Bearer <passphrase>` (UNAUTHENTICATED)."""
    def stream(_req, ctx):
        if passphrase is not None and dict(ctx.invocation_metadata()).get("authorization") != "Bearer " + passphrase:
            ctx.abort(grpc.StatusCode.UNAUTHENTICATED, "passphrase missing or wrong")
        t0 = time.time()
        while ctx.is_active():
            yield frame(time.time() - t0, scene)
            time.sleep(1 / 17)

    handler = grpc.method_handlers_generic_handler(
        "sc.game.telemetry.v1.GameTelemetryService",
        {"TelemetryStream": grpc.unary_stream_rpc_method_handler(
            stream, request_deserializer=lambda b: b, response_serializer=lambda b: b)})
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
    server.add_generic_rpc_handlers((handler,))
    port = server.add_insecure_port(address)
    server.start()
    return server, port

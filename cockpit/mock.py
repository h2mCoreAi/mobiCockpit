"""Fake telemetry server so the UI can be developed without the game."""
import math
import time
from concurrent import futures

import grpc

from .wire import encode


def _frame(t):
    extra = {5: {1: {1: 3}}} if int(t) % 10 == 5 and (t % 1) < 0.1 else {}   # a seat-enter event now and then
    return encode({**extra,
        1: {1: 120.0 + 80 * math.sin(t / 5), 2: {1: 60.0 - t % 60, 2: 60.0}},
        2: {1: 100.0, 2: 94.0 - (t / 20) % 30, 3: 36.6, 4: 70 + int(10 * math.sin(t))},
        3: {1: True, 2: t % 20 > 10, 3: "NORMAL"},
        4: [1.0, 0.5, 0.25],
    })


def serve(address="127.0.0.1:2943"):
    def stream(_req, ctx):
        t0 = time.time()
        while ctx.is_active():
            yield _frame(time.time() - t0)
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

"""Read-only client for the game's local telemetry stream.

Only the TelemetryStream RPC is ever called. There is deliberately no code
path for ListTriggerableActions / TriggerGameAction.
"""
import threading

import grpc

from .wire import WireError, flatten

METHOD = "/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream"


def run(target, state, stop: threading.Event, types=None):
    while not stop.is_set():
        try:
            with grpc.insecure_channel(target) as ch:
                state.set_status(False, "connecting to %s" % target)
                grpc.channel_ready_future(ch).result(timeout=3)
                call = ch.unary_stream(METHOD, request_serializer=lambda b: b,
                                       response_deserializer=lambda b: b)(b"")
                state.set_status(True, "streaming")
                for raw in call:
                    if stop.is_set():
                        call.cancel()
                        return
                    try:
                        state.update(flatten(raw, types=types))
                    except WireError:
                        continue
        except grpc.FutureTimeoutError:
            state.set_status(False, "no telemetry server at %s (game not running or API off)" % target)
        except grpc.RpcError as e:
            state.set_status(False, "stream ended: %s" % e.code().name)
        stop.wait(2)

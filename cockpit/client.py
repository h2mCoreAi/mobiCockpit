"""Read-only client for the game's local telemetry stream.

Only the TelemetryStream RPC is ever called. There is deliberately no code
path for ListTriggerableActions / TriggerGameAction.
"""
import threading

import grpc

from .wire import flatten

METHOD = "/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream"


def run(targets, state, stop: threading.Event, types=None):
    """`targets` is one address or a comma-separated list (the game's telemetry port has moved between builds:
    2942 once, 50051 on 4.10). Each round tries the next one; the one that worked is kept."""
    cands = [t.strip() for t in str(targets).split(",") if t.strip()] or ["127.0.0.1:2942"]
    i = 0
    while not stop.is_set():
        target = cands[i % len(cands)]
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
                    except Exception:             # WireError or anything else: skip the frame, keep the stream
                        continue
                state.set_status(False, "stream closed by the game")
        except grpc.FutureTimeoutError:
            state.set_status(False, "no telemetry server at %s (game not running or API off)" % ", ".join(cands))
            i += 1
        except grpc.RpcError as e:
            code = getattr(e, "code", None)
            state.set_status(False, "stream ended: %s" % (code().name if callable(code) else type(e).__name__))
        except Exception as e:                    # this thread must outlive any surprise; try again in a moment
            state.set_status(False, "telemetry error: %s" % type(e).__name__)
        stop.wait(2)

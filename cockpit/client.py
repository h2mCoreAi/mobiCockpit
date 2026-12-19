"""Read-only client for the game's local telemetry stream.

Only the TelemetryStream RPC is ever called. There is deliberately no code
path for ListTriggerableActions / TriggerGameAction.

Since game 5.0.205 (CIG's Telemetry API docs) every call must carry the player's passphrase as gRPC metadata
`authorization: Bearer <passphrase>` (cockpit/passphrase.py). Without it, or with a wrong one, the game answers UNAUTHENTICATED.
"""
import threading

import grpc

from .wire import flatten

METHOD = "/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream"


def run(targets, state, stop: threading.Event, types=None, passphrase=None):
    """`targets` is one address or a comma-separated list (the game's telemetry port has moved between builds:
    2942 once, 50051 on 4.10). Each round tries the next one; the one that worked is kept.
    `passphrase` is an object with get() and source() (cockpit.passphrase.Passphrase), asked again on every attempt so a new one takes effect at once."""
    cands = [t.strip() for t in str(targets).split(",") if t.strip()] or ["127.0.0.1:2942"]
    i = 0
    while not stop.is_set():
        target = cands[i % len(cands)]
        try:
            with grpc.insecure_channel(target) as ch:
                state.set_status(False, "connecting to %s" % target)
                grpc.channel_ready_future(ch).result(timeout=3)
                pw = passphrase.get() if passphrase else ""
                meta = (("authorization", "Bearer " + pw),) if pw else None
                call = ch.unary_stream(METHOD, request_serializer=lambda b: b,
                                       response_deserializer=lambda b: b)(b"", metadata=meta)
                state.set_status(True, "streaming")
                for raw in call:
                    state.set_auth("", passphrase.source() if passphrase else "")       # a frame arrived: the game accepted us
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
            name = code().name if callable(code) else type(e).__name__
            pw = passphrase.get() if passphrase else ""
            src = passphrase.source() if passphrase else ""
            if name == "UNAUTHENTICATED":
                state.set_auth("refused" if pw else "needed", src)
                state.set_status(False, "the game refused the telemetry passphrase" if pw else "the game needs the telemetry passphrase")
                stop.wait(3)                      # a burst of wrong ones makes the game refuse everything for a second (RESOURCE_EXHAUSTED)
            elif name == "UNAVAILABLE" and "passphrase" in str(getattr(e, "details", lambda: "")() or "").lower():
                state.set_status(False, "the game has no telemetry passphrase yet (set one in Options, Comms, FOIP, VR & Head Tracking)")
            else:
                state.set_status(False, "stream ended: %s" % name)
        except Exception as e:                    # this thread must outlive any surprise; try again in a moment
            state.set_status(False, "telemetry error: %s" % type(e).__name__)
        stop.wait(2)

"""Read-only client for the game's local telemetry stream.

This module calls only the TelemetryStream RPC. The one place that lists or presses the
game's own actions is cockpit/actions.py (opt-in, off by default, AGENTS.md rule 1).

Since game 5.0.205 (CIG's Telemetry API docs) every call must carry the player's passphrase as gRPC metadata
`authorization: Bearer <passphrase>` (cockpit/passphrase.py). Without it, or with a wrong one, the game answers UNAUTHENTICATED.
"""
import logging
import random
import re
import threading
import time

import grpc

from .wire import flatten

log = logging.getLogger(__name__)

METHOD = "/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream"
connected_target = ""                     # the address that is streaming now (cockpit.actions sends its calls there); "" while offline
SEQ = "1.1"                    # header.sequence: +1 for each frame the game builds; a repeated value is the same frame sent again (CIG's Telemetry API docs)
FREEZE_SECS = 8.0              # the stream is open but the sequence has not risen for this long: say so (the game sends 20 frames a second, also in menus)
BACKOFF_MIN, BACKOFF_MAX, JITTER = 1.0, 10.0, 0.2   # retry delay: doubles from 1 s to 10 s (CIG's own client: 1 s to 30 s; ours stops at 10 s so a game started later is noticed quickly), plus or minus 20 %


def backoff(attempt):
    """Seconds to wait before retry number `attempt` (0 first): 1, 2, 4, 8, 10, 10 ... each moved by up to 20 % either way so retries do not line up."""
    base = min(BACKOFF_MAX, BACKOFF_MIN * (2 ** min(attempt, 10)))
    return base * (1 - JITTER + 2 * JITTER * random.random())


_LOOPBACK = re.compile(r"^(?:localhost|127(?:\.\d{1,3}){3}|\[::1\])(?::\d+)?$", re.IGNORECASE)


def is_local(target):
    """True for an address on this PC. The game's passphrase is sent there only: the connection is not encrypted."""
    return bool(_LOOPBACK.match(target))


def _pause(stop, passphrase, secs):
    """Wait secs, but end at once when the app stops or the player has just entered a passphrase (a new one is tried immediately)."""
    end = time.monotonic() + secs
    changed = getattr(passphrase, "changed", None)
    while not stop.is_set() and time.monotonic() < end:
        if changed is not None and changed.is_set():
            changed.clear()
            return
        stop.wait(0.2)


def run(targets, state, stop: threading.Event, types=None, passphrase=None):
    """`targets` is one address or a comma-separated list (the game's telemetry port has moved between builds:
    2942 once, 50051 on 4.10). Each round tries the next one; the one that worked is kept.
    `passphrase` is an object with get() and source() (cockpit.passphrase.Passphrase), asked again on every attempt so a new one takes effect at once."""
    cands = [t.strip() for t in str(targets).split(",") if t.strip()] or ["127.0.0.1:2942"]
    i = attempt = 0
    offline = False                           # the last try found no server: keep saying so while retrying instead of flashing "connecting"
    while not stop.is_set():
        target = cands[i % len(cands)]
        local, frames = is_local(target), 0
        try:
            with grpc.insecure_channel(target) as ch:
                if not offline:
                    state.set_status(False, "connecting to %s" % target)
                grpc.channel_ready_future(ch).result(timeout=3)
                pw = passphrase.get() if passphrase and local else ""
                src = passphrase.source() if passphrase else ""        # it reads user.cfg: once per connection, not for every frame
                meta = (("authorization", "Bearer " + pw),) if pw else None
                call = ch.unary_stream(METHOD, request_serializer=lambda b: b,
                                       response_deserializer=lambda b: b)(b"", metadata=meta)
                offline = False
                state.set_status(True, "streaming")
                global connected_target
                connected_target = target
                last_seq, newest, frozen, done = None, [time.monotonic()], [False], threading.Event()

                def watch(call=call, newest=newest, frozen=frozen, done=done):                      # an open stream whose frame numbers stop rising is frozen (a repeated number is a resent frame)
                    while not done.wait(0.5):
                        if stop.is_set():             # a silent stream would keep the loop below waiting
                            call.cancel()
                            return
                        quiet = time.monotonic() - newest[0]
                        if quiet > FREEZE_SECS and not frozen[0]:
                            frozen[0] = True
                            state.set_status(False, "no new frames from the game for %d s (paused, loading or frozen)" % quiet)
                threading.Thread(target=watch, daemon=True).start()
                try:
                    for raw in call:
                        state.set_auth("", src)            # a frame arrived: the game accepted us
                        attempt = 0
                        frames += 1
                        if stop.is_set():
                            call.cancel()
                            return
                        try:
                            f = flatten(raw, types=types)
                        except Exception:         # WireError or anything else: skip the frame, keep the stream
                            log.exception("a telemetry frame could not be decoded")
                            continue
                        seq = f.get(SEQ)
                        if isinstance(seq, int) and seq == last_seq:
                            continue              # the same frame again: count it once
                        last_seq, newest[0] = seq if isinstance(seq, int) else last_seq, time.monotonic()
                        if frozen[0]:
                            frozen[0] = False
                            state.set_status(True, "streaming")
                        try:
                            state.update(f)
                        except Exception:
                            log.exception("a telemetry frame could not be used")
                            continue
                finally:
                    done.set()
                    connected_target = ""
                state.set_status(False, "stream closed by the game")
        except grpc.FutureTimeoutError:
            offline = True
            state.set_status(False, "no telemetry server at %s (game not running or API off)" % ", ".join(cands))
            i += 1
        except grpc.RpcError as e:
            if stop.is_set():
                return
            code = getattr(e, "code", None)
            name = code().name if callable(code) else type(e).__name__
            pw = passphrase.get() if passphrase else ""
            src = passphrase.source() if passphrase else ""
            if name == "UNAUTHENTICATED" and passphrase and not local:
                state.set_status(False, "%s asks for the telemetry passphrase, which is only sent to this PC" % target)
                i += 1
            elif name == "UNAUTHENTICATED":
                state.set_auth("refused" if pw else "needed", src)
                state.set_status(False, "the game refused the telemetry passphrase" if pw else "the game needs the telemetry passphrase")
                _pause(stop, passphrase, 3)       # a burst of wrong ones makes the game refuse everything for a second (RESOURCE_EXHAUSTED); a newly typed one is tried at once
            elif name == "UNAVAILABLE" and "passphrase" in str(getattr(e, "details", lambda: "")() or "").lower():
                state.set_status(False, "the game has no telemetry passphrase yet (set one in Options, Comms, FOIP, VR & Head Tracking)")
            else:
                state.set_status(False, "stream ended: %s" % name)
                if not frames:                    # something else answers there: the game may be on the next address
                    i += 1
        except Exception as e:                    # this thread must outlive any surprise; try again in a moment
            log.exception("the telemetry connection failed unexpectedly")
            state.set_status(False, "telemetry error: %s" % type(e).__name__)
        attempt += 1
        _pause(stop, passphrase, backoff(attempt - 1))

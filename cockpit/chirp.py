"""The app's own sounds: the throttle bar's (a short tick when the throttle comes home, one at a detent, a lower tone when the controller is
lost), the tick for a tablet's button tap and the RRR reminder.

Made in memory (22 kHz mono sine with a 5 ms fade, as in the owner's mobiThrottle) and played through the Windows `PlaySoundW`, which
shares the audio device, so it works while a game has the window. Each play is a short-lived thread (a chirp is 45 ms), so nothing
stays running between sounds; a failure is only logged. Nothing here touches the game or any device.
"""
import io
import logging
import math
import struct
import sys
import threading
import time
import wave

log = logging.getLogger(__name__)

RATE = 22050
KINDS = {"home": (1400, 45), "detent": (900, 35), "lost": (520, 170)}      # (Hz, ms); lost is lower and longer so it sounds different
SEQUENCES = {"tap": [(1320, 35), (0, 5), (1980, 50)], "tapfail": [(260, 140)],      # several notes in one sound; 0 Hz is a gap
             # the alert sounds the page also has (index.html SOUNDS), for an alert the app plays itself
             "soft": [(620, 300)], "chirp": [(880, 120), (0, 20), (1320, 120)], "triple": [(1040, 120), (0, 80), (1040, 120), (0, 80), (1040, 120)],
             "low": [(260, 300)], "high": [(1560, 250)]}
VOLUME = 0.35
GAP_MS = 60
SND_MEMORY, SND_NODEFAULT = 0x4, 0x2
_cache = {}
_lock = threading.Lock()
_dll = None


def _samples(freq, ms, volume):
    n = int(RATE * ms / 1000)
    fade = max(1, int(0.005 * RATE))
    frames = []
    for i in range(n):
        f = i / fade if i < fade else (n - i) / fade if i > n - fade else 1.0
        frames.append(int(math.sin(2 * math.pi * freq * i / RATE) * volume * min(1.0, f) * 32767))
    return frames


def make_wav(freq=1400, ms=45, volume=VOLUME, notes=None):
    """A WAV file (bytes) holding one sine chirp, or the `notes` [(Hz, ms)] one after another."""
    frames = [s for hz, length in notes or [(freq, ms)] for s in _samples(hz, length, volume)]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack("<%dh" % len(frames), *frames))
    return buf.getvalue()


def wav_for(kind):
    with _lock:
        if kind not in _cache:
            _cache[kind] = make_wav(notes=SEQUENCES[kind]) if kind in SEQUENCES else make_wav(*KINDS[kind])
        return _cache[kind]


def _play_once(data):
    global _dll
    if sys.platform != "win32":
        return False
    import ctypes
    if _dll is None:
        _dll = ctypes.WinDLL("winmm")                      # private handle: nobody else's argtypes are touched
        _dll.PlaySoundW.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_uint]
        _dll.PlaySoundW.restype = ctypes.c_int
    return bool(_dll.PlaySoundW(data, None, SND_MEMORY | SND_NODEFAULT))     # synchronous: the bytes stay alive for the whole call


def _run(kind, count, play_once):
    try:
        data = wav_for(kind)
        for i in range(count):
            if i:
                time.sleep(GAP_MS / 1000)
            play_once(data)
    except Exception:                                      # a sound that cannot play never stops anything
        log.exception("a sound could not be played")


def play(kind, count=1, play_once=_play_once, start=True):
    """Play `kind` ('home', 'detent', 'lost', or a name in SEQUENCES) `count` times, in a short thread. Returns the thread (or None for a bad request)."""
    if (kind not in KINDS and kind not in SEQUENCES) or not isinstance(count, int) or count < 1:
        return None
    t = threading.Thread(target=_run, args=(kind, min(count, 10), play_once), daemon=True, name="chirp")
    if start:
        t.start()
    return t


def plan(eng, cfg, now, last):
    """What the engine's last tick should sound like: [(kind, count)]. `last` is a dict that keeps the home cooldown between calls.
    Silent unless the feature is on (the settings page previewing a controller never makes a sound)."""
    out = []
    if not cfg["enabled"]:
        return out
    if eng.lost and cfg["chirp_lost"]:
        out.append(("lost", 1))
    if eng.home_entered and cfg["chirp_home"] and now - last.get("home", -1e9) >= cfg["chirp_cooldown"]:
        last["home"] = now
        out.append(("home", cfg["chirp_count"]))
    for i in eng.crossed:
        if cfg["chirp_detent"][i]:
            out.append(("detent", 1))
            break                                          # two detents crossed on one tick make one sound
    return out

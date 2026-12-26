"""Setup guide: the QR code for the tablet address, the saved "seen" flag, and what /api/app tells the PC and a tablet."""
import json
import pathlib
import sys
import tempfile
import threading
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from cockpit import qr, web
import paired  # tests/paired.py
from cockpit.settings import Settings
from cockpit.state import State

FAILS = []


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        FAILS.append(name)


def decode(rows):
    """Read a symbol back the way a scanner does (without error correction): format bits, unmask, zigzag, byte mode."""
    g = [[int(x) for x in row] for row in rows]
    n = len(g)
    version = (n - 17) // 4
    f = sum(g[8][n - 1 - i] << i for i in range(8)) | sum(g[n - 15 + i][8] << i for i in range(8, 15))
    mask = (f ^ 0x5412) >> 10
    if qr.format_bits(mask) != f:
        return None
    _, fixed = qr.layout(version)
    bits = [g[r][c] ^ qr._MASKS[mask](r, c) for r, c in qr.path(n, fixed)]
    words = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) - 7, 8)]
    size, n_ecc, blocks = qr._VERSIONS[version]
    parts = [words[b:size * blocks:blocks] for b in range(blocks)]
    for b, part in enumerate(parts):
        if qr.ecc(part, n_ecc) != words[size * blocks + b:(size + n_ecc) * blocks:blocks]:
            return None
    stream = "".join(format(w, "08b") for p in parts for w in p)
    if stream[:4] != "0100":
        return None
    length = int(stream[4:12], 2)
    return bytes(int(stream[12 + 8 * i:20 + 8 * i], 2) for i in range(length)).decode()


# published reference values, so the encoder is not only checked against itself
check("Reed-Solomon matches the reference block",
      qr.ecc([32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17], 10) == [196, 35, 39, 119, 235, 215, 231, 226, 93, 23])
check("format bits match the table", [format(qr.format_bits(m), "015b") for m in (0, 5)] == ["101010000010010", "100000011001110"])
for url, size in (("http://1.2.3.4", 21), ("http://192.168.1.40:8750", 25), ("http://192.168.100.200:8750/?x=1", 29), ("http://" + "a" * 50 + ":8750", 33)):
    m = qr.matrix(url)
    check("%d-module symbol reads back" % size, m is not None and len(m) == size and decode(m) == url)
check("too long gives no code", qr.matrix("x" * 63) is None)

with tempfile.TemporaryDirectory() as tmp:
    s = Settings(tmp)
    s.update({"setup": 1})                                  # the page itself may write it
    check("setup flag is saved", Settings(tmp).get().get("setup") == 1)

    real = web.is_loopback
    srv = web.make_server("127.0.0.1", 0, State(), s, None, {"lan_on": lambda: True, "lan_urls": lambda: ["http://192.168.1.40:8750"], "pairing": paired.everyone()})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_address[1]

    def app(path="/api/app"):
        with urllib.request.urlopen(base + path, timeout=5) as r:
            return json.load(r)

    try:
        web.LAN_SEEN[0] = 0.0
        first = app()
        shown = app("/api/pair")
        check("the PC gets the QR code of the tablet address with the pairing code", decode(shown["qr"]) == "http://192.168.1.40:8750/#pair=" + shown["code"])
        check("no tablet seen yet", first["tablet_seen"] is False)
        web.is_loopback = lambda ip: False                  # the same request, as if it came from a tablet
        remote = app()
        check("a tablet is not told about tablets", remote["tablet_seen"] is False)
        web.is_loopback = real
        check("the PC now sees the tablet", app()["tablet_seen"] is True)
    finally:
        web.is_loopback = real
        srv.shutdown()
        srv.server_close()

sys.exit(1 if FAILS else 0)

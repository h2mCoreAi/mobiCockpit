"""A small QR code writer for the tablet address shown by the setup guide. No dependency and no network.

Byte mode, error correction level M, versions 1 to 4 (up to 62 bytes: far more than http://address:port).
"""

# version: (data codewords per block, error correction codewords per block, blocks)
_VERSIONS = {1: (16, 10, 1), 2: (28, 16, 1), 3: (44, 26, 1), 4: (32, 18, 2)}


def _mul(a, b):
    """Multiply in GF(256) with the QR polynomial x^8+x^4+x^3+x^2+1."""
    r = 0
    while b:
        if b & 1:
            r ^= a
        a <<= 1
        if a & 0x100:
            a ^= 0x11D
        b >>= 1
    return r


def ecc(data, n):
    """The n Reed-Solomon codewords of data."""
    gen, root = [1], 1
    for _ in range(n):
        gen = [a ^ _mul(b, root) for a, b in zip(gen + [0], [0] + gen)]
        root = _mul(root, 2)
    rem = [0] * n
    for byte in data:
        lead = byte ^ rem[0]
        rem = [r ^ _mul(g, lead) for r, g in zip(rem[1:] + [0], gen[1:])]
    return rem


def format_bits(mask):
    """The 15 format bits for level M (level code 00) and this mask."""
    rem = mask
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    return (mask << 10 | rem) ^ 0x5412


_MASKS = (lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0, lambda r, c: c % 3 == 0, lambda r, c: (r + c) % 3 == 0,
          lambda r, c: (r // 2 + c // 3) % 2 == 0, lambda r, c: r * c % 2 + r * c % 3 == 0,
          lambda r, c: (r * c % 2 + r * c % 3) % 2 == 0, lambda r, c: ((r + c) % 2 + r * c % 3) % 2 == 0)


def codewords(raw, version):
    """Data and error correction codewords, interleaved as they go into the symbol."""
    size, n_ecc, blocks = _VERSIONS[version]
    total = size * blocks
    bits = "0100" + format(len(raw), "08b") + "".join(format(b, "08b") for b in raw)
    bits += "0" * min(4, total * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    data += [(0xEC, 0x11)[i % 2] for i in range(total - len(data))]
    parts = [data[i * size:(i + 1) * size] for i in range(blocks)]
    checks = [ecc(p, n_ecc) for p in parts]
    return [p[i] for i in range(size) for p in parts] + [c[i] for i in range(n_ecc) for c in checks]


def layout(version):
    """(module grid with the fixed patterns drawn, which modules are fixed). The format area is reserved, not filled."""
    n = 17 + 4 * version
    grid = [[0] * n for _ in range(n)]
    fixed = [[False] * n for _ in range(n)]

    def put(r, c, v):
        if 0 <= r < n and 0 <= c < n:
            grid[r][c], fixed[r][c] = int(v), True

    for i in range(n):                                              # timing
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cr, cc in ((3, 3), (3, n - 4), (n - 4, 3)):                 # finders with their white border
        for dr in range(-4, 5):
            for dc in range(-4, 5):
                put(cr + dr, cc + dc, max(abs(dr), abs(dc)) not in (2, 4))
    if version > 1:
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                put(n - 7 + dr, n - 7 + dc, max(abs(dr), abs(dc)) != 1)
    for i in range(9):                                              # reserve the format areas
        for r, c in ((8, i), (i, 8)):
            if not fixed[r][c]:
                put(r, c, 0)
    for i in range(8):
        put(8, n - 1 - i, 0)
        put(n - 1 - i, 8, 0)
    put(n - 8, 8, 1)                                                # the always-dark module
    return grid, fixed


def path(n, fixed):
    """The free modules in the order the data bits fill them: two-wide columns from the right, up then down."""
    col, up = n - 1, True
    while col > 0:
        if col == 6:                                                # the vertical timing column is skipped whole
            col -= 1
        for i in range(n):
            r = n - 1 - i if up else i
            for c in (col, col - 1):
                if not fixed[r][c]:
                    yield r, c
        col, up = col - 2, not up


def _penalty(g):
    n, score = len(g), 0
    lines = ["".join(map(str, row)) for row in g] + ["".join(str(g[r][c]) for r in range(n)) for c in range(n)]
    for s in lines:
        run = 1
        for i in range(1, n + 1):
            if i < n and s[i] == s[i - 1]:
                run += 1
                continue
            if run >= 5:
                score += run - 2
            run = 1
        score += 40 * sum(s.startswith(p, i) for i in range(n - 10) for p in ("10111010000", "00001011101"))
    score += 3 * sum(g[r][c] == g[r][c + 1] == g[r + 1][c] == g[r + 1][c + 1] for r in range(n - 1) for c in range(n - 1))
    dark = sum(map(sum, g)) * 100 / (n * n)
    return score + 10 * int(abs(dark - 50) // 5)


def matrix(text):
    """The symbol as a list of strings of "0" and "1" (no quiet zone), or None when the text is too long."""
    raw = text.encode("utf-8")
    version = next((v for v, (size, _, blocks) in sorted(_VERSIONS.items()) if len(raw) <= size * blocks - 2), None)
    if version is None:
        return None
    words = codewords(raw, version)
    bits = [w >> (7 - i) & 1 for w in words for i in range(8)]
    grid, fixed = layout(version)
    n = len(grid)
    cells = list(path(n, fixed))
    for i, (r, c) in enumerate(cells):
        grid[r][c] = bits[i] if i < len(bits) else 0
    best = None
    for mask, hit in enumerate(_MASKS):
        g = [row[:] for row in grid]
        for r, c in cells:
            g[r][c] ^= hit(r, c)
        f = format_bits(mask)
        for i in range(15):
            bit = f >> i & 1
            r, c = (i, 8) if i < 6 else (i + 1, 8) if i < 8 else (8, 7) if i == 8 else (8, 14 - i)
            g[r][c] = bit
            r, c = (8, n - 1 - i) if i < 8 else (n - 15 + i, 8)
            g[r][c] = bit
        score = _penalty(g)
        if best is None or score < best[0]:
            best = (score, g)
    return ["".join(map(str, row)) for row in best[1]]

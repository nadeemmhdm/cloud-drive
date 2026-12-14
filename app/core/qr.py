"""Minimal pure-Python QR code SVG generator (byte mode, EC level L, versions 1-6).

Zero external dependencies so CLOUD DRIVE works fully offline without CDNs.
"""

# (data_codewords, ec_codewords_per_block, num_blocks, alignment_centers) for EC level L
_VERSIONS = {
    1: (19, 7, 1, ()),
    2: (34, 10, 1, (6, 18)),
    3: (55, 15, 1, (6, 22)),
    4: (80, 20, 1, (6, 26)),
    5: (108, 26, 1, (6, 30)),
    6: (136, 18, 2, (6, 34)),
}

# Precomputed GF(256) log/exp tables with primitive polynomial 0x11d
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a, b):
    return 0 if a == 0 or b == 0 else _EXP[_LOG[a] + _LOG[b]]


def _rs_gen(degree):
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        root = _EXP[i]
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, root)
        poly = nxt
    return poly


def _rs_encode(data, ec_len):
    gen = _rs_gen(ec_len)
    buf = list(data) + [0] * ec_len
    for i in range(len(data)):
        factor = buf[i]
        if factor:
            for j, coef in enumerate(gen):
                buf[i + j] ^= _gf_mul(coef, factor)
    return buf[len(data):]


def _pick_version(length):
    for ver, (data_cw, _, _, _) in _VERSIONS.items():
        # Byte mode: 4 bits mode + 8 bits length + 8*N data bits
        if (length + 2) <= data_cw:
            return ver
    raise ValueError("URL is too long for QR code (max 134 bytes).")


def _encode_data(raw, ver):
    data_cw, ec_cw, blocks, _ = _VERSIONS[ver]
    bits = []
    # Mode indicator: Byte (0100)
    bits.extend([0, 1, 0, 0])
    # Character count indicator (8 bits for versions 1-9)
    for i in range(7, -1, -1):
        bits.append((len(raw) >> i) & 1)
    for b in raw:
        for i in range(7, -1, -1):
            bits.append((b >> i) & 1)
    total_bits = data_cw * 8
    # Terminator (up to 4 zeros)
    for _ in range(min(4, total_bits - len(bits))):
        bits.append(0)
    # Pad to byte boundary
    while len(bits) % 8:
        bits.append(0)
    codewords = [int("".join(str(x) for x in bits[i:i + 8]), 2) for i in range(0, len(bits), 8)]
    pad_bytes = (0xEC, 0x11)
    idx = 0
    while len(codewords) < data_cw:
        codewords.append(pad_bytes[idx % 2])
        idx += 1

    # Split into blocks and compute EC codewords
    block_size = data_cw // blocks
    data_blocks = [codewords[i * block_size:(i + 1) * block_size] for i in range(blocks)]
    ec_blocks = [_rs_encode(b, ec_cw) for b in data_blocks]

    interleaved = []
    for i in range(block_size):
        for b in data_blocks:
            interleaved.append(b[i])
    for i in range(ec_cw):
        for b in ec_blocks:
            interleaved.append(b[i])

    out_bits = []
    for cw in interleaved:
        for i in range(7, -1, -1):
            out_bits.append((cw >> i) & 1)
    return out_bits


def _format_bits(mask):
    # EC level L = 01
    data = (0b01 << 3) | mask
    rem = data << 10
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= 0x537 << i
    val = ((data << 10) | rem) ^ 0x5412
    return [(val >> i) & 1 for i in range(14, -1, -1)]


def _place_finder(grid, used, r, c):
    size = len(grid)
    for dr in range(-1, 8):
        for dc in range(-1, 8):
            rr, cc = r + dr, c + dc
            if 0 <= rr < size and 0 <= cc < size:
                if 0 <= dr <= 6 and 0 <= dc <= 6:
                    dark = dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4)
                    grid[rr][cc] = 1 if dark else 0
                else:
                    grid[rr][cc] = 0
                used[rr][cc] = True


def _place_alignment(grid, used, r, c):
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            dark = max(abs(dr), abs(dc)) in (0, 2)
            grid[r + dr][c + dc] = 1 if dark else 0
            used[r + dr][c + dc] = True


def _apply_format(grid, mask):
    size = len(grid)
    bits = _format_bits(mask)
    for i in range(6):
        grid[8][i] = bits[i]
    grid[8][7] = bits[6]
    grid[8][8] = bits[7]
    grid[7][8] = bits[8]
    for i in range(9, 15):
        grid[14 - i][8] = bits[i]
    for i in range(8):
        grid[size - 1 - i][8] = bits[i]
    for i in range(8, 15):
        grid[8][size - 15 + i] = bits[i]


def _penalty(grid):
    size = len(grid)
    score = 0
    for r in range(size):
        run = 1
        for c in range(1, size):
            if grid[r][c] == grid[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += run - 2
                run = 1
        if run >= 5:
            score += run - 2
    for c in range(size):
        run = 1
        for r in range(1, size):
            if grid[r][c] == grid[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += run - 2
                run = 1
        if run >= 5:
            score += run - 2
    dark = sum(sum(row) for row in grid)
    total = size * size
    score += abs(dark * 100 // total - 50) // 5 * 10
    return score


def _mask_fn(mask, r, c):
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask == 5:
        return (r * c) % 2 + (r * c) % 3 == 0
    if mask == 6:
        return ((r * c) % 2 + (r * c) % 3) % 2 == 0
    return ((r + c) % 2 + (r * c) % 3) % 2 == 0


def matrix(text):
    raw = text.encode("utf-8")
    ver = _pick_version(len(raw))
    size = 17 + ver * 4
    grid = [[0] * size for _ in range(size)]
    used = [[False] * size for _ in range(size)]

    _place_finder(grid, used, 0, 0)
    _place_finder(grid, used, 0, size - 7)
    _place_finder(grid, used, size - 7, 0)

    centers = _VERSIONS[ver][3]
    for r in centers:
        for c in centers:
            if not used[r][c]:
                _place_alignment(grid, used, r, c)

    for i in range(8, size - 8):
        if not used[6][i]:
            grid[6][i] = 1 if i % 2 == 0 else 0
            used[6][i] = True
        if not used[i][6]:
            grid[i][6] = 1 if i % 2 == 0 else 0
            used[i][6] = True

    # Dark module
    grid[size - 8][8] = 1
    used[size - 8][8] = True

    # Reserve format info cells
    for i in range(9):
        if i != 6:
            used[8][i] = True
            used[i][8] = True
    for i in range(8):
        used[size - 1 - i][8] = True
        used[8][size - 8 + i] = True

    bits = _encode_data(raw, ver)
    bit_idx = 0
    up = True
    c = size - 1
    while c > 0:
        if c == 6:
            c -= 1
        rows = range(size - 1, -1, -1) if up else range(size)
        for r in rows:
            for dc in (0, -1):
                cc = c + dc
                if not used[r][cc]:
                    grid[r][cc] = bits[bit_idx] if bit_idx < len(bits) else 0
                    bit_idx += 1
        up = not up
        c -= 2

    best_grid, best_score = None, None
    for mask in range(8):
        cand = [row[:] for row in grid]
        for r in range(size):
            for col in range(size):
                if not used[r][col] and _mask_fn(mask, r, col):
                    cand[r][col] ^= 1
        _apply_format(cand, mask)
        s = _penalty(cand)
        if best_score is None or s < best_score:
            best_grid, best_score = cand, s
    return best_grid


def svg(text, box=4):
    """Return a standalone crisp SVG string for the QR code of `text`."""
    grid = matrix(text)
    n = len(grid)
    pad = 4
    dim = (n + pad * 2) * box
    rects = []
    for r in range(n):
        for c in range(n):
            if grid[r][c]:
                rects.append(f'<rect x="{(c + pad) * box}" y="{(r + pad) * box}" width="{box}" height="{box}"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" width="{dim}" height="{dim}" '
        f'role="img" aria-label="QR code">'
        f'<rect width="{dim}" height="{dim}" fill="#ffffff"/>'
        f'<g fill="#111827">{"".join(rects)}</g></svg>'
    )

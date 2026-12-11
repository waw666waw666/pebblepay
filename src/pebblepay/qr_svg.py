"""Pure-Python ISO/IEC 18004 QR Code encoder (Byte Mode, ECC Level M, Versions 1–16) and SVG renderer.

Zero third-party QR dependencies. Produces standards-compliant scannable QR matrices and
crisp vector SVGs for Solana Pay Transfer Requests and Transaction Request URLs up to 450 UTF-8 bytes.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape


@dataclass(frozen=True)
class _VersionSpec:
    version: int
    total_codewords: int
    ecc_per_block: int
    g1_blocks: int
    g1_data: int
    g2_blocks: int
    g2_data: int
    remainder_bits: int
    alignment_centers: tuple[int, ...]

    @property
    def size(self) -> int:
        return 17 + 4 * self.version

    @property
    def total_data_codewords(self) -> int:
        return self.g1_blocks * self.g1_data + self.g2_blocks * self.g2_data

    @property
    def count_indicator_bits(self) -> int:
        return 8 if self.version <= 9 else 16

    @property
    def max_byte_payload(self) -> int:
        # 4-bit mode indicator + count indicator bits
        overhead_bits = 4 + self.count_indicator_bits
        return (self.total_data_codewords * 8 - overhead_bits) // 8


# ISO/IEC 18004 Table 9 (ECC Level M) & Annex E (Alignment patterns), Versions 1–16
_VERSION_SPECS_M: tuple[_VersionSpec, ...] = (
    _VersionSpec(1, 26, 10, 1, 16, 0, 0, 0, ()),
    _VersionSpec(2, 44, 16, 1, 28, 0, 0, 7, (6, 18)),
    _VersionSpec(3, 70, 26, 1, 44, 0, 0, 7, (6, 22)),
    _VersionSpec(4, 100, 18, 2, 32, 0, 0, 7, (6, 26)),
    _VersionSpec(5, 134, 24, 2, 43, 0, 0, 7, (6, 30)),
    _VersionSpec(6, 172, 16, 4, 27, 0, 0, 7, (6, 34)),
    _VersionSpec(7, 196, 18, 4, 31, 0, 0, 0, (6, 22, 38)),
    _VersionSpec(8, 242, 22, 2, 38, 2, 39, 0, (6, 24, 42)),
    _VersionSpec(9, 292, 22, 3, 36, 2, 37, 0, (6, 26, 46)),
    _VersionSpec(10, 346, 26, 4, 43, 1, 44, 0, (6, 28, 50)),
    _VersionSpec(11, 404, 30, 1, 50, 4, 51, 0, (6, 30, 54)),
    _VersionSpec(12, 466, 22, 6, 36, 2, 37, 0, (6, 32, 58)),
    _VersionSpec(13, 532, 22, 8, 37, 1, 38, 0, (6, 34, 62)),
    _VersionSpec(14, 581, 24, 4, 40, 5, 41, 3, (6, 26, 46, 66)),
    _VersionSpec(15, 655, 24, 5, 41, 5, 42, 3, (6, 26, 48, 70)),
    _VersionSpec(16, 733, 28, 7, 45, 3, 46, 3, (6, 26, 50, 74)),
)

# GF(256) lookup tables with primitive polynomial 0x11D (x^8 + x^4 + x^3 + x^2 + 1)
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256


def _init_gf_tables() -> None:
    val = 1
    for i in range(255):
        _GF_EXP[i] = val
        _GF_LOG[val] = i
        val <<= 1
        if val & 0x100:
            val ^= 0x11D
    for i in range(255, 512):
        _GF_EXP[i] = _GF_EXP[i - 255]


_init_gf_tables()


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        nxt = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, root)
        poly = nxt
    return poly


def _rs_encode(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_generator_poly(ec_len)
    rem = list(data) + [0] * ec_len
    for i in range(len(data)):
        factor = rem[i]
        if factor != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], factor)
    return rem[len(data) :]


def _select_version(byte_len: int) -> _VersionSpec:
    for spec in _VERSION_SPECS_M:
        if byte_len <= spec.max_byte_payload:
            return spec
    max_cap = _VERSION_SPECS_M[-1].max_byte_payload
    raise ValueError(
        f"QR payload too long ({byte_len} UTF-8 bytes); maximum supported for Version 16-M is {max_cap} bytes."
    )


def _encode_data_codewords(payload: bytes, spec: _VersionSpec) -> list[int]:
    bits: list[int] = []

    def append_bits(value: int, width: int) -> None:
        for shift in range(width - 1, -1, -1):
            bits.append((value >> shift) & 1)

    # Mode indicator: Byte Mode = 0100
    append_bits(0b0100, 4)
    append_bits(len(payload), spec.count_indicator_bits)
    for b in payload:
        append_bits(b, 8)

    total_data_bits = spec.total_data_codewords * 8
    terminator_len = min(4, total_data_bits - len(bits))
    append_bits(0, terminator_len)

    # Pad to byte boundary
    if len(bits) % 8 != 0:
        append_bits(0, 8 - (len(bits) % 8))

    codewords: list[int] = []
    for i in range(0, len(bits), 8):
        byte_val = 0
        for j in range(8):
            byte_val = (byte_val << 1) | bits[i + j]
        codewords.append(byte_val)

    pad_cycle = (0xEC, 0x11)
    pad_idx = 0
    while len(codewords) < spec.total_data_codewords:
        codewords.append(pad_cycle[pad_idx & 1])
        pad_idx += 1

    return codewords


def _interleave_blocks(data_codewords: list[int], spec: _VersionSpec) -> list[int]:
    data_blocks: list[list[int]] = []
    ecc_blocks: list[list[int]] = []
    offset = 0

    for _ in range(spec.g1_blocks):
        blk = data_codewords[offset : offset + spec.g1_data]
        offset += spec.g1_data
        data_blocks.append(blk)
        ecc_blocks.append(_rs_encode(blk, spec.ecc_per_block))

    for _ in range(spec.g2_blocks):
        blk = data_codewords[offset : offset + spec.g2_data]
        offset += spec.g2_data
        data_blocks.append(blk)
        ecc_blocks.append(_rs_encode(blk, spec.ecc_per_block))

    stream: list[int] = []
    max_data_len = max(len(b) for b in data_blocks)
    for col in range(max_data_len):
        for blk in data_blocks:
            if col < len(blk):
                stream.append(blk[col])

    for col in range(spec.ecc_per_block):
        for blk in ecc_blocks:
            stream.append(blk[col])

    # Expand bytes to bits and append ISO remainder zero bits
    out_bits: list[int] = []
    for cw in stream:
        for shift in range(7, -1, -1):
            out_bits.append((cw >> shift) & 1)
    out_bits.extend([0] * spec.remainder_bits)
    return out_bits


def _compute_format_bits_m(mask: int) -> int:
    # ECC Level M indicator = 00; combined with 3-bit mask -> 5-bit value
    data = (0b00 << 3) | (mask & 0b111)
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ (0x537 if (rem >> 9) & 1 else 0)
    raw = ((data << 10) | rem) ^ 0x5412
    return raw


def _compute_version_bits(version: int) -> int:
    rem = version
    for _ in range(12):
        rem = (rem << 1) ^ (0x1F25 if (rem >> 11) & 1 else 0)
    return (version << 12) | rem


def _build_base_matrix(spec: _VersionSpec) -> tuple[list[list[bool]], list[list[bool]]]:
    size = spec.size
    modules = [[False] * size for _ in range(size)]
    is_function = [[False] * size for _ in range(size)]

    def set_fn(r: int, c: int, dark: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            modules[r][c] = dark
            is_function[r][c] = True

    # 1. Three 7x7 finder patterns + 1-module white separators
    for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_core = 2 <= dr <= 4 and 2 <= dc <= 4
                    set_fn(r, c, in_outer and (on_border or in_core))

    # 2. Timing patterns on row 6 and column 6
    for i in range(8, size - 8):
        dark = (i % 2) == 0
        set_fn(6, i, dark)
        set_fn(i, 6, dark)

    # 3. Alignment patterns (5x5)
    for r_center in spec.alignment_centers:
        for c_center in spec.alignment_centers:
            # Skip positions overlapping any of the 3 finder patterns
            if (r_center <= 8 and c_center <= 8) or (
                r_center <= 8 and c_center >= size - 9
            ) or (r_center >= size - 9 and c_center <= 8):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dist = max(abs(dr), abs(dc))
                    set_fn(r_center + dr, c_center + dc, dist != 1)

    # 4. Reserve format information modules + fixed dark module
    for i in range(9):
        if i != 6:
            set_fn(8, i, False)
            set_fn(i, 8, False)
    for i in range(size - 8, size):
        set_fn(8, i, False)
        set_fn(i, 8, False)
    set_fn(size - 8, 8, True)  # Fixed dark module

    # 5. Version information (Versions 7–12)
    if spec.version >= 7:
        vbits = _compute_version_bits(spec.version)
        for i in range(18):
            dark = bool((vbits >> i) & 1)
            a = size - 11 + (i % 3)
            b = i // 3
            set_fn(a, b, dark)
            set_fn(b, a, dark)

    return modules, is_function


def _place_codewords(
    modules: list[list[bool]], is_function: list[list[bool]], bit_stream: list[int]
) -> None:
    size = len(modules)
    bit_idx = 0
    upward = True
    col = size - 1

    while col > 0:
        if col == 6:
            col -= 1
        row_range = range(size - 1, -1, -1) if upward else range(size)
        for r in row_range:
            for dc in (0, -1):
                c = col + dc
                if not is_function[r][c]:
                    if bit_idx < len(bit_stream):
                        modules[r][c] = bool(bit_stream[bit_idx])
                        bit_idx += 1
                    else:
                        modules[r][c] = False
        upward = not upward
        col -= 2


def _mask_condition(mask: int, r: int, c: int) -> bool:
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
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _write_format_bits(modules: list[list[bool]], mask: int) -> None:
    size = len(modules)
    fmt = _compute_format_bits_m(mask)

    # Copy 1 (around top-left finder): MSB bit 14 -> LSB bit 0
    coords_copy1 = (
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5),
        (8, 7), (8, 8), (7, 8),
        (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    )
    for idx, (r, c) in enumerate(coords_copy1):
        modules[r][c] = bool((fmt >> (14 - idx)) & 1)

    # Copy 2 (bottom-left vertical bits 14..8, top-right horizontal bits 7..0)
    for idx in range(7):
        modules[size - 1 - idx][8] = bool((fmt >> (14 - idx)) & 1)
    modules[size - 8][8] = True
    for idx in range(8):
        modules[8][size - 8 + idx] = bool((fmt >> (7 - idx)) & 1)


def _penalty_score(modules: list[list[bool]]) -> int:
    size = len(modules)
    score = 0

    # N1: Adjacent modules in row/column of same color (>= 5)
    for r in range(size):
        run_color = modules[r][0]
        run_len = 1
        for c in range(1, size):
            if modules[r][c] == run_color:
                run_len += 1
            else:
                if run_len >= 5:
                    score += 3 + (run_len - 5)
                run_color = modules[r][c]
                run_len = 1
        if run_len >= 5:
            score += 3 + (run_len - 5)

    for c in range(size):
        run_color = modules[0][c]
        run_len = 1
        for r in range(1, size):
            if modules[r][c] == run_color:
                run_len += 1
            else:
                if run_len >= 5:
                    score += 3 + (run_len - 5)
                run_color = modules[r][c]
                run_len = 1
        if run_len >= 5:
            score += 3 + (run_len - 5)

    # N2: 2x2 blocks of same color
    for r in range(size - 1):
        row0 = modules[r]
        row1 = modules[r + 1]
        for c in range(size - 1):
            v = row0[c]
            if v == row0[c + 1] == row1[c] == row1[c + 1]:
                score += 3

    # N3: Finder-like 1:1:3:1:1 patterns (with 4 light modules on either side)
    p1 = (True, False, True, True, True, False, True, False, False, False, False)
    p2 = (False, False, False, False, True, False, True, True, True, False, True)
    for r in range(size):
        row = modules[r]
        for c in range(size - 10):
            seg = tuple(row[c : c + 11])
            if seg == p1 or seg == p2:
                score += 40
    for c in range(size):
        col = [modules[r][c] for r in range(size)]
        for r in range(size - 10):
            seg = tuple(col[r : r + 11])
            if seg == p1 or seg == p2:
                score += 40

    # N4: Balance of dark modules
    dark_count = sum(1 for r in range(size) for c in range(size) if modules[r][c])
    total = size * size
    pct = (dark_count * 100) / total
    k = int(abs(pct - 50) // 5)
    score += k * 10
    return score


def encode_qr_matrix(data: str) -> list[list[bool]]:
    """Encode a UTF-8 string into an ISO/IEC 18004 QR Code matrix (ECC Level M, V1–V12)."""
    if not isinstance(data, str) or not data:
        raise ValueError("QR input data must be a non-empty string.")
    payload = data.encode("utf-8")
    spec = _select_version(len(payload))
    data_cw = _encode_data_codewords(payload, spec)
    bit_stream = _interleave_blocks(data_cw, spec)

    base_modules, is_function = _build_base_matrix(spec)
    _place_codewords(base_modules, is_function, bit_stream)

    size = spec.size
    best_mask = 0
    best_score = 10**9
    best_matrix: list[list[bool]] | None = None

    for mask in range(8):
        cand = [row[:] for row in base_modules]
        for r in range(size):
            for c in range(size):
                if not is_function[r][c] and _mask_condition(mask, r, c):
                    cand[r][c] = not cand[r][c]
        _write_format_bits(cand, mask)
        sc = _penalty_score(cand)
        if sc < best_score:
            best_score = sc
            best_mask = mask
            best_matrix = cand

    assert best_matrix is not None
    _write_format_bits(best_matrix, best_mask)
    return best_matrix


def render_qr_svg(
    data: str,
    *,
    module_size: int = 6,
    border: int = 3,
    fg: str = "#111827",
    bg: str = "#FFFFFF",
) -> str:
    """Render a UTF-8 string as a crisp, scannable standalone SVG QR Code."""
    if module_size < 1 or border < 0:
        raise ValueError("module_size must be >= 1 and border must be >= 0.")
    matrix = encode_qr_matrix(data)
    n = len(matrix)
    dim = (n + 2 * border) * module_size

    # Compact single-path rendering using horizontal runs per row
    parts: list[str] = []
    for r, row in enumerate(matrix):
        y = (r + border) * module_size
        c = 0
        while c < n:
            if row[c]:
                start = c
                while c < n and row[c]:
                    c += 1
                x = (start + border) * module_size
                w = (c - start) * module_size
                parts.append(f"M{x} {y}h{w}v{module_size}h-{w}z")
            else:
                c += 1

    path_d = "".join(parts)
    fg_safe = escape(fg, quote=True)
    bg_safe = escape(bg, quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        f'width="{dim}" height="{dim}" role="img" aria-label="Solana Pay QR Code" '
        f'shape-rendering="crispEdges">'
        f'<rect width="{dim}" height="{dim}" fill="{bg_safe}"/>'
        f'<path d="{path_d}" fill="{fg_safe}"/>'
        f"</svg>"
    )

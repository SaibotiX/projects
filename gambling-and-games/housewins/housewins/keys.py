"""The keys of a jar: a Monero wallet made here, so that its spend key can be locked and forgotten."""

import secrets

ORDER = 2**252 + 27742317777372353535851937790883648493
MASK = (1 << 64) - 1
PREFIX = {"regtest": 18, "stagenet": 24}


def _round_constants():
    state, out = 1, []
    for _ in range(24):
        value = 0
        for j in range(7):
            if state & 1:
                value |= 1 << ((1 << j) - 1)
            state = (state << 1) ^ (0x171 if state & 0x80 else 0)
        out.append(value)
    return out


ROUNDS = _round_constants()


def _rotate(value: int, by: int) -> int:
    return ((value << by) | (value >> (64 - by))) & MASK if by else value


def keccak(data: bytes) -> bytes:
    """Keccak-256 with the padding from before SHA-3 was standardised, as Monero uses it."""
    data = bytearray(data) + b"\x01" + bytes(135 - len(data) % 136)
    data[-1] |= 0x80
    lanes = [[0] * 5 for _ in range(5)]
    for start in range(0, len(data), 136):
        for i in range(17):
            at = start + 8 * i
            lanes[i % 5][i // 5] ^= int.from_bytes(data[at : at + 8], "little")
        for constant in ROUNDS:
            c = [a[0] ^ a[1] ^ a[2] ^ a[3] ^ a[4] for a in lanes]
            d = [c[x - 1] ^ _rotate(c[(x + 1) % 5], 1) for x in range(5)]
            lanes = [[lane ^ d[x] for lane in lanes[x]] for x in range(5)]
            x, y, current = 1, 0, lanes[1][0]
            for t in range(24):
                x, y = y, (2 * x + 3 * y) % 5
                current, lanes[x][y] = lanes[x][y], _rotate(current, (t + 1) * (t + 2) // 2 % 64)
            for y in range(5):
                row = [lanes[x][y] for x in range(5)]
                for x in range(5):
                    lanes[x][y] = row[x] ^ (~row[(x + 1) % 5] & MASK & row[(x + 2) % 5])
            lanes[0][0] ^= constant
    return b"".join(lanes[i % 5][i // 5].to_bytes(8, "little") for i in range(4))


P = 2**255 - 19
D = -121665 * pow(121666, -1, P) % P
BASE = (
    15112221349535400772501151409588531511454012693041857206046113283949847762202,
    46316835694926478169428394003475163141307993866256225615783033603165251855960,
)


def _add(a, b):
    (x1, y1), (x2, y2) = a, b
    t = D * x1 * x2 * y1 * y2 % P
    return (
        (x1 * y2 + x2 * y1) * pow(1 + t, -1, P) % P,
        (y1 * y2 + x1 * x2) * pow(1 - t, -1, P) % P,
    )


def public(secret: int) -> bytes:
    point, step = (0, 1), BASE
    while secret:
        if secret & 1:
            point = _add(point, step)
        step, secret = _add(step, step), secret >> 1
    return (point[1] | (point[0] & 1) << 255).to_bytes(32, "little")


ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _base58(data: bytes) -> str:
    out = ""
    for start in range(0, len(data), 8):
        block = data[start : start + 8]
        number, size = int.from_bytes(block, "big"), {8: 11, 5: 7}[len(block)]
        text = ""
        for _ in range(size):
            number, digit = divmod(number, 58)
            text = ALPHABET[digit] + text
        out += text
    return out


def new_spend_key() -> bytes:
    return (secrets.randbelow(ORDER - 1) + 1).to_bytes(32, "little")


def view_key(spend: bytes) -> bytes:
    """Derived the way Monero's own wallets do it, so the spend key alone restores the wallet."""
    return (int.from_bytes(keccak(spend), "little") % ORDER).to_bytes(32, "little")


def address(spend: bytes, network: str) -> str:
    spend_public = public(int.from_bytes(spend, "little"))
    view_public = public(int.from_bytes(view_key(spend), "little"))
    body = bytes([PREFIX[network]]) + spend_public + view_public
    return _base58(body + keccak(body)[:4])

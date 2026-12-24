"""Keccak-256, the ed25519 group, Monero addresses and the receiver's side of one-time keys.

Pure Python and not constant time. It only ever handles the private view key, which can reveal
incoming payments but never spend them.
"""
from dataclasses import dataclass

Q = 2**255 - 19
L = 2**252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, -1, Q) % Q
SQRT_M1 = pow(2, (Q - 1) // 4, Q)


# --- keccak-256 with the original padding ------------------------------------------------------

_MASK = 2**64 - 1


def _round_constants():
    out, r = [], 1
    for _ in range(24):
        rc = 0
        for j in range(7):
            r = ((r << 1) ^ ((r >> 7) * 0x71)) % 256
            if r & 2:
                rc ^= 1 << ((1 << j) - 1)
        out.append(rc)
    return out


_RC = _round_constants()


def _rol(v, n):
    n %= 64
    return ((v << n) | (v >> (64 - n))) & _MASK if n else v


def _permute(a):
    for rc in _RC:
        c = [a[x] ^ a[x + 5] ^ a[x + 10] ^ a[x + 15] ^ a[x + 20] for x in range(5)]
        d = [c[(x + 4) % 5] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
        a = [a[i] ^ d[i % 5] for i in range(25)]
        x, y, cur = 1, 0, a[1]
        for t in range(24):
            x, y = y, (2 * x + 3 * y) % 5
            cur, a[x + 5 * y] = a[x + 5 * y], _rol(cur, (t + 1) * (t + 2) // 2)
        for y in range(0, 25, 5):
            row = a[y:y + 5]
            for x in range(5):
                a[y + x] = row[x] ^ (~row[(x + 1) % 5] & _MASK & row[(x + 2) % 5])
        a[0] ^= rc
    return a


def keccak(data: bytes) -> bytes:
    rate = 136
    data += b"\x01" + bytes(rate - 1 - len(data) % rate)
    data = data[:-1] + bytes([data[-1] | 0x80])
    state = [0] * 25
    for pos in range(0, len(data), rate):
        for i in range(rate // 8):
            state[i] ^= int.from_bytes(data[pos + 8 * i:pos + 8 * i + 8], "little")
        state = _permute(state)
    return b"".join(w.to_bytes(8, "little") for w in state[:4])


# --- ed25519 group, extended coordinates -------------------------------------------------------

IDENTITY = (0, 1, 1, 0)


def add(p, q):
    a = (p[1] - p[0]) * (q[1] - q[0]) % Q
    b = (p[1] + p[0]) * (q[1] + q[0]) % Q
    c = 2 * D * p[3] * q[3] % Q
    d = 2 * p[2] * q[2] % Q
    e, f, g, h = b - a, d - c, d + c, b + a
    return e * f % Q, g * h % Q, f * g % Q, e * h % Q


def neg(p):
    return -p[0] % Q, p[1], p[2], -p[3] % Q


def mul(k: int, p):
    k %= L
    out = IDENTITY
    while k:
        if k & 1:
            out = add(out, p)
        p = add(p, p)
        k >>= 1
    return out


def enc(p) -> bytes:
    zi = pow(p[2], -1, Q)
    x, y = p[0] * zi % Q, p[1] * zi % Q
    return (y | (x & 1) << 255).to_bytes(32, "little")


def dec(b: bytes):
    n = int.from_bytes(b, "little")
    y, sign = n & (2**255 - 1), n >> 255
    u, v = (y * y - 1) % Q, (D * y * y + 1) % Q
    x = u * pow(v, 3, Q) * pow(u * pow(v, 7, Q), (Q - 5) // 8, Q) % Q
    if (v * x * x - u) % Q:
        x = x * SQRT_M1 % Q
    if (v * x * x - u) % Q:
        raise ValueError("not a curve point")
    if x & 1 != sign:
        x = -x % Q
    return x, y, 1, x * y % Q


G = dec(b"\x58" + b"\x66" * 31)
H = dec(bytes.fromhex("8b655970153799af2aeadc9ff1add0ea6c7251d54154cfa92c173a0dd39c1f94"))


def scalar(b: bytes) -> int:
    return int.from_bytes(b, "little") % L


def sbytes(n: int) -> bytes:
    return (n % L).to_bytes(32, "little")



def hash_scalar(data: bytes) -> int:
    return scalar(keccak(data))


def varint(n: int) -> bytes:
    out = bytearray()
    while n >= 0x80:
        out.append(n & 0x7F | 0x80)
        n >>= 7
    out.append(n)
    return bytes(out)


class Reader:
    def __init__(self, data: bytes):
        self.data, self.pos = data, 0

    def take(self, n: int) -> bytes:
        out = self.data[self.pos:self.pos + n]
        if len(out) != n:
            raise ValueError("truncated data")
        self.pos += n
        return out

    def varint(self) -> int:
        n = shift = 0
        while True:
            b = self.take(1)[0]
            n |= (b & 0x7F) << shift
            if b < 0x80:
                return n
            shift += 7


# --- addresses ---------------------------------------------------------------------------------

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BLOCK = {11: 8, 10: 7, 9: 6, 7: 5, 6: 4, 5: 3, 3: 2, 2: 1}
# network byte -> (network, kind). Regtest uses the mainnet bytes.
PREFIXES = {18: ("mainnet", "standard"), 19: ("mainnet", "integrated"),
            42: ("mainnet", "subaddress"), 53: ("testnet", "standard"),
            54: ("testnet", "integrated"), 63: ("testnet", "subaddress"),
            24: ("stagenet", "standard"), 25: ("stagenet", "integrated"),
            36: ("stagenet", "subaddress")}


@dataclass(frozen=True)
class Address:
    network: str
    kind: str
    spend: bytes
    view: bytes


def decode_address(text: str) -> Address:
    raw = b""
    try:
        for i in range(0, len(text), 11):
            part, n = text[i:i + 11], 0
            for ch in part:
                n = n * 58 + _B58.index(ch)
            raw += n.to_bytes(_BLOCK[len(part)], "big")
    except (ValueError, KeyError, OverflowError):
        raise ValueError("not a Monero address") from None
    if len(raw) not in (69, 77) or keccak(raw[:-4])[:4] != raw[-4:]:
        raise ValueError("not a Monero address, or its checksum is wrong")
    if raw[0] not in PREFIXES:
        raise ValueError("unknown Monero network byte")
    network, kind = PREFIXES[raw[0]]
    return Address(network, kind, raw[1:33], raw[33:65])


def subaddress_spend_key(view_secret: int, spend_public: bytes, major: int, minor: int) -> bytes:
    """D = B + Hs("SubAddr" || a || major || minor) G; index (0, 0) is the main address."""
    if (major, minor) == (0, 0):
        return spend_public
    m = hash_scalar(b"SubAddr\0" + sbytes(view_secret) + major.to_bytes(4, "little")
                    + minor.to_bytes(4, "little"))
    return enc(add(dec(spend_public), mul(m, G)))

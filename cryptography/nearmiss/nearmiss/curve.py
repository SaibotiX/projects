"""Ed25519 group, Keccak and Monero's hash-to-point, on test values only: nothing is constant time.

A point is an affine pair (x, y), so results compare, hash and memoise directly.
"""

import hashlib
from functools import lru_cache

P = 2**255 - 19
L = 2**252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, -1, P) % P
SQRT_M1 = pow(2, (P - 1) // 4, P)
IDENTITY = (0, 1)

_MASK = 2**64 - 1
_ROTATION = (0, 1, 62, 28, 27, 36, 44, 6, 55, 20, 3, 10, 43, 25, 39, 41, 45, 15, 21, 8, 18, 2, 61, 56, 14)


def _round_constants():
    constants, register = [], 1
    for _ in range(24):
        value = 0
        for j in range(7):
            if register & 1:
                value |= 1 << ((1 << j) - 1)
            register = (register << 1) ^ ((register >> 7) * 0x171)
        constants.append(value)
    return constants


_ROUNDS = _round_constants()


def _permute(a):
    for constant in _ROUNDS:
        c = [a[x] ^ a[x + 5] ^ a[x + 10] ^ a[x + 15] ^ a[x + 20] for x in range(5)]
        d = [c[x - 1] ^ ((c[(x + 1) % 5] << 1 | c[(x + 1) % 5] >> 63) & _MASK) for x in range(5)]
        b = [0] * 25
        for i in range(25):
            v, r, x, y = a[i] ^ d[i % 5], _ROTATION[i], i % 5, i // 5
            b[y + 5 * ((2 * x + 3 * y) % 5)] = (v << r | v >> (64 - r)) & _MASK
        a = [b[i] ^ (~b[i - i % 5 + (i + 1) % 5] & b[i - i % 5 + (i + 2) % 5]) for i in range(25)]
        a[0] ^= constant
    return a


@lru_cache(200_000)
def keccak256(data):
    """The original Keccak with padding byte 0x01, as Monero uses it; SHA3-256 pads with 0x06."""
    rate = 136
    padded = bytearray(data) + bytes(rate - len(data) % rate)
    padded[len(data)] ^= 0x01
    padded[-1] ^= 0x80
    state = [0] * 25
    for start in range(0, len(padded), rate):
        for i in range(17):
            state[i] ^= int.from_bytes(padded[start + 8 * i:start + 8 * i + 8], "little")
        state = _permute(state)
    return b"".join(word.to_bytes(8, "little") for word in state[:4])


def _add(p, q):
    x1, y1, z1, t1 = p
    x2, y2, z2, t2 = q
    a, b = (y1 - x1) * (y2 - x2) % P, (y1 + x1) * (y2 + x2) % P
    c, d = 2 * D * t1 * t2 % P, 2 * z1 * z2 % P
    e, f, g, h = b - a, d - c, d + c, b + a
    return e * f % P, g * h % P, f * g % P, e * h % P


def _double(p):
    x, y, z, _ = p
    a, b, c = x * x % P, y * y % P, 2 * z * z % P
    h = a + b
    e, g = h - (x + y) ** 2 % P, a - b
    f = c + g
    return e * f % P, g * h % P, f * g % P, e * h % P


def _extend(p):
    return p[0], p[1], 1, p[0] * p[1] % P


def _flatten(p):
    inverse = pow(p[2], -1, P)
    return p[0] * inverse % P, p[1] * inverse % P


@lru_cache(200_000)
def mul(k, point):
    """k times point, for any k >= 0. k is not reduced, so torsion behaves as it does in real code."""
    table = [_extend(IDENTITY), _extend(point)]
    while len(table) < 16:
        table.append(_add(table[-1], table[1]))
    result = table[0]
    for shift in range((k.bit_length() + 3) // 4 * 4 - 4, -1, -4):
        result = _double(_double(_double(_double(result))))
        result = _add(result, table[k >> shift & 15])
    return _flatten(result)


def add(*points):
    total = _extend(IDENTITY)
    for point in points:
        total = _add(total, _extend(point))
    return _flatten(total)


def neg(point):
    return -point[0] % P, point[1]


def encode(point):
    return (point[1] | (point[0] & 1) << 255).to_bytes(32, "little")


@lru_cache(200_000)
def decode(data):
    """The point that 32 bytes encode; ValueError if they encode none."""
    value = int.from_bytes(data, "little")
    y, sign = value & (1 << 255) - 1, value >> 255
    if len(data) != 32 or y >= P:
        raise ValueError("not a point")
    u, v = (y * y - 1) % P, (D * y * y + 1) % P
    x = u * pow(v, 3, P) * pow(u * pow(v, 7, P), (P - 5) // 8, P) % P
    if (v * x * x - u) % P:
        x = x * SQRT_M1 % P
        if (v * x * x - u) % P:
            raise ValueError("not a point")
    if x & 1 != sign:
        x = -x % P
    return x, y


def elligator(data):
    """ge_fromfe_frombytes_vartime of Monero: 32 bytes to a curve point, before the factor 8."""
    a = 486662
    u = int.from_bytes(data, "little") % P
    v = 2 * u * u % P
    w = v + 1
    x = (w * w - 2 * a * a * u * u) % P
    r = w * pow(x, 3, P) * pow(w * pow(x, 7, P), (P - 5) // 8, P) % P
    x = r * r * x % P
    if (w - x) % P == 0:
        r, z, sign = r * _root(2 * a * (a + 2)) * u, -a * v, 0
    elif (w + x) % P == 0:
        r, z, sign = r * _root(-2 * a * (a + 2)) * u, -a * v, 0
    else:
        x = x * SQRT_M1 % P
        z, sign = -a, 1
        r = r * _root((SQRT_M1 if (w - x) % P == 0 else -SQRT_M1) * a * (a + 2))
    r %= P
    if r & 1 != sign:
        r = -r % P
    return _flatten((r * (z + w) % P, (z - w) % P, (z + w) % P, 0))


@lru_cache(None)
def _root(n):
    n %= P
    x = pow(n, (P + 3) // 8, P)
    if (x * x - n) % P:
        x = x * SQRT_M1 % P
    if (x * x - n) % P:
        raise ValueError("no square root")
    return x


@lru_cache(20_000)
def hash_to_point(data):
    return mul(8, elligator(keccak256(data)))


G = decode((4 * pow(5, -1, P) % P).to_bytes(32, "little"))
H = mul(8, decode(keccak256(encode(G))))


def sha3(data):
    return hashlib.sha3_256(data).digest()

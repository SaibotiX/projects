"""Ed25519 as Monero uses it: Keccak hashing, scalars, and hash-to-point. Points are 32 bytes."""

import secrets

from Crypto.Hash import keccak as _keccak
from nacl import bindings as na

L = 2**252 + 27742317777372353535851937790883648493
_Q = 2**255 - 19
_A = 486662
_SQRT_M1 = pow(2, (_Q - 1) // 4, _Q)


def keccak(*parts: bytes) -> bytes:
    h = _keccak.new(digest_bits=256)
    for part in parts:
        h.update(part)
    return h.digest()


def varint(n: int) -> bytes:
    out = bytearray()
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    return bytes(out + bytes([n]))


def scalar_bytes(n: int) -> bytes:
    return (n % L).to_bytes(32, "little")


def hash_to_scalar(*parts: bytes) -> int:
    return int.from_bytes(keccak(*parts), "little") % L


def random_scalar() -> int:
    return secrets.randbelow(L - 1) + 1


def base(n: int) -> bytes:
    return na.crypto_scalarmult_ed25519_base_noclamp(scalar_bytes(n))


def mul(n: int, point: bytes) -> bytes:
    """Raises for points outside the prime-order subgroup, so foreign input is safe to pass."""
    return na.crypto_scalarmult_ed25519_noclamp(scalar_bytes(n), point)


def add(p: bytes, q: bytes) -> bytes:
    return na.crypto_core_ed25519_add(p, q)


def sub(p: bytes, q: bytes) -> bytes:
    return na.crypto_core_ed25519_sub(p, q)


def _sqrt(n: int) -> int | None:
    root = pow(n, (_Q + 3) // 8, _Q)
    if root * root % _Q != n:
        root = root * _SQRT_M1 % _Q
    return root if root * root % _Q == n else None


def hash_to_point(data: bytes) -> bytes:
    """Monero's Hp: Keccak, then Elligator 2 as in ge_fromfe_frombytes_vartime, then times 8."""
    r = int.from_bytes(keccak(data), "little") % _Q
    v = 2 * r * r % _Q
    w = (v + 1) % _Q
    t = _A * (_A + 2) * w * pow(w * w - _A * _A * v, -1, _Q) % _Q
    root = _sqrt(2 * t % _Q)
    if root is not None:
        x, z, sign = root * r % _Q, -_A * v % _Q, 0
    else:
        x, z, sign = _sqrt(t), -_A % _Q, 1
    if x & 1 != sign:
        x = _Q - x
    z_inv = pow(z + w, -1, _Q)
    y = (z - w) * z_inv % _Q
    point = (y | (x & 1) << 255).to_bytes(32, "little")
    for _ in range(3):
        point = add(point, point)
    return point

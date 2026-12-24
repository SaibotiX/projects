"""The prime-order group of ed25519: scalars are ints mod L, points are 32-byte encodings.

Multiplication is libsodium's, which rejects any point outside the prime-order subgroup.
"""
import hashlib
import secrets

import nacl.bindings as sodium
from nacl.exceptions import CryptoError

L = 2**252 + 27742317777372353535851937790883648493
G = bytes.fromhex("5866666666666666666666666666666666666666666666666666666666666666")
# Monero's second generator, on which RingCT commits to amounts.
H = bytes.fromhex("8b655970153799af2aeadc9ff1add0ea6c7251d54154cfa92c173a0dd39c1f94")
_IDENTITY = bytes([1]) + bytes(31)
_P = 2**255 - 19


def _bytes(scalar):
    return (scalar % L).to_bytes(32, "little")


def add(p, q):
    return sodium.crypto_core_ed25519_add(p, q)


def sub(p, q):
    return sodium.crypto_core_ed25519_sub(p, q)


def mul(scalar, point):
    scalar %= L
    if scalar == 0:
        return _IDENTITY
    if point == G:
        return sodium.crypto_scalarmult_ed25519_base_noclamp(_bytes(scalar))
    return sodium.crypto_scalarmult_ed25519_noclamp(_bytes(scalar), point)


def msm(pairs):
    """Sum of scalar * point."""
    total = _IDENTITY
    for scalar, point in pairs:
        if scalar % L:
            total = add(total, mul(scalar, point))
    return total


def is_member(point):
    """True for a canonical, non-identity element of the prime-order subgroup."""
    return len(point) == 32 and bool(sodium.crypto_core_ed25519_is_valid_point(point))


def random_scalar():
    return secrets.randbelow(L - 1) + 1


def _framed(domain, parts):
    h = hashlib.blake2b()
    for part in (domain.encode(), *parts):
        h.update(len(part).to_bytes(8, "little"))
        h.update(part)
    return h


def digest(domain, *parts):
    return _framed(domain, parts).digest()


def hash_to_scalar(domain, *parts):
    return int.from_bytes(digest(domain, *parts), "little") % L or 1


def hash_to_point(domain, *parts):
    """A subgroup point whose discrete logarithm nobody knows. Variable time: public input only."""
    counter = 0
    while True:
        candidate = digest(domain, *parts, counter.to_bytes(4, "little"))[:32]
        counter += 1
        if int.from_bytes(candidate, "little") % 2**255 >= _P:
            continue
        try:
            point = candidate
            for _ in range(3):  # multiply by the cofactor
                point = add(point, point)
        except (CryptoError, RuntimeError):  # not on the curve
            continue
        if is_member(point):
            return point

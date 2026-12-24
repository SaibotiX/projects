"""The seal: a content key that opens only with the key image of one Monero output.

Notation: P = xG is the output's one-time key, V = Hp(P), and I = xV is its key image, which the
chain publishes when the output is spent and which nobody but the owner can compute before that.

1. offer  The seller makes LOCKS locks. Lock j has a secret m, a public point mG and a tag H(mU).
2. pick   The buyer names half of the locks at random; the seller reveals their m, so a wrong tag
          is caught. All tags of the other half being wrong has probability 1 / C(40, 20).
3. seal   For each remaining lock the seller gives Z = mU + I and the content key masked with
          H(mU), and proves in zero knowledge that Z holds the true key image of P.
4. open   Given any candidate key image I, mU = Z - I, and the tag says whether I was the right one.

The order matters: tags are fixed before the pick, and Z is given only after it, because an opened
lock together with its Z would reveal I. A seller must therefore answer one pick per offer, ever.
"""

import secrets

from . import curve
from .curve import L

LOCKS = 40
_U = curve.hash_to_point(b"spendseal second generator")


def _tag(point: bytes) -> str:
    return curve.keccak(b"spendseal tag", point).hex()


def _mask(key: bytes, point: bytes) -> bytes:
    pad = curve.keccak(b"spendseal wrap", point)
    return bytes(a ^ b for a, b in zip(key, pad, strict=True))


def new_locks() -> tuple[list[int], list[list[str]]]:
    """Returns the secrets, and the public [mG, tag] of each lock."""
    ms = [curve.random_scalar() for _ in range(LOCKS)]
    return ms, [[curve.base(m).hex(), _tag(curve.mul(m, _U))] for m in ms]


def random_pick() -> list[int]:
    return sorted(secrets.SystemRandom().sample(range(LOCKS), LOCKS // 2))


def is_pick(pick: object) -> bool:
    return (
        isinstance(pick, list)
        and all(type(j) is int and 0 <= j < LOCKS for j in pick)
        and len(pick) == len(set(pick)) == LOCKS // 2
    )


def _challenge(context: bytes, points: list[bytes]) -> int:
    return curve.hash_to_scalar(b"spendseal proof", context, *points)


def make(x: int, ms: list[int], pick: list[int], key: bytes, context: bytes) -> dict:
    output = curve.base(x)
    v = curve.hash_to_point(output)
    image = curve.mul(x, v)
    kx = curve.random_scalar()
    transcript = [output, curve.base(kx)]
    locks, nonces = {}, {}
    for j in sorted(set(range(LOCKS)) - set(pick)):
        point = curve.mul(ms[j], _U)
        z = curve.add(point, image)
        locks[str(j)] = [z.hex(), _mask(key, point).hex()]
        k = nonces[j] = curve.random_scalar()
        transcript += [curve.base(ms[j]), z, curve.base(k)]
        transcript.append(curve.add(curve.mul(k, _U), curve.mul(kx, v)))
    e = _challenge(context, transcript)
    return {
        "opened": {str(j): curve.scalar_bytes(ms[j]).hex() for j in pick},
        "locks": locks,
        "proof": {
            "e": curve.scalar_bytes(e).hex(),
            "x": curve.scalar_bytes(kx + e * x).hex(),
            "m": {str(j): curve.scalar_bytes(k + e * ms[j]).hex() for j, k in nonces.items()},
        },
    }


def verify(seal: dict, output: bytes, public: list[list[str]], pick: list[int], context: bytes):
    """Raises ValueError unless spending the output is certain to open this seal."""
    rest = sorted(set(range(LOCKS)) - set(pick))
    if len(public) != LOCKS or set(seal["opened"]) != {str(j) for j in pick}:
        raise ValueError("the seller did not open the locks that were picked")
    if set(seal["locks"]) != {str(j) for j in rest}:
        raise ValueError("the seal does not cover the remaining locks")
    for j in pick:
        m = int.from_bytes(bytes.fromhex(seal["opened"][str(j)]), "little")
        if [curve.base(m).hex(), _tag(curve.mul(m, _U))] != public[j]:
            raise ValueError("an opened lock is false: the seller tried to cheat")
    v = curve.hash_to_point(output)
    e = int.from_bytes(bytes.fromhex(seal["proof"]["e"]), "little")
    sx = int.from_bytes(bytes.fromhex(seal["proof"]["x"]), "little")
    sx_v = curve.mul(sx, v)
    transcript = [output, curve.sub(curve.base(sx), curve.mul(e, output))]
    for j in rest:
        m_public, z = bytes.fromhex(public[j][0]), bytes.fromhex(seal["locks"][str(j)][0])
        s = int.from_bytes(bytes.fromhex(seal["proof"]["m"][str(j)]), "little")
        transcript += [m_public, z, curve.sub(curve.base(s), curve.mul(e, m_public))]
        transcript.append(curve.sub(curve.add(curve.mul(s, _U), sx_v), curve.mul(e, z)))
    if e >= L or _challenge(context, transcript) != e:
        raise ValueError("the proof that the seal holds this payment's key image is false")


def open_with(image: bytes, public: list[list[str]], locks: dict) -> list[bytes]:
    """The content keys this key image yields: none if it is the image of another output. An honest
    seal yields the same key from every lock."""
    keys = []
    for j, (z, wrapped) in locks.items():
        point = curve.sub(bytes.fromhex(z), image)
        if _tag(point) == public[int(j)][1]:
            keys.append(_mask(bytes.fromhex(wrapped), point))
    return keys

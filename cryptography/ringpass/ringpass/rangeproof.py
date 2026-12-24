"""Bulletproof (Bünz et al. 2018): the commitment mask*G + value*H hides 0 <= value < 2^64."""
from .group import G, H, L, add, hash_to_point, hash_to_scalar, is_member, msm, mul, random_scalar

BITS = 64
ROUNDS = 6
SIZE = 32 * (4 + 2 * ROUNDS + 5)

_G = [hash_to_point("ringpass/range/g", bytes([i])) for i in range(BITS)]
_H = [hash_to_point("ringpass/range/h", bytes([i])) for i in range(BITS)]


class RangeProofError(ValueError):
    pass


def _inv(value):
    return pow(value, -1, L)


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b)) % L


def _powers(base, count=BITS):
    out = [1]
    for _ in range(count - 1):
        out.append(out[-1] * base % L)
    return out


class _Transcript:
    def __init__(self, commitment):
        self.state = commitment

    def challenge(self, label, *parts):
        value = hash_to_scalar("ringpass/range/" + label, self.state, *parts)
        self.state = value.to_bytes(32, "little")
        return value


def prove(value, mask):
    if not 0 <= value < 2**BITS:
        raise RangeProofError("value outside the range")
    commitment = add(mul(mask, G), mul(value, H)) if value else mul(mask, G)
    transcript = _Transcript(commitment)
    left = [(value >> i) & 1 for i in range(BITS)]
    right = [(bit - 1) % L for bit in left]
    blind_left = [random_scalar() for _ in range(BITS)]
    blind_right = [random_scalar() for _ in range(BITS)]
    alpha, rho, tau1, tau2 = (random_scalar() for _ in range(4))
    a = msm([(alpha, G), *zip(left, _G), *zip(right, _H)])
    s = msm([(rho, G), *zip(blind_left, _G), *zip(blind_right, _H)])
    y = transcript.challenge("y", a, s)
    z = transcript.challenge("z")
    ys = _powers(y)
    l0 = [(bit - z) % L for bit in left]
    r0 = [(ys[i] * (right[i] + z) + z * z * 2**i) % L for i in range(BITS)]
    r1 = [ys[i] * blind_right[i] % L for i in range(BITS)]
    t1 = (_dot(l0, r1) + _dot(blind_left, r0)) % L
    t2 = _dot(blind_left, r1)
    big_t1 = msm([(t1, H), (tau1, G)])
    big_t2 = msm([(t2, H), (tau2, G)])
    x = transcript.challenge("x", big_t1, big_t2)
    lx = [(l0[i] + x * blind_left[i]) % L for i in range(BITS)]
    rx = [(r0[i] + x * r1[i]) % L for i in range(BITS)]
    t = _dot(lx, rx)
    tau_x = (tau2 * x * x + tau1 * x + z * z * mask) % L
    mu = (alpha + rho * x) % L
    scalars = [n.to_bytes(32, "little") for n in (tau_x, mu, t)]
    w = transcript.challenge("w", *scalars)

    y_inverse = _powers(_inv(y))
    gs, hs = list(_G), [mul(y_inverse[i], _H[i]) for i in range(BITS)]
    rounds = []
    while len(lx) > 1:
        half = len(lx) // 2
        big_l = msm([*zip(lx[:half], gs[half:]), *zip(rx[half:], hs[:half]),
                     (w * _dot(lx[:half], rx[half:]), H)])
        big_r = msm([*zip(lx[half:], gs[:half]), *zip(rx[:half], hs[half:]),
                     (w * _dot(lx[half:], rx[:half]), H)])
        rounds += [big_l, big_r]
        u = transcript.challenge("u", big_l, big_r)
        ui = _inv(u)
        lx = [(lx[i] * u + lx[half + i] * ui) % L for i in range(half)]
        rx = [(rx[i] * ui + rx[half + i] * u) % L for i in range(half)]
        gs = [add(mul(ui, gs[i]), mul(u, gs[half + i])) for i in range(half)]
        hs = [add(mul(u, hs[i]), mul(ui, hs[half + i])) for i in range(half)]
    final = [n.to_bytes(32, "little") for n in (lx[0], rx[0])]
    return commitment, b"".join([a, s, big_t1, big_t2, *scalars, *rounds, *final])


def verify(commitment, proof):
    """Raises RangeProofError unless the proof holds. Points must be checked before use."""
    if len(proof) != SIZE:
        raise RangeProofError("wrong length")
    parts = [proof[i:i + 32] for i in range(0, SIZE, 32)]
    a, s, big_t1, big_t2 = parts[:4]
    scalars, rounds, final = parts[4:7], parts[7:-2], parts[-2:]
    tau_x, mu, t, last_l, last_r = (int.from_bytes(n, "little") for n in scalars + final)
    if max(tau_x, mu, t, last_l, last_r) >= L:
        raise RangeProofError("scalar not reduced")
    if not all(map(is_member, [commitment, a, s, big_t1, big_t2, *rounds])):
        raise RangeProofError("invalid point")
    transcript = _Transcript(commitment)
    y = transcript.challenge("y", a, s)
    z = transcript.challenge("z")
    x = transcript.challenge("x", big_t1, big_t2)
    w = transcript.challenge("w", *scalars)
    us = [transcript.challenge("u", *rounds[2 * i:2 * i + 2]) for i in range(ROUNDS)]

    ys = _powers(y)
    delta = ((z - z * z) * sum(ys) - z**3 * (2**BITS - 1)) % L
    if msm([(t, H), (tau_x, G)]) != msm([(z * z, commitment), (delta, H), (x, big_t1),
                                        (x * x, big_t2)]):
        raise RangeProofError("polynomial check failed")

    folded = [1] * BITS
    for i in range(BITS):
        for j, u in enumerate(us):
            bit = (i >> (ROUNDS - 1 - j)) & 1
            folded[i] = folded[i] * (u if bit else _inv(u)) % L
    y_inverse = _powers(_inv(y))
    lhs = [(1, a), (x, s)]
    for j, u in enumerate(us):
        lhs += [(u * u, rounds[2 * j]), (_inv(u * u), rounds[2 * j + 1])]
    rhs = [(mu, G), (w * (last_l * last_r - t), H)]
    for i in range(BITS):
        rhs.append((last_l * folded[i] + z, _G[i]))
        unfolded = last_r * _inv(folded[i]) - z * z * 2**i
        rhs.append((unfolded * y_inverse[i] - z, _H[i]))
    if msm(lhs) != msm(rhs):
        raise RangeProofError("inner product check failed")

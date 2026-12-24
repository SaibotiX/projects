"""Ed25519 with the raw scalars that Tor's key blinding needs and ordinary libraries hide."""
import hashlib

Q = 2**255 - 19
L = 2**252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, Q - 2, Q) % Q
SQRT_M1 = pow(2, (Q - 1) // 4, Q)


def _add(p, q):
    a = (p[1] - p[0]) * (q[1] - q[0]) % Q
    b = (p[1] + p[0]) * (q[1] + q[0]) % Q
    c = 2 * p[3] * q[3] * D % Q
    d = 2 * p[2] * q[2] % Q
    e, f, g, h = b - a, d - c, d + c, b + a
    return e * f % Q, g * h % Q, f * g % Q, e * h % Q


def _mul(k, p):
    r = (0, 1, 1, 0)
    while k:
        if k & 1:
            r = _add(r, p)
        p = _add(p, p)
        k >>= 1
    return r


def _encode(p):
    zi = pow(p[2], Q - 2, Q)
    x, y = p[0] * zi % Q, p[1] * zi % Q
    return (y | (x & 1) << 255).to_bytes(32, "little")


def _decode(b):
    n = int.from_bytes(b, "little")
    y, sign = n & (2**255 - 1), n >> 255
    if len(b) != 32 or y >= Q:
        raise ValueError("not a curve point")
    xx = (y * y - 1) * pow(D * y * y + 1, Q - 2, Q) % Q
    x = pow(xx, (Q + 3) // 8, Q)
    if (x * x - xx) % Q:
        x = x * SQRT_M1 % Q
    if (x * x - xx) % Q or (x == 0 and sign):
        raise ValueError("not a curve point")
    if x & 1 != sign:
        x = Q - x
    return x, y, 1, x * y % Q


BASE = _decode((4 * pow(5, Q - 2, Q) % Q).to_bytes(32, "little"))


def _clamp(b):
    return (int.from_bytes(b, "little") & ~7 & (2**254 - 1)) | 2**254


def _hash(*parts):
    return int.from_bytes(hashlib.sha512(b"".join(parts)).digest(), "little") % L


def expand(seed):
    """32 random bytes to the 64 bytes that Tor stores as a secret key."""
    h = hashlib.sha512(seed).digest()
    return _clamp(h[:32]).to_bytes(32, "little") + h[32:]


def public(expanded):
    return _encode(_mul(int.from_bytes(expanded[:32], "little"), BASE))


def sign(expanded, message):
    a, pub = int.from_bytes(expanded[:32], "little"), public(expanded)
    r = _hash(expanded[32:], message)
    big_r = _encode(_mul(r, BASE))
    return big_r + ((r + _hash(big_r, pub, message) * a) % L).to_bytes(32, "little")


def verify(pub, message, signature):
    try:
        a, r = _decode(pub), _decode(signature[:32])
    except ValueError:
        return False
    s = int.from_bytes(signature[32:], "little")
    if len(signature) != 64 or s >= L:
        return False
    k = _hash(signature[:32], pub, message)
    return _encode(_mul(s, BASE)) == _encode(_add(r, _mul(k, a)))


def _factor(pub, number, length):
    base = (b"(1511222134953540077250115140958853151145401269304185720604611328394984776"
            b"2202, 46316835694926478169428394003475163141307993866256225615783033603165251855960)")
    return _clamp(hashlib.sha3_256(
        b"Derive temporary signing key\0" + pub + base + b"key-blind"
        + number.to_bytes(8, "big") + length.to_bytes(8, "big")).digest())


def blind_public(pub, number, length):
    """The key under which an address is published in one time period."""
    return _encode(_mul(_factor(pub, number, length), _decode(pub)))


def blind_secret(expanded, number, length):
    """Never let this leave the owner: with the public factor it gives the identity key back."""
    a = int.from_bytes(expanded[:32], "little") * _factor(public(expanded), number, length) % L
    prefix = hashlib.sha512(b"Derive temporary signing key hash input" + expanded[32:]).digest()
    return a.to_bytes(32, "little") + prefix[:32]

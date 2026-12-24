"""Monero primitives needed to forge valid transactions an ordinary wallet refuses to make.

Pure Python and not constant time: only for keys of a private test chain.
"""
import secrets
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


def _sqrt(n):
    n %= Q
    r = pow(n, (Q + 3) // 8, Q)
    if (r * r - n) % Q:
        r = r * SQRT_M1 % Q
    if (r * r - n) % Q:
        raise ValueError("not a square")
    return r


_A = 486662


def hash_point(data: bytes):
    """Monero's hash to point: Elligator-like map of keccak(data), times the cofactor."""
    u = int.from_bytes(keccak(data), "little") % Q
    w = (2 * u * u + 1) % Q
    t = (w * w - 2 * _A * _A * u * u) % Q
    x = pow(w * pow(t, -1, Q), (Q + 3) // 8, Q)
    y = x * x * t % Q
    if y == w or (y + w) % Q == 0:
        x *= _sqrt((2 if y == w else -2) * _A * (_A + 2)) * u
        z, sign = -2 * _A * u * u, 0
    else:
        y = y * SQRT_M1 % Q
        x *= _sqrt((SQRT_M1 if y == w else -SQRT_M1) * _A * (_A + 2))
        z, sign = -_A, 1
    x %= Q
    if x & 1 != sign:
        x = -x % Q
    zz, yy = (z + w) % Q, (z - w) % Q
    # x, yy/zz are affine; bring them to extended coordinates.
    y = yy * pow(zz, -1, Q) % Q
    p = (x, y, 1, x * y % Q)
    for _ in range(3):
        p = add(p, p)
    return p


# --- addresses and one-time keys ---------------------------------------------------------------

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BLOCK = {11: 8, 10: 7, 9: 6, 7: 5, 6: 4, 5: 3, 3: 2, 2: 1}


@dataclass(frozen=True)
class Address:
    spend: bytes
    view: bytes
    subaddress: bool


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
    if raw[0] not in (18, 19, 42):
        raise ValueError("not a mainnet-format address, which is what a regtest chain uses")
    return Address(raw[1:33], raw[33:65], raw[0] == 42)


def shared_scalar(secret: int, public: bytes, index: int) -> int:
    """Hs(8 * secret * public || index), known to both sender and receiver."""
    return hash_scalar(enc(mul(8 * secret, dec(public))) + varint(index))


def onetime_key(shared: int, spend: bytes) -> bytes:
    return enc(add(mul(shared, G), dec(spend)))


def output_mask(shared: int) -> int:
    return hash_scalar(b"commitment_mask" + sbytes(shared))


def amount_pad(shared: int) -> int:
    return int.from_bytes(keccak(b"amount" + sbytes(shared))[:8], "little")


def subaddress_offset(view_secret: int, major: int, minor: int) -> int:
    if (major, minor) == (0, 0):
        return 0
    return hash_scalar(b"SubAddr\0" + sbytes(view_secret) + major.to_bytes(4, "little")
                       + minor.to_bytes(4, "little"))


# --- transactions: RingCT with CLSAG and Bulletproofs+ (rct type 6) ----------------------------

RCT_BULLETPROOF_PLUS = 6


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


@dataclass
class Input:
    offsets: list[int]
    key_image: bytes


@dataclass
class Output:
    key: bytes
    view_tag: bytes


@dataclass
class Tx:
    unlock_time: int
    inputs: list[Input]
    outputs: list[Output]
    extra: bytes
    fee: int
    amounts: list[bytes]
    commitments: list[bytes]
    proof: list[bytes]          # A, A1, B, r1, s1, d1
    proof_l: list[bytes]
    proof_r: list[bytes]
    clsags: list[bytes]
    pseudo_outs: list[bytes]

    @classmethod
    def parse(cls, blob: bytes) -> "Tx":
        r = Reader(blob)
        if r.varint() != 2:
            raise ValueError("not a version 2 transaction")
        unlock = r.varint()
        inputs = []
        for _ in range(r.varint()):
            if r.take(1) != b"\x02" or r.varint() != 0:
                raise ValueError("not a RingCT input")
            inputs.append(Input([r.varint() for _ in range(r.varint())], r.take(32)))
        outputs = []
        for _ in range(r.varint()):
            if r.varint() != 0 or r.take(1) != b"\x03":
                raise ValueError("not a view-tagged RingCT output")
            outputs.append(Output(r.take(32), r.take(1)))
        extra = r.take(r.varint())
        if r.take(1)[0] != RCT_BULLETPROOF_PLUS:
            raise ValueError("unexpected RingCT type")
        fee = r.varint()
        amounts = [r.take(8) for _ in outputs]
        commitments = [r.take(32) for _ in outputs]
        if r.varint() != 1:
            raise ValueError("expected one aggregated range proof")
        proof = [r.take(32) for _ in range(6)]
        proof_l = [r.take(32) for _ in range(r.varint())]
        proof_r = [r.take(32) for _ in range(r.varint())]
        clsags = [r.take(32 * (len(i.offsets) + 2)) for i in inputs]
        pseudo = [r.take(32) for _ in inputs]
        if r.pos != len(blob):
            raise ValueError("trailing data after the transaction")
        return cls(unlock, inputs, outputs, extra, fee, amounts, commitments, proof, proof_l,
                   proof_r, clsags, pseudo)

    def prefix(self) -> bytes:
        out = varint(2) + varint(self.unlock_time) + varint(len(self.inputs))
        for i in self.inputs:
            out += b"\x02\x00" + varint(len(i.offsets)) + b"".join(map(varint, i.offsets))
            out += i.key_image
        out += varint(len(self.outputs))
        for o in self.outputs:
            out += b"\x00\x03" + o.key + o.view_tag
        return out + varint(len(self.extra)) + self.extra

    def base(self) -> bytes:
        return (bytes([RCT_BULLETPROOF_PLUS]) + varint(self.fee) + b"".join(self.amounts)
                + b"".join(self.commitments))

    def prunable(self) -> bytes:
        return (varint(1) + b"".join(self.proof) + varint(len(self.proof_l))
                + b"".join(self.proof_l) + varint(len(self.proof_r)) + b"".join(self.proof_r)
                + b"".join(self.clsags) + b"".join(self.pseudo_outs))

    def blob(self) -> bytes:
        return self.prefix() + self.base() + self.prunable()

    def txid(self) -> str:
        return keccak(keccak(self.prefix()) + keccak(self.base())
                      + keccak(self.prunable())).hex()

    def public_keys(self) -> tuple[bytes, list[bytes]]:
        """The transaction public key and the per-output additional ones, from tx_extra."""
        return extra_public_keys(self.extra)

    def sign(self, spends: list["Spend"], output_masks: list[int]) -> None:
        """Replace every signature. The range proof is kept: it covers only the commitments."""
        pseudo_masks = [secrets.randbelow(L) for _ in spends]
        pseudo_masks[-1] = (sum(output_masks) - sum(pseudo_masks[:-1])) % L
        self.pseudo_outs = [enc(add(mul(m, G), mul(s.amount, H)))
                            for m, s in zip(pseudo_masks, spends)]
        message = keccak(keccak(self.prefix()) + keccak(self.base())
                         + keccak(b"".join(self.proof + self.proof_l + self.proof_r)))
        self.clsags = [clsag(message, s, m, c)
                       for s, m, c in zip(spends, pseudo_masks, self.pseudo_outs)]


@dataclass
class Spend:
    ring: list[tuple[bytes, bytes]]     # (one-time key, commitment)
    secret: int
    mask: int
    amount: int


def extra_public_keys(extra: bytes) -> tuple[bytes, list[bytes]]:
    r, main, more = Reader(extra), None, []
    while r.pos < len(extra):
        tag = r.take(1)[0]
        if tag == 1:
            main = main or r.take(32)
        elif tag == 2:
            r.take(r.varint())
        elif tag == 4:
            more = [r.take(32) for _ in range(r.varint())]
        else:
            break
    if main is None:
        raise ValueError("no transaction public key in tx_extra")
    return main, more


def clsag(message: bytes, spend: Spend, pseudo_mask: int, pseudo_out: bytes) -> bytes:
    keys, commitments = [k for k, _ in spend.ring], [c for _, c in spend.ring]
    n, real = len(keys), keys.index(enc(mul(spend.secret, G)))
    z = (spend.mask - pseudo_mask) % L
    base = hash_point(keys[real])
    image, aux = mul(spend.secret, base), mul(z, base)
    aux8 = enc(mul(pow(8, -1, L), aux))
    ring = b"".join(keys) + b"".join(commitments)
    mu_p = hash_scalar(b"CLSAG_agg_0".ljust(32, b"\0") + ring + enc(image) + aux8 + pseudo_out)
    mu_c = hash_scalar(b"CLSAG_agg_1".ljust(32, b"\0") + ring + enc(image) + aux8 + pseudo_out)
    head = b"CLSAG_round".ljust(32, b"\0") + ring + pseudo_out + message
    minus_pseudo = neg(dec(pseudo_out))

    alpha = secrets.randbelow(L)
    s = [secrets.randbelow(L) for _ in range(n)]
    c = hash_scalar(head + enc(mul(alpha, G)) + enc(mul(alpha, base)))
    c1 = c if real == n - 1 else None
    for step in range(1, n):
        i = (real + step) % n
        cp, cc = mu_p * c % L, mu_c * c % L
        left = add(add(mul(s[i], G), mul(cp, dec(keys[i]))),
                   mul(cc, add(dec(commitments[i]), minus_pseudo)))
        right = add(add(mul(s[i], hash_point(keys[i])), mul(cp, image)), mul(cc, aux))
        c = hash_scalar(head + enc(left) + enc(right))
        if (i + 1) % n == 0:
            c1 = c
    s[real] = (alpha - c * (mu_p * spend.secret + mu_c * z)) % L
    return b"".join(map(sbytes, s)) + sbytes(c1) + aux8

"""What the house reads on a cheque that is handed in or shown: its number, the mark of its coin, who signed.

Whether the payment itself is valid is judged by the Monero node, and by the browser that accepted it.
Pure Python: it checks signatures and holds no secrets.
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

def scalar(b: bytes) -> int:
    return int.from_bytes(b, "little")


_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_WIDTH = [0, 2, 3, 5, 6, 7, 9, 10, 11]


def address(spend: str, view: str) -> str:
    """The Monero address of two public keys; refuses keys outside the prime group."""
    keys = [bytes.fromhex(spend), bytes.fromhex(view)]
    for key in keys:
        if len(key) != 32 or enc(_times(L, dec(key))) != enc(IDENTITY) or key == enc(IDENTITY):
            raise ValueError("not a usable public key")
    body = bytes([18]) + keys[0] + keys[1]
    body += keccak(body)[:4]
    text = ""
    for i in range(0, len(body), 8):
        part, word = body[i:i + 8], ""
        n = int.from_bytes(part, "big")
        for _ in range(_WIDTH[len(part)]):
            n, rest = divmod(n, 58)
            word = _B58[rest] + word
        text += word
    return text


def _times(k: int, p):
    """Like mul, without reducing the factor first."""
    out = IDENTITY
    while k:
        if k & 1:
            out = add(out, p)
        p, k = add(p, p), k >> 1
    return out


@dataclass(frozen=True)
class Cheque:
    txid: str
    mark: str   # the key image: the same on every cheque that is written on one coin


def read(blob: str) -> Cheque:
    """A payment with one coin of sixteen, two outputs and one range proof, as every cheque here is."""
    data, at = bytes.fromhex(blob), 0

    def take(n: int) -> bytes:
        nonlocal at
        if at + n > len(data):
            raise ValueError("cut short")
        at += n
        return data[at - n:at]

    def number() -> int:
        n = shift = 0
        while True:
            b = take(1)[0]
            n |= (b & 127) << shift
            if b < 128:
                return n
            shift += 7

    def must(*wanted: int) -> None:
        for each in wanted:
            if number() != each:
                raise ValueError("not a cheque")

    must(2, 0, 1, 2, 0, 16)
    for _ in range(16):
        number()
    mark = take(32).hex()
    must(2)
    for _ in range(2):
        must(0, 3)
        take(33)
    take(number())
    prefix = at
    must(6)
    number()
    take(2 * 40)
    base = at
    txid = keccak(keccak(data[:prefix]) + keccak(data[prefix:base]) + keccak(data[base:])).hex()
    return Cheque(txid, mark)


def signed_by(spend: str, txid: str, signature: str) -> bool:
    try:
        raw, key = bytes.fromhex(signature), bytes.fromhex(spend)
        c, s = scalar(raw[:32]), scalar(raw[32:])
        if len(raw) != 64 or c >= L or s >= L:
            return False
        nonce = enc(add(mul(s, G), mul(c, dec(key))))
        message = b"I wrote this cheque " + bytes.fromhex(txid)
        return c == scalar(keccak(b"kiteflyers signature" + key + nonce + message)) % L
    except ValueError:
        return False

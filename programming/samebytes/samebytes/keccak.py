"""Keccak-256 as Ethereum uses it, for names of functions, code and addresses."""

ROUNDS = (0x1, 0x8082, 0x800000000000808a, 0x8000000080008000, 0x808b, 0x80000001, 0x8000000080008081,
          0x8000000000008009, 0x8a, 0x88, 0x80008009, 0x8000000a, 0x8000808b, 0x800000000000008b,
          0x8000000000008089, 0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x800a,
          0x800000008000000a, 0x8000000080008081, 0x8000000000008080, 0x80000001, 0x8000000080008008)
TURNS = ((1, 3, 6, 10, 15, 21, 28, 36, 45, 55, 2, 14, 27, 41, 56, 8, 25, 43, 62, 18, 39, 61, 20, 44),
         (10, 7, 11, 17, 18, 3, 5, 16, 8, 21, 24, 4, 15, 23, 19, 13, 12, 2, 20, 14, 22, 9, 6, 1))
FULL = 2 ** 64 - 1


def _mix(s):
    for r in ROUNDS:
        c = [s[x] ^ s[x + 5] ^ s[x + 10] ^ s[x + 15] ^ s[x + 20] for x in range(5)]
        for x in range(5):
            t = c[x - 1] ^ (c[x - 4] << 1 & FULL | c[x - 4] >> 63)
            for y in range(x, 25, 5):
                s[y] ^= t
        t = s[1]
        for n, j in zip(*TURNS):
            s[j], t = (t << n & FULL) | t >> (64 - n), s[j]
        for y in range(0, 25, 5):
            a, b, d, e, f = s[y:y + 5]
            s[y:y + 5] = (a ^ ~b & d, b ^ ~d & e, d ^ ~e & f, e ^ ~f & a, f ^ ~a & b)
        s[0] ^= r


def keccak(data):
    s = [0] * 25
    data += b"\x01" + b"\0" * (135 - len(data) % 136)
    data = data[:-1] + bytes([data[-1] | 0x80])
    for i in range(0, len(data), 136):
        for j in range(17):
            s[j] ^= int.from_bytes(data[i + 8 * j:i + 8 * j + 8], "little")
        _mix(s)
    return b"".join(x.to_bytes(8, "little") for x in s[:4])


def checksum(address):
    """An address as the compiler wants it: the case of its letters is a check."""
    h = keccak(address.encode()).hex()
    return "0x" + "".join(c.upper() if int(k, 16) > 7 else c for c, k in zip(address, h))

"""Recognises Monero mainnet addresses by their checksum."""

ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
KINDS = {18: "standard", 19: "integrated", 42: "subaddress"}
SIZES = {11: 8, 7: 5}
MASK = (1 << 64) - 1


def rounds():
    lfsr = 1
    for _ in range(24):
        constant = 0
        for j in range(7):
            if lfsr & 1:
                constant |= 1 << ((1 << j) - 1)
            lfsr = lfsr << 1 ^ (0x171 if lfsr & 0x80 else 0)
        yield constant


ROUNDS = list(rounds())


def rotate(v, n):
    return (v << n | v >> (64 - n)) & MASK if n else v


def keccak256(data):
    """Keccak with the original padding, as Monero uses it, for input under 136 bytes."""
    block = bytearray(data) + bytes(136 - len(data))
    block[len(data)] ^= 0x01
    block[135] ^= 0x80
    lanes = [int.from_bytes(block[i : i + 8], "little") for i in range(0, 136, 8)] + [0] * 8
    for constant in ROUNDS:
        c = [lanes[x] ^ lanes[x + 5] ^ lanes[x + 10] ^ lanes[x + 15] ^ lanes[x + 20] for x in range(5)]
        d = [c[(x - 1) % 5] ^ rotate(c[(x + 1) % 5], 1) for x in range(5)]
        lanes = [v ^ d[i % 5] for i, v in enumerate(lanes)]
        x, y, current = 1, 0, lanes[1]
        for t in range(24):
            x, y = y, (2 * x + 3 * y) % 5
            i = x + 5 * y
            current, lanes[i] = lanes[i], rotate(current, (t + 1) * (t + 2) // 2 % 64)
        for y in range(0, 25, 5):
            row = lanes[y : y + 5]
            for x in range(5):
                lanes[y + x] = row[x] ^ (~row[(x + 1) % 5] & MASK & row[(x + 2) % 5])
        lanes[0] ^= constant
    return b"".join(v.to_bytes(8, "little") for v in lanes[:4])


def kind(text):
    """"standard", "integrated" or "subaddress" for a valid mainnet address, else None."""
    raw = b""
    for i in range(0, len(text), 11):
        chunk = text[i : i + 11]
        value = 0
        for c in chunk:
            if c not in ALPHABET:
                return None
            value = value * 58 + ALPHABET.index(c)
        size = SIZES.get(len(chunk))
        if size is None or value >> (8 * size):
            return None
        raw += value.to_bytes(size, "big")
    if len(raw) < 69 or keccak256(raw[:-4])[:4] != raw[-4:]:
        return None
    return KINDS.get(raw[0])

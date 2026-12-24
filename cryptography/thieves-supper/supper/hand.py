"""What a hand can do in the dark: leave a slip nobody can trace, sign as "one of us", show its mark.

web/hand.js does the same in the browser, byte for byte.
"""

import secrets

from .curve import G, IDENTITY, L, add, decode, encode, hash_to_point, keccak256, mul

NOTE_BYTES = 120
CHECK_BYTES = 8
ADDRESS_BYTES = 64  # public spend key, public view key
CONFESSION = 255  # stands in for the round when a mark is shown after the last one

QUIET, THEFT, CLASH = "quiet", "theft", "clash"


def new_key():
    return secrets.randbelow(L - 1) + 1


def public(secret):
    return encode(mul(secret, G))


def new_address():
    """The spend secret of a fresh Monero address, and the address as two public keys."""
    spend = new_key()
    view = int.from_bytes(keccak256(spend.to_bytes(32, "little")), "little") % L
    return spend, public(spend) + public(view)


def is_key(data):
    """Whether 32 bytes are a public key of the prime-order group, so that no pad is weak."""
    try:
        point = decode(data)
    except ValueError:
        return False
    return point != IDENTITY and mul(L, point) == IDENTITY


def evening_context(code, stake, players):
    """Binds the evening to its players, given as (key, address) pairs in seat order."""
    return keccak256(b"supper evening" + f"{code} {stake} ".encode() + b"".join(k + a for k, a in players))


def round_context(evening, number, attempt, ring):
    return keccak256(b"supper round" + evening + bytes([number, attempt]) + b"".join(ring))


# Ring signatures: Monero's linkable scheme (bLSAG), whose key image is the mark of the hand.

def _challenge(message, left, right):
    return int.from_bytes(keccak256(message + encode(left) + encode(right)), "little") % L


def sign(secret, ring, message):
    own = ring.index(public(secret))
    size = len(ring)
    mark = mul(secret, hash_to_point(ring[own]))
    start = new_key()
    answers = [new_key() for _ in ring]
    challenge = _challenge(message, mul(start, G), mul(start, hash_to_point(ring[own])))
    first = challenge if (own + 1) % size == 0 else None
    for step in range(1, size):
        i = (own + step) % size
        challenge = _link(message, ring[i], mark, challenge, answers[i])
        if (i + 1) % size == 0:
            first = challenge
    answers[own] = (start - challenge * secret) % L
    return encode(mark) + b"".join(n.to_bytes(32, "little") for n in [first, *answers])


def _link(message, key, mark, challenge, answer):
    left = add(mul(answer, G), mul(challenge, decode(key)))
    right = add(mul(answer, hash_to_point(key)), mul(challenge, mark))
    return _challenge(message, left, right)


def signed_mark(signature, ring, message):
    """The mark of the hand that signed for this ring, or None if nobody in it did."""
    if len(signature) != 64 + 32 * len(ring) or not is_key(signature[:32]):
        return None
    mark = decode(signature[:32])
    numbers = [int.from_bytes(signature[at:at + 32], "little") for at in range(32, len(signature), 32)]
    if any(n >= L for n in numbers):
        return None
    challenge = numbers[0]
    for key, answer in zip(ring, numbers[1:]):
        challenge = _link(message, key, mark, challenge, answer)
    return signature[:32] if challenge == numbers[0] else None


def _take_message(context, address):
    return keccak256(b"supper take" + context + address)


def _show_message(evening, number):
    return keccak256(b"supper show" + evening + bytes([number]))


def show_mark(secret, evening, number):
    return sign(secret, [public(secret)], _show_message(evening, number))


def shown_mark(proof, key, evening, number):
    return signed_mark(proof, [key], _show_message(evening, number))


# Slips.

def shared_secrets(secret, keys):
    """What this hand shares with each other player, by their key."""
    own = public(secret)
    return {key: keccak256(encode(mul(8 * secret, decode(key)))) for key in keys if key != own}


def _xor(*parts):
    total = 0
    for part in parts:
        total ^= int.from_bytes(part, "little")
    return total.to_bytes(len(parts[0]), "little")


def _pad(shared, context, size):
    blocks = (size + 31) // 32
    return b"".join(keccak256(shared + context + bytes([k])) for k in range(blocks))[:size]


def slip_size(players):
    return NOTE_BYTES + CHECK_BYTES + ADDRESS_BYTES + 64 + 32 * players


def write_slip(secret, shared, ring, context, take=None, note=""):
    """One player's slip. take is the address for the loot, or None to keep still."""
    text = note.encode()[:NOTE_BYTES].decode(errors="ignore").encode()
    head = bytes(NOTE_BYTES + CHECK_BYTES)
    if text:
        text = text.ljust(NOTE_BYTES, b"\0")
        head = text + keccak256(text)[:CHECK_BYTES]
    tail = bytes(slip_size(len(ring)) - len(head))
    if take:
        tail = take + sign(secret, ring, _take_message(context, take))
    own = public(secret)
    pads = [_pad(shared[key], context, slip_size(len(ring))) for key in ring if key != own]
    return _xor(head + tail, *pads)


def seal(slip, salt):
    return keccak256(slip + salt)


def read_slips(slips, ring, context):
    """What the slips of all players say together, as a dict: what, mark, address, note.

    note is None if there is none and "" if several were left and tore each other.
    """
    whole = _xor(*slips)
    text, check = whole[:NOTE_BYTES], whole[NOTE_BYTES:NOTE_BYTES + CHECK_BYTES]
    take = whole[NOTE_BYTES + CHECK_BYTES:]
    found = {"what": QUIET, "mark": None, "address": None, "note": None}
    if any(text + check):
        whole_note = check == keccak256(text)[:CHECK_BYTES]
        found["note"] = text.rstrip(b"\0").decode(errors="replace") if whole_note else ""
    if any(take):
        address = take[:ADDRESS_BYTES]
        mark = signed_mark(take[ADDRESS_BYTES:], ring, _take_message(context, address))
        if mark and is_key(address[:32]) and is_key(address[32:]):
            found |= {"what": THEFT, "mark": mark, "address": address}
        else:
            found["what"] = CLASH
    return found


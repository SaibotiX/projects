"""Monero's routines, each with the mistakes implementations make in it.

A site is one decision of the implementer, not one line: a wrong hash library is wrong everywhere,
so all hashing shares the site "hash function". Notes say what was done and what to do instead.
"""

import hashlib

from .curve import (G, H, L, add, decode, elligator, encode, hash_to_point, keccak256, mul, neg,
                    sha3)
from .engine import Routine

INV8 = pow(8, -1, L)
BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
NETWORKS = {"mainnet": (18, 42, 19), "stagenet": (24, 36, 25), "testnet": (53, 63, 54)}


class Values:
    """Test inputs that follow from a seed, so that no state is kept and no real key is asked for."""

    def __init__(self, seed):
        self.seed, self.count = seed.encode(), 0

    def bytes(self, length=32):
        self.count += 1
        material = self.seed + b"/nearmiss/%d" % self.count
        return hashlib.shake_256(material).digest(length)

    def scalar(self):
        return le32(int.from_bytes(self.bytes(64), "little") % L)

    def point(self):
        return encode(mul(num(self.scalar()), G))


def num(data):
    return int.from_bytes(data, "little")


def le32(n):
    return n.to_bytes(32, "little")


def varint(n):
    out = bytearray()
    while n > 127:
        out.append(n & 127 | 128)
        n >>= 7
    return bytes(out) + bytes([n])


def clamp(data):
    return le32(num(data) & ~7 & (1 << 255) - 1 | 1 << 254)


# Shared steps

def hashed(m, data):
    return m.pick(
        "hash function", lambda: keccak256(data),
        ("sha3-256", "You hash with NIST SHA3-256. Monero uses the original Keccak-256, whose padding"
         " byte is 0x01 instead of 0x06.", lambda: sha3(data)),
        ("sha-256", "You hash with SHA-256. Monero uses the original Keccak-256.",
         lambda: hashlib.sha256(data).digest()),
        ("blake2b-256", "You hash with BLAKE2b-256. Monero uses the original Keccak-256.",
         lambda: hashlib.blake2b(data, digest_size=32).digest()),
        ("twice", "You hash the digest a second time. Once is right.",
         lambda: keccak256(keccak256(data))),
        ("hex text", "You hash the hexadecimal text instead of the bytes it stands for.",
         lambda: keccak256(data.hex().encode())))


def to_scalar(m, digest):
    return m.pick(
        "hash to scalar", lambda: num(digest) % L,
        ("big-endian", "You read the digest as a big-endian number. Read it little-endian, then"
         " reduce it modulo l.", lambda: int.from_bytes(digest, "big") % L),
        ("clamped", "You clamp the digest like an Ed25519 secret. Monero never clamps: reduce it"
         " modulo l.", lambda: num(clamp(digest))),
        ("not reduced", "You use the digest as it is. Reduce it modulo l, the group order"
         " (sc_reduce32).", lambda: num(digest)),
        ("modulo p", "You reduce modulo the field prime 2^255-19. Scalars are reduced modulo the"
         " group order l.", lambda: num(digest) % (2**255 - 19)))


def secret(m, data):
    return m.pick(
        "secret key", lambda: num(data),
        ("clamped", "Your library clamps the secret key before multiplying, as X25519 and Ed25519"
         " do. Monero uses it as it is: call the unclamped multiplication.",
         lambda: num(clamp(data))),
        ("ed25519 seed", "Your library treats the secret key as an Ed25519 seed: it hashes it with"
         " SHA-512 and clamps. Multiply by the scalar itself.",
         lambda: num(clamp(hashlib.sha512(data).digest()[:32]))),
        ("big-endian", "You read the secret key big-endian. It is a little-endian number.",
         lambda: int.from_bytes(data, "big")))


def derivation(m, secret_key, public_key):
    shared = mul(secret(m, secret_key), decode(public_key))
    return m.note("derivation", encode(m.pick(
        "factor 8", lambda: mul(8, shared),
        ("missing", "You leave out the cofactor. The key derivation is 8 times secret times public.",
         lambda: shared))), "point")


def index_bytes(m, index):
    return m.pick(
        "output index", lambda: varint(index),
        ("one byte", "You append the output index as a single byte. It is a varint, which has two"
         " bytes from 128 on.", lambda: bytes([index & 255])),
        ("uint32", "You append the output index as 4 bytes. It is a varint.",
         lambda: index.to_bytes(4, "little")),
        ("uint64", "You append the output index as 8 bytes. It is a varint.",
         lambda: index.to_bytes(8, "little")),
        ("uint32 big-endian", "You append the output index as 4 big-endian bytes. It is a varint.",
         lambda: index.to_bytes(4, "big")),
        ("missing", "You leave the output index out of the hash.", lambda: b""),
        ("from one", "You count outputs from one. The index starts at zero.",
         lambda: varint(index + 1)),
        ("text", "You append the output index as decimal text. It is a varint.",
         lambda: str(index).encode()))


def shared_scalar(m, derived, index):
    position = index_bytes(m, index)
    data = m.pick(
        "derivation and index", lambda: derived + position,
        ("index first", "You hash the index before the derivation. The derivation comes first.",
         lambda: position + derived),
        ("derivation hashed first", "You hash the derivation alone before appending the index."
         " Append the index to the derivation itself.", lambda: keccak256(derived) + position))
    return m.note("shared_scalar", le32(to_scalar(m, hashed(m, data))), "scalar")


def salted(m, salt, data):
    return m.pick(
        "domain text", lambda: salt + data,
        ("missing", f"You leave out the text '{salt.decode()}' in front of the hashed data.",
         lambda: data),
        ("with a NUL", f"You hash the closing NUL of the string '{salt.decode()}'. Only its"
         f" {len(salt)} letters belong in the hash.", lambda: salt + b"\0" + data),
        ("at the end", f"You put '{salt.decode()}' behind the data. It comes first.",
         lambda: data + salt))


def point_hash(m, key):
    def try_and_increment():
        digest = keccak256(key)
        while True:
            try:
                return mul(8, decode(digest))
            except ValueError:
                digest = keccak256(digest)

    return m.pick(
        "hash to point", lambda: mul(8, elligator(hashed(m, key))),
        ("no factor 8", "Your hash-to-point leaves out the last step: multiply the mapped point by"
         " 8 (ge_mul8).", lambda: elligator(hashed(m, key))),
        ("scalar times G", "You build hash-to-point as Hs(key)*G. Its discrete logarithm is then"
         " known, which breaks privacy. Map the hash to the curve with"
         " ge_fromfe_frombytes_vartime, then multiply by 8.",
         lambda: mul(num(hashed(m, key)) % L, G)),
        ("decode and retry", "You decode the hash as a point and hash again until it is one. Monero"
         " maps the hash directly with ge_fromfe_frombytes_vartime, then multiplies by 8.",
         try_and_increment),
        ("not hashed", "You map the key itself to the curve. Hash it with Keccak-256 first.",
         lambda: mul(8, elligator(key))))


# Routines

def view_key(m, spend_key):
    data = m.pick("hashed key", lambda: spend_key,
                  ("public", "You hash the public spend key. The private view key is the hash of the"
                   " private spend key.", lambda: encode(mul(num(spend_key), G))))
    return le32(to_scalar(m, hashed(m, data)))


def public_key(m, secret_key):
    point = mul(secret(m, secret_key), G)
    return m.pick(
        "point encoding", lambda: encode(point),
        ("no sign", "You write only the y coordinate. The top bit of the last byte holds the lowest"
         " bit of x.", lambda: le32(point[1])),
        ("x coordinate", "You write the x coordinate. A point is written as y, with the lowest bit"
         " of x on top.", lambda: le32(point[0])),
        ("montgomery", "You get the X25519 form of the key. Monero uses the Edwards form: y, with"
         " the lowest bit of x on top.",
         lambda: le32((1 + point[1]) * pow(1 - point[1], -1, 2**255 - 19) % (2**255 - 19))))


def output_key(m, tx_secret, view_public, spend_public, index):
    receiver, base = m.pick(
        "keys of the address", lambda: (view_public, spend_public),
        ("exchanged", "You exchange the two public keys. The derivation uses the view key A, and the"
         " spend key B is added at the end.", lambda: (spend_public, view_public)))
    scalar = num(shared_scalar(m, derivation(m, tx_secret, receiver), index))
    return encode(m.pick(
        "sum", lambda: add(mul(scalar, G), decode(base)),
        ("spend key missing", "You leave out the last step: add the public spend key B to Hs*G.",
         lambda: mul(scalar, G)),
        ("subtracted", "You subtract instead of adding: the output key is Hs*G + B.",
         lambda: add(mul(scalar, G), neg(decode(base)))),
        ("times B", "You multiply B by the shared scalar. Multiply G by it and add B.",
         lambda: mul(scalar, decode(base)))))


def key_image(m, view_secret, spend_secret, tx_public, index):
    scalar = num(shared_scalar(m, derivation(m, view_secret, tx_public), index))
    spend = num(spend_secret)
    x = m.pick(
        "one-time secret", lambda: (scalar + spend) % L,
        ("spend key missing", "Your one-time secret is only Hs(derivation, index). Add the private"
         " spend key b.", lambda: scalar),
        ("only the spend key", "You use the private spend key as the one-time secret. Add"
         " Hs(derivation, index) to it.", lambda: spend),
        ("view key added", "You add the private view key. The one-time secret is"
         " Hs(derivation, index) + b, with the spend key b.",
         lambda: (scalar + num(view_secret)) % L),
        ("multiplied", "You multiply Hs and b. Add them.", lambda: scalar * spend % L))
    m.note("one_time_secret", le32(x), "scalar")
    own = encode(mul(x, G))
    hashed_key = m.pick(
        "key that is hashed", lambda: own,
        ("transaction key", "You hash the transaction public key R to a point. Hash the one-time"
         " output key.", lambda: tx_public),
        ("spend key", "You hash the public spend key to a point. Hash the one-time output key.",
         lambda: encode(mul(spend, G))))
    base = m.note("point_hash", encode(point_hash(m, hashed_key)), "point")
    return encode(mul(x, decode(base)))


def view_tag(m, derived, index):
    digest = hashed(m, salted(m, b"view_tag", derived + index_bytes(m, index)))
    return m.pick(
        "byte taken", lambda: digest[:1],
        ("last", "You take the last byte of the hash. The view tag is the first.",
         lambda: digest[-1:]),
        ("reduced", "You reduce the hash modulo l before taking the byte. Take the first byte of the"
         " plain Keccak-256 hash.", lambda: le32(num(digest) % L)[:1]))


def subaddress(m, view_secret, spend_public, account, index):
    spend, view = decode(spend_public), num(view_secret)
    if (account, index) == (0, 0):
        ordinary = m.pick(
            "index 0/0", lambda: False,
            ("not special", "You derive account 0, index 0 like any subaddress. It is the main"
             " address: B and a*G unchanged.", lambda: True))
        if not ordinary:
            return spend_public + encode(mul(view, G))
    text = m.pick(
        "domain text", lambda: b"SubAddr\0",
        ("no NUL", "You hash 'SubAddr' without its closing zero byte. All 8 bytes belong in the"
         " hash.", lambda: b"SubAddr"),
        ("missing", "You leave out the text 'SubAddr' with its closing zero byte.", lambda: b""))
    key = m.pick(
        "key in the hash", lambda: view_secret,
        ("public view key", "You hash the public view key. The private view key a goes in.",
         lambda: encode(mul(view, G))),
        ("public spend key", "You hash the public spend key. The private view key a goes in.",
         lambda: spend_public))
    write = m.pick(
        "index encoding", lambda: lambda n: n.to_bytes(4, "little"),
        ("varint", "You write the indices as varints. Each is 4 bytes, little-endian.",
         lambda: varint),
        ("uint64", "You write the indices as 8 bytes. Each is 4 bytes, little-endian.",
         lambda: lambda n: n.to_bytes(8, "little")),
        ("big-endian", "You write the indices big-endian. Each is 4 bytes, little-endian.",
         lambda: lambda n: n.to_bytes(4, "big")))
    pair = m.pick(
        "index order", lambda: (account, index),
        ("exchanged", "You hash the address index before the account. The account comes first.",
         lambda: (index, account)),
        ("account missing", "You hash only the address index. The account comes before it.",
         lambda: (index,)))
    offset = to_scalar(m, hashed(m, text + key + b"".join(map(write, pair))))
    m.note("offset", le32(offset), "scalar")
    new_spend = m.pick(
        "spend part", lambda: add(spend, mul(offset, G)),
        ("offset alone", "Your public spend key is only m*G. Add the wallet's key: D = B + m*G.",
         lambda: mul(offset, G)),
        ("times B", "You multiply B by the offset. Add instead: D = B + m*G.",
         lambda: mul(offset, spend)))
    m.note("spend_public", encode(new_spend), "point")
    new_view = m.pick(
        "view part", lambda: mul(view, new_spend),
        ("a*G", "You keep the main address's view key a*G. A subaddress has C = a*D.",
         lambda: mul(view, G)),
        ("m*G", "Your public view key is built from the offset. A subaddress has C = a*D.",
         lambda: mul(offset, G)),
        ("8*a*D", "You multiply by the cofactor. A subaddress has C = a*D, without 8.",
         lambda: mul(8 * view, new_spend)),
        ("a*B", "You multiply the wallet's spend key B. Use the subaddress's own: C = a*D.",
         lambda: mul(view, spend)))
    parts = encode(new_spend), encode(new_view)
    return m.pick("part order", lambda: b"".join(parts),
                  ("view first", "You put the view key first. The spend key D comes first.",
                   lambda: b"".join(parts[::-1])))


def _base58(data, width):
    n, text = int.from_bytes(data, "big"), ""
    while n:
        n, digit = divmod(n, 58)
        text = BASE58[digit] + text
    return text.rjust(width, "1")


def to_base58(m, data):
    sizes = (0, 2, 3, 5, 6, 7, 9, 10, 11)
    blocks = [data[i:i + 8] for i in range(0, len(data), 8)]
    return m.pick(
        "base58", lambda: "".join(_base58(b, sizes[len(b)]) for b in blocks),
        ("one number", "You encode everything as one number, as Bitcoin does. Monero encodes blocks"
         " of 8 bytes into 11 characters each, and a shorter last block into fewer (5 bytes into 7).",
         lambda: _base58(data, 0)),
        ("blocks not padded", "You do not pad the blocks. Each 8-byte block fills 11 characters, with"
         " '1' in front.", lambda: "".join(_base58(b, 0) for b in blocks)),
        ("blocks little-endian", "You read the blocks little-endian. Each is a big-endian number.",
         lambda: "".join(_base58(b[::-1], sizes[len(b)]) for b in blocks)))


def address(m, network, kind, spend_public, view_public, payment_id):
    standard, sub, integrated = NETWORKS[network]
    tag = m.pick(
        "network byte", lambda: {"standard": standard, "subaddress": sub}.get(kind, integrated),
        ("standard for all", "You use the network byte of standard addresses for every kind."
         " Subaddresses and integrated addresses have their own.", lambda: standard),
        ("mainnet for all", "You use mainnet's network bytes on every network.",
         lambda: dict(zip(("standard", "subaddress"), NETWORKS["mainnet"])).get(kind, 19)))
    keys = m.pick("key order", lambda: spend_public + view_public,
                  ("view first", "You put the view key first. The spend key comes first.",
                   lambda: view_public + spend_public))
    body = m.pick(
        "payment id", lambda: bytes([tag]) + keys + payment_id,
        ("missing", "You leave out the 8-byte payment id of an integrated address. It follows the"
         " two keys.", lambda: bytes([tag]) + keys),
        ("before the keys", "You put the payment id before the keys. It follows them.",
         lambda: bytes([tag]) + payment_id + keys))
    check = m.pick(
        "checksum", lambda: hashed(m, body)[:4],
        ("last bytes", "You take the last 4 bytes of the hash. The checksum is the first 4.",
         lambda: hashed(m, body)[-4:]),
        ("without network byte", "You leave the network byte out of the checksum. It covers"
         " everything before the checksum.", lambda: hashed(m, body[1:])[:4]),
        ("bitcoin", "You use Bitcoin's double SHA-256 checksum. Monero's is the first 4 bytes of"
         " Keccak-256.", lambda: hashlib.sha256(hashlib.sha256(body).digest()).digest()[:4]),
        ("missing", "You leave out the checksum: the first 4 bytes of the Keccak-256 of everything"
         " before it.", lambda: b""))
    return to_base58(m, body + check)


def encrypted_amount(m, derived, index, amount):
    shared = shared_scalar(m, derived, index)
    shared = m.pick("key material", lambda: shared,
                    ("derivation", "You hash the derivation itself. Use the shared scalar"
                     " Hs(derivation, index).", lambda: derived))
    digest = hashed(m, salted(m, b"amount", shared))
    pad = m.pick("bytes taken", lambda: digest[:8],
                 ("last", "You take the last 8 bytes of the hash. Take the first 8.",
                  lambda: digest[-8:]),
                 ("reduced", "You reduce the hash modulo l first. Take the first 8 bytes of the plain"
                  " hash.", lambda: le32(num(digest) % L)[:8]))
    old = m.pick(
        "scheme", lambda: False,
        ("before 2019", "You use the old 32-byte scheme, amount + Hs(Hs(shared scalar)). Since"
         " transaction type 4 the amount is 8 bytes, XORed with keccak256('amount' || shared"
         " scalar)[:8].", lambda: True))
    if old:
        inner = le32(to_scalar(m, hashed(m, shared)))
        return le32((amount + to_scalar(m, hashed(m, inner))) % L)
    plain = m.pick("amount encoding", lambda: amount.to_bytes(8, "little"),
                   ("big-endian", "You write the amount big-endian. It is 8 bytes, little-endian.",
                    lambda: amount.to_bytes(8, "big")))
    return bytes(a ^ b for a, b in zip(plain, pad))


def commitment(m, derived, index, amount):
    shared = shared_scalar(m, derived, index)
    mask = m.pick(
        "mask", lambda: to_scalar(m, hashed(m, salted(m, b"commitment_mask", shared))),
        ("shared scalar", "You use the shared scalar as the mask. The mask is"
         " Hs('commitment_mask', shared scalar).", lambda: num(shared)))
    m.note("mask", le32(mask), "scalar")
    second = m.pick(
        "generator H", lambda: H,
        ("no factor 8", "Your H lacks the cofactor: H is 8 times the point that Keccak-256(G)"
         " decodes to.", lambda: decode(keccak256(encode(G)))),
        ("hash to point", "You take H from hash-to-point. H is 8 times the point that Keccak-256(G)"
         " decodes to, without the mapping.", lambda: hash_to_point(encode(G))),
        ("scalar times G", "You build H as Hs(G)*G. Anyone can then open the commitment to any"
         " amount. H is 8 times the point that Keccak-256(G) decodes to.",
         lambda: mul(num(keccak256(encode(G))) % L, G)))
    first, second = m.pick(
        "generators", lambda: (G, second),
        ("exchanged", "You exchange the generators. The commitment is mask*G + amount*H.",
         lambda: (second, G)))
    return encode(m.pick(
        "sum", lambda: add(mul(mask, first), mul(amount, second)),
        ("amount missing", "You commit to the mask alone. Add amount*H.", lambda: mul(mask, first)),
        ("subtracted", "You subtract amount*H. Add it.",
         lambda: add(mul(mask, first), neg(mul(amount, second))))))


def encrypted_payment_id(m, tx_secret, view_public, payment_id):
    derived = derivation(m, tx_secret, view_public)
    data = m.pick(
        "tail byte", lambda: derived + b"\x8d",
        ("missing", "You leave out the byte 0x8d behind the derivation.", lambda: derived),
        ("in front", "You put the byte 0x8d in front. It follows the derivation.",
         lambda: b"\x8d" + derived),
        ("index", "You hash the derivation with output index 0. Append the byte 0x8d instead.",
         lambda: derived + b"\0"))
    return bytes(a ^ b for a, b in zip(payment_id, hashed(m, data)))


def tree_hash(m, hashes):
    def pair(a, b):
        return hashed(m, a + b)

    def halve(level):
        return [pair(*level[i:i + 2]) for i in range(0, len(level), 2)]

    def right():
        level = hashes
        if len(level) > 2:
            size = 1
            while size * 2 < len(level):
                size *= 2
            alone = 2 * size - len(level)
            level = level[:alone] + halve(level[alone:])
        while len(level) > 1:
            level = halve(level)
        return level[0]

    def padded(last):
        level = hashes
        while len(level) > 1:
            level = halve(level + ([last(level)] if len(level) % 2 else []))
        return level[0]

    def promoted():
        level = hashes
        while len(level) > 1:
            tail = level[-1:] if len(level) % 2 else []
            level = halve(level[:len(level) - len(tail)]) + tail
        return level[0]

    def front():
        level = hashes
        size = 1
        while size * 2 < len(level):
            size *= 2
        if len(level) > 2:
            double = 2 * (len(level) - size)
            level = halve(level[:double]) + level[double:]
        while len(level) > 1:
            level = halve(level)
        return level[0]

    rule = " Monero first pairs hashes from the end, just enough that a power of two remains; the"\
           " first ones are carried up unpaired."
    return m.pick(
        "tree shape", right,
        ("bitcoin", "You repeat the last hash when a level is odd, as Bitcoin does." + rule,
         lambda: padded(lambda level: level[-1])),
        ("zeros", "You fill an odd level with zeros." + rule, lambda: padded(lambda _: bytes(32))),
        ("odd one carried", "You carry the odd last hash up." + rule, promoted),
        ("pairs from the front", "You pair from the front." + rule, front),
        ("one hash", "You hash all hashes in one go. They form a tree." + rule,
         lambda: hashed(m, b"".join(hashes))))


def block_id(m, major, minor, timestamp, previous_id, nonce, tree_root, other_transactions):
    count = m.pick("transaction count", lambda: other_transactions + 1,
                   ("without the miner's", "You count only the listed transactions. Add one for the"
                    " miner's own.", lambda: other_transactions))
    when = m.pick("timestamp", lambda: varint(timestamp),
                  ("uint64", "You write the timestamp as 8 bytes. It is a varint.",
                   lambda: timestamp.to_bytes(8, "little")))
    number = m.pick("nonce", lambda: nonce.to_bytes(4, "little"),
                    ("big-endian", "You write the nonce big-endian. It is 4 bytes, little-endian.",
                     lambda: nonce.to_bytes(4, "big")),
                    ("varint", "You write the nonce as a varint. It is 4 bytes, little-endian.",
                     lambda: varint(nonce)))
    tail = m.pick("count encoding", lambda: varint(count),
                  ("missing", "You leave out the transaction count behind the tree root.",
                   lambda: b""),
                  ("uint32", "You write the transaction count as 4 bytes. It is a varint.",
                   lambda: count.to_bytes(4, "little")))
    blob = m.note("hashing_blob", varint(major) + varint(minor) + when + previous_id + number
                  + tree_root + tail)
    return hashed(m, m.pick(
        "length in front", lambda: varint(len(blob)) + blob,
        ("missing", "You hash the hashing blob alone. For the block id its length goes in front, as"
         " a varint. Only the proof of work hashes it without.", lambda: blob)))


def transaction_id(m, prefix, ringct_base, ringct_prunable):
    last = hashed(m, ringct_prunable) if ringct_prunable else m.pick(
        "no prunable part", lambda: bytes(32),
        ("hash of nothing", "You hash the empty prunable part of a miner transaction. 32 zero bytes"
         " stand in for that hash.", lambda: hashed(m, b"")),
        ("left out", "You leave the third hash out when there is no prunable part. 32 zero bytes"
         " stand in for it.", lambda: b""))
    return m.pick(
        "structure", lambda: hashed(m, hashed(m, prefix) + hashed(m, ringct_base) + last),
        ("whole transaction", "You hash the serialised transaction in one go, as version 1 did. The"
         " id is the hash of three hashes: prefix, RingCT base, prunable part.",
         lambda: hashed(m, prefix + ringct_base + ringct_prunable)),
        ("prefix only", "You give the prefix hash. The id is the hash of three hashes: prefix, RingCT"
         " base, prunable part.", lambda: hashed(m, prefix)),
        ("prunable part missing", "You hash two hashes. The hash of the prunable part comes third.",
         lambda: hashed(m, hashed(m, prefix) + hashed(m, ringct_base))))


def clsag_message(m, prefix_hash, ringct_base, a, a1, b, r1, s1, d1, left, right):
    scalars, points = r1 + s1 + d1, a + a1 + b
    lefts, rights = b"".join(left), b"".join(right)
    proof = m.pick(
        "range proof bytes", lambda: points + scalars + lefts + rights,
        ("with lengths", "You hash the range proof as it is serialised, with the lengths of L and R."
         " Only the 32-byte elements belong in the hash.",
         lambda: points + scalars + varint(len(left)) + lefts + varint(len(right)) + rights),
        ("scalars last", "You put r1, s1 and d1 last. The order is A, A1, B, r1, s1, d1, L, R.",
         lambda: points + lefts + rights + scalars),
        ("L and R in turns", "You write L and R in turns. All of L comes before all of R.",
         lambda: points + scalars + b"".join(x + y for x, y in zip(left, right))))
    parts = prefix_hash, hashed(m, ringct_base), hashed(m, proof)
    return m.pick(
        "structure", lambda: hashed(m, b"".join(parts)),
        ("not hashed first", "You join the plain parts. Hash the RingCT base and the range proof each"
         " on its own, then hash the three hashes.",
         lambda: hashed(m, prefix_hash + ringct_base + proof)),
        ("range proof missing", "You leave out the hash of the range proof. It comes third.",
         lambda: hashed(m, b"".join(parts[:2]))),
        ("prefix hashed again", "You hash the prefix hash again. It is used as given.",
         lambda: hashed(m, hashed(m, prefix_hash) + parts[1] + parts[2])))


def clsag(m, message, ring_keys, ring_commitments, pseudo_out, real_index, one_time_secret,
          commitment_mask, pseudo_mask, nonce, responses):
    size, x, a = len(ring_keys), num(one_time_secret), num(nonce)
    points = [decode(key) for key in ring_keys]
    offset = decode(pseudo_out)
    differences = [add(decode(c), neg(offset)) for c in ring_commitments]
    z = m.pick(
        "commitment secret", lambda: (num(commitment_mask) - num(pseudo_mask)) % L,
        ("negated", "You subtract the masks the wrong way round. z is the mask of the real commitment"
         " minus the mask of the pseudo output.",
         lambda: (num(pseudo_mask) - num(commitment_mask)) % L))
    own_base = point_hash(m, ring_keys[real_index])
    image = m.note("key_image", encode(mul(x, own_base)), "point")
    full_d = mul(z, own_base)
    small_d = m.note("D", m.pick(
        "D", lambda: encode(mul(INV8, full_d)),
        ("not divided by 8", "You hash and publish D = z*Hp. Both take D/8: multiply by the inverse of"
         " 8 modulo l.", lambda: encode(full_d))), "point")

    def separator(text):
        return m.pick("separators", lambda: text.ljust(32, b"\0"),
                      ("not padded", "You hash the separators as short strings. CLSAG_agg_0,"
                       " CLSAG_agg_1 and CLSAG_round each fill 32 bytes, padded with zeros.",
                       lambda: text))

    ring = m.pick(
        "ring order", lambda: b"".join(ring_keys) + b"".join(ring_commitments),
        ("in turns", "You write key and commitment in turns. All keys come before all commitments.",
         lambda: b"".join(k + c for k, c in zip(ring_keys, ring_commitments))),
        ("differences", "You hash the commitments with the pseudo output subtracted. Hash them as"
         " they are in the ring.",
         lambda: b"".join(ring_keys) + b"".join(encode(c) for c in differences)))
    hashed_d = m.pick("D in the hashes", lambda: small_d,
                      ("full", "You hash D = z*Hp. Hash D/8, the value that is published.",
                       lambda: encode(full_d)))
    tail = m.pick("end of the aggregation hashes", lambda: ring + image + hashed_d + pseudo_out,
                  ("no pseudo output", "You leave the pseudo output out of the aggregation hashes. It"
                   " comes last.", lambda: ring + image + hashed_d),
                  ("D before the image", "You hash D before the key image. The key image comes"
                   " first.", lambda: ring + hashed_d + image + pseudo_out))
    texts = m.pick("aggregation texts", lambda: (b"CLSAG_agg_0", b"CLSAG_agg_1"),
                   ("exchanged", "You exchange CLSAG_agg_0 and CLSAG_agg_1. The first weighs the"
                    " keys, the second the commitments.", lambda: (b"CLSAG_agg_1", b"CLSAG_agg_0")))
    mu_p, mu_c = (to_scalar(m, hashed(m, separator(text) + tail)) for text in texts)
    m.note("mu_P", le32(mu_p), "scalar")
    m.note("mu_C", le32(mu_c), "scalar")

    def challenge(left, right):
        start, ends = separator(b"CLSAG_round") + ring, encode(left) + encode(right)
        return to_scalar(m, hashed(m, m.pick(
            "round hash", lambda: start + pseudo_out + message + ends,
            ("message first", "You put the message before the pseudo output. The order is ring keys,"
             " ring commitments, pseudo output, message, L, R.",
             lambda: start + message + pseudo_out + ends),
            ("no pseudo output", "You leave the pseudo output out of the round hash. It stands before"
             " the message.", lambda: start + message + ends),
            ("with the image", "You put the key image into the round hash. Only the aggregation"
             " hashes hold it.", lambda: start + pseudo_out + image + message + ends),
            ("no message", "You leave the message out of the round hash.",
             lambda: start + pseudo_out + ends))))

    c = challenge(mul(a, G), mul(a, own_base))
    m.note("challenge_after_real", le32(c), "scalar")
    s, position = [num(value) for value in responses], (real_index + 1) % size
    after_real, first = c, c if position == 0 else None
    while position != real_index:
        on_key, on_commitment = mu_p * c % L, mu_c * c % L
        ring_base = m.pick(
            "point hash in R", lambda: point_hash(m, ring_keys[position]),
            ("the signer's", "You use the signer's key in every R. Each ring member's R uses the hash"
             " of its own key.", lambda: own_base))
        other = m.pick(
            "commitment in L", lambda: differences[position],
            ("not subtracted", "You use the ring commitment as it is in L. Subtract the pseudo output"
             " first.", lambda: decode(ring_commitments[position])))
        image_d = m.pick("D in R", lambda: full_d,
                         ("divided by 8", "You use the published D/8 in R. The signer uses D itself;"
                          " a verifier multiplies the published value by 8.",
                          lambda: mul(INV8, full_d)))
        c = challenge(
            add(mul(s[position], G), mul(on_key, points[position]), mul(on_commitment, other)),
            add(mul(s[position], ring_base), mul(on_key, decode(image)), mul(on_commitment, image_d)))
        position = (position + 1) % size
        if position == 0:
            first = c
    s[real_index] = m.pick(
        "closing response", lambda: (a - c * (mu_p * x + mu_c * z)) % L,
        ("added", "You add where the closing response subtracts: s = a - c*(mu_P*x + mu_C*z).",
         lambda: (a + c * (mu_p * x + mu_c * z)) % L),
        ("no weights", "You leave the weights out: s = a - c*(mu_P*x + mu_C*z).",
         lambda: (a - c * (x + z)) % L),
        ("key only", "You close only for the key. The commitment counts too:"
         " s = a - c*(mu_P*x + mu_C*z).", lambda: (a - c * mu_p * x) % L),
        ("wrong challenge", "You close with the challenge that follows the real member. Use the one"
         " that arrives at it, the last one computed.",
         lambda: (a - after_real * (mu_p * x + mu_c * z)) % L))
    c1 = m.pick("published challenge", lambda: first,
                ("after the real member", "You publish the challenge that follows the real member,"
                 " which also gives the signer away. Publish the one of ring index 0.",
                 lambda: after_real))
    shown_d = m.pick("published D", lambda: small_d,
                     ("full", "You publish D = z*Hp. The signature holds D/8.",
                      lambda: encode(full_d)))
    answers = b"".join(map(le32, s))
    return m.pick("signature order", lambda: answers + le32(c1) + shown_d,
                  ("challenge first", "You put c1 first. The order is all s, then c1, then D.",
                   lambda: le32(c1) + answers + shown_d))


def _closed(m, nonce, challenge, key):
    return m.pick(
        "closing response", lambda: (nonce - challenge * key) % L,
        ("added", "You add, as Ed25519 does. Monero subtracts: r = nonce - c*secret.",
         lambda: (nonce + challenge * key) % L))


def _signature(m, challenge, response):
    return m.pick("signature order", lambda: le32(challenge) + le32(response),
                  ("response first", "You put r first. The signature is c, then r.",
                   lambda: le32(response) + le32(challenge)))


def message_signature(m, message, mode, spend_public, view_public, secret_key, nonce):
    data, name = message.encode(), b"MoneroMessageSignature"
    text = m.pick(
        "domain text", lambda: name + b"\0",
        ("no NUL", "You hash 'MoneroMessageSignature' without its closing zero byte. All 23 bytes"
         " belong in the hash.", lambda: name),
        ("missing", "You leave out the text 'MoneroMessageSignature' with its closing zero byte.",
         lambda: b""))
    keys = m.pick(
        "keys in the hash", lambda: spend_public + view_public,
        ("view first", "You hash the view key before the spend key. The spend key comes first.",
         lambda: view_public + spend_public),
        ("missing", "You leave out the address's two public keys. Spend key and view key follow the"
         " text.", lambda: b""),
        ("spend key only", "You hash only the public spend key. The public view key follows it.",
         lambda: spend_public))
    kind = m.pick(
        "mode byte", lambda: bytes([mode == "view"]),
        ("missing", "You leave out the mode byte behind the keys: 0 for the spend key, 1 for the view"
         " key.", lambda: b""),
        ("exchanged", "You exchange the modes. The byte is 0 when the spend key signs, 1 for the view"
         " key.", lambda: bytes([mode != "view"])),
        ("from one", "You count the modes from one. The byte is 0 when the spend key signs, 1 for the"
         " view key.", lambda: bytes([1 + (mode == "view")])))
    length = m.pick(
        "message length", lambda: varint(len(data)),
        ("missing", "You leave out the length of the message. It stands before the message, as a"
         " varint.", lambda: b""),
        ("one byte", "You write the message length as one byte. It is a varint.",
         lambda: bytes([len(data) & 255])),
        ("uint32", "You write the message length as 4 bytes. It is a varint.",
         lambda: len(data).to_bytes(4, "little")),
        ("uint64", "You write the message length as 8 bytes. It is a varint.",
         lambda: len(data).to_bytes(8, "little")))
    digest = m.note("message_hash", m.pick(
        "message hash", lambda: hashed(m, text + keys + kind + length + data),
        ("version 1", "You hash the message alone, as SigV1 did. SigV2 hashes the text"
         " 'MoneroMessageSignature' with its zero byte, both public keys, the mode, the length and"
         " the message.", lambda: hashed(m, data)),
        ("message hashed first", "You hash the message before putting it in. It goes in as it is.",
         lambda: hashed(m, text + keys + kind + length + keccak256(data)))))
    public = m.pick(
        "key in the challenge", lambda: spend_public if mode == "spend" else view_public,
        ("always the spend key", "You put the spend key into the challenge when the view key signs."
         " The public key of the secret that signs goes in.", lambda: spend_public))
    commit = encode(mul(num(nonce), G))
    challenge = to_scalar(m, hashed(m, m.pick(
        "challenge", lambda: digest + public + commit,
        ("ed25519 order", "You build the challenge as Ed25519 does. The order is message hash, public"
         " key, nonce*G.", lambda: commit + public + digest),
        ("nonce before key", "You put nonce*G before the public key. The order is message hash,"
         " public key, nonce*G.", lambda: digest + commit + public),
        ("no key", "You leave the public key out of the challenge. The order is message hash, public"
         " key, nonce*G.", lambda: digest + commit))))
    m.note("c", le32(challenge), "scalar")
    response = _closed(m, num(nonce), challenge, num(secret_key))
    return m.pick("prefix", lambda: "SigV2",
                  ("version 1", "You write 'SigV1'. This is the format 'SigV2'.", lambda: "SigV1"),
                  ("missing", "You leave out 'SigV2' in front of the base58 text.", lambda: "")
                  ) + to_base58(m, _signature(m, challenge, response))


def payment_proof(m, txid, message, view_public, spend_public, is_subaddress, tx_secret, nonce):
    data, name, r, k = message.encode(), b"TXPROOF_V2", num(tx_secret), num(nonce)
    prefix = m.note("prefix_hash", hashed(m, m.pick(
        "prefix hash", lambda: txid + data,
        ("message first", "You hash the message before the transaction id. The id comes first.",
         lambda: data + txid),
        ("no transaction id", "You leave out the transaction id. It comes before the message.",
         lambda: data),
        ("message hashed first", "You hash the message before joining it to the id. It goes in as it"
         " is.", lambda: txid + keccak256(data)))))
    view, base = decode(view_public), decode(spend_public) if is_subaddress else G
    base = m.pick(
        "base for a subaddress", lambda: base,
        ("always G", "You use G for a subaddress. There the transaction key and X are multiples of"
         " its public spend key: R = r*D, X = nonce*D.", lambda: G))
    shared = m.note("shared_secret", encode(mul(r, m.pick(
        "factor 8", lambda: view,
        ("present", "You multiply the shared secret by 8, as for a key derivation. A proof holds r*A"
         " without it.", lambda: mul(8, view))))), "point")
    x, y, tx_public = encode(mul(k, base)), encode(mul(k, view)), encode(mul(r, base))
    m.note("X", x, "point")
    m.note("Y", y, "point")
    separator = m.pick(
        "separator", lambda: hashed(m, name),
        ("plain text", "You put the text 'TXPROOF_V2' into the challenge. Its Keccak-256 hash goes"
         " in.", lambda: name),
        ("padded text", "You put 'TXPROOF_V2' padded to 32 bytes into the challenge. Its Keccak-256"
         " hash goes in.", lambda: name.ljust(32, b"\0")),
        ("with a NUL", "You hash 'TXPROOF_V2' with a closing zero byte. Only its 10 letters are"
         " hashed.", lambda: hashed(m, name + b"\0")))
    last = m.pick(
        "spend key in the challenge", lambda: spend_public if is_subaddress else bytes(32),
        ("always", "You put the public spend key into the challenge for a standard address. 32 zero"
         " bytes stand there; only a subaddress has its spend key in it.", lambda: spend_public),
        ("never", "You always put zeros where the spend key goes. For a subaddress its public spend"
         " key stands there.", lambda: bytes(32)),
        ("left out", "You leave the spend key's place out for a standard address. 32 zero bytes stand"
         " there.", lambda: spend_public if is_subaddress else b""))
    start = prefix + shared + x + y
    challenge = to_scalar(m, hashed(m, m.pick(
        "challenge", lambda: start + separator + tx_public + view_public + last,
        ("version 1", "You build the challenge of version 1. Version 2 appends the hash of"
         " 'TXPROOF_V2', R, A and the spend key or zeros.", lambda: start),
        ("separator first", "You put the separator first. The order is prefix hash, shared secret, X,"
         " Y, separator, R, A, spend key or zeros.",
         lambda: separator + start + tx_public + view_public + last),
        ("A before R", "You put A before R. The transaction key R comes first.",
         lambda: start + separator + view_public + tx_public + last),
        ("shared secret after X and Y", "You put the shared secret behind X and Y. It follows the"
         " prefix hash.",
         lambda: prefix + x + y + shared + separator + tx_public + view_public + last))))
    m.note("c", le32(challenge), "scalar")
    signature = _signature(m, challenge, _closed(m, k, challenge, r))
    return "OutProofV2" + m.pick(
        "text blocks", lambda: to_base58(m, shared) + to_base58(m, signature),
        ("signature first", "You write the signature first. The shared secret comes first.",
         lambda: to_base58(m, signature) + to_base58(m, shared)))


# Test cases. The first is the easiest, so a mistake that shows only on harder ones is told apart.

def _view_key_cases(v):
    return [{"spend_key": v.scalar()} for _ in range(3)]


def _public_key_cases(v):
    return [{"secret_key": v.scalar()} for _ in range(4)]


def _output_key_cases(v):
    return [{"tx_secret": v.scalar(), "view_public": v.point(), "spend_public": v.point(),
             "index": i} for i in (1, 130, 300)]


def _key_image_cases(v):
    return [{"view_secret": v.scalar(), "spend_secret": v.scalar(), "tx_public": v.point(),
             "index": i} for i in (1, 130, 300)]


def _view_tag_cases(v):
    return [{"derived": v.point(), "index": i} for i in (0, 1, 2, 5, 11, 130, 200, 300, 1000, 20000)]


def _subaddress_cases(v):
    return [{"view_secret": v.scalar(), "spend_public": v.point(), "account": account, "index": i}
            for account, i in ((0, 1), (2, 300), (0, 0))]


def _address_cases(v):
    return [{"network": network, "kind": kind, "spend_public": v.point(), "view_public": v.point(),
             "payment_id": v.bytes(8) if kind == "integrated" else b""}
            for network, kind in (("mainnet", "standard"), ("mainnet", "subaddress"),
                                  ("mainnet", "integrated"), ("stagenet", "subaddress"))]


def _amount_cases(v):
    return [{"derived": v.point(), "index": i, "amount": amount}
            for i, amount in ((1, 1_234_567_890_123), (130, 1), (300, 2**63 + 12345))]


def _payment_id_cases(v):
    return [{"tx_secret": v.scalar(), "view_public": v.point(), "payment_id": v.bytes(8)}
            for _ in range(3)]


def _tree_cases(v):
    return [{"hashes": [v.bytes() for _ in range(n)]} for n in (1, 2, 3, 5, 8, 11)]


def _block_cases(v):
    return [{"major": 16, "minor": 16, "timestamp": 1_700_000_000 + num(v.bytes(3)),
             "previous_id": v.bytes(), "nonce": num(v.bytes(4)), "tree_root": v.bytes(),
             "other_transactions": n} for n in (0, 5, 150)]


def _transaction_cases(v):
    return [{"prefix": v.bytes(90), "ringct_base": v.bytes(70), "ringct_prunable": v.bytes(200)},
            {"prefix": v.bytes(150), "ringct_base": v.bytes(9), "ringct_prunable": v.bytes(300)},
            {"prefix": v.bytes(80), "ringct_base": b"\0", "ringct_prunable": b""}]


def _message_cases(v):
    return [{"prefix_hash": v.bytes(), "ringct_base": v.bytes(70), "a": v.point(), "a1": v.point(),
             "b": v.point(), "r1": v.scalar(), "s1": v.scalar(), "d1": v.scalar(),
             "left": [v.point() for _ in range(7)], "right": [v.point() for _ in range(7)]}
            for _ in range(2)]


def _clsag_cases(v):
    cases = []
    for real, size in ((1, 3), (2, 3), (0, 3)):
        x, mask, pseudo_mask = v.scalar(), v.scalar(), v.scalar()
        amount = mul(num(v.bytes(6)), H)
        keys, commitments = [v.point() for _ in range(size)], [v.point() for _ in range(size)]
        keys[real] = encode(mul(num(x), G))
        commitments[real] = encode(add(mul(num(mask), G), amount))
        cases.append({
            "message": v.bytes(), "ring_keys": keys, "ring_commitments": commitments,
            "pseudo_out": encode(add(mul(num(pseudo_mask), G), amount)), "real_index": real,
            "one_time_secret": x, "commitment_mask": mask, "pseudo_mask": pseudo_mask,
            "nonce": v.scalar(), "responses": [v.scalar() for _ in range(size)]})
    return cases


_LONG_TEXT = "Paid in full for the translation of all twelve chapters, including both appendices. " * 2


def _signature_cases(v):
    cases = []
    for message, mode in (("hello", "spend"), (_LONG_TEXT, "spend"), ("hello", "view")):
        spend, view = v.scalar(), v.scalar()
        cases.append({"message": message, "mode": mode, "spend_public": encode(mul(num(spend), G)),
                      "view_public": encode(mul(num(view), G)),
                      "secret_key": spend if mode == "spend" else view, "nonce": v.scalar()})
    return cases


def _proof_cases(v):
    return [{"txid": v.bytes(), "message": message, "view_public": v.point(),
             "spend_public": v.point(), "is_subaddress": sub, "tx_secret": v.scalar(),
             "nonce": v.scalar()}
            for message, sub in (("order 7", False), ("", False), ("order 7", True))]


ROUTINES = {
    "view_key": Routine(
        view_key, _view_key_cases, "The private view key of a wallet made from its private spend key",
        "a = keccak256(b) mod l", "scalar", "scalar"),
    "public_key": Routine(
        public_key, _public_key_cases, "The public key of a secret key", "P = s*G", "point", "point"),
    "output_key": Routine(
        output_key, _output_key_cases, "The one-time key of a transaction output, as the sender makes"
        " it for a standard address", "D = 8*r*A; Hs = keccak256(D || varint(index)) mod l;"
        " P = Hs*G + B", "point", "point"),
    "key_image": Routine(
        key_image, _key_image_cases, "The key image of an output received on the wallet's main"
        " address", "D = 8*a*R; x = keccak256(D || varint(index)) mod l + b; P = x*G;"
        " I = x * 8*map_to_curve(keccak256(P))", "point", "point"),
    "view_tag": Routine(
        view_tag, _view_tag_cases, "The view tag of an output, from its key derivation",
        "first byte of keccak256('view_tag' || derived || varint(index))", "1 byte", "bytes"),
    "subaddress": Routine(
        subaddress, _subaddress_cases, "The two public keys of a subaddress",
        "m = keccak256('SubAddr' || 0x00 || a || uint32(account) || uint32(index)) mod l;"
        " D = B + m*G; C = a*D; index 0/0 is the main address (B, a*G)",
        "64 bytes: public spend key D, then public view key C", "bytes"),
    "address": Routine(
        address, _address_cases, "The text of an address",
        "body = network byte || spend || view || payment id;"
        " base58 in blocks of 8 bytes of body || keccak256(body)[:4]", "address text", "text"),
    "encrypted_amount": Routine(
        encrypted_amount, _amount_cases, "The 8 encrypted amount bytes of an output (ecdhInfo)",
        "Hs = keccak256(derived || varint(index)) mod l;"
        " uint64(amount) XOR keccak256('amount' || Hs)[:8]", "8 bytes", "bytes"),
    "commitment": Routine(
        commitment, _amount_cases, "The amount commitment of an output (outPk)",
        "Hs = keccak256(derived || varint(index)) mod l;"
        " mask = keccak256('commitment_mask' || Hs) mod l; C = mask*G + amount*H;"
        " H = 8*decode(keccak256(G))", "point", "point"),
    "encrypted_payment_id": Routine(
        encrypted_payment_id, _payment_id_cases, "The encrypted short payment id of a transaction",
        "D = 8*r*A; payment id XOR keccak256(D || 0x8d)[:8]", "8 bytes", "bytes"),
    "tree_hash": Routine(
        tree_hash, _tree_cases, "The Merkle root over a block's transaction ids, the miner's first",
        "with n hashes and p the largest power of two below n: keep the first 2p-n, pair the rest,"
        " then pair level by level; one hash is its own root", "32 bytes", "bytes"),
    "block_id": Routine(
        block_id, _block_cases, "The id of a block; other_transactions counts all but the miner's",
        "blob = varint(major) || varint(minor) || varint(timestamp) || previous || uint32(nonce) ||"
        " root || varint(other_transactions + 1); keccak256(varint(length of blob) || blob)",
        "32 bytes", "bytes"),
    "transaction_id": Routine(
        transaction_id, _transaction_cases, "The id of a version 2 transaction from its three"
        " serialised parts; a miner transaction has no prunable part",
        "keccak256(keccak256(prefix) || keccak256(base) || keccak256(prunable)), with 32 zero bytes"
        " for an absent prunable part", "32 bytes", "bytes"),
    "message_signature": Routine(
        message_signature, _signature_cases, "A wallet's signature of a text message, format SigV2,"
        " with the random nonce given; mode is the key that signs, secret_key is that key",
        "h = keccak256('MoneroMessageSignature' || 0x00 || spend || view || mode (0 spend, 1 view) ||"
        " varint(length) || message); c = keccak256(h || P || nonce*G) mod l;"
        " r = nonce - c*secret; 'SigV2' || base58(c || r)", "text", "text"),
    "payment_proof": Routine(
        payment_proof, _proof_cases, "The sender's proof of a payment to one address, format"
        " OutProofV2, with the random nonce given; the transaction has no additional keys",
        "h = keccak256(txid || message); S = r*A; base = G, or the spend key D of a subaddress;"
        " X = nonce*base; Y = nonce*A; R = r*base;"
        " c = keccak256(h || S || X || Y || keccak256('TXPROOF_V2') || R || A || D or 32 zero bytes)"
        " mod l; z = nonce - c*r; 'OutProofV2' || base58(S) || base58(c || z)", "text", "text"),
    "clsag_message": Routine(
        clsag_message, _message_cases, "The message that a transaction's CLSAG signatures sign, for"
        " one Bulletproofs+ range proof", "keccak256(prefix_hash || keccak256(ringct_base) ||"
        " keccak256(A || A1 || B || r1 || s1 || d1 || L... || R...))", "32 bytes", "bytes"),
    "clsag": Routine(
        clsag, _clsag_cases, "A CLSAG ring signature with the random values given: 'nonce' is the"
        " signer's alpha, 'responses' are the s of the other members (the one at real_index is"
        " ignored), ring_commitments are as on the chain",
        "I = x*Hp(P); D = z*Hp(P), published as D/8; z = commitment_mask - pseudo_mask;"
        " mu_P, mu_C = Hs(pad32(CLSAG_agg_0 or _1) || keys || commitments || I || D/8 || pseudo_out);"
        " c = Hs(pad32(CLSAG_round) || keys || commitments || pseudo_out || message || L || R);"
        " L = s*G + c*mu_P*P + c*mu_C*(C - pseudo_out); R = s*Hp(P) + c*mu_P*I + c*mu_C*D;"
        " s_real = nonce - c*(mu_P*x + mu_C*z)",
        "every s in ring order, then c1 (the challenge of ring index 0), then D/8", "bytes"),
}

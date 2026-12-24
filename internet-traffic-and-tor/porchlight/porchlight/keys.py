"""What follows from an onion address alone: a letterbox, a purse and a voice.

An onion address is an Ed25519 public key A = aG, on the curve that Monero uses. Whoever leaves an
envelope picks a secret r and publishes R = rG. The point rA = aR is then known to the giver and to
the holder of the site's key, and to nobody else. Letter, purse and reply hang on it.
"""

import base64
import hashlib
import hmac
import secrets
import zlib
from importlib.resources import files

from . import curve

SECRET_FILE = "hs_ed25519_secret_key"
_SECRET_HEAD = b"== ed25519v1-secret: type0 ==\0\0\0"
_CODE = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # Crockford's: no I, L, O or U to misread
_BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BASE58_SIZES = (0, 2, 3, 5, 6, 7, 9, 10, 11)
_PAGE = 1024  # letters are padded to whole pages, so that their length tells little
PREFIXES = {"mainnet": 18, "fakechain": 18, "stagenet": 24, "testnet": 53}


class Mistake(ValueError):
    """Its text is shown to people."""


def _number(*parts):
    return int.from_bytes(curve.keccak256(b"".join(parts)), "little") % curve.L


def _bytes(scalar):
    return scalar.to_bytes(32, "little")


def _in_group(point):
    return point != curve.IDENTITY and curve.mul(curve.L, point) == curve.IDENTITY


# Onion addresses


def onion_of(public):
    check = hashlib.sha3_256(b".onion checksum" + public + b"\x03").digest()[:2]
    return base64.b32encode(public + check + b"\x03").decode().lower()


def read_onion(text):
    """The 56 characters of the address in whatever a person pasted, or Mistake."""
    text = "".join(text.lower().split())
    if "://" in text:
        text = text.split("://", 1)[1]
    host = text.split("/")[0].split(":")[0].split("@")[-1]
    if host.endswith(".onion"):
        host = host[:-6]
    host = host.split(".")[-1]
    if len(host) == 16:
        raise Mistake("This is an old, short onion address. Tor stopped serving those in 2021, so no site can"
                        " answer there any more. Look for its newer address of 56 characters.")
    if len(host) != 56:
        raise Mistake(f"An onion address has 56 letters and digits before “.onion”. This has {len(host)}."
                        " Copy the whole address and try again.")
    try:
        raw = base64.b32decode(host.upper())
        public = raw[:32]
        good = onion_of(public) == host and _in_group(curve.decode(public))
    except ValueError:
        good = False
    if not good:
        raise Mistake("There is a typing mistake in this address: an onion address checks itself, and this one"
                        " does not add up. Copy it again.")
    return host


def public_of(onion):
    return base64.b32decode(onion.upper())[:32]


class SiteKey:
    """The secret half of an onion address, as Tor keeps it in hs_ed25519_secret_key."""

    def __init__(self, expanded):
        self._scalar, self._prefix = int.from_bytes(expanded[:32], "little"), expanded[32:]
        self.public = curve.encode(curve.mul(self._scalar % curve.L, curve.G))
        self.onion = onion_of(self.public)

    @classmethod
    def read(cls, path):
        data = path.read_bytes()
        if len(data) != 96 or not data.startswith(_SECRET_HEAD):
            raise Mistake(f"{path} is not the key of an onion site. Tor calls that file {SECRET_FILE}.")
        return cls(data[32:])

    @classmethod
    def new(cls):
        seed = bytearray(hashlib.sha512(secrets.token_bytes(32)).digest())
        seed[0] &= 248
        seed[31] = seed[31] & 63 | 64
        return cls(bytes(seed))

    def expanded(self):
        return _bytes(self._scalar) + self._prefix

    def sign(self, message):
        r = int.from_bytes(hashlib.sha512(self._prefix + message).digest(), "little") % curve.L
        head = curve.encode(curve.mul(r, curve.G))
        return head + _bytes((r + _challenge(head, self.public, message) * self._scalar) % curve.L)

    def open(self, mark):
        """The envelope that carries this mark, seen from the owner's side."""
        point = curve.decode(mark)
        if not _in_group(point):
            raise Mistake("This envelope is broken.")
        return Envelope(mark, self.public, curve.encode(curve.mul(self._scalar % curve.L, point)))


def _challenge(head, public, message):
    return int.from_bytes(hashlib.sha512(head + public + message).digest(), "little") % curve.L


def verify(public, message, signature):
    """An ordinary Ed25519 signature under the key inside the onion address."""
    try:
        head, s = curve.decode(signature[:32]), int.from_bytes(signature[32:], "little")
        point = curve.decode(public)
    except ValueError:
        return False
    if len(signature) != 64 or s >= curve.L:
        return False
    return curve.mul(s, curve.G) == curve.add(head, curve.mul(_challenge(signature[:32], public, message), point))


# Envelopes


def new_code():
    text = "".join(secrets.choice(_CODE) for _ in range(30))
    return "-".join(text[i:i + 5] for i in range(0, 30, 5))


def _read_code(text):
    code = "".join(c for c in text.upper().translate(str.maketrans("OIL", "011")) if c.isalnum())
    if len(code) != 30 or set(code) - set(_CODE):
        raise Mistake("An envelope code has six groups of five letters and digits, like 7K2QF-… . Check it"
                        " and try again.")
    return _number(b"porchlight envelope", code.encode())


def mark_of(code):
    return curve.encode(curve.mul(_read_code(code), curve.G))


def envelope_of(code, onion):
    """The envelope of a code, seen from the giver's side."""
    r, public = _read_code(code), public_of(onion)
    return Envelope(curve.encode(curve.mul(r, curve.G)), public,
                    curve.encode(curve.mul(r, curve.decode(public))))


class Envelope:
    def __init__(self, mark, public, shared):
        self.mark, self._base = mark, shared + mark + public
        self.spend = _number(b"porchlight purse", self._base)
        # The view key follows from the spend key in Monero's usual way, so 25 words hold the purse.
        self.view = _number(_bytes(self.spend))
        self.spend_public = curve.encode(curve.mul(self.spend, curve.G))

    def seal(self, use, text):
        """Encrypt under a key used for this one text: XOR with SHAKE-256, then a keyed hash."""
        nonce = secrets.token_bytes(16)
        plain = text.encode()
        plain = len(plain).to_bytes(4, "little") + plain
        plain += bytes(-len(plain) % _PAGE)
        body = nonce + self._cross(use, nonce, plain)
        return body + self._tag(use, body)

    def unseal(self, use, sealed):
        body, tag = sealed[:-32], sealed[-32:]
        if len(body) < 20 or not hmac.compare_digest(tag, self._tag(use, body)):
            raise Mistake("This text was not sealed for this key, or it was damaged.")
        plain = self._cross(use, body[:16], body[16:])
        return plain[4:4 + int.from_bytes(plain[:4], "little")].decode()

    def _cross(self, use, nonce, data):
        stream = hashlib.shake_256(b"porchlight cipher" + self._key(use) + nonce).digest(len(data))
        return bytes(a ^ b for a, b in zip(data, stream))

    def _tag(self, use, body):
        return hmac.new(b"tag" + self._key(use), body, hashlib.sha3_256).digest()

    def _key(self, use):
        return curve.keccak256(b"porchlight " + use.encode() + b"\0" + self._base)

    def address(self, network):
        return money_address(PREFIXES[network], self.spend_public,
                             curve.encode(curve.mul(self.view, curve.G)))

    def words(self):
        """The purse as the 25 words any Monero wallet restores."""
        listed = files(__package__).joinpath("words.txt").read_text().split()
        n, data, said = len(listed), _bytes(self.spend), []
        for at in range(0, 32, 4):
            x = int.from_bytes(data[at:at + 4], "little")
            a = x % n
            b = (x // n + a) % n
            said += [listed[a], listed[b], listed[(x // n // n + b) % n]]
        said.append(said[zlib.crc32("".join(word[:3] for word in said).encode()) % 24])
        return " ".join(said)

    def key_image(self, offset, one_time):
        """What the chain will show once this coin is spent, by whoever spends it."""
        secret = (offset + self.spend) % curve.L
        return curve.encode(curve.mul(secret, curve.hash_to_point(one_time)))


def money_address(prefix, spend, view):
    data = bytes([prefix]) + spend + view
    data += curve.keccak256(data)[:4]
    text = ""
    for at in range(0, len(data), 8):
        block = data[at:at + 8]
        number, part = int.from_bytes(block, "big"), ""
        for _ in range(_BASE58_SIZES[len(block)]):
            number, digit = divmod(number, 58)
            part = _BASE58[digit] + part
        text += part
    return text


# The owner's voice


def statement(onion, kind, time_ms, body):
    """The bytes an owner signs. The first line keeps them apart from anything Tor signs."""
    return f"porchlight owner v1\n{onion}.onion\n{kind}\n{time_ms}\n{body}".encode()

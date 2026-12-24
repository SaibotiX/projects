"""Leases: what the owner of an address gives a host, sealed to that host.

A lease holds one throwaway signing key per time period, derived from one secret, and the owner's
signature on each key's certificate. It holds no blinded secret key, because that key together with
public data gives the identity key back.
"""
import base64, hashlib, json, os, textwrap

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

from . import descriptor, ed25519
from .descriptor import Invalid

GRACE = 3 * 3600   # a period's certificate outlives the period, for visitors whose clock is behind
TICKET, LEASE = "sublet-ticket-1:", "sublet-lease-1:"


def _text(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _bytes(text):
    text = "".join(text.split())
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def new_ticket():
    """A host's one-time request: (public text for the owner, secret the host keeps)."""
    key = X25519PrivateKey.generate()
    pub = key.public_key().public_bytes_raw()
    return TICKET + _text(pub + hashlib.sha3_256(pub).digest()[:4]), key.private_bytes_raw()


def ticket_key(ticket):
    raw = _bytes(ticket.strip().removeprefix(TICKET))
    if not ticket.strip().startswith(TICKET) or hashlib.sha3_256(raw[:32]).digest()[:4] != raw[32:]:
        raise Invalid("this ticket is damaged: copy the whole text that ticket_create returned")
    return raw[:32]


def _box(shared, ephemeral, recipient):
    return ChaCha20Poly1305(hashlib.sha3_256(b"sublet lease" + shared + ephemeral + recipient)
                            .digest())


def seal(lease, ticket):
    recipient, key = ticket_key(ticket), X25519PrivateKey.generate()
    ephemeral = key.public_key().public_bytes_raw()
    shared = key.exchange(X25519PublicKey.from_public_bytes(recipient))
    data = _box(shared, ephemeral, recipient).encrypt(bytes(12), json.dumps(lease).encode(), None)
    return LEASE + "\n" + "\n".join(textwrap.wrap(_text(recipient[:4] + ephemeral + data), 76)) + "\n"


def unseal(text, secrets):
    """Opens and checks a lease with whichever of the host's ticket secrets fits."""
    text = text.strip()
    if not text.startswith(LEASE):
        raise Invalid("this is not a lease: it must start with " + LEASE)
    raw = _bytes(text.removeprefix(LEASE))
    hint, ephemeral, data = raw[:4], raw[4:36], raw[36:]
    for secret in secrets:
        key = X25519PrivateKey.from_private_bytes(secret)
        recipient = key.public_key().public_bytes_raw()
        if recipient[:4] == hint:
            shared = key.exchange(X25519PublicKey.from_public_bytes(ephemeral))
            try:
                lease = json.loads(_box(shared, ephemeral, recipient).decrypt(bytes(12), data, None))
            except InvalidTag:
                raise Invalid("the lease text is damaged: pass the file, or copy it again") from None
            check(lease)
            return lease
    raise Invalid("this lease was sealed to a ticket that this machine does not hold")


def periods(lease):
    return range(lease["first"], lease["first"] + len(lease["signatures"]))


def signing_key(lease, number):
    seed = hashlib.sha3_256(b"sublet descriptor key" + descriptor.unb64(lease["secret"])
                            + number.to_bytes(8, "big")).digest()
    return ed25519.expand(seed)


def _body(lease, number):
    end = (number + 1) * lease["length"] * 60 + lease["offset"] * 60
    end = -(-(end + GRACE) // 3600) * 3600
    blinded = ed25519.blind_public(descriptor.address_key(lease["address"]), number, lease["length"])
    return descriptor.cert_body(descriptor.CERT_SIGNING_KEY, min(lease["until"], end),
                                ed25519.public(signing_key(lease, number)), blinded)


def certificate(lease, number):
    return _body(lease, number) + descriptor.unb64(lease["signatures"][number - lease["first"]])


def check(lease):
    """The certificates prove that whoever wrote the lease holds the key of its address."""
    if not all(descriptor.parse_cert(certificate(lease, n))["valid"] for n in periods(lease)):
        raise Invalid("this lease is not signed by the owner of its address")


def grant(identity, serial, start, until, clock):
    """Signs one certificate per time period touched by start..until; `until` is a whole hour."""
    first, last = clock.number(start), clock.number(until - 1)
    lease = {"address": descriptor.address(ed25519.public(identity)), "serial": serial,
             "until": until, "length": clock.length, "offset": clock.offset, "first": first,
             "secret": descriptor.b64(os.urandom(32)), "signatures": []}
    for n in range(first, last + 1):
        secret = ed25519.blind_secret(identity, n, clock.length)
        lease["signatures"].append(descriptor.b64(ed25519.sign(secret, _body(lease, n))))
    return lease

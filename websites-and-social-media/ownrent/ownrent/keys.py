"""Signing keys, and notes: short texts that hosts sign and hand to one another."""

import functools
import hashlib
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def digest(text):
    return hashlib.sha256(text.encode() if isinstance(text, str) else text).hexdigest()


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class Key:
    def __init__(self, seed):
        self._key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(seed))
        self.id = self._key.public_key().public_bytes_raw().hex()

    def sign(self, text):
        return self._key.sign(text.encode()).hex()


def signed(by, text, signature):
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(by)).verify(bytes.fromhex(signature), text.encode())
        return True
    except (InvalidSignature, ValueError, TypeError, AttributeError):
        return False


@functools.lru_cache(maxsize=8192)
def _parsed(body):
    """Hosts look at the same notes many times a day. What a note says is read and never changed."""
    return json.loads(body), digest(body)


class Note:
    """A fact with the signatures of the hosts that vouch for it. Its name is the hash of its text."""

    def __init__(self, body, sigs):
        self.body, self.sigs = body, dict(sigs)
        self.says, self.name = _parsed(body)

    @classmethod
    def write(cls, key, **says):
        body = canon(says)
        return cls(body, {key.id: key.sign(body)})

    def add(self, key):
        self.sigs[key.id] = key.sign(self.body)
        return self

    def by(self):
        return set(self.sigs)

    def true(self):
        return bool(self.sigs) and all(signed(who, self.body, sig) for who, sig in self.sigs.items())

    def wire(self):
        return {"body": self.body, "sigs": self.sigs}

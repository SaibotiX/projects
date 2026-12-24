"""Sealed letters: closed on the guest's own computer, opened only in the house. The porter sees a sealed lump.

    "NOHOUSE1" | throwaway P-256 key (65 bytes) | AES-256-GCM of: length of head (4) | head as JSON | file | zeros

The secret between the throwaway key and the key of the house's letterbox goes through HKDF-SHA256. Each throwaway key
seals once, so the counter of the cipher is zero. Zeros fill a letter up to the next of a few sizes, so the porter
learns little from its length. P-256 and not X25519, because every browser of the last years has it.
"""

import json

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MAGIC = b"NOHOUSE1"
SIZES = [4096 * 2**n for n in range(13)]  # 4 KB to 16 MB
FRAME = len(MAGIC) + 65 + 16


class NotSealed(Exception):
    pass


def new_box():
    """(secret, public) of a letterbox, as text."""
    key = ec.generate_private_key(ec.SECP256R1())
    secret = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return secret.hex(), _point(key.public_key()).hex()


def _point(public):
    return public.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _cipher(shared, once, box):
    return AESGCM(HKDF(hashes.SHA256(), 32, once + box, b"nohousehere letter 1").derive(shared))


def seal(box, head, file=b""):
    """What envelope.html does in the browser; here for tests and for programs."""
    box = bytes.fromhex(box)
    once = ec.generate_private_key(ec.SECP256R1())
    public = _point(once.public_key())
    told = json.dumps(head).encode()
    plain = len(told).to_bytes(4, "big") + told + file
    size = next((s for s in SIZES if s >= len(plain) + FRAME), None)
    if not size:
        raise ValueError("too large")
    shared = once.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), box))
    start = MAGIC + public
    return start + _cipher(shared, public, box).encrypt(bytes(12), plain + bytes(size - FRAME - len(plain)), start)


def looks_sealed(blob):
    """All a porter can check: the form. Whether it was really sealed only the house can tell."""
    if len(blob) not in SIZES or not blob.startswith(MAGIC):
        return False
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), blob[8:73])
        return True
    except ValueError:
        return False


def unseal(secret, blob):
    """(head, bytes of the file)"""
    if not looks_sealed(blob):
        raise NotSealed
    key = serialization.load_der_private_key(bytes.fromhex(secret), None)
    try:
        shared = key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), blob[8:73]))
        plain = _cipher(shared, blob[8:73], _point(key.public_key())).decrypt(bytes(12), blob[73:], blob[:73])
        end = 4 + int.from_bytes(plain[:4], "big")
        head = json.loads(plain[4:end])
        size = int(head.get("size", 0))
        if size < 0 or end + size > len(plain):
            raise NotSealed
        return head, plain[end:end + size]
    except (InvalidTag, ValueError, AttributeError, TypeError):
        raise NotSealed from None

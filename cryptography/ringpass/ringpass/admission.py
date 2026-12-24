"""The admission proof: "I hold the key of one output in this bucket, and it is worth at least the
minimum", plus a tag that is the same whenever that output returns to the same audience.

It is Monero's CLSAG with one change: the key image base is hashed from (audience, output key), not
from the output key alone. So the tag links visits to one audience, and links neither to another
audience nor to the key image that appears when the output is spent.
"""
import hashlib
import json
from dataclasses import asdict, dataclass

from . import rangeproof
from .group import G, H, L, hash_to_point, hash_to_scalar, is_member, msm, mul, random_scalar, sub

BUCKET_SIZES = (64, 128, 256, 512)


class AdmissionError(ValueError):
    pass


@dataclass(frozen=True)
class Terms:
    audience: str      # origin of the service, e.g. http://abc.onion
    min_atomic: int    # smallest acceptable output, in atomic units
    window: int        # an output counts for this many blocks
    bucket_size: int   # consecutive outputs forming the crowd

    def __post_init__(self):
        if not (isinstance(self.audience, str) and 0 < len(self.audience) <= 300):
            raise AdmissionError("bad audience")
        for name, low, high in (("min_atomic", 0, 2**64 - 1), ("window", 60, 100_000)):
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise AdmissionError(f"{name} must be an integer from {low} to {high}")
        if self.bucket_size not in BUCKET_SIZES:
            raise AdmissionError(f"bucket_size must be one of {BUCKET_SIZES}")

    def encode(self):
        return json.dumps(asdict(self), sort_keys=True).encode()


@dataclass(frozen=True)
class Secret:
    key: bytes      # one-time public key of the output
    private: int    # its private key
    mask: int       # blinding factor of its amount commitment
    amount: int


def member_id(tag):
    return hashlib.blake2b(tag, digest_size=10, person=b"ringpass-member").hexdigest()


def _bases(terms, ring):
    audience = terms.audience.encode()
    return [hash_to_point("ringpass/tag-base", audience, key) for key, _ in ring]


def _shifted(terms, ring, pseudo):
    """Commitment minus minimum minus pseudo commitment: a multiple of G only for the signer."""
    offset = msm([(1, pseudo), (terms.min_atomic, H)])
    return [sub(commitment, offset) for _, commitment in ring]


def _context(terms, nonce, bucket, ring, tag, aux, pseudo, range_proof):
    members = b"".join(key + commitment for key, commitment in ring)
    parts = (terms.encode(), nonce, bucket.to_bytes(8, "little"), members, tag, aux, pseudo,
             range_proof)
    seed = hash_to_scalar("ringpass/context", *parts).to_bytes(32, "little")
    return seed, hash_to_scalar("ringpass/mu-p", seed), hash_to_scalar("ringpass/mu-c", seed)


def _next(seed, left, right):
    return hash_to_scalar("ringpass/round", seed, left, right)


def prove(terms, nonce, bucket, ring, secret):
    """ring is the bucket's [(output key, amount commitment)]."""
    at = next((i for i, (key, _) in enumerate(ring) if key == secret.key), None)
    if at is None:
        raise AdmissionError("the output is not in this bucket")
    if secret.amount < terms.min_atomic:
        raise AdmissionError("the output is worth less than the minimum")
    if msm([(secret.mask, G), (secret.amount, H)]) != ring[at][1]:
        raise AdmissionError("the output does not open its commitment on chain")
    pseudo_mask = random_scalar()
    pseudo, range_proof = rangeproof.prove(secret.amount - terms.min_atomic, pseudo_mask)
    difference = (secret.mask - pseudo_mask) % L
    bases, shifted = _bases(terms, ring), _shifted(terms, ring, pseudo)
    tag, aux = mul(secret.private, bases[at]), mul(difference, bases[at])
    seed, mu_p, mu_c = _context(terms, nonce, bucket, ring, tag, aux, pseudo, range_proof)
    images = msm([(mu_p, tag), (mu_c, aux)])
    size = len(ring)
    responses = [random_scalar() for _ in ring]
    alpha = random_scalar()
    challenge = _next(seed, mul(alpha, G), mul(alpha, bases[at]))
    first = challenge if (at + 1) % size == 0 else None
    for step in range(1, size):
        i = (at + step) % size
        left = msm([(responses[i], G), (challenge * mu_p, ring[i][0]),
                    (challenge * mu_c, shifted[i])])
        right = msm([(responses[i], bases[i]), (challenge, images)])
        challenge = _next(seed, left, right)
        if (i + 1) % size == 0:
            first = challenge
    responses[at] = (alpha - challenge * (mu_p * secret.private + mu_c * difference)) % L
    scalars = b"".join(n.to_bytes(32, "little") for n in [first, *responses])
    return tag + aux + pseudo + range_proof + scalars


def verify(terms, nonce, bucket, ring, proof):
    """Returns the tag, or raises AdmissionError."""
    head = 96 + rangeproof.SIZE
    if len(proof) != head + 32 * (1 + len(ring)):
        raise AdmissionError("the proof has the wrong length for this bucket")
    tag, aux, pseudo, range_proof = proof[:32], proof[32:64], proof[64:96], proof[96:head]
    first, *responses = (int.from_bytes(proof[i:i + 32], "little")
                         for i in range(head, len(proof), 32))
    if max(first, *responses) >= L or not all(map(is_member, (tag, aux, pseudo))):
        raise AdmissionError("malformed proof")
    try:
        rangeproof.verify(pseudo, range_proof)
    except rangeproof.RangeProofError as error:
        raise AdmissionError(f"minimum not proven: {error}") from error
    bases, shifted = _bases(terms, ring), _shifted(terms, ring, pseudo)
    seed, mu_p, mu_c = _context(terms, nonce, bucket, ring, tag, aux, pseudo, range_proof)
    images = msm([(mu_p, tag), (mu_c, aux)])
    challenge = first
    for i, (key, _) in enumerate(ring):
        left = msm([(responses[i], G), (challenge * mu_p, key), (challenge * mu_c, shifted[i])])
        right = msm([(responses[i], bases[i]), (challenge, images)])
        challenge = _next(seed, left, right)
    if challenge != first:
        raise AdmissionError("no output in this bucket signed this proof")
    return tag

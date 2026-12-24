"""Locks 32 bytes until a date, with a public clock instead of a keeper.

A beacon signs the number of every round when its time comes, and nobody can make that signature
sooner. The lock is identity-based encryption (Boneh and Franklin) with the round number as the
identity: the signature of the round is the key. drand, run by some twenty organisations together,
is such a beacon. This is the idea of its tool tlock, not its file format.
"""

import hashlib
import json
import secrets
import urllib.request

from py_ecc.bls.hash_to_curve import hash_to_G1
from py_ecc.bls.point_compression import compress_G1, compress_G2, decompress_G1, decompress_G2
from py_ecc.optimized_bls12_381 import G2, curve_order, multiply, pairing

SUITE = b"BLS_SIG_BLS12381G1_XMD:SHA-256_SSWU_RO_NUL_"


class NotYet(Exception):
    pass


def _g2(data: bytes):
    return decompress_G2((int.from_bytes(data[:48], "big"), int.from_bytes(data[48:], "big")))


def _g2_bytes(point) -> bytes:
    return b"".join(part.to_bytes(48, "big") for part in compress_G2(point))


def _identity(number: int):
    return hash_to_G1(hashlib.sha256(number.to_bytes(8, "big")).digest(), SUITE, hashlib.sha256)


def _pad(shared) -> bytes:
    return hashlib.sha256(b"housewins jar" + b"".join(int(c).to_bytes(48, "big")
                                                      for c in shared.coeffs)).digest()


def lock(secret: bytes, number: int, beacon_key: str) -> dict:
    r = secrets.randbelow(curve_order - 1) + 1
    shared = pairing(_g2(bytes.fromhex(beacon_key)), multiply(_identity(number), r))
    body = bytes(a ^ b for a, b in zip(secret, _pad(shared), strict=True))
    return {"round": number, "beacon": beacon_key,
            "u": _g2_bytes(multiply(G2, r)).hex(), "v": body.hex()}


def unlock(sealed: dict, signature: str) -> bytes:
    point = decompress_G1(int.from_bytes(bytes.fromhex(signature), "big"))
    pad = _pad(pairing(_g2(bytes.fromhex(sealed["u"])), point))
    return bytes(a ^ b for a, b in zip(bytes.fromhex(sealed["v"]), pad, strict=True))


class Drand:
    """The public beacon. Asking it for a round tells it a date, and nothing about a jar."""

    name = "drand"
    chain = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
    key = ("83cf0f2896adee7eb8b5f01fcad3912212c437e0073e911fb90022d3e760183c8c4b450b6a0a6c3ac6a5776"
           "a2d1064510d1fec758c921cc22b0e17e63aaf4bcb5ed66304de9cf809bd274ca73bab4af5a6e9c76a4bc09e"
           "76eae8991ef5ece45a")
    genesis, period = 1692803367, 3
    hosts = ("https://api.drand.sh", "https://api2.drand.sh", "https://drand.cloudflare.com")

    def round_at(self, when: float) -> int:
        return max(0, int(-(-(when - self.genesis) // self.period))) + 1

    def signature(self, number: int, now: float) -> str:
        if now < self.genesis + (number - 1) * self.period:
            raise NotYet("The date on the label has not come yet.")
        problem = None
        for host in self.hosts:
            request = urllib.request.Request(f"{host}/{self.chain}/public/{number}",
                                             headers={"User-Agent": "client"})
            try:
                with urllib.request.urlopen(request, timeout=20) as answer:
                    return json.load(answer)["signature"]
            except (OSError, ValueError, KeyError) as error:
                problem = error
        raise NotYet(f"The public clock did not answer ({problem}). Check the internet connection "
                     "and try again; the jar does not mind waiting.")


class PracticeClock:
    """The same lock with a clock of our own, so that practice can jump to a date."""

    name = "practice"
    genesis, period = Drand.genesis, Drand.period
    round_at = Drand.round_at

    def __init__(self, secret: int):
        self._secret = secret
        self.key = _g2_bytes(multiply(G2, secret)).hex()

    @staticmethod
    def new_secret() -> int:
        return secrets.randbelow(curve_order - 1) + 1

    def signature(self, number: int, now: float) -> str:
        if now < self.genesis + (number - 1) * self.period:
            raise NotYet("The date on the label has not come yet.")
        return compress_G1(multiply(_identity(number), self._secret)).to_bytes(48, "big").hex()

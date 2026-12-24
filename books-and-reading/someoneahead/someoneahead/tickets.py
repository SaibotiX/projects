"""A ticket is six words on a piece of paper. The place keeps a sealed envelope that only they open.

What is inside, which road, since when, and which notes are whose, lies in the database encrypted
under a key made from the words, padded to one size, and under a name that is made from them too.
"""

import hashlib
import json
import secrets
import threading
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

WORDS = (Path(__file__).parent / "words.txt").read_text("utf-8").split()
KNOWN = set(WORDS)
SIZE = 4096
_slow = threading.Semaphore(2)  # each guess takes 16 MB and a moment, and only two run at once


def new_words(count=6):
    return " ".join(secrets.choice(WORDS) for _ in range(count))


def key_of(words):
    """The key for these words, or None if they cannot be a ticket."""
    said = words.lower().replace(",", " ").split()
    if len(said) != 6 or not set(said) <= KNOWN:
        return None
    with _slow:
        return hashlib.scrypt(" ".join(said).encode(), salt=b"someoneahead ticket", n=2**14, r=8,
                              p=1, dklen=32)


def name_of(key):
    return hashlib.sha256(b"name" + key).digest()


def seal(key, record):
    body = json.dumps(record, separators=(",", ":")).encode()
    if len(body) > SIZE:
        raise ValueError("this ticket is full")
    nonce = secrets.token_bytes(12)
    return nonce + AESGCM(hashlib.sha256(b"seal" + key).digest()).encrypt(nonce, body.ljust(SIZE), None)


def unseal(key, sealed):
    try:
        return json.loads(AESGCM(hashlib.sha256(b"seal" + key).digest()).decrypt(sealed[:12], sealed[12:], None))
    except InvalidTag:
        return None


def form_mark(key):
    """Goes into every form, so that no other page can send one in somebody's name."""
    return hashlib.sha256(b"form" + key).hexdigest()[:32]

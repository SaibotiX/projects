"""A backup of the rack and the addresses, closed with a phrase. The files in the rooms are not in it."""

import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .doors import Doors
from .vault import Mistake, private_folder, write_private

MAGIC = b"NOHOUSE-BACKUP-1"


def _cipher(phrase, salt):
    return AESGCM(Scrypt(salt, 32, 2**16, 8, 1).derive(" ".join(phrase.split()).encode()))


def make(house, phrase):
    if len(" ".join(phrase.split())) < 16:
        raise Mistake("Choose a phrase of at least 16 letters, for example five words that do not belong together. Whoever has the backup and the phrase has your house.")
    with house.lock:
        plain = json.dumps({"house": dict(house.kept), "doors": house.doors.secrets()}).encode()
    salt = os.urandom(16)
    return MAGIC + salt + _cipher(phrase, salt).encrypt(bytes(12), plain, MAGIC)


def restore(home, data, phrase):
    home = private_folder(home)
    if (home / "house.json").exists():
        raise Mistake(f"There is a house in {home} already. Restore into an empty folder.")
    try:
        if not data.startswith(MAGIC):
            raise ValueError
        kept = json.loads(_cipher(phrase, data[16:32]).decrypt(bytes(12), data[32:], MAGIC))
    except (InvalidTag, ValueError):
        raise Mistake("This is not a backup of a house, or the phrase is a different one.") from None
    Doors.restore(home, kept["doors"])
    kept["house"]["letters"] = []  # their files stayed behind
    write_private(home / "house.json", json.dumps(kept["house"], ensure_ascii=False).encode())

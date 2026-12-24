"""Signed statements, the evidence built from them, and JSON files that survive a crash."""

import base64
import json
import os
from pathlib import Path

from . import pages, seal
from .monero import Wallet


def digest(body: dict) -> str:
    return pages.digest(json.dumps(body, sort_keys=True, separators=(",", ":")).encode())


def sign(wallet: Wallet, kind: str, body: dict) -> dict:
    return {"body": body, "signature": wallet.sign(f"spendseal {kind} {digest(body)}")}


def check(wallet: Wallet, kind: str, record: dict, address: str) -> dict:
    text = f"spendseal {kind} {digest(record['body'])}"
    if not wallet.is_signed(text, address, record["signature"]):
        raise ValueError(f"the {kind} is not signed by {address}")
    return record["body"]


def judge(wallet: Wallet, evidence: dict) -> dict:
    """Decides from signed statements alone whether a seller delivered something other than sold.

    Needs no chain: a lock's tag, signed before the sale, matches only the true key image.
    """
    listing = evidence["listing"]["body"]
    address = listing["address"]
    check(wallet, "listing", evidence["listing"], address)
    offer = check(wallet, "offer", evidence["offer"], address)
    sealed = check(wallet, "seal", evidence["seal"], address)
    if offer["listing"] != digest(listing) or sealed["offer"] != digest(offer):
        raise ValueError("the statements belong to different sales")
    number = evidence["page"]
    cipher = base64.b64decode(evidence["cipher"])
    if pages.digest(cipher) != offer["ciphers"][offer["pages"].index(number)]:
        raise ValueError("this is not the ciphertext the seller signed")
    image = bytes.fromhex(evidence["key_image"])
    keys = seal.open_with(image, offer["locks"], sealed["locks"])
    if not keys:
        raise ValueError("the key image does not open this seal")
    for key in keys:
        blob = pages.decrypt(cipher, key, number)
        if blob is None or pages.digest(blob) != listing["leaves"][number]:
            return {"seller_cheated": True, "seller": address, "page": number}
    return {"seller_cheated": False, "seller": address, "page": number}


class Folder:
    """One JSON file per record. A write is complete or absent, never partial."""

    def __init__(self, path: Path):
        self._path = path
        path.mkdir(parents=True, exist_ok=True)

    def path(self, name: str) -> Path:
        if not name.isalnum():
            raise ValueError(f"not an identifier: {name!r}")
        return self._path / f"{name}.json"

    def get(self, name: str) -> dict | None:
        path = self.path(name)
        return json.loads(path.read_text()) if path.exists() else None

    def put(self, name: str, record: dict) -> None:
        path = self.path(name)
        fresh = path.with_suffix(".new")
        with open(os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
            json.dump(record, file)
            file.flush()
            os.fsync(file.fileno())
        fresh.replace(path)

    def all(self) -> dict[str, dict]:
        return {path.stem: json.loads(path.read_text()) for path in self._path.glob("*.json")}

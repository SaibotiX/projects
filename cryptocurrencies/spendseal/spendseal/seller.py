"""The selling side: publishes works, seals pages under payments, and releases paid keys."""

import base64
import secrets
import threading
from pathlib import Path

from . import curve, pages, records, seal
from .monero import Wallet, one_time_secret, to_pico, to_xmr


class Refused(Exception):
    """The request is understood and denied; the text is for the buyer."""


class Seller:
    def __init__(self, wallet: Wallet, home: Path, confirmations: int):
        self._wallet, self._confirmations = wallet, confirmations
        self._works = records.Folder(home / "works")
        self._trades = records.Folder(home / "trades")
        self._lock = threading.RLock()

    def publish(self, path: str, title: str, description: str, page_price: object) -> dict:
        texts = pages.split(Path(path).read_text(encoding="utf-8"))
        if not 0 < len(texts) <= pages.MAX_PAGES:
            raise ValueError(f"a work has 1 to {pages.MAX_PAGES} pages; this has {len(texts)}")
        blobs = [pages.salted(text) for text in texts]
        body = {
            "title": title,
            "description": description,
            "address": self._wallet.address(),
            "page_price": to_pico(page_price),
            "leaves": [pages.digest(blob) for blob in blobs],
        }
        name = records.digest(body)
        listing = records.sign(self._wallet, "listing", body)
        blobs = [base64.b64encode(blob).decode() for blob in blobs]
        self._works.put(name, {"listing": listing, "blobs": blobs})
        return {"listing": name, "pages": len(texts), "whole_xmr": to_xmr(body["page_price"] * len(texts))}

    def catalogue(self) -> list[dict]:
        works = self._works.all().items()
        return [{"listing": name, **summary(work["listing"]["body"])} for name, work in works]

    def listing(self, name: str) -> dict:
        return self._work(name)["listing"]

    def _work(self, name: str) -> dict:
        work = self._works.get(name)
        if work is None:
            raise Refused("no such listing")
        return work

    def _trade(self, name: str) -> dict:
        trade = self._trades.get(name)
        if trade is None:
            raise Refused("no such trade")
        return trade

    def offer(self, request: dict) -> dict:
        """Answers an unsent payment with encrypted pages and closed locks."""
        work = self._work(request["listing"])
        listing = work["listing"]["body"]
        numbers = request["pages"]
        if not numbers or numbers != sorted(set(numbers)) or not all(
            type(n) is int and 0 <= n < len(listing["leaves"]) for n in numbers
        ):
            raise Refused("pages must be ascending, distinct page numbers of the work")
        view, spend = self._wallet.secret("view_key"), self._wallet.secret("spend_key")
        x = one_time_secret(view, spend, request["tx_key"], request["outputs"][:16])
        if x is None:
            raise Refused("this transaction does not pay the listing's address")
        output = curve.base(x).hex()
        with self._lock:
            # A second seal for the same output would let one payment open two sales.
            used = any(t["offer"]["body"]["output"] == output for t in self._trades.all().values())
            if used or output in self._wallet.received():
                raise Refused("this payment was already used")
            key = secrets.token_bytes(32)
            ciphers = [
                pages.encrypt(base64.b64decode(work["blobs"][n]), key, n) for n in numbers
            ]
            ms, public = seal.new_locks()
            body = {
                "listing": request["listing"],
                "pages": numbers,
                "price": listing["page_price"] * len(numbers),
                "output": output,
                "ciphers": [pages.digest(cipher) for cipher in ciphers],
                "locks": public,
            }
            name = secrets.token_hex(16)
            offer = records.sign(self._wallet, "offer", body)
            secret = {"x": hex(x), "key": key.hex(), "ms": [hex(m) for m in ms]}
            self._trades.put(name, {"offer": offer, "secret": secret, "state": "offered"})
        return {
            "trade": name,
            "offer": offer,
            "ciphers": [base64.b64encode(cipher).decode() for cipher in ciphers],
        }

    def seal(self, name: str, pick: object) -> dict:
        if not seal.is_pick(pick):
            raise Refused(f"pick {seal.LOCKS // 2} distinct locks of {seal.LOCKS}")
        with self._lock:
            trade = self._trade(name)
            if "seal" in trade:
                if trade["pick"] != pick:
                    raise Refused("this offer was already sealed for another pick")
                return trade["seal"]
            secret, offer = trade["secret"], records.digest(trade["offer"]["body"])
            made = seal.make(
                int(secret["x"], 16),
                [int(m, 16) for m in secret["ms"]],
                pick,
                bytes.fromhex(secret["key"]),
                offer.encode(),
            )
            sealed = records.sign(self._wallet, "seal", {"offer": offer, **made})
            self._trades.put(name, trade | {"pick": pick, "seal": sealed})
        return sealed

    def release(self, name: str) -> dict:
        """Gives a paid buyer the key image at once, instead of at the next spend."""
        self.settle()
        trade = self._trade(name)
        if trade["state"] != "paid":
            return {"state": trade["state"]}
        x = int(trade["secret"]["x"], 16)
        output = bytes.fromhex(trade["offer"]["body"]["output"])
        return {"state": "paid", "key_image": curve.mul(x, curve.hash_to_point(output)).hex()}

    def settle(self) -> None:
        """Matches payments to trades. An output that pays too little, or that is time-locked, is
        frozen in the wallet: spending it would open the seal all the same."""
        with self._lock:
            waiting = {n: t for n, t in self._trades.all().items() if t["state"] == "offered"}
            if not waiting:
                return
            received = self._wallet.received()
            height = self._wallet.call("get_height")["height"]
            for name, trade in waiting.items():
                output = received.get(trade["offer"]["body"]["output"])
                if output is None:
                    continue
                transfer = self._wallet.call("get_transfer_by_txid", txid=output["tx_hash"])
                locked = transfer["transfer"]["unlock_time"] != 0
                if locked or output["amount"] < trade["offer"]["body"]["price"]:
                    self._wallet.call("freeze", key_image=output["key_image"])
                    self._trades.put(name, trade | {"state": "refused: underpaid or time-locked"})
                elif height - output["block_height"] >= self._confirmations:
                    self._trades.put(name, trade | {"state": "paid"})

    def sales(self) -> dict:
        self.settle()
        trades = [
            {
                "listing": trade["offer"]["body"]["listing"],
                "pages": len(trade["offer"]["body"]["pages"]),
                "xmr": to_xmr(trade["offer"]["body"]["price"]),
                "state": trade["state"],
            }
            for trade in self._trades.all().values()
        ]
        return {"works": self.catalogue(), "trades": trades}


def summary(body: dict) -> dict:
    return {
        "title": body["title"],
        "description": body["description"],
        "pages": len(body["leaves"]),
        "page_xmr": to_xmr(body["page_price"]),
        "seller": body["address"],
    }

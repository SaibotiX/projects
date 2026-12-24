"""Cards: what each player owns, without a name. A card is a secret in the player's browser.

Every change of money is one line in `moves`; a balance is the sum of its lines. Purses on a table
are lines of kind "purse" until the table is settled; after a crash they are given back.
"""

import hashlib
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from .chain import PICO, Refused, Rpc, Silent

COMPUTER = "computer"  # the card from which computer players bring purses and to which they win


class Sorry(Exception):
    """Something the player can read and act on."""


class Cards:
    def __init__(self, path: Path | str, till: Rpc, after_sending=lambda: None):
        self._till, self._after_sending = till, after_sending
        self._lock = threading.RLock()
        self._base = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._base.executescript("""
            CREATE TABLE IF NOT EXISTS cards(id TEXT PRIMARY KEY, spot INTEGER, address TEXT);
            CREATE TABLE IF NOT EXISTS moves(card TEXT, amount INTEGER, kind TEXT, ref TEXT,
                at REAL, UNIQUE(card, kind, ref));
            CREATE TABLE IF NOT EXISTS evenings(card TEXT, language TEXT, lasted INTEGER, at REAL);
            CREATE TABLE IF NOT EXISTS tells(card TEXT, language TEXT, line TEXT, place INTEGER,
                instead TEXT, note TEXT, computer INTEGER, at REAL);
        """)
        for card, ref, amount in self._base.execute(
                "SELECT card, ref, amount FROM moves p WHERE kind = 'purse' AND NOT EXISTS"
                " (SELECT 1 FROM moves WHERE kind = 'settled' AND ref = p.ref)").fetchall():
            self._move(card, -amount, "given back", ref)
        for (ref,) in self._base.execute(
                "SELECT DISTINCT ref FROM moves p WHERE kind = 'purse' AND NOT EXISTS"
                " (SELECT 1 FROM moves WHERE kind = 'settled' AND ref = p.ref)").fetchall():
            self._move("", 0, "settled", ref)
        self.address(COMPUTER)

    def new(self) -> str:
        secret = secrets.token_urlsafe(18)
        self.address(self.known(secret, new=True))
        return secret

    def known(self, secret: str, new: bool = False) -> str:
        card = hashlib.sha256(secret.encode()).hexdigest()
        if not new and not self._base.execute("SELECT 1 FROM cards WHERE id = ?",
                                              (card,)).fetchone():
            raise Sorry("This browser has no card yet. Reload the page to get one.")
        return card

    def address(self, card: str) -> str:
        with self._lock:
            row = self._base.execute("SELECT address FROM cards WHERE id = ?", (card,)).fetchone()
            if row:
                return row[0]
            made = self._till.call("create_address", account_index=0)
            self._base.execute("INSERT INTO cards VALUES (?, ?, ?)",
                               (card, made["address_index"], made["address"]))
            return made["address"]

    def balance(self, card: str) -> int:
        return self._base.execute("SELECT coalesce(sum(amount), 0) FROM moves WHERE card = ?",
                                  (card,)).fetchone()[0]

    def moves(self, card: str) -> list[dict]:
        return [{"amount": a, "kind": k, "at": t} for a, k, t in self._base.execute(
            "SELECT amount, kind, at FROM moves WHERE card = ? AND amount != 0"
            " ORDER BY rowid DESC LIMIT 12", (card,))]

    def _move(self, card: str, amount: int, kind: str, ref: str) -> bool:
        with self._lock:
            return self._base.execute("INSERT OR IGNORE INTO moves VALUES (?, ?, ?, ?, ?)",
                                      (card, amount, kind, ref, time.time())).rowcount == 1

    def lay(self, card: str, amount: int, ref: str) -> None:
        """Take a purse from a card and put it on a table."""
        with self._lock:
            if self.balance(card) < amount:
                raise Sorry("There is not enough on your card for this purse. Get coins first, "
                            "or play without a purse.")
            self._move(card, -amount, "purse", ref)

    def give_back(self, card: str, amount: int, ref: str) -> None:
        self._base.execute("DELETE FROM moves WHERE card = ? AND kind = 'purse' AND ref = ?",
                           (card, ref))

    def settle(self, ref: str, shares: dict[str, int]) -> None:
        """Hand out everything that lay on a table, all of it or, after a crash, none of it."""
        with self._lock:
            laid = -self._base.execute("SELECT coalesce(sum(amount), 0) FROM moves WHERE"
                                       " kind = 'purse' AND ref = ?", (ref,)).fetchone()[0]
            if sum(shares.values()) != laid:
                raise RuntimeError(f"table {ref}: {laid} was laid, {shares} would be paid")
            self._base.execute("BEGIN")
            for card, amount in shares.items():
                if amount:
                    self._move(card, amount, "from the table", ref)
            self._move("", 0, "settled", ref)
            self._base.execute("COMMIT")

    def collect(self) -> None:
        """Credit payments that have ten confirmations."""
        self._till.call("refresh")
        spots = dict(self._base.execute("SELECT spot, id FROM cards").fetchall())
        for paid in self._till.call("get_transfers", **{"in": True}).get("in", []):
            spot = paid["subaddr_index"]["minor"]
            if paid["confirmations"] >= 10 and spot in spots:
                self._move(spots[spot], paid["amount"], "paid in", f"{paid['txid']}/{spot}")

    def take_out(self, card: str, address: str) -> int:
        """Send everything on a card to an address. The network's fee comes out of the amount."""
        try:
            if not self._till.call("validate_address", address=address, any_net_type=False)["valid"]:
                raise Sorry("That is not a Monero address. Copy it again from your wallet.")
        except (Refused, Silent) as error:
            raise Sorry("The wallet does not answer. Nothing was sent; try again.") from error
        ref = secrets.token_hex(8)
        with self._lock:
            amount = self.balance(card)
            if amount < PICO // 1000:
                raise Sorry("There is less than 0.001 on your card: too little to send.")
            self._move(card, -amount, "taken out", ref)
        try:
            self._till.call("transfer", destinations=[{"address": address, "amount": amount}],
                            subtract_fee_from_outputs=[0])
        except Refused as error:
            self._move(card, amount, "came back", ref)
            raise Sorry(f"The wallet refused, and your coins are back on the card: {error}") from error
        except Silent as error:
            raise Sorry("The wallet did not answer in time. The coins may have been sent: look in "
                        "your own wallet before you ask the host.") from error
        self._after_sending()
        return amount

    def remember(self, card: str, language: str, lasted: int, tells: list[dict]) -> None:
        with self._lock:
            now = time.time()
            self._base.execute("INSERT INTO evenings VALUES (?, ?, ?, ?)",
                               (card, language, lasted, now))
            self._base.executemany("INSERT INTO tells VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
                (card, language, t["line"], t["place"], t["instead"], t["note"], t["computer"], now)
                for t in tells])

    def book(self, card: str) -> dict:
        """What a player has learnt about themselves: how long they lasted and what gave them away."""
        return {
            "evenings": [{"language": a, "lasted": b, "at": c} for a, b, c in self._base.execute(
                "SELECT language, lasted, at FROM evenings WHERE card = ? ORDER BY at", (card,))],
            "tells": [dict(zip(("language", "line", "place", "instead", "note", "computer", "at"), r))
                      for r in self._base.execute(
                "SELECT language, line, place, instead, note, computer, at FROM tells"
                " WHERE card = ? ORDER BY at DESC", (card,))],
        }

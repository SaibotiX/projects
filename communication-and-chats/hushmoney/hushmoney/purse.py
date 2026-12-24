"""Money. Every change is two lines in `moves` that cancel out, so nothing appears or disappears.

An account is a flat, a notice that holds money until it is over, the quiet pot of a house, the
computer neighbours' reserve, or `outside`: the wallets of people. The sum of all accounts but
`outside` is what the wallet of this program must hold.
"""

import secrets
import time

from .chain import PICO, Refused, Rpc, Silent
from .store import Store

COIN = PICO // 100
OUTSIDE = "outside"
COMPUTER = "computer"


class Sorry(Exception):
    """Something a person can read and act on."""


class Purse:
    def __init__(self, store: Store, till: Rpc | None, after_sending=lambda: None):
        self._store, self._till, self._after_sending = store, till, after_sending

    def balance(self, account: str) -> int:
        return self._store.row("SELECT coalesce(sum(amount), 0) FROM moves WHERE account = ?",
                               account)[0]

    def move(self, source: str, target: str, amount: int, kind: str, ref: str, at: float) -> None:
        if amount < 0:
            raise ValueError("money moves forward only")
        if amount == 0:
            return
        with self._store.change():
            if source != OUTSIDE and self.balance(source) < amount:
                raise Sorry("There are not enough coins in your letterbox for this. Open "
                            "“Your letterbox” and put some in first.")
            for account, signed in ((source, -amount), (target, amount)):
                self._store.run("INSERT INTO moves VALUES (?, ?, ?, ?, ?)",
                                account, signed, kind, ref, at)

    def lines(self, account: str) -> list[dict]:
        return [dict(row) for row in self._store.rows(
            "SELECT m.amount, m.kind, m.at, n.title FROM moves m LEFT JOIN notices n"
            " ON n.id = m.ref WHERE m.account = ? ORDER BY m.rowid DESC LIMIT 30", account)]

    def open(self, flat: str) -> None:
        """Give a flat an address of its own to be paid at."""
        made = self._till.call("create_address", account_index=0)
        self._store.run("UPDATE flats SET spot = ?, address = ? WHERE id = ?",
                        made["address_index"], made["address"], flat)

    def collect(self) -> None:
        """Credit payments that have ten confirmations."""
        spots = {row["spot"]: row["id"] for row in
                 self._store.rows("SELECT id, spot FROM flats WHERE spot IS NOT NULL")}
        self._till.call("refresh")
        for paid in self._till.call("get_transfers", **{"in": True}).get("in", []):
            spot = paid["subaddr_index"]["minor"]
            if paid["confirmations"] < 10 or spot not in spots:
                continue
            ref = f"{paid['txid']}/{spot}"
            with self._store.change():
                if self._store.run("INSERT OR IGNORE INTO paid_in VALUES (?)", ref):
                    self.move(OUTSIDE, spots[spot], paid["amount"], "paid in", ref, time.time())

    def take_out(self, flat: str, address: str) -> None:
        """Send everything a flat has to an address. The network's fee comes out of the amount."""
        try:
            if not self._till.call("validate_address", address=address)["valid"]:
                raise Sorry("That is not a Monero address. Copy it again from your wallet.")
        except (Refused, Silent) as error:
            raise Sorry("The wallet does not answer. Nothing was sent; try again.") from error
        ref = secrets.token_hex(8)
        with self._store.change():
            amount = self.balance(flat)
            if amount < COIN // 10:
                raise Sorry("There is less than a tenth of a coin in your letterbox: too little "
                            "to send.")
            self.move(flat, OUTSIDE, amount, "taken out", ref, time.time())
        try:
            self._till.call("transfer", destinations=[{"address": address, "amount": amount}],
                            subtract_fee_from_outputs=[0])
        except Refused as error:
            self.move(OUTSIDE, flat, amount, "came back", ref, time.time())
            raise Sorry("The wallet could not send this just now, and your coins are back in the "
                        f"letterbox. Try again in twenty minutes. It said: {error}") from error
        except Silent as error:
            raise Sorry("The wallet did not answer in time. The coins may have been sent: look in "
                        "your own wallet before you do anything else.") from error
        self._after_sending()

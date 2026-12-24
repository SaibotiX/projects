"""Practice: a private chain that makes a block every few seconds, and a pocket with coins in it."""

import threading

from .monero import PICO, MoneroError

EACH, PIECES = PICO // 4, 12


class Pocket:
    """Account 1 of a wallet plays the player's own wallet; account 0 receives what is mined."""

    def __init__(self, node, wallets):
        self._node, self._wallets, self.balance = node, wallets, 0
        with wallets.open("pocket") as wallet:
            self._miner = wallet.call("get_address", account_index=0)["address"]
            accounts = wallet.call("get_accounts")["subaddress_accounts"]
            if len(accounts) < 2:
                wallet.call("create_account")
            self.address = wallet.call("get_address", account_index=1)["address"]
            while node.call("get_block_count")["count"] < 80:
                self.mine(10)
            wallet.call("refresh")
            if not wallet.call("get_transfers", account_index=1, **{"in": True}).get("in"):
                wallet.call("transfer", account_index=0, destinations=[
                    {"address": self.address, "amount": EACH}] * PIECES)
                self.mine(10)
        self.look()

    def mine(self, blocks: int = 1) -> None:
        self._node.call("generateblocks", amount_of_blocks=blocks, wallet_address=self._miner)

    def look(self) -> None:
        with self._wallets.open("pocket") as wallet:
            wallet.call("refresh")
            self.balance = wallet.call("get_balance", account_index=1)["balance"]

    def pay(self, address: str, amount: int) -> None:
        with self._wallets.open("pocket") as wallet:
            wallet.call("transfer", account_index=1,
                        destinations=[{"address": address, "amount": amount}])
        self.look()

    def run(self, stop: threading.Event, every: float = 4) -> None:
        while not stop.wait(every):
            try:
                self.mine()
                self.look()
            except MoneroError:
                continue  # The next block is a few seconds away; the page shows lasting trouble.

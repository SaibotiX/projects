"""The house wallet: one account per room, so the purse of one room can never pay another."""

import sys
import threading

from .monero import MoneroError, Rpc
from .rooms import Refused, Rooms

_TX_BYTES = 1600  # an ordinary payment
_LATE = 12  # payments a room's postage covers, for people who bring their address late


class Purse:
    def __init__(self, wallet: Rpc, node: Rpc, rooms: Rooms, after_send=lambda: None):
        self._wallet, self._node, self._rooms = wallet, node, rooms
        self._after_send = after_send
        self._news = threading.Event()

    def address(self, room: str) -> tuple[int, str]:
        made = self._wallet.call("create_account", label=room)
        return made["account_index"], made["address"]

    def postage(self) -> int:
        """What the asker adds to the purse for network fees, so that writers get whole shares."""
        per_byte = self._node.call("get_fee_estimate")["fee"]
        return -(-per_byte * _TX_BYTES * _LATE // 10**8) * 10**8

    def check_address(self, address: object) -> str:
        if not isinstance(address, str) or not 90 < len(address.strip()) < 110:
            raise Refused("That is not a Monero address: it has 95 letters and digits.")
        if not self._wallet.call("validate_address", address=address.strip())["valid"]:
            raise Refused("That Monero address has a typing mistake in it. Copy it again.")
        return address.strip()

    def proof(self, room: str) -> dict:
        """The signed statement that this room's purse is unspent, checked again right now."""
        found = self._rooms.room(room)
        if not found["proof"]:
            raise Refused("There is no purse here yet.")
        house = self._wallet.call("get_address", account_index=0)["address"]
        result = self._wallet.call(
            "check_reserve_proof", address=house, message=room, signature=found["proof"])
        return {
            "address": house, "message": room, "signature": found["proof"],
            "good": result["good"], "total": result.get("total", 0), "spent": result.get("spent", 0),
        }

    # --- the loop

    def nudge(self) -> None:
        self._news.set()

    def run(self) -> None:
        while True:
            try:
                self.tick()
            except MoneroError as error:
                print(f"twominds: the wallet did not answer, trying again: {error}", file=sys.stderr)
            self._news.wait(3)
            self._news.clear()

    def tick(self) -> None:
        self._rooms.close_late()
        waiting, owed = self._rooms.waiting(), self._rooms.owed()
        if waiting or owed:
            self._wallet.call("refresh")
        for room in waiting:
            self._look_for_purse(room)
        for room, people in owed.items():
            self._pay(self._rooms.room(room), people)

    def _look_for_purse(self, room: dict) -> None:
        balance = self._wallet.call("get_balance", account_index=room["account"])
        self._rooms.received(room["id"], balance["balance"])
        if balance["unlocked_balance"] < room["purse"] + room["postage"]:
            return
        proof = self._wallet.call(
            "get_reserve_proof", all=False, account_index=room["account"],
            amount=balance["unlocked_balance"], message=room["id"])["signature"]
        self._rooms.open(room["id"], proof)

    def _pay(self, room: dict, people: list[dict]) -> None:
        people = people[:15]  # one transaction carries fifteen payments; the rest follow
        due = sum(person["share"] for person in people)
        balance = self._wallet.call("get_balance", account_index=room["account"])
        if balance["unlocked_balance"] < due:
            return  # the change of an earlier payment is still locked
        everybody = [person["id"] for person in people]
        order = {
            "account_index": room["account"], "get_tx_key": True, "priority": 1,
            "destinations": [{"amount": p["share"], "address": p["address"]} for p in people],
        }
        self._rooms.mark(room["id"], everybody, "sending")
        try:
            try:
                sent = self._wallet.call("transfer", **order)
            except MoneroError as error:
                if "no answer" in str(error):
                    raise
                # The postage is used up: take the fee from what is being sent.
                sent = self._wallet.call(
                    "transfer", **order, subtract_fee_from_outputs=list(range(len(people))))
        except MoneroError as error:
            if "no answer" in str(error):
                return  # may have been sent: recover() finds out at the next start
            self._rooms.mark(room["id"], everybody, "due", trouble=str(error))
            print(f"twominds: could not pay room {room['id']}: {error}", file=sys.stderr)
            return
        self._rooms.mark(room["id"], everybody, "sent", sent["tx_hash"], sent["tx_key"])
        self._wallet.call("store")
        self._after_send()

    def recover(self) -> None:
        """After a stop in the middle of a payment, ask the wallet what it really sent."""
        for room, people in self._rooms.owed("sending").items():
            account = self._rooms.room(room)["account"]
            found = self._wallet.call(
                "get_transfers", out=True, pending=True, pool=True, account_index=account)
            sent = {
                goal["address"]: move["txid"]
                for kind in ("out", "pending") for move in found.get(kind, [])
                for goal in move.get("destinations", [])
            }
            for person in people:
                tx = sent.get(person["address"])
                key = tx and self._wallet.call("get_tx_key", txid=tx)["tx_key"]
                self._rooms.mark(room, [person["id"]], "sent" if tx else "due", tx, key)

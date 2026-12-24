"""Tickets for the address book. Money is time: every payment counts in full, whenever it comes and however small or large
it is, and time that was not used is paid back on demand."""

import hashlib
import json
import os
import secrets
import threading
import time

from .monero import UNIT, MoneyError, Silence

PRICE, YEAR = 3 * 10**10, 365 * 86400  # an example price: 0.03 XMR for a year
LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # without I, L, O and U, which are misread
SMALLEST = 10**9  # less than this is not worth the fee of sending it back


class Trouble(Exception):
    """Something the person at the screen can understand and mend."""


def coins(amount):
    return f"{amount / UNIT:.12f}".rstrip("0").rstrip(".") or "0"


def key(code):
    letters = "".join(c for c in str(code).upper() if c.isalnum()).replace("I", "1").replace("L", "1").replace("O", "0")
    return hashlib.sha256(letters.encode()).hexdigest()  # 100 random bits need no slow hash


class Till:
    def __init__(self, path, now=time.time):
        self._path, self._now, self._lock, self.wallet = path, now, threading.RLock(), None
        self._known = json.loads(path.read_text()) if path.exists() else {}

    def _keep(self):
        fresh = self._path.with_suffix(".new")
        fresh.write_text(json.dumps(self._known))
        os.replace(fresh, self._path)

    def _open(self):
        if not self.wallet:
            raise Trouble("The till is not open yet. Try again in half a minute.")

    def issue(self):
        self._open()
        made = self.wallet("create_address", account_index=0)
        code = "".join(secrets.choice(LETTERS) for _ in range(20))
        with self._lock:
            # 'seen' is when a payment was first found settled: its time starts then, not while it was on its way.
            self._known[key(code)] = {"address": made["address"], "index": made["address_index"], "seen": {}, "returned": []}
            self._keep()
        return {"code": "-".join(code[i:i + 4] for i in range(0, 20, 4)), "address": made["address"]}

    def _find(self, code):
        ticket = self._known.get(key(code))
        if not ticket:
            raise Trouble("There is no ticket with this code. Compare it with the one you wrote down.")
        return ticket

    def look(self, code):
        self._open()
        with self._lock:
            ticket, now = self._find(code), self._now()
            moves = self.wallet("get_transfers", **{"in": True, "pool": True, "account_index": 0, "subaddr_indices": [ticket["index"]]})
            for move in moves.get("in", []):
                # A coin that its sender locked for later buys nothing until it is free.
                if move["txid"] not in ticket["seen"] and not (move["unlock_time"] and move.get("locked", True)):
                    ticket["seen"][move["txid"]] = [now, move["amount"]]
                    self._keep()
            left, last = 0, 0
            for moment, amount in sorted(list(ticket["seen"].values()) + [[m, -a] for m, a in ticket["returned"]]) + [[now, 0]]:
                left, last = max(0, left - round((moment - last) * PRICE / YEAR)) + amount, moment
            return {"address": ticket["address"], "paid": coins(sum(a for _, a in ticket["seen"].values())), "left": coins(left),
                    "coming": coins(sum(m["amount"] for m in moves.get("pool", []))), "piconero": left,
                    "until": now + left * YEAR / PRICE if left > 0 else 0, "returned": coins(sum(a for _, a in ticket["returned"]))}

    def check(self, code):
        seen = self.look(code)
        if seen["piconero"] <= 0:
            raise Trouble("Your payment is still on its way. Try again in a few minutes." if seen["coming"] != "0" else
                          "The time of this ticket is over. Pay to the same address and it goes on; the book you have stays yours."
                          if seen["paid"] != "0" else "Nothing has been paid for this ticket yet.")

    def give_back(self, code, address):
        with self._lock:
            amount = self.look(code)["piconero"]
            if amount < SMALLEST:
                raise Trouble("There is too little left on this ticket: sending it would cost more than it is worth.")
            if not self.wallet("validate_address", address=address, any_net_type=False)["valid"]:
                raise Trouble("This is not a Monero address of this network. Copy it again from your wallet.")
            ticket = self._find(code)
            ticket["returned"].append([self._now(), amount])
            self._keep()  # first written down, then sent: a crash in between must not pay twice
            try:
                self.wallet("transfer", destinations=[{"amount": amount, "address": address}], subtract_fee_from_outputs=[0])
            except Silence:
                raise Trouble("The wallet did not answer while sending. Look into your own wallet before you try again.") from None
            except MoneyError as error:
                ticket["returned"].pop()
                self._keep()
                if "unlocked" in str(error) or "not enough" in str(error):
                    raise Trouble("The coins are still settling, which takes about twenty minutes after a payment. Try again then.") from None
                raise
            return {"returned": coins(amount)}

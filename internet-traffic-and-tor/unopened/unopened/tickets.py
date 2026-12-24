"""Tickets for weighing a whole site. Money is pages: every payment counts in full whenever it comes, and what was not
used goes back to whoever holds the ticket."""

import hashlib
import json
import os
import secrets
import threading

from .monero import MoneyError, Silence, UNIT

PRICE, PAGES = 10**10, 500  # an example price: 0.01 XMR for 500 pages
EACH = PRICE // PAGES
LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # without I, L, O and U, which are misread
SMALLEST = 10**9  # less than this is not worth the fee of sending it back


class Trouble(Exception):
    """Something the person at the screen can understand and mend."""


def coins(amount):
    return f"{amount / UNIT:.12f}".rstrip("0").rstrip(".")


def key(code):
    letters = "".join(c for c in str(code).upper() if c.isalnum()).replace("I", "1").replace("L", "1").replace("O", "0")
    return hashlib.sha256(letters.encode()).hexdigest()  # 100 random bits need no slow hash


class Tickets:
    def __init__(self, path):
        self._path, self._lock, self.wallet = path, threading.RLock(), None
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
            self._known[key(code)] = {"address": made["address"], "index": made["address_index"], "used": 0, "returned": 0}
            self._keep()
        return "-".join(code[i:i + 4] for i in range(0, 20, 4))

    def _find(self, code):
        ticket = self._known.get(key(code))
        if not ticket:
            raise Trouble("There is no ticket with this code. Compare it with the one you wrote down.")
        return ticket

    def look(self, code):
        self._open()
        with self._lock:
            ticket = self._find(code)
            moves = self.wallet("get_transfers", **{"in": True, "pool": True, "account_index": 0, "subaddr_indices": [ticket["index"]]})
            # A coin that its sender locked for later buys nothing until it is free.
            paid = sum(m["amount"] for m in moves.get("in", []) if not (m["unlock_time"] and m.get("locked", True)))
            left = paid - ticket["used"] * EACH - ticket["returned"]
            return {"address": ticket["address"], "paid": coins(paid), "coming": coins(sum(m["amount"] for m in moves.get("pool", []))),
                    "pages": left // EACH, "left": coins(left), "piconero": left, "used": ticket["used"], "returned": coins(ticket["returned"])}

    def take(self, code, most):
        """Sets pages aside for a check, as many as there are up to most."""
        with self._lock:
            pages = min(most, self.look(code)["pages"])
            self._find(code)["used"] += pages
            self._keep()
            return key(code), pages

    def put_back(self, name, pages):
        with self._lock:
            self._known[name]["used"] -= pages
            self._keep()

    def give_back(self, code, address):
        with self._lock:
            amount = self.look(code)["piconero"]
            if amount < SMALLEST:
                raise Trouble("There is too little left on this ticket: sending it would cost more than it is worth.")
            if not self.wallet("validate_address", address=address, any_net_type=False)["valid"]:
                raise Trouble("This is not a Monero address of this network. Copy it again from your wallet.")
            ticket = self._find(code)
            ticket["returned"] += amount
            self._keep()  # first written down, then sent: a crash in between must not pay twice
            try:
                self.wallet("transfer", destinations=[{"amount": amount, "address": address}], subtract_fee_from_outputs=[0])
            except Silence:
                raise Trouble("The wallet did not answer while sending. Look into your own wallet before you try again.") from None
            except MoneyError as error:
                ticket["returned"] -= amount
                self._keep()
                if "unlocked" in str(error) or "not enough" in str(error):
                    raise Trouble("The coins are still settling, which takes about twenty minutes after a payment. Try again then.") from None
                raise
            return coins(amount)

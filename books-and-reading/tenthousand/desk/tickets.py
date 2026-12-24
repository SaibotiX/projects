"""Library tickets: a code nobody can guess, an address of its own, and the time its money buys."""

import hashlib
import json
import os
import secrets
import threading
from pathlib import Path

LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # without I, L, O and U, which are misread
YEAR = 365 * 86400


def tidy(code: str) -> str:
    """What somebody typed from a slip of paper, as it was printed."""
    letters = "".join(c for c in code.upper() if c.isalnum())
    return letters.replace("I", "1").replace("L", "1").replace("O", "0")


def standing(payments: list[dict], price: int) -> dict:
    """What a ticket is worth: every payment buys time in proportion, from its arrival or from the
    end of the time already bought, whichever is later. Nothing is too small, too large or too late.

    A payment is {amount, timestamp, confirmed, held}; held means the sender locked it for later."""
    until, paid = 0, 0
    counted = [p for p in payments if p["confirmed"] and not p["held"]]
    for payment in sorted(counted, key=lambda p: p["timestamp"]):
        until = max(until, payment["timestamp"]) + payment["amount"] * YEAR // price
        paid += payment["amount"]
    return {
        "until": until,
        "paid": paid,
        "arriving": sum(p["amount"] for p in payments if not p["confirmed"]),
        "held": sum(p["amount"] for p in payments if p["confirmed"] and p["held"]),
    }


class Tickets:
    def __init__(self, path: Path, wallet, price: int):
        self.path, self.wallet, self.price = path, wallet, price
        self.lock = threading.Lock()
        self.known = json.loads(path.read_text()) if path.exists() else {}

    def issue(self) -> str:
        code = "".join(secrets.choice(LETTERS) for _ in range(20))
        with self.lock:
            made = self.wallet.call("create_address", account_index=0)
            self.known[self._key(code)] = {"address": made["address"], "index": made["address_index"]}
            fresh = self.path.with_suffix(".new")
            fresh.write_text(json.dumps(self.known))
            os.replace(fresh, self.path)
        return "-".join(code[i : i + 4] for i in range(0, 20, 4))

    def look(self, code: str) -> dict | None:
        """The ticket's address and worth, read from the wallet each time; None for an unknown code."""
        ticket = self.known.get(self._key(code))
        if not ticket:
            return None
        found = self.wallet.call(
            "get_transfers", **{"in": True}, pool=True, account_index=0, subaddr_indices=[ticket["index"]]
        )
        payments = [
            {
                "amount": entry["amount"],
                "timestamp": entry["timestamp"],
                "confirmed": entry["type"] == "in",
                "held": entry.get("unlock_time", 0) != 0 and entry.get("locked", True),
            }
            for entry in found.get("in", []) + found.get("pool", [])
        ]
        return {"address": ticket["address"], **standing(payments, self.price)}

    @staticmethod
    def _key(code: str) -> str:
        return hashlib.sha256(tidy(code).encode()).hexdigest()  # 100 random bits need no slow hash

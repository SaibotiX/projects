"""Map cases: a code nobody can guess, an address of its own, and the books its money has opened."""

import hashlib
import json
import os
import re
import secrets
import threading
from pathlib import Path

LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # without I, L, O and U, which are misread


class Empty(Exception):
    pass


def tidy(code: str) -> str:
    """What somebody typed from a slip of paper, as it was printed."""
    letters = "".join(c for c in code.upper() if c.isalnum())
    return letters.replace("I", "1").replace("L", "1").replace("O", "0")


class Cases:
    def __init__(self, path: Path, wallet, price: int):
        self.path, self.wallet, self.price = path, wallet, price
        self.lock = threading.Lock()
        self.known = json.loads(path.read_text()) if path.exists() else {}

    def _save(self) -> None:
        fresh = self.path.with_suffix(".new")
        fresh.write_text(json.dumps(self.known))
        os.replace(fresh, self.path)

    def issue(self) -> str:
        code = "".join(secrets.choice(LETTERS) for _ in range(20))
        with self.lock:
            made = self.wallet.call("create_address", account_index=0)
            self.known[self._key(code)] = {"address": made["address"], "index": made["address_index"], "opened": []}
            self._save()
        return "-".join(code[i : i + 4] for i in range(0, 20, 4))

    def look(self, code: str) -> dict | None:
        """What is in a case, read from the wallet each time; None for an unknown code. Every payment
        counts, whenever it comes and whatever its size; what is left over stays for the next book."""
        case = self.known.get(self._key(code))
        if not case:
            return None
        found = self.wallet.call(
            "get_transfers", **{"in": True}, pool=True, account_index=0, subaddr_indices=[case["index"]]
        )
        paid = arriving = held = 0
        for entry in found.get("in", []) + found.get("pool", []):
            if entry["type"] != "in":
                arriving += entry["amount"]
            elif entry.get("unlock_time", 0) and entry.get("locked", True):
                held += entry["amount"]  # its sender locked it for later; it counts from the day it opens
            else:
                paid += entry["amount"]
        opened = len(case["opened"])
        return {"address": case["address"], "paid": paid, "arriving": arriving, "held": held,
                "opened": opened, "left": paid // self.price - opened, "over": paid % self.price}

    def open(self, code: str, mark: str) -> dict | None:
        """Opens a book for good. The mark is made in the browser from code and text, so the same
        book opens again without paying and the mark tells nobody which book it is."""
        if not re.fullmatch(r"[0-9a-f]{64}", mark):
            raise ValueError("A mark is 64 hexadecimal digits.")
        with self.lock:
            state = self.look(code)
            if not state:
                return None
            opened = self.known[self._key(code)]["opened"]
            if mark not in opened:
                if state["left"] < 1:
                    raise Empty
                opened.append(mark)
                self._save()
                state = {**state, "opened": state["opened"] + 1, "left": state["left"] - 1}
            return state

    @staticmethod
    def _key(code: str) -> str:
        return hashlib.sha256(tidy(code).encode()).hexdigest()  # 100 random bits need no slow hash

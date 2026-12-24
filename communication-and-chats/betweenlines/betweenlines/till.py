"""The till: turns Monero into time for a house."""

import hashlib
import http.client
import json
import re
import secrets
import time

UNIT = 10**12
DAY = 86400
MONTH = 30 * DAY
PRICE = 10**10  # piconero for thirty days of one house: 0.01 XMR, an example price


class MoneyError(Exception):
    pass


class Wallet:
    """monero-wallet-rpc with a password. Its challenge is tied to the connection, so both requests of the
    handshake use one."""

    def __init__(self, port, login):
        self._port, (self._user, self._password) = port, login

    def __call__(self, method, **params):
        body = json.dumps({"jsonrpc": "2.0", "id": 0, "method": method, "params": params})
        link = http.client.HTTPConnection("127.0.0.1", self._port, timeout=180)
        try:
            headers = {"Content-Type": "application/json"}
            link.request("POST", "/json_rpc", body, headers)
            answer = link.getresponse()
            data = answer.read()
            if answer.status == 401:
                headers["Authorization"] = self._answer(answer.getheader("WWW-Authenticate"))
                link.request("POST", "/json_rpc", body, headers)
                data = link.getresponse().read()
            result = json.loads(data)
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise MoneyError(f"the wallet does not answer: {error}") from error
        finally:
            link.close()
        if "result" not in result:
            raise MoneyError(result.get("error", {}).get("message", "the wallet refused"))
        return result["result"]

    def _answer(self, challenge):
        asked = dict(re.findall(r'(\w+)="?([^",]+)"?', challenge))

        def md5(*parts):
            return hashlib.md5(":".join(parts).encode()).hexdigest()
        mine, count = secrets.token_hex(8), "00000001"
        proof = md5(md5(self._user, asked["realm"], self._password), asked["nonce"], count, mine, "auth",
                    md5("POST", "/json_rpc"))
        return (f'Digest username="{self._user}", realm="{asked["realm"]}", nonce="{asked["nonce"]}", uri="/json_rpc", '
                f'algorithm=MD5, qop=auth, nc={count}, cnonce="{mine}", response="{proof}"')


def coins(amount):
    return f"{amount / UNIT:.12f}".rstrip("0").rstrip(".")


class Till:
    """Any amount buys the time it is worth, whenever it arrives, so no payment is too small, too large or too late."""

    def __init__(self, store, wallet):
        self._store, self._wallet = store, wallet
        self._coming = {}  # place: amount seen but not yet in a block

    def address(self, house):
        """Made when somebody first asks how to pay, and then the same for ever."""
        row = self._store.one("SELECT address FROM house WHERE id=?", house)
        if not row["address"]:
            made = self._wallet("create_address", account_index=0)
            self._store.run("UPDATE house SET place=?, address=? WHERE id=? AND address IS NULL", made["address_index"], made["address"], house)
            row = self._store.one("SELECT address FROM house WHERE id=?", house)
        return row["address"]

    def turn(self):
        moves = self._wallet("get_transfers", **{"in": True, "pool": True, "account_index": 0})
        coming = {}
        for move in moves.get("pool", []):
            place = move["subaddr_index"]["minor"]
            coming[place] = coming.get(place, 0) + move["amount"]
        for move in moves.get("in", []):
            if not move["unlock_time"]:  # a coin that its sender locked for later buys nothing yet
                self.credit(move["txid"], move["subaddr_index"]["minor"], move["amount"])
        self._coming = coming

    def credit(self, tx, place, amount):
        """Counts one payment, once. True if it was new and belongs to a house."""
        with self._store.together():
            house = self._store.one("SELECT id, until FROM house WHERE place=?", place)
            if not house or not self._store.run("INSERT OR IGNORE INTO payment VALUES (?,?,?,?)", tx, place, amount, time.time()):
                return False
            self._store.run("UPDATE house SET until=? WHERE id=?", max(house["until"], time.time()) + amount * MONTH / PRICE, house["id"])
        return True

    def view(self, house):
        address = self.address(house)
        place = self._store.one("SELECT place FROM house WHERE id=?", house)["place"]
        paid = self._store.all("SELECT amount, at FROM payment WHERE place=? ORDER BY at DESC LIMIT 20", place)
        return {"address": address, "price": coins(PRICE), "coming": coins(self._coming[place]) if place in self._coming else None,
                "paid": [{"amount": coins(p["amount"]), "days": round(p["amount"] * 30 / PRICE, 1), "at": int(p["at"])} for p in paid]}

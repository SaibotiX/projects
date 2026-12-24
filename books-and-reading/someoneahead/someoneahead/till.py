"""The till: turns Monero into time for the road of a group."""

import hashlib
import http.client
import json
import re
import secrets

UNIT = 10**12
MONTH = 30 * 86400
PRICE = 2 * 10**10  # piconero for thirty days of one group's road: 0.02 XMR, an example price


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

    price = f"{coins(PRICE)} XMR"

    def __init__(self, place):
        self._place, self._store = place, place.store
        self.chain = None  # set once the wallets are open
        self.trouble = "The till is still opening. Load this page again in a minute."
        self._coming = {}  # place: amount seen but not yet in a block

    def turn(self):
        moves = self.chain.shop("get_transfers", **{"in": True, "pool": True, "account_index": 0})
        coming = {}
        for move in moves.get("pool", []):
            minor = move["subaddr_index"]["minor"]
            coming[minor] = coming.get(minor, 0) + move["amount"]
        for move in moves.get("in", []):
            if not move["unlock_time"]:  # a coin that its sender locked for later buys nothing yet
                self.credit(move["txid"], move["subaddr_index"]["minor"], move["amount"])
        self._coming = coming

    def credit(self, tx, minor, amount):
        """Counts one payment, once. True if it was new and belongs to a road."""
        with self._store.together():
            door = self._store.one("SELECT id, until FROM door WHERE place=?", minor)
            if not door or not self._store.run("INSERT OR IGNORE INTO payment VALUES (?,?,?)", tx, minor, amount):
                return False
            self._store.run("UPDATE door SET until=? WHERE id=?",
                            max(door["until"], self._place.now()) + amount * MONTH / PRICE, door["id"])
        return True

    def bill(self, road):
        """Where to pay for this road and what came so far, or None while the till is shut."""
        if not self.chain:
            return None
        row = self._store.one("SELECT place, address FROM door WHERE id=?", road)
        if not row["address"]:
            try:
                made = self.chain.shop("create_address", account_index=0)
            except MoneyError as error:
                self.trouble = f"The till is stuck: {error}. Please try again in a minute."
                return None
            self._store.run("UPDATE door SET place=?, address=? WHERE id=? AND address IS NULL",
                            made["address_index"], made["address"], road)
            row = self._store.one("SELECT place, address FROM door WHERE id=?", road)
        paid = self._store.all("SELECT amount FROM payment WHERE place=? ORDER BY tx LIMIT 50", row["place"])
        coming = self._coming.get(row["place"])
        return {"address": row["address"], "coming": f"{coins(coming)} XMR" if coming else None,
                "paid": [f"{coins(p['amount'])} XMR, for {p['amount'] * 30 / PRICE:.3g} days" for p in paid]}

    def from_purse(self, road, part):
        """Practice only: pays a part of the price from the purse with worthless coins."""
        self.chain.pay(self.bill(road)["address"], int(PRICE * part))

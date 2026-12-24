"""The till: turns Monero into evenings. Any amount buys the time it is worth, whenever it arrives, so no payment
is too small, too large or too late."""

import hashlib
import http.client
import json
import re
import secrets

UNIT = 10**12
PRICE, DAYS = 10**10, 30  # an example price: 0.01 XMR for thirty days
DAY = 86400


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


def seconds_for(amount):
    return amount * DAYS * DAY / PRICE


class Till:
    def __init__(self, tables, wallet):
        self._tables, self._wallet, self._coming = tables, wallet, {}

    def turn(self):
        """Gives an address to each table that asked for one, and takes in what has arrived."""
        for code in self._tables.without_address():
            made = self._wallet("create_address", account_index=0, label=code)
            self._tables.give_address(code, made["address_index"], made["address"])
        moves = self._wallet("get_transfers", **{"in": True, "pool": True, "account_index": 0})
        coming = {}
        for move in moves.get("pool", []):
            place = move["subaddr_index"]["minor"]
            coming[place] = coming.get(place, 0) + move["amount"]
        for place in set(coming) | set(self._coming):
            if coming.get(place, 0) != self._coming.get(place, 0):
                self._tables.on_its_way(place, coming.get(place, 0))
        self._coming = coming
        for move in moves.get("in", []):
            if not move["unlock_time"]:  # a coin that its sender locked for later buys nothing yet
                self._tables.credit(move["txid"], move["subaddr_index"]["minor"], move["amount"])

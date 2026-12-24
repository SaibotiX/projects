"""The till: turns Monero into days on the street, and days that were not used back into Monero."""

import hashlib
import http.client
import json
import re
import secrets
import time

UNIT = 10**12
PRICE = 5 * 10**8  # piconero for one day: 0.0005 XMR, an example price
DAY = 86400
SMALLEST_REFUND = 10**8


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
    return amount * DAY / PRICE


class Till:
    """Any amount buys the time it is worth, whenever it arrives, so no payment is too small, too large or
    too late."""

    def __init__(self, store, desks, wallet):
        self._store, self._desks, self._wallet = store, desks, wallet
        self._coming = {}  # place: amount seen but not yet in a block

    def _give_address(self):
        for row in self._store.all("SELECT id FROM desk WHERE kind='house' AND address IS NULL"):
            made = self._wallet("create_address", account_index=0, label=row["id"])
            self._store.run("UPDATE desk SET place=?, address=? WHERE id=?", made["address_index"], made["address"], row["id"])
            self._desks.by_id(row["id"]).bump()

    def _take_in(self):
        moves = self._wallet("get_transfers", **{"in": True, "pool": True, "account_index": 0})
        coming = {}
        for move in moves.get("pool", []):
            place = move["subaddr_index"]["minor"]
            coming[place] = coming.get(place, 0) + move["amount"]
        changed = {p for p in set(coming) | set(self._coming) if coming.get(p) != self._coming.get(p)}
        self._coming = coming
        for move in moves.get("in", []):
            if move["unlock_time"]:  # a coin that its sender locked for later buys nothing yet
                continue
            if self.credit(move["txid"], move["subaddr_index"]["minor"], move["amount"]):
                changed.add(move["subaddr_index"]["minor"])
        for place in changed:
            row = self._store.one("SELECT id FROM desk WHERE place=?", place)
            if row:
                self._desks.by_id(row["id"]).bump()

    def credit(self, tx, place, amount):
        """Counts one payment, once. True if it was new and belongs to a house."""
        with self._store.together():
            house = self._store.one("SELECT id, until FROM desk WHERE place=?", place)
            if not house or not self._store.run("INSERT OR IGNORE INTO payment VALUES (?,?,?,?)", tx, place, amount, time.time()):
                return False
            self._store.run("UPDATE desk SET until=? WHERE id=?",
                            max(house["until"], time.time()) + seconds_for(amount), house["id"])
        return True

    def leave(self, desk, address):
        """Closes the house now and owes its owner the time that is left. Returns the amount."""
        if not self._wallet("validate_address", address=address, any_net_type=False).get("valid"):
            raise LookupError("That is not a Monero address of this network. Check it for a slip.")
        with self._store.together():
            until = self._store.one("SELECT until FROM desk WHERE id=?", desk.id)["until"]
            amount = int(max(0, until - time.time()) * PRICE / DAY)
            if amount < SMALLEST_REFUND:
                raise LookupError("What is left is worth less than the network's fee for sending it.")
            self._store.run("UPDATE desk SET until=0 WHERE id=?", desk.id)
            self._store.run("INSERT INTO refund (desk, address, amount, state, at) VALUES (?,?,?,'owed',?)",
                            desk.id, address, amount, time.time())
        desk.bump()
        return amount

    def owes(self):
        return bool(self._store.one("SELECT id FROM refund WHERE state IN ('owed','signed')"))

    def _pay_back(self):
        """The signed payment is stored before it is sent, so an interruption can repeat only that very one."""
        for debt in self._store.all("SELECT * FROM refund WHERE state IN ('owed','signed') ORDER BY id"):
            try:
                if debt["state"] == "owed":
                    if self._wallet("get_balance", account_index=0)["unlocked_balance"] < debt["amount"]:
                        self._note(debt, "The coins rest for ten blocks, about twenty minutes, before they can go back.")
                        return
                    made = self._wallet("transfer", destinations=[{"amount": debt["amount"], "address": debt["address"]}],
                                        subtract_fee_from_outputs=[0], do_not_relay=True, get_tx_metadata=True)
                    debt["tx"], debt["sealed"] = made["tx_hash"], made["tx_metadata"]
                    self._store.run("UPDATE refund SET state='signed', tx=?, sealed=? WHERE id=?", debt["tx"], debt["sealed"], debt["id"])
                if not self._went_out(debt["tx"]):
                    self._wallet("relay_tx", hex=debt["sealed"])
                self._store.run("UPDATE refund SET state='sent', note=NULL, sealed=NULL WHERE id=?", debt["id"])
                self._desks.by_id(debt["desk"]).bump()
            except MoneyError as error:
                self._note(debt, f"Not sent yet: {error}. It is tried again.")
                return  # a later payment might use the same coins

    def _went_out(self, tx):
        try:
            return bool(self._wallet("get_transfer_by_txid", txid=tx).get("transfer"))
        except MoneyError:
            return False

    def _note(self, debt, text):
        if debt["note"] != text:
            self._store.run("UPDATE refund SET note=? WHERE id=?", text, debt["id"])
            self._desks.by_id(debt["desk"]).bump()

    def turn(self):
        self._give_address()
        self._take_in()
        self._pay_back()

    def view(self, desk):
        row = self._store.one("SELECT address, until, place FROM desk WHERE id=?", desk.id)
        paid = self._store.all("SELECT amount, at FROM payment WHERE place=? ORDER BY at", row["place"])
        back = self._store.all("SELECT amount, state, tx, note, address FROM refund WHERE desk=? ORDER BY id", desk.id)
        return {"address": row["address"], "until": row["until"],
                "coming": coins(self._coming[row["place"]]) if self._coming.get(row["place"]) else None,
                "worth": coins(int(max(0, row["until"] - time.time()) * PRICE / DAY) // 10**6 * 10**6),
                "paid": [{"amount": coins(p["amount"]), "days": round(seconds_for(p["amount"]) / DAY, 2), "at": p["at"]} for p in paid],
                "back": [{**b, "amount": coins(b["amount"])} for b in back]}

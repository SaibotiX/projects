"""The till: Monero buys the eyes of strangers, and what was not used goes back."""

import hashlib
import http.client
import json
import re
import secrets

from .court import JURY, PRICE, Refused

UNIT = 10**12
SMALLEST_REFUND = 10**8  # below this the fee of the network eats it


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
    """Any amount is credited, whenever it arrives, so no payment is too small, too large or too late."""

    def __init__(self, court):
        self._court, self._store = court, court.store
        self.chain = None  # set once the wallets are open
        self.trouble = "The till is still opening. This takes a minute or so."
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
        self._pay_back()

    def credit(self, tx, minor, amount):
        """Counts one payment, once. True if it was new and belongs to a ticket."""
        with self._store.together():
            row = self._store.one("SELECT id FROM ticket WHERE place=?", minor)
            if not row or not self._store.run("INSERT OR IGNORE INTO payment VALUES (?,?,?)", tx, minor, amount):
                return False
            self._store.run("UPDATE ticket SET coins=coins+? WHERE id=?", amount, row["id"])
        return True

    def view(self, secret):
        mine = self._court._ticket(secret)
        coming = self._coming.get(mine["place"])
        back = self._store.all("SELECT amount, state, note, tx, address FROM refund WHERE ticket=?", mine["id"])
        return {"price": coins(PRICE * JURY), "open": bool(self.chain), "trouble": None if self.chain else self.trouble,
                "purse": self.chain.home if self.chain and self._court.practice else None,
                "address": mine["address"], "coins": coins(mine["coins"]), "coming": coins(coming) if coming else None,
                "back": [{**dict(b), "amount": coins(b["amount"])} for b in back]}

    def address(self, secret):
        self._must_be_open()
        mine = self._court._ticket(secret)
        if not mine["address"]:
            made = self.chain.shop("create_address", account_index=0)
            self._store.run("UPDATE ticket SET place=?, address=? WHERE id=? AND address IS NULL",
                            made["address_index"], made["address"], mine["id"])

    def from_purse(self, secret):
        """Practice only: pays for one jury with worthless coins."""
        self.address(secret)
        self.chain.pay(self._court._ticket(secret)["address"], PRICE * JURY)

    def leave(self, secret, address):
        """Owes the holder of the ticket all bought eyes that are left."""
        self._must_be_open()
        if not isinstance(address, str) or not self.chain.shop("validate_address", address=address.strip()).get("valid"):
            raise Refused("That is not a Monero address of this network. Check it for a slip.")
        with self._store.together():
            mine = self._court._ticket(secret)
            if mine["coins"] < SMALLEST_REFUND:
                raise Refused("There is nothing bought left on this ticket, or less than sending it costs.")
            self._store.run("UPDATE ticket SET coins=0 WHERE id=?", mine["id"])
            self._store.run("INSERT INTO refund (id, ticket, address, amount, state) VALUES (?,?,?,?,'owed')",
                            secrets.token_hex(8), mine["id"], address.strip(), mine["coins"])

    def owes(self):
        return bool(self._store.one("SELECT id FROM refund WHERE state<>'sent'"))

    def _must_be_open(self):
        if not self.chain:
            raise Refused(self.trouble)

    def _pay_back(self):
        """The signed payment is stored before it is sent, so an interruption can repeat only that very one.
        A signed one goes first: another payment might otherwise be made from the same coins."""
        for debt in self._store.all("SELECT * FROM refund WHERE state<>'sent' ORDER BY state='owed', id"):
            tx, sealed = debt["tx"], debt["sealed"]
            try:
                if debt["state"] == "owed":
                    if self.chain.shop("get_balance", account_index=0)["unlocked_balance"] < debt["amount"]:
                        self._note(debt, "The coins rest for ten blocks, about twenty minutes, before they can go back.")
                        return
                    made = self.chain.shop("transfer", destinations=[{"amount": debt["amount"], "address": debt["address"]}],
                                           subtract_fee_from_outputs=[0], do_not_relay=True, get_tx_metadata=True)
                    tx, sealed = made["tx_hash"], made["tx_metadata"]
                    self._store.run("UPDATE refund SET state='signed', tx=?, sealed=? WHERE id=?", tx, sealed, debt["id"])
                if not self._went_out(tx):
                    self.chain.shop("relay_tx", hex=sealed)
                self._store.run("UPDATE refund SET state='sent', note=NULL, sealed=NULL WHERE id=?", debt["id"])
            except MoneyError as error:
                self._note(debt, f"Not sent yet: {error}. It is tried again.")
                return

    def _went_out(self, tx):
        try:
            return bool(self.chain.shop("get_transfer_by_txid", txid=tx).get("transfer"))
        except MoneyError:
            return False

    def _note(self, debt, text):
        self._store.run("UPDATE refund SET note=? WHERE id=?", text, debt["id"])

"""Monero: a wallet over RPC, and the practice money, a private chain on this computer whose coins are worth nothing."""

import hashlib
import http.client
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

UNIT = 10**12
NODE, SHOP, PURSE = 29655, 29657, 29658


class MoneyError(Exception):
    pass


class Silence(MoneyError):
    """No answer came, so nobody knows whether the wallet did it."""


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
            raise Silence(f"the wallet does not answer: {error}") from error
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


class Chain:
    def __init__(self, tools, folder):
        self._tools, self._folder = Path(tools), Path(folder)
        self._running = []
        self.shop = self.purse = self.home = None

    def start(self):
        self._folder.mkdir(parents=True, exist_ok=True)
        self._run("monerod", "--regtest", "--keep-fakechain", "--offline", "--fixed-difficulty", "1",
                  "--data-dir", self._folder / "node", "--no-zmq", "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", NODE,
                  "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", NODE + 1, "--log-level", "0")
        self._until(lambda: self._node("get_info"), "the private Monero node")
        self.shop, self.purse = self._wallet(SHOP, "shop"), self._wallet(PURSE, "purse")
        self.home = self.purse("get_address", account_index=0)["address"]
        while self._node("get_info")["height"] < 80:
            self.mine(10)
        self.purse("refresh")

    def mine(self, blocks=1):
        self._node("generateblocks", amount_of_blocks=blocks, wallet_address=self.home)

    def waiting(self):
        """Are there payments that no block holds yet?"""
        return self._node("get_info")["tx_pool_size"] > 0

    def pay(self, address, amount):
        return self.purse("transfer", destinations=[{"amount": amount, "address": address}])["tx_hash"]

    def outside(self, name):
        """What anybody can read on the public ledger about one payment."""
        found = self._ask("/get_transactions", {"txs_hashes": [name], "decode_as_json": True})["txs"][0]
        inside = json.loads(found["as_json"])
        return {"id": name, "waiting": found["in_pool"], "bytes": len(found["as_hex"] or found["pruned_as_hex"] + found["prunable_as_hex"]) // 2,
                "fee": inside["rct_signatures"]["txnFee"], "ring": [len(i["key"]["key_offsets"]) for i in inside["vin"]],
                "spends": [i["key"]["k_image"] for i in inside["vin"]], "amounts": [o["amount"] for o in inside["vout"]],
                "to": [next(iter(o["target"].values()))["key"] for o in inside["vout"]]}

    def _wallet(self, port, name):
        login = ("unopened", secrets.token_urlsafe(16))
        folder = self._folder / "wallets"
        folder.mkdir(exist_ok=True)
        # The password goes in by a file only this user can read: every program here can read a command line.
        with tempfile.NamedTemporaryFile("w", dir=os.environ.get("XDG_RUNTIME_DIR"), suffix=".conf") as settings:
            settings.write(f"rpc-login={':'.join(login)}\n")
            settings.flush()
            self._run("monero-wallet-rpc", "--config-file", settings.name, "--allow-mismatched-daemon-version",
                      "--trusted-daemon", "--daemon-address", f"127.0.0.1:{NODE}", "--rpc-bind-ip", "127.0.0.1",
                      "--rpc-bind-port", port, "--wallet-dir", folder, "--log-level", "0",
                      "--log-file", self._folder / f"{name}.log")
            wallet = Wallet(port, login)
            self._until(lambda: wallet("get_version"), f"the {name} wallet")
        if (folder / f"{name}.keys").exists():
            wallet("open_wallet", filename=name, password="")
        else:
            wallet("create_wallet", filename=name, password="", language="English")
        wallet("auto_refresh", enable=True, period=2)
        return wallet

    def _run(self, program, *arguments):
        with open(self._folder / "programs.log", "ab") as log:
            self._running.append(subprocess.Popen([self._tools / program, "--non-interactive", *map(str, arguments)],
                                                  stdin=subprocess.DEVNULL, stdout=log, stderr=log))

    def _until(self, ready, what):
        end = time.monotonic() + 120
        while True:
            try:
                return ready()
            except MoneyError as error:
                if self._running[-1].poll() is not None or time.monotonic() > end:
                    raise MoneyError(f"{what} did not start; see {self._folder / 'programs.log'}") from error
                time.sleep(0.3)

    @staticmethod
    def _ask(path, question):
        link = http.client.HTTPConnection("127.0.0.1", NODE, timeout=120)
        try:
            link.request("POST", path, json.dumps(question))
            return json.loads(link.getresponse().read())
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise MoneyError(f"the node does not answer: {error}") from error
        finally:
            link.close()

    def _node(self, method, **params):
        answer = self._ask("/json_rpc", {"jsonrpc": "2.0", "id": 0, "method": method, "params": params})
        if "result" not in answer:
            raise MoneyError(answer.get("error", {}).get("message", "the node refused"))
        return answer["result"]

    def stop(self):
        for wallet in (self.shop, self.purse):
            if wallet:
                try:
                    wallet("store")
                except MoneyError:
                    pass  # it is stopped below in any case, and finds its coins again on the chain
        for process in reversed(self._running):
            process.terminate()
        for process in self._running:
            try:
                process.wait(30)
            except subprocess.TimeoutExpired:
                process.kill()

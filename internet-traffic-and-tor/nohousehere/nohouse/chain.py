"""The practice money: a private Monero chain on this computer, the porter's wallet and a purse to pay from."""

import http.client
import json
import os
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

from .money import MoneyError, Wallet

NODE, SHOP, PURSE = 29860, 29862, 29863


class Chain:
    def __init__(self, tools, folder):
        self._tools, self._folder = Path(tools), Path(folder)
        self._running = []
        self.shop = self.purse = None
        self._home = None
        self.shop_login = None

    def start(self):
        self._folder.mkdir(parents=True, exist_ok=True)
        self._run("monerod", "--regtest", "--keep-fakechain", "--offline", "--fixed-difficulty", "1",
                  "--data-dir", self._folder / "node", "--no-zmq", "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", NODE,
                  "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", NODE + 1, "--log-level", "0")
        self._until(lambda: self._node("get_info"), "the private Monero node")
        self.shop, self.purse = self._wallet(SHOP, "shop"), self._wallet(PURSE, "purse")
        self._home = self.purse("get_address", account_index=0)["address"]
        while self._node("get_info")["height"] < 80:
            self.mine(10)
        self.purse("refresh")

    def mine(self, blocks=1):
        self._node("generateblocks", amount_of_blocks=blocks, wallet_address=self._home)

    def waiting(self):
        """Are there payments that no block holds yet?"""
        return self._node("get_info")["tx_pool_size"] > 0

    def pay(self, address, amount):
        self.purse("transfer", destinations=[{"amount": amount, "address": address}])

    def _wallet(self, port, name):
        login = ("till", secrets.token_urlsafe(16))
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
            if name == "shop":
                self.shop_login = ":".join(login)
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
    def _node(method, **params):
        link = http.client.HTTPConnection("127.0.0.1", NODE, timeout=120)
        try:
            link.request("POST", "/json_rpc", json.dumps({"jsonrpc": "2.0", "id": 0, "method": method, "params": params}))
            answer = json.loads(link.getresponse().read())
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise MoneyError(f"the node does not answer: {error}") from error
        finally:
            link.close()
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
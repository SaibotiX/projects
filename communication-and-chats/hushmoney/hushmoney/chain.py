"""A private Monero chain with worthless coins: one node, two wallets, blocks on demand.

`till` is the wallet of this program. `pocket` stands for the visitor's own wallet somewhere else: it holds
the mined coins, pays them in and receives what is taken out.
"""

import json
import os
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

BIN = Path(os.environ.get("MONERO_DIR") or Path(__file__).resolve().parents[3] / ".tools" / "monero")
PICO = 10**12
FIRST_BLOCKS = 80  # mined coins stay locked for 60 blocks
STEP = 10          # blocks asked for in one call; a busy machine needs seconds for each


class Refused(Exception):
    """Monero answered, and the answer is no: nothing was sent."""


class Silent(Exception):
    """Monero did not answer: what happened is unknown."""


class Rpc:
    def __init__(self, port: int):
        self._url = f"http://127.0.0.1:{port}/json_rpc"

    def call(self, method: str, **params) -> dict:
        body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": method, "params": params})
        ask = urllib.request.Request(self._url, body.encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(ask, timeout=180) as answer:
                said = json.load(answer)
        except (OSError, urllib.error.URLError, ValueError) as error:
            raise Silent(str(error)) from error
        if "error" in said:
            raise Refused(said["error"].get("message", "refused"))
        return said["result"]


class Chain:
    def __init__(self, folder: Path, port: int):
        """Uses `port` to `port + 3`. What an earlier run left in `folder` is taken up again."""
        for each in range(port, port + 4):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", each)) == 0:
                    raise SystemExit(f"Port {each} is in use. Is Hush Money already running?")
        self._running: list[subprocess.Popen] = []
        self._mining = threading.Lock()  # two at once build on the same block; one is refused
        folder.mkdir(parents=True, exist_ok=True)
        self._start(folder, "monerod", "--regtest", "--keep-fakechain", "--offline",
                    "--fixed-difficulty", "1", "--data-dir", folder / "chain", "--no-zmq",
                    "--non-interactive", "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", port,
                    "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", port + 1)
        self.node = Rpc(port)
        self._wait(self.node, "get_info")
        self.till = self._wallet(folder, "till", port, port + 2)
        self.pocket = self._wallet(folder, "pocket", port, port + 3)
        self.pocket_address = self.pocket.call("get_address", account_index=0)["address"]
        blocks = self.node.call("get_block_count")["count"]
        if blocks < FIRST_BLOCKS:
            self.mine(FIRST_BLOCKS - blocks + STEP)

    def _start(self, folder: Path, program: str, *arguments) -> None:
        with open(folder / f"{program}.out", "ab") as out:
            self._running.append(subprocess.Popen(
                [BIN / program, *map(str, arguments)], stdin=subprocess.DEVNULL,
                stdout=out, stderr=out, start_new_session=True))

    def _wallet(self, folder: Path, name: str, node: int, port: int) -> Rpc:
        place = folder / name
        place.mkdir(exist_ok=True)
        self._start(folder, "monero-wallet-rpc", "--wallet-dir", place, "--daemon-address",
                    f"127.0.0.1:{node}", "--trusted-daemon", "--rpc-bind-ip", "127.0.0.1",
                    "--rpc-bind-port", port, "--disable-rpc-login",
                    "--allow-mismatched-daemon-version", "--log-file", folder / f"{name}.log",
                    "--log-level", "0")
        rpc = Rpc(port)
        self._wait(rpc, "get_version")
        if (place / f"{name}.keys").exists():
            rpc.call("open_wallet", filename=name, password="")
        else:
            rpc.call("create_wallet", filename=name, password="", language="English")
        return rpc

    def _wait(self, rpc: Rpc, method: str) -> None:
        for _ in range(720):
            if self._running[-1].poll() is not None:
                self.stop()
                raise SystemExit("A Monero program stopped at once; see the logs in data/chain/.")
            try:
                rpc.call(method)
                return
            except (Silent, Refused):
                time.sleep(0.25)
        self.stop()
        raise SystemExit("A Monero program did not answer within three minutes.")

    def mine(self, blocks: int = STEP) -> None:
        """Ten blocks make every payment so far spendable."""
        with self._mining:
            for done in range(0, blocks, STEP):
                self.node.call("generateblocks", wallet_address=self.pocket_address,
                               amount_of_blocks=min(STEP, blocks - done))

    def give(self, address: str, amount: int) -> None:
        """Pay from the pocket wallet, as a visitor would from their own."""
        self.pocket.call("refresh")
        self.pocket.call("transfer", destinations=[{"address": address, "amount": amount}])
        self.mine()

    def pocket_balance(self) -> int:
        self.pocket.call("refresh")
        return self.pocket.call("get_balance", account_index=0)["balance"]

    def stop(self) -> None:
        self._mining.acquire(timeout=30)  # let a block in the making finish; start no other
        for program in reversed(self._running):
            program.terminate()
        for program in reversed(self._running):
            try:
                program.wait(30)
            except subprocess.TimeoutExpired:
                program.kill()
                program.wait()
        self._running.clear()

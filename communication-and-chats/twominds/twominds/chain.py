"""A private Monero chain with worthless coins: one node, two wallets, blocks on demand."""

import atexit
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

from .monero import MoneroError, Rpc

_BIN = Path(os.environ.get("MONERO_DIR", Path(__file__).resolve().parents[3] / ".tools" / "monero"))
_FIRST_BLOCKS = 150
_BLOCKS_PER_CALL = 10  # a busy machine needs seconds for each, and Rpc hangs up after 120


class Chain:
    def __init__(self, folder: Path, port: int):
        """Uses `port` to `port + 3`. What an earlier run left in `folder` is taken up again."""
        for each in range(port, port + 4):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", each)) == 0:
                    raise SystemExit(f"Port {each} is in use. Is twominds already running?")
        self._running: list[subprocess.Popen] = []
        self._mining = threading.Lock()  # two at once build on the same block, and one is refused
        atexit.register(self.stop)
        folder.mkdir(parents=True, exist_ok=True)
        self._start(folder, "monerod", "--regtest", "--keep-fakechain", "--offline", "--fixed-difficulty", "1",
                    "--data-dir", folder / "chain", "--no-zmq", "--non-interactive",
                    "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", port,
                    "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", port + 1)
        self.node = Rpc(port)
        self._wait(self.node, "get_info")
        self.house = self._wallet(folder, "house", port, port + 2)
        self.pocket = self._wallet(folder, "pocket", port, port + 3)
        self._miner = self.pocket.call("get_address", account_index=0)["address"]
        if self.node.call("get_block_count")["count"] < _FIRST_BLOCKS:
            self.mine(_FIRST_BLOCKS)
        self.pocket.call("refresh")

    def _start(self, folder: Path, program: str, *arguments) -> None:
        with open(folder / f"{program}.log", "ab") as log:
            self._running.append(subprocess.Popen(
                [_BIN / program, *map(str, arguments)], stdin=subprocess.DEVNULL,
                stdout=log, stderr=log, start_new_session=True))

    def _wallet(self, folder: Path, name: str, node: int, port: int) -> Rpc:
        place = folder / name
        place.mkdir(exist_ok=True)
        self._start(folder, "monero-wallet-rpc", "--wallet-dir", place, "--daemon-address",
                    f"127.0.0.1:{node}", "--trusted-daemon", "--rpc-bind-port", port,
                    "--rpc-bind-ip", "127.0.0.1", "--disable-rpc-login",
                    "--allow-mismatched-daemon-version", "--log-file",
                    folder / f"{name}.log", "--log-level", "0")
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
                raise SystemExit("A Monero program stopped at once; see the logs in data/chain/.")
            try:
                rpc.call(method)
                return
            except MoneroError:
                time.sleep(0.25)
        raise SystemExit("A Monero program did not answer within three minutes.")

    def mine(self, blocks: int = 10) -> None:
        """Ten blocks make every payment so far spendable."""
        with self._mining:
            for done in range(0, blocks, _BLOCKS_PER_CALL):
                self.node.call("generateblocks", wallet_address=self._miner,
                               amount_of_blocks=min(_BLOCKS_PER_CALL, blocks - done))

    def give(self, address: str, amount: int) -> str:
        """Pay from the pocket wallet, which holds the mined coins."""
        self.pocket.call("refresh")
        sent = self.pocket.call(
            "transfer", destinations=[{"address": address, "amount": amount}], priority=1)
        self.mine()
        return sent["tx_hash"]

    def stop(self) -> None:
        if not self._running:
            return
        self._mining.acquire(timeout=30)  # lets a block in the making finish, and starts no other
        for program in reversed(self._running):
            program.terminate()
        for program in reversed(self._running):
            try:
                program.wait(20)
            except subprocess.TimeoutExpired:
                program.kill()
                program.wait()
        self._running.clear()

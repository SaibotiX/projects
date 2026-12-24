"""The private chain a shop is tested on: one regtest node, the shop's wallet and the crook's wallet."""
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from . import miner, monero
from .rpc import Rpc, TillError

COIN = 10**12
CROOK_COIN = 10 * COIN          # each attack coin sits alone on its own subaddress
COINS_PER_SPLIT = 15
MATURITY = 60
SPENDABLE_AGE = 10


def _binaries() -> Path:
    home = Path(__file__).resolve().parents[3] / ".tools" / "monero"
    path = Path(os.environ.get("SHORTCHANGE_MONERO", home))
    for name in ("monerod", "monero-wallet-rpc"):
        if not (path / name).is_file():
            raise TillError(f"{name} not found in {path}; set SHORTCHANGE_MONERO to the folder "
                            "holding the Monero 0.18 command line tools")
    return path


def _free_ports(count: int) -> list[int]:
    first, last = map(int, os.environ.get("SHORTCHANGE_PORTS", "28300-28399").split("-"))
    found = []
    for port in range(first, last + 1):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
        found.append(port)
        if len(found) == count:
            return found
    raise TillError(f"fewer than {count} free ports in {first}-{last}; set SHORTCHANGE_PORTS")


class Till:
    def __init__(self):
        binaries = _binaries()
        self.dir = Path(tempfile.mkdtemp(prefix="shortchange-"))
        self.processes: list[subprocess.Popen] = []
        try:
            rpc, self.p2p_port, shop, crook = _free_ports(4)
            self.node = self._start(rpc, [
                binaries / "monerod", "--regtest", "--fixed-difficulty", "1", "--no-zmq",
                "--non-interactive", "--no-igd", "--hide-my-port", "--out-peers", "0",
                "--disable-dns-checkpoints", "--check-updates", "disabled",
                "--data-dir", self.dir / "chain", "--log-file", self.dir / "node.log",
                "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", rpc,
                "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", self.p2p_port], "get_info")
            miner.introduce(self)
            self.shop = self._wallet(binaries, "shop", shop, rpc)
            self.crook = self._wallet(binaries, "crook", crook, rpc)
            self.shop_address = self.shop("get_address")["address"]
            self.crook_address = self.crook("get_address")["address"]
            self.crook_view = self._secret("view_key")
            self.crook_spend = self._secret("spend_key")
            self.mine(MATURITY + 30)
            self._split()
        except BaseException:
            self.close()
            raise

    def _start(self, port: int, command: list, probe: str) -> Rpc:
        process = subprocess.Popen([str(c) for c in command], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.processes.append(process)
        rpc = Rpc(port)
        for _ in range(300):
            if process.poll() is not None:
                raise TillError(f"{Path(command[0]).name} stopped with code {process.returncode}")
            try:
                rpc(probe)
                return rpc
            except OSError:
                time.sleep(0.1)
        raise TillError(f"{Path(command[0]).name} did not answer within 30 seconds")

    def _wallet(self, binaries: Path, name: str, port: int, node_port: int) -> Rpc:
        folder = self.dir / name
        folder.mkdir()
        rpc = self._start(port, [
            binaries / "monero-wallet-rpc", "--wallet-dir", folder, "--disable-rpc-login",
            "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", port, "--trusted-daemon",
            "--daemon-address", f"127.0.0.1:{node_port}", "--allow-mismatched-daemon-version",
            "--log-file", self.dir / f"{name}.log"], "get_version")
        rpc("create_wallet", filename=name, password="", language="English")
        return rpc

    def _secret(self, kind: str) -> int:
        return monero.scalar(bytes.fromhex(self.crook("query_key", key_type=kind)["key"]))

    def mine(self, blocks: int) -> None:
        self.node("generateblocks", amount_of_blocks=blocks, wallet_address=self.crook_address)

    def height(self) -> int:
        return self.node("get_block_count")["count"]

    def _split(self) -> None:
        """Turn mined coins into equal ones, so that any two can fund the same forged outputs."""
        self.crook("refresh")
        made = self.crook("create_address", account_index=0, count=2 * COINS_PER_SPLIT)
        for i in range(0, 2 * COINS_PER_SPLIT, COINS_PER_SPLIT):
            self.crook("transfer", subaddr_indices=[0], destinations=[
                {"address": a, "amount": CROOK_COIN}
                for a in made["addresses"][i:i + COINS_PER_SPLIT]])
        self.mine(SPENDABLE_AGE)

    def coins(self, count: int) -> list[dict]:
        """Unspent attack coins the crook can spend now."""
        for attempt in range(2):
            self.crook("refresh")
            found = self.crook("incoming_transfers", transfer_type="available")
            usable = [t for t in found.get("transfers", []) if t["amount"] == CROOK_COIN
                      and t["unlocked"] and t["subaddr_index"]["minor"]]
            if len(usable) >= count:
                return usable[:count]
            if attempt == 0:
                self.mine(MATURITY)
                self._split()
        raise TillError("the crook ran out of coins; close the till and open a new one")

    def close(self) -> None:
        for process in reversed(self.processes):
            process.terminate()
        for process in self.processes:
            try:
                process.wait(20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        self.processes = []
        shutil.rmtree(self.dir, ignore_errors=True)

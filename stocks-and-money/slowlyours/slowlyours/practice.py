"""A private chain with worthless coins, and the flatmates played by the computer."""

import os
import random
import secrets
import subprocess
import time
from pathlib import Path

from .monero import PICO, MoneroError, Rpc

TOOLS = Path(os.environ.get("MONERO_DIR") or Path(__file__).resolve().parents[3] / ".tools" / "monero")
POCKET_MONEY = PICO  # one coin for everybody
WEEK = 7 * 86400


class Chain:
    """One node, the till's wallet, and one wallet whose accounts are the pockets of the people."""

    def __init__(self, folder: Path, port: int):
        self.folder, self.port, self.running = folder, port, []
        self.login = "home:" + secrets.token_hex(16)
        self.node = Rpc(port)
        self.till = Rpc(port + 2, self.login)
        self.pockets = Rpc(port + 3, self.login)

    def start(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        common = ["--non-interactive", "--log-level", "0", "--max-log-files", "1"]
        self._run("node", [
            TOOLS / "monerod", "--regtest", "--keep-fakechain", "--offline", "--fixed-difficulty", "1",
            "--no-zmq", "--data-dir", self.folder / "node", "--rpc-bind-ip", "127.0.0.1",
            "--rpc-bind-port", self.port, "--p2p-bind-ip", "127.0.0.1",
            "--p2p-bind-port", self.port + 1, "--db-sync-mode", "fastest", *common])
        self._wait(self.node, "get_info")
        for name, wallet in (("till", self.till), ("pockets", self.pockets)):
            (self.folder / "wallets").mkdir(exist_ok=True)
            config = self._secret_config(name)
            self._run(name, [
                TOOLS / "monero-wallet-rpc", "--config-file", config,
                "--log-file", self.folder / f"{name}-wallet.log",
                "--wallet-dir", self.folder / "wallets", "--rpc-bind-ip", "127.0.0.1",
                "--rpc-bind-port", wallet.port, "--daemon-address", f"127.0.0.1:{self.port}",
                "--trusted-daemon", "--allow-mismatched-daemon-version", *common])
            self._wait(wallet, "get_version")
            config.unlink()
            try:
                wallet.call("open_wallet", filename=name, password="")
            except MoneroError:
                wallet.call("create_wallet", filename=name, password="", language="English")
            wallet.call("auto_refresh", enable=False)
        self.pockets.call("refresh")
        if self.pockets.call("get_balance", account_index=0)["unlocked_balance"] < 20 * PICO:
            self.mine(80)

    def _secret_config(self, name: str) -> Path:
        """The login goes in by file: a command line can be read by every user of the machine."""
        folder = Path(f"/dev/shm/slowlyours-{os.getpid()}")
        folder.mkdir(mode=0o700, exist_ok=True)
        path = folder / name
        path.write_text(f"rpc-login={self.login}\n")
        return path

    def _run(self, name: str, command: list) -> None:
        log = open(self.folder / f"{name}.log", "wb")
        self.running.append(subprocess.Popen(
            [str(part) for part in command], stdout=log, stderr=log, stdin=subprocess.DEVNULL,
            cwd=self.folder, start_new_session=True))

    def _wait(self, rpc: Rpc, method: str) -> None:
        for _ in range(180):
            if self.running[-1].poll() is not None:
                break
            try:
                rpc.call(method)
                return
            except MoneroError:
                time.sleep(0.5)
        raise SystemExit(f"The practice chain did not start. Its log is in {self.folder}.")

    def stop(self) -> None:
        for wallet in (self.till, self.pockets):
            try:
                wallet.call("close_wallet")
            except MoneroError:
                pass
        for process in reversed(self.running):
            process.terminate()
        for process in self.running:
            try:
                process.wait(40)
            except subprocess.TimeoutExpired:
                process.kill()
        folder = Path(f"/dev/shm/slowlyours-{os.getpid()}")
        if folder.exists():
            folder.rmdir()

    def mine(self, blocks: int) -> None:
        bank = self.pockets.call("get_address", account_index=0)["address"]
        while blocks > 0:
            self.node.call("generateblocks", amount_of_blocks=min(10, blocks), wallet_address=bank)
            blocks -= 10
        self.pockets.call("refresh")

    def open_pocket(self) -> int:
        return self.pockets.call("create_account")["account_index"]

    def address(self, pocket: int) -> str:
        return self.pockets.call("get_address", account_index=pocket)["address"]

    def fill(self, pockets: list[int]) -> None:
        """Four coins of a quarter each, so that one payment does not lock all of the pocket."""
        targets = [{"amount": POCKET_MONEY // 4, "address": self.address(p)}
                   for p in pockets for _ in range(4)]
        for start in range(0, len(targets), 12):
            self.pockets.call("transfer", destinations=targets[start:start + 12], account_index=0)
        self.mine(10)

    def money(self, pocket: int) -> int:
        return self.pockets.call("get_balance", account_index=pocket)["balance"]

    def pay(self, pocket: int, address: str, amount: int) -> None:
        self.pockets.call("refresh")
        self.pockets.call("transfer", account_index=pocket,
                          destinations=[{"amount": amount, "address": address}])


def uses_in(weeks: int, thing: dict, person: dict) -> int:
    """How often a computer flatmate used a thing: the washing machine often, the rest seldom."""
    weekly = {"washer": 2.5, "coffee": 5, "sofa": 3}.get(thing["motif"], 0.5)
    rng = random.Random(f"{thing['id']}/{person['id']}/{thing['uses']}")
    return sum(rng.random() < weekly / 7 for _ in range(7 * weeks))

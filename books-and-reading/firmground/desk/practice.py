"""A private chain with worthless coins: a node, the wallet of the map desk and a visitor's purse."""

import os
import secrets
import subprocess
import threading
import time
from pathlib import Path

from .monero import PICO, MoneroError, Rpc

TOOLS = Path(os.environ.get("MONERO_DIR") or Path(__file__).resolve().parents[3] / ".tools" / "monero").resolve()


class Chain:
    def __init__(self, folder: Path, port: int):
        self.folder, self.port, self.running = folder, port, []
        self.login = "desk:" + secrets.token_hex(16)
        self.node = Rpc(port)
        self.till = Rpc(port + 2, self.login)
        self.purse = Rpc(port + 3, self.login)
        self.stopped = threading.Event()
        self.paying = threading.Lock()

    def start(self) -> None:
        (self.folder / "wallets").mkdir(parents=True, exist_ok=True)
        common = ["--non-interactive", "--log-level", "0", "--max-log-files", "1"]
        self._run("node", [
            TOOLS / "monerod", "--regtest", "--keep-fakechain", "--offline", "--fixed-difficulty", "1",
            "--no-zmq", "--data-dir", self.folder / "node", "--rpc-bind-ip", "127.0.0.1",
            "--rpc-bind-port", self.port, "--p2p-bind-ip", "127.0.0.1",
            "--p2p-bind-port", self.port + 1, "--db-sync-mode", "fastest", *common])
        self._wait(self.node, "get_info")
        for name, wallet in (("till", self.till), ("purse", self.purse)):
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
            wallet.call("refresh")
        if self.purse.call("get_balance", account_index=0)["unlocked_balance"] < PICO:
            self.mine(80)
        threading.Thread(target=self._live, daemon=True).start()

    def _live(self) -> None:
        """Real blocks come every two minutes; here one follows a few seconds after a payment."""
        while not self.stopped.wait(2):
            try:
                self.till.call("refresh")
                if self.node.call("get_info")["tx_pool_size"]:
                    self.stopped.wait(4)
                    self.mine(1)
                    self.till.call("refresh")
            except MoneroError as error:
                if not self.stopped.is_set():
                    print(f"The practice chain does not answer: {error}", flush=True)

    def pay(self, address: str, amount: int) -> None:
        with self.paying:
            self.purse.call("refresh")
            self.purse.call("transfer", account_index=0, destinations=[{"amount": amount, "address": address}])

    def mine(self, blocks: int) -> None:
        purse = self.purse.call("get_address", account_index=0)["address"]
        while blocks > 0:
            self.node.call("generateblocks", amount_of_blocks=min(10, blocks), wallet_address=purse)
            blocks -= 10
        self.purse.call("refresh")

    def _secret_config(self, name: str) -> Path:
        """The login goes in by file: a command line can be read by every user of the machine."""
        folder = Path(f"/dev/shm/firmground-{os.getpid()}")
        folder.mkdir(mode=0o700, exist_ok=True)
        path = folder / name
        path.write_text(f"rpc-login={self.login}\n")
        return path

    def _run(self, name: str, command: list) -> None:
        with open(self.folder / f"{name}.log", "wb") as log:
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
        self.stopped.set()
        for wallet in (self.till, self.purse):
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
        folder = Path(f"/dev/shm/firmground-{os.getpid()}")
        if folder.exists():
            for left in folder.iterdir():
                left.unlink()
            folder.rmdir()

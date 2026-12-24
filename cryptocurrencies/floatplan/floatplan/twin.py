"""The agent's wallet for real: Monero's own wallet with the same coins, on a private chain."""
import ctypes
import os
import shutil
import signal
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from .purse import GUARD, Sent, is_needless
from .rpc import Rpc, RpcError
from .units import COIN, LOW_FEE, PlanError

PROGRAMS = ("monerod", "monero-wallet-rpc", "monero-wallet-cli")
REFUSALS = (-16, -17, -37)      # not possible, not enough money, not enough unlocked money
MATURITY = 60
MINED_COIN = 34 * COIN          # a little less than one block pays the miner
MAX_MINED_INPUTS = 90           # that fit into one funding transaction
MAX_FUNDING_BLOCKS = 4000
_libc = ctypes.CDLL(None)


def _die_with_parent() -> None:
    _libc.prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG


def _programs() -> Path:
    home = Path(__file__).resolve().parents[3] / ".tools" / "monero"
    folder = Path(os.environ.get("FLOATPLAN_MONERO", home))
    for name in PROGRAMS:
        if not (folder / name).is_file():
            raise PlanError(f"{name} not found in {folder}; set FLOATPLAN_MONERO")
    return folder


def _free_ports(count: int) -> list[int]:
    first, last = map(int, os.environ.get("FLOATPLAN_PORTS", "28310-28399").split("-"))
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
    raise PlanError(f"fewer than {count} free ports in {first}-{last}; set FLOATPLAN_PORTS")


class Twin:
    def __init__(self, coins: list, income: list[int], guard: bool, check=lambda: None):
        """coins as in purse.Purse. income: every amount that receive will be asked for. check is
        called often and may raise to give up."""
        self.check = check
        self.programs = _programs()
        self.dir = Path(tempfile.mkdtemp(prefix="floatplan-"))
        self.processes: list[subprocess.Popen] = []
        try:
            node, p2p, twin, miner = _free_ports(4)
            self.node_port = node
            self.node = self._start(node, "get_info", [
                "monerod", "--regtest", "--offline", "--fixed-difficulty", "1", "--no-zmq",
                "--non-interactive", "--data-dir", self.dir / "chain",
                "--log-file", self.dir / "node.log", "--rpc-bind-ip", "127.0.0.1",
                "--rpc-bind-port", node, "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", p2p])
            self.miner = self._wallet("miner", miner)
            self.miner("create_wallet", filename="miner", password="", language="English")
            self.miner_address = self.miner("get_address")["address"]
            self._mine(1)
            self.scale = self._rate() / LOW_FEE
            self._fill_miner([c.amount for c in coins] + income)
            self.scale = self._rate() / LOW_FEE
            self._make_wallet(guard)
            self.wallet = self._wallet("twin", twin)
            self.wallet("open_wallet", filename="twin", password="")
            self.address = self.wallet("get_address")["address"]
            self._hand_over(coins)
            self._look()
        except BaseException:
            self.close()
            raise

    # Setting up

    def _start(self, port: int, probe: str, command: list) -> Rpc:
        process = subprocess.Popen([str(self.programs / command[0]), *map(str, command[1:])],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, preexec_fn=_die_with_parent)
        self.processes.append(process)
        rpc = Rpc(f"http://127.0.0.1:{port}")
        for _ in range(600):
            if process.poll() is not None:
                raise PlanError(f"{command[0]} stopped with code {process.returncode}")
            try:
                rpc(probe)
                return rpc
            except OSError:
                time.sleep(0.1)
        raise PlanError(f"{command[0]} did not answer within a minute")

    def _wallet(self, name: str, port: int) -> Rpc:
        rpc = self._start(port, "get_version", [
            "monero-wallet-rpc", "--wallet-dir", self.dir, "--disable-rpc-login",
            "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", port, "--trusted-daemon",
            "--daemon-address", f"127.0.0.1:{self.node_port}",
            "--allow-mismatched-daemon-version", "--log-file", self.dir / f"{name}.log"])
        return rpc

    def _make_wallet(self, guard: bool) -> None:
        """Only the command line wallet can change these settings, which are kept in the file."""
        def cli(*words):
            done = subprocess.run([self.programs / "monero-wallet-cli", "--password", "",
                                   "--offline", "--log-file", self.dir / "cli.log", *words],
                                  input="\n\n\n", capture_output=True, text=True, timeout=60)
            if done.returncode:
                raise PlanError(f"monero-wallet-cli failed: {done.stdout[-300:]}")
            return done.stdout
        file = self.dir / "twin"
        cli("--generate-new-wallet", file, "--mnemonic-language", "English", "--command", "address")
        count, value = (GUARD, 0) if guard else (5, 2 * COIN * self.scale)
        # A wallet made offline guesses a mainnet height and would skip this chain's blocks.
        cli("--wallet-file", file, "set", "refresh-from-block-height", "0")
        cli("--wallet-file", file, "set", "min-outputs-count", str(count))
        cli("--wallet-file", file, "set", "min-outputs-value", f"{value / COIN:.6f}")
        if f"min-outputs-count = {count}\n" not in cli("--wallet-file", file, "set"):
            raise PlanError("monero-wallet-cli did not keep the setting min-outputs-count")

    def _rate(self) -> int:
        return self.node("get_fee_estimate")["fees"][0]

    def _mine(self, blocks: int) -> None:
        while blocks > 0:
            self.check()
            self.node("generateblocks", amount_of_blocks=min(blocks, 100),
                      wallet_address=self.miner_address)
            blocks -= 100

    def _fill_miner(self, amounts: list[int]) -> None:
        inputs = [int(a * self.scale) // MINED_COIN + 1 for a in amounts]
        blocks = MATURITY + 20 + sum(n + 2 for n in inputs)
        if max(inputs, default=0) > MAX_MINED_INPUTS or blocks > MAX_FUNDING_BLOCKS:
            most = int(MAX_MINED_INPUTS * MINED_COIN / self.scale / COIN)
            raise PlanError(f"too much money for the twin: it can make single coins of up to {most} "
                            "XMR and a limited sum. Rehearse a smaller case; plan has no such limit")
        self._mine(blocks)

    def _hand_over(self, coins: list) -> None:
        """Send the coins so that each has its age at the start. Gaps over 10 blocks count as 10,
        which the wallet cannot tell apart."""
        addresses = [self.address]
        highest = max(c.address for c in coins)
        while len(addresses) <= highest:
            made = self.wallet("create_address", account_index=0,
                               count=min(60, highest + 1 - len(addresses)))
            addresses += made["addresses"]
        by_tx: dict = {}
        for coin in coins:
            by_tx.setdefault(coin.tx, []).append(coin)
        groups = sorted(by_tx.values(), key=lambda g: -g[0].confirmations)
        for group, following in zip(groups, groups[1:] + [None]):
            self.miner("refresh")
            for i in range(0, len(group), 15):
                self.miner("transfer", priority=1, destinations=[
                    {"address": addresses[c.address], "amount": int(c.amount * self.scale)}
                    for c in group[i:i + 15]])
            age = group[0].confirmations
            self._mine(min(10, age - (following[0].confirmations if following else 0)))

    # What a day needs from a wallet; purse.Purse offers the same.

    def _look(self) -> None:
        self.wallet("refresh")
        self._read()

    def _read(self) -> None:
        self.coins = self.wallet("incoming_transfers", transfer_type="available",
                                 account_index=0).get("transfers", [])

    def _free(self) -> list[dict]:
        return [c for c in self.coins if c["unlocked"]]

    def block(self) -> None:
        self._mine(1)
        self._look()

    def receive(self, amount: int) -> None:
        self.miner("refresh")
        self.miner("transfer", priority=1, destinations=[
            {"address": self.address, "amount": int(amount * self.scale)}])

    def spendable(self) -> list[int]:
        return [int(c["amount"] / self.scale) for c in self._free()]

    def total(self) -> int:
        return int(self.wallet("get_balance", account_index=0)["balance"] / self.scale)

    def pay(self, amounts: list[int], from_largest: bool = False, to_self: bool = False):
        free = self._free()
        largest = max(free, key=lambda c: c["amount"], default=None)
        others = [c["key_image"] for c in free if c is not largest] if from_largest else []
        goal = self.address if to_self else self.miner_address
        scaled = [int(a * self.scale) for a in amounts]
        for image in others:
            self.wallet("freeze", key_image=image)
        try:
            done = self.wallet("transfer", account_index=0, priority=1, destinations=[
                {"address": goal, "amount": a} for a in scaled])
        except RpcError as error:
            if error.code in REFUSALS:
                return None
            raise
        finally:
            for image in others:
                self.wallet("thaw", key_image=image)
        images = set(done["spent_key_images"]["key_images"])
        inputs = [c["amount"] for c in self.coins if c["key_image"] in images]
        self._read()
        return Sent(int(done["fee"] / self.scale), len(inputs),
                    is_needless(inputs, sum(scaled) + done["fee"]))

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

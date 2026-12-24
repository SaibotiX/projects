"""A private Monero chain with worthless coins: one node, and the wallet of the house.

The house deals the coins and pays out the pot with Monero's own wallet program. The cheques are written in
the browsers; the house only hands them to the node, which decides whether a coin was spent before.
"""

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

BIN = Path(os.environ.get("MONERO_DIR") or Path(__file__).resolve().parents[3] / ".tools" / "monero")
COIN = 10**10      # one coin of the game: 0.01 XMR
MINED_LOCK = 60    # blocks until a mined coin can be spent; for a paid one it is SPENDABLE
SPENDABLE = 10
STEP = 10          # blocks asked for in one call; a busy machine needs seconds for each
PER_PAYMENT = 8    # a payment has at most sixteen outputs, one of them change: 16 coins take two


class ChainError(Exception):
    pass


class Chain:
    def __init__(self, folder: Path, port: int):
        """Uses `port` to `port + 2`. What an earlier run left in `folder` is taken up again."""
        for each in range(port, port + 3):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", each)) == 0:
                    raise SystemExit(f"Port {each} is in use. Is the game already running?")
        self._port = port
        self._running: list[subprocess.Popen] = []
        self._lock = threading.RLock()
        folder.mkdir(parents=True, exist_ok=True)
        self.folder = folder
        try:
            self._start("monerod", "--regtest", "--keep-fakechain", "--offline", "--fixed-difficulty", "1",
                        "--data-dir", folder / "chain", "--no-zmq", "--non-interactive",
                        "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", port,
                        "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", port + 1)
            self._wait(port, "get_info")
            self._start("monero-wallet-rpc", "--wallet-dir", folder, "--daemon-address", f"127.0.0.1:{port}",
                        "--trusted-daemon", "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", port + 2,
                        "--disable-rpc-login", "--allow-mismatched-daemon-version",
                        "--log-file", folder / "wallet.log", "--log-level", "0")
            self._wait(port + 2, "get_version")
            known = (folder / "house.keys").exists()
            self._wallet("open_wallet" if known else "create_wallet", filename="house", password="",
                         **({} if known else {"language": "English"}))
            self._address = self._wallet("get_address", account_index=0)["address"]
            height = self._node("get_block_count")["count"]
            self.mine(max(STEP, MINED_LOCK + 40 - height))
        except BaseException:
            self.stop()
            raise

    def _start(self, program: str, *arguments) -> None:
        with open(self.folder / f"{program}.out", "ab") as out:
            self._running.append(subprocess.Popen(
                [BIN / program, *map(str, arguments)], stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                start_new_session=True))

    def _wait(self, port: int, method: str) -> None:
        for _ in range(720):
            if self._running[-1].poll() is not None:
                raise SystemExit(f"A Monero program stopped at once; see the .out files in {self.folder}.")
            try:
                self._rpc(port, method)
                return
            except (OSError, ChainError):
                time.sleep(0.25)
        raise SystemExit("A Monero program did not answer within three minutes.")

    def _post(self, port: int, path: str, body: dict) -> dict:
        ask = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(ask, timeout=180) as answer:
            return json.load(answer)

    def _rpc(self, port: int, method: str, **params) -> dict:
        said = self._post(port, "/json_rpc", {"jsonrpc": "2.0", "id": "0", "method": method, "params": params})
        if "error" in said:
            raise ChainError(f"{method}: {said['error'].get('message', 'refused')}")
        return said["result"]

    def _node(self, method: str, **params) -> dict:
        return self._rpc(self._port, method, **params)

    def _wallet(self, method: str, **params) -> dict:
        return self._rpc(self._port + 2, method, **params)

    def mine(self, blocks: int = STEP) -> None:
        """Ten blocks make every payment so far spendable."""
        with self._lock:  # two at once build on the same block; one is refused
            for done in range(0, blocks, STEP):
                self._node("generateblocks", wallet_address=self._address, amount_of_blocks=min(STEP, blocks - done))
            self._wallet("refresh")

    def _settle(self, payments: list[str]) -> None:
        """Mines until these payments can be spent. A payment may miss the first block that follows it."""
        for _ in range(12):
            self.mine()
            found = self._post(self._port, "/get_transactions", {"txs_hashes": payments}).get("txs", [])
            top = self._node("get_block_count")["count"]
            if len(found) == len(payments) and all(
                    not tx["in_pool"] and top - tx["block_height"] >= SPENDABLE for tx in found):
                return
        raise ChainError("a payment of the house did not get into a block")

    def deal(self, addresses: list[str]) -> dict:
        """Four coins, each with the postage for its cheque, to each of four players.

        Returns the two payments and which of their outputs are the sixteen coins, with the place of each in
        the chain. Monero's wallet shuffles the outputs, so their order says nothing about whose is whose.
        """
        with self._lock:
            fee = self._node("get_fee_estimate")["fee"] * 1600 * 2   # a cheque weighs about 1540 bytes
            fee += -fee % 10**6
            wanted = [{"address": a, "amount": COIN + fee} for a in addresses for _ in range(4)]
            paid = [self._wallet("transfer", destinations=wanted[i:i + PER_PAYMENT], get_tx_hex=True)
                    for i in range(0, len(wanted), PER_PAYMENT)]
            self._settle([p["tx_hash"] for p in paid])
            own = {t["global_index"] for t in
                   self._wallet("incoming_transfers", transfer_type="all").get("transfers", [])}
            found = self._post(self._port, "/get_transactions", {"txs_hashes": [p["tx_hash"] for p in paid]})["txs"]
            place = {tx["tx_hash"]: tx["output_indices"] for tx in found}
            coins = [{"payment": n, "output": i, "index": index} for n, p in enumerate(paid)
                     for i, index in enumerate(place[p["tx_hash"]]) if index not in own]
            if len(coins) != len(wanted):
                raise ChainError("the coins of the table could not be told from the change of the house")
            return {"payments": [p["tx_blob"] for p in paid], "coins": coins, "fee": str(fee), "amount": str(COIN)}

    def pay(self, shares: list[tuple[str, int]]) -> str:
        """Coins of the pot to those who get a part of it, in one payment."""
        with self._lock:
            sent = self._wallet("transfer", destinations=[{"address": a, "amount": n * COIN} for a, n in shares if n])
            self._settle([sent["tx_hash"]])
            return sent["tx_hash"]

    def submit(self, blob: str) -> str:
        """Hands a cheque to the network: 'paid', or 'bounced' when its coin was spent before or it is no good."""
        with self._lock:
            said = self._post(self._port, "/send_raw_transaction", {"tx_as_hex": blob, "do_not_relay": False})
        if said.get("status") == "OK":
            return "paid"
        if not said.get("double_spend"):  # the browsers check every cheque, so this should not happen
            print("The node refused a cheque for another reason than a spent coin:",
                  said.get("reason") or said, file=sys.stderr)
        return "bounced"

    def stop(self) -> None:
        self._lock.acquire(timeout=30)  # let a block in the making finish; start no other
        for program in reversed(self._running):
            program.terminate()
        for program in reversed(self._running):
            try:
                program.wait(30)
            except subprocess.TimeoutExpired:
                program.kill()
                program.wait()
        self._running.clear()

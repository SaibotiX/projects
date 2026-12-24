"""The coins: a Monero node and wallet program run beside Hollowbook, and what is asked of them."""

import hashlib
import http.client
import json
import re
import secrets
import signal
import subprocess
import threading
import time
from decimal import ROUND_DOWN, Decimal, InvalidOperation
from pathlib import Path

PICO = 10**12


class CoinTrouble(Exception):
    """Something about the coins went wrong; the message is for the person at the screen."""


def to_pico(text: object) -> int:
    try:
        amount = Decimal(str(text).strip().replace(",", "."))
        pico = int((amount * PICO).to_integral_value(ROUND_DOWN))
    except (InvalidOperation, ValueError, OverflowError):
        raise CoinTrouble("Write the amount as a number, for example 0.25.") from None
    if not PICO // 1000 <= pico <= 10**6 * PICO:
        raise CoinTrouble("The smallest treasure is 0.001 XMR.")
    return pico


def to_xmr(pico: int) -> str:
    return format((Decimal(pico) / PICO).quantize(Decimal("0.0001"), ROUND_DOWN).normalize(), "f")


def _md5(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


def _ask(port: int, method: str, params: dict | None, login: str = "", timeout: int = 300):
    """One JSON-RPC call. The wallet ties its login challenge to the connection, so both requests
    of a login go over the same one."""
    body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": method, "params": params or {}})
    headers = {"Content-Type": "application/json"}
    line = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        line.request("POST", "/json_rpc", body, headers)
        answer = line.getresponse()
        content = answer.read()
        if answer.status == 401:
            asked = dict(re.findall(r'(\w+)="([^"]*)"', answer.getheader("WWW-Authenticate", "")))
            user, _, password = login.partition(":")
            once = secrets.token_hex(8)
            proof = _md5(f"{_md5(f'{user}:{asked['realm']}:{password}')}:{asked['nonce']}:"
                         f"00000001:{once}:auth:{_md5('POST:/json_rpc')}")
            headers["Authorization"] = (
                f'Digest username="{user}", realm="{asked["realm"]}", nonce="{asked["nonce"]}", '
                f'uri="/json_rpc", algorithm=MD5, qop=auth, nc=00000001, cnonce="{once}", '
                f'response="{proof}"')
            line.request("POST", "/json_rpc", body, headers)
            content = line.getresponse().read()
        reply = json.loads(content)
    finally:
        line.close()
    if "error" in reply:
        raise RuntimeError(reply["error"].get("message", "unknown error"))
    return reply["result"]


class _Wallets:
    """One wallet program. It holds one wallet open at a time."""

    def __init__(self, port: int, login: str) -> None:
        self.port, self._login = port, login
        self.lock, self._open = threading.RLock(), None

    def ask(self, method: str, **params):
        return _ask(self.port, method, params, self._login)

    def use(self, name: str) -> None:
        if self._open != name:
            self._open = None
            self.ask("open_wallet", filename=name, password="")
            self._open = name
        self.ask("refresh")

    def create(self, name: str, method: str = "create_wallet", **params) -> dict:
        self._open = None
        made = self.ask(method, filename=name, password="", **params)
        self._open = name
        return made


class Chain:
    """The purse has a wallet program of its own, so that it stays open while books come and go.
    Every public method is safe to call from any thread."""

    def __init__(self, data: Path, tools: Path, port: int, node: str = "", network: str = "") -> None:
        self.practice = not node
        self._node_port, self._programs, self._addresses = port, [], {}
        self._folder, logs = data / "wallets", data / "logs"
        for folder in (logs, self._folder):
            folder.mkdir(parents=True, exist_ok=True)
        login = f"hollowbook:{secrets.token_hex(16)}"
        self._till, self._books = _Wallets(port + 2, login), _Wallets(port + 3, login)
        try:
            if self.practice:
                self._start([tools / "monerod", "--regtest", "--offline", "--fixed-difficulty", "1",
                             "--data-dir", data / "chain", "--no-zmq", "--non-interactive",
                             "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", port,
                             "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", port + 1,
                             "--rpc-ssl", "disabled",
                             # Without this a practice chain starts empty every time.
                             "--keep-fakechain",
                             "--log-file", logs / "node.log"])
                self._wait(lambda: self._daemon("get_block_count"), "the practice chain")
            for wallets in (self._till, self._books):
                self._start([tools / "monero-wallet-rpc", "--wallet-dir", self._folder,
                             "--daemon-address", node or f"127.0.0.1:{port}",
                             "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", wallets.port,
                             "--rpc-login", login, "--log-file", logs / f"wallet-{wallets.port}.log",
                             "--non-interactive", "--rpc-ssl", "disabled",
                             "--shared-ringdb-dir", data / "rings",
                             # The last one saves a TLS certificate, and with it seconds, each time
                             # a wallet is opened.
                             *(["--trusted-daemon", "--allow-mismatched-daemon-version",
                                "--daemon-ssl", "disabled"]
                               if self.practice else []),
                             *(["--stagenet"] if network == "stagenet" else [])])
                self._wait(lambda: wallets.ask("get_version"), "the wallet program")
            if not (self._folder / "purse.keys").exists():
                self._till.create("purse", language="English")
            if self.practice and self._daemon("get_block_count")["count"] < 90:
                self.mine(90)  # Mined coins rest for 60 blocks, and payments hide among 16.
        except BaseException:
            self.stop()
            raise

    def _start(self, command: list) -> None:
        self._programs.append(subprocess.Popen(
            [str(part) for part in command], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True))

    def _wait(self, ready, what: str) -> None:
        for _ in range(480):
            if self._programs[-1].poll() is not None:
                raise CoinTrouble(f"Could not start {what}. Is Hollowbook already running?")
            try:
                return ready()
            except (OSError, http.client.HTTPException, ValueError):
                time.sleep(0.25)
        raise CoinTrouble(f"Waited two minutes for {what}, and it did not answer.")

    def stop(self) -> None:
        for program in reversed(self._programs):
            if program.poll() is None:
                program.send_signal(signal.SIGINT)
                try:
                    program.wait(30)
                except subprocess.TimeoutExpired:
                    program.kill()
                    program.wait()
        self._programs = []

    def _daemon(self, method: str, **params):
        return _ask(self._node_port, method, params)

    def _at(self, name: str) -> _Wallets:
        return self._till if name == "purse" else self._books

    def height(self) -> int:
        if self.practice:
            return self._daemon("get_block_count")["count"]
        with self._till.lock:
            self._till.use("purse")
            return self._till.ask("get_height")["height"]

    def mine(self, blocks: int = 10) -> None:
        """Practice only: coins settle at once instead of after twenty minutes."""
        if self.practice:
            # In small steps, because a busy machine can take minutes for a hundred.
            for _ in range(0, blocks, 10):
                self._daemon("generateblocks", amount_of_blocks=min(10, blocks),
                             wallet_address=self.address("purse"))

    def address(self, name: str) -> str:
        if name not in self._addresses:
            wallets = self._at(name)
            with wallets.lock:
                wallets.use(name)
                self._addresses[name] = wallets.ask("get_address", account_index=0)["address"]
        return self._addresses[name]

    def balance(self, name: str) -> tuple[int, int]:
        """All coins, and those that can be spent now."""
        wallets = self._at(name)
        with wallets.lock:
            wallets.use(name)
            found = wallets.ask("get_balance", account_index=0)
            return found["balance"], found["unlocked_balance"]

    def taken_at(self, name: str) -> int | None:
        """When coins last left this wallet, whichever program sent them, or None."""
        wallets = self._at(name)
        with wallets.lock:
            wallets.use(name)
            sent = wallets.ask("get_transfers", out=True, pending=True)
            return max((t["timestamp"] for kind in ("out", "pending") for t in sent.get(kind, [])),
                       default=None)

    def make(self, name: str) -> None:
        """Makes a new wallet, unless there is one of this name."""
        wallets = self._at(name)
        with wallets.lock:
            if not (self._folder / f"{name}.keys").exists():
                wallets.create(name, language="English")

    def restore(self, name: str, phrase: str, answer: str, height: int) -> str:
        """Makes the wallet that these words open, and gives its address."""
        wallets = self._at(name)
        with wallets.lock:
            made = wallets.create(name, "restore_deterministic_wallet", seed=phrase,
                                  seed_offset=answer, restore_height=height, autosave_current=True)
            self._addresses[name] = made["address"]
            return made["address"]

    def send(self, name: str, address: str, pico: int) -> None:
        self._pay(name, "transfer", destinations=[{"address": address, "amount": pico}])

    def empty(self, name: str, address: str) -> int:
        """Sends everything; returns what arrives after the network's fee."""
        return sum(self._pay(name, "sweep_all", address=address)["amount_list"])

    def _pay(self, name: str, method: str, **params) -> dict:
        wallets = self._at(name)
        with wallets.lock:
            wallets.use(name)
            try:
                sent = wallets.ask(method, account_index=0, **params)
            except RuntimeError as error:
                text = str(error).lower()
                if "address" in text:
                    raise CoinTrouble("That is not a Monero address. Copy it again from your "
                                      "wallet; it is about 95 letters long.") from None
                if "unlocked" in text or "not enough" in text or "no outputs" in text:
                    raise CoinTrouble("There are not enough settled coins for this. New coins need "
                                      "about 20 minutes to settle.") from None
                raise CoinTrouble(f"The wallet refused: {error}.") from None
        self.mine()
        return sent

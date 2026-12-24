"""monerod, a private monero-wallet-rpc, and the little of Monero's formats that onlyme reads."""

import atexit
import hashlib
import http.client
import json
import re
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from . import curve

UNLOCK_BLOCKS = 10  # consensus: an output cannot be spent earlier
_PREFIX = {"mainnet": 18, "fakechain": 18, "testnet": 53, "stagenet": 24}
_FLAG = {"testnet": ["--testnet"], "stagenet": ["--stagenet"]}
_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class MoneroError(Exception):
    pass


def to_xmr(pico: int) -> str:
    return format((Decimal(pico) / 10**12).normalize(), "f")


def address(network: str, spend_public: bytes, view_public: bytes) -> str:
    data = bytes([_PREFIX[network]]) + spend_public + view_public
    data += curve.keccak(data)[:4]
    text = ""
    for start in range(0, len(data), 8):
        block = data[start : start + 8]
        number, digits = int.from_bytes(block, "big"), ""
        for _ in range(11 if len(block) == 8 else 7):
            number, digit = divmod(number, 58)
            digits = _BASE58[digit] + digits
        text += digits
    return text


def _post(url: str, body: dict) -> dict:
    request = urllib.request.Request(
        url, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    try:
        with _DIRECT.open(request, timeout=300) as response:
            return json.load(response)
    except (OSError, ValueError) as error:
        raise MoneroError(f"no answer from {url}: {error}") from error


def _rpc(url: str, method: str, params: dict) -> dict:
    body = {"jsonrpc": "2.0", "id": "0", "method": method, "params": params}
    return _result(method, _post(url + "/json_rpc", body))


def _result(method: str, answer: dict) -> dict:
    if "error" in answer:
        raise MoneroError(f"{method}: {answer['error'].get('message', answer['error'])}")
    return answer["result"]


@dataclass(frozen=True)
class OnChain:
    images: list[str]
    outputs: list[str]
    confirmations: int  # 0 while it waits in the pool
    height: int | None
    time: int | None


class Nodes:
    """One or more monerod. A node can hide a spend but not invent one, so the worst news wins."""

    def __init__(self, urls: list[str]):
        self.urls = [url.rstrip("/") for url in urls]

    def network(self) -> str:
        return _rpc(self.urls[0], "get_info", {})["nettype"]

    def height(self) -> int:
        return _rpc(self.urls[0], "get_block_count", {})["count"]

    def fee_per_byte(self) -> int:
        return _rpc(self.urls[0], "get_fee_estimate", {})["fee"]

    def spent(self, images: list[str]) -> list[int]:
        """For each key image: 0 unspent, 2 spent in the pool, 1 spent in a block."""
        reports = []
        for url in self.urls:
            answer = _post(url + "/is_key_image_spent", {"key_images": images})
            if len(answer.get("spent_status", [])) != len(images):
                raise MoneroError(f"{url} did not say which key images are spent")
            reports.append(answer["spent_status"])
        rank = {0: 0, 2: 1, 1: 2}
        return [max(column, key=rank.__getitem__) for column in zip(*reports)]

    def transactions(self, txids: list[str]) -> dict[str, OnChain]:
        """Those of the transactions that a node knows, as the node with most confirmations does."""
        found: dict[str, OnChain] = {}
        for url in self.urls:
            for start in range(0, len(txids), 50):
                wanted = {"txs_hashes": txids[start : start + 50], "decode_as_json": True}
                for tx in _post(url + "/get_transactions", wanted).get("txs", []):
                    seen = self._read(tx)
                    known = found.get(tx["tx_hash"])
                    if known is None or seen.confirmations > known.confirmations:
                        found[tx["tx_hash"]] = seen
        return found

    @staticmethod
    def _read(tx: dict) -> OnChain:
        body = json.loads(tx["as_json"])
        targets = [output["target"] for output in body["vout"]]
        pooled = tx["in_pool"]
        return OnChain(
            images=[i["key"]["k_image"] for i in body["vin"] if "key" in i],
            outputs=[t["tagged_key"]["key"] if "tagged_key" in t else t["key"] for t in targets],
            confirmations=0 if pooled else max(1, tx.get("confirmations", 1)),
            height=None if pooled else tx["block_height"],
            time=None if pooled else tx["block_timestamp"],
        )

    def send(self, blob: str) -> str:
        """"sent", "double spend", or why no node took it."""
        reasons = []
        for url in self.urls:
            answer = _post(url + "/send_raw_transaction", {"tx_as_hex": blob})
            if answer.get("double_spend"):
                return "double spend"
            if answer.get("status") != "OK":
                reasons.append(answer.get("reason") or answer.get("status") or "refused")
        return "sent" if len(reasons) < len(self.urls) else f"not sent: {reasons[0]}"

    def when_spent(self, image: str, start: int, seconds: float) -> int | None:
        """Time of the block that spent the image, if found from height start within the seconds."""
        deadline = time.monotonic() + seconds
        for height in range(max(start, 1), self.height()):
            if time.monotonic() > deadline:
                return None
            block = _rpc(self.urls[0], "get_block", {"height": height})
            hashes = block.get("tx_hashes", [])
            if any(image in tx.images for tx in self.transactions(hashes).values()):
                return block["block_header"]["timestamp"]
        return None


@dataclass(frozen=True)
class Built:
    """A signed transaction that has not been sent."""

    txid: str
    blob: str
    fee: int
    amounts: list[int]
    images: list[str]
    outputs: list[str]
    shared: bytes  # 8aR, the secret shared by sender and receiver


class Wallets:
    """Signs with a private monero-wallet-rpc. Each key gets a throwaway wallet, then it is gone."""

    def __init__(self, program: str, node: str, network: str):
        self._program, self._node, self._network = program, node, network
        self._process: subprocess.Popen | None = None

    def _start(self) -> None:
        if self._process and self._process.poll() is None:
            return
        found = shutil.which(self._program)
        if not found:
            raise MoneroError(f"{self._program} not found: set ONLYME_WALLET_RPC to its path")
        self._folder = Path(tempfile.mkdtemp(prefix="onlyme-"))
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        self._port, self._password = port, secrets.token_hex(16)
        config = self._folder / "config"
        config.touch(0o600)
        config.write_text(f"rpc-login=onlyme:{self._password}\n")
        self._process = subprocess.Popen(
            [
                found, "--config-file", str(config), "--wallet-dir", str(self._folder),
                "--daemon-address", self._node, "--rpc-bind-ip", "127.0.0.1",
                "--rpc-bind-port", str(port), "--log-file", str(self._folder / "log"),
                "--allow-mismatched-daemon-version", *_FLAG.get(self._network, []),
            ],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        atexit.register(self.stop)
        for _ in range(120):
            try:
                self._call("get_version")
                return
            except MoneroError:
                if self._process.poll() is not None:
                    break
                time.sleep(0.5)
        self.stop()
        raise MoneroError("monero-wallet-rpc did not start")

    def stop(self) -> None:
        if self._process:
            self._process.terminate()
            self._process.wait()
            self._process = None
            shutil.rmtree(self._folder, ignore_errors=True)

    def _call(self, method: str, **params) -> dict:
        """Digest login by hand: the wallet binds its nonce to one connection, urllib opens two."""
        body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": method, "params": params})
        headers = {"Content-Type": "application/json"}
        connection = http.client.HTTPConnection("127.0.0.1", self._port, timeout=1800)
        try:
            connection.request("POST", "/json_rpc", body, headers)
            refusal = connection.getresponse()
            refusal.read()
            asked = dict(re.findall(r'(\w+)="([^"]*)"', refusal.getheader("WWW-authenticate", "")))
            if refusal.status != 401 or not {"realm", "nonce"} <= asked.keys():
                raise MoneroError("monero-wallet-rpc did not ask for the password")
            realm, nonce, once = asked["realm"], asked["nonce"], secrets.token_hex(8)
            user = _md5(f"onlyme:{realm}:{self._password}")
            reply = _md5(f"{user}:{nonce}:00000001:{once}:auth:{_md5('POST:/json_rpc')}")
            headers["Authorization"] = (
                f'Digest username="onlyme", realm="{realm}", nonce="{nonce}", uri="/json_rpc", '
                f'algorithm=MD5, qop=auth, nc=00000001, cnonce="{once}", response="{reply}"'
            )
            connection.request("POST", "/json_rpc", body, headers)
            return _result(method, json.loads(connection.getresponse().read()))
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise MoneroError(f"no answer from monero-wallet-rpc: {error}") from error
        finally:
            connection.close()

    def _open(self, view: int, spend: int, height: int) -> str:
        self._start()
        name = secrets.token_hex(8)
        self._call(
            "generate_from_keys", filename=name, password=secrets.token_hex(16),
            restore_height=height, viewkey=curve.scalar_bytes(view).hex(),
            spendkey=curve.scalar_bytes(spend).hex(),
            address=address(self._network, curve.base(spend), curve.base(view)),
        )
        self._call("refresh", start_height=height)
        return name

    def _close(self, name: str) -> None:
        self._call("close_wallet", autosave_current=False)
        for path in self._folder.glob(name + "*"):
            path.unlink()

    def balance(self, view: int, spend: int, height: int) -> tuple[int, int, int]:
        """All money, spendable money, and blocks until all of it is spendable."""
        name = self._open(view, spend, height)
        try:
            found = self._call("get_balance", account_index=0)
            return found["balance"], found["unlocked_balance"], found["blocks_to_unlock"]
        finally:
            self._close(name)

    def split(self, view: int, spend: int, height: int, to: list[bytes]) -> Built:
        """Everything the wallet has, in equal parts, to spend keys that share its view key."""
        name = self._open(view, spend, height)
        try:
            part = self._call("get_balance", account_index=0)["unlocked_balance"] // len(to)
            targets = [address(self._network, key, curve.base(view)) for key in to]
            made = self._call(
                "transfer", do_not_relay=True, get_tx_hex=True,
                destinations=[{"amount": part, "address": target} for target in targets],
                subtract_fee_from_outputs=list(range(len(to))),
            )
            return self._built(made, view, made["amounts_by_dest"]["amounts"])
        finally:
            self._close(name)

    def move(self, view: int, spend: int, height: int, image: str, to: bytes) -> Built:
        """The one output with this key image, whole, to a spend key that shares the view key. The
        wallet shuffles the outputs; it signs again until the paid one is the first."""
        name = self._open(view, spend, height)
        try:
            for _ in range(64):
                made = self._call(
                    "sweep_single", key_image=image, do_not_relay=True, get_tx_hex=True,
                    address=address(self._network, to, curve.base(view)),
                )
                built = self._built(made, view, [made["amount"]])
                if built.outputs[0] == output_key(built.shared, 0, to).hex():
                    return built
            raise MoneroError("the wallet never put the payment first")
        finally:
            self._close(name)

    @staticmethod
    def _built(made: dict, view: int, amounts: list[int]) -> Built:
        images, tx_key, outputs = _parse(bytes.fromhex(made["tx_blob"]))
        shared = curve.mul(8 * view, tx_key)
        return Built(
            made["tx_hash"], made["tx_blob"], made["fee"], amounts, images, outputs, shared
        )


def _md5(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


def output_secret(shared: bytes, index: int, spend: int) -> int:
    return (curve.hash_to_scalar(shared, curve.varint(index)) + spend) % curve.L


def output_key(shared: bytes, index: int, spend_public: bytes) -> bytes:
    return curve.add(curve.base(output_secret(shared, index, 0)), spend_public)


def _parse(tx: bytes) -> tuple[list[str], bytes, list[str]]:
    """Key images, transaction public key and one-time output keys of a transaction."""
    at = 0

    def take(n: int) -> bytes:
        nonlocal at
        at += n
        if at > len(tx):
            raise MoneroError("truncated transaction")
        return tx[at - n : at]

    def number() -> int:
        value = shift = 0
        while True:
            byte = take(1)[0]
            value |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return value

    number(), number()  # version, unlock time
    images, outputs = [], []
    for _ in range(number()):
        if take(1) != b"\x02":
            raise MoneroError("unexpected transaction input")
        number()
        for _ in range(number()):
            number()
        images.append(take(32).hex())
    for _ in range(number()):
        number()
        kind = take(1)[0]
        outputs.append(take(32).hex())
        if kind == 3:
            take(1)  # view tag
    end = number() + at
    while at < end:
        field = take(1)[0]
        if field == 1:
            return images, take(32), outputs
        if field == 2:
            take(number())
        elif field != 0:
            break
    raise MoneroError("the transaction has no public key")

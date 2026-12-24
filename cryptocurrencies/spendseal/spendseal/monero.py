"""The two Monero programs spendseal talks to, and the little of the transaction format it reads."""

import hashlib
import http.client
import json
import re
import secrets
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from . import curve

PICO = 10**12


class MoneroError(Exception):
    pass


def to_pico(xmr: object) -> int:
    try:
        pico = Decimal(str(xmr)) * PICO
        if pico != int(pico) or pico <= 0:
            raise ValueError
    except (InvalidOperation, ValueError, OverflowError):
        raise ValueError(f"not a positive XMR amount: {xmr!r}") from None
    return int(pico)


def to_xmr(pico: int) -> str:
    return format((Decimal(pico) / PICO).normalize(), "f")


def _md5(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


def _digest(challenge: str, login: str, path: str) -> str:
    asked = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
    if not {"realm", "nonce"} <= asked.keys():
        raise ValueError("it does not offer a digest login")
    user, _, password = login.partition(":")
    realm, nonce, once = asked["realm"], asked["nonce"], secrets.token_hex(8)
    secret = _md5(f"{user}:{realm}:{password}")
    reply = _md5(f"{secret}:{nonce}:00000001:{once}:auth:{_md5('POST:' + path)}")
    return (
        f'Digest username="{user}", realm="{realm}", nonce="{nonce}", uri="{path}", '
        f'algorithm=MD5, qop=auth, nc=00000001, cnonce="{once}", response="{reply}"'
    )


def _post_with_login(url: str, body: bytes, headers: dict, login: str) -> dict:
    """The wallet binds its nonce to one connection, and urllib opens a new one for the reply."""
    parts = urlsplit(url)
    secure = parts.scheme == "https"
    kind = http.client.HTTPSConnection if secure else http.client.HTTPConnection
    connection = kind(parts.hostname, parts.port, timeout=120)
    try:
        connection.request("POST", parts.path, body, headers)
        answer = connection.getresponse()
        content = answer.read()
        if answer.status == 401:
            challenge = answer.getheader("WWW-Authenticate", "")
            headers = headers | {"Authorization": _digest(challenge, login, parts.path)}
            connection.request("POST", parts.path, body, headers)
            answer = connection.getresponse()
            content = answer.read()
        if answer.status != 200:
            raise ValueError(f"HTTP {answer.status} {answer.reason}")
        return json.loads(content)
    finally:
        connection.close()


def _post(url: str, body: dict, login: str | None = None) -> dict:
    content, headers = json.dumps(body).encode(), {"Content-Type": "application/json"}
    try:
        if login:
            return _post_with_login(url, content, headers, login)
        request = urllib.request.Request(url, content, headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=120) as response:
            return json.load(response)
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as error:
        raise MoneroError(f"no answer from {url}: {error}") from error


def _rpc(url: str, method: str, params: dict, login: str | None = None) -> dict:
    body = {"jsonrpc": "2.0", "id": "0", "method": method, "params": params}
    answer = _post(url + "/json_rpc", body, login)
    if "error" in answer:
        raise MoneroError(f"{method}: {answer['error'].get('message', answer['error'])}")
    return answer["result"]


class Wallet:
    """monero-wallet-rpc with one wallet open."""

    def __init__(self, url: str, login: str | None = None):
        self._url, self._login = url.rstrip("/"), login

    def call(self, method: str, **params) -> dict:
        return _rpc(self._url, method, params, self._login)

    def address(self) -> str:
        return self.call("get_address", account_index=0, address_index=[0])["address"]

    def secret(self, kind: str) -> int:
        return int.from_bytes(bytes.fromhex(self.call("query_key", key_type=kind)["key"]), "little")

    def sign(self, text: str) -> str:
        return self.call("sign", data=text, account_index=0, address_index=0)["signature"]

    def is_signed(self, text: str, address: str, signature: str) -> bool:
        return self.call("verify", data=text, address=address, signature=signature)["good"]

    def received(self) -> dict[str, dict]:
        """Every confirmed output of the wallet, by one-time public key."""
        self.call("refresh")
        found = self.call("incoming_transfers", transfer_type="all").get("transfers", [])
        return {output["pubkey"]: output for output in found}


class Node:
    """monerod; a public restricted node is enough."""

    def __init__(self, url: str):
        self._url = url.rstrip("/")

    def height(self) -> int:
        return _rpc(self._url, "get_block_count", {})["count"]

    def network(self) -> str:
        return _rpc(self._url, "get_info", {})["nettype"]

    def pool_key_images(self) -> list[str]:
        pool = _post(self._url + "/get_transaction_pool", {})
        return [entry["id_hash"] for entry in pool.get("spent_key_images", [])]

    def block_key_images(self, height: int) -> list[str]:
        hashes = _rpc(self._url, "get_block", {"height": height}).get("tx_hashes", [])
        images = []
        for start in range(0, len(hashes), 50):
            batch = hashes[start : start + 50]
            answer = _post(
                self._url + "/get_transactions", {"txs_hashes": batch, "decode_as_json": True}
            )
            if len(answer.get("txs", [])) != len(batch):
                raise MoneroError(f"the node did not return every transaction of block {height}")
            for tx in answer["txs"]:
                inputs = json.loads(tx["as_json"])["vin"]
                images += [i["key"]["k_image"] for i in inputs if "key" in i]
        return images


def outputs_of(tx: bytes) -> tuple[str, list[str]]:
    """The transaction public key R and the one-time output keys of a serialised transaction."""
    at = 0

    def take(n: int) -> bytes:
        nonlocal at
        at += n
        if at > len(tx):
            raise ValueError("truncated transaction")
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
    for _ in range(number()):
        if take(1) != b"\x02":
            raise ValueError("unexpected transaction input")
        number()
        for _ in range(number()):
            number()
        take(32)
    outputs = []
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
            return take(32).hex(), outputs
        if field == 2:
            take(number())
        elif field != 0:
            break
    raise ValueError("the transaction has no public key")


def one_time_secret(view: int, spend: int, tx_key: str, outputs: list[str]) -> int | None:
    """The secret key of the output among these that pays the primary address, if one does."""
    shared = curve.mul(8 * view, bytes.fromhex(tx_key))
    for index, output in enumerate(outputs):
        x = (curve.hash_to_scalar(shared, curve.varint(index)) + spend) % curve.L
        if curve.base(x).hex() == output:
            return x
    return None

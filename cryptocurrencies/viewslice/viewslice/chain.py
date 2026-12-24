"""The node, and as much of the transaction format as a receipt or a spend needs."""

import hashlib
import http.client
import json
import re
import secrets
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlsplit

_PER_REQUEST = 100  # what a restricted node allows
_COMPACT_AMOUNTS = (4, 5, 6)  # RingCT types since 2019, which derive the mask from the secret


class NodeError(Exception):
    pass


def _md5(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


def _digest(challenge: str, login: tuple[str, str], path: str) -> str:
    asked = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
    if not {"realm", "nonce"} <= asked.keys():
        raise ValueError("it does not offer a digest login")
    user, password = login
    realm, nonce, once = asked["realm"], asked["nonce"], secrets.token_hex(8)
    secret = _md5(f"{user}:{realm}:{password}")
    reply = _md5(f"{secret}:{nonce}:00000001:{once}:auth:{_md5('POST:' + path)}")
    return (
        f'Digest username="{user}", realm="{realm}", nonce="{nonce}", uri="{path}", '
        f'algorithm=MD5, qop=auth, nc=00000001, cnonce="{once}", response="{reply}"'
    )


def _post_with_login(url: str, body: bytes, headers: dict, login: tuple[str, str]) -> dict:
    """The wallet binds its nonce to one connection, and urllib opens a new one for the reply."""
    parts = urlsplit(url)
    secure = parts.scheme == "https"
    kind = http.client.HTTPSConnection if secure else http.client.HTTPConnection
    connection = kind(parts.hostname, parts.port, timeout=300)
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


def post(url: str, body: dict, login: tuple[str, str] | None = None) -> dict:
    content, headers = json.dumps(body).encode(), {"Content-Type": "application/json"}
    try:
        if login:
            return _post_with_login(url, content, headers, login)
        request = urllib.request.Request(url, content, headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=300) as response:
            return json.load(response)
    except (http.client.HTTPException, OSError, ValueError) as error:
        raise NodeError(f"no answer from {url}: {error}") from error


def rpc(url: str, method: str, params: dict, login: tuple[str, str] | None = None) -> dict:
    body = {"jsonrpc": "2.0", "id": "0", "method": method, "params": params}
    answer = post(url + "/json_rpc", body, login)
    if "error" in answer:
        raise NodeError(f"{method}: {answer['error'].get('message', answer['error'])}")
    return answer["result"]


@dataclass(frozen=True)
class Output:
    key: bytes
    tag: int | None
    amount: int | None = None  # None when hidden
    sealed: bytes = b""
    commitment: bytes = b""


@dataclass(frozen=True)
class Tx:
    txid: str
    height: int
    time: int
    mined: bool
    unlock: int
    fee: int
    images: list[bytes]
    outputs: list[Output]
    keys: list[bytes] = field(default_factory=list)  # main keys, then one more for each output
    mains: int = 0

    def keys_for(self, index: int) -> list[int]:
        """Positions of the keys a wallet tries on this output."""
        extra = self.mains + index
        return [*range(self.mains), *([extra] if extra < len(self.keys) else [])]


class _Reader:
    def __init__(self, data: bytes):
        self.data, self.at = data, 0

    def take(self, n: int) -> bytes:
        self.at += n
        if self.at > len(self.data):
            raise ValueError("truncated")
        return self.data[self.at - n : self.at]

    def number(self) -> int:
        value = shift = 0
        while True:
            byte = self.take(1)[0]
            value |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return value


def _extra_keys(extra: bytes) -> tuple[list[bytes], list[bytes]]:
    """Like Monero's wallet: read fields until one is unreadable, and keep those before it."""
    reader, mains, more = _Reader(extra), [], None
    try:
        while reader.at < len(extra):
            kind = reader.take(1)[0]
            if kind == 1:
                mains.append(reader.take(32))
            elif kind in (2, 3, 0xDE):
                reader.take(reader.number())
            elif kind == 4:
                found = [reader.take(32) for _ in range(reader.number())]
                more = found if more is None else more
            else:
                break
    except ValueError:
        pass
    return mains, more or []


def parse(txid: str, blob: bytes, height: int, time: int) -> Tx:
    """A pruned transaction."""
    r = _Reader(blob)
    version, unlock = r.number(), r.number()
    images, fee, mined = [], 0, False
    for _ in range(r.number()):
        kind = r.take(1)[0]
        if kind == 0xFF:
            r.number()
            mined = True
        elif kind == 2:
            fee += r.number()
            for _ in range(r.number()):
                r.number()
            images.append(r.take(32))
        else:
            raise NodeError(f"transaction {txid} has an input of unknown type {kind}")
    outputs = []
    for _ in range(r.number()):
        amount, kind = r.number(), r.take(1)[0]
        if kind not in (2, 3):
            raise NodeError(f"transaction {txid} has an output of unknown type {kind}")
        outputs.append(Output(r.take(32), r.take(1)[0] if kind == 3 else None, amount))
    mains, more = _extra_keys(r.take(r.number()))
    if version == 1:
        fee -= sum(output.amount for output in outputs)
    elif kind := r.take(1)[0]:
        if kind not in _COMPACT_AMOUNTS:
            raise NodeError(
                f"block {height} holds RingCT type {kind}: periods before 2019 and after the next "
                "change of the transaction format are not supported"
            )
        fee = r.number()
        sealed = [r.take(8) for _ in outputs]
        outputs = [
            Output(o.key, o.tag, None, s, r.take(32)) for o, s in zip(outputs, sealed)
        ]
    return Tx(txid, height, time, mined, unlock, 0 if mined else fee, images, outputs,
              mains + more[: len(outputs)], len(mains))


class Node:
    def __init__(self, url: str):
        self.url = url.rstrip("/")

    def height(self) -> int:
        return rpc(self.url, "get_block_count", {})["count"]

    def header(self, height: int) -> dict:
        return rpc(self.url, "get_block_header_by_height", {"height": height})["block_header"]

    def network(self) -> str:
        """The hash of the first block."""
        return self.header(0)["hash"]

    def first_block_at(self, time: int) -> int:
        """First height whose block is not older than the time. Block clocks are only roughly
        ordered, so the edge of a period can be off by a few blocks; the grant names heights."""
        low, high = 1, self.height()
        while low < high:
            middle = (low + high) // 2
            if self.header(middle)["timestamp"] < time:
                low = middle + 1
            else:
                high = middle
        return low

    def period(self, first: str | int, last: str | int) -> tuple[int, int]:
        """Heights for two dates, both included, or for two heights."""
        start = first if isinstance(first, int) else self.first_block_at(_midnight(first))
        end = last if isinstance(last, int) else self.first_block_at(_midnight(last) + 86400) - 1
        if not 0 <= start <= end:
            raise NodeError("that period holds no block")
        return start, end

    def transactions(self, first: int, last: int) -> Iterator[list[Tx]]:
        """All transactions of the blocks, in chain order, in lists of up to 100."""
        waiting: list[tuple[str, int, int]] = []
        for height in range(first, last + 1):
            block = rpc(self.url, "get_block", {"height": height})
            header = block["block_header"]
            for txid in [header["miner_tx_hash"], *block.get("tx_hashes", [])]:
                waiting.append((txid, height, header["timestamp"]))
            while len(waiting) >= _PER_REQUEST:
                yield self._fetch(waiting[:_PER_REQUEST])
                waiting = waiting[_PER_REQUEST:]
        if waiting:
            yield self._fetch(waiting)

    def transaction(self, txid: str) -> Tx:
        return self._fetch([(txid, None, None)])[0]

    def _fetch(self, wanted: list[tuple[str, int | None, int | None]]) -> list[Tx]:
        answer = post(self.url + "/get_transactions",
                      {"txs_hashes": [txid for txid, _, _ in wanted], "prune": True})
        found = {tx["tx_hash"]: tx for tx in answer.get("txs", []) if not tx["in_pool"]}
        out = []
        for txid, height, time in wanted:
            tx = found.get(txid)
            if tx is None:
                raise NodeError(f"the node does not have transaction {txid} in a block")
            blob = bytes.fromhex(tx["pruned_as_hex"] or tx["as_hex"])
            out.append(parse(txid, blob, tx["block_height"] if height is None else height,
                             tx["block_timestamp"] if time is None else time))
        return out


def _midnight(date: str) -> int:
    try:
        return int(datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=UTC).timestamp())
    except (ValueError, TypeError):
        raise NodeError("give a period as two dates like 2026-10-01 (UTC) or two block heights") \
            from None

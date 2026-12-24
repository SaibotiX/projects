"""Derives the one-time secrets of the visitor's outputs from monero-wallet-rpc.

The wallet's keys stay in this process: no tool returns them and nothing writes them down.
"""
from dataclasses import dataclass

from .admission import Secret
from .chain import ChainError, post
from .group import G, L, mul
from .keccak import keccak256


class WalletError(RuntimeError):
    pass


@dataclass(frozen=True)
class Coin:
    """An output of the wallet, without secrets."""
    index: int
    key: bytes
    amount: int
    height: int
    transaction: str
    subaddress: tuple


def _scalar(data):
    return int.from_bytes(keccak256(data), "little") % L


def _varint(value):
    out = bytearray()
    while value >= 128:
        out.append(value & 127 | 128)
        value >>= 7
    return bytes(out + bytes([value]))


def _transaction_keys(extra):
    """The transaction public keys and the additional, per-output ones in a tx_extra."""
    keys, additional, at = [], [], 0

    def length():
        nonlocal at
        value = shift = 0
        while True:
            byte = extra[at]
            at += 1
            value |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return value

    try:
        while at < len(extra):
            kind = extra[at]
            at += 1
            if kind == 1:
                keys.append(extra[at:at + 32])
                at += 32
            elif kind == 4:
                count = length()
                additional = [extra[at + 32 * i:at + 32 * i + 32] for i in range(count)]
                at += 32 * count
            elif kind in (2, 3, 0xDE):
                size = length()
                at += size
            else:  # padding, or a field nobody knows: nothing readable follows
                break
    except IndexError:
        pass
    return keys, additional


class Wallet:
    def __init__(self, url, login=None):
        self.url = url.rstrip("/") + "/json_rpc"
        self.login = login

    def _call(self, method, **params):
        body = {"jsonrpc": "2.0", "id": "0", "method": method, "params": params}
        try:
            answer = post(self.url, body, self.login, timeout=120)
        except ChainError as error:
            raise WalletError(str(error)) from error
        if "error" in answer:
            raise WalletError(f"wallet refused {method}: {answer['error'].get('message')}")
        return answer["result"]

    def coins(self):
        """Every confirmed output, spent ones too: a pseudonym must survive spending its output."""
        self._call("refresh")
        found = []
        for account in self._call("get_accounts")["subaddress_accounts"]:
            number = account["account_index"]
            answer = self._call("incoming_transfers", transfer_type="all", account_index=number)
            for item in answer.get("transfers", []):
                where = item["subaddr_index"]
                if item.get("block_height"):
                    found.append(Coin(item["global_index"], bytes.fromhex(item["pubkey"]),
                                      item["amount"], item["block_height"], item["tx_hash"],
                                      (where["major"], where["minor"])))
        return found

    def secret(self, coin, chain):
        view, spend = (int.from_bytes(bytes.fromhex(self._call("query_key", key_type=kind)["key"]),
                                      "little") for kind in ("view_key", "spend_key"))
        if spend == 0:
            raise WalletError("a view-only wallet cannot prove ownership")
        major, minor = coin.subaddress
        if (major, minor) != (0, 0):
            spend += _scalar(b"SubAddr\0" + view.to_bytes(32, "little")
                             + major.to_bytes(4, "little") + minor.to_bytes(4, "little"))
        tx = chain.transactions([coin.transaction])[coin.transaction]
        keys, additional = _transaction_keys(bytes(tx["extra"]))
        for position, out in enumerate(tx["vout"]):
            target = out["target"]
            key = target["tagged_key"]["key"] if "tagged_key" in target else target.get("key")
            if key != coin.key.hex():
                continue
            for shared in keys + additional[position:position + 1]:
                derivation = _scalar(mul(8 * view, shared) + _varint(position))
                private = (derivation + spend) % L
                if mul(private, G) == coin.key:
                    mask = _scalar(b"commitment_mask" + derivation.to_bytes(32, "little"))
                    return Secret(coin.key, private, mask, coin.amount)
        raise WalletError("the wallet's keys do not open this output")

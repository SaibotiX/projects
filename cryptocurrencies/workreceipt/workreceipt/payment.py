"""What a transaction pays to one wallet, read with its private view key and checked against the
amount commitments, so that neither a node nor the payer has to be believed about the amount."""
from dataclasses import dataclass

from . import chain
from .crypto import (G, H, Reader, add, dec, enc, hash_scalar, keccak, mul, neg, sbytes,
                     subaddress_spend_key, varint)


@dataclass
class Received:
    output_index: int
    subaddress: tuple[int, int]
    amount: int
    commitment_ok: bool


@dataclass
class Scan:
    received: list[Received]
    unlock_time: int
    payment_id: str | None


class Wallet:
    """The receiving side: view secret, main spend public key and a table of subaddresses."""

    def __init__(self, view_secret: bytes, spend_public: bytes, view_public: bytes,
                 accounts: int, per_account: int):
        self.view = int.from_bytes(view_secret, "little")
        if len(view_secret) != 32 or enc(mul(self.view, G)) != view_public:
            raise ValueError("the private view key does not belong to the address")
        self.spend = spend_public
        self.table = {subaddress_spend_key(self.view, spend_public, a, i): (a, i)
                      for a in range(accounts) for i in range(per_account)}

    def derivation(self, public: bytes) -> bytes:
        return enc(mul(8 * self.view, dec(public)))


def _parse(blob: bytes):
    r = Reader(blob)
    if r.varint() != 2:
        raise ValueError("only version 2 (RingCT) transactions are supported")
    unlock = r.varint()
    for _ in range(r.varint()):
        tag = r.take(1)[0]
        if tag != 0x02:
            raise ValueError("a coinbase or unknown input; not a payment")
        r.varint()
        for _ in range(r.varint()):
            r.varint()
        r.take(32)
    outputs = []
    for _ in range(r.varint()):
        r.varint()
        tag = r.take(1)[0]
        if tag == 0x02:
            outputs.append((r.take(32), None))
        elif tag == 0x03:
            outputs.append((r.take(32), r.take(1)))
        else:
            raise ValueError(f"unsupported output type {tag}")
    extra = r.take(r.varint())
    rct_type = r.take(1)[0]
    if rct_type not in (5, 6):
        raise ValueError(f"RingCT type {rct_type} is not supported")
    r.varint()
    amounts = [r.take(8) for _ in outputs]
    commitments = [r.take(32) for _ in outputs]
    return unlock, outputs, extra, amounts, commitments


def _extra_fields(extra: bytes) -> tuple[bytes | None, list[bytes], bytes | None]:
    """tx public key, additional public keys, encrypted payment id."""
    r, main, additional, pid = Reader(extra), None, [], None
    try:
        while r.pos < len(extra):
            tag = r.take(1)[0]
            if tag == 0x01:
                key = r.take(32)
                main = main or key
            elif tag == 0x04:
                additional = [r.take(32) for _ in range(r.varint())]
            elif tag == 0x02:
                nonce = r.take(r.varint())
                if len(nonce) == 9 and nonce[0] == 0x01:
                    pid = nonce[1:]
            elif tag == 0x00:
                continue
            else:
                break  # unknown fields end parsing, as in wallet2
    except ValueError:
        pass
    return main, additional, pid


def scan(wallet: Wallet, blob: bytes) -> Scan:
    unlock, outputs, extra, amounts, commitments = _parse(blob)
    main, additional, pid = _extra_fields(extra)
    derivations = {}
    for key in [main, *additional]:
        if key is not None:
            try:
                derivations[key] = wallet.derivation(key)
            except ValueError:
                pass
    received = []
    for i, (key, view_tag) in enumerate(outputs):
        candidates = [main] + ([additional[i]] if i < len(additional) else [])
        for public in candidates:
            if public not in derivations:
                continue
            d = derivations[public]
            if view_tag is not None and keccak(b"view_tag" + d + varint(i))[:1] != view_tag:
                continue
            shared = hash_scalar(d + varint(i))
            spend = enc(add(dec(key), neg(mul(shared, G))))
            if spend not in wallet.table:
                continue
            amount = int.from_bytes(amounts[i], "little") ^ int.from_bytes(
                keccak(b"amount" + sbytes(shared))[:8], "little")
            mask = hash_scalar(b"commitment_mask" + sbytes(shared))
            ok = enc(add(mul(mask, G), mul(amount, H))) == commitments[i]
            received.append(Received(i, wallet.table[spend], amount, ok))
            break
    payment_id = None
    if pid is not None and main in derivations and received:
        pad = keccak(derivations[main] + b"\x8d")[:8]
        payment_id = bytes(a ^ b for a, b in zip(pid, pad)).hex()
    return Scan(received, unlock, payment_id)

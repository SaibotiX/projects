"""One walk over the blocks for both sides, and the one proof for all shared secrets on the way.

The wallet's side computes the secrets D = 8aR, the reader's side takes them from the grant. All
else is the same code, so both always agree on which keys count and which outputs are receipts.
"""

import multiprocessing
import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from itertools import batched

from . import curve
from .chain import Node, Tx

_H = bytes.fromhex("8b655970153799af2aeadc9ff1add0ea6c7251d54154cfa92c173a0dd39c1f94")
_WORKERS = max(1, (os.cpu_count() or 2) // 2)
_FOLD = 2000


class FalseGrant(Exception):
    pass


@dataclass(frozen=True)
class Receipt:
    txid: str
    index: int
    height: int
    time: int
    amount: int
    spend: bytes  # spend key of the address it was paid to
    key: bytes  # one-time key
    shared: bytes  # D
    mined: bool
    unlock: int


@dataclass(frozen=True)
class Spender:
    """A transaction that spends at least one watched coin."""

    txid: str
    height: int
    time: int
    fee: int
    images: list[bytes]


@dataclass
class Walk:
    transactions: int = 0
    shared: bytearray = field(default_factory=bytearray)  # every D, 32 bytes each
    points: bytearray = field(default_factory=bytearray)  # every 8R, likewise
    receipts: list[Receipt] = field(default_factory=list)
    spenders: list[Spender] = field(default_factory=list)


def open_output(tx: Tx, index: int, shared: bytes, spends: Iterable[bytes]) -> Receipt | None:
    """The receipt, if this secret opens the output. A hidden amount proves itself against its
    commitment, for any address of the view key; a public one needs a known spend key."""
    output, position = tx.outputs[index], curve.varint(index)
    if output.tag is not None and curve.keccak(b"view_tag", shared, position)[0] != output.tag:
        return None
    secret = curve.hash_to_scalar(shared, position)
    try:
        spend = curve.sub(output.key, curve.base(secret))
    except RuntimeError:
        return None
    amount = output.amount
    if amount is None:
        raw = curve.scalar_bytes(secret)
        pad = curve.keccak(b"amount", raw)[:8]
        amount = int.from_bytes(bytes(a ^ b for a, b in zip(output.sealed, pad)), "little")
        commitment = curve.base(curve.hash_to_scalar(b"commitment_mask", raw))
        if amount:
            commitment = curve.add(commitment, curve.mul(amount, _H))
        if commitment != output.commitment:
            return None
    if (output.amount is not None or shared == curve.IDENTITY) and spend not in spends:
        return None
    return Receipt(tx.txid, index, tx.height, tx.time, amount, spend, output.key, shared,
                   tx.mined, tx.unlock)


def _work(job: tuple) -> tuple[bytes, bytes, list[Receipt], list[Spender]]:
    txs, view, given, spends, watched = job
    points, shareds, receipts, spenders, at = [], [], [], [], 0
    for tx in txs:
        secrets = []
        for key in tx.keys:
            point = curve.times8(key) or curve.IDENTITY
            if point == curve.IDENTITY:
                shared = curve.IDENTITY  # known to everybody
            elif view is None:
                shared = given[at : at + 32]
            else:
                shared = curve.mul(view, point)
            at += 32
            points.append(point)
            secrets.append(shared)
        shareds += secrets
        for index in range(len(tx.outputs)):
            for position in tx.keys_for(index):
                receipt = open_output(tx, index, secrets[position], spends)
                if receipt:
                    receipts.append(receipt)
                    break
        if not watched.isdisjoint(tx.images):
            spenders.append(Spender(tx.txid, tx.height, tx.time, tx.fee, tx.images))
    return b"".join(points), b"".join(shareds), receipts, spenders


def walk(node: Node, first: int, last: int, spends: Iterable[bytes], watched: Iterable[bytes],
         *, view: int | None = None, given: bytes = b"",
         progress: Callable[[int, int], None] = lambda done, total: None) -> Walk:
    """Give the view key to make the secrets, or the secrets to check them."""
    result, at, spends, watched = Walk(), 0, frozenset(spends), frozenset(watched)

    def jobs() -> Iterable[tuple]:
        nonlocal at
        for txs in node.transactions(first, last):
            size = 32 * sum(len(tx.keys) for tx in txs)
            yield txs, view, given[at : at + size], spends, watched
            at += size
            if view is None and at > len(given):
                raise FalseGrant("it does not cover every transaction of its period")

    with multiprocessing.Pool(_WORKERS) as pool:
        for window in batched(jobs(), 2 * _WORKERS):
            for points, shareds, receipts, spenders in pool.map(_work, window, 1):
                result.points += points
                result.shared += shareds
                result.receipts += receipts
                result.spenders += spenders
            result.transactions += sum(len(job[0]) for job in window)
            progress(window[-1][0][-1].height - first + 1, last - first + 1)
    if view is None and at != len(given):
        raise FalseGrant("it does not match the transactions of its period")
    return result


def _fold(job: tuple) -> tuple[bytes, bytes]:
    seed, start, points, shareds = job
    left = right = curve.IDENTITY
    for i in range(0, len(points), 32):
        point, shared = points[i : i + 32], shareds[i : i + 32]
        if point == curve.IDENTITY:
            continue
        weight = int.from_bytes(
            curve.keccak(seed, (start + i // 32).to_bytes(8, "little"))[:16], "little")
        left = curve.add(left, curve.mul(weight, point))
        right = curve.add(right, curve.mul(weight, shared))
    return left, right


def combine(points: bytes, shareds: bytes, context: bytes) -> tuple[bytes, bytes]:
    """Random linear combination of all pairs. The weights hang on every pair, so if one shared is
    not a times its point, neither is the sum. Shareds outside the prime-order group are refused."""
    seed = curve.keccak(b"viewslice weights", context, curve.keccak(points), curve.keccak(shareds))
    step = 32 * _FOLD
    jobs = [(seed, i // 32, points[i : i + step], shareds[i : i + step])
            for i in range(0, len(points), step)]
    left = right = curve.IDENTITY
    try:
        with multiprocessing.Pool(_WORKERS) as pool:
            for a, b in pool.imap(_fold, jobs):
                left, right = curve.add(left, a), curve.add(right, b)
    except (RuntimeError, ValueError):
        raise FalseGrant("a shared secret in it is not a valid point") from None
    return left, right

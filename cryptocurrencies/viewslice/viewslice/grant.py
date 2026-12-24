"""The grant file: one line of JSON, then the shared secrets, 32 bytes each, in chain order."""

import json
from collections.abc import Callable
from dataclasses import dataclass

from . import address, curve
from .chain import Node, NodeError
from .scan import FalseGrant, Receipt, Spender, Walk, combine, open_output, walk
from .wallet import Keys

FORMAT = "viewslice-1"
DEPTH = 10
_FIELDS = {"format", "network", "address", "first", "last", "last_hash", "addresses", "coins",
           "spends", "view_proof"}

Progress = Callable[[int, int], None]


@dataclass(frozen=True)
class Proven:
    """What a grant shows once every check has passed."""

    main: address.Address
    first: int
    last: int
    transactions: int
    addresses: dict[bytes, address.Address]  # by spend key
    receipts: list[Receipt]
    coins: dict[bytes, Receipt]  # coins spent in the period, by key image
    spenders: list[Spender]
    spends_included: bool


def make(node: Node, keys: Keys, first: int, last: int, cover: list[address.Address],
         progress: Progress) -> tuple[bytes, Proven]:
    if last > node.height() - 1 - DEPTH:
        raise NodeError(f"the period must have ended at least {DEPTH} blocks ago")
    for known in cover:
        ours = known.view == curve.mul(keys.view, known.spend) if known.subaddress \
            else known == keys.main
        if not ours:
            raise NodeError(f"{known.text} does not belong to this wallet's view key")
    seen = walk(node, first, last, keys.addresses, keys.coins, view=keys.view, progress=progress)
    in_period = {(r.txid, r.index): r for r in seen.receipts}
    coins, entries, secrets = {}, [], []
    for spender in seen.spenders:
        for image in spender.images:
            if image not in keys.coins:
                continue
            coin, position, secret = _find(node, keys, image)
            earlier = (coin.txid, coin.index) not in in_period
            entries.append({"txid": coin.txid, "index": coin.index, "image": image.hex(),
                            "key": position if earlier else None,
                            "shared": coin.shared.hex() if earlier else None})
            coins[image] = coin
            secrets.append((secret, coin))
    paid = {r.spend for r in [*seen.receipts, *coins.values()]} & keys.addresses.keys()
    named = {known.spend: known for known in cover} | {s: keys.addresses[s] for s in paid}
    header = {
        "format": FORMAT, "network": node.network(), "address": keys.main.text, "first": first,
        "last": last, "last_hash": node.header(last)["hash"],
        "addresses": sorted(known.text for known in named.values()), "coins": entries,
        "spends": keys.spend is not None,
    }
    context = _context(header)
    for entry, (secret, coin) in zip(entries, secrets):
        entry["proof"] = curve.prove_same(
            secret, [curve.G, curve.hash_to_point(coin.key)], context)
    points, _ = combine(*_pairs(node, seen, named, keys.main, entries), context)
    bases = [curve.G] if points == curve.IDENTITY else [curve.G, points]
    header["view_proof"] = curve.prove_same(keys.view, bases, context)
    data = json.dumps(header).encode() + b"\n" + bytes(seen.shared)
    return data, Proven(keys.main, first, last, seen.transactions, named, seen.receipts, coins,
                        seen.spenders, keys.spend is not None)


def check(node: Node, data: bytes, progress: Progress) -> Proven:
    """Raises FalseGrant unless everything in the file is true on the node's chain."""
    try:
        head, _, shared = data.partition(b"\n")
        header = json.loads(head)
        if set(header) != _FIELDS or header["format"] != FORMAT:
            raise FalseGrant("not a viewslice grant")
        main = address.parse(header["address"])
        named = {a.spend: a for a in map(address.parse, header["addresses"])}
        first, last, entries = header["first"], header["last"], header["coins"]
        proofs = [entry["proof"] for entry in entries]
        images = [bytes.fromhex(entry["image"]) for entry in entries]
        well_formed = (
            type(first) is int and type(last) is int and 0 <= first <= last
            and type(header["spends"]) is bool and not main.subaddress
            and len(set(images)) == len(images) and all(len(image) == 32 for image in images)
            and all(set(e) == {"txid", "index", "image", "key", "shared", "proof"}
                    for e in entries)
            and all(e["key"] is e["shared"] is None or type(e["key"]) is int
                    and len(bytes.fromhex(e["shared"])) == 32 for e in entries)
            and all(len(bytes.fromhex(e["txid"])) == 32 and type(e["index"]) is int
                    and e["index"] >= 0 for e in entries)
        )
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise FalseGrant("not a readable viewslice grant") from None
    if not well_formed:
        raise FalseGrant("not a well-formed viewslice grant")
    if header["network"] != node.network():
        raise FalseGrant("it is for another Monero network than this node's")
    if last > node.height() - 1 - DEPTH:
        raise FalseGrant(f"its period ends less than {DEPTH} blocks before this node's last block")
    if header["last_hash"] != node.header(last)["hash"]:
        raise FalseGrant("its last block is not on this node's chain")
    context = _context(header)
    seen = walk(node, first, last, {main.spend} | named.keys(), images, given=shared,
                progress=progress)
    in_period = {(r.txid, r.index): r for r in seen.receipts}
    try:
        points, shareds = combine(*_pairs(node, seen, named, main, entries), context)
        empty = points == curve.IDENTITY
        if empty and shareds != curve.IDENTITY or not curve.is_same(
            header["view_proof"], [curve.G] if empty else [curve.G, points],
            [main.view] if empty else [main.view, shareds], context,
        ):
            raise FalseGrant("its secrets do not all come from the view key of its address")
        coins = {}
        for entry, image, proof in zip(entries, images, proofs):
            coin = in_period.get((entry["txid"], entry["index"]))
            if coin is None and entry["shared"] is not None:
                tx, secret = node.transaction(entry["txid"]), bytes.fromhex(entry["shared"])
                if entry["index"] < len(tx.outputs):
                    coin = open_output(tx, entry["index"], secret, named)
            if coin is None or coin.spend not in named:
                raise FalseGrant("it calls a coin spent that it does not show to be the wallet's")
            if not curve.is_same(proof, [curve.G, curve.hash_to_point(coin.key)],
                                 [coin.key, image], context):
                raise FalseGrant("the key image of a spent coin is not proven")
            coins[image] = coin
    except (ValueError, TypeError):
        raise FalseGrant("a proof in it is malformed") from None
    if len({image for s in seen.spenders for image in s.images} & coins.keys()) != len(coins):
        raise FalseGrant("it calls a coin spent that was not spent in the period")
    return Proven(main, first, last, seen.transactions, named, seen.receipts, coins,
                  seen.spenders, header["spends"])


def _context(header: dict) -> bytes:
    """Hash of all the header claims, without the proofs, which are made over it."""
    claims = {key: value for key, value in header.items() if key != "view_proof"}
    claims["coins"] = [{k: v for k, v in entry.items() if k != "proof"}
                       for entry in header["coins"]]
    return curve.keccak(b"viewslice grant", json.dumps(claims, sort_keys=True).encode())


def _pairs(node: Node, seen: Walk, named: dict[bytes, address.Address], main: address.Address,
           entries: list[dict]) -> tuple[bytes, bytes]:
    """Every (point, a times point): the period, the named subaddresses, the earlier coins."""
    points, shareds = bytearray(seen.points), bytearray(seen.shared)
    for known in sorted(named.values(), key=lambda known: known.text):
        if not known.subaddress:
            if known != main:
                raise FalseGrant("it names a second main address")
            continue
        if known.spend == curve.IDENTITY:
            raise FalseGrant("it names an address without a key")
        points += known.spend
        shareds += known.view
    for entry in entries:
        if entry["shared"] is None:
            continue
        tx = node.transaction(entry["txid"])
        if entry["index"] >= len(tx.outputs) or entry["key"] not in tx.keys_for(entry["index"]):
            raise FalseGrant("it names an output that does not exist")
        point = curve.times8(tx.keys[entry["key"]]) or curve.IDENTITY
        if point == curve.IDENTITY:
            raise FalseGrant("it names an output whose secret is public")
        points += point
        shareds += bytes.fromhex(entry["shared"])
    return bytes(points), bytes(shareds)


def _find(node: Node, keys: Keys, image: bytes) -> tuple[Receipt, int, int]:
    """The wallet's coin with this key image, the position of its transaction key, its secret."""
    held = keys.coins[image]
    tx = node.transaction(held.txid)
    for index in range(len(tx.outputs)):
        for position in tx.keys_for(index):
            point = curve.times8(tx.keys[position])
            if point is None or point == curve.IDENTITY:
                continue
            coin = open_output(tx, index, curve.mul(keys.view, point), keys.addresses)
            if coin is None:
                continue
            secret = (curve.hash_to_scalar(coin.shared, curve.varint(index)) + keys.spend
                      + held.offset) % curve.L
            if curve.base(secret) == coin.key and \
                    curve.mul(secret, curve.hash_to_point(coin.key)) == image:
                return coin, position, secret
    raise NodeError(f"the wallet's coin from {held.txid} could not be proven")

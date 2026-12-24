"""The crook as a miner: puts a transaction in a block although no node would relay it.

The node's pool refuses a non-zero unlock time, but consensus does not, so such a payment reaches a
shop only inside a block. The RPC mines from the pool alone; the block therefore arrives the way
a stranger's block does, over the peer-to-peer protocol.
"""
import secrets
import socket
import struct
import time

from .monero import Reader, Tx, varint
from .rpc import TillError

NETWORK_ID = bytes.fromhex("1230f171610441611731008216a1a110")
SIGNATURE = 0x0101010101012101
HANDSHAKE, NEW_FLUFFY_BLOCK = 1001, 2008
REQUEST, RESPONSE = 1, 2
FLUFFY_BLOCKS = 1


# --- epee portable storage: only the types these two messages use -------------------------------

def _size(n: int) -> bytes:
    if n < 1 << 6:
        return bytes([n << 2])
    if n < 1 << 14:
        return struct.pack("<H", n << 2 | 1)
    return struct.pack("<I", n << 2 | 2)


def _value(value) -> bytes:
    if isinstance(value, dict):
        return b"\x0c" + _section(value)
    if isinstance(value, bytes):
        return b"\x0a" + _size(len(value)) + value
    if isinstance(value, list):
        return b"\x8a" + _size(len(value)) + b"".join(_size(len(v)) + v for v in value)
    kind, number = value
    return {"Q": b"\x05", "I": b"\x06", "B": b"\x08"}[kind] + struct.pack("<" + kind, number)


def _section(fields: dict) -> bytes:
    return _size(len(fields)) + b"".join(
        bytes([len(name)]) + name.encode() + _value(value) for name, value in fields.items())


def _message(command: int, body: dict, wants_reply: bool) -> bytes:
    payload = b"\x01\x11\x01\x01\x01\x01\x02\x01\x01" + _section(body)
    return struct.pack("<QQBIiII", SIGNATURE, len(payload), wants_reply, command, 0, REQUEST,
                       1) + payload


class Peer:
    """One connection to the node, introduced as a peer that is at the same height."""

    def __init__(self, till):
        self.till = till
        info = till.node("get_info")
        self.socket = socket.create_connection(("127.0.0.1", till.p2p_port), timeout=20)
        self.socket.sendall(_message(HANDSHAKE, {
            "node_data": {
                "network_id": NETWORK_ID, "my_port": ("I", 0), "rpc_port": ("I", 0),
                "peer_id": ("Q", secrets.randbits(63) | 1), "support_flags": ("I", FLUFFY_BLOCKS)},
            "payload_data": {
                "current_height": ("Q", info["height"]),
                "cumulative_difficulty": ("Q", info["cumulative_difficulty"]),
                "cumulative_difficulty_top64": ("Q", 0),
                "top_id": bytes.fromhex(info["top_block_hash"]),
                "top_version": ("B", till.node("hard_fork_info")["version"]),
                "pruning_seed": ("I", 0)}}, True))
        while self._receive() != (HANDSHAKE, RESPONSE):
            pass

    def _exactly(self, n: int) -> bytes:
        out = b""
        while len(out) < n:
            part = self.socket.recv(n - len(out))
            if not part:
                raise TillError("the node refused the crook's peer connection")
            out += part
        return out

    def _receive(self) -> tuple[int, int]:
        header = struct.unpack("<QQBIiII", self._exactly(33))
        self._exactly(header[1])
        return header[3], header[5]

    def send_block(self, block: bytes, txs: list[bytes], height: int) -> None:
        self.socket.sendall(_message(NEW_FLUFFY_BLOCK, {
            "b": {"block": block, "txs": txs},
            "current_blockchain_height": ("Q", height + 1)}, False))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.socket.close()


def introduce(till) -> None:
    """A fresh node answers BUSY until some peer tells it that it is up to date."""
    with Peer(till):
        for _ in range(100):
            if till.node("get_info")["synchronized"]:
                return
            time.sleep(0.1)
    raise TillError("the node did not come up to date")


def _with_transaction(template: bytes, tx: Tx) -> bytes:
    """Add a transaction to an empty block template, and its fee to the miner's reward."""
    r = Reader(template)
    for _ in range(3):
        r.varint()                      # major version, minor version, timestamp
    r.take(32 + 4)                      # previous block, nonce
    r.varint(), r.varint()              # miner transaction: version, unlock time
    if r.take(2) != b"\x01\xff":
        raise TillError("unexpected block template")
    r.varint()                          # height
    if r.varint() != 1:
        raise TillError("unexpected block template")
    start = r.pos
    reward = r.varint()
    end = r.pos
    if template[-1] != 0:
        raise TillError("the pool must be empty when the crook mines a block of its own")
    return (template[:start] + varint(reward + tx.fee) + template[end:-1] + varint(1)
            + bytes.fromhex(tx.txid()))


def mine_transaction(till, tx: Tx) -> str:
    template = till.node("get_block_template", wallet_address=till.crook_address, reserve_size=0)
    block = _with_transaction(bytes.fromhex(template["blocktemplate_blob"]), tx)
    height = till.height()
    with Peer(till) as peer:
        peer.send_block(block, [tx.blob()], height)
        for _ in range(100):
            if till.height() > height:
                return tx.txid()
            time.sleep(0.1)
    raise TillError("the node did not accept the crook's block")

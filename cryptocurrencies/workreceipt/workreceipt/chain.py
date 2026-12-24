"""Monero's consensus rules for block headers, as far as a light client can check them.

Everything here is a pure function of bytes and numbers, so it can be tested offline.
"""
from dataclasses import dataclass

from .crypto import Reader, keccak, varint  # noqa: F401  (Reader is part of this module's API)

DIFFICULTY_TARGET = 120
DIFFICULTY_WINDOW = 720
DIFFICULTY_LAG = 15
DIFFICULTY_CUT = 60
DIFFICULTY_BLOCKS = DIFFICULTY_WINDOW + DIFFICULTY_LAG
TIMESTAMP_WINDOW = 60
FUTURE_TIME_LIMIT = 2 * 60 * 60
SEED_EPOCH = 2048
SEED_LAG = 64
RANDOMX_MAJOR_VERSION = 12


def tree_hash(hashes: list[bytes]) -> bytes:
    """CryptoNote's Merkle root: reduce to a power of two first, then pair up."""
    count = len(hashes)
    if count == 1:
        return hashes[0]
    if count == 2:
        return keccak(hashes[0] + hashes[1])
    cnt = 1
    while cnt * 2 < count:
        cnt *= 2
    level = hashes[:2 * cnt - count]
    rest = hashes[2 * cnt - count:]
    level += [keccak(rest[i] + rest[i + 1]) for i in range(0, len(rest), 2)]
    while len(level) > 1:
        level = [keccak(level[i] + level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def _skip_tx_prefix(r: Reader) -> tuple[int, list[int], int]:
    """Reads a transaction prefix; returns (version, plaintext output amounts, unlock_time)."""
    version = r.varint()
    unlock_time = r.varint()
    for _ in range(r.varint()):
        tag = r.take(1)[0]
        if tag == 0xFF:
            r.varint()
        elif tag == 0x02:
            r.varint()
            for _ in range(r.varint()):
                r.varint()
            r.take(32)
        else:
            raise ValueError(f"unsupported input type {tag}")
    amounts = []
    for _ in range(r.varint()):
        amounts.append(r.varint())
        tag = r.take(1)[0]
        if tag == 0x02:
            r.take(32)
        elif tag == 0x03:
            r.take(33)
        else:
            raise ValueError(f"unsupported output type {tag}")
    r.take(r.varint())
    return version, amounts, unlock_time


@dataclass(frozen=True)
class Block:
    major: int
    minor: int
    timestamp: int
    prev: bytes
    hashing_blob: bytes
    id: bytes
    tx_hashes: tuple[bytes, ...]
    reward: int          # atomic units paid by the miner transaction: subsidy plus fees

    @classmethod
    def parse(cls, blob: bytes) -> "Block":
        r = Reader(blob)
        major, minor, timestamp = r.varint(), r.varint(), r.varint()
        prev = r.take(32)
        r.take(4)
        header = blob[:r.pos]
        start = r.pos
        version, amounts, _ = _skip_tx_prefix(r)
        prefix = blob[start:r.pos]
        if version >= 2:
            if r.take(1) != b"\x00":
                raise ValueError("miner transaction with a RingCT type other than null")
            miner_hash = keccak(keccak(prefix) + keccak(b"\x00") + bytes(32))
        else:
            miner_hash = keccak(prefix)
        hashes = tuple(r.take(32) for _ in range(r.varint()))
        if r.pos != len(blob):
            raise ValueError("trailing data after the block")
        hashing = header + tree_hash([miner_hash, *hashes]) + varint(len(hashes) + 1)
        return cls(major, minor, timestamp, prev, hashing, keccak(varint(len(hashing)) + hashing),
                   hashes, sum(amounts))


def transaction_id(blob: bytes, prunable_hash: bytes | None = None) -> bytes:
    """Hash of a version 2 transaction, from the full blob or the pruned blob and the hash of its
    prunable part. Either way the result must match the block's list, so nothing is trusted."""
    r = Reader(blob)
    version, amounts, _ = _skip_tx_prefix(r)
    prefix = blob[:r.pos]
    if version != 2:
        raise ValueError("only version 2 (RingCT) transactions are supported")
    base_start = r.pos
    rct_type = r.take(1)[0]
    if rct_type == 0:
        base, prunable = blob[base_start:r.pos], bytes(32)
    else:
        if rct_type not in (5, 6):
            raise ValueError(f"RingCT type {rct_type} predates CLSAG and is not supported")
        r.varint()
        r.take(8 * len(amounts) + 32 * len(amounts))
        base = blob[base_start:r.pos]
        if prunable_hash is None:
            prunable = keccak(blob[r.pos:])
        elif r.pos == len(blob):
            prunable = prunable_hash
        else:
            raise ValueError("a pruned transaction must end after its RingCT base")
    return keccak(keccak(prefix) + keccak(base) + prunable)


def seed_height(height: int) -> int:
    if height <= SEED_EPOCH + SEED_LAG:
        return 0
    return (height - SEED_LAG - 1) & ~(SEED_EPOCH - 1)


def next_difficulty(timestamps: list[int], cumulative: list[int]) -> int:
    """Difficulty of the block after the given ones (oldest first, at most 735 of each)."""
    timestamps, cumulative = timestamps[:DIFFICULTY_WINDOW], cumulative[:DIFFICULTY_WINDOW]
    length = len(timestamps)
    if length <= 1:
        return 1
    timestamps = sorted(timestamps)
    if length <= DIFFICULTY_WINDOW - 2 * DIFFICULTY_CUT:
        cut_begin, cut_end = 0, length
    else:
        cut_begin = (length - (DIFFICULTY_WINDOW - 2 * DIFFICULTY_CUT) + 1) // 2
        cut_end = cut_begin + (DIFFICULTY_WINDOW - 2 * DIFFICULTY_CUT)
    span = timestamps[cut_end - 1] - timestamps[cut_begin] or 1
    work = cumulative[cut_end - 1] - cumulative[cut_begin]
    return (work * DIFFICULTY_TARGET + span - 1) // span


def meets(pow_hash: bytes, difficulty: int) -> bool:
    return int.from_bytes(pow_hash, "little") * difficulty < 2**256


def hash_ratio(pow_hash: bytes, difficulty: int) -> float:
    """Where the hash lies within what its difficulty allows: uniform on [0, 1) for honest work."""
    return int.from_bytes(pow_hash, "little") * difficulty / 2**256


def median(values: list[int]) -> int:
    s, n = sorted(values), len(values)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) // 2

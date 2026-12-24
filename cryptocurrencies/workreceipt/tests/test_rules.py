"""Consensus rules against real mainnet data recorded in fixtures/mainnet_window.json. Offline."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from workreceipt import chain  # noqa: E402
from workreceipt.randomx import Hasher  # noqa: E402

FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "mainnet_window.json").read_text())


class MainnetRules(unittest.TestCase):
    def test_difficulty_is_recomputed_exactly_from_the_window(self):
        hs = FIXTURE["headers"]
        n = chain.DIFFICULTY_BLOCKS
        for i in range(n, len(hs)):
            window = hs[i - n:i]
            got = chain.next_difficulty([w["timestamp"] for w in window],
                                        [int(w["cumulative_difficulty"]) for w in window])
            self.assertEqual(got, int(hs[i]["difficulty"]))

    def test_real_blocks_hash_to_their_id_and_meet_their_difficulty(self):
        by_height = {h["height"]: h for h in FIXTURE["headers"]}
        hasher, seed = Hasher(), bytes.fromhex(FIXTURE["seed_hash"])
        for height, blob in FIXTURE["blobs"].items():
            header = by_height[int(height)]
            block = chain.Block.parse(bytes.fromhex(blob))
            self.assertEqual(block.id.hex(), header["hash"])
            self.assertTrue(chain.meets(hasher.hash(seed, block.hashing_blob),
                                        int(header["difficulty"])))

    def test_a_block_with_another_nonce_carries_no_work(self):
        height, blob = next(iter(FIXTURE["blobs"].items()))
        difficulty = int({h["height"]: h for h in FIXTURE["headers"]}[int(height)]["difficulty"])
        block = chain.Block.parse(bytes.fromhex(blob))
        r = chain.Reader(block.hashing_blob)
        r.varint(), r.varint(), r.varint(), r.take(32)
        nonce_at = r.pos
        tampered = bytearray(block.hashing_blob)
        tampered[nonce_at] ^= 1
        self.assertFalse(chain.meets(Hasher().hash(bytes.fromhex(FIXTURE["seed_hash"]),
                                                   bytes(tampered)), difficulty))


if __name__ == "__main__":
    unittest.main()

"""The private chain on a machine that is busy with other things."""

import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from twominds.chain import Chain  # noqa: E402
from twominds.monero import MoneroError  # noqa: E402


class BusyNode:
    """Needs three seconds a block, and is hung up on after the 120 seconds that Rpc allows."""

    blocks = 0

    def call(self, method, amount_of_blocks, wallet_address):
        if amount_of_blocks * 3 > 120:
            raise MoneroError("generateblocks: no answer (timed out)")
        self.blocks += amount_of_blocks


class ChainTest(unittest.TestCase):
    def test_first_blocks_are_mined_on_a_busy_machine(self):
        chain = Chain.__new__(Chain)
        chain._mining, chain._miner, chain.node = threading.Lock(), "address", BusyNode()
        chain.mine(155)
        self.assertEqual(chain.node.blocks, 155)


if __name__ == "__main__":
    unittest.main()

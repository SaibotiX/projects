"""The house keeps its chain and its jar when it is closed and opened again.

Needs the Monero programs and ports 28401 to 28403, so the game must not be running.
"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from supper import hand  # noqa: E402
from supper.curve import keccak256  # noqa: E402
from supper.house import House, write_address  # noqa: E402


class Reopening(unittest.TestCase):
    def test_stakes_are_taken_and_paid_after_a_restart(self):
        address = write_address(hand.new_address()[1], keccak256)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
            for _ in range(2):
                house = House(ROOT.parent.parent / ".tools" / "monero", Path(data))
                try:
                    house.open()
                    account = house.take_stakes(3, 10**12)
                    payment = house.pay_out(account, [(address, 3 * 10**12)])
                finally:
                    house.close()
                self.assertGreaterEqual(len(payment["outputs"]), 2)
                self.assertEqual(payment["ring"], 16)


if __name__ == "__main__":
    unittest.main()

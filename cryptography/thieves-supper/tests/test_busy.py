"""The game opens on a machine that is busy with other things."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from supper import house  # noqa: E402


class BusyMachine(unittest.TestCase):
    def test_blocks_are_mined_though_each_takes_three_seconds(self):
        mined = []

        def call(port, method, **params):
            if method == "generateblocks":
                if params["amount_of_blocks"] * 3 > 120:  # what _post waits for
                    raise house.HouseError("port 28401 does not answer: timed out")
                mined.append(params["amount_of_blocks"])

        table = house.House(Path("tools"), Path("data"))
        table._jar = "address"
        with mock.patch.object(house, "_call", call):
            table._mine(95)
        self.assertEqual(sum(mined), 95)


if __name__ == "__main__":
    unittest.main()

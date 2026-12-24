import tempfile
import unittest
from pathlib import Path

from desk.cases import Cases, Empty


class Wallet:
    """Answers like monero-wallet-rpc for one address after another."""

    def __init__(self):
        self.paid = []

    def call(self, method, **asked):
        if method == "create_address":
            return {"address": "8address", "address_index": 1}
        kinds = {"in": [], "pool": []}
        for entry in self.paid:
            kinds["pool" if entry["type"] == "pool" else "in"].append(entry)
        return kinds


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.wallet = Wallet()
        self.cases = Cases(Path(self.folder.name) / "cases.json", self.wallet, 100)
        self.code = self.cases.issue()

    def test_small_payments_add_up_and_the_rest_stays(self):
        self.wallet.paid = [{"type": "in", "amount": 60}]
        with self.assertRaises(Empty):
            self.cases.open(self.code, "a" * 64)
        self.wallet.paid.append({"type": "in", "amount": 90})
        self.assertEqual(self.cases.open(self.code, "a" * 64)["left"], 0)
        self.assertEqual(self.cases.look(self.code)["over"], 50)

    def test_the_same_book_opens_again_for_nothing_also_after_a_restart(self):
        self.wallet.paid = [{"type": "in", "amount": 100}]
        self.cases.open(self.code, "a" * 64)
        again = Cases(self.cases.path, self.wallet, 100)
        self.assertEqual(again.open(self.code.lower().replace("-", " "), "a" * 64)["opened"], 1)
        with self.assertRaises(Empty):
            again.open(self.code, "b" * 64)

    def test_money_on_its_way_or_locked_opens_nothing_yet(self):
        self.wallet.paid = [{"type": "pool", "amount": 100}, {"type": "in", "amount": 100, "unlock_time": 9, "locked": True}]
        state = self.cases.look(self.code)
        self.assertEqual((state["left"], state["arriving"], state["held"]), (0, 100, 100))

    def test_an_unknown_code_opens_nothing(self):
        self.assertIsNone(self.cases.open("0000-0000-0000-0000-0000", "a" * 64))


if __name__ == "__main__":
    unittest.main()

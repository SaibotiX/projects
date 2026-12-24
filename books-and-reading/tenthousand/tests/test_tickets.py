import sys
import tempfile
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
from desk.tickets import YEAR, Tickets, standing  # noqa: E402

PRICE = 1000


def paid(amount, when, confirmed=True, held=False):
    return {"amount": amount, "timestamp": when, "confirmed": confirmed, "held": held}


class Standing(unittest.TestCase):
    def test_money_buys_time_in_proportion(self):
        self.assertEqual(standing([paid(PRICE, 100)], PRICE)["until"], 100 + YEAR)
        self.assertEqual(standing([paid(PRICE // 2, 100)], PRICE)["until"], 100 + YEAR // 2)
        self.assertEqual(standing([paid(PRICE * 3, 100)], PRICE)["until"], 100 + 3 * YEAR)

    def test_a_second_payment_is_added_and_a_late_one_starts_anew(self):
        self.assertEqual(standing([paid(PRICE, 200), paid(PRICE, 100)], PRICE)["until"], 100 + 2 * YEAR)
        self.assertEqual(standing([paid(PRICE, 100), paid(PRICE, 5 * YEAR)], PRICE)["until"], 6 * YEAR)

    def test_unconfirmed_and_held_money_does_not_count_yet(self):
        found = standing([paid(7, 100, confirmed=False), paid(9, 100, held=True)], PRICE)
        self.assertEqual((found["until"], found["arriving"], found["held"]), (0, 7, 9))


class Wallet:
    def __init__(self):
        self.made = 0

    def call(self, method, **_):
        if method == "create_address":
            self.made += 1
            return {"address": f"address{self.made}", "address_index": self.made}
        return {"in": [{"amount": PRICE, "timestamp": 50, "type": "in", "unlock_time": 0, "locked": True}]}


class Codes(unittest.TestCase):
    def test_a_ticket_is_found_again_after_a_restart_however_it_is_typed(self):
        with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
            path = Path(folder) / "tickets.json"
            code = Tickets(path, Wallet(), PRICE).issue()
            again = Tickets(path, Wallet(), PRICE)
            self.assertEqual(again.look(code.lower().replace("-", " ").replace("0", "o"))["until"], 50 + YEAR)
            self.assertIsNone(again.look("AAAA-AAAA-AAAA-AAAA-AAAA"))
            self.assertNotIn(code.replace("-", ""), path.read_text())


if __name__ == "__main__":
    unittest.main()

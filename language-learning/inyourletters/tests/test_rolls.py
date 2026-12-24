"""What a roll allows, who may open it, and what money buys."""

import tempfile
import unittest
from pathlib import Path

from desk.rolls import DAY, FREE_NAMES, KEPT_AFTER, MONTH, PAGE, Refused, Rolls, hashed

PRICE = 10**10
ROLL = "r" * 22
READER = "reader-secret-of-this-roll"


class Wallet:
    """Hands out addresses and shows the payments a test puts in."""

    def __init__(self):
        self.payments = []

    def call(self, method, **_):
        if method == "create_address":
            return {"address": "8example", "address_index": 1}
        return {"in": self.payments}


class RollTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.now = 1_000_000_000
        self.wallet = Wallet()
        self.rolls = Rolls(Path(folder.name), self.wallet, PRICE, clock=lambda: self.now)
        self.addCleanup(self.rolls.db.close)
        self.rolls.create(ROLL, hashed(READER), b"sealed title")

    def put(self, number, secret="s" * 30, page=b"x" * PAGE):
        self.rolls.put(ROLL, f"{number:022d}", secret, page)

    def refused(self, status, work, *args, **more):
        with self.assertRaises(Refused) as caught:
            work(*args, **more)
        self.assertEqual(caught.exception.status, status)

    def pay(self, amount, at=None, **more):
        self.wallet.payments.append({"amount": amount, "timestamp": at or self.now, **more})

    def test_free_roll_holds_five_names_and_money_makes_room(self):
        for number in range(FREE_NAMES):
            self.put(number)
        self.refused(402, self.put, 99)
        self.pay(PRICE)
        self.put(99)
        self.assertEqual(len(self.rolls.look(ROLL, READER)["names"]), FREE_NAMES + 1)

    def test_only_the_reading_link_opens_names(self):
        self.put(1)
        self.refused(403, self.rolls.look, ROLL, "wrong")
        self.refused(403, self.rolls.page, ROLL, f"{1:022d}", "s" * 30)
        self.assertEqual(self.rolls.page(ROLL, f"{1:022d}", READER), b"x" * PAGE)
        self.assertNotIn("names", self.rolls.door(ROLL))

    def test_a_name_is_changed_only_by_its_writer_and_removed_by_writer_or_reader(self):
        self.put(1)
        self.put(2)
        self.refused(403, self.put, 1, secret="t" * 30)
        self.refused(403, self.rolls.drop, ROLL, f"{1:022d}", "t" * 30)
        self.put(1, page=b"y" * PAGE)
        self.assertEqual(self.rolls.page(ROLL, f"{1:022d}", READER), b"y" * PAGE)
        self.rolls.drop(ROLL, f"{1:022d}", "s" * 30)
        self.rolls.drop(ROLL, f"{2:022d}", READER)
        self.assertEqual(self.rolls.look(ROLL, READER)["names"], [])

    def test_every_entry_has_the_same_size(self):
        self.refused(400, self.put, 1, page=b"x" * (PAGE - 1))

    def test_money_buys_days_in_proportion_and_late_money_counts_from_its_arrival(self):
        free = self.now + 7 * DAY
        self.pay(PRICE // 2)
        self.assertEqual(self.rolls.look(ROLL, READER)["until"], free + MONTH // 2)
        late = free + 90 * DAY
        self.pay(2 * PRICE, at=late)
        self.assertEqual(self.rolls.look(ROLL, READER)["until"], late + 2 * MONTH)

    def test_money_locked_by_its_sender_does_not_count_yet(self):
        self.pay(PRICE, unlock_time=99, locked=True)
        seen = self.rolls.look(ROLL, READER)
        self.assertEqual((seen["paid"], seen["held"]), (0, PRICE))

    def test_after_its_time_a_roll_is_read_but_takes_no_names_and_is_then_forgotten(self):
        self.put(1)
        self.now += 8 * DAY
        self.refused(402, self.put, 2)
        self.assertEqual(len(self.rolls.look(ROLL, READER)["names"]), 1)
        self.assertEqual(self.rolls.sweep(), 0)
        self.now += KEPT_AFTER
        self.assertEqual(self.rolls.sweep(), 1)
        self.refused(404, self.rolls.look, ROLL, READER)

    def test_a_flood_of_names_is_slowed(self):
        self.pay(PRICE)
        for number in range(60):
            self.put(number)
        self.refused(429, self.put, 60)
        self.now += 61
        self.put(60)


if __name__ == "__main__":
    unittest.main()

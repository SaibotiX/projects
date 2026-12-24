"""What the register does, seen from outside: no chain, no network, a clock that does not matter."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from slowlyours import rule  # noqa: E402
from slowlyours.home import Home, Refused  # noqa: E402

PERCENT = rule.WHOLE // 100


class HomeTest(unittest.TestCase):
    def setUp(self):
        self.count = 0
        self.home = Home(":memory:", self.address)
        self.mira, self.tariq, self.jonas = (self.home.add_person(n)["id"] for n in ("Mira", "Tariq", "Jonas"))

    def tearDown(self):
        self.home.db.close()

    def address(self):
        self.count += 1
        return f"address {self.count}", self.count

    def washer(self, shares=None, parts=100):
        return self.home.add_thing(self.mira, "Washer", "washer", "Bath", 40000, parts, 0, shares)

    def settle(self, who, extra=0):
        bill = self.home.make_bill(who)
        self.home.arrived(bill["subaddress"], bill["due"] + extra, 0, 0)
        self.home.arrived(bill["subaddress"], bill["due"] + extra, bill["due"] + extra, 10)
        return bill

    def balanced(self):
        books = self.home.balance()
        self.assertEqual(books["received"], books["passed_on"] + books["waiting"])

    def test_a_use_buys_a_piece_worth_what_was_paid(self):
        thing = self.washer()
        self.home.use(thing, self.tariq)
        bill = self.settle(self.tariq)
        shares = self.home.thing(thing)["shares"]
        self.assertAlmostEqual(self.home.cents(bill["due"]), 400, delta=0.01)
        self.assertAlmostEqual(shares[self.tariq] / PERCENT, 1, places=6)
        self.assertEqual(sum(shares.values()), rule.WHOLE)
        self.assertEqual(self.home.waiting(), {self.mira: bill["due"]})
        self.balanced()

    def test_nothing_moves_before_the_money_is_final(self):
        thing = self.washer()
        self.home.use(thing, self.tariq)
        bill = self.home.make_bill(self.tariq)
        self.home.arrived(bill["subaddress"], bill["due"], 0, 9)
        self.assertEqual(self.home.thing(thing)["shares"], {self.mira: rule.WHOLE})
        with self.assertRaises(Refused):
            self.home.cancel_bill(self.tariq)

    def test_owners_pay_less_and_are_paid_by_their_piece(self):
        thing = self.washer({self.mira: 60 * PERCENT, self.tariq: 40 * PERCENT})
        self.home.use(thing, self.tariq)
        self.home.use(thing, self.jonas)
        own, foreign = (self.home.tab(who)[0]["due"] for who in (self.tariq, self.jonas))
        self.assertAlmostEqual(own / foreign, 0.6, places=6)
        self.settle(self.jonas)
        waiting = self.home.waiting()
        self.assertAlmostEqual(waiting[self.mira] / foreign, 0.6, places=6)
        self.assertAlmostEqual(waiting[self.tariq] / foreign, 0.4, places=6)
        self.balanced()

    def test_sole_owner_uses_for_nothing(self):
        thing = self.washer()
        self.assertFalse(self.home.use(thing, self.mira))
        self.assertEqual(self.home.tab(self.mira), [])

    def test_paying_seldom_or_often_gives_the_same_piece(self):
        often, seldom = self.washer(), self.washer()
        for _ in range(30):
            self.home.use(often, self.tariq)
            self.settle(self.tariq)
        for _ in range(30):
            self.home.use(seldom, self.tariq)
        self.settle(self.tariq)
        a, b = (self.home.thing(t)["shares"][self.tariq] / rule.WHOLE for t in (often, seldom))
        self.assertAlmostEqual(a, b, places=6)

    def test_money_too_much_or_too_late_goes_back(self):
        thing = self.washer()
        self.home.use(thing, self.tariq)
        self.settle(self.tariq, extra=777)
        self.assertEqual(self.home.waiting()[self.tariq], 777)
        self.home.use(thing, self.jonas)
        bill = self.home.make_bill(self.jonas)
        self.home.cancel_bill(self.jonas)
        self.home.arrived(bill["subaddress"], 5000, 5000, 10)
        self.assertEqual(self.home.waiting()[self.jonas], 5000)
        self.assertEqual(len(self.home.tab(self.jonas)[0]["uses"]), 1)
        self.balanced()

    def test_a_repair_needs_the_others_and_keeps_their_worth(self):
        thing = self.washer({self.mira: 60 * PERCENT, self.jonas: 40 * PERCENT})
        self.home.propose(thing, self.tariq, "repair", 10000, "new pump")
        motion = self.home.one("SELECT id FROM motion")["id"]
        self.home.agree(motion, self.jonas)
        self.assertEqual(self.home.thing(thing)["cents"], 40000)
        self.home.agree(motion, self.mira)
        after = self.home.thing(thing)
        self.assertEqual(after["cents"], 50000)
        self.assertAlmostEqual(after["shares"][self.tariq] / PERCENT, 20, places=6)
        self.assertAlmostEqual(after["cents"] * after["shares"][self.mira] / rule.WHOLE, 24000, places=2)

    def test_a_sale_is_shared_and_ends_the_thing(self):
        thing = self.washer({self.mira: 50 * PERCENT, self.jonas: 50 * PERCENT})
        self.home.propose(thing, self.mira, "close", 10000, "sold")
        self.home.agree(self.home.one("SELECT id FROM motion")["id"], self.jonas)
        self.assertIsNone(self.home.thing(thing)["closed"])
        bill = self.home.open_bill(self.mira)
        self.home.arrived(bill["subaddress"], bill["due"], bill["due"], 10)
        self.assertIsNotNone(self.home.thing(thing)["closed"])
        self.assertAlmostEqual(self.home.cents(self.home.waiting()[self.jonas]), 5000, delta=0.01)
        with self.assertRaises(Refused):
            self.home.use(thing, self.tariq)
        self.balanced()

    def test_money_for_a_thing_that_is_gone_goes_back(self):
        thing = self.washer()
        self.home.use(thing, self.tariq)
        bill = self.home.make_bill(self.tariq)
        self.home.propose(thing, self.mira, "close", 0, "broke")
        self.home.arrived(bill["subaddress"], bill["due"], bill["due"], 10)
        self.assertEqual(self.home.waiting(), {self.tariq: bill["due"]})

    def test_small_money_waits_until_the_fee_is_worth_it(self):
        thing = self.washer({self.mira: 90 * PERCENT, self.jonas: 10 * PERCENT})
        for who in (self.mira, self.jonas):
            self.home.set_address(who, "an address")
        self.home.use(thing, self.tariq)
        due = self.settle(self.tariq)["due"]
        self.assertEqual(set(self.home.payable(lambda people: due // 100)), {self.mira, self.jonas})
        self.assertEqual(set(self.home.payable(lambda people: due // 20)), {self.mira})
        self.assertEqual(self.home.payable(lambda people: due), {})

    def test_who_moved_out_still_earns(self):
        thing = self.washer()
        self.home.set_away(self.mira, "Lisbon")
        with self.assertRaises(Refused):
            self.home.use(thing, self.mira)
        self.home.use(thing, self.tariq)
        self.settle(self.tariq)
        self.assertGreater(self.home.waiting()[self.mira], 0)


if __name__ == "__main__":
    unittest.main()

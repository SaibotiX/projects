"""The games, the lock and the limits, without any Monero program."""

import contextlib
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "deps")]
from housewins import book, games, keys, timelock  # noqa: E402

SEED = "11" * 32


class FakeWallet:
    def call(self, method, **asked):
        return {"account_index": 1, "address": "A" * 95, "count": 5, "valid": True}

    @contextlib.contextmanager
    def open(self, *_, **__):
        yield self


class Games(unittest.TestCase):
    def test_roulette_keeps_the_edge_it_states(self):
        for place in [*games.OUTSIDE, "0", "17"]:
            self.assertEqual(sum(games.roulette_gain({place: 1}, n) for n in range(37)), -1, place)

    def test_a_bet_the_house_cannot_pay_is_refused(self):
        games.check_bets({"17": 2}, 100, 100)
        for bets in ({"17": 3}, {"red": 101}, {"red": 0}, {"red": 1.5}, {"99": 1}, {}, None):
            with self.assertRaises(games.Refused):
                games.check_bets(bets, 100, 100)

    def test_blackjack(self):
        def play(cards, *moves):
            return games.blackjack(cards.split(), list(moves), 10)

        self.assertEqual(play("AS KS 9H 9D")["gain"], 15)
        self.assertEqual(play("AS KS AH KD")["gain"], 0)
        self.assertEqual(play("10S 9S AH KD")["gain"], -10)
        self.assertEqual(play("10S 6S 9H 9D KC", "hit")["how"], "bust")
        self.assertEqual(play("5S 6S 10H 6D KC KD", "double")["gain"], 20)
        self.assertFalse(play("5S 6S 10H 6D 2C", "hit")["over"])
        self.assertEqual(play("10S 9S 10H 2D 4C 3D", "stand")["gain"], 0)


class Lock(unittest.TestCase):
    def test_a_jar_opens_with_its_own_round_and_no_other(self):
        clock, spend = timelock.PracticeClock(987654321), keys.new_spend_key()
        when = 1_800_000_000
        number = clock.round_at(when)
        sealed = timelock.lock(spend, number, clock.key)
        with self.assertRaises(timelock.NotYet):
            clock.signature(number, when - 3)
        self.assertEqual(timelock.unlock(sealed, clock.signature(number, when + 3)), spend)
        self.assertNotEqual(timelock.unlock(sealed, clock.signature(number - 1, when)), spend)

    def test_the_lock_opens_with_a_real_signature_of_drand(self):
        signature = ("83ad29e4c409f9470fc2ef02f90214df49e02b441a1a241a82d622d9f608ef98"
                     "fd8b11a029f1bee9d9e83b45088abe72")
        sealed = timelock.lock(b"s" * 32, 1000000, timelock.Drand.key)
        self.assertEqual(timelock.unlock(sealed, signature), b"s" * 32)


class Evening(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, wallet = Path(folder.name), FakeWallet()
        pocket = mock.Mock(address="A" * 95, balance=0)
        self.book = book.Book(self.folder, "regtest", wallet, wallet, pocket)
        day = time.strftime("%Y-%m-%d", time.localtime(time.time() + 60 * book.DAY))
        self.made = self.book.new_jar("Lisbon", day, True)
        self.book.paper_kept(self.made["id"])

    def start(self):
        self.book.start_night(self.made["id"], book.LEAST * 10)
        night = self.book._night("waiting")
        self.book._arrive(night, book.LEAST * 10)

    def test_nothing_written_down_opens_the_jar(self):
        paper = self.book.paper(self.made["id"])
        spend = bytes(a ^ b for a, b in zip(bytes.fromhex(paper["half"]),
                                            bytes.fromhex(self.made["slip"])))
        self.assertEqual(keys.address(spend, "regtest"), paper["address"])
        for file in self.folder.rglob("*"):
            text = file.read_text()
            self.assertNotIn(spend.hex(), text)
            self.assertNotIn(self.made["slip"], text)

    def test_an_evening_can_be_checked_and_a_forged_one_is_caught(self):
        self.start()
        self.book.cut("kitchen")
        self.book.spin({"red": 5, "17": 1})
        if not self.book.deal(2)["over"]:
            with self.assertRaises(games.Refused):
                self.book.close()
            self.book.move("stand")
        with self.assertRaises(games.Refused):
            self.book.record(0)
        self.book.close()
        record = self.book.record(0)
        self.assertEqual(games.check_evening(record), [])
        self.assertEqual(record["hand"] + record["house"], 200)
        record["rounds"][0]["number"] = (record["rounds"][0]["number"] + 1) % 37
        self.assertTrue(games.check_evening(record))

    def test_one_evening_a_day_and_a_raised_limit_waits_a_week(self):
        self.start()
        self.book.close()
        with self.assertRaises(games.Refused):
            self.start()
        self.book.set_limits({"amount": 5 * book.PICO, "minutes": 20})
        limits = self.book.state()["limits"]
        self.assertEqual((limits["amount"], limits["minutes"]), (book.LIMITS["amount"], 20))
        self.book._d["ahead"] += book.COOLING + 1
        self.assertEqual(self.book.state()["limits"]["amount"], 5 * book.PICO)

    def test_the_hidden_card_is_not_told(self):
        self.start()
        for _ in range(20):
            hand = self.book.deal(2)
            if not hand["over"]:
                self.assertEqual(len(hand["dealer"]), 1)
                self.assertEqual(len(self.book.state()["nights"][-1]["deal"]["dealer"]), 1)
                self.assertNotIn(self.book._d["nights"][-1]["seed"], str(self.book.state()))
                return
        self.fail("twenty blackjacks in a row")


if __name__ == "__main__":
    unittest.main()

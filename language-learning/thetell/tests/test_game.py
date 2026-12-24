"""python3 -m unittest discover -s tests"""

import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from thetell.cards import COMPUTER, Cards, Sorry  # noqa: E402
from thetell.ear import words  # noqa: E402
from thetell.practice import load  # noqa: E402
from thetell.table import Table  # noqa: E402


class Till:
    """Stands in for the wallet: gives addresses, sends nothing."""

    made = 0

    def call(self, method, **_):
        self.made += 1
        return {"address": f"address {self.made}", "address_index": self.made}


class Deaf:
    def listen(self, text):
        return None


class TableTest(unittest.TestCase):
    def setUp(self):
        self.cards = Cards(":memory:", Till())
        self.people = [self.cards.known(self.cards.new()) for _ in range(4)]
        for number, card in enumerate(self.people):
            self.cards._move(card, 1000, "paid in", str(number))

    def table(self, travellers=(0,), purse=100):
        table = Table("en", purse, False, load("en"), self.cards, Deaf(), 0, random.Random(1))
        for number, card in enumerate(self.people):
            table.join(card, number in travellers)
        table.start(self.people[0], 0)
        return table

    def play(self, table, stamps):
        """stamps: {question: [(who, whom)]}"""
        for question in range(5):
            for card in self.people:
                table.write(card, "I come with the taxi", 0)
            for who, whom in stamps.get(question, []):
                table.stamp(self.people[who], table.seat_of(self.people[whom]), question, 1, "take")
            for card in self.people:
                table.next(card, 0)

    def balances(self):
        return [self.cards.balance(card) for card in self.people]

    def test_an_unnoticed_traveller_keeps_the_purse(self):
        self.play(self.table(), {})
        self.assertEqual(self.balances(), [1000] * 4)

    def test_the_earlier_the_stamp_the_more_coins(self):
        self.play(self.table(), {1: [(1, 0)], 3: [(2, 0)]})
        self.assertEqual(self.balances(), [920, 1060, 1020, 1000])

    def test_a_stamp_on_a_local_moves_no_coins(self):
        self.play(self.table(), {0: [(1, 2)]})
        self.assertEqual(self.balances(), [1000] * 4)

    def test_stamps_and_roles_stay_secret_until_the_end(self):
        table = self.table()
        for card in self.people:
            table.write(card, "I come with the taxi", 0)
        table.stamp(self.people[1], table.seat_of(self.people[0]), 0, 1, "take")
        seen = str(table.view(self.people[2], 0)["seats"])
        self.assertNotIn("stamp", seen)
        self.assertNotIn("traveller", seen)

    def test_one_stamp_only_and_never_on_yourself(self):
        table = self.table()
        for card in self.people:
            table.write(card, "I come with the taxi", 0)
        with self.assertRaises(Sorry):
            table.stamp(self.people[1], table.seat_of(self.people[1]), 0, 1, "take")
        table.stamp(self.people[1], table.seat_of(self.people[0]), 0, 1, "take")
        with self.assertRaises(Sorry):
            table.stamp(self.people[1], table.seat_of(self.people[2]), 0, 1, "take")

    def test_a_word_that_told_is_kept_in_the_book(self):
        self.play(self.table(), {2: [(1, 0)]})
        book = self.cards.book(self.people[0])
        self.assertEqual(book["evenings"][0]["lasted"], 2)
        self.assertEqual((book["tells"][0]["place"], book["tells"][0]["instead"]), (1, "take"))

    def test_standing_up_gives_the_purse_back(self):
        table = Table("en", 100, False, load("en"), self.cards, Deaf(), 0)
        table.join(self.people[0], True)
        self.assertEqual(self.cards.balance(self.people[0]), 900)
        table.leave(self.people[0])
        self.assertEqual(self.cards.balance(self.people[0]), 1000)

    def test_silent_people_do_not_stop_the_game(self):
        table = self.table()
        for step in range(1, 11):
            table.tick(step * 1000)
        self.assertEqual(table.phase, "open")

    def test_computers_fill_the_chairs_and_one_of_them_travels(self):
        self.cards._move(COMPUTER, 100, "paid in", "x")
        table = Table("en", 100, False, load("en"), self.cards, Deaf(), 0)
        table.join(self.people[0], False)
        table.start(self.people[0], 0)
        self.assertEqual([s.traveller for s in table.seats if s.card is None].count(True), 1)


class PracticeTest(unittest.TestCase):
    def test_every_language_has_enough_lines_and_each_slip_marks_a_word(self):
        for language in ("en", "de", "it", "es"):
            questions = load(language)
            self.assertGreaterEqual(len(questions), 10)
            for question in questions:
                self.assertEqual((len(question.local), len(question.learner)), (3, 2))
                for slip in question.learner:
                    self.assertLess(slip.place, len(words(slip.text)))


if __name__ == "__main__":
    unittest.main()

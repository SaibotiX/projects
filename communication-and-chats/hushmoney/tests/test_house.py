"""The rules of the house, with a clock and coins that exist only in the test."""

import json
import unittest

from hushmoney.house import HALF, LISTENING, VERDICT, Stairwell
from hushmoney.neighbours import NEEDED, Neighbours
from hushmoney.purse import COIN, COMPUTER, OUTSIDE, Purse, Sorry
from hushmoney.store import Store

NOW = 1_800_000_000.0
HOUR = 3600


class House(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.purse = Purse(self.store, None)
        self.stairs = Stairwell(self.store, self.purse)
        self.house, self.codes = self.stairs.build("Test", 6, 10)
        self.keys = [self.stairs.enter(code)[0] for code in self.codes]
        self.flats = [self.stairs.flat(key) for key in self.keys]
        for flat in self.flats:
            self.purse.move(OUTSIDE, flat["id"], 100 * COIN, "paid in", "start", NOW)
        self.party = {"who": "Lena", "title": "Party", "starts": NOW + 48 * HOUR,
                      "ends": NOW + 53 * HOUR, "answers_by": NOW + 24 * HOUR}

    def coins(self):
        return [self.purse.balance(flat["id"]) / COIN for flat in self.flats]

    def see(self, number, now):
        flat = self.flats[number]
        return self.stairs.view(flat, now)["notices"][0]

    def agreed(self, *answers):
        made = self.stairs.announce(self.flats[0], self.party, NOW)
        for flat, coins in zip(self.flats[1:], answers):
            self.stairs.answer(flat, made, coins, NOW)
        self.stairs.tick(self.house, self.party["answers_by"])
        if self.see(0, NOW)["state"] == "asked":
            self.stairs.agree(self.flats[0], made, NOW + 25 * HOUR)
        return made

    def test_the_house_names_one_sum_and_everybody_gets_their_own_price(self):
        self.agreed(6, 0, 3, 4)
        self.assertEqual(self.see(0, NOW + 25 * HOUR)["price"], 13)
        self.assertEqual(self.coins()[0], 74)
        self.stairs.tick(self.house, self.party["ends"] + LISTENING)
        self.assertEqual(self.coins(), [87, 106, 100, 103, 104, 100])

    def test_the_author_sees_the_same_whoever_answered_what_until_answers_close(self):
        made = self.stairs.announce(self.flats[0], self.party, NOW)
        before = json.dumps(self.see(0, NOW))
        self.stairs.answer(self.flats[1], made, 7, NOW)
        self.assertEqual(json.dumps(self.see(0, NOW)), before)
        neighbour = self.see(2, NOW)
        self.assertIsNone(neighbour["answer"])

    def test_two_answers_are_too_few_for_a_sum(self):
        self.agreed(6, 2)
        seen = self.see(0, NOW + 25 * HOUR)
        self.assertEqual((seen["state"], seen["why"]), ("over", "too few answers"))
        self.assertNotIn("price", seen)

    def test_no_agreement_costs_nothing(self):
        made = self.stairs.announce(self.flats[0], self.party, NOW)
        for flat in self.flats[1:]:
            self.stairs.answer(flat, made, 10, NOW)
        self.stairs.tick(self.house, self.party["starts"])
        self.assertEqual(self.see(0, NOW + 48 * HOUR)["why"], "no agreement")
        self.assertEqual(self.coins(), [100] * 6)

    def test_the_meter_needs_two_flats_and_pays_all_of_them_alike(self):
        made = self.agreed(10, 10, 5, 0, 0)
        end = self.party["ends"]
        with self.assertRaises(Sorry):
            self.stairs.hear(self.flats[1], made, end - 1)
        self.stairs.hear(self.flats[1], made, end)
        self.stairs.hear(self.flats[1], made, end + 5)
        self.assertEqual(self.see(0, end + 5)["overtime"], 0)
        self.assertTrue(self.see(0, end + 5)["someone"])
        self.stairs.hear(self.flats[4], made, end + 9)
        self.stairs.hear(self.flats[5], made, end + 9)
        self.assertEqual(self.see(0, end + 9)["overtime"], 2.5)
        self.stairs.hear(self.flats[2], made, end + HALF)
        self.stairs.hear(self.flats[3], made, end + HALF)
        self.assertEqual(self.see(0, end + HALF)["overtime"], 7.5)
        self.stairs.tick(self.house, end + LISTENING)
        self.assertEqual(self.coins(), [67.5, 111.5, 111.5, 106.5, 101.5, 101.5])

    def test_calling_off_returns_everything(self):
        made = self.agreed(6, 0, 3)
        self.stairs.call_off(self.flats[0], made, NOW + 30 * HOUR)
        self.assertEqual(self.coins(), [100] * 6)

    def test_quiet_pays_those_who_promised(self):
        made = self.stairs.wish(self.flats[0], {**self.party, "coins": 6}, NOW)
        self.assertEqual(self.see(1, NOW)["who"], "")
        for flat in self.flats[1:4]:
            self.stairs.answer(flat, made, 1, NOW)
        self.stairs.tick(self.house, self.party["starts"])
        self.stairs.tick(self.house, self.party["ends"] + VERDICT)
        self.assertEqual(self.coins(), [94, 102, 102, 102, 100, 100])

    def test_broken_quiet_goes_to_the_next_one_who_asks_and_not_back(self):
        made = self.stairs.wish(self.flats[0], {**self.party, "coins": 6}, NOW)
        self.stairs.answer(self.flats[1], made, 1, NOW)
        self.stairs.tick(self.house, self.party["starts"])
        self.stairs.verdict(self.flats[0], made, False, self.party["ends"])
        self.assertEqual(self.coins(), [94, 100, 100, 100, 100, 100])
        later = {"title": "Exam", "starts": NOW + 90 * HOUR, "ends": NOW + 95 * HOUR, "coins": 1}
        self.stairs.wish(self.flats[2], later, NOW + 60 * HOUR)
        self.assertEqual(self.stairs.view(self.flats[3], NOW)["notices"][1]["coins"], 7)

    def test_a_slip_opens_one_door_once(self):
        with self.assertRaises(Sorry):
            self.stairs.enter(self.codes[0])

    def test_answers_are_erased_afterwards(self):
        self.agreed(6, 0, 3)
        self.stairs.tick(self.house, self.party["ends"] + LISTENING)
        self.assertEqual(self.store.row("SELECT count(*) FROM answers")[0], 0)

    def test_the_trial_house_plays_a_whole_night(self):
        self.purse.move(OUTSIDE, COMPUTER, NEEDED, "paid in", "start", NOW)
        neighbours = Neighbours(self.store, self.purse, self.stairs)
        slip, _ = neighbours.move_in(NOW)
        me = self.stairs.flat(self.stairs.enter(slip)[0])
        party = next(n for n in self.stairs.view(me, NOW)["notices"] if n["title"] == "I turn 30!")
        self.stairs.answer(me, party["id"], 5, NOW)
        moments = (party["answers_by"], party["starts"], party["ends"], party["ends"] + LISTENING)
        for moment in moments:
            for _ in range(2):
                self.stairs.tick(me["house"], moment)
                neighbours.act(me["house"], moment)
            if moment == party["ends"]:
                self.stairs.hear(me, party["id"], moment)
        self.assertGreater(self.purse.balance(me["id"]), 5 * COIN)
        total = self.store.row("SELECT sum(amount) FROM moves")[0]
        self.assertEqual(total, 0)


if __name__ == "__main__":
    unittest.main()

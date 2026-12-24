"""The rules, played by hands that decide what the test tells them to."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from supper import hand  # noqa: E402
from supper.table import COIN, Refused, Table  # noqa: E402


class Player:
    def __init__(self, table, name):
        self.secret, self.table = hand.new_key(), table
        self.key, self.address = hand.public(self.secret), hand.new_address()[1]
        self.seat = table.sit(name, self.key, self.address)
        self.loot = []

    def seal(self, take, note=""):
        table = self.table
        address = hand.new_address()[1] if take else None
        self.loot += [address] if take else []
        shared = hand.shared_secrets(self.secret, table.ring)
        context = hand.round_context(table.evening, table.round, table.attempt, table.ring)
        self.slip = hand.write_slip(self.secret, shared, table.ring, context, address, note)
        table.lay_seal(self.seat, table.attempt, hand.seal(self.slip, bytes(32)))

    def show(self, number=None):
        number = self.table.round if number is None else number
        self.table.show(self.seat, hand.show_mark(self.secret, self.table.evening, number), self.table.now)


class Evening(unittest.TestCase):
    def setUp(self):
        self.table = Table("ABCDE", 10)
        self.table.now = 0
        self.players = [Player(self.table, name) for name in ("Ann", "Bo", "Cy", "Di")]
        self.table.start(self.players[0].seat, 0)

    def later(self, seconds=100):
        self.table.now += seconds
        self.table.tick(self.table.now)

    def night(self, *thieves, note=None, silent=()):
        """One dark phase in which the given players reach for the purse."""
        self.assertEqual(self.table.phase, "dark")
        self.later()
        while self.table.phase == "sealing":
            for number, player in enumerate(self.players):
                if number not in silent and player.seat.present:
                    player.seal(number in thieves, note if number == 0 and note else "")
            self.later(100 if silent else 1)
            silent = ()
        for player in self.players:
            if not player.seat.present:
                continue
            self.table.lay_slip(player.seat, self.table.attempt, player.slip, bytes(32))
        self.later(1)

    def accuse(self, *votes):
        for player, vote in zip(self.players, votes):
            self.table.point(player.seat, vote)
        self.later()

    def finish(self):
        while self.table.phase != "settling":
            if self.table.phase == "dark":
                self.night()
            self.later()
        owed = self.table.payouts()
        self.assertEqual(sum(amount for _, amount in owed), 40 * COIN)
        return [round(sum(a for address, a in owed if address in (p.address, *p.loot)) / COIN, 2)
                for p in self.players]

    def said(self, kind):
        return [line["text"] for line in self.table.talk if line.get("kind") == kind]

    def test_an_honest_evening_returns_every_stake(self):
        self.assertEqual(self.finish(), [10, 10, 10, 10])

    def test_a_thief_nobody_finds_keeps_the_purse_and_a_share(self):
        self.night(2)
        self.assertEqual(self.table.phase, "talk")
        self.assertNotIn("Cy", str(self.said("theft")))
        self.accuse(1, 0, 0, 1)  # a tie
        self.assertEqual(self.finish(), [8, 8, 16, 8])

    def test_a_thief_who_is_searched_loses_loot_and_share(self):
        self.night(2)
        self.accuse(2, 2, 0, 2)
        self.players[2].show()
        self.assertEqual(self.finish(), [13.33, 13.33, 0, 13.33])

    def test_a_later_search_also_solves_an_earlier_theft(self):
        self.night(2)
        self.accuse(-1, -1, -1, -1)
        self.later()
        self.night(2)
        self.assertIn("same hand as in round 1", self.said("theft")[-1])
        self.accuse(2, 2, 0, 2)
        self.players[2].show()
        self.assertEqual(self.finish()[2], 0)

    def test_someone_searched_and_clean_is_recognised_when_stealing_later(self):
        self.night(2)
        self.accuse(1, 0, 1, 1)
        self.players[1].show()
        self.assertIn("Bo is clean", self.said("clean")[0])
        self.later()
        self.night(1)
        self.assertIn("Bo", self.said("caught")[0])
        self.assertEqual(self.finish()[1], 0)

    def test_two_hands_meet_and_the_purse_joins_the_next(self):
        self.night(1, 3)
        self.assertEqual((self.table.loot, self.table.purse), ([], 8 * COIN))
        self.later()
        self.assertEqual(self.table.purse, 16 * COIN)

    def test_refusing_a_search_does_not_save_the_loot(self):
        self.night(2)
        self.accuse(2, 2, 0, 2)
        self.later()
        self.assertEqual(self.finish()[2], 0)

    def test_nobody_can_show_the_mark_of_someone_else(self):
        self.night(2)
        self.accuse(2, 2, 0, 2)
        forged = hand.show_mark(self.players[0].secret, self.table.evening, self.table.round)
        self.table.show(self.players[2].seat, forged, self.table.now)
        self.assertEqual(self.table.phase, "search")

    def test_an_unsigned_note_is_read_without_its_writer(self):
        self.night(note="It was the soup, süß.")
        self.assertEqual(self.said("note"), ["It was the soup, süß."])

    def test_a_player_who_vanishes_in_the_dark_does_not_stop_the_round(self):
        self.night(2, silent=(3,))
        self.assertIn("Di", self.said("away")[0])
        self.assertEqual(self.table.phase, "talk")

    def test_the_mark_of_a_thief_can_be_proven_after_supper(self):
        self.night(2)
        self.accuse(-1, -1, -1, -1)
        self.finish()
        self.table.paid({})
        self.players[2].show(hand.CONFESSION)
        self.assertIn("Cy proves it: the hand in round 1", self.said("confess")[0])

    def test_nobody_joins_or_votes_at_the_wrong_time(self):
        with self.assertRaises(Refused):
            Player(self.table, "Eve")
        with self.assertRaises(Refused):
            self.table.point(self.players[0].seat, 1)


if __name__ == "__main__":
    unittest.main()

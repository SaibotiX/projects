"""What the rooms promise the people in them."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from twominds.rooms import Refused, Rooms  # noqa: E402

PURSE = 10**12


class RoomTest(unittest.TestCase):
    def setUp(self):
        self.time = 1000.0
        self.rooms = Rooms(":memory:", lambda: self.time)
        self.room, self.asker = self.ask()

    def ask(self, **changes):
        wish = {"question": "Stay or go?", "a": "Stay", "b": "Go", "start": 50, "hours": 1,
                "purse": PURSE, "listed": True} | changes
        made = self.rooms.ask(wish, lambda room: (1, "address"), 5)
        self.rooms.received(made["id"], PURSE + 5)
        self.rooms.open(made["id"], "proof")
        return made["id"], made["key"]

    def guest(self, text="A reason.", side="a"):
        key = self.rooms.join(self.room)["key"]
        return key, self.rooms.say(self.room, key, text, side)

    def mine(self, key):
        return self.rooms.view(self.room, key)["me"]

    def test_purse_is_split_by_steps_moved_in_either_direction(self):
        (ann, one), (ben, two) = self.guest(), self.guest(side="b")
        self.rooms.move(self.room, self.asker, 40, one)
        self.rooms.move(self.room, self.asker, 70, two)
        self.rooms.close(self.room, self.asker, "b", "Ben was right.", None)
        self.assertEqual(self.mine(ann)["share"], PURSE // 4)
        self.assertEqual(self.mine(ben)["share"], PURSE - PURSE // 4)

    def test_asker_who_was_not_moved_must_still_give_the_purse_away(self):
        ann, _ = self.guest()
        with self.assertRaises(Refused):
            self.rooms.close(self.room, self.asker, "a", "", None)
        self.rooms.close(self.room, self.asker, "a", "", self.mine(ann)["id"])
        self.assertEqual(self.mine(ann)["share"], PURSE)
        self.assertEqual(self.mine(self.asker)["share"], 0)

    def test_striking_everybody_does_not_bring_the_purse_back(self):
        ann, said = self.guest()
        self.rooms.move(self.room, self.asker, 40, said)
        self.rooms.strike(self.room, self.asker, said)
        self.rooms.put_out(self.room, self.asker, self.mine(ann)["id"])
        self.time += 3601
        self.rooms.close_late()
        self.assertEqual(self.mine(ann)["share"], PURSE)

    def test_struck_message_earns_nothing_and_its_steps_can_be_earned_again(self):
        (ann, lie), (ben, truth) = self.guest(), self.guest()
        self.rooms.move(self.room, self.asker, 100, lie)
        self.rooms.move(self.room, self.asker, 0, lie)
        self.assertEqual(self.rooms.view(self.room)["steps_paid"], 100)
        self.rooms.strike(self.room, self.asker, lie)
        self.assertEqual(self.rooms.move(self.room, self.asker, 30, truth)["steps"], 30)
        self.rooms.close(self.room, self.asker, "a", "", None)
        self.assertEqual(self.mine(ann)["share"], 0)
        self.assertEqual(self.mine(ben)["share"], PURSE)

    def test_purse_comes_back_only_if_nobody_wrote(self):
        self.time += 3601
        self.assertEqual(self.rooms.close_late(), [self.room])
        self.assertEqual(self.mine(self.asker)["share"], PURSE)

    def test_leaving_takes_the_words_and_keeps_the_earnings(self):
        ann, said = self.guest("My name is on this.")
        self.rooms.move(self.room, self.asker, 40, said)
        self.rooms.leave(self.room, ann)
        self.assertNotIn("My name is on this.", str(self.rooms.view(self.room)))
        self.rooms.close(self.room, self.asker, "a", "", None)
        self.assertEqual(self.mine(ann)["share"], PURSE)

    def test_person_put_out_cannot_write_again(self):
        ann, _ = self.guest()
        self.rooms.put_out(self.room, self.asker, self.mine(ann)["id"])
        self.time += 60
        with self.assertRaises(Refused):
            self.rooms.say(self.room, ann, "Once more.", "a")

    def test_guest_cannot_move_the_needle(self):
        ann, said = self.guest()
        with self.assertRaises(Refused):
            self.rooms.move(self.room, ann, 0, said)

    def test_question_about_ending_a_life_gets_help_and_no_room(self):
        with self.assertRaisesRegex(Refused, "helpline"):
            self.ask(question="Should I kill myself?")


if __name__ == "__main__":
    unittest.main()

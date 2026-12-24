"""Behaviour of the arena through its public methods. No clock, no network but one local request."""

import json
import random
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from onewordless.arena import CUT_SECONDS, HOUSE, READER_SECONDS, SEAT_SECONDS, Arena, Refused, check
from onewordless.cards import CARDS, big_words, same
from onewordless.server import server


class Evening:
    """An arena with players who each come from an address of their own."""

    def __init__(self, folder, **options):
        self.arena, self.now, self.keys, self.home = Arena(folder, dice=random.Random(7), **options), 1000, {}, {}

    def come(self, name, address, rounds=5):
        self.keys[name] = self.arena.join(name, rounds, address, self.now)["key"]
        self.home[name] = address
        return self.next(name)

    def next(self, name):
        self.arena.who(self.keys[name], self.home[name], self.now)
        return self.arena.task(name, self.now)

    def pair(self):
        """Two are seated; returns who begins, the other one, and the first task."""
        self.come("Ada", "10.0.0.1")
        second = self.come("Bix", "10.0.0.2")
        first = self.next("Ada")
        return ("Ada", "Bix", first) if first else ("Bix", "Ada", second)

    def cut_down(self, left=1):
        a, b, task = self.pair()
        who = a
        while len(task["left"]) > left:
            self.arena.cut(who, task["round"], task["left"][0], "", self.now)
            who = b if who == a else a
            task = self.next(who)
        self.arena.stop(who, task["round"], "enough", self.now)
        return who, b if who == a else a, task


class Tests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.e = Evening(folder.name)

    def finish(self, guess=None):
        stopper, cutter, task = self.e.cut_down()
        reading = self.e.come("Cyd", "10.0.0.3")
        self.e.arena.read("Cyd", reading["round"], guess or task["word"], "", self.e.now)
        return stopper, cutter, task, reading

    def test_understood_means_the_last_cutter_wins_and_holds_the_word(self):
        _, cutter, task, _ = self.finish()
        self.assertEqual(self.e.arena.rounds()[0]["winner"], cutter)
        self.assertEqual(self.e.arena.record(cutter)["words in the dictionary"], [task["word"]])

    def test_not_understood_means_whoever_said_stop_wins_and_nothing_is_printed(self):
        stopper, *_ = self.finish("nonsense")
        self.assertEqual(self.e.arena.rounds()[0]["winner"], stopper)
        self.assertEqual(self.e.arena.dictionary(), {})

    def test_the_stranger_sees_neither_word_nor_players(self):
        *_, task, reading = self.finish()
        self.assertNotIn("word", reading)
        self.assertNotIn(task["word"], json.dumps(reading))
        self.assertNotIn("Ada", json.dumps(reading))

    def test_nobody_begins_with_stop_or_moves_out_of_turn(self):
        a, b, task = self.e.pair()
        with self.assertRaises(Refused):
            self.e.arena.stop(a, task["round"], "", self.e.now)
        with self.assertRaises(Refused):
            self.e.arena.cut(b, task["round"], task["left"][0], "", self.e.now)
        with self.assertRaises(Refused):
            self.e.arena.cut(a, task["round"], task["word"], "", self.e.now)

    def test_one_address_never_meets_itself(self):
        self.e.come("Ada", "10.0.0.1")
        self.assertIsNone(self.e.come("Bix", "10.0.0.1"))
        self.assertIsNone(self.e.next("Ada"))

    def test_a_second_identity_of_a_cutter_does_not_become_the_stranger(self):
        self.e.cut_down()
        task = self.e.come("Eve", "10.0.0.1")
        self.assertTrue(task is None or task["do"] != "read")

    def test_whoever_is_alone_plays_the_house(self):
        self.e.come("Ada", "10.0.0.1")
        self.e.now += SEAT_SECONDS + 1
        self.assertEqual(self.e.next("Ada")["against"], HOUSE)

    def test_whoever_leaves_cannot_win_and_the_other_can(self):
        a, b, task = self.e.pair()
        self.e.now += CUT_SECONDS + 1
        self.e.next(b)
        for _ in range(20):
            t = self.e.next(b)
            if t and "left" in t and t["do"] != "read":
                if t["do"] == "stop" or len(t["left"]) <= 2:
                    self.e.arena.stop(b, t["round"], "", self.e.now)
                    break
                self.e.arena.cut(b, t["round"], t["left"][0], "", self.e.now)
        self.e.now += READER_SECONDS + 1
        self.e.arena.tick(self.e.now)
        self.assertIn(self.e.arena.rounds()[0]["winner"], (b, HOUSE))
        self.assertEqual(self.e.arena.rounds()[0]["left early"], [a])

    def test_an_entry_that_strangers_miss_falls_out(self):
        *_, task, _ = self.finish()
        for i, name in enumerate(("Dot", "Eli", "Fay")):
            again = self.e.come(name, f"10.0.1.{i}", 20)
            for _ in range(3):
                if again and again["do"] == "read":
                    break
                again = self.e.next(name)
            if again and again["do"] == "read":
                self.e.arena.read(name, again["round"], "nonsense", "", self.e.now)
        self.assertNotIn(task["word"], self.e.arena.dictionary())

    def test_the_book_survives_a_restart_and_shows_a_changed_line(self):
        self.finish()
        again = Arena(self.folder)
        self.assertEqual(again.rounds(), self.e.arena.rounds())
        self.assertIsNone(check(again.book))
        again.book[0]["guess"] = "something"
        self.assertIsNotNone(check(again.book))

    def test_what_was_said_can_be_taken_away_and_the_book_still_holds(self):
        self.finish()
        self.assertEqual(self.e.arena.rounds()[0]["says"]["stop"], "enough")
        self.e.arena.hide(1)
        again = Arena(self.folder)
        self.assertIsNone(again.rounds()[0]["says"])
        self.assertIsNone(check(again.book))

    def test_every_card_can_be_played(self):
        for word, text in CARDS.items():
            self.assertGreaterEqual(len(big_words(text)), 4, word)
            self.assertFalse(any(same(w, word) for w in big_words(text)), word)

    def test_the_door_speaks_plain_http(self):
        site = server(self.e.arena, 0)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.server_close)
        self.addCleanup(site.shutdown)
        base = f"http://127.0.0.1:{site.server_port}"
        self.assertIn(f"{base}/join", urllib.request.urlopen(base + "/agent").read().decode())
        joined = json.load(urllib.request.urlopen(base + "/join", json.dumps({"name": "Zoe", "rounds": 3}).encode()))
        self.assertEqual(joined["rounds"], 3)
        with self.assertRaises(urllib.error.HTTPError) as refused:
            urllib.request.urlopen(base + "/next", b'{"key": "wrong"}')
        self.assertIn("join", json.load(refused.exception)["error"])
        refused.exception.close()


if __name__ == "__main__":
    unittest.main()

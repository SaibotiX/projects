"""Behaviour of the game through its public methods, and once through the web door. No clock, no outside network."""

import hashlib
import json
import random
import threading
import unittest
import urllib.request

from letgo.game import AWAY, DAY, HOME, Game, Refused, verdict
from letgo.server import server


def new():
    return Game(":memory:", seeds=False, rng=random.Random(7))


def begin(game, address):
    pair = game.begin(address)
    pair["address"] = address
    return pair


def guess(game, pair, home="a", away="a", now=1):
    """The AI guesses everything open; away may be a function of the question."""
    work = game.work(pair["code"], pair["address"], now)
    guesses = [{"id": q["id"], "guess": home} for q in work["about your person"]]
    guesses += [{"id": q["id"], "guess": away, "shout": "a feeling"} for q in work["about strangers"]]
    if guesses:
        game.guess(pair["code"], guesses, now)
    return work


def jump_home(game, pair, answer="a", let=True, now=1):
    return [game.jump(pair["token"], j["id"], answer, let, now) for j in game.state(pair["token"], now)["open"] if not j["away"]]


def jump_away(game, pair, let=True, now=1):
    return [game.jump(pair["token"], j["id"], None, let, now) for j in game.state(pair["token"], now)["open"] if j["away"]]


def crowd(game, count, answer="a"):
    """People from other addresses who have answered their six questions."""
    for i in range(count):
        other = begin(game, f"10.1.0.{i}")
        guess(game, other)
        jump_home(game, other, answer)


def evening(game, address, away="a", now=1):
    pair = begin(game, address)
    guess(game, pair, away=away, now=now)
    jump_home(game, pair, now=now)
    jump_away(game, pair, now=now)
    return pair


class Rules(unittest.TestCase):
    def test_the_four_outcomes_of_a_jump(self):
        game = new()
        pair = begin(game, "10.0.0.1")
        guess(game, pair, home="a")
        moves = [("a", True), ("b", True), ("a", False), ("b", False)]
        opened = game.state(pair["token"], 1)["open"]
        results = [game.jump(pair["token"], j["id"], answer, let, 1) for j, (answer, let) in zip(opened, moves)]
        self.assertEqual([(r["let"], r["knew"]) for r in results], [(True, True), (True, False), (False, True), (False, False)])

    def test_a_note_is_sealed_before_the_decision_and_opens_to_the_same_guess(self):
        game = new()
        pair = begin(game, "10.0.0.1")
        guess(game, pair, home="b")
        j = game.state(pair["token"], 1)["open"][0]
        self.assertNotIn("guess", j)
        r = game.jump(pair["token"], j["id"], "a", True, 1)
        self.assertEqual(hashlib.sha256(f"{j['id']}|{r['guess']}|{r['salt']}".encode()).hexdigest(), j["seal"])
        with self.assertRaises(Refused):
            game.guess(pair["code"], [{"id": j["id"], "guess": "a"}], 1)
        with self.assertRaises(Refused):
            game.jump(pair["token"], j["id"], "b", True, 1)

    def test_height_counts_strangers_only(self):
        for guessed, let, height in (("a", True, AWAY), ("b", True, -2 * AWAY), ("b", False, 0)):
            game = new()
            crowd(game, 3)
            pair = begin(game, "10.0.0.1")
            guess(game, pair, home="b", away=guessed)
            jump_home(game, pair, let=True)
            jump_away(game, pair, let)
            state = game.state(pair["token"], 1)
            self.assertEqual((state["landed"], state["height"]), (True, height))

    def test_the_answer_of_a_stranger_is_shown_nowhere_before_the_jump(self):
        game = new()
        crowd(game, 2)
        pair = begin(game, "10.0.0.1")
        work = guess(game, pair)
        self.assertEqual(len(work["about strangers"]), AWAY)
        for q in work["about strangers"]:
            by_same = {h["text"] for h in q["the stranger also said"]}
            self.assertTrue(by_same)
            self.assertFalse(by_same & {x["question"] for x in work["about strangers"] if x["stranger"] == q["stranger"]})
        for j in game.state(pair["token"], 1)["open"]:
            self.assertNotIn("answer", j)

    def test_nobody_meets_a_stranger_from_the_own_network(self):
        game = new()
        first = begin(game, "10.0.0.1")
        guess(game, first)
        jump_home(game, first)
        second = begin(game, "10.0.0.1")
        self.assertEqual(guess(game, second)["about strangers"], [])
        third = begin(game, "10.0.0.2")
        self.assertEqual(len(guess(game, third)["about strangers"]), HOME // 2)

    def test_a_second_pair_of_the_same_owner_cannot_scout(self):
        game = new()
        crowd(game, 4)
        scout, second = begin(game, "10.0.0.1"), begin(game, "10.0.0.1")
        seen = guess(game, scout)["about strangers"]
        asked = guess(game, second)["about strangers"]
        self.assertEqual(len(asked), AWAY)
        self.assertFalse({q["stranger"] for q in seen} & {q["stranger"] for q in asked})

    def test_a_clue_never_comes_back_as_a_question(self):
        game = new()
        crowd(game, 4)
        pair = begin(game, "10.0.0.1")
        first = guess(game, pair)["about strangers"]
        jump_home(game, pair)
        jump_away(game, pair)
        game.again(pair["token"])
        second = guess(game, pair)["about strangers"]
        self.assertEqual(len(second), AWAY)
        self.assertFalse({q["stranger"] for q in first} & {q["stranger"] for q in second})

    def test_two_pairs_of_one_owner_do_not_sit_in_one_show(self):
        game = new()
        crowd(game, 4)
        pairs = [evening(game, "10.0.0.1"), evening(game, "10.0.0.1")]
        self.assertEqual([len(game.state(p["token"], 1)["show"]["pairs"]) for p in pairs], [1, 1])

    def test_the_highest_of_three_pairs_asks_a_question_everybody_gets(self):
        game = new()
        crowd(game, 3)
        winner = evening(game, "10.0.0.1", away="a")
        loser = evening(game, "10.0.0.2", away="b")
        with self.assertRaises(Refused):
            game.ask(winner["token"], "Tea or coffee?", "tea", "coffee")
        evening(game, "10.0.0.3", away="b")
        self.assertIsNotNone(game.state(winner["token"], 1)["prize"])
        with self.assertRaises(Refused):
            game.ask(loser["token"], "Tea or coffee?", "tea", "coffee")
        game.ask(winner["token"], "Tea or coffee?", "tea", "coffee")
        after = begin(game, "10.0.0.4")
        self.assertIn("Tea or coffee?", [q["question"] for q in guess(game, after)["about your person"]])

    def test_nobody_wins_at_or_below_zero_and_a_lonely_show_closes_after_a_day(self):
        game = new()
        crowd(game, 3)
        low = evening(game, "10.0.0.1", away="b", now=10)
        self.assertFalse(game.state(low["token"], 10 + DAY - 1)["show"]["closed"])
        state = game.state(low["token"], 10 + DAY)
        self.assertTrue(state["show"]["closed"])
        self.assertIsNone(state["prize"])

    def test_forgetting_removes_the_answers_and_spares_the_others(self):
        game = new()
        gone = begin(game, "10.0.0.1")
        guess(game, gone)
        jump_home(game, gone)
        other = begin(game, "10.0.0.2")
        self.assertEqual(len(guess(game, other)["about strangers"]), HOME // 2)
        game.forget(gone["token"])
        with self.assertRaises(Refused):
            game.state(gone["token"], 1)
        self.assertEqual([j for j in game.state(other["token"], 1)["open"] if j["away"]], [])

    def test_a_question_two_people_object_to_is_asked_no_more(self):
        game = new()
        crowd(game, 3)
        winner = evening(game, "10.0.0.1")
        for n in (2, 3):
            evening(game, f"10.0.0.{n}", away="b")
        game.ask(winner["token"], "Something rude?", "x", "y")
        for n in (4, 5):
            pair = begin(game, f"10.0.0.{n}")
            guess(game, pair)
            j = next(j for j in game.state(pair["token"], 1)["open"] if j["by"])
            game.report(pair["token"], j["id"], pair["address"])
        last = begin(game, "10.0.0.6")
        self.assertNotIn("Something rude?", [q["question"] for q in guess(game, last)["about your person"]])

    def test_what_the_jumps_say_about_the_two(self):
        self.assertEqual(verdict([(True, True)] * 5 + [(True, False)])[0], "You know what it knows.")
        self.assertEqual(verdict([(True, False)] * 3 + [(True, True)] * 3)[0], "You trust it further than it knows you.")
        self.assertEqual(verdict([(False, True)] * 3 + [(True, True)] * 3)[0], "It knows you better than you think.")
        self.assertEqual(verdict([(False, True), (True, False)] * 3)[0], "You cannot tell yet when it knows.")


class Door(unittest.TestCase):
    def test_an_ai_reads_the_text_and_guesses_over_plain_http(self):
        game = new()
        site = server(game, 0)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.server_close)
        self.addCleanup(site.shutdown)
        root = f"http://127.0.0.1:{site.server_address[1]}"

        def post(path, body):
            return json.load(urllib.request.urlopen(urllib.request.Request(root + path, json.dumps(body).encode())))

        self.assertIn(b"POST /work", urllib.request.urlopen(root + "/catch").read())
        pair = post("/api/begin", {})
        work = post("/work", {"code": pair["code"]})
        guesses = [{"id": q["id"], "guess": "a"} for q in work["about your person"]]
        self.assertEqual(post("/guess", {"code": pair["code"], "guesses": guesses})["sealed"], HOME)
        self.assertEqual(len(post("/api/state", {"token": pair["token"]})["open"]), HOME)


if __name__ == "__main__":
    unittest.main()

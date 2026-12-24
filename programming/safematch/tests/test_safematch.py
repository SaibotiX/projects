"""Behaviour of safematch through its public interfaces: the list maker, the site and the replay."""

import collections
import itertools
import json
import os
import random
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from safematch import automata, ed25519, syntax  # noqa: E402
from safematch.ledger import replay, sha256, solve_message  # noqa: E402
from safematch.site import Site  # noqa: E402
from safematch.syntax import Refused  # noqa: E402
from tools import machine, make_list  # noqa: E402

RFC = """Internet Engineering Task Force                              Example
Request for Comments: 99999                                   June 2030

   The grammar uses ABNF [RFC5234].

     parameters     = *( OWS ";" OWS [ parameter ] )
     parameter      = 1*ALPHA "=" ( 1*ALPHA / quoted )
     quoted         = DQUOTE *( SP / %x21 / %x23-7E ) DQUOTE
     header-line    = "X:" parameters
     word-list      = *( 1*ALPHA )
     OWS            = *( SP / HTAB )
"""

PIECE = "99999/parameters"
ONE = r'(?:[A-Za-z]+=(?:[A-Za-z]+|"[ !#-~]*"))'
SAFE = rf"(?:[\t ]*;(?:[\t ]*{ONE})?)*(?:[\t ]*;[\t ]+)?"


class Clock:
    def __init__(self):
        self.now = 1_900_000_000

    def __call__(self):
        return self.now


class Miner:
    def __init__(self, seed):
        self.secret = sha256(seed)[:64]
        self.key = ed25519.public(bytes.fromhex(self.secret)).hex()

    def request(self, site, piece, pattern, following=""):
        led = site.ledger
        msg = solve_message(led.blocks[0]["hash"], piece, led.head["hash"], following, pattern)
        sig = ed25519.sign(bytes.fromhex(self.secret), msg.encode()).hex()
        return {"piece": piece, "pattern": pattern, "miner": self.key, "sig": sig,
                "seen": led.head["hash"], "next": following}


class SafematchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="safematch-test-")
        src = os.path.join(cls.tmp, "rfc")
        os.makedirs(src)
        with open(os.path.join(src, "rfc99999.txt"), "w") as fh:
            fh.write(RFC)
        cls.list = os.path.join(cls.tmp, "list.json")
        make_list.main(src, cls.list, workers=1)
        cls.ids = [p["id"] for p in json.load(open(cls.list))["pieces"]]

    def setUp(self):
        self.clock = Clock()
        self.data = tempfile.mkdtemp(dir=self.tmp)
        self.site = Site(self.data, self.list, clock=self.clock)
        self.alice, self.bob = Miner("alice"), Miner("bob")

    def replayed(self):
        with open(os.path.join(self.data, "ledger.jsonl")) as fh:
            return replay(open(self.list).read(), fh)

    def test_list_holds_only_rules_unsafe_word_for_word(self):
        self.assertIn(PIECE, self.ids)
        self.assertIn("99999/header-line", self.ids)
        self.assertNotIn("99999/ows", self.ids)          # safe as written
        self.assertNotIn("99999/word-list", self.ids)    # unsafe, but a machine mends it

    def test_right_pattern_is_mined_and_replays(self):
        out = self.site.solve(self.alice.request(self.site, PIECE, SAFE))
        self.assertEqual(out["mined"], 1)
        led = self.replayed()
        allowed = 2 * len(led.pieces.items[PIECE]["literal"])
        self.assertEqual(led.points[self.alice.key], 100 + 100 * (allowed - len(SAFE)) // allowed)
        self.assertEqual(led.library[PIECE], SAFE)

    def test_pattern_that_accepts_other_texts_is_refused(self):
        wrong = SAFE.replace(")*(?:", ")+(?:", 1)      # forgets the empty text
        with self.assertRaisesRegex(Refused, 'not equal: "" is accepted by the rule'):
            self.site.solve(self.alice.request(self.site, PIECE, wrong))

    def test_word_for_word_pattern_is_refused_as_unsafe(self):
        literal = self.site.ledger.pieces.items[PIECE]["literal"]
        with self.assertRaisesRegex(Refused, "unsafe"):
            self.site.solve(self.alice.request(self.site, PIECE, literal))
        self.assertFalse(self.site.check({"piece": PIECE, "pattern": literal})["right"])

    def test_repeating_what_can_match_nothing_is_refused(self):
        with self.assertRaisesRegex(Refused, "empty text"):
            syntax.parse_pattern("(?:a*)*") and automata.Automaton(
                syntax.parse_pattern("(?:a*)*"), True)

    def test_readings_are_counted_as_engines_count(self):
        def ways(p):
            return automata.readings(automata.Automaton(syntax.parse_pattern(p), True))[0]
        self.assertEqual(ways("a{0,3}b"), 1)
        self.assertEqual(ways("(?:a|ab)c"), 2)
        self.assertGreater(ways("(?:a|a)+"), automata.WAYS)

    def test_checks_agree_with_trying_everything(self):
        """Random patterns against Python's own engine, and against a naive backtracking reader."""
        rng = random.Random(7)
        texts = ["".join(t) for n in range(7) for t in itertools.product("ab", repeat=n)]

        def tree(depth):
            k = rng.choice(["chars"] * 3 + ["cat"] * 3 + ["alt"] * 2 + ["rep"] * 2) if depth else "chars"
            if k == "chars":
                return ("chars", rng.choice([((97, 97),), ((98, 98),), ((97, 98),)]))
            if k == "rep":
                body = tree(depth - 1)
                lo, hi = rng.choice([(0, 1), (0, None), (1, None), (1, 3), (2, None), (0, 2), (2, 2)])
                return ("rep", body, lo, hi)
            return (k, tuple(tree(depth - 1) for _ in range(rng.choice([2, 2, 3]))))

        def arrive(t, text, at, then):
            """Calls then(position) once for every way an engine gets through t."""
            if t[0] == "chars":
                if at < len(text) and any(lo <= ord(text[at]) <= hi for lo, hi in t[1]):
                    reached[at + 1] += 1
                    then(at + 1)
            elif t[0] == "alt":
                for x in t[1]:
                    arrive(x, text, at, then)
            elif t[0] == "cat":
                def go(i, p):
                    then(p) if i == len(t[1]) else arrive(t[1][i], text, p, lambda q: go(i + 1, q))
                go(0, at)
            else:
                def loop(count, p):
                    if t[3] is None or count < t[3]:
                        arrive(t[1], text, p, lambda q: loop(count + 1, q))
                    if count >= t[2]:
                        then(p)
                loop(0, at)

        trees = [tree(3) for _ in range(160)]
        languages, counted = [], 0
        for t in trees:
            shown = syntax.show(t)
            self.assertEqual([x for x in texts if re.fullmatch(shown, x)],
                             [x for x in texts if re.fullmatch(syntax.show(syntax.parse_pattern(shown)), x)])
            languages.append(frozenset(x for x in texts if re.fullmatch(shown, x)))
            try:
                found = automata.readings(automata.Automaton(t, True))[0]
            except Refused:
                continue
            counted += 1
            most = 1
            for x in texts[-64:]:
                reached = collections.Counter()
                arrive(t, x, 0, lambda q: None)
                most = max([most] + list(reached.values()))
            if found <= automata.WAYS:
                self.assertLessEqual(most, found, shown)
            else:
                self.assertGreater(most, 1, shown)
            normal = machine.star_normal_form(t)
            self.assertIsNone(automata.difference(automata.Automaton(t, False),
                                                  automata.Automaton(normal, False)), shown)
        self.assertGreater(counted, 80)
        for (t, x), (u, y) in zip(zip(trees, languages), list(zip(trees, languages))[1:]):
            diff = automata.difference(automata.Automaton(t, False), automata.Automaton(u, False))
            if diff is None:
                self.assertEqual(x, y)
            else:
                text, who = diff
                self.assertEqual(bool(re.fullmatch(syntax.show(t), text)), who == "pattern")
                self.assertEqual(bool(re.fullmatch(syntax.show(u), text)), who == "rule")
            again = machine.by_machine(machine.Dfa(t), 400)
            if again:
                self.assertEqual(x, frozenset(v for v in texts if re.fullmatch(again, v)))

    def test_copied_pattern_under_another_key_gains_nothing(self):
        self.site.solve(self.alice.request(self.site, PIECE, SAFE))
        with self.assertRaisesRegex(Refused, "at most"):
            self.site.solve(self.bob.request(self.site, PIECE, SAFE))

    def test_signature_of_another_miner_is_refused(self):
        req = self.alice.request(self.site, PIECE, SAFE)
        req["miner"] = self.bob.key
        with self.assertRaisesRegex(Refused, "signature does not fit"):
            self.site.solve(req)

    def test_earlier_place_beats_a_thief_who_saw_the_pattern(self):
        req = self.alice.request(self.site, PIECE, SAFE)
        self.site.place({"piece": PIECE, "commit": sha256(req["sig"])})
        stolen = self.site.solve(self.bob.request(self.site, PIECE, SAFE))
        self.assertIn("waiting", stolen)
        self.assertEqual(self.site.solve(req)["mined"], 1)
        self.clock.now += 70
        self.site.settle()
        led = self.replayed()
        self.assertEqual(len(led.blocks), 2)
        self.assertEqual(led.blocks[1]["miner"], self.alice.key)

    def test_building_on_a_block_shares_points_with_its_miner(self):
        self.site.solve(self.alice.request(self.site, PIECE, SAFE))
        out = self.site.solve(self.bob.request(
            self.site, "99999/header-line", "[Xx]:(?&99999/parameters)"))
        self.assertEqual(out["mined"], 2)
        led = self.replayed()
        b = led.blocks[2]
        self.assertEqual(b["uses"], {PIECE: 1})
        self.assertEqual(b["shares"][self.alice.key], b["points"] // 4)

    def test_altered_ledger_is_found_by_replay(self):
        self.site.solve(self.alice.request(self.site, PIECE, SAFE))
        path = os.path.join(self.data, "ledger.jsonl")
        lines = open(path).read().splitlines()
        block = json.loads(lines[1])
        block["miner"] = self.bob.key
        with self.assertRaisesRegex(Refused, "block 1"):
            replay(open(self.list).read(), [lines[0], json.dumps(block)])

    def test_shortening_in_steps_gains_no_more_than_being_short_at_once(self):
        long = "(?:(?:(?:(?:" + SAFE + "))))"
        self.site.solve(self.alice.request(self.site, PIECE, long))
        self.site.solve(self.alice.request(self.site, PIECE, SAFE))
        other = Site(tempfile.mkdtemp(dir=self.tmp), self.list, clock=self.clock)
        other.solve(self.alice.request(other, PIECE, SAFE))
        self.assertEqual(self.replayed().points, other.ledger.points)

    def test_waiting_behind_fake_places_earns_nothing(self):
        self.site.place({"piece": PIECE, "commit": "0" * 64})
        self.assertIn("waiting", self.site.solve(self.alice.request(self.site, PIECE, SAFE)))
        self.site.solve(self.bob.request(self.site, "99999/header-line", "[Xx]:" + SAFE))
        self.clock.now += 61
        self.site.settle()
        block = self.replayed().blocks[2]
        self.assertEqual((block["miner"], block["sent"]), (self.alice.key, 0))
        self.assertLess(block["points"], 200)
        for _ in range(5):
            self.site.place({"piece": PIECE, "commit": "0" * 64})
        with self.assertRaisesRegex(Refused, "too many places"):
            self.site.place({"piece": PIECE, "commit": "0" * 64})

    def test_pattern_copied_by_hand_still_shares_points(self):
        self.site.solve(self.alice.request(self.site, PIECE, SAFE))
        self.site.solve(self.bob.request(self.site, "99999/header-line", "[Xx]:(?:" + SAFE + ")"))
        self.assertEqual(self.replayed().blocks[2]["uses"], {PIECE: 1})

    def test_naming_a_pattern_without_using_it_is_refused(self):
        self.site.solve(self.alice.request(self.site, PIECE, SAFE))
        with self.assertRaisesRegex(Refused, "no times"):
            self.site.solve(self.bob.request(
                self.site, "99999/header-line", "[Xx]:" + SAFE + "(?&99999/parameters){0}"))

    def test_place_and_order_survive_a_restart(self):
        req = self.alice.request(self.site, PIECE, SAFE)
        receipt = self.site.place({"piece": PIECE, "commit": sha256(req["sig"])})
        again = Site(self.data, self.list, clock=self.clock)
        self.assertIn("waiting", again.solve(self.bob.request(again, PIECE, SAFE)))
        self.assertEqual(again.solve(req)["mined"], 1)
        self.assertEqual(again.ledger.blocks[1]["order"], receipt["order"])


if __name__ == "__main__":
    unittest.main()

"""Behaviour of the checker, the ledger and the site, on a small list of real problems."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from everyn import ed25519
from everyn.kernel import Refused
from everyn.ledger import Ledger, block_hash, note_message, sha256, solve_message
from everyn.problems import Problems
from everyn.site import Site
from everyn.solution import check

LIST = """def r1(k, a) = if k <= 0 then a else r1(k - 1, a) + k
def r4(k, a) = if k <= 0 then a else r4(k - 1, a) + r4(k - 1, a)

A217 | r1(n, 0) | (n * n + n) div 2 | Triangular numbers.
A96 | r1(n, n) | (n * n + n) div 2 + n | a(n) = n*(n+3)/2.
A7 | r4(n, 1) | r4(n, 1) + (n div 9) | Wrong from 9 on.
A1787 | r4(n, n) div 2 | r4(n - 1, n) | a(n) = n*2^(n-1).
"""
SUM = """lemma sum(k, a): k >= 0 => 2*r1(k, a) = k*k + k + 2*a induct k {
  case k <= 0 { unfold r1(k, a) } else { unfold r1(k, a) use IH(k-1, a) }
}
"""
GOAL = "goal { unfold short(n) unfold fast(n) use sum(n, 0) quot n*n + n, 2 = r1(n, 0) }"
PLAN = """open h(n): n >= 0 => 2*r1(n, n) = n*n + 3*n
goal { unfold short(n) unfold fast(n) use h(n) quot n*n + n, 2 = r1(n, n) - n }"""


class Agent:
    def __init__(self, site, name):
        self.site, self.secret = site, name.encode().ljust(32)
        self.key = ed25519.public(self.secret).hex()

    def sign(self, message):
        return ed25519.sign(self.secret, message.encode()).hex()

    def solution(self, problem, text, following=""):
        blocks = self.site.ledger.blocks
        m = solve_message(blocks[0]["hash"], problem, blocks[-1]["hash"], following, text)
        return {"problem": problem, "text": text, "miner": self.key, "seen": blocks[-1]["hash"],
                "next": following, "sig": self.sign(m)}

    def note(self, problem, text):
        m = note_message(self.site.ledger.blocks[0]["hash"], problem, text)
        return self.site.note({"problem": problem, "text": text, "miner": self.key, "sig": self.sign(m)})


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "list.txt").write_text(LIST)
        self.problems = Problems(self.folder / "list.txt")
        self.now = 1_000_000
        self.site = self.restart()
        self.ann, self.bob = Agent(self.site, "ann"), Agent(self.site, "bob")

    def restart(self):
        return Site(self.problems, self.folder / "data", lambda: self.now)

    def refused(self, why, do, *args):
        with self.assertRaises(Refused) as c:
            do(*args)
        self.assertIn(why, str(c.exception))


class Checker(Base):
    def proves(self, text, problem="A217"):
        return check(text, problem, self.problems)

    def test_a_right_proof_passes(self):
        self.assertEqual(self.proves(SUM + GOAL).answer, "proof")

    def test_wrong_proofs_are_refused(self):
        for why, text in {
            "does not show": "goal { unfold short(n) unfold fast(n) }",
            "is false for": "lemma x(k): r1(k, 0) = k { } " + GOAL,
            "smaller measure": "goal induct n { use IH(n) }",
            "not negative": "lemma x(k): k <= 5 => r1(k, 0) >= 0 induct k { use IH(k-1) } " + GOAL,
            "only with first argument": "def f(k) = if k <= 0 then 0 else f(k) + 1 " + GOAL,
            "must not call": "def f(k) = if k <= 0 then f(k-1) else 0 " + GOAL,
            "may be used only when": SUM + "lemma y(k): k >= -1 => 2*r1(k, 0) = k*k + k { use sum(k, 0) } goal { }",
            "no lemma": "goal { use sum(n, 0) }",
            "same needs": "goal { same r1(n, 0) = r1(n, 1) }",
            "quot needs": "goal { quot n, 2 = n }",
            "mul needs": "goal { mul 1 <= 0 by 0 <= 1 }",
            "known whether": "lemma x(k): r1(k, 0) >= 0 { unfold r1(k, 0) } goal { }",
            "last step": "goal { case n <= 0 { } else { } unfold short(n) }",
            "nothing may follow": SUM + GOAL + " def f(x) = x",
            "same number": "counterexample 3",
        }.items():
            with self.subTest(why):
                self.refused(why, self.proves, text)

    def test_a_circle_of_lemmas_is_refused(self):
        self.refused("no lemma", self.proves, "lemma a(k): k >= 0 => r1(k, 0) >= 0 { use b(k) } "
                                              "lemma b(k): k >= 0 => r1(k, 0) >= 0 { use a(k) } goal { }")

    def test_a_false_problem_is_settled_by_a_counterexample(self):
        self.assertEqual(self.proves("counterexample 9", "A7").at, 9)

    def test_endless_arithmetic_is_cut_off(self):
        sums = "+".join(f"r1(n, {i})" for i in range(40))
        self.refused("too many", self.proves, "goal { have (%s)^3 = 0 { } }" % sums)


class Mining(Base):
    def test_blocks_build_on_each_other_and_survive_a_restart(self):
        self.ann.site.solve(self.ann.solution("A217", SUM + GOAL))
        text = "goal { unfold short(n) unfold fast(n) use b1.sum(n, n) quot n*n + n, 2 = r1(n, n) - n }"
        self.assertEqual(self.site.solve(self.bob.solution("A96", text))["mined"], 2)
        self.assertEqual(self.site.ledger.built_on, {1: [2]})
        self.assertEqual(self.restart().ledger.points, {self.ann.key: 60, self.bob.key: 63})

    def test_a_plan_is_finished_by_another_and_the_points_are_shared(self):
        self.ann.note("A96", PLAN)
        text = SUM + "finish n1 "
        self.refused("found 'finish'", self.site.solve, self.bob.solution("A96", text))
        text = "finish n1 " + SUM + "lemma h(m): m >= 0 => 2*r1(m, m) = m*m + 3*m { use sum(m, m) }"
        self.site.solve(self.bob.solution("A96", text))
        self.assertEqual(self.site.ledger.points, {self.ann.key: 30, self.bob.key: 30})

    def test_a_plan_keeps_its_share_when_an_earlier_block_used_its_lemma(self):
        self.ann.note("A96", SUM + PLAN)
        self.site.solve(self.bob.solution("A217", SUM + GOAL))      # repeats her lemma: 30 each
        text = "finish n1 lemma h(m): m >= 0 => 2*r1(m, m) = m*m + 3*m { use b1.sum(m, m) }"
        self.site.solve(self.bob.solution("A96", text))             # finishes her plan: 63 in two parts
        self.assertEqual(self.site.ledger.points, {self.ann.key: 61, self.bob.key: 62})

    def test_what_rests_on_an_open_lemma_is_not_taken_as_proved(self):
        self.ann.note("A96", SUM + "open w(k): r1(k, 0) >= 0 lemma v(k): r1(k, 0) + 1 >= 0 { use w(k) }")
        self.assertIn("n1.sum", self.site.library.lemmas)
        self.refused("no lemma n1.v", self.bob.site.solve, self.bob.solution("A96", "goal { use n1.v(n) }"))
        self.refused("still open", self.site.solve, self.bob.solution("A96", PLAN))

    def test_a_copied_lemma_shares_the_points_even_under_other_names(self):
        self.ann.note("A217", SUM)
        copy = SUM.replace("sum", "mine").replace("k", "j").replace("a)", "z)").replace("2*a", "2*z")
        copy = copy.replace("cjse", "case")
        self.site.solve(self.bob.solution("A217", copy + GOAL.replace("sum", "mine")))
        self.assertEqual(self.site.ledger.points, {self.ann.key: 30, self.bob.key: 30})

    def test_a_lemma_copied_from_a_block_still_counts_for_its_first_miner(self):
        self.site.solve(self.ann.solution("A217", SUM + GOAL))
        text = SUM.replace("sum", "mine") + ("goal { unfold short(n) unfold fast(n) use mine(n, n) "
                                             "quot n*n + n, 2 = r1(n, n) - n }")
        self.site.solve(self.bob.solution("A96", text))
        self.assertEqual(self.site.ledger.built_on, {1: [2]})

    def test_a_miner_chooses_what_opens_next_only_among_closed_problems(self):
        self.refused("not a problem that is still closed", self.site.solve,
                     self.ann.solution("A217", SUM + GOAL, "A96"))

    def test_a_secret_is_enough_to_mine(self):
        r = self.site.solve({"problem": "A217", "text": SUM + GOAL, "secret": "correct horse battery"})
        self.assertEqual(r["mined"], 1)


class Cheating(Base):
    def test_a_stolen_proof_cannot_be_put_under_another_key(self):
        s = self.ann.solution("A217", SUM + GOAL)
        self.refused("signature does not fit", self.site.solve, s | {"miner": self.bob.key})

    def test_a_thief_who_sees_the_proof_on_its_way_comes_too_late(self):
        s = self.ann.solution("A217", SUM + GOAL)
        self.site.place({"problem": "A217", "commit": sha256(s["sig"])})
        self.assertIn("waiting", self.site.solve(self.bob.solution("A217", SUM + GOAL)))
        self.assertEqual(self.site.solve(s)["mined"], 1)
        self.assertEqual(self.site.ledger.head["miner"], self.ann.key)

    def test_an_empty_place_delays_others_by_ten_minutes_only(self):
        self.site.place({"problem": "A217", "commit": "0" * 64})
        self.assertIn("waiting", self.site.solve(self.bob.solution("A217", SUM + GOAL)))
        self.site = self.restart()
        self.now += 601
        self.site.settle()
        self.assertEqual(self.site.ledger.head["miner"], self.bob.key)

    def test_a_problem_is_settled_once(self):
        self.site.solve(self.ann.solution("A217", SUM + GOAL))
        self.refused("solved in block 1", self.site.solve, self.bob.solution("A217", SUM + GOAL))

    def test_a_changed_old_block_is_noticed(self):
        self.site.solve(self.ann.solution("A217", SUM + GOAL))
        self.site.solve(self.bob.solution("A96", SUM + GOAL.replace("(n, 0)", "(n, n)").replace(
            "= r1(n, n)", "= r1(n, n) - n")))
        blocks = [json.dumps(b) for b in self.site.ledger.blocks]

        def replay(change, reseal=False):
            copy = [json.loads(b) for b in blocks]
            change(copy[1])
            if reseal:      # the site itself lies: it has the key and signs everything anew
                for i in (1, 2):
                    copy[i]["prev"] = copy[i - 1]["hash"]
                    copy[i]["hash"] = block_hash(copy[i])
                    copy[i]["site_sig"] = ed25519.sign(self.site.key, copy[i]["hash"].encode()).hex()
            ledger = Ledger(self.problems, copy[0])
            for b in copy[1:]:
                ledger.add(b)

        replay(lambda b: None)
        self.refused("content was changed", replay, lambda b: b.update(miner=self.bob.key))
        self.refused("miner's signature is wrong", replay, lambda b: b.update(miner=self.bob.key), True)
        self.refused("another ledger", replay, lambda b: b.update(time=5), True)
        self.refused("points are wrong", replay, lambda b: b.update(points=600), True)


if __name__ == "__main__":
    unittest.main()

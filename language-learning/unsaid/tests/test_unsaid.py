"""Behaviour of unsaid through its machine interface, as an agent meets it."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SERVE = Path(__file__).resolve().parent.parent / "serve.py"

# Correct English that stays on safe ground: no relative clause, no perfect, no passive.
SAFE = [
    "I like my work and my boss is nice. In the morning I drink a coffee with my friend. We talk "
    "about the weekend and the weather. Then I read my mail and I write some answers.",
    "Yesterday I went to the market with my sister. She wanted some apples and I wanted fresh bread. "
    "The bread was good but the apples were not cheap. We went home and cooked soup.",
    "My city is not very big, but I like it. There is a river and a small park near my house. "
    "In summer I sit there and read a book. Sometimes my neighbour comes and we play chess.",
    "I want to learn English because my new boss speaks English. It is difficult for me. I listen to "
    "the radio every day and I learn ten words every week. My daughter helps me a lot.",
]


class Agent:
    def __init__(self, folder):
        self.process = subprocess.Popen(
            [sys.executable, str(SERVE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            env={"UNSAID_DATA": folder})
        self.number = 0

    def ask(self, method, **params):
        self.number += 1
        self.send({"jsonrpc": "2.0", "id": self.number, "method": method, "params": params})
        return json.loads(self.process.stdout.readline())

    def send(self, message):
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()

    def use(self, tool, **arguments):
        return self.ask("tools/call", name=tool, arguments=arguments)["result"]

    def get(self, tool, **arguments):
        result = self.use(tool, **arguments)
        assert not result["isError"], result
        return result["structuredContent"]

    def leave(self):
        self.process.stdin.close()
        self.process.wait()
        self.process.stdout.close()


def names(entries):
    return {e["structure"] for e in entries}


class Unsaid(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.agent = Agent(self.folder.name)
        self.addCleanup(self.agent.leave)

    def write_much(self, learner, speaker="learner", lessons=14):
        for i in range(lessons):
            self.agent.get("listen", learner=learner, speaker=speaker, session=str(i),
                           text="\n".join(SAFE))

    def test_names_what_a_correct_but_careful_learner_never_uses(self):
        self.write_much("careful")
        report = self.agent.get("silences", learner="careful")
        self.assertLessEqual({"relative-clause", "perfect", "passive"}, names(report["missing"]))
        self.assertFalse({"past-simple", "there-is", "because-clause"} & names(report["missing"]))
        relative = next(e for e in report["missing"] if e["structure"] == "relative-clause")
        self.assertEqual(relative["used"], 0)
        self.assertGreater(relative["native_would"], 10)

    def test_calls_nothing_missing_after_a_few_words(self):
        self.agent.get("listen", learner="new", text=SAFE[0])
        report = self.agent.get("silences", learner="new")
        self.assertEqual(report["missing"], [])
        self.assertEqual(report["small_words_missing"], [])

    def test_says_how_many_more_words_an_open_question_needs(self):
        self.write_much("early", lessons=6)
        undecided = self.agent.get("silences", learner="early")["undecided"]
        self.assertTrue(undecided)
        self.assertTrue(all(e["more_words_needed"] > 0 for e in undecided))

    def test_a_broken_attempt_is_not_silence(self):
        self.write_much("brave")
        self.agent.get("listen", learner="brave", session="last", text="The house build in 1900.",
                       corrected="The house was built in 1900.")
        report = self.agent.get("silences", learner="brave")
        self.assertNotIn("passive", names(report["missing"]))
        self.assertIn("passive", names(report["broken"]))

    def test_welcomes_the_first_use_after_a_long_silence(self):
        self.write_much("grown")
        heard = self.agent.get("listen", learner="grown", session="last",
                               text="The woman who lives next door is a doctor.")
        self.assertIn("relative-clause", names(heard["rare_for_them"]))

    def test_a_use_that_was_misheard_can_be_taken_back(self):
        self.agent.get("listen", learner="m", text="The woman who lives next door is a doctor.")
        taken = self.agent.get("misheard", learner="m", structure="relative-clause")
        self.assertEqual(taken["used"], 0)
        self.assertTrue(self.agent.use("misheard", learner="m",
                                       structure="relative-clause")["isError"])

    def test_invitation_tells_unable_from_unwilling(self):
        asked = {"learner": "guest", "structure": "relative-clause",
                 "question": "What kind of neighbour do you want?",
                 "natural_answer": "I want a neighbour who doesn't play the drums at night."}
        first, second = (self.agent.get("invite", **asked)["invitation"] for _ in range(2))
        no = self.agent.get("listen", learner="guest", invitation=first,
                            text="I want a quiet neighbour. He must be nice.")
        yes = self.agent.get("listen", learner="guest", invitation=second,
                             text="I want a neighbour who likes my dog.")
        self.assertEqual(no["invitation"]["outcome"], "not used")
        self.assertEqual(yes["invitation"]["outcome"], "used")
        self.assertEqual(self.agent.get("silences", learner="guest")["invited"]["relative-clause"],
                         {"answers": 2, "used": 1, "used_unprompted": 1})
        again = self.agent.use("listen", learner="guest", invitation=second, text="Hello there.")
        self.assertTrue(again["isError"])

    def test_refuses_a_question_that_does_not_call_for_the_structure(self):
        refused = self.agent.use("invite", learner="x", structure="passive",
                                 question="What did you eat today?", natural_answer="I ate soup.")
        self.assertTrue(refused["isError"])

    def test_warns_when_the_question_gives_the_structure_away(self):
        asked = self.agent.get("invite", learner="x", structure="passive",
                               question="Was your car made in Italy?",
                               natural_answer="No, it was made in Japan.")
        self.assertIn("warning", asked)

    def test_shows_the_tutor_what_the_tutor_never_says(self):
        self.write_much("pupil")
        self.write_much("pupil", speaker="tutor")
        report = self.agent.get("silences", learner="pupil")
        self.assertIn("relative-clause", report["you_as_tutor"]["never_said"])
        self.assertTrue(next(e for e in report["missing"] if e["structure"] == "relative-clause")
                        ["you_never_say_it_either"])

    def test_keeps_no_sentence_and_forgets_on_request(self):
        self.agent.get("listen", learner="private", text="My password is xylophone.")
        stored = b"".join(p.read_bytes() for p in Path(self.folder.name).iterdir())
        self.assertNotIn(b"xylophone", stored)
        self.assertEqual(self.agent.get("forget", learner="private"), {"records_deleted": 1})
        self.assertTrue(self.agent.use("silences", learner="private")["isError"])

    def test_remembers_across_restarts(self):
        self.agent.get("listen", learner="back", text=SAFE[1])
        other = Agent(self.folder.name)
        self.addCleanup(other.leave)
        self.assertGreater(other.get("silences", learner="back")["words"], 30)

    def test_answers_bad_requests_and_goes_on(self):
        self.agent.process.stdin.write("not json\n")
        self.agent.process.stdin.flush()
        self.assertIn("error", json.loads(self.agent.process.stdout.readline()))
        self.assertIn("error", self.agent.ask("no/such/method"))
        self.assertTrue(self.agent.use("listen", learner="x")["isError"])
        self.assertTrue(self.agent.use("listen", learner="x", text="Hi.", kind="poem")["isError"])
        self.agent.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(len(self.agent.ask("tools/list")["result"]["tools"]), 6)


if __name__ == "__main__":
    unittest.main()

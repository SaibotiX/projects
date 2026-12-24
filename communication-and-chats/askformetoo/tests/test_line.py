"""python3 -m unittest discover -s tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hold import practice  # noqa: E402
from hold.line import Hotline, estimate  # noqa: E402
from hold.numbers import identify  # noqa: E402
from hold.words import Refused, clean  # noqa: E402


class Numbers(unittest.TestCase):
    def test_one_hotline_however_it_is_typed(self):
        for typed in ("0800 123 4567", "+49 800 1234567", "0049 (800) 123-4567", "+49 (0) 800 1234567"):
            self.assertEqual(identify("DE", typed), "+498001234567")
        self.assertEqual(identify("US", "1-800-555-0100"), identify("US", "800 555 0100"))
        self.assertEqual(identify("IT", "06 1234 5678"), "+390612345678")

    def test_short_numbers_belong_to_their_country(self):
        self.assertEqual(identify("DE", "115"), "DE 115")

    def test_emergency_numbers_are_refused(self):
        for country, number in (("DE", "112"), ("DE", "110"), ("US", "911"), ("AU", "000")):
            with self.assertRaisesRegex(Refused, "emergency"):
                identify(country, number)


class Words(unittest.TestCase):
    def test_numbers_links_and_addresses_cannot_be_posted(self):
        for text in ("call 0800 123 45 67 instead", "my number is 4711823", "see www.help-desk.com",
                     "write to help@firm.org", "1.8.0.0.5.5.5.0.1.0.0"):
            with self.assertRaises(Refused, msg=text):
                clean(text, 300)

    def test_dates_times_and_sums_can(self):
        for text in ("until 31.12.2026 at 18:00", "form 27 b by 2027-01-15", "it costs 1,250 a year"):
            self.assertEqual(clean(text, 300), text)


class Forecast(unittest.TestCase):
    def test_looks_only_at_those_who_waited_as_long(self):
        waits = [(60, True)] * 50 + [(m * 60, True) for m in (20, 22, 24, 26, 28, 30)]
        self.assertEqual(estimate(waits, 600)["reached"], 6)
        self.assertEqual(estimate(waits, 600)["half"], 14 * 60)

    def test_those_who_hung_up_count_as_not_answered(self):
        answered = [(m * 60, True) for m in (10, 20, 30, 40, 50, 60)]
        with_quitters = answered + [(15 * 60, False)] * 6
        self.assertGreater(estimate(with_quitters, 0)["half"], estimate(answered, 0)["half"])

    def test_says_nothing_from_too_few(self):
        self.assertIsNone(estimate([(600, True)] * 4, 0)["half"])


class OneLine(unittest.TestCase):
    def setUp(self):
        self.time = 1_800_000_000
        self.line = Hotline(":memory:", clock=lambda: self.time)

    def caller(self, number="0800 1234567", **more):
        return self.line.join("DE", number, **more)["token"]

    def only_question(self, token):
        return self.line.room(token)["questions"][0]

    def test_one_call_answers_for_the_others(self):
        ines, omar, late = self.caller(), self.caller(), self.caller()
        self.line.ask(ines, "Does the form count if it arrives in January?")
        self.line.want(omar, self.only_question(omar)["id"])
        self.time += 1200
        for token in (ines, omar, late):
            self.line.room(token)
        self.line.pick_up(late)
        carried = self.only_question(late)
        self.assertEqual(carried["carrier"], self.line.room(late)["me"]["id"])
        self.line.answer(late, carried["id"], "Yes, until the tenth.")
        told = self.only_question(ines)["answers"][0]
        self.assertEqual(told["text"], "Yes, until the tenth.")
        self.line.finish(ines, settled_by=told["id"])
        self.line.finish(omar, settled_by=told["id"])
        self.assertEqual(self.line.later([late])[late]["freed"], 2)

    def test_a_question_comes_back_when_nobody_asked_it(self):
        ines, first, second = self.caller(), self.caller(), self.caller()
        self.line.ask(ines, "Is there a breakdown in the north?")
        self.line.pick_up(first)
        self.line.pick_up(second)
        self.assertNotEqual(self.only_question(second)["carrier"], self.line.room(second)["me"]["id"])
        self.line.finish(first)
        self.assertIsNone(self.only_question(ines)["carrier"])

    def test_nobody_answers_without_having_got_through(self):
        ines, other = self.caller(), self.caller()
        self.line.ask(ines, "Are you open on Saturday?")
        with self.assertRaises(Refused):
            self.line.answer(other, self.only_question(other)["id"], "Yes.")

    def test_a_question_outlives_its_call_for_three_days(self):
        ines = self.caller()
        self.line.ask(ines, "Are you open on Saturday?")
        self.line.finish(ines)
        self.time += 2 * 86400
        self.assertEqual(len(self.line.room(self.caller())["questions"]), 1)
        self.time += 2 * 86400
        self.assertEqual(self.line.room(self.caller())["questions"], [])

    def test_nothing_is_left_of_a_line_nobody_visits(self):
        ines = self.caller()
        self.line.say(ines, "Pan flute again.")
        self.time += 2 * 86400
        self.line.tidy()
        self.assertEqual(self.line.rows("SELECT * FROM chat"), [])
        self.time += 60 * 86400
        self.line.tidy()
        self.assertEqual(self.line.rows("SELECT * FROM line"), [])

    def test_other_lines_see_nothing(self):
        ines, stranger = self.caller(), self.caller("0800 7654321")
        self.line.say(ines, "Pan flute again.")
        room = self.line.room(stranger)
        self.assertEqual((room["chat"], len(room["here"])), ([], 1))

    def test_a_sleeping_phone_keeps_its_place_and_a_lost_one_ends_when_last_seen(self):
        ines, other = self.caller(), self.caller()
        self.time += 600
        self.assertTrue(self.line.room(other)["here"][0]["away"])
        self.assertEqual(self.line.room(ines)["me"]["waited"], 600)
        self.time += 4 * 3600
        self.assertEqual(len(self.line.room(self.caller())["here"]), 1)

    def test_two_reports_take_a_message_away(self):
        rude, a, b = self.caller(), self.caller(), self.caller()
        self.line.say(rude, "Something rude.")
        message = self.line.room(a)["chat"][0]["id"]
        self.line.report(a, "chat", message)
        self.line.report(a, "chat", message)
        self.assertEqual(len(self.line.room(b)["chat"]), 1)
        self.line.report(b, "chat", message)
        self.assertEqual(self.line.room(b)["chat"], [])

    def test_a_flood_is_stopped(self):
        loud = self.caller()
        for _ in range(6):
            self.line.say(loud, "Hello.")
        with self.assertRaises(Refused):
            self.line.say(loud, "Hello.")
        self.time += 61
        self.line.say(loud, "Hello.")

    def test_practice_runs_from_the_first_note_to_the_thanks(self):
        me = practice.start(self.line)["token"]
        for _ in range(65):
            self.time += 1
            hints = practice.play(self.line, me)
        self.assertTrue(hints["ringing"])
        self.line.pick_up(me)
        practice.play(self.line, me)
        mine = [q for q in self.line.room(me)["questions"] if q["carrier"]]
        self.assertEqual([q["text"] for q in mine], [practice.HOURS_QUESTION])
        self.line.answer(me, mine[0]["id"], "Closed until 2 January.")
        self.time += 5
        practice.play(self.line, me)
        self.assertEqual(self.line.later([me])[me]["freed"], 2)


if __name__ == "__main__":
    unittest.main()

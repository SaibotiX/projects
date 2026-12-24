import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]

from someoneahead.place import Place, Refused  # noqa: E402
from someoneahead.store import Store  # noqa: E402
from someoneahead.till import PRICE, Till  # noqa: E402


class PlaceTest(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.place = Place(Store(Path(self._folder.name)), practice=True)

    def tearDown(self):
        self._folder.cleanup()

    def allow_all(self):
        for _, row in self.place.desk():
            self.place.judge(row["id"], keep=True)

    def test_words_bring_somebody_back_to_their_day(self):
        words, _ = self.place.set_out("loss", 12)
        self.place.move_on(3)
        self.assertEqual(self.place.day(self.place.record(self.place.come_back(words.upper()))), 15)
        with self.assertRaises(Refused):
            self.place.come_back("abbey abbey abbey abbey abbey abbey")

    def test_a_note_opens_after_the_keeper_and_the_wait_and_then_meets_people(self):
        _, writer = self.place.set_out("loss", 12)
        self.place.leave_note(writer, "The house got loud with nobody in it.")
        self.place.move_on(20)
        self.assertEqual(self.place.notes_near("loss", 12), [])
        self.allow_all()
        notes = self.place.notes_near("loss", 12)
        self.assertEqual(len(notes), 1)
        _, reader = self.place.set_out("loss", 12)
        self.place.meet(reader, notes)
        self.place.meet(reader, notes)
        mine, _ = self.place.mine(self.place.record(writer))
        self.assertEqual(mine[0]["met"], 1)

    def test_a_note_checked_at_once_still_waits(self):
        _, writer = self.place.set_out("drink", 5)
        self.place.leave_note(writer, "Change the way home, it helps.")
        self.allow_all()
        self.assertEqual(self.place.notes_near("drink", 5), [])

    def test_the_database_ties_no_note_to_a_ticket(self):
        _, writer = self.place.set_out("loss", 12)
        self.place.leave_note(writer, "Nobody shall know that this is mine.")
        note = self.place.store.one("SELECT * FROM note")
        ticket = self.place.store.one("SELECT * FROM ticket")
        self.assertNotIn(note["id"].encode(), ticket["sealed"])
        _, other = self.place.set_out("baby", 900)
        sizes = {len(r["sealed"]) for r in self.place.store.all("SELECT sealed FROM ticket")}
        self.assertEqual(len(sizes), 1)

    def test_questions_go_only_to_those_ahead(self):
        _, asker = self.place.set_out("drink", 5)
        self.place.ask(asker, "Does it get easier after work?")
        self.allow_all()
        _, beside = self.place.set_out("drink", 6)
        _, ahead = self.place.set_out("drink", 40)
        self.assertEqual(self.place.asked_behind(self.place.record(beside)), [])
        asked = self.place.asked_behind(self.place.record(ahead))[0]
        with self.assertRaises(Refused):
            self.place.answer(beside, asked["id"], "I would not know yet.")
        self.place.answer(ahead, asked["id"], "Yes. Now it is just six o'clock.")
        self.allow_all()
        _, asks = self.place.mine(self.place.record(asker))
        self.assertEqual(len(asks[0][1]), 1)

    def test_contact_details_and_floods_are_refused(self):
        _, writer = self.place.set_out("loss", 1)
        for text in ("Write to me: jo@example.org", "call 0171 234 5678 tonight", "see cheap-pills.com today"):
            with self.assertRaises(Refused):
                self.place.leave_note(writer, text)
        self.place.leave_note(writer, "First note of the day.")
        self.place.leave_note(writer, "On 3 May 1990 we met.")
        with self.assertRaises(Refused):
            self.place.leave_note(writer, "Third note of the day.")

    def test_three_reports_hide_and_one_person_counts_once(self):
        _, writer = self.place.set_out("loss", 1)
        self.place.leave_note(writer, "Something cruel stands here.")
        self.allow_all()
        self.place.move_on(20)
        note = self.place.notes_near("loss", 1)[0]["id"]
        keys = [self.place.set_out("loss", 1)[1] for _ in range(3)]
        for key in (keys[0], keys[0], keys[0], keys[1]):
            self.place.report(key, note)
        self.assertEqual(len(self.place.notes_near("loss", 1)), 1)
        self.place.report(keys[2], note)
        self.assertEqual(self.place.notes_near("loss", 1), [])

    def test_outlook_counts_those_who_still_wait(self):
        self.assertIsNone(self.place.outlook("waiting", 0))
        keys = [self.place.set_out("waiting", 0)[1] for _ in range(20)]
        self.place.move_on(10)
        for key in keys[:5]:
            self.place.answer_came(key)
        for key in keys[5:]:
            self.place.arrive(key)
        self.place.move_on(10)
        for key in keys[5:15]:
            self.place.answer_came(key)
        for key in keys[15:]:
            self.place.arrive(key)
        seen = self.place.outlook("waiting", 0)
        self.assertEqual(seen["half"], 20)
        self.assertAlmostEqual(seen["chances"][7], 0)
        self.assertAlmostEqual(self.place.outlook("waiting", 12)["left"], 1 / 3)

    def test_any_payment_buys_its_share_of_time_once(self):
        road, words = self.place.open_door("The night shift", ["scott"], "")
        self.place.store.run("UPDATE door SET place=7 WHERE id=?", road)
        till = Till(self.place)
        before = self.place.road(road)["until"]
        self.assertTrue(till.credit("aa", 7, PRICE // 10))
        self.assertFalse(till.credit("aa", 7, PRICE // 10))
        self.assertAlmostEqual((self.place.road(road)["until"] - before) / 86400, 3, places=3)
        self.place.move_on(40)
        self.assertFalse(self.place.road(road)["open"])
        with self.assertRaises(Refused):
            self.place.set_out(road, 0)
        till.credit("bb", 7, PRICE)
        self.assertTrue(self.place.road(road)["open"])
        self.assertTrue(self.place.keeper_mark(words, road))
        self.assertIsNone(self.place.keeper_mark(words))


if __name__ == "__main__":
    unittest.main()

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "vendor")]

from lineup.court import JURY, KEEP, PRICE, Court, Refused  # noqa: E402
from lineup.store import Store  # noqa: E402
from lineup.till import Till  # noqa: E402

KEY, SALT = "k" * 24, "salt"
ANNA, BERT = "A" * 24, "B" * 24


def sheet(odd=None):
    pics = ["0011" * 5] * 20
    if odd:
        pics[3] = odd
    return {"kind": "days", "cols": 7, "pics": pics}


def seal(at):
    return hashlib.sha256(f"{at}:{SALT}".encode()).hexdigest()


class TrialTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.day = 1000
        self.court = Court(Store(Path(folder.name)), [{"sheet": sheet(), "at": 7}], [], False, lambda: self.day)
        self.till = Till(self.court)
        self.name = self.court.new(sheet(), seal(5), KEY)

    def buy(self, ticket, amount, tx="tx"):
        self.court.eyes(ticket)
        place = ord(ticket[0])
        self.court.store.run("UPDATE ticket SET place=? WHERE id=?", place, self.court._ticket(ticket)["id"])
        return self.till.credit(tx, place, amount)

    def test_nobody_learns_how_looks_fell_before_the_envelope_is_open(self):
        self.court.look(self.name, "friend-one-secret", 5)
        self.assertNotIn("looks", self.court.view(self.name))
        self.assertNotIn("looks", self.court.view(self.name, KEY))
        self.assertEqual(self.court.view(self.name, KEY)["count"], 1)
        opened = self.court.open(self.name, KEY, 5, SALT)
        self.assertEqual((opened["at"], opened["looks"][5]), (5, 1))

    def test_the_envelope_opens_only_with_what_was_sealed_and_ends_the_looking(self):
        with self.assertRaises(Refused):
            self.court.open(self.name, KEY, 6, SALT)
        with self.assertRaises(Refused):
            self.court.open(self.name, "x" * 24, 5, SALT)
        self.court.open(self.name, KEY, 5, SALT)
        with self.assertRaises(Refused):
            self.court.look(self.name, "friend-one-secret", 5)

    def test_each_person_looks_once(self):
        self.court.look(self.name, "friend-one-secret", 5)
        with self.assertRaises(Refused):
            self.court.look(self.name, "friend-one-secret", 5)

    def test_a_line_up_whose_real_picture_gives_itself_away_is_refused(self):
        with self.assertRaises(Refused):
            self.court.new(sheet(odd="0111" * 5), seal(3), KEY)
        with self.assertRaises(Refused):
            self.court.new({**sheet(), "pics": ["<b>"] * 20}, seal(3), KEY)

    def test_payments_of_any_size_add_up_and_count_once(self):
        self.assertTrue(self.buy(ANNA, PRICE * JURY - 1, "one"))
        self.assertFalse(self.buy(ANNA, PRICE * JURY - 1, "one"))
        self.assertEqual(self.court.eyes(ANNA)["eyes"], JURY - 1)
        with self.assertRaises(Refused):
            self.court.call_jury(self.name, KEY, ANNA)
        self.buy(ANNA, 1, "two")
        self.court.call_jury(self.name, KEY, ANNA)
        self.assertEqual(self.court.eyes(ANNA)["eyes"], 0)

    def test_eyes_that_did_not_look_come_back(self):
        self.buy(ANNA, PRICE * JURY)
        self.court.call_jury(self.name, KEY, ANNA)
        for juror in range(4):
            self.court.look(self.name, f"stranger-secret-{juror}", 5, "stranger")
        self.court.open(self.name, KEY, 5, SALT)
        self.assertEqual(self.court.eyes(ANNA)["eyes"], JURY - 4)

    def test_eyes_come_back_also_when_the_owner_never_does(self):
        self.buy(ANNA, PRICE * JURY)
        self.court.call_jury(self.name, KEY, ANNA)
        self.day += KEEP + 1
        self.court.sweep()
        self.assertEqual(self.court.eyes(ANNA)["eyes"], JURY)
        with self.assertRaises(Refused):
            self.court.view(self.name)

    def bench(self, ticket, right):
        """Looks at sheets until a stranger's matter came, and answers each test rightly or wrongly."""
        for _ in range(200):
            self.court.next_sheet(ticket)
            row = self.court._ticket(ticket)["now"]
            order = __import__("json").loads(row)["order"]
            said = self.court.judge(ticket, order.index(7 if right else 8))
            if said["what"] == "sealed":
                return said
        self.fail("no matter of a stranger ever came")

    def test_a_careful_juror_earns_an_eye_and_a_careless_one_does_not(self):
        self.buy(ANNA, PRICE * JURY)
        self.court.call_jury(self.name, KEY, ANNA)
        self.assertEqual(self.bench(BERT, True)["earned"], 1)
        self.assertEqual(self.bench("C" * 24, False)["earned"], 0)
        self.assertEqual(self.court.view(self.name, KEY)["wanted"], JURY - 2)

    def test_nobody_sits_in_their_own_jury(self):
        self.buy(ANNA, PRICE * JURY)
        self.court.call_jury(self.name, KEY, ANNA)
        for _ in range(40):
            self.court.next_sheet(ANNA)
            self.assertEqual(self.court.judge(ANNA, 0)["what"], "check")


if __name__ == "__main__":
    unittest.main()

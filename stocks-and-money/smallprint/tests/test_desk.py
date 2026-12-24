"""The search over all companies, and what a ticket is worth."""

import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desk import search
from desk.tickets import YEAR, standing


class Look(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        library = Path(self.folder.name)
        (library / "companies").mkdir()
        pack = {"slug": "acme", "texts": ["A tariff could hurt us.", "Tariffs have hurt us.", "We sell anvils."],
                "order": [[2], [0, 2], [1, 2]], "lives": [[1, 2, 0, [0, 1]], [0, 2, 0, [2]]]}
        (library / "companies/acme.json.gz").write_bytes(gzip.compress(json.dumps(pack).encode()))
        self.before, search.LIBRARY = search.LIBRARY, library
        self.look = search.Search(search.prepare(library, tell=lambda *_, **__: None)).look

    def tearDown(self):
        search.LIBRARY = self.before
        self.folder.cleanup()

    def test_first_and_last_sentence_with_the_word_in_any_form(self):
        found = self.look("tariffs")["companies"]["acme"]
        self.assertEqual(found["counts"], {1: 1, 2: 1})
        self.assertEqual((found["first"]["text"], found["last"]["text"]), ("A tariff could hurt us.", "Tariffs have hurt us."))

    def test_several_words_must_stand_together(self):
        self.assertIn("acme", self.look("sell anvils")["companies"])
        self.assertEqual(self.look("anvils sell")["companies"], {})
        self.assertEqual(self.look('" OR *')["companies"], {})


class Worth(unittest.TestCase):
    def pay(self, amount, at, **more):
        return {"amount": amount, "timestamp": at, "confirmed": True, "held": False, **more}

    def test_any_amount_buys_its_share_and_late_money_counts_from_its_arrival(self):
        self.assertEqual(standing([self.pay(50, 1000)], 100)["until"], 1000 + YEAR // 2)
        self.assertEqual(standing([self.pay(50, 1000), self.pay(200, 2000)], 100)["until"], 1000 + YEAR // 2 + 2 * YEAR)
        self.assertEqual(standing([self.pay(1, 0), self.pay(100, YEAR)], 100)["until"], 2 * YEAR)

    def test_money_on_its_way_or_locked_does_not_open_anything_yet(self):
        worth = standing([self.pay(100, 1000, confirmed=False), self.pay(70, 1000, held=True)], 100)
        self.assertEqual((worth["until"], worth["arriving"], worth["held"]), (0, 100, 70))


if __name__ == "__main__":
    unittest.main()

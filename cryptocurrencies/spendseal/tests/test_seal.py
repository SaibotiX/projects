"""The seal's promise, without a chain."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "vendor")]

from spendseal import curve, pages, seal  # noqa: E402

KEY = b"k" * 32


class Seal(unittest.TestCase):
    def setUp(self):
        self.x = curve.random_scalar()
        self.output = curve.base(self.x)
        self.ms, self.public = seal.new_locks()
        self.pick = seal.random_pick()

    def image(self, x):
        return curve.mul(x, curve.hash_to_point(curve.base(x)))

    def test_only_the_key_image_of_the_payment_opens_it(self):
        made = seal.make(self.x, self.ms, self.pick, KEY, b"sale")
        seal.verify(made, self.output, self.public, self.pick, b"sale")
        keys = seal.open_with(self.image(self.x), self.public, made["locks"])
        self.assertEqual(set(keys), {KEY})
        other = self.image(curve.random_scalar())
        self.assertEqual(seal.open_with(other, self.public, made["locks"]), [])

    def test_a_seal_under_another_key_image_is_rejected(self):
        made = seal.make(curve.random_scalar(), self.ms, self.pick, KEY, b"sale")
        with self.assertRaises(ValueError):
            seal.verify(made, self.output, self.public, self.pick, b"sale")

    def test_a_false_tag_among_the_picked_locks_is_caught(self):
        self.public[self.pick[0]][1] = "00" * 32
        made = seal.make(self.x, self.ms, self.pick, KEY, b"sale")
        with self.assertRaises(ValueError):
            seal.verify(made, self.output, self.public, self.pick, b"sale")

    def test_an_altered_lock_is_rejected(self):
        made = seal.make(self.x, self.ms, self.pick, KEY, b"sale")
        first = next(iter(made["locks"]))
        made["locks"][first][0] = curve.base(5).hex()
        with self.assertRaises(ValueError):
            seal.verify(made, self.output, self.public, self.pick, b"sale")


class Pages(unittest.TestCase):
    def test_splitting_keeps_every_word(self):
        text = "\n\n".join(f"Paragraph {n}. " + "word " * 90 for n in range(40))
        parts = pages.split(text)
        self.assertEqual(" ".join(parts).split(), text.split())
        self.assertLessEqual(max(map(len, parts)), pages.PAGE_CHARS)


if __name__ == "__main__":
    unittest.main()

import unittest

from porchlight import curve, keys

TOR_PROJECT = "2gzyxa5ihm7nsggfxnu52rck2vv4rvmdlkiu3zzui5du4xyclen53wid"


class Keys(unittest.TestCase):
    def setUp(self):
        self.site = keys.SiteKey.new()

    def test_reads_what_people_paste(self):
        for text in (TOR_PROJECT, f"http://{TOR_PROJECT}.onion/index.html", f" www.{TOR_PROJECT.upper()}.onion "):
            self.assertEqual(keys.read_onion(text), TOR_PROJECT)

    def test_notices_one_wrong_letter(self):
        with self.assertRaisesRegex(keys.Mistake, "typing mistake"):
            keys.read_onion("a" + TOR_PROJECT[1:])

    def test_giver_and_owner_hold_the_same_envelope(self):
        code = keys.new_code()
        given = keys.envelope_of(code.lower().replace("-", " "), self.site.onion)
        owned = self.site.open(keys.mark_of(code))
        self.assertEqual(given.words(), owned.words())
        self.assertEqual(owned.unseal("letter", given.seal("letter", "Come back ☺")), "Come back ☺")

    def test_another_site_cannot_open_it(self):
        code = keys.new_code()
        sealed = keys.envelope_of(code, self.site.onion).seal("letter", "secret")
        with self.assertRaises(keys.Mistake):
            keys.SiteKey.new().open(keys.mark_of(code)).unseal("letter", sealed)

    def test_only_the_key_speaks_for_the_house(self):
        said = keys.statement(self.site.onion, "word", 1, "We moved")
        signature = self.site.sign(said)
        self.assertTrue(keys.verify(self.site.public, said, signature))
        self.assertFalse(keys.verify(self.site.public, said + b"!", signature))
        self.assertFalse(keys.verify(self.site.public, said, keys.SiteKey.new().sign(said)))

    def test_refuses_a_mark_outside_the_group(self):
        with self.assertRaises(keys.Mistake):
            self.site.open(curve.encode((0, curve.P - 1)))

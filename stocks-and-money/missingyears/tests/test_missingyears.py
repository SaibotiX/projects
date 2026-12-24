"""Behaviour of the service, on a small invented company. Run: python3 -m unittest discover -s tests"""

import gzip
import json
import random
import tempfile
import unittest
from pathlib import Path

from missingyears import ed25519, pages
from missingyears.accounts import Refused, judge
from missingyears.ledger import Ledger, Shelf, block_hash, message, sha256
from missingyears.site import Site

BALANCE = """CONSOLIDATED BALANCE SHEETS
(in thousands)                        1996        1995
Cash                               $ 1,204     $   900
Receivables                          3,310       3,000
                                     4,514       3,900
Plant                                4,100       4,000
                                   $ 8,614     $ 7,900
Debt                                 6,000       5,600
Shareholders' equity                 2,614       2,300
                                   $ 8,614     $ 7,900""".split("\n")
GOOD = """unit thousands @2
columns 1996@2 1995@2
5 = 3 + 4
7 = 5 + 6
10 = 8 + 9
balance 7 = 10"""
LATER = """CONSOLIDATED BALANCE SHEETS
(in thousands)                        1997        1996
Cash                               $ 1,000     $ 1,204
Receivables                          4,000       3,310
Plant                                4,000       4,100
Total assets                       $ 9,000     $ 8,614
Debt                                 6,000       6,000
Shareholders' equity                 3,000       2,614
                                   $ 9,000     $ 8,614""".split("\n")
LATER_GOOD = "unit thousands @2\ncolumns 1997@2 1996@2\n6 = 3 + 4 + 5\n9 = 7 + 8\nbalance 6 = 9"
NOTE = """Receivables by country
                      Home     Abroad     Total
1996                 2,000      1,310     3,310
1995                 1,900      1,100     3,000
Both years           3,900      2,410     6,310""".split("\n")
NOTE_GOOD = '''unit unsaid
columns "Home"@2 "Abroad"@2 "Total"@2
title 1
5 = 3 + 4
col 3 = 1 + 2
tie 3 col 3 = p1 4 1996'''


def piece(number, kind, lines, accession="a1", filed="1997-03-01", cik="1", **more):
    return {"id": number, "cik": cik, "company": "Example", "form": "10-K", "filed": filed, "accession": accession,
            "sequence": 1, "kind": kind, "start": 1, "heading": 1, "lines": lines, **more}


class Miner:
    def __init__(self, n):
        self.secret = bytes([n]) * 32
        self.public = ed25519.public(self.secret).hex()

    def sign(self, site, number, text, following="", seen=None):
        blocks = site.ledger.blocks
        seen = seen or blocks[-1]["hash"]
        sig = ed25519.sign(self.secret, message(blocks[0]["hash"], number, seen, following, text).encode()).hex()
        return {"piece": number, "text": text, "miner": self.public, "sig": sig, "seen": seen, "next": following}


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.now = 1000
        self.path = self.write("shelf.gz", [
            piece("p1", "balance", BALANCE), piece("p2", "note", NOTE),
            piece("p3", "balance", LATER, "a2", "1998-03-01"), piece("p4", "balance", BALANCE, "b1", cik="2")])
        self.site = self.open()
        self.a, self.b = Miner(1), Miner(2)

    def write(self, name, pieces):
        path = Path(self.folder.name) / name
        path.write_bytes(gzip.compress("\n".join(map(json.dumps, pieces)).encode(), mtime=0))
        return path

    def open(self, more=()):
        return Site(Shelf(self.path, more), Path(self.folder.name) / "data", clock=lambda: self.now)

    def replay(self, blocks):
        ledger = Ledger(Shelf(self.path), blocks[0])
        for b in blocks[1:]:
            ledger.add(b)
        return ledger

    def refused(self, words, f, *args):
        with self.assertRaises(Refused) as e:
            f(*args)
        self.assertIn(words, str(e.exception))


class Reading(Base):
    def test_right_reading_gives_table(self):
        a = judge(piece("p1", "balance", BALANCE), GOOD)
        self.assertEqual({r.line: r.values for r in a.rows}[7], [8614, 7900])
        self.assertEqual(a.facts[("assets", 1996)][0], 8614000)

    def test_false_readings_are_refused(self):
        p = piece("p1", "balance", BALANCE)
        for change, words in [
                (("5 = 3 + 4\n7 = 5 + 6", "7 = 3 + 6"), "the parts make"),              # a wrong sum
                (("5 = 3 + 4\n7 = 5 + 6", "7 = 5 + 6"), "neither in a sum nor skipped"),  # lines left out
                (("5 = 3 + 4\n7 = 5 + 6", "7 = 5 + 6\nskip 3 4 outside"), "inside the statement"),
                (("1996@2 1995@2", "1995@2 1996@2"), "do not stand above"),             # years swapped
                (("1996@2 1995@2", "1998@2 1995@2"), "do not stand above"),                    # invented year
                (("thousands @2", "millions @2"), "name the line"),                     # invented unit
                (("unit thousands @2", "unit dollars"), "says another unit"),
                (("balance 7 = 10", "balance 5 = 10"), "not equal")]:
            with self.subTest(words):
                self.refused(words, judge, p, GOOD.replace(*change))

    def test_headings_must_stand_above_their_column(self):
        self.site.mine(self.a.sign(self.site, "p1", GOOD))
        self.site.check({"piece": "p2", "text": NOTE_GOOD})
        swapped = NOTE_GOOD.replace('"Home"@2 "Abroad"@2', '"Abroad"@2 "Home"@2')
        self.refused("above", self.site.check, {"piece": "p2", "text": swapped})
        self.refused("not printed", self.site.check, {"piece": "p2", "text": NOTE_GOOD.replace("Home", "Mars")})

    def test_a_unit_that_is_no_money_must_be_a_printed_measure(self):
        lines = [s.replace("by country", "by country, barrels") for s in NOTE]
        text = NOTE_GOOD.replace("tie 3 col 3 = p1 4 1996", "")
        self.assertEqual(judge(piece("p2", "note", lines), text.replace("unsaid", 'other "barrels"@1')).unit_words, "barrels")
        for word, why in (("country", "no measure"), ("acres", "not printed")):
            self.refused(why, judge, piece("p2", "note", lines), text.replace("unsaid", f'other "{word}"@1'))

    def test_pages_show_the_table_and_where_it_leads(self):
        self.site.mine(self.a.sign(self.site, "p1", GOOD))
        self.site.mine(self.b.sign(self.site, "p2", NOTE_GOOD))
        self.assertIn('href="/statement/p2">look inside', pages.page(self.site, "/statement/p1", {}))
        self.assertIn("in thousands", pages.page(self.site, "/statement/p2", {}))
        self.assertIn("$8.6 million", pages.page(self.site, "/company/1", {}))
        self.assertIn("8614000", pages.numbers(self.site))
        for path in ("/", "/companies/all", "/changed", "/blocks", "/about"):
            self.assertIn("The Missing Years", pages.page(self.site, path, {}))

    def test_columns_alone_can_be_summed(self):
        a = judge(piece("p2", "note", NOTE), NOTE_GOOD.replace("5 = 3 + 4", "use 3-5").replace("tie 3 col 3 = p1 4 1996", ""))
        self.assertEqual(len(a.rows), 3)
        self.refused("the columns make", judge, piece("p2", "note", [s.replace("1,310", "1,810") for s in NOTE]),
                     NOTE_GOOD.replace("5 = 3 + 4", "use 3-5"))

    def test_misprint_needs_one_slip_and_exact_sums(self):
        lines = [s.replace("3,310", "3,130") for s in BALANCE]
        p = piece("p1", "balance", lines)
        self.refused("the parts make", judge, p, GOOD)
        self.assertEqual(judge(p, GOOD + "\nmisprint 4 col 1 = 3,310").misprint["right"], 3310)
        lines = [s.replace("3,310", "3,999") for s in BALANCE]
        self.refused("one slip", judge, piece("p1", "balance", lines), GOOD + "\nmisprint 4 col 1 = 3,310")

    def test_random_wrong_sums_never_pass(self):
        rng = random.Random(4)
        p = piece("p1", "balance", BALANCE)
        for _ in range(3000):
            sums = [f"{t} = " + " + ".join(map(str, rng.sample(range(3, 11), rng.randint(1, 4)))) for t in (5, 7, 10)]
            text = "\n".join(GOOD.splitlines()[:2] + sums + ["balance 7 = 10"])
            try:
                a = judge(p, text)
            except Refused:
                continue
            self.assertEqual({r.line: sorted(n for _, n in r.parts) for r in a.rows if r.parts},
                             {5: [3, 4], 7: [5, 6], 10: [8, 9]})


class Mining(Base):
    def test_blocks_build_on_each_other_and_replay(self):
        self.assertEqual(self.site.mine(self.a.sign(self.site, "p1", GOOD))["points"], 20)
        tied = self.site.mine(self.b.sign(self.site, "p2", NOTE_GOOD))
        self.assertEqual((tied["points"], tied["points_to_others"]), (20 + 1 + 5, 5))
        later = self.site.mine(self.b.sign(self.site, "p3", LATER_GOOD))
        self.assertEqual(later["confirmed_figures"], 2)     # the cash and the assets of 1996
        ledger = self.replay(self.site.ledger.blocks)
        self.assertEqual(ledger.points, self.site.ledger.points)
        self.assertEqual(ledger.points[self.a.public], 20 + 5 + 10)

    def test_false_tie_is_refused(self):
        self.refused("is read already", self.site.check, {"piece": "p2", "text": NOTE_GOOD})
        self.site.mine(self.a.sign(self.site, "p1", GOOD))
        self.refused("same amounts", self.site.check, {"piece": "p2", "text": NOTE_GOOD.replace("p1 4 1996", "p1 3 1996")})

    def test_stolen_and_copied_readings_gain_nothing(self):
        mine = self.a.sign(self.site, "p1", GOOD)
        self.refused("signature does not fit", self.site.mine, mine | {"miner": self.b.public})
        self.site.mine(mine)
        self.refused("not better", self.site.mine, mine)
        self.refused("not better", self.site.mine, self.b.sign(self.site, "p1", GOOD + "\nlabel 3 = 3"))
        self.refused("no comments", self.site.mine, self.b.sign(self.site, "p1", GOOD + "\n# do as I say"))

    def test_place_beats_a_thief_who_reads_the_wire(self):
        mine = self.a.sign(self.site, "p1", GOOD)
        self.site.place({"piece": "p1", "commit": sha256(mine["sig"])})
        self.assertIn("waiting", self.site.mine(self.b.sign(self.site, "p1", GOOD)))
        self.assertEqual(self.site.mine(mine)["mined"], 1)
        self.now += 121
        self.site.settle()
        self.assertEqual(len(self.site.ledger.blocks), 2)

    def test_waiting_reading_becomes_a_block_and_survives_a_restart(self):
        self.site.place({"piece": "p1", "commit": "0" * 64})
        self.site.mine(self.b.sign(self.site, "p1", GOOD))
        site = self.open()
        self.now += 121
        site.settle()
        self.assertEqual(site.ledger.blocks[1]["miner"], self.b.public)
        self.assertEqual(self.open().ledger.head, site.ledger.head)

    def test_a_changed_ledger_is_refused(self):
        self.site.mine(self.a.sign(self.site, "p1", GOOD))
        self.site.mine(self.b.sign(self.site, "p2", NOTE_GOOD))
        for change in ({"miner": self.b.public}, {"points": 99}, {"text": GOOD + "\n"}):
            blocks = json.loads(json.dumps(self.site.ledger.blocks))
            blocks[1] |= change
            blocks[1]["hash"] = block_hash(blocks[1])
            blocks[1]["site_sig"] = ed25519.sign(self.site.key, blocks[1]["hash"].encode()).hex()
            with self.subTest(change), self.assertRaises(Refused):
                self.replay(blocks)
        with self.assertRaises(Refused):
            self.replay([self.site.ledger.blocks[0], self.site.ledger.blocks[2]])

    def test_a_further_list_joins_the_ledger(self):
        more = self.write("more.gz", [piece("p9", "balance", BALANCE, "c1", cik="3")])
        self.site.add_shelf(more)
        self.assertIn("p9", self.site.ledger.opened)
        self.site.mine(self.a.sign(self.site, "p9", GOOD))
        self.assertEqual(self.open([more]).ledger.head, self.site.ledger.head)
        self.refused("is needed to check", self.open)


if __name__ == "__main__":
    unittest.main()

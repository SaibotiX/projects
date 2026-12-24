"""Behaviour of the laws, the ledger and the site, on two small invented languages."""

import json
import random
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from soundlaw import ed25519                                                    # noqa: E402
from soundlaw.laws import Law, Refused, Words, distance                         # noqa: E402
from soundlaw.ledger import Ledger, block_hash, mine_message, sha256            # noqa: E402
from soundlaw.server import server                                              # noqa: E402
from soundlaw.site import Site                                                  # noqa: E402

ME, THIEF = b"\1" * 32, b"\2" * 32


def run(law, *words):
    w = Words("k", "f", "Old", "New", [(x, x, "") for x in words])
    return [w.alphabet.show(x) for x in w.run([Law(x) for x in law.split("\n")])]


def languages(folder):
    """Two daughters: both turn k into g between vowels, the second also loses final vowels."""
    rng, old = random.Random(1), set()
    while len(old) < 100:
        old.add(" ".join(rng.choice("ptkmnls") + " " + rng.choice("aiu") for _ in range(3)))
    old = sorted(old)
    first = [re.sub(r"(?<=[aiu] )k(?= [aiu])", "g", x) for x in old]
    rows = ["= fam-one\tfam\tOld\tOne", *(f"{a}\t{b}\tword" for a, b in zip(old, first)),
            "= fam-two\tfam\tOld\tTwo", *(f"{a}\t{b[:-2]}\tword" for a, b in zip(old, first))]
    (folder / "words.tsv").write_text("\n".join(rows) + "\n")
    (folder / "start.txt").write_text("= fam-one\nm > n\nn > m\n= fam-two\n")


class Laws(unittest.TestCase):
    def test_what_laws_do(self):
        self.assertEqual(run("t > 0 / _ #", "t a t"), ["t a"])
        self.assertEqual(run("0 > e / # _ s C", "s t a", "s a"), ["e s t a", "s a"])
        self.assertEqual(run("k t > tʃ", "o k t o"), ["o tʃ o"])
        self.assertEqual(run("{p t k} > {b d g} / V _ V", "t a p a k i", "a t t a"), ["t a b a g i", "a t t a"])
        self.assertEqual(run("a > e / _ C* i", "a s t i", "a i", "a s o i"), ["e s t i", "e i", "a s o i"])
        self.assertEqual(run("a > o / !{k g} _", "k a", "t a"), ["k a", "t o"])
        self.assertEqual(run("a > b\nb > c", "a b"), ["c c"])
        self.assertEqual(run("b > c\na > b", "a b"), ["b c"])

    def test_words_do_not_touch_each_other(self):
        self.assertEqual(run("a > o / k . _", "k", "a a"), ["k", "a a"])

    def test_broken_laws_are_refused(self):
        for bad in ("a", "a > b > c", "a > b / c", "{a > b", "a > {b c}", "0 > a", "# > a", "a* > b", " > a",
                    "a > V", "a > b / _ # c", "a b c d e > f", "a > b / _ C* C* C*", "a > (?:x)", "a > b\\1"):
            with self.assertRaises(Refused, msg=bad):
                Law(bad)

    def test_one_law_has_one_spelling(self):
        self.assertEqual(Law("{t p}>{d b}/{u a}_").text, Law("{p t} > {b d} / {a u} _").text)
        self.assertEqual(run("{t p} > {d b}", "p t"), ["b d"])
        self.assertRaises(Refused, Law, "a > b / {c c} _")

    def test_adding_at_an_edge_reaches_every_word_once(self):
        self.assertEqual(run("0 > e / _ #", "a", "b"), ["a e", "b e"])
        self.assertEqual(run("0 > e / # _", "a", "b"), ["e a", "e b"])

    def test_a_law_for_one_word_never_pays(self):
        rng = random.Random(3)
        for _ in range(300):
            old, new = (" ".join(rng.choice("abcde") for _ in range(rng.randint(1, 4))) for _ in "12")
            if old != new:
                self.assertGreater(Law(f"{old} > {new}").cost, distance(tuple(old.split()), tuple(new.split())))

    def test_growth_is_stopped(self):
        with self.assertRaises(Refused):
            run("\n".join(["a > a a a a"] * 9), *["a a a a"] * 20)


class Mining(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.folder = Path(self.temporary.name)
        self.addCleanup(self.temporary.cleanup)
        languages(self.folder)
        self.site = self.open()

    def open(self):
        return Site(self.folder / "site", clock=lambda: 1000, data=self.folder)

    def signed(self, change, book="fam-one", base=0, key=ME, seen=None):
        led = self.site.ledger
        seen = seen or led.head["hash"]
        message = mine_message(led.blocks[0]["hash"], book, base, seen, change)
        return {"book": book, "base": base, "change": change, "seen": seen,
                "miner": ed25519.public(key).hex(), "sig": ed25519.sign(key, message.encode()).hex()}

    def check(self, blocks):
        led = Ledger(json.loads(json.dumps(blocks[0])), self.folder)
        for b in blocks[1:]:
            led.add(b)
        return led

    def reseal(self, block):
        """What a dishonest site can do: hash and sign whatever it likes."""
        block["hash"] = block_hash(block)
        block["site_sig"] = self.site.sign(block["hash"])
        return block

    def refused(self, call, *args, why=""):
        with self.assertRaises(Refused) as e:
            call(*args)
        self.assertIn(why, str(e.exception))
        return str(e.exception)

    def test_blocks_build_on_each_other(self):
        a = self.site.mine(self.signed("+2 k > g / V _ V ; softening"))
        b = self.site.mine(self.signed("+0 k > g / V _ V\n+0 V > 0 / _ #", book="fam-two", key=THIEF))
        self.assertGreater(a["gain"], 3)
        self.assertGreater(b["gain"], 3)
        self.assertEqual(self.site.ledger.costs("fam-two"), [2, 3])
        self.assertEqual(self.site.ledger.shared, {1: {2}})
        self.assertEqual(self.check(self.site.ledger.blocks).results, self.site.ledger.results)
        self.assertEqual(self.open().ledger.head, self.site.ledger.head)

    def test_try_tells_the_gain_and_keeps_nothing(self):
        d = {"book": "fam-one", "base": 0, "change": "+2 k > g / V _ V"}
        told = self.site.attempt(d)
        self.assertTrue(told["block"])
        self.assertEqual(len(self.site.ledger.blocks), 1)
        self.assertEqual(self.site.mine(d | {"secret": "a secret of mine"})["gain"], told["gain"])

    def test_a_copied_block_gains_nothing(self):
        mine = self.signed("+2 k > g / V _ V")
        self.site.mine(mine)
        self.refused(self.site.mine, mine, why="no block")
        self.refused(self.site.mine, self.signed("+2 k > g / V _ V", base=1, key=THIEF), why="no block")
        self.refused(self.site.mine, self.signed("+2 k > g / V _ V", key=THIEF), why="no block")

    def test_a_change_survives_a_block_of_somebody_else(self):
        late = self.signed("+2 k > g / V _ V", key=THIEF)
        self.site.mine(self.signed("-1\n-2"))
        self.site.mine(late)
        self.assertEqual([x.by for x in self.site.ledger.books["fam-one"]], [2])
        self.refused(self.site.mine, self.signed("=1 k > g / V _ V"), why="no longer in the book")
        self.refused(self.site.mine, self.signed("+0 a > e", base=7), why="base")

    def test_a_finder_keeps_a_law_that_is_moved_or_renamed(self):
        self.site.mine(self.signed("+2 k > g / V _ V ; softening"))
        self.site.mine(self.signed("-1\n-2\n-3\n+0 k > g / V _ V ; mine now", base=1, key=THIEF))
        line, = self.site.ledger.books["fam-one"]
        self.assertEqual((line.by, line.name), (1, "softening"))

    def test_a_finder_keeps_a_law_that_was_away_for_some_blocks(self):
        self.site.mine(self.signed("+0 k > g / V _ V ; softening"))
        self.site.mine(self.signed("-1\n-2\n-3\n+0 {k X1 X3} > {g X2 X4} / V _ V", base=1, key=THIEF))
        self.site.mine(self.signed("-1\n+0 k > g / V _ V ; mine now", base=2, key=THIEF))
        line, = self.site.ledger.books["fam-one"]
        self.assertEqual((line.by, line.name), (1, "softening"))

    def test_a_signature_cannot_be_put_under_another_key(self):
        d = self.signed("+2 k > g / V _ V")
        self.refused(self.site.mine, d | {"miner": ed25519.public(THIEF).hex()}, why="signature")
        self.refused(self.site.mine, d | {"change": "-1\n-2"}, why="signature")

    def test_useless_and_memorised_changes_are_refused(self):
        self.refused(self.site.mine, self.signed("+0 a > a"), why="no block")
        old, new = next(p[:2] for p in self.site.ledger.words["fam-two"].pairs)
        self.refused(self.site.mine, self.signed(f"+0 {old.split()[-1]} > 0 / {old[:-2]} _ #", book="fam-two"),
                     why="no block")

    def test_a_shared_law_is_paid_once_and_stays_paid(self):
        """The hole a dishonest miner found: share a law, then take the original out and get its price back."""
        self.site.mine(self.signed("+2 k > g / V _ V"))
        self.site.mine(self.signed("+0 k > g / V _ V", book="fam-two"))
        self.assertEqual(self.site.ledger.costs("fam-two"), [2])
        led = self.site.ledger
        lines, result, _, gain = led.weigh("fam-one", 1, "-3")
        spoiled = result["wrong_sounds"] - led.results["fam-one"]["wrong_sounds"]
        self.assertEqual(gain, 5 - 3 - spoiled)     # 5 saved here, 3 more to pay in the sister
        self.assertEqual(sum(led.points.values()), sum(led.start.values()) - sum(map(led.length, led.books)))

    def test_names_carry_no_addresses_or_markup(self):
        for name in ("<b>x</b>", "see http://a.b", "x" * 61, "a; b", "#x"):
            self.refused(self.site.mine, self.signed(f"+2 k > g / V _ V ; {name}"), why="the name")

    def test_a_dishonest_site_is_found_out(self):
        self.site.mine(self.signed("+2 k > g / V _ V"))
        self.site.mine(self.signed("-1\n-2", base=1, key=THIEF))
        blocks = self.site.ledger.blocks

        def copy():
            return json.loads(json.dumps(blocks))
        b = copy()
        b[1]["gain"] += 5
        self.refused(self.check, b, why="hash does not fit")
        self.reseal(b[1])
        self.refused(self.check, b, why="another gain")
        b = copy()
        b[1]["miner"] = ed25519.public(THIEF).hex()
        self.reseal(b[1])
        self.refused(self.check, b, why="miner's signature")
        b = copy()      # leaves out the first block and puts the second in its place
        b[2] |= {"height": 1, "prev": b[0]["hash"]}
        self.refused(self.check, [b[0], self.reseal(b[2])], why="another ledger")
        b = copy()
        b[0]["min_gain"] = 1
        self.refused(self.check, b, why="block 0")

    def test_receipt_proves_who_was_first(self):
        d = self.signed("+2 k > g / V _ V")
        r = self.site.receipt({"commit": sha256(d["sig"])})
        self.assertEqual((r["height"], r["head"]), (0, self.site.ledger.head["hash"]))
        self.refused(self.site.receipt, {"commit": "x"})

    def test_over_http(self):
        s = server(self.site, 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        base = f"http://127.0.0.1:{s.server_address[1]}"

        def call(path, body=None):
            try:
                with urllib.request.urlopen(base + path, body) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode()
        work = json.loads(call("/work?book=fam-one")[1])
        self.assertIn(("k", "g"), [(x["has"], x["needs"]) for x in work["what_is_still_wrong"]])
        d = {"book": "fam-one", "base": work["base"], "change": "+2 k > g / V _ V ; softening", "secret": "s" * 16}
        self.assertEqual(json.loads(call("/mine", json.dumps(d).encode())[1])["mined"], 1)
        self.assertEqual(call("/mine", json.dumps(d).encode())[0], 409)
        for bad in (b"[]", b"{", b"\xff", b'{"book": 1}', b'{"book": "fam-one", "base": true, "change": ""}'):
            self.assertEqual(call("/mine", bad)[0], 400)
        for path in ("/", "/blocks", "/block/1", "/book/fam-one", "/book/fam-two", "/word?book=fam-one&find=k"):
            status, page = call(path)
            self.assertEqual(status, 200, path)
            self.assertNotIn("<script", page)
        self.assertIn("softening", call("/book/fam-one")[1])
        self.assertEqual(call("/book/none")[0], 404)
        self.assertEqual(call("/work?book=none")[0], 400)
        self.assertNotIn("softening", call("/work?book=fam-one")[1])     # names reach people, not agents
        self.assertEqual(len(call("/ledger")[1].splitlines()), 2)


if __name__ == "__main__":
    unittest.main()

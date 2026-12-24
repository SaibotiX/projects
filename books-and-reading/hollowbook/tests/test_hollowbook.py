"""Run: TMPDIR=<folder on a fast disk> python3 -m unittest discover -s tests

It starts its own practice chains, which takes two to three minutes, longer on a busy machine."""

import http.client
import io
import json
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]

from hollowbook import books, hiding  # noqa: E402
from hollowbook.books import BadBook  # noqa: E402
from hollowbook.chain import Chain, CoinTrouble  # noqa: E402
from hollowbook.shelf import Shelf  # noqa: E402
from hollowbook.web import serve  # noqa: E402

PORT = 28530
TOOLS = HERE.parent.parent / ".tools" / "monero"


class HidingWords(unittest.TestCase):
    def test_every_library_book_yields_24_of_its_own_words_in_reading_order(self):
        for slug, book in books.library().items():
            with self.subTest(slug):
                finds = hiding.choose(book, "both", [])
                spots = [(f["c"], f["p"], f["at"]) for f in finds]
                self.assertEqual(spots, sorted(spots))
                self.assertEqual(len({f["word"] for f in finds}), 24)
                for f in finds:
                    para = book["chapters"][f["c"]]["paras"][f["p"]]
                    self.assertEqual(para[f["at"] :][: len(f["word"])].lower(), f["word"])

    def test_wished_words_are_used_and_unusable_ones_are_refused(self):
        alice = books.library()["alice"]
        words = {f["word"] for f in hiding.choose(alice, "dots", ["Queen", "pepper"])}
        self.assertLessEqual({"queen", "pepper"}, words)
        with self.assertRaisesRegex(BadBook, "cannot carry"):
            hiding.choose(alice, "dots", ["rabbit-hole"])

    def test_a_text_too_short_to_be_safe_is_refused(self):
        short = books.bring(("The queen gave the doctor an orange. " * 300).encode(), "", "", "x")
        with self.assertRaisesRegex(BadBook, "too short"):
            hiding.choose(short, "both", [])


class WithCoins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        data = Path(cls.folder.name)
        cls.chain = Chain(data, TOOLS, PORT + 4)
        cls.addClassCleanup(cls.folder.cleanup)
        cls.addClassCleanup(cls.chain.stop)
        cls.shelf = Shelf(data, cls.chain)
        cls.doors = serve(cls.shelf, PORT, f"http://127.0.0.1:{PORT + 1}")
        cls.addClassCleanup(lambda: [(d.shutdown(), d.server_close()) for d in cls.doors])

    def call(self, port, method, path, body=None, **headers):
        line = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
        self.addCleanup(line.close)
        line.request(method, path, None if body is None else json.dumps(body),
                     {k.replace("_", "-"): v for k, v in headers.items()})
        answer = line.getresponse()
        return answer.status, answer.read()

    def given(self, slug, coins="", **more):
        gift = self.shelf.draft({"slug": slug, "style": "dots", "to": "Mia"} | more)
        self.shelf.bind(gift["id"])
        return self.shelf.fill(gift["id"], coins) if coins else self.shelf.gift(gift["id"])

    @staticmethod
    def dotted(gift, shelf):
        """The words that a person finds in the EPUB by looking for dots."""
        _, content = shelf.epub(gift["id"])
        with zipfile.ZipFile(io.BytesIO(content)) as box:
            order = re.findall(r'idref="(c\d+)"', box.read("EPUB/content.opf").decode())
            pages = [box.read(f"EPUB/{name}.xhtml").decode() for name in order]
        return [a + b for page in pages
                for a, b in re.findall(r'<i class="dot">(.)</i>([^\W\d_]*)', page)]

    def test_monero_itself_reads_the_words_of_every_language_as_a_key(self):
        for slug in ("alice", "karawane", "quatre-vingts-jours", "pinocchio", "quijote"):
            with self.subTest(slug):
                gift = self.given(slug)
                words = [f["word"] for f in gift["finds"]]
                said = self.chain._books.ask("query_key", key_type="mnemonic")["key"]
                self.assertEqual(said.lower().split(), [*words, words[gift["repeat"]]])

    def test_the_epub_alone_opens_the_treasure_in_another_wallet_and_the_giver_sees_it(self):
        gift = self.given("karawane", "0.5", question="Wie hieß das Boot?", answer="Libelle")
        words = self.dotted(gift, self.shelf)
        self.assertEqual(len(words), 24)
        phrase = " ".join([*words, words[gift["repeat"]]])
        self.chain.restore("a-strangers-wallet", phrase, "libelle", gift["height"])
        self.assertEqual(self.chain.balance("a-strangers-wallet")[0], 5 * 10**11)
        self.assertEqual(self.shelf.look(gift["id"])["state"], "full")
        self.chain.empty("a-strangers-wallet", self.chain.address("purse"))
        self.assertEqual(self.shelf.look(gift["id"])["state"], "opened")

    def test_the_reading_room_opens_for_all_words_and_the_answer_only(self):
        gift = self.given("alice", "0.2", question="Our boat?", answer="Dragon Fly")
        room = f"/api/r/{gift['token']}"
        words = [f["word"] for f in gift["finds"]]
        for asked in ({"words": words[:23], "answer": "dragon fly"},
                      {"words": [*words[:22], words[23], words[22]], "answer": "dragon fly"},
                      {"words": words, "answer": "kite"}):
            self.assertEqual(self.call(PORT + 1, "POST", room + "/open", asked)[0], 400)
        good = {"words": [w.upper() for w in words], "answer": " DRAGON  fly", "address": "nonsense"}
        self.assertEqual(json.loads(self.call(PORT + 1, "POST", room + "/open", good)[1])["coins"],
                         "0.2")
        status, said = self.call(PORT + 1, "POST", room + "/claim", good)
        self.assertEqual((status, "not a Monero address" in said.decode()), (400, True))
        good["address"] = "practice"
        self.assertEqual(self.call(PORT + 1, "POST", room + "/claim", good)[0], 200)
        self.assertEqual(self.shelf.look(gift["id"])["state"], "opened")

    def test_coins_come_back_and_a_filled_book_cannot_be_thrown_away(self):
        gift = self.given("happy-prince", "0.3")
        with self.assertRaisesRegex(CoinTrouble, "Take them back first"):
            self.shelf.remove(gift["id"])
        self.assertEqual(self.shelf.take_back(gift["id"])["state"], "back")
        self.shelf.remove(gift["id"])
        self.assertEqual(self.call(PORT + 1, "GET", f"/api/r/{gift['token']}")[0], 404)

    def test_books_and_coins_are_still_there_after_closing_and_opening_again(self):
        with tempfile.TemporaryDirectory() as folder:
            chain = Chain(Path(folder), TOOLS, PORT + 8)
            try:
                shelf = Shelf(Path(folder), chain)
                gift = shelf.draft({"slug": "alice", "style": "gaps"})
                shelf.bind(gift["id"])
                shelf.fill(gift["id"], "0.4")
                chain.stop()
                chain = Chain(Path(folder), TOOLS, PORT + 8)
                seen = Shelf(Path(folder), chain).look(gift["id"])
                self.assertEqual((seen["state"], seen["coins"]), ("full", "0.4"))
            finally:
                chain.stop()

    def test_the_doors_keep_strangers_out(self):
        gift = self.given("alice")
        self.assertEqual(self.call(PORT, "GET", "/api/start", Host="evil.example:80")[0], 403)
        self.assertEqual(self.call(PORT, "POST", "/api/draft", {}, Origin="http://evil.example")[0],
                         403)
        for path in ("/", "/api/start", "/api/purse", f"/api/gift/{gift['id']}",
                     f"/gift/{gift['id']}/book.epub", "/static/../../start.py"):
            self.assertEqual(self.call(PORT + 1, "GET", path)[0], 404, path)
        said = self.call(PORT + 1, "GET", f"/api/r/{gift['token']}")[1].decode()
        self.assertNotIn(gift["address"] or "?", said)

    def test_a_story_of_ones_own_becomes_a_book_from_text_and_from_epub(self):
        tale = (books.LIBRARY / "the-library-boat.txt").read_text(encoding="utf8")
        own = self.shelf.bring(tale.replace("Ida", "<b>Ida</b>").encode(), "Our tale", "")
        gift = self.given(own["slug"])
        self.assertIn("&lt;b&gt;Ida&lt;/b&gt;", self.shelf.printed(gift["id"]))
        _, epub = self.shelf.epub(gift["id"])
        again = self.shelf.bring(epub, "", "")
        self.assertEqual((again["title"], again["language"]), ("Our tale", "English"))
        with self.assertRaisesRegex(BadBook, "could not be read"):
            self.shelf.bring(b"PK\x03\x04 broken", "", "")


if __name__ == "__main__":
    unittest.main()

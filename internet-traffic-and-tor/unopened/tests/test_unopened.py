"""Behaviour of the listener, the evenings, the tickets and the check, over real connections on this computer."""

import gzip
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "vendor"), str(HERE / "web")]

import fill_pages  # noqa: E402
from unopened import case, check, library, listener, monero, phone, tickets, wire  # noqa: E402

LIBRARY, WIRE, PRACTICE = 29670, 29671, 29672


def background(work):
    threading.Thread(target=work, daemon=True).start()


class OnTheWire(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        keys = library.keys(Path(cls.folder.name))
        cls.shelf = library.Shelf(HERE / "library" / "topics.json", [{"answer": "Yes, but slowly."}])
        cls.server, line = library.Server(LIBRARY, cls.shelf, keys), wire.Wire(WIRE, LIBRARY)
        background(cls.server.serve_forever)
        background(line.run)
        trust = phone.sealed(keys[0])
        cls.new_phone = staticmethod(lambda: phone.Phone(line, WIRE, trust))
        cls.own = cls.new_phone()
        cls.ear = listener.Listener(cls.own)

    def phone(self):
        made = self.new_phone()
        self.addCleanup(made.hang_up)
        return made

    @classmethod
    def tearDownClass(cls):
        cls.own.hang_up()
        cls.server.shutdown()
        cls.server.server_close()
        cls.folder.cleanup()

    def test_a_typed_word_is_read_from_sizes_alone(self):
        for word in ("hiv", "hair loss", "depression"):
            hand, reading = self.phone(), listener.Reading(self.ear)
            for end in range(1, len(word) + 1):
                reading.hear(hand.suggest(word[:end])[1])
            self.assertEqual(reading.guess(), {"length": len(word), "fits": [word], "lost": 0})

    def test_letters_taken_back_are_followed(self):
        hand, reading = self.phone(), listener.Reading(self.ear)
        for typed in ("h", "hi", "hip", "hi", "hiv"):
            reading.hear(hand.suggest(typed)[1])
        self.assertEqual(reading.guess()["fits"], ["hiv"])

    def test_filled_envelopes_weigh_the_same_for_every_word(self):
        hand = self.phone()
        seen = {listener.weight(hand.suggest(word, 1024)[1]) for word in ("a", "hiv", "hair loss", "qqq")}
        self.assertEqual(len(seen), 1)

    def test_a_page_arrives_whole_and_its_weight_is_noted(self):
        text, seen = self.phone().topic("hiv")
        self.assertIn("<h1>HIV</h1>", text)
        self.assertEqual(self.ear.pages(self.shelf.topics)["hiv"], listener.weight(seen))

    def test_the_machine_shows_the_length_of_every_word(self):
        _, seen = self.phone().get("/machine/0")
        self.assertEqual([size - 23 for size in seen["down"][1:-1]], [4, 3, 7])

    def test_only_one_chain_of_pages_fits_an_evening(self):
        cases = case.Cases(self.shelf, self.ear, self.phone())
        for number in (1, 2, 3):
            evening = cases.evening(number)
            self.assertEqual(cases.chains([letter["weight"] for letter in evening["letters"]]), [evening["walk"]])


class Purse:
    """A wallet that holds what the test puts in."""

    def __init__(self):
        self.moves, self.sent, self.trouble = [], [], None

    def __call__(self, method, **asked):
        if method == "create_address":
            return {"address": "8abc", "address_index": 7}
        if method == "get_transfers":
            return {"in": self.moves}
        if method == "validate_address":
            return {"valid": asked["address"] == "good"}
        if self.trouble:
            raise self.trouble
        self.sent.append(asked["destinations"][0]["amount"])
        return {}


class Counting(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)
        self.desk, self.purse = tickets.Tickets(self.path / "tickets.json"), Purse()
        self.desk.wallet = self.purse
        self.code = self.desk.issue()

    def pay(self, amount, unlock_time=0):
        self.purse.moves.append({"amount": amount, "unlock_time": unlock_time})

    def test_every_amount_buys_pages_and_a_locked_coin_buys_none(self):
        self.pay(tickets.PRICE // 2)
        self.pay(tickets.PRICE * 2)
        self.pay(tickets.PRICE, unlock_time=99999)
        self.assertEqual(self.desk.look(self.code.lower().replace("-", " "))["pages"], tickets.PAGES * 5 // 2)

    def test_what_is_left_goes_back_once(self):
        self.pay(tickets.PRICE)
        self.desk.take(self.code, 100)
        self.desk.give_back(self.code, "good")
        self.assertEqual(self.purse.sent, [tickets.PRICE - 100 * tickets.EACH])
        with self.assertRaises(tickets.Trouble):
            self.desk.give_back(self.code, "good")

    def test_a_refused_transfer_keeps_the_pages_and_a_silent_one_does_not_pay_twice(self):
        self.pay(tickets.PRICE)
        self.purse.trouble = monero.MoneyError("not enough unlocked money")
        with self.assertRaises(tickets.Trouble):
            self.desk.give_back(self.code, "good")
        self.assertEqual(self.desk.look(self.code)["pages"], tickets.PAGES)
        self.purse.trouble = monero.Silence("no answer")
        with self.assertRaises(tickets.Trouble):
            self.desk.give_back(self.code, "good")
        self.assertEqual(self.desk.look(self.code)["pages"], 0)


class Weighing(Counting):
    @classmethod
    def setUpClass(cls):
        cls.site = check.practice_site(PRACTICE, HERE / "library" / "advice.json")
        background(cls.site.serve_forever)

    @classmethod
    def tearDownClass(cls):
        cls.site.shutdown()
        cls.site.server_close()

    def setUp(self):
        super().setUp()
        self.checks = check.Checks(self.path / "checks", self.desk, f"http://127.0.0.1:{PRACTICE}")

    def weigh(self, code):
        name = self.checks.begin(self.checks.practice)
        self.checks.weigh(name, code)
        while self.checks.find(name)["state"] == "weighing":
            time.sleep(0.05)
        return self.checks.find(name)

    def test_ten_pages_are_free(self):
        done = self.weigh("")
        self.assertEqual((done["state"], len(done["pages"]), done["more"]), ("done", 10, True))

    def test_a_ticket_pays_only_for_pages_weighed(self):
        self.pay(tickets.PRICE)
        done = self.weigh(self.code)
        self.assertEqual((len(done["pages"]), done["more"]), (24, False))
        self.assertEqual(self.desk.look(self.code)["pages"], tickets.PAGES - 14)

    def test_a_check_cut_short_gives_its_pages_back(self):
        self.pay(tickets.PRICE)
        name = self.checks.begin(self.checks.practice)
        cut = {**self.checks.find(name), "state": "weighing"}
        cut["ticket"], cut["aside"] = self.desk.take(self.code, 200)
        (self.path / "checks" / f"{name}.json").write_text(json.dumps(cut))
        again = check.Checks(self.path / "checks", self.desk, self.checks.practice)
        self.assertEqual(again.find(name)["state"], "trouble")
        self.assertEqual(self.desk.look(self.code)["pages"], tickets.PAGES)

    def test_private_addresses_are_refused(self):
        for address in ("http://127.0.0.1:29655", "http://localhost", "http://[::1]/", "http://169.254.169.254/", "http://10.0.0.1"):
            name = self.checks.begin(address)
            with self.assertRaises(tickets.Trouble, msg=address):
                self.checks.weigh(name, "")
            self.assertEqual(self.checks.find(name)["state"], "prove")


class Filling(unittest.TestCase):
    def test_filled_pages_weigh_a_multiple_of_the_step_and_read_the_same(self):
        for length in (0, 10, 990, 5000):
            page = ("<p>" + "word " * length).encode()
            for packed in (True, False):
                def site(_, start):
                    start("200 OK", [("Content-Type", "text/html"), ("Content-Length", str(len(page)))])
                    return [page]
                said = {}
                body = b"".join(fill_pages.Filled(site, 2048)({"REQUEST_METHOD": "GET", "HTTP_ACCEPT_ENCODING": "gzip" if packed else ""},
                                                              lambda status, headers: said.update(headers=headers)))
                self.assertEqual((sum(len(n) + len(v) + 4 for n, v in said["headers"]) + len(body)) % 2048, 0)
                self.assertTrue((gzip.decompress(body) if packed else body).startswith(page))


if __name__ == "__main__":
    unittest.main()

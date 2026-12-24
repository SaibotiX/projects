"""Behaviour of the flat, the door, the address book and the till. No outside network; time is told, not waited for."""

import asyncio
import gzip
import json
import socket
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]

from housemates import book, clock, door, house, names, talk, web  # noqa: E402
from seller import shop, till  # noqa: E402

DAY, HOUR = 86400, 3600
MONDAY = 1_780_272_000  # a Monday, midnight
TV, LAMP, PHONE = "127.66.1.1", "127.66.1.2", "127.66.1.3"
ADS, FILMS, MAKER = "notes.admira.example", "films.kinolino.example", "hello.vestra.example"


class Home:
    """A flat with a clock that stands still, without any network."""

    def __init__(self, folder):
        self.folder, self.time = folder, clock.PracticeClock(MONDAY)
        self.open()
        self.house.facts["listen_until"] = MONDAY

    def open(self):
        self.house = house.House(self.folder, self.time, book.Book(self.folder))
        self.talk = talk.Talk(self.house)

    def add(self, who, name, kind):
        self.house.things[who] = {"id": who, "name": name, "kind": kind, "number": "1", "room": "", "person": kind == "phone",
                                  "first": self.time.now(), "last": self.time.now(), "introduced": True}

    def write(self, who, name, at=None):
        if at is not None:
            self.time.set(at)
        allowed = self.house.asks(who, name)
        self.talk.tick()
        return allowed

    def said(self, since=0):
        return [" ".join(n["text"]) for n in self.house.lines if n["id"] > since]


class Case(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.addCleanup(self._folder.cleanup)
        self.home = Home(Path(self._folder.name))

    def settled_television(self, days=10):
        """A television with a habit: maker and films every evening at eight."""
        home = self.home
        home.add(TV, "Television", "television")
        for n in range(days):
            for minute, name in enumerate((MAKER, FILMS, FILMS, FILMS)):
                home.write(TV, name, MONDAY + n * DAY + 20 * HOUR + minute * 60)
        return home.house.count


class Silence(Case):
    def test_a_habit_is_not_worth_a_line(self):
        early = self.settled_television(3)
        self.settled_television(30)
        self.assertEqual(self.home.said(early), [])

    def test_somebody_new_is_worth_one_line_and_no_second(self):
        before, start = self.settled_television(), MONDAY + 10 * DAY + 20 * HOUR
        self.home.write(TV, ADS, start)
        self.home.write(TV, ADS, start + 5)
        self.home.write(TV, "other.admira.example", start + 9)
        said = self.home.said(before)
        self.assertEqual(len(said), 1)
        self.assertIn("Admira", said[0])

    def test_after_two_new_acquaintances_a_day_the_rest_waits_for_the_summary(self):
        before, start = self.settled_television(), MONDAY + 10 * DAY + 20 * HOUR
        for n in range(6):
            self.home.write(TV, f"shop{n}.test{n}.example", start + n * 5)
        self.assertEqual(len(self.home.said(before)), 2)
        self.home.talk.digest(0, 0, True)
        self.assertIn("four more", self.home.said()[-1])

    def test_a_rented_computer_is_no_news(self):
        before = self.settled_television()
        self.home.write(TV, "d1234.cloudfront.net", MONDAY + 10 * DAY + 20 * HOUR)
        self.assertEqual(self.home.said(before), [])

    def test_an_hour_at_which_it_never_wrote_is_told_and_that_the_phone_slept(self):
        before = self.settled_television()
        self.home.add(PHONE, "Your phone", "phone")
        night = MONDAY + 10 * DAY + 3 * HOUR + 12 * 60
        self.home.write(TV, FILMS, night)
        self.home.time.set(night + 600)
        self.home.talk.tick()
        line = self.home.house.lines[-1]
        self.assertEqual(len(self.home.said(before)), 1)
        self.assertTrue(line["alarm"])
        self.assertIn("asleep", " ".join(line["text"]))
        self.home.talk.answer(line["id"], 1)  # "That is all right"
        before = self.home.house.count
        self.home.write(TV, FILMS, night + DAY)
        self.home.time.set(night + DAY + 600)
        self.home.talk.tick()
        self.assertEqual(self.home.said(before), [])


class Answers(Case):
    def forbid_admira(self):
        self.settled_television()
        start = MONDAY + 10 * DAY + 20 * HOUR
        self.home.write(TV, ADS, start)
        line = self.home.house.lines[-1]
        choice = next(i for i, a in enumerate(line["asks"]) if a["say"].startswith("Not to"))
        self.home.talk.answer(line["id"], choice)
        return start

    def test_the_answer_is_the_rule_also_after_a_restart_until_it_is_undone(self):
        start = self.forbid_admira()
        self.assertFalse(self.home.write(TV, ADS, start + 10))
        self.assertTrue(self.home.write(TV, FILMS, start + 11))
        self.assertTrue(self.home.write(LAMP, ADS, start + 12), "the rule is for the television only")
        self.home.open()  # nothing was saved after the answer: the rule must be on the disk already
        self.assertFalse(self.home.write(TV, "more.admira.example", start + 20))
        self.home.talk.undo(self.home.house.rules[0]["id"])
        self.assertTrue(self.home.write(TV, ADS, start + 30))

    def test_what_still_works_is_told_only_from_what_happened_since(self):
        start = self.forbid_admira()
        for n in range(1, 5):
            self.home.write(TV, ADS, start + n * 5)
        report = self.home.said()[-1]
        self.assertIn("The door says no each time", report)
        self.assertNotIn("Kinolino", report, "nothing was heard of the films since the rule")

    def test_a_forbidden_name_behind_another_name_is_refused(self):
        self.forbid_admira()
        self.assertFalse(self.home.house.leads(TV, "innocent.vestra.example", [ADS], ["127.77.0.11"]))

    def test_an_address_known_by_heart_is_refused_when_the_letter_passes_the_door(self):
        self.settled_television()
        self.home.house.leads(TV, ADS, [], ["127.77.0.11"])
        self.forbid_admira()
        self.assertIs(self.home.house.connects(TV, "127.77.0.11"), False)

    def test_a_new_address_book_does_not_lose_a_rule(self):
        self.home.add(TV, "Television", "television")
        self.home.write(TV, "api.roku-things.com", MONDAY)
        self.home.talk.forbid(TV, "roku-things.com")
        whole = {"made": "2026-01-01", "shelves": [{"name": "", "source": "x", "url": "", "licence": "",
                                                    "entries": {"roku-things.com": {"who": "Roku", "kind": "company"}}}]}
        (self.home.folder / "book.json.gz").write_bytes(gzip.compress(json.dumps(whole).encode()))
        self.home.house.book.load()
        self.home.house.regroup()
        self.assertFalse(self.home.write(TV, "api.roku-things.com", MONDAY + 60))

    def test_a_persons_phone_is_forgotten_and_never_reported(self):
        self.home.write(PHONE, ADS, MONDAY)
        self.home.talk.person(PHONE)
        self.home.write(PHONE, "secret.vestra.example", MONDAY + 60)
        self.home.house.save()
        kept = (self.home.folder / "house.json").read_text()
        self.assertEqual(self.home.house.contacts, {})
        self.assertNotIn("secret.vestra", kept)


class HotAndCold(Case):
    def test_the_plug_that_silences_the_stranger_names_it(self):
        self.settled_television(1)
        self.home.house.facts["greeted"] = True
        for n in range(8):
            self.home.write(LAMP, "here.lumo.example", MONDAY + DAY + n * 5)
        self.home.talk.answer(self.home.house.lines[-1]["id"], 0)  # "Who are you?"
        self.home.talk.pull("Fridge")
        self.home.write(LAMP, "here.lumo.example", MONDAY + DAY + 40)
        self.assertIn("Cold", self.home.said()[-1])
        self.home.talk.pull("Bedside lamp")
        self.home.time.set(MONDAY + DAY + 60)
        self.home.talk.tick()
        self.assertEqual(self.home.house.things[LAMP]["name"], "Bedside lamp")


class TheDoor(Case):
    """Over real sockets on 127.x addresses."""

    DOOR, used = "127.0.0.1", 29730

    def setUp(self):
        super().setUp()
        first = TheDoor.used  # a stopped loop keeps its ports, so every test has its own
        TheDoor.used += 4
        self.WAY, self.questions, self.letters, self.OUTSIDE = ("127.77.1.53", first), first + 1, first + 2, ("127.77.1.10", first + 3)
        self.home.add(TV, "Television", "television")
        self.loop, ready = asyncio.new_event_loop(), threading.Event()

        class Ways(asyncio.DatagramProtocol):
            def connection_made(self, transport):
                self.transport = transport

            def datagram_received(self, data, sender):
                self.transport.sendto(names.Question(data).answer([socket.inet_aton("127.77.1.10")]), sender)

        async def quiet(reader, writer):
            await reader.read()
            writer.close()

        async def work():
            await self.loop.create_datagram_endpoint(Ways, self.WAY)
            await asyncio.start_server(quiet, *self.OUTSIDE)
            await door.Door(self.home.house, self.WAY).open(self.DOOR, self.questions, self.letters)
            ready.set()
        self.loop.create_task(work())
        thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        thread.start()
        self.assertTrue(ready.wait(10))

        async def end():
            for task in asyncio.all_tasks() - {asyncio.current_task()}:
                task.cancel()
        self.addCleanup(thread.join)
        self.addCleanup(lambda: (asyncio.run_coroutine_threadsafe(end(), self.loop).result(), self.loop.call_soon_threadsafe(self.loop.stop)))

    def ask(self, name):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
            line.bind((TV, 0))
            line.settimeout(10)
            line.sendto(names.ask(name, 7), (self.DOOR, self.questions))
            return names.read(line.recv(999))[2]

    def test_the_way_is_told_until_it_is_forbidden(self):
        self.assertEqual(self.ask(ADS), ["127.77.1.10"])
        self.home.talk.forbid(TV, "Admira/advertising")
        self.assertEqual(self.ask(ADS), ["0.0.0.0"])

    def test_an_open_line_is_cut_when_the_rule_comes(self):
        self.ask(ADS)
        with socket.create_connection((self.DOOR, self.letters), timeout=10, source_address=(TV, 0)) as line:
            line.sendall(b"\5\1\0\5\1\0\1" + socket.inet_aton(self.OUTSIDE[0]) + struct.pack("!H", self.OUTSIDE[1]))
            answer = b""
            while len(answer) < 12:
                answer += line.recv(12 - len(answer))
            self.assertEqual(answer[3], 0)
            self.home.talk.forbid(TV, "Admira/advertising")
            try:
                self.assertEqual(line.recv(10), b"")
            except ConnectionResetError:
                pass  # cut hard, which is as good


class ThePage(Case):
    def test_in_a_real_home_other_computers_need_the_house_code(self):
        page = web.Page(("127.0.0.1", 29746), self.home.house, self.home.talk, None, home={"listen": "192.168.1.2"})
        self.addCleanup(page.server.server_close)
        code = self.home.house.facts["code"]
        self.assertFalse(page.may_enter("192.168.1.7", ""))
        self.assertTrue(page.may_enter("192.168.1.7", code))
        for _ in range(5):
            self.assertFalse(page.try_code("192.168.1.8", "WRONG"))
        self.assertFalse(page.try_code("192.168.1.8", code), "who guesses must wait")
        self.assertTrue(page.try_code("192.168.1.7", code.lower()))


class PaidBook(Case):
    class Wallet:
        def __init__(self):
            self.moves, self.sent = [], []

        def __call__(self, method, **asked):
            if method == "create_address":
                return {"address": "8practice", "address_index": 1}
            if method == "get_transfers":
                return {"in": self.moves}
            if method == "validate_address":
                return {"valid": True}
            self.sent.append(asked)
            return {}

        def pay(self, amount):
            self.moves.append({"txid": str(len(self.moves)), "amount": amount, "unlock_time": 0})

    def setUp(self):
        super().setUp()
        self.now, self.wallet = 1000.0, self.Wallet()
        self.till = till.Till(self.home.folder / "tickets.json", lambda: self.now)
        self.till.wallet = self.wallet
        self.code = self.till.issue()["code"]

    def test_every_payment_counts_as_time_small_or_late(self):
        with self.assertRaises(till.Trouble):
            self.till.check(self.code)
        self.wallet.pay(till.PRICE // 2)
        self.assertAlmostEqual(self.till.look(self.code)["until"], self.now + till.YEAR / 2, delta=60)
        self.now += till.YEAR
        with self.assertRaises(till.Trouble):
            self.till.check(self.code)
        self.wallet.pay(till.PRICE * 2)
        self.assertAlmostEqual(self.till.look(self.code)["until"], self.now + till.YEAR * 2, delta=60)

    def test_unused_time_is_paid_back_once(self):
        self.wallet.pay(till.PRICE)
        self.till.look(self.code)
        self.now += till.YEAR / 4
        self.till.give_back(self.code, "8mine")
        self.assertAlmostEqual(self.wallet.sent[0]["destinations"][0]["amount"], till.PRICE * 3 / 4, delta=10**6)
        with self.assertRaises(till.Trouble):
            self.till.give_back(self.code, "8mine")

    def test_the_seller_learns_the_ticket_and_nothing_of_the_home(self):
        self.settled_television()
        self.wallet.pay(till.PRICE)
        desk = shop.shop(("127.0.0.1", 29745), self.till)
        threading.Thread(target=desk.serve_forever, daemon=True).start()
        self.addCleanup(desk.server_close)
        self.addCleanup(desk.shutdown)
        seller = book.Seller("http://127.0.0.1:29745")
        seller.fetch(self.code, self.home.house.book)
        self.assertEqual(json.loads(seller.sent.split("\n\n")[1]), {"code": self.code})
        self.assertTrue(self.home.house.book.whole)
        self.assertEqual((self.home.folder / "book.json.gz").read_bytes(), shop.BOOK.read_bytes())


if __name__ == "__main__":
    unittest.main()

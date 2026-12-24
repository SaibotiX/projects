"""What a visitor and the person at the desk can observe, over real connections. Needs no Monero."""

import http.client
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "vendor")]

from byhand import callers, desk, door, store, takehome, till, wire  # noqa: E402

PORT = 29240
PAGE = "HTTP/1.1 200 OK\nContent-Type: text/plain\n\nHello"


def until(ready, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := ready():
            return found
        time.sleep(0.02)
    raise AssertionError("it did not happen in time")


class Desk(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store = store.Store(self.folder.name)
        self.desks = desk.Desks(self.store)
        self.open = True
        self.door = door.Door(self.desks, "test", lambda _: self.open)
        self.addCleanup(door.shut, self.door.listen(PORT))
        self.practice, _ = self.desks.make("practice", None)
        self.practice.watchers.append("127.0.0.1")
        self.house, self.key = self.desks.make("house", "cottage")
        self.host = f"practice-{self.practice.id}.test"

    def visit(self, target, host=None, method="GET", body=None, **headers):
        """A visitor who waits in the background; the result appears in the list."""
        got = []

        def run():
            line = http.client.HTTPConnection("127.0.0.1", PORT, timeout=20)
            line.request(method, target, body, {"Host": host or self.host, **headers})
            answer = line.getresponse()
            got.append((answer.status, answer.read().decode(), dict(answer.getheaders())))
            line.close()
        threading.Thread(target=run, daemon=True).start()
        return got

    def letter(self, at, target):
        return until(lambda: next((e for e in at.waiting() if e.request.target == target), None))

    def test_a_visitor_gets_exactly_what_was_typed(self):
        got = self.visit("/")
        self.practice.answer(self.letter(self.practice, "/").id, None, PAGE)
        self.assertEqual(until(lambda: got)[0][:2], (200, "Hello"))
        self.assertIn("hello", self.practice.ticks())

    def test_a_line_stays_up_only_when_the_end_of_the_reply_is_known(self):
        self.assertEqual(wire.ending("GET", "HTTP/1.1", wire.typed(PAGE)), "close")
        self.assertEqual(wire.ending("GET", "HTTP/1.1", wire.typed(PAGE, True)), "keep")
        self.assertEqual(wire.ending("GET", "HTTP/1.1", wire.typed("HTTP/1.1 200 OK\nContent-Length: 9\n\nHello")), "short")
        parcels = "HTTP/1.1 200 OK\nTransfer-Encoding: chunked\n\n5\nHello\n0\n\n"
        self.assertEqual(wire.ending("GET", "HTTP/1.1", wire.typed(parcels)), "keep")
        self.assertEqual(wire.ending("GET", "HTTP/1.1", wire.typed(parcels.replace("5", "4"))), "short")

    def test_a_house_rings_only_for_somebody_who_pressed_the_button_and_keeps_the_answer(self):
        host = "cottage.house.test"
        first = self.visit("/Where-is-the-key", host)
        self.assertEqual(until(lambda: first)[0][0], 404)
        self.assertEqual(self.house.questions(), [])
        rung = self.visit("/.ring", host, "POST", "to=%2FWhere-is-the-key")
        self.assertIn("rang=yes", until(lambda: rung)[0][2]["Set-Cookie"])
        both = [self.visit("/Where-is-the-key", host, Cookie="rang=yes"), self.visit("/where-is-the-KEY/", host, Cookie="rang=yes")]
        until(lambda: len(self.house.waiting()) == 2)
        self.house.answer(self.house.waiting()[0].id, None, PAGE, keep=True)
        for got in both:
            self.assertEqual(until(lambda got=got: got)[0][1], "Hello")
        later = self.visit("/WHERE-is-the-key", host)
        self.assertEqual(until(lambda: later)[0][1], "Hello")
        self.assertEqual(self.house.questions(), [])

    def test_a_ring_cannot_lead_to_another_site(self):
        for to in ("%2F%2Fevil.example", "https%3A%2F%2Fevil.example", "%2Fx%0D%0ASet-Cookie%3A+a%3Db"):
            rung = self.visit("/.ring", "cottage.house.test", "POST", "to=" + to)
            headers = until(lambda rung=rung: rung)[0][2]
            self.assertRegex(headers["Location"], r"^/(?!/)[^\r\n]*$")
            self.assertIn("rang=yes", headers["Set-Cookie"])

    def test_an_unpaid_house_is_closed(self):
        self.open = False
        got = self.visit("/", "cottage.house.test", Cookie="rang=yes")
        self.assertEqual(until(lambda: got)[0][0], 503)

    def test_the_practice_desk_answers_only_its_own_computer_while_it_is_open(self):
        self.practice.watchers.clear()
        got = self.visit("/")
        self.assertEqual(until(lambda: got)[0][0], 503)

    def test_a_visitor_who_leaves_is_noticed(self):
        with socket.create_connection(("127.0.0.1", PORT)) as line:
            line.sendall(f"GET /gone HTTP/1.1\r\nHost: {self.host}\r\n\r\n".encode())
            letter = self.letter(self.practice, "/gone")
        until(lambda: letter.status == "gone")
        with self.assertRaises(LookupError):
            self.practice.answer(letter.id, None, PAGE)

    def test_a_cookie_is_ticked_only_when_it_comes_back(self):
        got = self.visit("/hall")
        self.practice.answer(self.letter(self.practice, "/hall").id, None, "HTTP/1.1 200 OK\nSet-Cookie: guest=7\n\nHi")
        until(lambda: got)
        self.assertNotIn("cookie", self.practice.ticks())
        self.visit("/again", Cookie="guest=7")
        self.letter(self.practice, "/again")
        self.assertIn("cookie", self.practice.ticks())

    def test_the_joker_is_content_only_with_an_escaped_entry(self):
        for entry, content in (("<script>alert('ha')</script> Tom & Jerry", False),
                               ("&lt;script&gt;alert('ha')&lt;/script&gt; Tom &amp; Jerry", True)):
            callers.invite(self.door, self.practice, "joker", self.host)
            self.practice.answer(self.letter(self.practice, "/guestbook").id, None, "HTTP/1.1 303 See Other\nLocation: /book\nContent-Length: 0\n\n")
            self.practice.answer(self.letter(self.practice, "/book").id, None, f"HTTP/1.1 200 OK\nContent-Type: text/html\n\n<p>Lovely stay! {entry}</p>")
            until(lambda: not self.practice.guest["busy"])
            self.assertEqual(self.practice.guest["good"], content, self.practice.guest["says"])

    def test_the_eager_guest_waits_as_long_as_it_is_told(self):
        callers.invite(self.door, self.practice, "eager", self.host)
        self.practice.answer(self.letter(self.practice, "/numbers").id, None, "HTTP/1.1 429 Too Many Requests\nRetry-After: 2\nContent-Length: 0\n\n")
        start = time.monotonic()
        self.practice.answer(self.letter(self.practice, "/numbers").id, None, PAGE)
        self.assertGreater(time.monotonic() - start, 1.5)
        until(lambda: not self.practice.guest["busy"])
        self.assertTrue(self.practice.guest["good"], self.practice.guest["says"])

    def test_the_server_taken_home_gives_the_same_answers(self):
        self.house.keep("/caf%C3%A9", wire.typed("HTTP/1.1 200 OK\nContent-Type: text/plain; charset=utf-8\n\nCrème"))
        file = Path(self.folder.name, "server.py")
        file.write_text(takehome.server(self.house.pages()).replace('"127.0.0.1", 8000', '"127.0.0.1", 29241'))
        process = subprocess.Popen([sys.executable, "-I", file], stdout=subprocess.PIPE)
        try:
            process.stdout.readline()
            for target, status, text in (("/caf%C3%A9", 200, "Crème"), ("/CAF%C3%A9/", 200, "Crème"), ("/other", 404, "Nobody")):
                line = http.client.HTTPConnection("127.0.0.1", 29241, timeout=5)
                line.request("GET", target)
                answer = line.getresponse()
                self.assertEqual(answer.status, status)
                self.assertIn(text, answer.read().decode())
                line.close()
        finally:
            process.kill()
            process.wait()
            process.stdout.close()


class Wallet:
    """Stands in for the wallet program: it remembers what it was asked to send."""

    def __init__(self):
        self.relayed, self.incoming, self.fail_relay = [], [], False

    def __call__(self, method, **params):
        if method == "create_address":
            return {"address": "8address", "address_index": 1}
        if method == "get_transfers":
            return {"in": self.incoming}
        if method == "validate_address":
            return {"valid": params["address"].startswith("4")}
        if method == "get_balance":
            return {"unlocked_balance": 10**12}
        if method == "transfer":
            return {"tx_hash": "t1", "tx_metadata": json.dumps(params["destinations"])}
        if method == "relay_tx":
            if self.fail_relay:
                raise till.MoneyError("line broke")
            self.relayed.append(params["hex"])
            return {}
        if method == "get_transfer_by_txid":
            raise till.MoneyError("not found")
        raise AssertionError(method)


class Money(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = store.Store(folder.name)
        desks = desk.Desks(self.store)
        self.house, _ = desks.make("house", "cottage")
        self.wallet = Wallet()
        self.till = till.Till(self.store, desks, self.wallet)
        self.till.turn()

    def days(self):
        return (self.till.view(self.house)["until"] - time.time()) / till.DAY

    def pay(self, tx, days, unlock=0):
        self.wallet.incoming.append({"txid": tx, "subaddr_index": {"minor": 1}, "amount": int(days * till.PRICE), "unlock_time": unlock})
        self.till.turn()
        self.till.turn()

    def test_every_amount_buys_its_days_once(self):
        self.pay("a", 0.5)
        self.assertAlmostEqual(self.days(), 0.5, 3)
        self.pay("b", 400)
        self.assertAlmostEqual(self.days(), 400.5, 3)

    def test_a_coin_locked_by_its_sender_buys_nothing(self):
        self.pay("a", 30, unlock=5000)
        self.assertLess(self.days(), 0)

    def test_what_is_left_is_paid_back_once_even_if_the_line_breaks(self):
        self.pay("a", 30)
        with self.assertRaises(LookupError):
            self.till.leave(self.house, "nonsense")
        self.wallet.fail_relay = True
        owed = self.till.leave(self.house, "4home")
        self.assertAlmostEqual(owed / till.PRICE, 30, 3)
        self.till.turn()
        self.wallet.fail_relay = False
        self.till.turn()
        self.till.turn()
        self.assertEqual(self.wallet.relayed, [json.dumps([{"amount": owed, "address": "4home"}])])
        self.assertLess(self.days(), 0)
        with self.assertRaises(LookupError):
            self.till.leave(self.house, "4home")


if __name__ == "__main__":
    unittest.main()

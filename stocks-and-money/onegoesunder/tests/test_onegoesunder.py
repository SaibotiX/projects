"""python3 -m unittest discover -s tests"""

import json
import pathlib
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from onegoesunder import rules
from onegoesunder.check import check
from onegoesunder.hall import Hall
from onegoesunder.server import Server
from onegoesunder.table import Refused


class Evening(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.time, self.today = 0, "2026-01-01"
        self.hall = Hall(self.folder.name + "/book", now=lambda: self.time, day=lambda: self.today)
        self.addCleanup(self.hall.db.close)

    def purse(self, name, loss=180, rounds=10):
        owner = self.hall.new_purse(name, loss, rounds, "10.0.0.1")
        return owner, self.hall.mine(owner)["ticket"]

    def table(self, *tickets, friends=""):
        for n, ticket in enumerate(tickets):
            self.hall.sit(ticket, f"10.0.{n}.1", friends)
        self.time += 20
        self.hall.tick()
        return self.hall.at[tickets[0]][0]

    def play(self, table, price=5):
        """Everybody who is no program asks the same for the first company left."""
        people = [i for i, seat in enumerate(table.seats) if seat["kind"] != "house"]
        for seat in people:
            table.turn(seat, 4, self.time)
        while not table.over:
            step = table.step
            for seat in people:
                table.ask(seat, step, price, table.round.left[0], "because", self.time)
        self.hall.settle(table)
        return self.hall.record(table.number)

    def test_a_round_can_be_checked_and_a_forged_one_is_noticed(self):
        record = self.play(self.table(self.purse("Ada")[1]))
        self.assertIsNone(check(record, self.hall.fleet.seals))
        self.assertEqual(sum(record["steps"][-1]["piles"]), 240)
        for change in ({"under": record["under"] % rules.BOATS + 1}, {"lock": "0" * 64},
                       {"turns": [record["turns"][0] % rules.BOATS + 1] + record["turns"][1:]},
                       {"papers": record["papers"][::-1]}):
            self.assertIsNotNone(check(record | change, self.hall.fleet.seals), change)

    def test_nobody_loses_more_than_the_stake_and_purses_follow_the_table(self):
        owner, ticket = self.purse("Ada", loss=300)
        for _ in range(3):
            before = self.hall.mine(owner)["coins"]
            record = self.play(self.table(ticket), price=0)
            won = self.hall.mine(owner)["coins"] - before
            self.assertEqual(won, record["steps"][-1]["piles"][0] - 60)
            self.assertGreaterEqual(won, -60)

    def test_the_limit_of_the_person_ends_the_evening(self):
        owner, ticket = self.purse("Ada", loss=60, rounds=3)
        with self.assertRaises(Refused):
            for _ in range(4):
                self.play(self.table(ticket))
        self.assertGreaterEqual(self.hall.mine(owner)["net"], -60)

    def test_looser_limits_hold_from_tomorrow_and_tighter_ones_at_once(self):
        owner, _ = self.purse("Ada", loss=180, rounds=10)
        self.hall.set_limits(owner, 300, 3)
        self.assertEqual([self.hall.mine(owner)[k] for k in ("loss", "rounds")], [180, 3])
        self.today = "2026-01-02"
        self.assertEqual([self.hall.mine(owner)[k] for k in ("loss", "rounds")], [300, 3])

    def test_somebody_who_vanishes_does_not_stop_the_others(self):
        table = self.table(self.purse("Ada")[1], self.purse("Bo")[1])
        table.turn(0, 3, self.time)
        for _ in range(30):
            self.time += 200
            self.hall.tick()
        self.assertTrue(table.over)
        self.assertIsNone(check(self.hall.record(table.number), self.hall.fleet.seals))

    def test_names_endings_and_reasons_stay_hidden_until_they_are_due(self):
        table = self.table(self.purse("Ada")[1], self.purse("Bo")[1])
        for seat in (0, 1):
            table.turn(seat, 3, self.time)
        self.assertEqual(table.view()["names"], [None] * rules.BOATS)
        for word in ("seed", "under", "papers", "told"):
            self.assertNotIn(word, table.view(0))
        safe = next(n for n in table.round.left if n != table.round.under)
        for seat in (0, 1):
            table.ask(seat, 1, 0, safe, f"secret {seat}", self.time)
        self.assertEqual(table.view(1)["steps"][0]["why"][:2], ["", "secret 1"])
        self.assertEqual(sum(name is not None for name in table.view()["names"]), 1)

    def test_one_network_has_one_seat_at_the_open_table_but_friends_may_share(self):
        first, second = self.purse("Ada")[1], self.purse("Bo")[1]
        for friends in ("", "pond"):
            for ticket in (first, second):
                self.hall.sit(ticket, "10.0.0.1", friends)
            self.time += 20
            self.hall.tick()
            together = self.hall.at[first][0] is self.hall.at[second][0]
            self.assertEqual(together, friends == "pond")
            for ticket in (first, second):
                if not self.hall.at[ticket][0].over:
                    self.play(self.hall.at[ticket][0])


class Door(unittest.TestCase):
    def test_a_foreign_ai_plays_a_round_by_following_the_addresses(self):
        with tempfile.TemporaryDirectory() as folder:
            server = Server(0, folder)
            server.hall.now = lambda: 10 ** 6      # nobody has to wait for others
            server.hall.tick = lambda: None
            threading.Thread(target=server.serve_forever, daemon=True).start()
            site = f"http://127.0.0.1:{server.server_port}"

            def get(url):
                try:
                    with urllib.request.urlopen(url) as answer:
                        return answer.read().decode()
                except urllib.error.HTTPError as error:
                    return error.read().decode()
            owner = server.hall.new_purse("Ada", 180, 10, "x")
            ticket = server.hall.mine(owner)["ticket"]
            self.assertIn(f"{site}/ai/{ticket}/sit", get(f"{site}/ai/{ticket}"))
            server.hall.sit(ticket, "x", "")
            server.hall.waiting[0]["since"] = 0
            with server.hall.lock:
                server.hall._fill()
            text = get(f"{site}/ai/{ticket}/look")
            text = get(f"{site}/ai/{ticket}/turn?round=1&by=7")
            step = 1
            while "The round is over" not in text:
                for odd in ("price=a+lot&company=1", "price=99&company=1", "price=3&company=77", "price=3"):
                    self.assertIn("Not counted", get(f"{site}/ai/{ticket}/ask?round=1&step={step}&{odd}"))
                left = text.split("Still in the harbour")[1].split(": ")[1].split(".")[0].split(", ")
                why = urllib.parse.quote("<script>alert(1)</script>")
                text = get(f"{site}/ai/{ticket}/ask?round=1&step={step}&price=2&company={left[0]}&why={why}")
                step += 1
            record = json.loads(get(f"{site}/api/round?number=1"))
            self.assertEqual(record["steps"][0]["why"][0], "<script>alert(1)</script>")
            self.assertIsNone(check(record, json.loads(get(f"{site}/api/seals"))))
            server.shutdown()
            server.server_close()
            server.hall.db.close()


if __name__ == "__main__":
    unittest.main()

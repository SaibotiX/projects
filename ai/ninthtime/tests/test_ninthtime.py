"""python3 -m unittest discover -s tests"""

import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from threading import Thread

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ninthtime import measures, pages, sources, things
from ninthtime.desk import Desk, ExampleDesk, Refused
from ninthtime.server import Server

DAY = 86400
T0 = 1_700_000_000


def asked(text, *days, kind="search", source="firefox"):
    return [sources.Event(T0 + d * DAY, kind, text, source=source) for d in days]


def found(*events):
    return things.forgotten(things.gather([e for es in events for e in es]))


class Finding(unittest.TestCase):
    def test_asked_again_after_pauses_is_found_and_one_busy_week_is_not(self):
        got = found(asked("how long to boil an egg", 0, 40, 90), asked("porto night train", 0, 1, 2, 3, 4))
        self.assertEqual([t.label for t in got], ["how long to boil an egg"])

    def test_other_wordings_are_the_same_question_and_other_numbers_are_not(self):
        got = found(asked("how long to boil an egg", 0), asked("boiled eggs how long", 40),
                    asked("how long boil egg", 90), asked("a4 paper size", 0, 50), asked("a5 paper size", 99))
        self.assertEqual([len(t.days) for t in got], [3])

    def test_conversions_become_one_ladder(self):
        [t] = found(asked("180 c to f", 0), asked("350 f to c", 30), asked("200 celsius in fahrenheit", 70))
        self.assertEqual(t.group, "measures")
        rungs = {r["a"]: r["b"] for r in Desk._ladder(t)["rungs"] if r["asked"]}
        self.assertEqual(rungs, {"177": "350", "180": "356", "200": "392"})

    def test_going_to_a_site_is_not_a_question(self):
        self.assertEqual(found(asked("gmail", 0, 20, 40, 60)), [])

    def test_changing_and_private_things_are_kept_apart(self):
        [a] = found(asked("weather porto tomorrow", 0, 20, 40))
        self.assertEqual(a.group, "changes")
        [b] = found(asked("am i drinking too much", 0, 20, 40))
        self.assertTrue(b.covered)


class Measures(unittest.TestCase):
    def test_conversions(self):
        for text, a, b in [("3/4 cup to ml", .75, 177.44), ("how many cm in an inch", 1, 2.54),
                           ("60 mph in km/h", 60, 96.56), ("8 oz to ml", 8, 236.59)]:
            x, y, n = measures.parse(text)
            self.assertAlmostEqual(measures.convert(n or 1, x, y), b, 2, text)
        self.assertIsNone(measures.parse("1 cup flour to g"))
        self.assertIsNone(measures.parse("cup to g"))


class Readers(unittest.TestCase):
    def read(self, name, text):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            return sources.read(path)

    def test_koreader(self):
        got = self.read("lookup_history.lua", '''LookupHistoryEntry{
            ["index"] = "lookup_history", ["data"] = { [1] = { ["book_title"] = "Emma",
            ["time"] = 1700000000, ["word"] = "whence", } } }''')
        self.assertEqual([(e.t, e.text, e.source) for e in got], [(1700000000, "whence", "koreader")])

    def test_claude_and_google(self):
        got = self.read("conversations.json", json.dumps([{"chat_messages": [
            {"sender": "human", "text": "chmod 644?", "created_at": "2025-01-02T10:00:00Z"},
            {"sender": "assistant", "text": "Owner writes.", "created_at": "2025-01-02T10:00:09Z"}]}]))
        self.assertEqual([(e.text, e.context) for e in got], [("chmod 644?", "Owner writes.")])
        got = self.read("MyActivity.json", json.dumps([{"title": "x", "time": "2025-01-02T10:00:00.123Z",
                                                        "titleUrl": "https://www.google.com/search?q=egg+time"}]))
        self.assertEqual(got[0].text, "egg time")

    def test_an_unknown_file_says_what_can_be_read(self):
        with self.assertRaisesRegex(sources.Unreadable, "I can read"):
            self.read("letter.txt", "Dear Nora")


class Pages(unittest.TestCase):
    def test_lines_that_answer_come_first_and_menus_do_not_come(self):
        html = ("<nav>boil egg shop</nav><p>Eggs are laid by hens. Boil an egg for 7 minutes if the "
                "yolk should stay soft.</p><script>boil egg 9</script>")
        got = pages.from_html(html, ["how long to boil an egg"])
        self.assertEqual(got[0], "Boil an egg for 7 minutes if the yolk should stay soft.")
        self.assertFalse(any("shop" in g or "9" in g for g in got))

    def test_pages_in_the_own_network_are_left_alone(self):
        for url in ("http://127.0.0.1:1/x", "http://192.168.1.1/reboot", "file:///etc/passwd"):
            with self.assertRaises(pages.NoPage):
                pages.fetch(url)


class Wall(unittest.TestCase):
    def setUp(self):
        self.desk = ExampleDesk()

    def card(self, start, answer="x"):
        t = next(t for t in self.desk.state()["things"] if t.get("label", "").startswith(start))
        self.desk.write(t["id"], t["label"], answer, "Kitchen")

    def fates(self):
        return {c["question"]: c["verdict"] and c["verdict"]["say"] for c in self.desk.state()["cards"]}

    def test_a_sheet_is_judged_by_later_history(self):
        with self.assertRaises(Refused):
            self.desk.wait()
        self.card("git undo")
        self.card("which side")
        self.card("US cup", "")
        self.desk.hang("Kitchen")
        self.assertEqual(set(self.fates().values()), {"early"})
        self.desk.wait()
        fates = self.fates()
        self.assertEqual(fates["US cup in ml"], "again")
        # Asked about every three months, so ten quiet weeks prove nothing yet.
        self.assertEqual(fates["git undo last commit keep changes"], "early")

    def test_without_its_history_a_card_is_not_judged(self):
        self.card("git undo")
        self.desk.hang("Kitchen")
        self.desk.forget()
        self.assertEqual(list(self.fates().values()), ["unknown"])

    def test_covered_things_do_not_leave_the_program_unasked(self):
        self.assertNotIn("drinking", json.dumps(self.desk.state()))
        covered = next(t for t in self.desk.state()["things"] if t["group"] == "covered")
        self.desk.turn(covered["id"])
        self.assertIn("drinking", json.dumps(self.desk.state()))


class Door(unittest.TestCase):
    def test_no_key_no_history_and_cards_survive_a_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            server = Server(0, folder)
            Thread(target=server.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{server.server_port}/api/own/state"
            with self.assertRaises(urllib.error.HTTPError) as refused:
                urllib.request.urlopen(url)
            self.assertEqual(refused.exception.code, 403)
            refused.exception.close()
            with urllib.request.urlopen(urllib.request.Request(url, headers={"X-Key": server.key})) as r:
                self.assertEqual(json.load(r)["cards"], [])
            server.own.add(asked("how to tie a tie", 0, 30, 60), "test")
            server.own.write(server.own.state()["things"][0]["id"], "Tie", "over, under, through", "Hall")
            server.shutdown()
            server.server_close()
            self.assertEqual(Desk(os.path.join(folder, "cards.json")).state()["cards"][0]["question"], "Tie")


if __name__ == "__main__":
    unittest.main()

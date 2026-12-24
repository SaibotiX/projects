import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from start import LONGEST_ANSWER, LONGEST_POUR, Refused, Room, Site


class Rooms(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.room = Room(lambda: self.now)
        self.lines = {"a": object(), "b": object()}
        for me, line in self.lines.items():
            self.room.arrive(me, line)

    def pour(self):
        self.room.do("a", "hold")
        self.assertEqual(self.room.phase, "wait")
        self.room.do("b", "hold")
        self.assertEqual(self.room.phase, "pour")

    def said(self, me, mark):
        self.room.do(me, "said", self.room.round, mark)

    def test_first_to_let_go_decides(self):
        self.pour()
        self.said("a", 6)
        self.said("b", None)
        self.assertEqual(self.room.view("b")["result"], 6)

    def test_in_the_same_blink_the_lower_counts_and_the_higher_is_never_told(self):
        self.pour()
        self.said("a", 7)
        self.assertNotIn("7", json.dumps(self.room.view("b")))
        self.said("b", 5)
        self.assertEqual(self.room.view("a")["result"], 5)
        self.assertNotIn("7", json.dumps(self.room.view("b")))

    def test_letting_go_before_it_pours_is_nothing(self):
        self.pour()
        self.said("a", -1)
        self.said("b", None)
        self.assertEqual((self.room.phase, self.room.result), ("wait", None))

    def test_nobody_can_wait_for_the_other_by_claiming_to_hold(self):
        self.pour()
        with self.assertRaises(Refused):
            self.said("b", None)

    def test_an_answer_to_an_earlier_pour_is_ignored(self):
        self.pour()
        self.room.do("a", "said", self.room.round - 1, 3)
        self.assertEqual(self.room.phase, "pour")

    def test_a_third_finds_no_seat(self):
        with self.assertRaises(Refused):
            self.room.arrive("c", object())

    def test_the_seat_of_a_lost_phone_can_be_taken(self):
        self.room.gone("b", self.lines["b"])
        self.room.arrive("c", object())
        self.assertEqual(self.room.view("c")["seat"], 1)
        with self.assertRaises(Refused):
            self.room.do("b", "hold")

    def test_a_lost_phone_puts_the_jug_back(self):
        self.pour()
        self.room.gone("b", self.lines["b"])
        self.assertEqual(self.room.phase, "wait")
        self.assertEqual(self.room.view("a")["here"], [True, False])

    def test_silence_puts_the_jug_back(self):
        for limit, before in ((LONGEST_POUR, lambda: None), (LONGEST_ANSWER, lambda: self.said("a", 2))):
            self.pour()
            before()
            self.now += limit + 1
            self.room.look()
            self.assertEqual(self.room.phase, "wait")


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = Site(("127.0.0.1", 0))
        cls.url = f"http://127.0.0.1:{cls.site.server_port}"
        threading.Thread(target=cls.site.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.site.shutdown()
        cls.site.server_close()

    def ask(self, path, body=None):
        try:
            with urllib.request.urlopen(self.url + path, None if body is None else body.encode(), 10) as answer:
                return answer.status, answer.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read()

    def test_serves_the_page_and_nothing_else(self):
        self.assertIn(b"Say when.", self.ask("/")[1])
        for path in ("/start.py", "/../start.py", "/%2e%2e/start.py", "/room/none?me=" + "0" * 32):
            self.assertEqual(self.ask(path)[0], 404)

    def test_refuses_nonsense(self):
        room = "/room/" + json.loads(self.ask("/room", "{}")[1])["room"]
        for body in ("", "[]", "{", '{"mark": "x"}', '{"mark": 1e9}', '{"mark": true}', "null"):
            self.assertEqual(self.ask(room, body)[0], 400, body)
        self.assertEqual(self.ask(room, '{"me": "stranger", "do": "hold"}')[0], 409)
        self.assertEqual(self.ask(room, " " * 400)[0], 413)


if __name__ == "__main__":
    unittest.main()

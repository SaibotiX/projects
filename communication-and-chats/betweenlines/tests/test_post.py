"""What the post office does, seen from outside: over HTTP, as the pages use it."""

import json
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]

from betweenlines import post, site, store, till  # noqa: E402

MUM, DAD, NORA = 2, 1, 3


class Clock:
    now = 1_800_000_000.0

    def __call__(self):
        return self.now


class House:
    """A house of three on a server of its own. Sealed text is any text here: the post office cannot tell."""

    def __init__(self, folder):
        self.clock, self.store = Clock(), store.Store(folder)
        self.post = post.Post(self.store, self.clock)
        self.server = site.serve(site.Site(self.post), 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.id = self.ask("found", title="t", label="dad", **self.keys(DAD))[1]["house"]
        for seat in (MUM, NORA):
            self.of(DAD, "seat", label=f"seat{seat}", invite=f"invite{seat}")
            self.ask("join", house=self.id, seat=seat, invite=f"invite{seat}", **self.keys(seat))

    @staticmethod
    def keys(seat):
        return {"pass": f"pass{seat}", "card": f"card{seat}", "locker": "locker"}

    def raw(self, action, **wish):
        link = HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=120)
        link.request("POST", "/api/" + action, json.dumps(wish))
        answer = link.getresponse()
        head = [(k, v) for k, v in answer.getheaders() if k != "Date"]
        body = answer.read()
        link.close()
        return answer.status, head, body

    def ask(self, action, **wish):
        status, _, body = self.raw(action, **wish)
        return status, json.loads(body)

    def of(self, seat, action, **wish):
        return self.ask(action, house=self.id, seat=seat, **{"pass": f"pass{seat}"}, **wish)

    def send(self, seat, to, text, batch="b"):
        return self.of(seat, "send", batch=batch, boxes=[[who, text] for who in to])

    def read(self, seat, after=0):
        return self.of(seat, "look", after=after)[1]["boxes"]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class PostOffice(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.addCleanup(self._folder.cleanup)
        self.house = self.new("one")

    def new(self, name):
        house = House(Path(self._folder.name) / name)
        self.addCleanup(house.close)
        return house

    def test_an_outsider_gets_the_same_bytes_with_and_without_a_secret(self):
        def week(house, secret):
            seen = []
            for day in range(3):
                house.send(DAD, [DAD, MUM, NORA], f"open{day}", f"o{day}")
                if secret:
                    house.send(NORA, [DAD, NORA], f"hidden{day}", f"h{day}")
                    house.send(DAD, [DAD, NORA], "h" * 900, f"g{day}")
                    house.of(NORA, "takeback", batch=f"h{day}")
                seen.append(house.raw("look", house=house.id, seat=MUM, **{"pass": "pass2"}, after=day))
                seen.append(house.raw("send", house=house.id, seat=MUM, **{"pass": "pass2"}, batch=f"m{day}", boxes=[[MUM, "mine"]]))
            return seen
        self.assertEqual(week(self.house, False), week(self.new("two"), True))

    def test_a_line_taken_back_in_time_leaves_no_gap(self):
        self.house.send(DAD, [MUM], "slip", "slip")
        self.assertEqual(self.house.of(DAD, "takeback", batch="slip"), (200, {"had": []}))
        self.house.send(DAD, [MUM], "fine", "fine")
        self.assertEqual(self.house.read(MUM), [[1, "fine"]])

    def test_taking_back_tells_who_had_it_already(self):
        self.house.send(DAD, [DAD, MUM, NORA], "slip", "slip")
        self.house.read(NORA)
        self.assertEqual(self.house.of(DAD, "takeback", batch="slip")[1], {"had": [NORA]})
        self.assertEqual(self.house.read(MUM), [])

    def test_nobody_can_take_back_the_line_of_another(self):
        self.house.send(DAD, [MUM], "kept", "x")
        self.house.of(NORA, "takeback", batch="x")
        self.assertEqual(self.house.read(MUM), [[1, "kept"]])

    def test_an_invitation_works_once_and_a_wrong_key_opens_nothing(self):
        again = self.house.ask("join", house=self.house.id, seat=MUM, invite="invite2", **self.house.keys(MUM))
        self.assertEqual(again[0], 410)
        self.assertEqual(self.house.ask("look", house=self.house.id, seat=MUM, after=0, **{"pass": "pass1"})[0], 403)

    def test_a_flood_is_stopped_for_the_sender_alone(self):
        codes = [self.house.send(NORA, [DAD], "x")[0] for _ in range(100)]
        self.assertEqual((codes[0], codes[-1]), (200, 429))
        self.assertEqual(self.house.send(DAD, [NORA], "x")[0], 200)

    def test_whoever_was_taken_off_the_house_can_neither_read_nor_get_anything(self):
        self.assertEqual(self.house.of(NORA, "remove", who=MUM)[0], 403)
        self.assertEqual(self.house.of(DAD, "remove", who=MUM)[0], 200)
        self.assertEqual(self.house.of(MUM, "look", after=0)[0], 403)

    def test_when_the_time_is_over_a_house_can_be_read_and_a_late_payment_opens_it_again(self):
        self.house.send(DAD, [MUM], "old")
        self.house.store.run("UPDATE house SET place=7, address='a', until=?", 1)
        self.assertEqual(self.house.send(DAD, [MUM], "new")[0], 402)
        self.assertEqual(self.house.read(MUM), [[1, "old"]])
        money = till.Till(self.house.store, None)
        self.assertTrue(money.credit("tx", 7, till.PRICE // 30))
        self.assertFalse(money.credit("tx", 7, till.PRICE // 30))
        self.house.clock.now = self.house.store.one("SELECT until FROM house")["until"] - 60
        self.assertEqual(self.house.send(DAD, [MUM], "new")[0], 200)


if __name__ == "__main__":
    unittest.main()

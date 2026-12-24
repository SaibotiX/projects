"""Behaviour of All Ears, through the table and through real requests. Needs no chain: python3 -m unittest discover -s tests"""

import http.client
import json
import re
import sys
import tempfile
import threading
import unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]

from allears import app, casting, script, table, till  # noqa: E402

LIBRARY = table.Library(HERE / "library")
ANY, SOME, FIRST = casting.ANY, casting.SOME, casting.FIRST


def bare(text):
    return "".join(text.split())


def printed(story):
    return bare(script.MARK.sub("", "".join(p for part in story["parts"] for p in part["paragraphs"])))


def at_table(*levels):
    return [{"id": str(n), "level": level} for n, level in enumerate(levels)]


class Stories(unittest.TestCase):
    def test_every_word_is_read_once_and_in_order(self):
        for name, story in LIBRARY.stories.items():
            for levels in ((ANY,), (ANY, ANY), (ANY, FIRST), (ANY, ANY, SOME, FIRST, ANY)):
                sheet, _ = casting.cast(story["cut"], at_table(*levels))
                self.assertEqual(bare("".join(p["text"] for p in sheet)), printed(story), (name, levels))

    def test_a_beginner_gets_only_easy_pieces_and_gets_some(self):
        for name in ("carol", "tea", "paw", "magi"):
            for level in (FIRST, SOME):
                sheet, _ = casting.cast(LIBRARY.stories[name]["cut"], at_table(ANY, ANY, level))
                theirs = [p["text"] for p in sheet if p["seat"] == "2"]
                self.assertGreater(len(theirs), 4, (name, level))
                self.assertTrue(all(casting.easy(t, level) for t in theirs), (name, level))

    def test_words_are_shared_evenly_and_talk_goes_back_and_forth(self):
        for name, story in LIBRARY.stories.items():
            sheet, _ = casting.cast(story["cut"], at_table(ANY, ANY, ANY))
            load = Counter()
            for piece in sheet:
                load[piece["seat"]] += casting.words(piece["text"])
            self.assertLess(max(load.values()), 1.35 * min(load.values()), name)
        roles = casting.cast(LIBRARY.stories["fisherman"]["cut"], at_table(ANY, ANY, ANY))[1]
        self.assertEqual(len(set(roles.values())), 3)

    def test_speakers_in_the_library_agree_with_those_the_text_names(self):
        """Where the print says 'said Alice', the speaker marked there is Alice."""
        checked = 0
        for name, story in LIBRARY.stories.items():
            names = {who: set(re.findall(r"\w+", f"{who} {p['name']}".lower())) for who, p in story["people"].items()}
            for part in story["parts"]:
                for paragraph in part["paragraphs"]:
                    parts = script.split(paragraph)
                    for n, (who, text) in enumerate(parts[:-1]):
                        said = script.name_in_tag("", text, parts[n + 1][1]) if who else None
                        for word in re.findall(r"\b[a-zäöü]+", re.sub(r"\b[^A-ZÄÖÜ\s]\S*", "", said or "").lower()):  # proper names
                            owners = {w for w, all_ in names.items() if word in all_}
                            if len(owners) == 1 and "nephew" not in parts[n + 1][1] and "wife" not in parts[n + 1][1]:
                                checked += 1
                                self.assertEqual({who}, owners, (name, text, said))
        self.assertGreater(checked, 150)

    def test_a_text_of_ones_own_gets_its_speakers(self):
        marked, people = script.mark_speakers(script.straight_to_curly('"Come in!" said Anna. "It\'s cold."\n\n"Thanks," he said.\n\n"No," said the old bear.'))
        self.assertEqual(people["anna"], "Anna")
        self.assertIn("{anna}“Come in!” said Anna. “It’s cold.”", marked)
        self.assertIn("\n\n“Thanks,” he said.", marked)
        play, people = script.mark_speakers("ANNA: Who is there?\n\nBEN: Me.")
        self.assertEqual(list(people), ["anna", "ben"])


class AtTheTable(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.tables = table.Tables(folder.name, LIBRARY)
        self.addCleanup(self.tables.close)
        self.code = self.tables.open("tea")
        self.table = self.tables.find(self.code)

    def sit(self, phone, name, level=ANY, **more):
        self.table.act(phone, "sit", {"name": name, "level": level, **more})
        return next(s["id"] for s in self.table.view(phone)["seats"] if s["name"] == name)

    def turn(self, *phones):
        """Reads one piece on the phone that shows it; returns (phone, text)."""
        lit = [p for p in phones if (now := self.table.view(p)["now"])["seat"] in self.table.view(p)["me"]]
        self.assertEqual(len(lit), 1)
        self.table.act(lit[0], "done", {"pos": now["pos"] if len(phones) == 1 else self.table.view(lit[0])["now"]["pos"]})
        return lit[0]

    def test_no_phone_gets_the_words_of_another(self):
        for phone in ("one", "two", "three"):
            self.sit(phone, phone)
        self.table.act("one", "start", {})
        whole = [p["text"] for p in self.table.sheet]
        for pos, text in enumerate(whole):
            views = {p: self.table.view(p) for p in ("one", "two", "three")}
            for phone, view in views.items():
                mine = view["now"]["seat"] in view["me"]
                self.assertEqual("text" in view["now"], mine)
                self.assertEqual("who" in view["now"], False if not mine else self.table.sheet[pos]["who"] is not None)
                if not mine and len(text) > 60:
                    self.assertNotIn(bare(text)[:50], bare(json.dumps(view, ensure_ascii=False)))
            with self.assertRaises(table.Trouble):
                self.table.book("one")
            self.turn("one", "two", "three")
        self.assertEqual(self.table.view("one")["phase"], "end")
        self.assertEqual([p[1] for p in self.table.book("two")["pieces"]], whole)

    def test_the_cue_is_the_end_of_what_is_read_before(self):
        self.sit("one", "Papa"), self.sit("two", "Nora")
        self.table.act("one", "start", {})
        for _ in range(12):
            for phone in ("one", "two"):
                view = self.table.view(phone)
                if "next" in view:
                    now = self.table.sheet[view["now"]["pos"]]["text"]
                    self.assertTrue(re.sub("[_“”]", "", now).endswith(view["next"]["cue"].split()[-1]))
            self.turn("one", "two")

    def test_two_taps_skip_nothing_and_a_listener_can_ask_again(self):
        self.sit("one", "Papa"), self.sit("two", "Nora")
        self.table.act("one", "start", {})
        first = "one" if "text" in self.table.view("one")["now"] else "two"
        other = {"one": "two", "two": "one"}[first]
        self.table.act(other, "again", {"seat": self.table.view(other)["me"][0]})
        self.assertEqual(self.table.view(first)["again"]["by"], {"one": "Papa", "two": "Nora"}[other])
        for _ in range(2):
            self.table.act(first, "done", {"pos": 0})
        self.assertEqual(self.table.state["pos"], 1)

    def test_people_come_and_go_and_no_word_is_lost(self):
        for phone in ("one", "two", "three"):
            seat = self.sit(phone, phone)
        self.table.act("one", "start", {})
        for _ in range(9):
            self.turn("one", "two", "three")
        kept = dict(self.table.state["roles"])
        self.table.act("one", "leave", {"seat": seat})
        self.sit("four", "Mila", FIRST)
        self.assertEqual(bare("".join(p["text"] for p in self.table.sheet)), printed(LIBRARY.stories["tea"]))
        self.assertTrue(all(p["seat"] != seat for p in self.table.sheet[9:]))
        self.assertTrue(all(self.table.state["roles"][w] == s for w, s in kept.items() if s != seat))
        self.assertEqual(self.table.view("three")["me"], [])

    def test_an_evening_stops_near_its_time_and_goes_on_after_a_restart(self):
        self.table.act("one", "sit", {"name": "Papa"})
        self.table.act("one", "story", {"story": "carol"})
        self.table.act("one", "start", {"minutes": 10})
        read = 0
        while self.table.view("one")["phase"] == "read":
            self.turn("one")
            read += 1
        self.assertAlmostEqual(self.table.view("one")["bill"]["minutes"], 10, delta=4)
        self.tables.close()
        self.tables = table.Tables(self.folder, LIBRARY)
        self.addCleanup(self.tables.close)
        self.table = self.tables.find(self.code)
        self.table.act("one", "start", {"minutes": 5})
        self.assertEqual(self.table.view("one")["now"]["pos"], read)

    def test_any_payment_is_time_counted_once_and_also_when_it_is_late(self):
        self.sit("one", "Papa")
        self.tables.want_address(self.code)
        self.assertEqual(self.tables.without_address(), [self.code])
        self.tables.give_address(self.code, 7, "address")
        free = self.table.state["until"]
        self.assertTrue(self.tables.credit("a", 7, till.PRICE // 10))
        self.assertFalse(self.tables.credit("a", 7, till.PRICE // 10))
        self.assertAlmostEqual(self.table.state["until"] - free, 3 * till.DAY, delta=5)
        self.tables.credit("b", 7, 2 * till.PRICE)
        self.assertAlmostEqual(self.table.state["until"] - free, 63 * till.DAY, delta=5)
        self.table.state["until"] = 1000
        self.tables.keep(self.table)
        self.tables.tick()
        self.assertIsNone(self.tables.find(self.code))
        self.assertNotIn(b"Papa", (Path(self.folder) / "allears.sqlite").read_bytes())
        self.tables.credit("c", 7, till.PRICE)
        again = self.tables.find(self.code)
        self.assertEqual(again.state["seats"], [])
        self.assertGreater(again.state["until"], free + 25 * till.DAY)

    def test_an_unpaid_table_is_cleared_and_its_name_is_free(self):
        self.table.state["until"] = 1000
        self.tables.keep(self.table)
        self.tables.tick()
        self.assertIsNone(self.tables.find(self.code))


class OverTheNetwork(unittest.TestCase):
    def test_pages_and_a_table(self):
        with tempfile.TemporaryDirectory() as folder:
            tables = table.Tables(folder, LIBRARY)
            site = app.Site(tables, 0)
            threading.Thread(target=site.server.serve_forever, daemon=True).start()
            port = site.server.server_address[1]

            def ask(path, body=None, **headers):
                link = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                link.request("POST" if body is not None else "GET", path, json.dumps(body) if body is not None else None,
                             {"X-Phone": "p" * 20, "Content-Type": "application/json", **headers})
                answer = link.getresponse()
                data = answer.read()
                link.close()
                return answer.status, data
            self.assertEqual(ask("/")[0], 200)
            self.assertEqual(ask("/web/../app.py")[0], 404)
            self.assertEqual(ask("/api/open", {}, Origin="http://elsewhere.example")[0], 400)
            code = json.loads(ask("/api/open", {"story": "window"})[1])["code"]
            self.assertEqual(ask(f"/api/t/{code}/start", {})[0], 400)
            self.assertEqual(ask(f"/api/t/{code}/sit", {"name": "<b>Papa</b>"})[0], 200)
            self.assertEqual(json.loads(ask(f"/api/t/{code}")[1])["seats"][0]["name"], "<b>Papa</b>")
            self.assertEqual(ask("/api/t/no-such-table-11")[0], 404)
            self.assertEqual(ask(f"/api/t/{code}/qr")[0], 200)
            site.server.shutdown()
            site.server.server_close()
            tables.close()


if __name__ == "__main__":
    unittest.main()

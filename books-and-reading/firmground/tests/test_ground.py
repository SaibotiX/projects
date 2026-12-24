import datetime
import json
import tempfile
import unittest
from pathlib import Path

from desk.ground import survey
from desk.play import play
from desk.steps import Steps, TooMany

STRETCHES = [{"id": "marsh", "from": 200, "to": 260}, {"id": "mud", "from": 500, "to": 560}]


def weeks(n, **steps):
    """The same steps in each of n weeks; s230=5 means five stopped at 230, f=10 ten finished."""
    one = {(1000, "finished") if key == "f" else (int(key[1:]), "stopped"): count for key, count in steps.items()}
    return {f"w{i}": dict(one) for i in range(n)}


class Growing(unittest.TestCase):
    def test_without_readers_nothing_is_said_about_readers(self):
        state = survey({}, STRETCHES)
        self.assertEqual((state["stage"], state["readers"], state["found"]), ("none", 0, []))
        self.assertEqual(state["stretches"]["marsh"]["verdict"], "drawn")

    def test_few_readers_or_few_weeks_change_nothing(self):
        for state in (survey(weeks(4, s230=1, f=2), STRETCHES), survey(weeks(3, s230=5, f=5), STRETCHES)):
            self.assertEqual(state["stage"], "few")
            self.assertEqual({s["verdict"] for s in state["stretches"].values()}, {"drawn"})

    def test_readers_bear_out_one_stretch_and_walk_across_another(self):
        state = survey(weeks(12, s230=6, s100=1, s800=1, f=17), STRETCHES)
        self.assertEqual(state["stage"], "readers")
        self.assertEqual(state["stretches"]["marsh"]["verdict"], "borne out")
        self.assertEqual(state["stretches"]["mud"]["verdict"], "walked across")
        self.assertEqual((state["stretches"]["marsh"]["came"], state["stretches"]["marsh"]["turned"]), (288, 72))

    def test_readers_find_a_place_nobody_has_drawn(self):
        state = survey(weeks(12, s700=5, f=20), STRETCHES)
        self.assertEqual(len(state["found"]), 1)
        self.assertTrue(state["found"][0]["from"] <= 700 <= state["found"][0]["to"])


class Floods(unittest.TestCase):
    def test_a_flood_in_one_week_weighs_at_most_a_quarter_of_the_rest(self):
        honest = weeks(12, s230=6, f=19)
        flooded = {**honest, "flood": {(5, "stopped"): 100000}}
        state = survey(flooded, STRETCHES)
        self.assertLessEqual(state["readers"], 300 * 1.25 + 1)
        self.assertEqual(state["stretches"]["marsh"]["turned"], 72)
        self.assertEqual(state["stretches"]["marsh"]["verdict"], "borne out")

    def test_a_flood_at_one_place_does_not_draw_a_stretch_there(self):
        flooded = {**weeks(12, s230=6, f=19), "flood": {(700, "stopped"): 100000}}
        state = survey(flooded, STRETCHES)
        self.assertEqual(state["found"], [])
        flooded = {**weeks(12, s230=6, f=19), "flood": {(530, "stopped"): 100000}}
        self.assertNotEqual(survey(flooded, STRETCHES)["stretches"]["mud"]["verdict"], "borne out")

    def test_a_new_map_cannot_be_made_by_one_crowd(self):
        self.assertEqual(survey({"w": {(5, "stopped"): 100000}}, STRETCHES)["stage"], "few")

    def test_steady_readers_all_count(self):
        self.assertEqual(survey(weeks(12, f=100), STRETCHES)["readers"], 1200)

    def test_one_network_gives_three_endings_a_day_for_a_book(self):
        with tempfile.TemporaryDirectory() as folder:
            steps, day = Steps(Path(folder)), datetime.date(2026, 12, 23)
            for host in (1, 2, 3):
                steps.add("moby-dick", 245, "stopped", f"192.0.2.{host}", day)
            with self.assertRaises(TooMany):
                steps.add("moby-dick", 245, "stopped", "192.0.2.4", day)
            steps.add("walden", 100, "stopped", "192.0.2.4", day)
            steps.add("moby-dick", 245, "stopped", "198.51.100.1", day)
            kept = json.loads((Path(folder) / "moby-dick.json").read_text())
            self.assertEqual(kept, {"2026-W52": {"245 stopped": 4}})


class Practice(unittest.TestCase):
    def test_practice_shows_all_three_changes_and_stands_a_flood(self):
        calm = play("moby-dick", STRETCHES + [{"id": "fog", "from": 900, "to": 960}], 40, 0)
        self.assertEqual(calm["stretches"]["marsh"]["verdict"], "borne out")
        self.assertEqual(calm["stretches"]["fog"]["verdict"], "walked across")
        self.assertTrue(any(f["from"] <= calm["hole"][1] and f["to"] >= calm["hole"][0] for f in calm["found"]))
        flooded = play("moby-dick", STRETCHES + [{"id": "fog", "from": 900, "to": 960}], 40, 5000)
        self.assertEqual(flooded["stretches"]["marsh"]["verdict"], "borne out")


if __name__ == "__main__":
    unittest.main()

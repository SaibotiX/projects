"""The add-on's own knowledge, run by the Lua interpreter in FIRMGROUND_LUA (KOReader brings one)."""

import json
import os
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
LUA = os.environ.get("FIRMGROUND_LUA")

SCRIPT = r"""
local Ground = dofile(arg[1])
local books = { { title = "The Ambassadors", author = "Henry James", slug = "a" }, { title = "Notre-Dame de Paris", also = "The Hunchback of Notre-Dame", author = "Victor Hugo", slug = "n" } }
local function slug(...) local b = Ground.match(books, ...) return b and b.slug or "none" end
print(slug("Ambassadors, The", "James, Henry"), slug("The Hunchback of Notre-Dame", "Victor Hugo"), slug("The Ambassadors", "Hans Holbein"))
local pages = { "Nothing here.", "It ends so. Already we", "are boldly launched \226\128\148 upon the d\195\169ep; but", "soon" }
print(Ground.find({ "already", "we", "are", "boldly", "launched", "upon", "the", "dep" }, 3, 4, function(n) return pages[n] end))
print(Ground.find({ "no", "such", "words" }, 2, 4, function(n) return pages[n] end) or "nowhere")
print(slug("Ambassadors", "Fyodor Jamesy"))
local book = { slug = "a", total = 1000, stretches = { { id = "x", from = 200, to = 400 } } }
local step = Ground.step(book, { x = { from = 120, to = 220, sure = true } }, 170, 620, "stopped")
print(step.book, step.place, step.word)
"""


@unittest.skipUnless(LUA, "set FIRMGROUND_LUA to a Lua interpreter")
class Addon(unittest.TestCase):
    def test_matching_finding_and_steps(self):
        script = Path(os.environ.get("TMPDIR", "/dev/shm")) / "firmground-test.lua"
        script.write_text(SCRIPT)
        try:
            out = subprocess.run([LUA, str(script), str(HERE / "addon/firmground.koplugin/ground.lua")], capture_output=True, text=True, check=True).stdout
        finally:
            script.unlink()
        self.assertEqual(out.splitlines(), ["a\tn\tnone", "2", "nowhere", "a", "a\t300\tstopped"])


if __name__ == "__main__":
    unittest.main()

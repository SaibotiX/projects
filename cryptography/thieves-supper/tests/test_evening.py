"""Three friends in three browser tabs play one evening with real coins on a private chain.

Needs Firefox, the Monero programs and ports 28401 to 28410, so the game must not be running.
Set SUPPER_PICTURES to a folder to keep screenshots.
"""

import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
from firefox import Firefox  # noqa: E402
from supper.house import House  # noqa: E402
from supper.web import serve  # noqa: E402

PORT = 28404
SPY = """
window.sent = [];
const real = window.fetch;
window.fetch = (url, more) => {
  if (more?.body) { const b = JSON.parse(more.body); window.sent.push([b.act, Object.keys(b).join(), more.body.length]); }
  else window.sent.push([String(url).replace(/^.*tables.{6}/, "")]);
  return real(url, more);
};
"""


class Friends(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(cls.data.cleanup)
        cls.house = House(HERE.parents[2] / ".tools" / "monero", Path(cls.data.name))
        cls.addClassCleanup(cls.house.close)
        cls.house.open()
        cls.server = serve(cls.house, PORT)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.fox = Firefox(28410)
        cls.addClassCleanup(cls.fox.close)

    def picture(self, name):
        if folder := os.environ.get("SUPPER_PICTURES"):
            time.sleep(0.6)
            self.fox.picture(f"{folder}/friends-{name}.png")

    def test_taking_the_purse_takes_no_longer_than_keeping_still(self):
        fox = self.fox
        fox.new_tab()
        fox.open(f"http://127.0.0.1:{PORT}/")
        fox.run("""import("/hand.js").then(hand => {
          const keys = [1, 2, 3].map(hand.newKey), ring = keys.map(hand.publicKey);
          const context = hand.random(32), address = hand.newAddress().address, times = [[], []];
          for (let i = 0; i < 40; i++) {
            const began = performance.now();
            hand.writeSlip(keys[0], ring, context, i % 2 ? address : null, "");
            times[i % 2].push(performance.now() - began);
          }
          window.medians = times.map(each => each.sort((a, b) => a - b)[10]);
        })""")
        for _ in range(120):
            if medians := fox.run("return window.medians ?? null"):
                break
            time.sleep(0.5)
        still, take = medians
        self.assertLess(take / still, 1.5, medians)

    def test_a_theft_stays_secret_and_every_coin_arrives(self):
        fox, home = self.fox, f"http://127.0.0.1:{PORT}/"
        tabs = [fox.tab()]
        fox.open(home)
        fox.wait("#door")
        fox.run(SPY)
        fox.fill("#name", "Ann")
        fox.click("[value=friends]")
        fox.wait("#lobby-code")
        code = fox.text("#lobby-code")
        for name in ("Bo", "Cy"):
            tabs.append(fox.new_tab())
            fox.open(home + "#" + code)
            fox.wait("#sit")
            fox.run(SPY)
            self.picture("invited")
            fox.fill("#sit-name", name)
            fox.click("#sit button")
            fox.wait("#lobby-leave")
        words = []
        for tab in tabs:
            fox.switch(tab)
            time.sleep(0.3)
            words.append(fox.text("#lobby-stake strong"))
        self.assertTrue(words[0] and words[0] == words[1] == words[2], words)
        fox.switch(tabs[0])
        self.picture("lobby")
        fox.click("#start")

        for number in range(1, 6):
            for player, tab in enumerate(tabs):
                fox.switch(tab)
                fox.wait("#dark-choice")
                fox.click("#take" if (player, number) == (1, 2) else "#still")
            for tab in tabs:
                fox.switch(tab)
                fox.wait("#acts button")
                if fox.visible("[data-act=nobody]"):
                    self.assertEqual(number, 2)
                    self.assertIn("One of you has it", fox.text("#say-now"))
                    fox.click("[data-act=nobody]")
            for tab in tabs:
                fox.switch(tab)
                fox.wait("[data-act=on]")
                fox.click("[data-act=on]")

        totals, sent = [], []
        for tab in tabs:
            fox.switch(tab)
            fox.wait("#after", 60)
            fox.click("[data-after=peek]")
            time.sleep(1)
            after = fox.text("#after")
            self.assertIn("checked all 5 rounds", after)
            totals.append(after.split("take home ")[1].split("\n")[0])
            sent.append(fox.run("return window.sent"))
        self.assertEqual(totals, ["8.", "14.", "8."])

        def after_start(requests):
            """What was done, and what was read. When a friend's click falls between two reads is chance."""
            first = next(i for i, request in enumerate(requests) if request[0] == "choose")
            return [[each for each in requests[first:] if len(each) == size] for size in (3, 1)]
        self.assertEqual(after_start(sent[1]), after_start(sent[2]), "the thief's browser behaved differently")

        fox.switch(tabs[1])
        fox.run("window.confirm = () => true")
        fox.click("[data-after=prove]")
        fox.switch(tabs[0])
        time.sleep(1)
        self.assertIn("Bo proves it: the hand in round 2 was theirs", fox.text("#talk"))
        self.picture("confessed")


if __name__ == "__main__":
    unittest.main()

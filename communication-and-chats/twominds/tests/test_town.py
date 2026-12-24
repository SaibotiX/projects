"""One purse from the asker to two writers, on a real private chain that is stopped in between.

Takes one to eight minutes, by how busy the machine is, and uses the ports 28460 to 28464.
"""

import json
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

START = Path(__file__).resolve().parent.parent / "start.py"
SITE = "http://127.0.0.1:28460"
PURSE = 10**11


def call(path, body=None, key="", host=None):
    request = urllib.request.Request(
        SITE + "/api" + path, None if body is None else json.dumps(body).encode(),
        {"Content-Type": "application/json", "X-Key": key} | ({"Host": host} if host else {}))
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        return json.load(error)


def until(what, seconds=60):
    for _ in range(seconds * 2):
        if what():
            return True
        time.sleep(0.5)
    return False


class TownTest(unittest.TestCase):
    def start(self):
        self.town = subprocess.Popen(
            [sys.executable, START, "--port", "28460", "--data", self.folder.name],
            stdout=subprocess.PIPE, text=True)
        self.assertTrue(any("Open" in line for line in self.town.stdout), "it did not start")

    def stop(self):
        self.town.send_signal(signal.SIGINT)
        self.town.wait(60)
        self.town.stdout.close()

    def test_purse_reaches_the_writers_even_across_a_restart(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.start()
        self.addCleanup(lambda: self.stop())
        made = call("/rooms", {"question": "Tea or coffee?", "a": "Tea", "b": "Coffee",
                               "start": 50, "hours": 1, "purse": PURSE, "listed": False})
        room, asker = "/rooms/" + made["id"], made["key"]
        self.assertIn("not open yet", call(room)["error"])
        call(room + "/practice-pay", {}, asker)
        self.assertTrue(until(lambda: call(room, key=asker)["state"] == "open"))
        self.assertTrue(call(room + "/proof")["good"])

        guests = [call(room + "/join", {})["key"] for _ in range(2)]
        said = [call(room + "/say", {"text": "Because.", "side": "a"}, key) for key in guests]
        call(room + "/move", {"to": 80, "about": said[0]}, asker)
        call(room + "/move", {"to": 70, "about": said[1]}, asker)
        self.stop()
        self.start()

        wallets = [call("/practice", {})["address"] for _ in guests]
        self.assertIn("typing mistake",
                      call(room + "/address", {"address": "4" * 95}, guests[0])["error"])
        call(room + "/address", {"address": wallets[0]}, guests[0])
        call(room + "/close", {"decision": "a", "reason": ""}, asker)
        self.assertTrue(until(lambda: call(room, key=guests[0])["me"]["pay"] == "sent"))
        call(room + "/address", {"address": wallets[1]}, guests[1])
        self.assertTrue(until(lambda: call(room, key=guests[1])["me"]["pay"] == "sent"))
        self.assertTrue(until(lambda: [
            call("/practice?address=" + wallet)["received"] for wallet in wallets
        ] == [PURSE * 3 // 4, PURSE // 4]))

        self.assertNotIn(made["id"], [each["id"] for each in call("/rooms")])
        self.assertIn("error", call("/rooms", host="evil.example"))


if __name__ == "__main__":
    unittest.main()

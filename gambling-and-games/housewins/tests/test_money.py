"""One evening with practice coins on a private chain, with the program killed while the money moves.
Takes two to four minutes."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PORT = 28870


def ask(path, **body):
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}/{path}", json.dumps(body).encode()
                                     if body or path != "api/state" else None,
                                     {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=300) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        return json.load(error)


def until(true, seconds=240):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if true():
                return
        except OSError:
            pass
        time.sleep(0.5)
    raise AssertionError("waited too long")


class Money(unittest.TestCase):
    def start(self):
        self.program = subprocess.Popen([sys.executable, str(HERE / "start.py"), "--port",
                                         str(PORT), "--data", self.folder.name])

        def ready():
            if self.program.poll() is not None:
                logs = Path(self.folder.name).glob("regtest/*.out")
                self.fail("the program ended:\n" + "\n".join(f.read_text()[-1500:] for f in logs))
            return ask("api/state")
        until(ready)

    def stop(self, how=signal.SIGTERM):
        os.kill(self.program.pid, how)
        self.program.wait(60)

    def night(self):
        return ask("api/state")["nights"][-1]

    def test_an_evening_survives_a_crash_and_pays_once(self):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.folder.cleanup)
        self.start()
        self.addCleanup(lambda: self.program.poll() is None and self.stop())
        day = time.strftime("%Y-%m-%d", time.localtime(time.time() + 40 * 86400))
        jar = ask("api/jar", name="Test", date=day, friend=True)
        ask("api/paper", id=jar["id"])
        self.assertIn("error", ask("api/open", id=jar["id"]))
        ask("api/night", jar=jar["id"], amount=10**11)
        before = ask("api/state")["pocket"]
        ask("api/pay")
        until(lambda: self.night()["state"] == "playing")
        self.assertEqual(self.night()["seen"], 10**11)
        ask("api/spin", bets={"red": 20})
        ask("api/close")
        until(lambda: self.night()["state"] == "sending")
        self.stop(signal.SIGKILL)
        self.start()
        until(lambda: self.night()["state"] == "done")
        night = self.night()
        until(lambda: ask("api/state")["jars"][0]["saved"])
        state = ask("api/state")
        jar_got, unit = state["jars"][0]["saved"], night["unit"]
        fee_from_jar = night["fee"] if night["house"] >= night["hand"] else 0
        self.assertEqual(jar_got, night["house"] * unit - fee_from_jar)
        # The pocket is short of what the jar got, this fee, and the fee of paying in.
        until(lambda: 0 < before - ask("api/state")["pocket"] - jar_got - night["fee"] < 5 * 10**9)
        ask("api/jump", to=jar["id"])
        until(lambda: "error" not in ask("api/open", id=jar["id"]))
        self.assertEqual(ask("api/state")["jars"][0]["paid"], jar_got)


if __name__ == "__main__":
    unittest.main()

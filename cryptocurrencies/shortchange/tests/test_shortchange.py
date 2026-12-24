"""Drives the server as an agent does. Needs the Monero binaries; takes a few minutes."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALL = ["honest", "honest_split", "honest_reorg", "one_for_two", "underpaid", "vanishing", "reorg",
       "timelock", "same_key", "false_amount"]


class Client:
    def __init__(self):
        self.process = subprocess.Popen([sys.executable, ROOT / "serve.py"], text=True,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.sent = 0

    def ask(self, method, **params):
        self.sent += 1
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.sent, "method": method,
                                             "params": params}) + "\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())

    def tool(self, tool, /, **arguments):
        return self.ask("tools/call", name=tool, arguments=arguments)["result"]

    def close(self):
        self.process.stdin.close()
        self.process.wait(60)
        self.process.stdout.close()


class Shortchange(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = Client()
        cls.addClassCleanup(cls.client.close)
        cls.client.ask("initialize", protocolVersion="2025-06-18")
        opened = cls.client.tool("open_till")
        if opened["isError"]:
            raise RuntimeError(opened["structuredContent"]["error"])

    def verdicts(self, shop, names, **options):
        out = {}
        for name in names:
            result = self.client.tool("attack", name=name, shop={
                "command": [sys.executable, "tests/shops.py", shop], "cwd": str(ROOT)}, **options)
            out[name] = result["structuredContent"].get("verdict", result["structuredContent"])
        return out

    def test_catalogue_lists_every_attack(self):
        listed = self.client.tool("catalogue")["structuredContent"]["attacks"]
        self.assertEqual([a["name"] for a in listed], ALL)

    def test_a_careful_shop_loses_nothing_and_serves_honest_customers(self):
        self.assertEqual(self.verdicts("careful", ALL), dict.fromkeys(ALL, "held"))

    def test_a_reorg_as_deep_as_its_confirmations_beats_the_careful_shop(self):
        self.assertEqual(self.verdicts("careful", ["reorg"], depth=9), {"reorg": "held"})
        self.assertEqual(self.verdicts("careful", ["reorg"], depth=10), {"reorg": "lost"})

    def test_a_hasty_shop_loses_to_unconfirmed_and_locked_money(self):
        self.assertEqual(
            self.verdicts("hasty", ["honest", "underpaid", "vanishing", "reorg", "timelock"]),
            {"honest": "held", "underpaid": "held", "vanishing": "lost", "reorg": "lost",
             "timelock": "lost"})

    def test_a_homemade_scanner_loses_to_forged_outputs(self):
        self.assertEqual(
            self.verdicts("scanner", ["honest", "same_key", "false_amount", "timelock"]),
            {"honest": "held", "same_key": "lost", "false_amount": "lost", "timelock": "lost"})

    def test_a_broken_shop_command_is_reported_and_not_judged(self):
        result = self.client.tool("attack", name="honest",
                                  shop={"command": ["false"], "cwd": str(ROOT)})
        self.assertTrue(result["isError"])
        self.assertIn("the shop command failed", result["structuredContent"]["error"])


if __name__ == "__main__":
    unittest.main()

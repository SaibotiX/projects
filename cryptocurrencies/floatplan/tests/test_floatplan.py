"""floatplan as its client sees it: over MCP. The last test runs the real Monero programs."""
import json
import subprocess
import sys
import unittest
from decimal import Decimal
from pathlib import Path

SERVE = Path(__file__).resolve().parents[1] / "serve.py"
OFTEN = [{"xmr": "0.01", "xmr_max": "0.03", "every": 6, "until": 240, "random": True}]
EIGHT_OLD_COINS = [{"xmr": "0.375"}] * 8


class Client(unittest.TestCase):
    def setUp(self):
        self.server = subprocess.Popen([sys.executable, SERVE], text=True,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(self.server.communicate)

    def call(self, tool: str, **arguments) -> dict:
        self.server.stdin.write(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments}}) + "\n")
        self.server.stdin.flush()
        result = json.loads(self.server.stdout.readline())["result"]
        self.failed = result["isError"]
        return result["structuredContent"]

    def test_a_single_deposit_stalls_and_a_rearrangement_cures_it(self):
        plan = self.call("plan", coins=[{"xmr": 3}], payments=OFTEN)
        self.assertLess(plan["as_it_is"]["on_time_percent"], 50)
        self.assertGreater(plan["as_it_is"]["late_although_the_money_was_there"], 0)
        self.assertEqual(plan["verdict"], "rearrange")
        self.assertGreaterEqual(plan["answer"]["outcome"]["on_time_percent"], 99)
        self.assertTrue(plan["answer"]["steps"])

    def test_rare_payments_need_no_change(self):
        plan = self.call("plan", coins=[{"xmr": 3}],
                         payments=[{"xmr": "0.1", "every": 180, "until": 900}])
        self.assertEqual(plan["verdict"], "fine_as_it_is")

    def test_missing_money_is_named_and_measured(self):
        plan = self.call("plan", coins=[{"xmr": 3}], payments=[{"xmr": 5, "at": 10}])
        self.assertEqual(plan["verdict"], "more_money")
        self.assertTrue(2 < Decimal(plan["answer"]["extra_xmr"]) < Decimal("2.6"))

    def test_a_locked_coin_is_not_spendable_at_once(self):
        plan = self.call("plan", coins=[{"xmr": 3, "confirmations": 1}], payments=[{"xmr": 1}])
        self.assertEqual(plan["as_it_is"]["late_although_the_money_was_there"], 1)

    def test_wrong_input_is_explained(self):
        answer = self.call("plan", coins=[{"xmr": "-1"}], payments=OFTEN)
        self.assertTrue(self.failed)
        self.assertIn("-1", answer["error"])

    def test_the_real_wallet_glues_its_coins_and_the_guard_stops_it(self):
        outcomes = []
        for changes in ({}, {"guard_coins": True}):
            answer = self.call("rehearse", coins=EIGHT_OLD_COINS, payments=OFTEN, changes=changes)
            while answer.get("state") == "running":
                answer = self.call("rehearsal")
            self.assertFalse(self.failed, answer)
            real, model = answer["real_wallet"], answer["model"]
            self.assertEqual(real["on_time_percent"], model["on_time_percent"])
            self.assertEqual(real["coins_at_end"], model["coins_at_end"])
            outcomes.append(real)
        plain, guarded = outcomes
        self.assertGreater(plain["needless_merges"], 0)
        self.assertLess(plain["coins_at_end"], 8)
        self.assertEqual((guarded["needless_merges"], guarded["coins_at_end"]), (0, 8))
        self.assertGreater(guarded["on_time_percent"], plain["on_time_percent"])


if __name__ == "__main__":
    unittest.main()

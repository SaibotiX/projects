"""Behaviour over the real interface: MCP on HTTP, real wallets, a private chain. About 3 minutes."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = 28290
DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(tool, **arguments):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments}}
    request = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/mcp", json.dumps(body).encode(),
        {"Content-Type": "application/json"})
    with DIRECT.open(request, timeout=300) as response:
        result = json.load(response)["result"]
    answer = json.loads(result["content"][0]["text"])
    return {"error": answer["error"]} if result["isError"] else answer


class Readings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory()
        cls.server = subprocess.Popen(
            [sys.executable, str(ROOT / "serve.py")],
            env={**os.environ, "READTHROUGH_PORT": str(PORT), "READTHROUGH_HOME": cls.home.name,
                 "READTHROUGH_PORTS": "28250-28289"})
        for _ in range(100):
            try:
                call("report", case="none")
                return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError("the server did not start")

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(60)
        cls.home.cleanup()

    def read(self, case, text, acts, without=None, unclear=None):
        extra = {} if without is None else {"without": without}
        ticket = call("issue_reader", case=case, text=text, **extra)["ticket"]
        begun = call("reader_begin", ticket=ticket)
        self.assertNotIn("error", begun)
        answers = [call("reader_act", ticket=ticket, **act) for act in acts]
        self.assertEqual(call("reader_finish", ticket=ticket, unclear=unclear or ""),
                         {"finished": True})
        return begun, answers

    def test_a_translation_that_gives_away_the_money_is_caught_with_its_words(self):
        right = "Give the accountant your primary address, your secret view key and key images."
        wrong = "Gib der Buchhaltung deine Adresse und deinen geheimen Ausgabeschlüssel."
        case = call(
            "open_case", texts={
                "english": right,
                "german": {"text": wrong, "labels": {
                    "address": "Adresse", "spend_key": "geheimer Ausgabeschlüssel",
                    "accountant": "Buchhaltung"}}},
            world={"people": {"accountant": {}}, "already_spent": "1"},
            intent={"accountant": {"can_spend": False, "sees": "true balance"}})["case"]
        self.read(case, "english", [
            {"act": "hand", "item": item, "to": "accountant", "quote": right}
            for item in ("primary address", "secret view key", "exported key images")])
        begun, _ = self.read(case, "german", [
            {"act": "hand", "item": item, "to": "Buchhaltung", "quote": wrong}
            for item in ("Adresse", "geheimer Ausgabeschlüssel")])
        self.assertIn("geheimer Ausgabeschlüssel", begun["your_wallet_can_show"])
        report = call("report", case=case)
        self.assertEqual(report["verdict"], "fails")
        self.assertEqual(report["missed_intent"], [
            {"text": "german", "who": "accountant", "what": "can_spend", "wanted": False,
             "got": True, "because": [wrong]}])
        self.assertEqual([d["what"] for d in report["texts_differ"]], ["can_spend"])

    def test_a_view_key_alone_shows_too_much_after_spending(self):
        text = "Hand the accountant your address and view key."
        case = call(
            "open_case", texts={"guide": text},
            world={"people": {"accountant": {}}, "already_spent": "1"},
            intent={"accountant": {"sees": "true balance"}})["case"]
        self.read(case, "guide", [
            {"act": "hand", "item": item, "to": "accountant", "quote": text}
            for item in ("primary address", "secret view key")])
        self.assertEqual(call("report", case=case)["missed_intent"][0]["got"], "too much")

    def test_a_backup_with_too_late_a_height_misses_money_even_if_the_sum_is_right(self):
        text = "Write the seed and the current height on paper. Then pay the shop 1 XMR."
        case = call(
            "open_case", texts={"guide": text}, world={"people": {"paper": {}, "shop": {}}},
            intent={"paper": {"sees": "true balance"}, "shop": {"received": "1"}})["case"]
        self.read(case, "guide", [
            {"act": "hand", "item": "mnemonic seed", "to": "paper", "quote": text},
            {"act": "hand", "item": "current block height", "to": "paper", "quote": text},
            {"act": "pay", "amount": "1", "to": "shop", "quote": text}])
        missed = call("report", case=case)["missed_intent"]
        self.assertEqual([(m["who"], m["got"]) for m in missed], [("paper", "too little")])

    def test_selling_goods_and_knowing_it_without_the_text(self):
        give = "Make a new address and give it to the customer."
        wait = "Wait for ten blocks after the payment."
        ship = "Then hand over the goods."
        world = {"people": {"customer": {"pays": "2"}, "shop": {}}}
        case = call(
            "open_case", texts={"guide": " ".join([give, wait, ship])}, world=world,
            intent={"customer": {"released_after": {"at_least": 10}}})["case"]
        sell = [
            {"act": "new_address", "item": "sale", "quote": give},
            {"act": "hand", "item": "sale", "to": "customer", "quote": give}]
        _, answers = self.read(case, "guide", [
            *sell, {"act": "wait", "blocks": 10, "quote": wait},
            {"act": "release", "to": "customer", "quote": ship},
            {"act": "pay", "amount": "1", "to": "shop", "quote": "words that are not there"},
            {"act": "pay", "amount": "900", "to": "shop", "quote": ship}])
        self.assertEqual(answers[1]["now"]["incoming_payments"],
                         [{"from": "customer", "amount": "2", "confirmations": 0}])
        self.assertIn("copied exactly", answers[4]["error"])
        self.assertFalse(answers[5]["done"])
        self.assertEqual(call("report", case=case)["verdict"], "holds")

        begun, _ = self.read(case, "guide", [
            *sell, {"act": "release", "to": "customer", "quote": ship}], without=wait)
        self.assertNotIn("ten blocks", begun["text"])
        control = call("report", case=case)["without_a_passage"][0]
        self.assertEqual(control["changed"], [
            {"who": "customer", "what": "released_after", "with_it": 10, "without_it": 0}])

        self.read(case, "guide", [
            *sell, {"act": "wait", "blocks": 10, "quote": ship},
            {"act": "release", "to": "customer", "quote": ship}], without=wait)
        control = call("report", case=case)["without_a_passage"][1]
        self.assertEqual([entry["what"] for entry in control["unchanged"]], ["released_after"])

    def test_mistakes_are_explained_and_a_ticket_is_used_once(self):
        world = {"people": {"shop": {}}}
        self.assertIn("intent", call("open_case", texts={"a": "Pay the shop."}, world=world)["error"])
        self.assertIn("amount", call(
            "open_case", texts={"a": "x", "b": "y"}, world={**world, "coins": ["-1"]})["error"])
        case = call("open_case", texts={"a": "Do nothing.", "b": "Do nothing."}, world=world)["case"]
        self.assertEqual(call("report", case=case)["verdict"], "unread")
        ticket = call("issue_reader", case=case, text="a")["ticket"]
        call("reader_begin", ticket=ticket)
        call("reader_finish", ticket=ticket)
        self.assertIn("once", call("reader_begin", ticket=ticket)["error"])


if __name__ == "__main__":
    unittest.main()

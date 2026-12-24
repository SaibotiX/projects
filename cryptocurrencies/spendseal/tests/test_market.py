"""Two agents trade over MCP on a private Monero chain. Needs monerod and monero-wallet-rpc in
SPENDSEAL_MONERO (default ../../.tools/monero) and ports 28200-28207."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "vendor")]

from spendseal import buyer as buying  # noqa: E402
from spendseal import monero, seal  # noqa: E402

MONERO = Path(os.environ.get("SPENDSEAL_MONERO", ROOT.parent.parent / ".tools" / "monero"))
NODE, BUYER, SELLER, SHOP = 28200, 28202, 28203, 28204
TEXT = "\n\n".join(f"Chapter {n}. " + f"The {n}th fact is worth knowing. " * 60 for n in range(12))


def url(port):
    return f"http://127.0.0.1:{port}"


class Agent:
    """An MCP client driving one spendseal process."""

    def __init__(self, home, wallet, shop=None):
        env = os.environ | {
            "SPENDSEAL_NODE": url(NODE),
            "SPENDSEAL_WALLET": url(wallet),
            "SPENDSEAL_HOME": str(home),
            "SPENDSEAL_LIMIT_XMR": "1",
        }
        if shop:
            env["SPENDSEAL_SHOP_PORT"] = str(shop)
        self.process = subprocess.Popen(
            [sys.executable, "-m", "spendseal"],
            cwd=ROOT, env=env, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        )
        self.ask("initialize", {"protocolVersion": "2025-06-18"})

    def ask(self, method, params):
        request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        self.process.stdin.write(json.dumps(request) + "\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())["result"]

    def __call__(self, tool, **arguments):
        answer = self.ask("tools/call", {"name": tool, "arguments": arguments})
        body = json.loads(answer["content"][0]["text"])
        return {"failed": body["error"]} if answer["isError"] else body

    def stop(self):
        self.process.stdin.close()
        self.process.wait(20)
        self.process.stdout.close()


class Market(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.home = Path(temp.name)
        cls.spawn(
            "monerod", "--regtest", "--offline", "--fixed-difficulty", "1", "--no-zmq",
            "--non-interactive", "--data-dir", cls.home / "chain", "--rpc-bind-ip", "127.0.0.1",
            "--rpc-bind-port", NODE, "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", NODE + 1,
        )
        cls.wallets = {}
        for port in (BUYER, SELLER):
            folder = cls.home / f"wallet{port}"
            folder.mkdir()
            cls.spawn(
                "monero-wallet-rpc", "--daemon-address", f"127.0.0.1:{NODE}", "--trusted-daemon",
                "--rpc-bind-port", port, "--disable-rpc-login", "--wallet-dir", folder,
                "--log-file", folder / "log", "--allow-mismatched-daemon-version",
            )
            cls.wallets[port] = monero.Wallet(url(port))
            cls.until(lambda w=cls.wallets[port]: w.call("get_version"))
            cls.wallets[port].call("create_wallet", filename="w", password="", language="English")
        cls.until(lambda: monero.Node(url(NODE)).height())
        cls.mine(110)
        cls.text = cls.home / "facts.txt"
        cls.text.write_text(TEXT)
        cls.reader = Agent(cls.home / "reader", BUYER)
        cls.addClassCleanup(cls.reader.stop)
        cls.author = Agent(cls.home / "author", SELLER, SHOP)
        cls.addClassCleanup(lambda: cls.author.stop())

    @classmethod
    def spawn(cls, program, *arguments):
        process = subprocess.Popen(
            [str(MONERO / program), *map(str, arguments)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        cls.addClassCleanup(process.wait)
        cls.addClassCleanup(process.terminate)

    @staticmethod
    def until(ready):
        for _ in range(120):
            try:
                return ready()
            except monero.MoneroError:
                time.sleep(0.5)
        raise TimeoutError("a Monero program did not start")

    @classmethod
    def mine(cls, blocks):
        address = cls.wallets[BUYER].address()
        monero._rpc(url(NODE), "generateblocks", {"amount_of_blocks": blocks, "wallet_address": address})
        for wallet in cls.wallets.values():
            wallet.call("refresh")

    def sell(self, title):
        arguments = {"file": str(self.text), "title": title, "description": "d", "page_xmr": "0.001"}
        return self.author("sell", **arguments)["listing"]

    def buy(self, listing, pages):
        return self.reader("buy", shop=url(SHOP), listing=listing, pages=pages, max_xmr="0.1")

    def test_a_sample_then_the_rest_gives_the_whole_text(self):
        listing = self.sell("honest")
        self.assertIn(listing, [w["listing"] for w in self.reader("look", shop=url(SHOP))["works"]])
        for wanted in (2, "rest"):
            trade = self.buy(listing, wanted)["trade"]
            self.assertEqual(self.reader("collect", trade=trade)["state"], "sealed")
            self.mine(3)
            opened = self.reader("collect", trade=trade)
            self.assertEqual((opened["state"], opened["how"]), ("opened", "released by the seller"))
        count = self.reader("library")["works"][listing]["pages"]
        got = self.reader("read", listing=listing, pages=list(range(count)))["pages"]
        self.assertEqual(" ".join(got[str(n)] for n in range(count)).split(), TEXT.split())

    def test_a_silent_seller_delivers_by_spending(self):
        listing = self.sell("silent")
        trade = self.buy(listing, 3)["trade"]
        self.author.stop()
        try:
            self.mine(12)
            self.assertEqual(self.reader("collect", trade=trade)["state"], "sealed")
            wallet = self.wallets[SELLER]
            wallet.call("sweep_all", address=self.wallets[BUYER].address(), account_index=0)
            self.mine(1)
            opened = self.reader("collect", trade=trade)
            self.assertEqual((opened["state"], len(opened["pages"])), ("opened", 3))
            self.assertEqual(opened["how"], "the seller spent the payment")
        finally:
            type(self).author = Agent(self.home / "author", SELLER, SHOP)

    def test_false_pages_leave_evidence_anyone_can_check(self):
        listing = self.sell("false")
        stored = self.home / "author" / "sold" / "works" / f"{listing}.json"
        work = json.loads(stored.read_text())
        work["blobs"][0] = work["blobs"][1]
        stored.write_text(json.dumps(work))
        trade = self.buy(listing, [0, 1])["trade"]
        self.mine(3)
        opened = self.reader("collect", trade=trade)
        self.assertEqual((opened["pages"], opened["false_pages"]), ([1], [0]))
        verdict = self.author("judge", evidence_file=opened["evidence"])
        self.assertTrue(verdict["seller_cheated"])
        forged = json.loads(Path(opened["evidence"]).read_text())
        forged["key_image"] = forged["offer"]["body"]["output"]
        other = self.home / "forged.json"
        other.write_text(json.dumps(forged))
        self.assertIn("failed", self.author("judge", evidence_file=str(other)))

    def test_an_underpaid_output_is_frozen_and_opens_nothing(self):
        listing = self.sell("underpaid")
        wallet = self.wallets[BUYER]
        payment = wallet.call(
            "transfer", do_not_relay=True, get_tx_hex=True, get_tx_metadata=True,
            destinations=[{"amount": 1, "address": self.wallets[SELLER].address()}],
        )
        tx_key, outputs = monero.outputs_of(bytes.fromhex(payment["tx_blob"]))
        request = {"listing": listing, "pages": [0], "tx_key": tx_key, "outputs": outputs}
        offer = buying._ask(url(SHOP) + "/offer", request)
        with self.assertRaises(buying.ShopError):
            buying._ask(url(SHOP) + "/offer", request)
        pick = seal.random_pick()
        buying._ask(url(SHOP) + "/seal", {"trade": offer["trade"], "pick": pick})
        other = sorted(set(range(seal.LOCKS)) - set(pick))
        with self.assertRaises(buying.ShopError):
            buying._ask(url(SHOP) + "/seal", {"trade": offer["trade"], "pick": other})
        wallet.call("relay_tx", hex=payment["tx_metadata"])
        self.mine(3)
        answer = buying._ask(url(SHOP) + "/release", {"trade": offer["trade"]})
        self.assertEqual(answer, {"state": "refused: underpaid or time-locked"})
        output = self.wallets[SELLER].received()[offer["offer"]["body"]["output"]]
        self.assertTrue(output["frozen"])

    def test_the_limit_stops_a_purchase_before_payment(self):
        listing = self.sell("dear")
        answer = self.reader("buy", shop=url(SHOP), listing=listing, pages="rest", max_xmr="0.001")
        self.assertIn("limit", answer["failed"])


if __name__ == "__main__":
    unittest.main()

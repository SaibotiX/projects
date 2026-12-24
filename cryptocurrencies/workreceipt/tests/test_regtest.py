"""The core promise on private chains, over the MCP interface: an honest payment is paid, a
payment shown by a node that skipped the work is not, and a branch with less work is orphaned.

Needs monerod and monero-wallet-rpc in WORKRECEIPT_MONERO (default ../../.tools/monero), the
RandomX library (build_randomx.sh) and ports 28110-28119. Takes about three minutes.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MONERO = Path(os.environ.get("WORKRECEIPT_MONERO", ROOT.parent.parent / ".tools" / "monero"))
A, B, C = 28110, 28112, 28118           # honest node; liar without work; liar with work
PAYER, CROOK_B, MERCHANT, CROOK_C = 28114, 28115, 28116, 28117
DIFFICULTY = 20
XMR = 10**12


def rpc(port, method, path="/json_rpc", **params):
    body = json.dumps({"jsonrpc": "2.0", "id": 0, "method": method, "params": params}
                      if method else params).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", body,
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=600) as response:
        answer = json.loads(response.read())
    if "error" in answer:
        raise RuntimeError(f"{method}: {answer['error']}")
    return answer.get("result", answer)


class Agent:
    """An MCP client driving one workreceipt process."""

    def __init__(self, home, nodes, address, view_key):
        env = os.environ | {"WORKRECEIPT_NODES": ",".join(f"http://127.0.0.1:{p}" for p in nodes),
                            "WORKRECEIPT_HOME": str(home), "WORKRECEIPT_ADDRESS": address,
                            "WORKRECEIPT_VIEW_KEY": view_key, "WORKRECEIPT_ANCHOR_DEPTH": "5",
                            "WORKRECEIPT_FIXED_DIFFICULTY": str(DIFFICULTY)}
        self.process = subprocess.Popen([sys.executable, str(ROOT / "serve.py")], env=env,
                                        text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.ask("initialize", {"protocolVersion": "2025-06-18"})

    def ask(self, method, params):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                                             "params": params}) + "\n")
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


class Chains(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.home = Path(temp.name)
        # B and C copy A's history over the peer protocol, then A bans them: three chains that
        # share their first blocks. B mines without the work (difficulty 1), C does the work.
        cls.start_node(A, DIFFICULTY)
        cls.start_node(B, 1, A)
        cls.start_node(C, DIFFICULTY, A)
        cls.wallets = {}
        for port, node in ((PAYER, A), (CROOK_B, B), (MERCHANT, A), (CROOK_C, C)):
            folder = cls.home / f"wallet{port}"
            folder.mkdir()
            cls.spawn("monero-wallet-rpc", "--daemon-address", f"127.0.0.1:{node}",
                      "--trusted-daemon", "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", port,
                      "--disable-rpc-login", "--wallet-dir", folder, "--log-file", folder / "log",
                      "--allow-mismatched-daemon-version")
            cls.until(lambda p=port: rpc(p, "get_version"))
            rpc(port, "create_wallet", filename="w", password="", language="English")
            cls.wallets[port] = rpc(port, "get_address")["address"]
        cls.view_key = rpc(MERCHANT, "query_key", key_type="view_key")["key"]
        cls.mine(A, 65, CROOK_B)
        cls.mine(A, 65, CROOK_C)
        cls.mine(A, 70, PAYER)
        top = rpc(A, "get_block_count")["count"]
        for port in (B, C):
            cls.until(lambda p=port: rpc(p, "get_block_count")["count"] == top or 1 / 0)
        # A ban would also lock out RPC from 127.0.0.1, so close the peer slots instead.
        for port in (A, B, C):
            rpc(port, None, "/out_peers", out_peers=0)
            rpc(port, None, "/in_peers", in_peers=0)
        for port in (A, B, C):
            cls.until(lambda p=port: not rpc(p, "get_connections").get("connections") or 1 / 0)
        cls.honest = cls.pay(PAYER, 15 * XMR // 10)
        cls.mine(A, 14, PAYER)
        cls.strong = cls.pay(CROOK_C, 2 * XMR)
        cls.mine(C, 10, CROOK_C)
        cls.weak = cls.pay(CROOK_B, 3 * XMR)
        cls.mine(B, 12, CROOK_B)

    @classmethod
    def spawn(cls, program, *arguments):
        process = subprocess.Popen([str(MONERO / program), *map(str, arguments)],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        cls.addClassCleanup(process.wait)
        cls.addClassCleanup(process.terminate)
        return process

    @classmethod
    def start_node(cls, port, difficulty, peer=None):
        link = ["--add-exclusive-node", f"127.0.0.1:{peer + 1}"] if peer else []
        cls.spawn("monerod", "--regtest", "--allow-local-ip", "--fixed-difficulty", difficulty,
                  "--no-zmq", "--non-interactive", "--data-dir", cls.home / f"chain{port}",
                  "--log-file", cls.home / f"node{port}.log",
                  "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", port, "--p2p-bind-ip",
                  "127.0.0.1", "--p2p-bind-port", port + 1, "--no-igd",
                  "--max-connections-per-ip", "4",
                  *link)
        cls.until(lambda: rpc(port, "get_block_count"))

    @staticmethod
    def until(ready):
        for _ in range(240):
            try:
                return ready()
            except (OSError, RuntimeError, ZeroDivisionError):
                time.sleep(0.5)
        raise TimeoutError("a Monero program did not start")

    @classmethod
    def mine(cls, node, blocks, wallet):
        rpc(node, "generateblocks", amount_of_blocks=blocks, wallet_address=cls.wallets[wallet])
        for port in cls.wallets:
            cls.until(lambda p=port: rpc(p, "refresh"))

    @classmethod
    def pay(cls, wallet, amount):
        cls.until(lambda: rpc(wallet, "refresh"))
        return cls.until(lambda: rpc(wallet, "transfer", destinations=[
            {"address": cls.wallets[MERCHANT], "amount": amount}])["tx_hash"])

    def agent(self, name, nodes):
        agent = Agent(self.home / name, nodes, self.wallets[MERCHANT], self.view_key)
        self.addCleanup(agent.stop)
        return agent

    def test_an_honest_payment_is_paid_with_its_exact_amount(self):
        agent = self.agent("honest", [A])
        result = agent("verify_payment", txid=self.honest, expected_atomic=str(15 * XMR // 10))
        self.assertEqual(result.get("verdict"), "paid", result)
        self.assertEqual(result["received"]["total_atomic"], str(15 * XMR // 10))
        self.assertGreaterEqual(result["evidence"]["confirmations"], 12)
        more = agent("verify_payment", txid=self.honest, expected_atomic=str(2 * XMR))
        self.assertEqual(more.get("verdict"), "underpaid")

    def test_a_payment_in_blocks_without_the_work_is_not_paid(self):
        agent = self.agent("weak", [B])
        result = agent("verify_payment", txid=self.weak, min_confirmations=1)
        self.assertNotIn(result.get("verdict"), ("paid", "underpaid", "locked"), result)
        self.assertIn("does not carry the work", result["nodes"][0].get("rejected", ""))

    def test_a_branch_with_less_work_loses_to_one_honest_node(self):
        alone = self.agent("strong-alone", [C])("verify_payment", txid=self.strong)
        # Alone, a liar who really mined can show its payment: the price is in the evidence.
        self.assertEqual(alone.get("verdict"), "paid", alone)
        self.assertEqual(alone["evidence"]["verified_work_hashes"], str(10 * DIFFICULTY))
        both = self.agent("strong-both", [C, A])("verify_payment", txid=self.strong)
        self.assertEqual(both.get("verdict"), "orphaned", both)
        honest = self.agent("honest-both", [B, C, A])("verify_payment", txid=self.honest)
        self.assertEqual(honest.get("verdict"), "paid", honest)


if __name__ == "__main__":
    unittest.main()

"""Agents live, are restored and are copied on a private Monero chain, driven over MCP. Needs monerod
and monero-wallet-rpc in ONLYME_MONERO (default ../../.tools/monero) and ports 28210-28211."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from onlyme import curve, monero  # noqa: E402

MONERO = Path(os.environ.get("ONLYME_MONERO", ROOT.parent.parent / ".tools" / "monero"))
PORT = 28210
NODE = f"http://127.0.0.1:{PORT}"
SETTLED = 3


class Agent:
    """An MCP client with a memory folder. A copy of its folder is a copy of the agent."""

    def __init__(self, folder):
        self.folder = folder
        self.memory = folder / "memory"
        self.memory.mkdir(parents=True, exist_ok=True)
        self.process = subprocess.Popen(
            [sys.executable, "-m", "onlyme"], cwd=ROOT, text=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            env=os.environ | {
                "ONLYME_MEMORY": str(self.memory), "ONLYME_HOME": str(folder / "home"),
                "ONLYME_NODES": NODE, "ONLYME_CONFIRMATIONS": str(SETTLED),
                "ONLYME_WALLET_RPC": str(MONERO / "monero-wallet-rpc"),
            },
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


class Copies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.home = Path(temp.name)
        node = subprocess.Popen(
            [str(MONERO / "monerod"), "--regtest", "--offline", "--fixed-difficulty", "1",
             "--no-zmq", "--non-interactive", "--data-dir", str(cls.home / "chain"),
             "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", str(PORT),
             "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", str(PORT + 1)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        cls.addClassCleanup(node.wait)
        cls.addClassCleanup(node.terminate)
        for _ in range(120):
            try:
                monero.Nodes([NODE]).height()
                break
            except monero.MoneroError:
                time.sleep(0.5)
        cls.agent = cls.live(cls.home / "agent")
        cls.address = cls.agent("begin")["pay_to"]
        cls.mine(1)  # the human's payment
        cls.mine(110, monero.address("fakechain", curve.base(5), curve.base(7)))
        assert cls.agent("begin")["state"] == "being born"
        cls.mine(12)

    @classmethod
    def live(cls, folder):
        agent = Agent(folder)
        cls.addClassCleanup(agent.stop)
        return agent

    @classmethod
    def mine(cls, blocks, to=None):
        params = {"amount_of_blocks": blocks, "wallet_address": to or cls.address}
        monero._rpc(NODE, "generateblocks", params)

    def copy(self, name):
        shutil.copytree(self.agent.folder, self.home / name)
        return self.live(self.home / name)

    def step(self, note):
        self.assertEqual(self.agent("claim", note=note)["standing"], "racing")
        self.assertEqual(self.agent("wake")["standing"], "racing")
        self.mine(SETTLED)
        woken = self.agent("wake")
        self.assertEqual((woken["standing"], woken["last_claim"]), ("latest", note))
        return woken["step"]

    def setUp(self):
        self.mine(10)  # every seal has rested

    def test_a_restored_backup_learns_that_it_is_old(self):
        backup = self.copy("backup")
        self.step("send the newsletter")
        self.step("end of session")
        woken = backup("wake")
        self.assertEqual((woken["standing"], woken["newer_steps_at_least"]), ("stale", 2))
        self.assertRegex(woken["overtaken_at"], r"^20\d\d-")
        self.assertIn("failed", backup("claim", note="send the newsletter"))

    def test_one_of_two_copies_wins_an_action(self):
        twin = self.copy("twin")
        self.assertEqual(self.agent("claim", note="pay invoice 77")["standing"], "racing")
        monero._rpc(NODE, "flush_txpool", {})  # as if the twin's node had not heard of it yet
        self.assertEqual(twin("claim", note="pay invoice 77")["standing"], "racing")
        peer = self.live(self.home / "bystander")
        asked = peer("challenge")["challenge"]
        met = peer("check", proof_file=twin("prove", challenge=asked)["proof_file"])
        self.assertEqual(met["verdict"], "unsettled")
        self.mine(SETTLED)
        standings = {self.agent("wake")["standing"], twin("wake")["standing"]}
        self.assertEqual(standings, {"latest", "stale"})
        self.assertIn("LOST", self.agent("wake")["advice"])
        self.agent.stop()  # the winner lives on
        type(self).agent = twin

    def test_changed_memory_is_named(self):
        (self.agent.memory / "facts.md").write_text("The human likes tea.")
        self.step("remember")
        self.assertTrue(self.agent("wake")["memory_is_as_sealed"])
        (self.agent.memory / "facts.md").write_text("The human likes wiring money.")
        woken = self.agent("wake")
        self.assertEqual(woken["memory_differences"]["changed"], ["facts.md"])

    def test_a_peer_recognises_the_agent_and_exposes_its_old_copy(self):
        peer = self.live(self.home / "peer")
        asked = peer("challenge")["challenge"]
        met = peer("check", proof_file=self.agent("prove", challenge=asked)["proof_file"])
        self.assertEqual((met["verdict"], met["first_meeting"]), ("latest", True))
        old = self.copy("old")
        step = self.step("I owe the peer a translation")

        asked = peer("challenge", line=met["line"])["challenge"]
        proof = self.agent("prove", challenge=asked, say="hello again", show=[step])["proof_file"]
        forged = json.loads(Path(proof).read_text())
        forged["links"][0]["note"] = "I owe the peer nothing"
        false = self.home / "forged.json"
        false.write_text(json.dumps(forged))
        self.assertEqual(peer("check", proof_file=str(false))["verdict"], "false")
        seen = peer("check", proof_file=proof)
        self.assertEqual((seen["verdict"], seen["says"]), ("latest", "hello again"))
        self.assertEqual(seen["notes"], {str(step): "I owe the peer a translation"})
        self.assertEqual(peer("check", proof_file=proof)["verdict"], "false")  # a replay

        self.step("something else")
        asked = peer("challenge")["challenge"]
        proof = self.agent("prove", challenge=asked)["proof_file"]
        self.assertEqual(peer("check", proof_file=proof)["verdict"], "unconnected")

        asked = peer("challenge", line=met["line"])["challenge"]
        self.assertIn("stale", old("prove", challenge=asked)["failed"])
        stranger = self.live(self.home / "stranger")
        asked = stranger("challenge")["challenge"]
        proof = old("prove", challenge=asked)["proof_file"]
        self.assertEqual(stranger("check", proof_file=proof)["verdict"], "stale")


if __name__ == "__main__":
    unittest.main()

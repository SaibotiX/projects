"""The whole product over its real interface: two MCP servers, a gate and a private Monero chain.

Needs monerod and monero-wallet-rpc in ../../.tools/monero (or MONERO_BIN) and ports 28100-28109.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ringpass.chain import Chain, ChainError
from ringpass.wallet import Wallet, WalletError

BIN = Path(os.environ.get("MONERO_BIN", ROOT.parent.parent / ".tools/monero"))
DAEMON, CROWD, AGENT, UPSTREAM, GATE, SOCKS = 28100, 28102, 28103, 28104, 28105, 28106
ORIGIN = f"http://127.0.0.1:{GATE}"
LOGIN = "agent:secret"
XMR = 10**12


class Service(BaseHTTPRequestHandler):
    """The service behind the gate: tells every caller what it was told about them."""

    def do_POST(self):
        text = self.rfile.read(int(self.headers["Content-Length"])).decode()
        data = json.dumps({"member": self.headers["X-RingPass-Member"], "text": text,
                           "pass_leaked": "RingPass" in self.headers}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def socks_proxy(seen):
    """Just enough SOCKS5 to stand in for Tor; records (credentials, host, port)."""
    listener = socket.create_server(("127.0.0.1", SOCKS))

    def pump(a, b):
        try:
            while data := a.recv(65536):
                b.sendall(data)
            b.shutdown(socket.SHUT_WR)
        except OSError:
            pass

    def serve(client):
        client.recv(4)
        client.sendall(b"\x05\x02")
        credentials = client.recv(600)
        client.sendall(b"\x01\x00")
        ask = client.recv(600)
        host, port = ask[5:5 + ask[4]].decode(), int.from_bytes(ask[-2:], "big")
        seen.append((credentials, host, port))
        remote = socket.create_connection((host, port))
        client.sendall(b"\x05\x00\x00\x01" + bytes(6))
        threading.Thread(target=pump, args=(client, remote), daemon=True).start()
        pump(remote, client)
        client.close()
        remote.close()

    def accept():
        while True:
            try:
                client = listener.accept()[0]
            except OSError:
                return
            threading.Thread(target=serve, args=(client,), daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()
    return listener


class Agent:
    """An MCP client."""

    def __init__(self, home, **settings):
        env = {**os.environ, "RINGPASS_HOME": str(home),
               "RINGPASS_DAEMON": f"http://127.0.0.1:{DAEMON}", **settings}
        self.process = subprocess.Popen([sys.executable, str(ROOT / "serve.py")], env=env,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.request("initialize", {"protocolVersion": "2025-06-18"})

    def request(self, method, params):
        line = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())["result"]

    def fails(self, tool, **arguments):
        result = self.request("tools/call", {"name": tool, "arguments": arguments})
        assert result.get("isError"), result
        return result["content"][0]["text"]

    def call(self, tool, **arguments):
        result = self.request("tools/call", {"name": tool, "arguments": arguments})
        assert not result.get("isError"), result
        return json.loads(result["content"][0]["text"])

    def close(self):
        self.process.stdin.close()
        self.process.wait(10)
        self.process.stdout.close()


def until_ready(probe):
    for _ in range(150):
        try:
            return probe()
        except (ChainError, WalletError):
            time.sleep(0.2)
    raise RuntimeError("a Monero process did not start")


@unittest.skipUnless((BIN / "monerod").exists(), "Monero binaries not found")
class Regtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = Path(tempfile.mkdtemp(prefix="ringpass-"))
        cls.addClassCleanup(shutil.rmtree, cls.temp)
        cls.start("monerod", "--regtest", "--offline", "--fixed-difficulty", "1", "--data-dir",
                  cls.temp / "chain", "--no-zmq", "--non-interactive", "--rpc-bind-ip",
                  "127.0.0.1", "--rpc-bind-port", DAEMON, "--p2p-bind-ip", "127.0.0.1",
                  "--p2p-bind-port", DAEMON + 1)
        cls.chain = Chain(f"http://127.0.0.1:{DAEMON}")
        until_ready(cls.chain.tip)
        cls.crowd = cls.wallet("crowd", CROWD, None)
        cls.agent = cls.wallet("agent", AGENT, LOGIN)
        cls.crowd_address = cls.crowd._call("get_address")["address"]
        agent_address = cls.agent._call("create_address", account_index=0)["address"]
        cls.mine(120)
        # Hidden amounts for the crowd; among them 2 XMR and 0.5 XMR to the agent's subaddress.
        for batch in range(14):
            amounts = [3 * XMR // 10] * 14
            to = [{"address": cls.crowd_address, "amount": amount} for amount in amounts]
            if batch in (5, 6):
                value = {5: 2 * XMR, 6: XMR // 2}[batch]
                to.insert(7, {"address": agent_address, "amount": value})
            cls.crowd._call("refresh")
            cls.crowd._call("transfer", destinations=to)
            cls.mine(1)
        cls.mine(15)
        service = ThreadingHTTPServer(("127.0.0.1", UPSTREAM), Service)
        threading.Thread(target=service.serve_forever, daemon=True).start()
        cls.addClassCleanup(service.server_close)
        cls.addClassCleanup(service.shutdown)

    @classmethod
    def start(cls, program, *arguments):
        process = subprocess.Popen([str(BIN / program), *map(str, arguments)], cwd=cls.temp,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        cls.addClassCleanup(process.wait)
        cls.addClassCleanup(process.terminate)

    @classmethod
    def wallet(cls, name, port, login):
        folder = cls.temp / name
        folder.mkdir()
        access = ["--rpc-login", login] if login else ["--disable-rpc-login"]
        cls.start("monero-wallet-rpc", "--wallet-dir", folder, "--rpc-bind-port", port,
                  "--daemon-address", f"127.0.0.1:{DAEMON}", "--trusted-daemon", *access,
                  "--allow-mismatched-daemon-version", "--log-file", folder / "log")
        wallet = Wallet(f"http://127.0.0.1:{port}", login)
        until_ready(lambda: wallet._call("get_version"))
        wallet._call("create_wallet", filename=name, password="", language="English")
        return wallet

    @classmethod
    def mine(cls, blocks):
        cls.chain._method("generateblocks", amount_of_blocks=blocks,
                          wallet_address=cls.crowd_address)

    def agents(self, **settings):
        operator = Agent(self.temp / "operator")
        visitor = Agent(self.temp / "visitor", RINGPASS_WALLET=f"http://127.0.0.1:{AGENT}",
                        RINGPASS_WALLET_LOGIN=LOGIN, **settings)
        self.addCleanup(visitor.close)
        self.addCleanup(operator.close)
        return operator, visitor

    def open(self, operator, **changes):
        terms = {"name": "forum", "upstream": f"http://127.0.0.1:{UPSTREAM}", "port": GATE,
                 "audience": ORIGIN, "min_xmr": "1", "rules": "Be kind.", **changes}
        gate = operator.call("gate_open", **terms)
        self.addCleanup(lambda: operator.request("tools/call", {
            "name": "gate_close", "arguments": {"name": "forum"}}))
        return gate

    def test_anonymous_admission_from_first_visit_to_ban(self):
        seen = []
        proxy = socks_proxy(seen)
        self.addCleanup(proxy.close)
        operator, visitor = self.agents(RINGPASS_SOCKS=f"127.0.0.1:{SOCKS}")
        self.open(operator)

        began = time.monotonic()
        first = visitor.call("visit", url=ORIGIN + "/post", method="POST", body="hello")
        print(f"\nfirst visit with admission: {time.monotonic() - began:.2f} s, "
              f"crowd {first['ringpass']['crowd']}")
        body = json.loads(first["body"])
        self.assertEqual((first["status"], body["text"]), (200, "hello"))
        self.assertFalse(body["pass_leaked"])
        self.assertEqual(first["ringpass"]["rules_of_the_service"], "Be kind.")
        self.assertEqual(first["route"], "socks")
        self.assertGreaterEqual(first["ringpass"]["crowd"], 32)
        member = body["member"]

        # Another session, and even spending the output, leaves the pseudonym unchanged.
        self.agent._call("sweep_all", address=self.crowd_address)
        self.mine(1)
        visitor.close()
        operator2, again = self.agents()
        second = again.call("visit", url=ORIGIN + "/post", method="POST", body="again")
        self.assertEqual(json.loads(second["body"])["member"], member)

        time.sleep(1)
        listed = operator.call("gate_members", name="forum")
        self.assertEqual([(m["member"], m["requests"]) for m in listed], [(member, 2)])
        operator.call("gate_ban", name="forum", member=member, reason="spam")
        time.sleep(1)
        refused = again.call("visit", url=ORIGIN + "/post", method="POST", body="x")
        self.assertEqual((refused["status"], json.loads(refused["body"])["reason"]), (403, "spam"))
        # The ban outlives the gate, and a fresh proof does not get around it.
        operator.call("gate_close", name="forum")
        self.open(operator)
        self.assertIn("spam", again.fails("visit", url=ORIGIN + "/post", method="POST", body="x"))
        operator.call("gate_unban", name="forum", member=member)
        time.sleep(1)
        self.assertEqual(200, again.call("visit", url=ORIGIN + "/post", method="POST",
                                         body="x")["status"])

    def test_what_the_visitor_refuses(self):
        operator, visitor = self.agents()
        self.open(operator, min_xmr="50")
        self.assertIn("no output qualifies",
                      visitor.fails("visit", url=ORIGIN + "/", method="POST", body=""))
        operator.call("gate_close", name="forum")
        self.open(operator, audience="http://elsewhere.onion")
        self.assertIn("made out to",
                      visitor.fails("visit", url=ORIGIN + "/", method="POST", body=""))

    def test_the_wallet_derives_every_kind_of_output(self):
        for wallet in (self.agent, self.crowd):
            coins = wallet.coins()
            for coin in coins[:1] + coins[-3:]:  # reward, plain, change and subaddress outputs
                self.assertEqual(wallet.secret(coin, self.chain).amount, coin.amount)


if __name__ == "__main__":
    unittest.main()

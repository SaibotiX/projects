"""The core promise, over MCP against a private chain: all of the period, nothing else, no lies.

Run: python3 -m unittest tests/test_viewslice.py   (needs ../../.tools/monero or MONERO_BIN)
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor")]

from viewslice import curve, grant, scan, wallet  # noqa: E402
from viewslice.address import parse  # noqa: E402
from viewslice.chain import Node, NodeError, rpc  # noqa: E402

BIN = Path(os.environ.get("MONERO_BIN", ROOT.parents[1] / ".tools" / "monero"))
COIN = 10**12


def free_ports(count):
    found = []
    for port in range(28300, 28400):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
        found.append(port)
    return found[-count:]


class Agent:
    """An MCP client with a server of its own."""

    def __init__(self, home, node, wallet=None):
        env = os.environ | {"VIEWSLICE_NODE": node, "VIEWSLICE_HOME": str(home)}
        if wallet:
            env["VIEWSLICE_WALLET"] = wallet
        self.process = subprocess.Popen([sys.executable, str(ROOT / "serve.py")], env=env,
                                        text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.request("initialize", {"protocolVersion": "2025-06-18"})

    def request(self, method, params):
        message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())["result"]

    def __call__(self, name, **arguments):
        result = self.request("tools/call", {"name": name, "arguments": arguments})
        return json.loads(result["content"][0]["text"])

    def close(self):
        self.process.stdin.close()
        self.process.wait(20)
        self.process.stdout.close()


class ViewsliceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.started = []
        folder = tempfile.TemporaryDirectory(prefix="viewslice-")
        cls.addClassCleanup(folder.cleanup)
        cls.addClassCleanup(cls.stop)
        cls.dir = Path(folder.name)
        node, p2p, *wallets = free_ports(5)
        cls.node = cls.start(node, "get_info", "monerod", "--regtest", "--offline",
                             "--fixed-difficulty", "1", "--no-zmq", "--non-interactive",
                             "--data-dir", cls.dir / "chain", "--rpc-bind-ip", "127.0.0.1",
                             "--rpc-bind-port", node, "--p2p-bind-ip", "127.0.0.1",
                             "--p2p-bind-port", p2p)
        cls.miner, cls.shop, cls.other = (
            cls.wallet(name, port, node) for name, port in zip(("miner", "shop", "other"), wallets))
        cls.payer = cls.address(cls.miner)
        cls.main, cls.stranger = cls.address(cls.shop), cls.address(cls.other)
        cls.invoice, cls.hidden, cls.quiet = rpc(
            cls.shop, "create_address", {"account_index": 0, "count": 3})["addresses"]
        cls.mine(100)
        cls.before = cls.pay(cls.miner, (cls.main, 5))
        cls.mine(12)
        cls.first = cls.height()
        cls.sale = cls.pay(cls.miner, (cls.invoice, 2), (cls.stranger, 1))
        cls.tip = cls.pay(cls.miner, (cls.hidden, 0.5))
        cls.mine(1)
        cls.rent = cls.pay(cls.shop, (cls.stranger, 3))  # spends the coin from before
        cls.mine(1)
        cls.last = cls.height() - 1
        cls.after = cls.pay(cls.miner, (cls.main, 7))
        cls.mine(12)
        cls.keeper = Agent(cls.dir / "keeper", cls.node, cls.shop)
        cls.reader = Agent(cls.dir / "reader", cls.node)
        cls.addClassCleanup(cls.keeper.close)
        cls.addClassCleanup(cls.reader.close)
        cls.made = cls.keeper("make_grant", first=cls.first, last=cls.last, cover=[cls.quiet])
        cls.opened = cls.ask(cls.made["file"])

    @classmethod
    def stop(cls):
        for process in reversed(cls.started):
            process.terminate()
            process.wait(30)

    @classmethod
    def start(cls, port, probe, program, *options):
        cls.started.append(subprocess.Popen(
            [str(part) for part in (BIN / program, *options)], cwd=cls.dir,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        url = f"http://127.0.0.1:{port}"
        for _ in range(300):
            try:
                rpc(url, probe, {})
                return url
            except NodeError:
                time.sleep(0.1)
        raise RuntimeError(f"{program} did not start")

    @classmethod
    def wallet(cls, name, port, node):
        (cls.dir / name).mkdir()
        url = cls.start(port, "get_version", "monero-wallet-rpc", "--wallet-dir", cls.dir / name,
                        "--disable-rpc-login", "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port",
                        port, "--daemon-address", f"127.0.0.1:{node}", "--trusted-daemon",
                        "--allow-mismatched-daemon-version", "--log-file", cls.dir / f"{name}.log")
        rpc(url, "create_wallet", {"filename": name, "password": "", "language": "English"})
        return url

    @staticmethod
    def address(wallet):
        return rpc(wallet, "get_address", {"account_index": 0})["address"]

    @classmethod
    def mine(cls, blocks):
        rpc(cls.node, "generateblocks", {"amount_of_blocks": blocks, "wallet_address": cls.payer})

    @classmethod
    def height(cls):
        return rpc(cls.node, "get_block_count", {})["count"]

    @classmethod
    def pay(cls, wallet, *payments):
        rpc(wallet, "refresh", {})
        return rpc(wallet, "transfer", {"destinations": [
            {"address": to, "amount": int(xmr * COIN)} for to, xmr in payments]})["tx_hash"]

    @classmethod
    def ask(cls, path, **changes):
        question = {"first": cls.first, "last": cls.last, "addresses": [cls.main]} | changes
        return cls.reader("open_grant", file=str(path), **question)

    def rows(self, **which):
        return self.reader("rows", grant=self.opened["grant"], **which)["rows"]

    def forged(self, change):
        head, _, shared = Path(self.made["file"]).read_bytes().partition(b"\n")
        header, shared = json.loads(head), bytearray(shared)
        change(header, shared)
        path = self.dir / "forged.viewslice"
        path.write_bytes(json.dumps(header).encode() + b"\n" + shared)
        return self.ask(path)

    def test_reader_sees_every_receipt_of_the_period_and_no_other(self):
        self.assertEqual(self.opened["verdict"], "proven")
        self.assertEqual({(r["txid"], r["xmr"], r["address"]) for r in self.rows(kind="income")},
                         {(self.sale, "2", self.invoice), (self.tip, "0.5", self.hidden)})
        told = json.dumps([self.opened, self.rows()])
        self.assertNotIn(self.after, told)

    def test_change_is_not_income_and_a_payment_names_its_coin(self):
        (payment,) = self.rows(kind="payment")
        self.assertEqual((payment["txid"], payment["xmr"]), (self.rent, "3"))
        self.assertEqual([(c["txid"], c["xmr"]) for c in payment["coins_used"]],
                         [(self.before, "5")])
        self.assertEqual(self.opened["earlier_coins_disclosed"], 1)

    def test_a_receipt_cannot_be_hidden_by_changing_its_secret(self):
        def swap(header, shared):
            shared[:] = shared[32:] + shared[:32]
        self.assertEqual(self.forged(swap)["verdict"], "false")

        def cut(header, shared):
            del shared[-32:]
        self.assertEqual(self.forged(cut)["verdict"], "false")

    def dishonest(self, change_keys=lambda keys: None, change_walk=lambda seen, keys: None):
        """A grant with valid proofs from a wallet program that was rewritten to lie."""
        keys = wallet.read(self.shop)
        change_keys(keys)

        def lying_walk(*args, **options):
            seen = scan.walk(*args, **options)
            change_walk(seen, keys)
            return seen
        with mock.patch.object(grant, "walk", lying_walk):
            data, _ = grant.make(Node(self.node), keys, self.first, self.last, [],
                                 lambda done, total: None)
        path = self.dir / "dishonest.viewslice"
        path.write_bytes(data)
        return self.ask(path)

    def test_a_wallet_that_keeps_quiet_about_an_address_is_found_out(self):
        def forget(keys):
            del keys.addresses[parse(self.hidden).spend]
        opened = self.dishonest(change_keys=forget)
        self.assertEqual((opened["income_xmr"], opened["warnings"]), ("2.5", 1))

    def test_a_wallet_that_swaps_one_secret_and_proves_again_is_found_out(self):
        def swap(seen, keys):
            receipt = next(r for r in seen.receipts if r.txid == self.tip)
            at = seen.shared.index(receipt.shared)
            seen.shared[at : at + 32] = curve.base(curve.random_scalar())
            seen.receipts.remove(receipt)
        self.assertEqual(self.dishonest(change_walk=swap)["verdict"], "false")

    def test_a_spend_cannot_be_invented(self):
        def other_coin(header, shared):
            header["coins"][0]["txid"] = self.sale
        self.assertEqual(self.forged(other_coin)["verdict"], "false")

    def test_reader_is_told_when_the_grant_does_not_answer(self):
        self.assertEqual(self.ask(self.made["file"], addresses=[self.quiet])["unmet"], [])
        self.assertEqual(len(self.ask(self.made["file"], addresses=[self.stranger])["unmet"]), 1)
        self.assertEqual(len(self.ask(self.made["file"], last=self.last + 1)["unmet"]), 1)

    def test_books_are_compared_in_both_directions(self):
        books = self.dir / "books.csv"
        books.write_text(f"direction,xmr,txid\nin,2,{self.sale}\nout,2.5,{self.rent}\n"
                         f"in,7,{self.after}\n")
        found = self.reader("reconcile", grant=self.opened["grant"], books_file=str(books))
        self.assertFalse(found["books_match"])
        self.assertEqual(found["bookings_that_agree"], 1)
        self.assertEqual(found["wrong_amount"][0]["chain_xmr"], "3")
        self.assertEqual(found["booked_but_not_proven_on_lines"], [4])
        self.assertEqual([m["txid"] for m in found["on_chain_but_not_booked"]], [self.tip])


if __name__ == "__main__":
    unittest.main()

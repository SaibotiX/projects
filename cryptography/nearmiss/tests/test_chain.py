"""The right values are what Monero 0.18 itself produces: a private chain, real wallets, a payment.

Needs monerod and monero-wallet-rpc in NEARMISS_MONERO (default: the project's .tools/monero) and
the ports 28250-28253. Takes about half a minute.
"""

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
sys.path.insert(0, str(ROOT))

from nearmiss.curve import G, L, add, decode, encode, hash_to_point, keccak256, mul, neg  # noqa: E402
from nearmiss.engine import execute  # noqa: E402
from nearmiss.routines import ROUTINES, Values, num, varint  # noqa: E402

BINARIES = Path(os.environ.get("NEARMISS_MONERO", ROOT.parents[1] / ".tools" / "monero"))
NODE, P2P, PAYER, PAYEE = range(28250, 28254)
hexed = bytes.fromhex


def right(name, **case):
    return execute(ROUTINES[name], case).values["output"].data


def post(port, path, body):
    request = urllib.request.Request(f"http://127.0.0.1:{port}/{path}", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as reply:
        return json.load(reply)


def rpc(port, method, **params):
    reply = post(port, "json_rpc", {"jsonrpc": "2.0", "id": 0, "method": method, "params": params})
    if "error" in reply:
        raise RuntimeError(f"{method}: {reply['error']}")
    return reply["result"]


def serialised_prefix(tx):
    out = varint(tx["version"]) + varint(tx["unlock_time"]) + varint(len(tx["vin"]))
    for entry in tx["vin"]:
        key = entry["key"]
        out += b"\2" + varint(key["amount"]) + varint(len(key["key_offsets"]))
        out += b"".join(map(varint, key["key_offsets"])) + hexed(key["k_image"])
    out += varint(len(tx["vout"]))
    for output in tx["vout"]:
        target = output["target"]["tagged_key"]
        out += varint(output["amount"]) + b"\3" + hexed(target["key"]) + hexed(target["view_tag"])
    return out + varint(len(tx["extra"])) + bytes(tx["extra"])


def clsag_holds(message, keys, commitments, pseudo_out, image, signature):
    """Verifies as a node does, written apart from the signer under test."""
    size = len(keys)
    s = [num(signature[32 * i:32 * i + 32]) for i in range(size)]
    first, small_d = num(signature[32 * size:32 * size + 32]), signature[-32:]
    ring, big_d, offset = b"".join(keys + commitments), mul(8, decode(small_d)), decode(pseudo_out)

    def scalar(text, *rest):
        return num(keccak256(text.ljust(32, b"\0") + ring + b"".join(rest))) % L

    mu_p = scalar(b"CLSAG_agg_0", image, small_d, pseudo_out)
    mu_c = scalar(b"CLSAG_agg_1", image, small_d, pseudo_out)
    c = first
    for i in range(size):
        left = add(mul(s[i], G), mul(c * mu_p % L, decode(keys[i])),
                   mul(c * mu_c % L, add(decode(commitments[i]), neg(offset))))
        r = add(mul(s[i], hash_to_point(keys[i])), mul(c * mu_p % L, decode(image)),
                mul(c * mu_c % L, big_d))
        c = scalar(b"CLSAG_round", pseudo_out, message, encode(left), encode(r))
    return c == first


class Chain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(prefix="nearmiss-")
        cls.addClassCleanup(folder.cleanup)
        home = Path(folder.name)
        cls.start(NODE, "get_info", "monerod", "--regtest", "--offline", "--fixed-difficulty", "1",
                  "--no-zmq", "--non-interactive", "--data-dir", home / "chain", "--p2p-bind-ip",
                  "127.0.0.1", "--p2p-bind-port", P2P, "--log-file", home / "node.log")
        for port in (PAYER, PAYEE):
            (home / str(port)).mkdir()
            cls.start(port, "get_version", "monero-wallet-rpc", "--wallet-dir", home / str(port),
                      "--disable-rpc-login", "--trusted-daemon", "--daemon-address",
                      f"127.0.0.1:{NODE}", "--allow-mismatched-daemon-version",
                      "--log-file", home / f"{port}.log")
            rpc(port, "create_wallet", filename="w", password="", language="English")
        cls.payer, cls.payee = cls.wallet(PAYER), cls.wallet(PAYEE)
        rpc(NODE, "generateblocks", amount_of_blocks=80, wallet_address=cls.payer["address"])
        rpc(PAYER, "refresh")
        integrated = rpc(PAYEE, "make_integrated_address", payment_id="0123456789abcdef")
        cls.integrated = integrated["integrated_address"]
        cls.paid = 1_234_567_890_123
        sent = rpc(PAYER, "transfer", get_tx_key=True,
                   destinations=[{"address": cls.integrated, "amount": cls.paid}])
        cls.sent, cls.txid, cls.tx_secret = sent, sent["tx_hash"], hexed(sent["tx_key"])
        cls.block_hash = rpc(NODE, "generateblocks", amount_of_blocks=1,
                             wallet_address=cls.payer["address"])["blocks"][0]
        cls.sub_address = rpc(PAYEE, "create_address", account_index=0)["address"]
        cls.sub_keys = right("subaddress", view_secret=cls.payee["view"], account=0, index=1,
                             spend_public=cls.payee["spend_public"])
        cls.sent_to_sub = rpc(PAYER, "transfer", get_tx_key=True, destinations=[
            {"address": cls.sub_address, "amount": cls.paid}])
        rpc(NODE, "generateblocks", amount_of_blocks=1, wallet_address=cls.payer["address"])
        rpc(PAYEE, "refresh")
        entry = post(NODE, "get_transactions", {"txs_hashes": [cls.txid], "decode_as_json": True})
        cls.tx = json.loads(entry["txs"][0]["as_json"])
        entry = post(NODE, "get_transactions", {"txs_hashes": [cls.txid], "split": True})["txs"][0]
        cls.unprunable, cls.prunable = hexed(entry["pruned_as_hex"]), hexed(entry["prunable_as_hex"])

    @classmethod
    def start(cls, port, probe, program, *arguments):
        command = [BINARIES / program, "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", port]
        process = subprocess.Popen([str(c) for c in (*command, *arguments)],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        cls.addClassCleanup(process.wait)
        cls.addClassCleanup(process.terminate)
        for _ in range(300):
            if process.poll() is not None:
                raise RuntimeError(f"{program} stopped with code {process.returncode}")
            try:
                return rpc(port, probe)
            except OSError:
                time.sleep(0.1)
        raise RuntimeError(f"{program} did not answer")

    @staticmethod
    def wallet(port):
        view, spend = (hexed(rpc(port, "query_key", key_type=kind)["key"])
                       for kind in ("view_key", "spend_key"))
        return {"view": view, "spend": spend, "address": rpc(port, "get_address")["address"],
                "view_public": encode(mul(num(view), G)), "spend_public": encode(mul(num(spend), G))}

    def text(self, kind, keys, payment_id=b""):
        return right("address", network="mainnet", kind=kind, spend_public=keys[:32],
                     view_public=keys[32:], payment_id=payment_id)

    def test_wallet_keys_and_addresses(self):
        w = self.payee
        self.assertEqual(right("view_key", spend_key=w["spend"]), w["view"])
        self.assertEqual(right("public_key", secret_key=w["spend"]), w["spend_public"])
        rpc(PAYEE, "create_account")
        rpc(PAYEE, "create_address", account_index=1, count=2)
        for account, index in ((0, 0), (1, 2)):
            shown = rpc(PAYEE, "get_address", account_index=account, address_index=[index])
            keys = right("subaddress", view_secret=w["view"], spend_public=w["spend_public"],
                         account=account, index=index)
            self.assertEqual(self.text("subaddress" if account else "standard", keys),
                             shown["addresses"][0]["address"])
        self.assertEqual(self.text("integrated", w["spend_public"] + w["view_public"],
                                   hexed("0123456789abcdef")), self.integrated)

    def test_payment(self):
        w, extra = self.payee, bytes(self.tx["extra"])
        tx_public = right("public_key", secret_key=self.tx_secret)
        self.assertIn(b"\1" + tx_public, extra)
        self.assertIn(b"\2\x09\1" + right("encrypted_payment_id", tx_secret=self.tx_secret,
                                          view_public=w["view_public"],
                                          payment_id=hexed("0123456789abcdef")), extra)
        keys = [output["target"]["tagged_key"] for output in self.tx["vout"]]
        ours = [right("output_key", tx_secret=self.tx_secret, view_public=w["view_public"],
                      spend_public=w["spend_public"], index=i).hex() for i in range(len(keys))]
        index = next(i for i, key in enumerate(keys) if key["key"] == ours[i])
        derived = encode(mul(8 * num(self.tx_secret), decode(w["view_public"])))
        self.assertEqual(right("view_tag", derived=derived, index=index).hex(),
                         keys[index]["view_tag"])
        ringct, case = self.tx["rct_signatures"], {"derived": derived, "index": index,
                                                   "amount": self.paid}
        self.assertEqual(right("encrypted_amount", **case).hex(), ringct["ecdhInfo"][index]["amount"])
        self.assertEqual(right("commitment", **case).hex(), ringct["outPk"][index])
        received = rpc(PAYEE, "incoming_transfers", transfer_type="all")["transfers"][0]
        self.assertEqual(right("key_image", view_secret=w["view"], spend_secret=w["spend"],
                               tx_public=tx_public, index=index).hex(), received["key_image"])

    def test_wallet_accepts_the_signature_and_the_payment_proof(self):
        w, nonce = self.payee, (123456789).to_bytes(32, "little")
        for mode in ("spend", "view"):
            for message in ("hello", "x" * 200):
                signed = right("message_signature", message=message, mode=mode, nonce=nonce,
                               spend_public=w["spend_public"], view_public=w["view_public"],
                               secret_key=w[mode])
                shown = rpc(PAYER, "verify", data=message, address=w["address"], signature=signed)
                self.assertEqual((shown["good"], shown["version"], shown["signature_type"]),
                                 (True, 2, mode))
        for sent, address, keys, sub in (
                (self.sent, w["address"], w["spend_public"] + w["view_public"], False),
                (self.sent_to_sub, self.sub_address, self.sub_keys, True)):
            proof = right("payment_proof", txid=hexed(sent["tx_hash"]), message="order 7",
                          spend_public=keys[:32], view_public=keys[32:], is_subaddress=sub,
                          tx_secret=hexed(sent["tx_key"]), nonce=nonce)
            shown = rpc(PAYEE, "check_tx_proof", txid=sent["tx_hash"], address=address,
                        message="order 7", signature=proof)
            self.assertEqual((shown["good"], shown["received"]), (True, self.paid))

    def test_hashes_of_transaction_and_block(self):
        prefix = serialised_prefix(self.tx)
        self.assertTrue(self.unprunable.startswith(prefix))
        self.assertEqual(right("transaction_id", prefix=prefix, ringct_prunable=self.prunable,
                               ringct_base=self.unprunable[len(prefix):]).hex(), self.txid)
        block = rpc(NODE, "get_block", hash=self.block_hash)
        header, listed = json.loads(block["json"]), block.get("tx_hashes", [])
        self.assertEqual(listed, [self.txid])
        miner = post(NODE, "get_transactions", {"txs_hashes": [block["miner_tx_hash"]]})["txs"][0]
        blob = hexed(miner["as_hex"] or miner["pruned_as_hex"])
        self.assertEqual(right("transaction_id", prefix=blob[:-1], ringct_base=blob[-1:],
                               ringct_prunable=b"").hex(), block["miner_tx_hash"])
        root = right("tree_hash", hashes=[hexed(block["miner_tx_hash"]), hexed(self.txid)])
        self.assertEqual(right("block_id", major=header["major_version"],
                               minor=header["minor_version"], timestamp=header["timestamp"],
                               previous_id=hexed(header["prev_id"]), nonce=header["nonce"],
                               tree_root=root, other_transactions=len(listed)).hex(), self.block_hash)

    def test_ring_signature(self):
        prefix, prunable = serialised_prefix(self.tx), self.tx["rctsig_prunable"]
        proof = prunable["bpp"][0]
        message = right("clsag_message", prefix_hash=keccak256(prefix),
                        ringct_base=self.unprunable[len(prefix):],
                        **{name.lower(): hexed(proof[name]) for name in ("A", "A1", "B", "r1", "s1",
                                                                         "d1")},
                        left=[hexed(x) for x in proof["L"]], right=[hexed(x) for x in proof["R"]])
        spent, position, offsets = self.tx["vin"][0]["key"], 0, []
        for step in spent["key_offsets"]:
            position += step
            offsets.append({"amount": 0, "index": position})
        outs = post(NODE, "get_outs", {"outputs": offsets})["outs"]
        keys, commitments = ([hexed(out[field]) for out in outs] for field in ("key", "mask"))
        real = prunable["CLSAGs"][0]
        published = b"".join(map(hexed, real["s"])) + hexed(real["c1"]) + hexed(real["D"])
        self.assertTrue(clsag_holds(message, keys, commitments, hexed(prunable["pseudoOuts"][0]),
                                    hexed(spent["k_image"]), published))
        # The verifier accepts the network's signature, so it can judge the signer's.
        for case in ROUTINES["clsag"].cases(Values("1")):
            x = num(case["one_time_secret"])
            image = encode(mul(x, hash_to_point(case["ring_keys"][case["real_index"]])))
            self.assertTrue(clsag_holds(case["message"], case["ring_keys"],
                                        case["ring_commitments"], case["pseudo_out"], image,
                                        right("clsag", **case)))


if __name__ == "__main__":
    unittest.main()

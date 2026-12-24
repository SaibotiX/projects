"""What an agent gets from nearmiss. Runs in seconds and needs nothing but Python."""

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nearmiss.curve import L, encode, hash_to_point  # noqa: E402
from nearmiss.engine import diagnose, execute  # noqa: E402
from nearmiss.routines import ROUTINES, Values  # noqa: E402


def outputs(routine, cases, changes=()):
    return [execute(routine, case, changes).values["output"].data for case in cases]


class Client:
    def __init__(self):
        self.process = subprocess.Popen([sys.executable, ROOT / "serve.py"], text=True, cwd="/",
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def request(self, method, **params):
        message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())

    def call(self, tool, **arguments):
        result = self.request("tools/call", name=tool, arguments=arguments)["result"]
        text = result["content"][0]["text"]
        return text if result["isError"] else json.loads(text)

    def close(self):
        self.process.stdin.close()
        self.process.wait()
        self.process.stdout.close()


class Reference(unittest.TestCase):
    """The right values are Monero's: vectors from its own test suite (tests/crypto, tests/hash)."""

    def test_agrees_with_moneros_own_vectors(self):
        vectors = json.loads((ROOT / "tests" / "monero_vectors.json").read_text())

        def right(name, **case):
            return execute(ROUTINES[name], case).values["output"].data.hex()

        for data, point in vectors["hash_to_ec"]:
            self.assertEqual(encode(hash_to_point(bytes.fromhex(data))).hex(), point)
        for key, valid, public in vectors["secret_key_to_public_key"]:
            self.assertEqual(right("public_key", secret_key=bytes.fromhex(key)), public)
        for derived, index, tag in vectors["derive_view_tag"]:
            self.assertEqual(
                right("view_tag", derived=bytes.fromhex(derived), index=int(index)), tag)
        for root, data in vectors["tree_hash"]:
            hashes = [bytes.fromhex(data[i:i + 64]) for i in range(0, len(data), 64)]
            self.assertEqual(right("tree_hash", hashes=hashes), root)


class Search(unittest.TestCase):
    def test_every_mistake_is_named_and_no_other(self):
        for name, routine in ROUTINES.items():
            cases = routine.cases(Values("1"))
            right = outputs(routine, cases)
            sites = {}
            for case in cases:
                sites.update(execute(routine, case).sites)
            for mistake in (m for wrongs in sites.values() for m in wrongs):
                wrong = outputs(routine, cases, [mistake[:2]])
                if wrong == right:
                    continue  # the mistake does no harm in this routine
                with self.subTest(routine=name, mistake=mistake[:2]):
                    result = diagnose(routine, cases, {"output": wrong}, 5)
                    self.assertEqual(result.get("explanations"), [[mistake._asdict()]])

    def test_two_mistakes_at_once_are_named(self):
        for name, made in (
                ("output_key", {"hash function": "sha3-256", "output index": "uint64"}),
                # The second shows only in one case, which is not the first that comes out wrong.
                ("subaddress", {"hash function": "sha-256", "index 0/0": "not special"})):
            routine = ROUTINES[name]
            cases = routine.cases(Values("1"))
            result = diagnose(routine, cases, {"output": outputs(routine, cases, made)}, 60)
            self.assertIn(made, [{m["where"]: m["id"] for m in e} for e in result["explanations"]])


class Agent(unittest.TestCase):
    """An agent's own code, written here without the product's, over the real interface."""

    def setUp(self):
        self.client = Client()
        self.addCleanup(self.client.close)

    def view_keys(self, code):
        cases = self.client.call("cases", routine="view_key", seed="mine")["cases"]
        return self.client.call("diagnose", routine="view_key", seed="mine",
                                outputs=[code(bytes.fromhex(c["spend_key"])) for c in cases])

    def test_wrong_hash_library(self):
        def code(key):
            digest = int.from_bytes(hashlib.sha3_256(key).digest(), "little")
            return (digest % L).to_bytes(32, "little").hex()

        result = self.view_keys(code)
        self.assertEqual(result["verdict"], "explained")
        self.assertEqual([[m["id"] for m in e] for e in result["explanations"]], [["sha3-256"]])

    def test_unknown_mistake_is_not_given_a_name(self):
        result = self.view_keys(lambda key: hashlib.md5(key).hexdigest() * 2)
        self.assertEqual(result["verdict"], "unexplained")
        self.assertNotIn("explanations", result)

    def test_checkpoint_narrows_the_search_to_the_first_wrong_step(self):
        values = [self.client.call("trace", routine="clsag", case=n)["values"] for n in (1, 2, 3)]
        good = [v["key_image"] for v in values]
        # D not divided by 8, found from the intermediate value although the signature is garbage.
        from nearmiss.curve import decode, mul
        bad = [encode(mul(8, decode(bytes.fromhex(v["D"])))).hex() for v in values]
        result = self.client.call("diagnose", routine="clsag", outputs=["00" * 160] * 3, seconds=1,
                                  checkpoints={"key_image": good, "D": bad})
        self.assertEqual((result["first_wrong"], result["right"]["key_image"]), ("D", [True] * 3))
        self.assertEqual([[m["id"] for m in e] for e in result["explanations"]],
                         [["not divided by 8"]])
        self.assertEqual(result["explains_the_final_output"], [False])

    def test_bad_input_is_an_error_the_agent_can_act_on(self):
        self.assertIn("one per case", self.client.call("diagnose", routine="view_key", outputs=[]))
        self.assertIn("must be one of", self.client.call("cases", routine="nonsense"))
        self.assertIn("not hexadecimal",
                      self.client.call("diagnose", routine="view_key", outputs=["zz"] * 3))


if __name__ == "__main__":
    unittest.main()

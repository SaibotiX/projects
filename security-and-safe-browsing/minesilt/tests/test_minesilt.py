"""Behaviour through the MCP interface. Run: python3 -m unittest discover -s tests

data/ comes from a staged incident: the real XMRig 6.27.0 mined on this machine for a local mock pool
that handed out true Monero jobs of 6 November 2022, while the pretended host clock ran one hour fast
and was then set back to 23 hours slow. cache_page and dataset_page are 4 KiB each of its memory.
"""

import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from random import Random

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
START = 2748416
HEADERS = json.loads((DATA / "headers_2748416.json").read_text())
BUSY = {"after": "2022-10-31", "before": "2022-11-10"}


class Node(BaseHTTPRequestHandler):
    """Knows one period of the real chain."""

    asked = []

    def do_POST(self):
        call = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.asked.append(call["params"])
        if call["method"] == "get_last_block_header":
            result = {"block_header": {"height": START + len(HEADERS) + 100}}
        else:
            first, last = call["params"]["start_height"], call["params"]["end_height"]
            result = {"headers": [self.header(h) for h in range(first, last + 1)]}
        body = json.dumps({"result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def header(self, height):
        block_id, time, difficulty, reward = HEADERS[height - START]
        previous = HEADERS[height - START - 1][0] if height > START else "00" * 32
        return {
            "hash": block_id, "prev_hash": previous, "timestamp": time,
            "difficulty": difficulty, "reward": reward,
        }

    def log_message(self, *_):
        pass


class Minesilt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.node = HTTPServer(("127.0.0.1", 0), Node)
        threading.Thread(target=cls.node.serve_forever, daemon=True).start()
        cls.folder = tempfile.TemporaryDirectory()
        cls.server = cls.start(f"http://127.0.0.1:{cls.node.server_port}", "cache")

    @classmethod
    def tearDownClass(cls):
        cls.stop(cls.server)
        cls.node.shutdown()
        cls.node.server_close()
        cls.folder.cleanup()

    @classmethod
    def start(cls, node, cache):
        env = os.environ | {"MINESILT_NODE": node, "MINESILT_CACHE": f"{cls.folder.name}/{cache}"}
        return subprocess.Popen(
            [sys.executable, str(HERE.parent / "serve.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env,
        )

    @staticmethod
    def stop(server):
        server.stdin.close()
        server.wait()
        server.stdout.close()

    def ask(self, name, server=None, fails=False, **arguments):
        server = server or self.server
        call = {"name": name, "arguments": {k: str(v) for k, v in arguments.items()}}
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": call}
        server.stdin.write(json.dumps(request) + "\n")
        server.stdin.flush()
        result = json.loads(server.stdout.readline())["result"]
        text = result["content"][0]["text"]
        self.assertEqual(result["isError"], fails, text)
        return text if fails else json.loads(text)

    def evidence(self, name, data):
        path = Path(self.folder.name) / name
        path.write_bytes(data)
        return path

    def noise(self, pages, seed=1):
        return Random(seed).randbytes(4096 * pages)

    def test_single_nameless_pages_name_their_three_days(self):
        pages = [(DATA / f"{n}_page.bin").read_bytes() for n in ("dataset", "cache")]
        image = self.noise(5) + pages[0] + self.noise(3, 2) + pages[1] + bytes(8192)
        found = self.ask("residue", path=self.evidence("swap", image), depth="full", **BUSY)["found"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["not_before"], "2022-11-04T14:04:37Z")
        self.assertEqual(found[0]["dataset"]["first_offset"], 5 * 4096)
        self.assertEqual(found[0]["cache"]["first_offset"], 9 * 4096)

    def test_cache_alone_is_not_called_mining(self):
        page = (DATA / "cache_page.bin").read_bytes()
        lime = struct.pack("<IIQQQ", 0x4C694D45, 1, 0x1000, 0x1FFF, 0) + page
        out = self.ask("residue", path=self.evidence("lime", lime), **BUSY)
        self.assertEqual(out["format"], "lime")
        self.assertIn("honest", out["found"][0]["meaning"])

    def test_random_pages_match_nothing(self):
        out = self.ask("residue", path=self.evidence("noise", self.noise(64)), **BUSY)
        self.assertEqual((out["state"], out["found"]), ("finished", []))
        self.assertEqual(out["random_looking_pages"], 64)

    def test_job_in_the_heap_is_dated_to_its_block(self):
        image = self.noise(4) + (DATA / "heap.bin").read_bytes()
        out = self.ask("carve", path=self.evidence("heap", image))
        self.assertEqual(out["jobs"]["list"][0]["for_block"], 2750009)
        self.assertEqual(out["jobs"]["list"][0]["not_before"], "2022-11-06T18:46:38Z")

    def test_clock_change_and_stolen_work_from_traffic(self):
        self.check_traffic(self.ask("wire", path=DATA / "clock_changed.pcap"))

    def check_traffic(self, out):
        fast, slow = out["host_clock"]["stretches"]
        for stretch, true in ((fast, 3600), (slow, -82800)):
            ahead = stretch["host_ahead_seconds"]
            self.assertLessEqual(ahead["at_least"], true)
            self.assertGreaterEqual(ahead["at_most"], true)
            self.assertLess(ahead["at_most"] - ahead["at_least"], 600)
        self.assertEqual(out["work"]["shares_proven"], 280)
        self.assertEqual(out["work"]["hashes_expected"], 280 * 256)

    def test_pcapng_reads_the_same(self):
        old = (DATA / "clock_changed.pcap").read_bytes()
        block = lambda kind, body: (
            struct.pack("<II", kind, len(body) + 12) + body + struct.pack("<I", len(body) + 12)
        )
        new = block(0x0A0D0D0A, struct.pack("<IHHq", 0x1A2B3C4D, 1, 0, -1))
        new += block(1, struct.pack("<HHI", 1, 0, 65535))
        at = 24
        while at < len(old):
            seconds, micros, size, _ = struct.unpack("<IIII", old[at : at + 16])
            time = seconds * 10**6 + micros
            data = old[at + 16 : at + 16 + size]
            head = struct.pack("<IIIII", 0, time >> 32, time & 0xFFFFFFFF, size, size)
            new += block(6, head + data + bytes(-size % 4))
            at += 16 + size
        self.check_traffic(self.ask("wire", path=self.evidence("pcapng", new)))

    def test_forged_shares_are_not_counted(self):
        data = (DATA / "clock_changed.pcap").read_bytes()
        at = data.index(b'"result":"', data.index(b'"submit"')) + 10
        forged = data[:at] + (b"0" if data[at : at + 1] != b"0" else b"1") + data[at + 1 :]
        work = self.ask("wire", path=self.evidence("forged", forged))["work"]
        self.assertEqual((work["shares_proven"], work["shares_false_or_repeated"]), (279, 1))

    def test_miner_log_gives_the_clock_but_no_proof(self):
        log = ""
        for height in (2750002, 2750004, 2750006):
            time = HEADERS[height - START - 1][1] + 5 + 7200
            log += f"{time} new job from pool:3333 diff 1000 algo rx/0 height {height} (9 tx)\n"
        out = self.ask("wire", path=self.evidence("log", log.encode()))
        [stretch] = out["host_clock"]["stretches"]
        self.assertFalse(stretch["all_proven"])
        self.assertLessEqual(stretch["host_ahead_seconds"]["at_least"], 7200)
        self.assertGreaterEqual(stretch["host_ahead_seconds"]["at_most"], 7200)

    def test_node_learns_only_whole_periods(self):
        self.ask("wire", path=DATA / "clock_changed.pcap")
        spans = [p for p in Node.asked if p]
        self.assertTrue(spans)
        for p in spans:
            self.assertEqual((p["start_height"] - START) % 512, 0)
            self.assertEqual(p["end_height"] - p["start_height"], 511)

    def test_without_a_node_it_says_what_is_missing(self):
        server = self.start("http://127.0.0.1:1", "none")
        try:
            out = self.ask("wire", server, path=DATA / "clock_changed.pcap")
        finally:
            self.stop(server)
        self.assertEqual(out["host_clock"]["stretches"], [])
        self.assertIn("could not be looked up", out["notes"][0])
        period = out["connections"]["list"][0]["claimed_periods"][0]
        self.assertEqual(period["not_before"], "2022-11-04T14:04:37Z")
        self.assertEqual(out["work"]["shares_proven"], 280)

    def test_bad_requests_are_refused_plainly(self):
        self.assertIn("absolute", self.ask("carve", fails=True, path="x"))
        self.assertIn("no such file", self.ask("wire", fails=True, path="/no/such"))


if __name__ == "__main__":
    unittest.main()

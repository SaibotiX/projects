"""The wallet's password login, against the real monero-wallet-rpc without a chain.

Run: python3 -m unittest tests/test_login.py   (needs ../../.tools/monero or MONERO_BIN)
"""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor")]

from viewslice.chain import NodeError, rpc  # noqa: E402

BIN = Path(os.environ.get("MONERO_BIN", ROOT.parents[1] / ".tools" / "monero"))
PORT = 28308
URL = f"http://127.0.0.1:{PORT}"


class LoginTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        process = subprocess.Popen(
            [
                BIN / "monero-wallet-rpc", "--offline", "--wallet-dir", folder.name,
                "--rpc-login", "agent:right", "--rpc-bind-ip", "127.0.0.1",
                "--rpc-bind-port", str(PORT), "--log-file", folder.name + "/log",
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        cls.addClassCleanup(process.wait)
        cls.addClassCleanup(process.terminate)
        for _ in range(60):
            try:
                rpc(URL, "get_version", {})
            except NodeError as error:
                if "401" in str(error):
                    return
            time.sleep(0.5)
        raise RuntimeError("monero-wallet-rpc did not start")

    def test_the_right_password_is_accepted(self):
        self.assertIn("version", rpc(URL, "get_version", {}, ("agent", "right")))

    def test_a_wrong_password_is_reported(self):
        with self.assertRaisesRegex(NodeError, "401"):
            rpc(URL, "get_version", {}, ("agent", "wrong"))


if __name__ == "__main__":
    unittest.main()

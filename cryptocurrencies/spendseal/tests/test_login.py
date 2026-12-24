"""The wallet's password login, against the real monero-wallet-rpc without a chain."""

import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from spendseal.monero import MoneroError, Wallet

TOOLS = Path(__file__).resolve().parents[3] / ".tools" / "monero"
PROGRAM = Path(os.environ.get("SPENDSEAL_MONERO", TOOLS)) / "monero-wallet-rpc"
PORT = 28208
URL = f"http://127.0.0.1:{PORT}"


class Login(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        process = subprocess.Popen(
            [
                PROGRAM, "--offline", "--wallet-dir", folder.name, "--rpc-login", "agent:right",
                "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", str(PORT),
                "--log-file", folder.name + "/log",
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        cls.addClassCleanup(process.wait)
        cls.addClassCleanup(process.terminate)
        for _ in range(60):
            try:
                Wallet(URL).call("get_version")
            except MoneroError as error:
                if "401" in str(error):
                    return
            time.sleep(0.5)
        raise RuntimeError("monero-wallet-rpc did not start")

    def test_the_right_password_is_accepted(self):
        self.assertIn("version", Wallet(URL, "agent:right").call("get_version"))

    def test_a_wrong_password_is_reported(self):
        with self.assertRaisesRegex(MoneroError, "401"):
            Wallet(URL, "agent:wrong").call("get_version")


if __name__ == "__main__":
    unittest.main()

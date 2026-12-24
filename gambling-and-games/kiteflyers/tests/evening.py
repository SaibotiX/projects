"""Starts the whole program on an empty folder, lets four dishonest computer players spend evenings, and opens the
purse of one of them with Monero's own wallet program. Ports 29130 to 29143.

    python3 tests/evening.py [evenings]
"""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
TOOLS = HERE.parents[1] / ".tools"


def ask(method: str, **params) -> dict:
    body = json.dumps({"jsonrpc": "2.0", "id": 0, "method": method, "params": params}).encode()
    for _ in range(60):
        try:
            with urllib.request.urlopen("http://127.0.0.1:29143/json_rpc", body, timeout=120) as answer:
                said = json.load(answer)
            assert "error" not in said, said
            return said["result"]
        except OSError:
            time.sleep(0.5)
    raise SystemExit("the wallet program does not answer")


with tempfile.TemporaryDirectory(prefix="kiteflyers-") as folder:
    house = subprocess.Popen([sys.executable, HERE / "start.py", "--port", "29130", "--data", folder + "/data"],
                             stdout=subprocess.PIPE, text=True)
    wallet = None
    try:
        for line in house.stdout:
            print(line, end="")
            if line.startswith("Open"):
                break
        else:
            raise SystemExit("the program did not start")
        played = subprocess.run([TOOLS / "node" / "node", HERE / "tests" / "evening.mjs", "http://127.0.0.1:29130",
                                 sys.argv[1] if len(sys.argv) > 1 else "1", "2"], stdout=subprocess.PIPE, text=True, check=True)
        found = json.loads(played.stdout.splitlines()[-1])
        print("Played:", found["total"])
        assert found["total"]["bounced"] + found["total"]["caught"] > 0, "four kiteflyers, and no kite flew"
        os.mkdir(folder + "/wallet")
        wallet = subprocess.Popen([TOOLS / "monero" / "monero-wallet-rpc", "--wallet-dir", folder + "/wallet", "--daemon-address",
                                   "127.0.0.1:29140", "--trusted-daemon", "--rpc-bind-port", "29143", "--disable-rpc-login",
                                   "--allow-mismatched-daemon-version", "--log-file", folder + "/wallet.log"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ask("generate_from_keys", restore_height=0, filename="purse", password="", address=found["address"],
            viewkey=found["viewkey"], spendkey=found["spendkey"])
        ask("refresh")
        # A wallet opened from keys learns from the chain which of its coins were spent, because it can make their marks.
        balance = ask("get_balance", account_index=0)["balance"]
        assert balance == int(found["purse"]), (balance, found["purse"])
        print("Monero's own wallet finds exactly the coins that the game reported:", balance)
    finally:
        for program in (wallet, house):
            if program:
                program.send_signal(signal.SIGTERM)
                program.wait(60)

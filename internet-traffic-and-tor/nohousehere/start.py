#!/usr/bin/env python3
"""Practice: a made-up house with a neighbour and a grandmother, on a Tor network inside this computer.

    python3 start.py            then open http://127.0.0.1:29850 (your hall) and http://127.0.0.1:29851 (the street)
    python3 start.py --fresh    forget everything and begin again
    python3 start.py --no-money without Monero: the porter works, but cannot be paid

Nothing reaches the live network. Ctrl+C stops everything.
"""

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from nohouse.chain import Chain  # noqa: E402
from nohouse.money import MoneyError  # noqa: E402
from nohouse.street import Street  # noqa: E402
from nohouse.tor import TorError, private_network  # noqa: E402
from nohouse.vault import Mistake, private_folder, write_private  # noqa: E402

HALL, STREET, NET = 29850, 29851, 29870
TOOLS = HERE.parent.parent / ".tools"
TOR_DIR = Path(os.environ.get("TOR_DIR") or TOOLS / "tor").resolve()
MONERO_DIR = Path(os.environ.get("MONERO_DIR") or TOOLS / "monero").resolve()


class Program:
    """One of our programs, started as its user would start it."""

    def __init__(self, *words):
        self._words = [sys.executable, "-u", *map(str, words)]
        self.process = None

    def start(self, until, seconds=240):
        """Returns the line that matches."""
        self.process = subprocess.Popen(self._words, cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        found, came = [], threading.Event()

        def listen():
            for line in self.process.stdout:
                if re.search(until, line) and not found:
                    found.append(line.strip())
                    came.set()
                else:
                    print("  " + line.rstrip(), flush=True)
            came.set()
        threading.Thread(target=listen, daemon=True).start()
        came.wait(seconds)
        if not found:
            self.stop()
            raise TorError("A part of the practice did not start; its last words stand above.")
        return found[0]

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(40)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()


def keep_the_chain(money, street):
    while True:
        try:
            if money.waiting():
                time.sleep(4)  # long enough to see a payment on its way
                money.mine()
        except MoneyError as error:
            print(f"The practice money is stuck: {error}", flush=True)
        time.sleep(1)


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--fresh", action="store_true")
    options.add_argument("--no-money", action="store_true")
    options.add_argument("--folder", type=Path, default=Path("/dev/shm") / f"nohousehere-{os.getuid()}", help="private folder for everything secret")
    options.add_argument("--chain", type=Path, default=HERE / "data/chain", help="folder for the practice coins")
    chosen = options.parse_args()
    os.umask(0o077)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    parts, money, street = [], None, None
    try:
        if chosen.fresh:
            for old in (chosen.folder, chosen.chain):
                shutil.rmtree(old, ignore_errors=True)
        base = private_folder(chosen.folder)
        for old in ("net", "people", "house/tor", "house/eyes-tor", "porter/tor"):  # they remember a Tor network that is gone
            shutil.rmtree(base / old, ignore_errors=True)
        print("Building a Tor network inside this computer. This takes about a minute.", flush=True)
        net = Program(TOR_DIR / "private_net.py", "--dir", base / "net", "--port", NET)
        parts.append(net)
        net.start('"socks"')
        login = base / "till"
        if not chosen.no_money:
            money = Chain(MONERO_DIR, chosen.chain)
            money.start()
            write_private(login, money.shop_login.encode())
        porter = Program("-m", "nohouse.porter", "--folder", base / "porter", "--network", base / "net",
                         *(() if chosen.no_money else ("--wallet", 29862, "--wallet-login", login)))
        parts.append(porter)
        address = re.search(r"http://\S+", porter.start("The porter is at"))[0]
        home = private_folder(base / "house")
        write_private(home / "practice.json", json.dumps({"porter": address}).encode())
        house = Program("-m", "nohouse", "open", "--home", home, "--network", base / "net", "--practice", f"http://127.0.0.1:{STREET}/", "--port", HALL)
        parts.append(house)
        house.start("The doors stand")
        street = Street(base / "people", private_network(base / "net"), home, f"http://127.0.0.1:{HALL}/")
        street.chain = money

        def sleep():
            house.stop()
            street.asleep = True

        def wake():
            if street.asleep:
                house.start("The doors stand")
                street.asleep = False
        street.sleep, street.wake = sleep, wake
        street.open(STREET)
        print(f"\nReady.\n  Your hall:   http://127.0.0.1:{HALL}/\n  The street:  http://127.0.0.1:{STREET}/   (be the others)\nCtrl+C stops everything.", flush=True)
        if money:
            threading.Thread(target=keep_the_chain, args=(money, street), daemon=True).start()
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\nClosing.", flush=True)
    except (Mistake, TorError, MoneyError, OSError) as error:
        sys.exit(f"{error}")
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        if street:
            street.close()
        for part in reversed(parts):
            part.stop()
        if money:
            money.stop()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Starts The Line-Up: the website, and a private Monero chain with worthless coins."""

import argparse
import json
import shutil
import signal
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]

from lineup import chain, robots, site, till  # noqa: E402
from lineup.court import Court  # noqa: E402
from lineup.store import Store  # noqa: E402

PORT = 29550


def keep_the_till(shop, money):
    """Opens the till once the chain runs, then looks after it. A trouble is shown and tried again."""
    try:
        money.start()
    except (till.MoneyError, OSError) as error:
        shop.trouble = "The till did not open. Looking, friends and earning eyes work without it."
        print(f"The practice money did not start: {error}", flush=True)
        return
    shop.chain = money
    print("The till is open too (worthless practice coins).", flush=True)
    while True:
        try:
            shop.turn()
            if money.waiting():
                time.sleep(3)  # long enough to see a payment on its way
                money.mine()
            elif shop.owes():
                money.mine()  # practice only: hurries the ten blocks that coins must rest
        except till.MoneyError as error:
            print(f"The till is stuck: {error}", flush=True)
        time.sleep(2)


def keep_court(court):
    count = 0
    while True:
        if count % 1800 == 0:
            court.sweep()
        if court.practice:
            robots.sit(court)
        count += 1
        time.sleep(2)


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--data", default=HERE / "data", type=Path, help="folder for everything that is kept")
    options.add_argument("--no-money", action="store_true", help="starts nothing of Monero")
    options.add_argument("--no-practice", action="store_true", help="without computer jurors, example cases and practice coins")
    options.add_argument("--fresh", action="store_true", help="forget everything and begin again")
    options.add_argument("--monero", default=HERE.parent.parent / ".tools" / "monero", type=Path,
                         help="folder with monerod and monero-wallet-rpc")
    chosen = options.parse_args()
    if chosen.fresh and (chosen.data / "lineup.sqlite").exists():
        shutil.rmtree(chosen.data)
    if not chosen.no_money and not (chosen.monero / "monerod").exists():
        sys.exit(f"There is no monerod in {chosen.monero}. Name its folder with --monero, or start with --no-money.")
    sheets = json.loads((HERE / "lineup" / "sheets.json").read_text("utf-8"))
    court = Court(Store(chosen.data), sheets["checks"], sheets["examples"], practice=not chosen.no_practice)
    shop = till.Till(court)
    if chosen.no_money:
        shop.trouble = "The till is closed. You can earn eyes by looking at the cases of others."
    try:
        server = site.serve(site.Site(court, shop), PORT)
    except OSError as error:
        sys.exit(f"Port {PORT} must be free: {error}. Is The Line-Up running already?")
    money = chain.Chain(chosen.monero, chosen.data / "chain")
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=keep_court, args=(court,), daemon=True).start()
    try:
        print(f"The Line-Up is open:  http://127.0.0.1:{PORT}/    (Ctrl+C stops it)", flush=True)
        if not chosen.no_money:
            threading.Thread(target=keep_the_till, args=(shop, money), daemon=True).start()
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\nClosing.", flush=True)
    finally:
        if not chosen.no_money:
            money.stop()


if __name__ == "__main__":
    main()

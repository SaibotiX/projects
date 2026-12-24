#!/usr/bin/env python3
"""Starts Between the Lines: the website, and a private Monero chain with worthless coins."""

import argparse
import shutil
import signal
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]

from betweenlines import chain, post, site, store, till  # noqa: E402

PORT = 29300


def keep_the_till(shop, money, keeper):
    """Opens the till once the chain runs, then looks after it. A trouble is shown and tried again."""
    try:
        money.start()
    except (till.MoneyError, OSError) as error:
        shop.money = f"The practice money did not start: {error}"
        print(shop.money, flush=True)
        return
    shop.chain, shop.till, shop.money = money, till.Till(keeper, money.shop), "open"
    print("The till is open too (worthless practice coins).", flush=True)
    while True:
        try:
            shop.till.turn()
            if money.waiting():
                time.sleep(4)  # long enough to see a payment on its way
                money.mine()
            shop.money = "open"
        except till.MoneyError as error:
            shop.money = f"The till is stuck: {error}"
        time.sleep(2)


def sweep(office):
    while True:
        office.sweep()
        time.sleep(3600)


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--data", default=HERE / "data", type=Path, help="folder for everything that is kept")
    options.add_argument("--no-money", action="store_true", help="only the chat; starts nothing of Monero")
    options.add_argument("--fresh", action="store_true", help="forget everything and begin again")
    options.add_argument("--monero", default=HERE.parent.parent / ".tools" / "monero", type=Path,
                         help="folder with monerod and monero-wallet-rpc")
    chosen = options.parse_args()
    if chosen.fresh and (chosen.data / "betweenlines.sqlite").exists():
        shutil.rmtree(chosen.data)
    if not chosen.no_money and not (chosen.monero / "monerod").exists():
        sys.exit(f"There is no monerod in {chosen.monero}. Name its folder with --monero, or start with --no-money.")
    keeper = store.Store(chosen.data)
    office = post.Post(keeper)
    shop = site.Site(office)
    try:
        server = site.serve(shop, PORT)
    except OSError as error:
        sys.exit(f"Port {PORT} must be free: {error}. Is Between the Lines running already?")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=sweep, args=(office,), daemon=True).start()
    print(f"Between the Lines is open:  http://127.0.0.1:{PORT}/    (Ctrl+C stops it)", flush=True)
    money = chain.Chain(chosen.monero, chosen.data / "chain")
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    if not chosen.no_money:
        shop.money = "opening"
        threading.Thread(target=keep_the_till, args=(shop, money, keeper), daemon=True).start()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\nClosing.", flush=True)
        money.stop()


if __name__ == "__main__":
    main()

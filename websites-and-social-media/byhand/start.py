#!/usr/bin/env python3
"""Starts By Hand: the desk, the visitors' door, and a private Monero chain with worthless coins."""

import argparse
import shutil
import signal
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]

from byhand import app, chain, desk, door, store, till  # noqa: E402

BASE, DESK, VISITORS = "byhand.localhost", 29200, 29201


def keep_the_till(shop, money):
    """Opens the till once the chain runs, then looks after it. A trouble is shown and tried again."""
    try:
        money.start()
    except (till.MoneyError, OSError) as error:
        shop.money = f"The practice money did not start: {error}"
        print(shop.money, flush=True)
        return
    shop.chain, shop.till, shop.money = money, till.Till(shop.store, shop.desks, money.shop), "open"
    print("The till is open too (worthless practice coins).", flush=True)
    while True:
        try:
            shop.till.turn()
            if shop.till.owes() or money.waiting():
                money.mine()
            shop.money = "open"
        except till.MoneyError as error:
            shop.money = f"The till is stuck: {error}"
        time.sleep(2)


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--data", default=HERE / "data", type=Path, help="folder for everything that is kept")
    options.add_argument("--no-money", action="store_true", help="only the free practice desk; starts nothing of Monero")
    options.add_argument("--fresh", action="store_true", help="forget everything and begin again")
    options.add_argument("--monero", default=HERE.parent.parent / ".tools" / "monero", type=Path,
                         help="folder with monerod and monero-wallet-rpc")
    chosen = options.parse_args()
    if chosen.fresh and (chosen.data / "byhand.sqlite").exists():
        shutil.rmtree(chosen.data)
    if not chosen.no_money and not (chosen.monero / "monerod").exists():
        sys.exit(f"There is no monerod in {chosen.monero}. Name its folder with --monero, or start with --no-money.")
    keeper = store.Store(chosen.data)
    desks = desk.Desks(keeper)
    desks.sweep()
    entrance = door.Door(desks, BASE, lambda house: shop.is_open(house))
    shop = app.Shop(keeper, desks, entrance, BASE, (DESK, VISITORS))
    try:
        entrance.listen(VISITORS)
        app.serve(shop)
    except OSError as error:
        sys.exit(f"Ports {DESK} and {VISITORS} must be free: {error}. Is By Hand running already?")
    print(f"By Hand is open:  {shop.origin}/    (Ctrl+C stops it)", flush=True)
    money = chain.Chain(chosen.monero, chosen.data / "chain")
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    if not chosen.no_money:
        shop.money = "opening"
        threading.Thread(target=keep_the_till, args=(shop, money), daemon=True).start()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\nClosing.", flush=True)
        money.stop()


if __name__ == "__main__":
    main()

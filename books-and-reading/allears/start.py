#!/usr/bin/env python3
"""Starts All Ears, with a private Monero chain whose coins are worth nothing."""

import argparse
import shutil
import signal
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]

from allears import app, chain, table, till  # noqa: E402

PORT = 29400


def keep_the_till(site, tables, money):
    """Opens the till once the chain runs, then looks after it. A trouble is shown and tried again."""
    try:
        money.start()
    except (till.MoneyError, OSError) as error:
        site.money = f"The practice money did not start: {error}"
        print(site.money, flush=True)
        return
    desk = till.Till(tables, money.shop)
    site.practice, site.money = money.pay, "open"
    print("The till is open too (worthless practice coins).", flush=True)
    while True:
        try:
            desk.turn()
            if money.waiting():
                time.sleep(4)  # long enough to see "on its way" on the page
                money.mine()
            site.money = "open"
        except till.MoneyError as error:
            site.money = f"The till is stuck: {error}"
        time.sleep(1.5)


def keep_time(tables):
    while True:
        tables.tick()
        time.sleep(0.4)


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--data", default=HERE / "data", type=Path, help="folder for everything that is kept")
    options.add_argument("--no-money", action="store_true", help="every table is free for a day; starts nothing of Monero")
    options.add_argument("--fresh", action="store_true", help="forget everything and begin again")
    options.add_argument("--listen", default="127.0.0.1", metavar="ADDRESS",
                         help="address to listen on; give this computer's address at home to let phones in the house join")
    options.add_argument("--monero", default=HERE.parent.parent / ".tools" / "monero", type=Path,
                         help="folder with monerod and monero-wallet-rpc")
    chosen = options.parse_args()
    if chosen.fresh and (chosen.data / "allears.sqlite").exists():
        shutil.rmtree(chosen.data)
    if not chosen.no_money and not (chosen.monero / "monerod").exists():
        sys.exit(f"There is no monerod in {chosen.monero}. Name its folder with --monero, or start with --no-money.")
    tables = table.Tables(chosen.data, table.Library(HERE / "library"))
    try:
        site = app.Site(tables, PORT, chosen.listen)
    except OSError as error:
        sys.exit(f"Port {PORT} must be free: {error}. Is All Ears running already?")
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    threading.Thread(target=site.server.serve_forever, daemon=True).start()
    threading.Thread(target=keep_time, args=(tables,), daemon=True).start()
    print(f"All Ears is open:  http://{chosen.listen}:{PORT}/    (Ctrl+C stops it)", flush=True)
    money = chain.Chain(chosen.monero, chosen.data / "chain")
    if not chosen.no_money:
        site.money = "opening"
        threading.Thread(target=keep_the_till, args=(site, tables, money), daemon=True).start()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\nClosing.", flush=True)
        money.stop()


if __name__ == "__main__":
    main()

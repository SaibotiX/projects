#!/usr/bin/env python3
"""Starts Unopened, with a private Monero chain whose coins are worth nothing."""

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

from unopened import app, case, check, library, listener, monero, phone, tickets, wire  # noqa: E402

SITE, LIBRARY, WIRE, PRACTICE = 29650, 29651, 29652, 29653


def background(work, *arguments):
    threading.Thread(target=work, args=arguments, daemon=True).start()


def keep_the_till(site, money):
    """Opens the till once the chain runs, then packs waiting payments into blocks."""
    try:
        money.start()
    except (monero.MoneyError, OSError) as error:
        site.money = "stuck"
        print(f"The practice money did not start: {error}", flush=True)
        return
    site.tickets.wallet, site.chain, site.money = money.shop, money, "open"
    print("The till is open too (worthless practice coins).", flush=True)
    while True:
        try:
            if money.waiting():
                time.sleep(4)  # long enough to see "on its way" on the page
                money.mine(10)
        except monero.MoneyError as error:
            print(f"The practice chain is stuck: {error}", flush=True)
        time.sleep(1.5)


def weigh_library(ear, shelf):
    """The listener's own round through the library, before the first visitor needs it."""
    for step in (0, case.STEP, 1024):
        ear.pages(shelf.topics, step)


def tidy(site):
    while True:
        site.hang_up_idle()
        site.checks.tidy()
        time.sleep(60)


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--data", default=HERE / "data", type=Path, help="folder for everything that is kept")
    options.add_argument("--no-money", action="store_true", help="starts nothing of Monero; ten pages of a site can still be weighed")
    options.add_argument("--fresh", action="store_true", help="forget tickets, checks and practice coins first")
    options.add_argument("--monero", default=HERE.parent.parent / ".tools" / "monero", type=Path,
                         help="folder with monerod and monero-wallet-rpc")
    chosen = options.parse_args()
    if chosen.fresh and (chosen.data / "library.key").exists():
        shutil.rmtree(chosen.data)
    if not chosen.no_money and not (chosen.monero / "monerod").exists():
        sys.exit(f"There is no monerod in {chosen.monero}. Name its folder with --monero, or start with --no-money.")
    if not shutil.which("openssl"):
        sys.exit("The program openssl is needed to make a certificate for the library. Install it and start again.")

    keys = library.keys(chosen.data)
    talks = json.loads((HERE / "library" / "machine.json").read_text("utf-8"))
    shelf = library.Shelf(HERE / "library" / "topics.json", talks["talks"])
    try:
        shop, line = library.Server(LIBRARY, shelf, keys), wire.Wire(WIRE, LIBRARY)
        practice = check.practice_site(PRACTICE, HERE / "library" / "advice.json")
        background(shop.serve_forever)
        background(practice.serve_forever)
        background(line.run)
        trust = phone.sealed(keys[0])

        def new_phone():
            return phone.Phone(line, WIRE, trust)
        ear = listener.Listener(new_phone())
        desk = tickets.Tickets(chosen.data / "tickets.json")
        site = app.Site(SITE, "127.0.0.1", shelf, talks, ear, new_phone, case.Cases(shelf, ear, new_phone()), desk,
                        check.Checks(chosen.data / "checks", desk, f"http://127.0.0.1:{PRACTICE}"))
    except OSError as error:
        sys.exit(f"Ports {SITE} to {PRACTICE} must be free: {error}. Is Unopened running already?")
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    background(site.server.serve_forever)
    background(tidy, site)
    background(weigh_library, ear, shelf)
    print(f"Unopened is open:  http://127.0.0.1:{SITE}/    (Ctrl+C stops it)", flush=True)
    money = monero.Chain(chosen.monero, chosen.data / "chain")
    if not chosen.no_money:
        site.money = "opening"
        background(keep_the_till, site, money)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\nClosing.", flush=True)
        money.stop()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Starts Someone Ahead: the website, and a private Monero chain with worthless coins."""

import argparse
import os
import shutil
import signal
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]

from someoneahead import chain, onion, practice, roads, till, web  # noqa: E402
from someoneahead.place import Place  # noqa: E402
from someoneahead.store import Store  # noqa: E402

PORT, TOR_PORT = 29450, 29460
TOOLS = HERE.parent.parent / ".tools"


def keep_the_till(shop, money):
    """Opens the till once the chain runs, then looks after it. A trouble is shown and tried again."""
    try:
        money.start()
    except (till.MoneyError, OSError) as error:
        shop.trouble = "The till did not open. Please come back later."
        print(f"The practice money did not start: {error}", flush=True)
        return
    shop.chain = money
    print("The till is open too (worthless practice coins).", flush=True)
    while True:
        try:
            shop.turn()
            if money.waiting():
                time.sleep(4)  # long enough to see a payment on its way
                money.mine()
        except till.MoneyError as error:
            print(f"The till is stuck: {error}", flush=True)
        time.sleep(2)


def sweep(place, onions):
    while True:
        for road in place.sweep():
            if onions:
                onions.drop(road)
        time.sleep(3600)


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--data", default=HERE / "data", type=Path, help="folder for everything that is kept")
    options.add_argument("--empty", action="store_true", help="without the made-up notes")
    options.add_argument("--no-money", action="store_true", help="starts nothing of Monero")
    options.add_argument("--fresh", action="store_true", help="forget everything and begin again")
    options.add_argument("--tor", choices=["private", "live"], help="private: an onion address on a Tor network inside this "
                         "computer. live: on the real one, without practice or till. That is publishing.")
    options.add_argument("--tor-folder", default=Path("/dev/shm") / f"someoneahead-{os.getuid()}", type=Path,
                         help="keys of the onion addresses; must be a private folder, and one that lasts for a real address")
    options.add_argument("--tools", default=TOOLS, type=Path, help="folder with monero/ and tor/")
    chosen = options.parse_args()
    live = chosen.tor == "live"
    if chosen.fresh:
        if (chosen.data / "someoneahead.sqlite").exists():
            shutil.rmtree(chosen.data)
        for key in (chosen.tor_folder / "keys").glob("*.key"):
            key.unlink()
    with_money = not chosen.no_money and not live
    if with_money and not (chosen.tools / "monero" / "monerod").exists():
        sys.exit(f"There is no monero/monerod in {chosen.tools}. Name its folder with --tools, or start with --no-money.")

    place = Place(Store(chosen.data), practice=not live)
    if not live and not chosen.empty and not place.store.setting("examples"):
        practice.fill(place)
    if live and not place.store.setting("keeper"):
        print(f"The keeper's words, shown only now: {place.new_keeper()}", flush=True)
    shop = till.Till(place)
    if not with_money:
        shop.trouble = "The till is closed. Reading and writing go on until the time of the road is over."
    onions = onion.Onions(chosen.tools / "tor", chosen.tor_folder, PORT) if chosen.tor else None
    try:
        server = web.serve(web.Site(place, roads.Diaries(), shop, onions), PORT)
    except OSError as error:
        sys.exit(f"Port {PORT} must be free: {error}. Is Someone Ahead running already?")
    money = chain.Chain(chosen.tools / "monero", chosen.data / "chain")
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        print(f"Someone Ahead is open:  http://127.0.0.1:{PORT}/    (Ctrl+C stops it)", flush=True)
        if with_money:
            threading.Thread(target=keep_the_till, args=(shop, money), daemon=True).start()
        if onions:
            print("Starting Tor; an address answers after about a minute.", flush=True)
            onions.start(None if live else TOR_PORT)
            print(f"Onion address:  http://{onions.main}/", flush=True)
            if onions.socks:
                print(f"It exists only on this computer, through the SOCKS port {onions.socks}.", flush=True)
        threading.Thread(target=sweep, args=(place, onions), daemon=True).start()
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\nClosing.", flush=True)
    except onion.TorError as error:
        sys.exit(f"{error}")
    finally:
        if onions:
            onions.stop()
        if with_money:
            money.stop()


if __name__ == "__main__":
    main()

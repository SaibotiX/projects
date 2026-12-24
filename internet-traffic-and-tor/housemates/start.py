#!/usr/bin/env python3
"""Starts Housemates: the practice flat, or, with --home, the door of a real home (read the page Help first)."""

import argparse
import asyncio
import ipaddress
import os
import shutil
import signal
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "vendor")]

from housemates import book, clock, door, house, talk, web  # noqa: E402
from practice import flat as practice, internet  # noqa: E402
from seller import monero, shop, till  # noqa: E402

PAGE, SHOP = 29700, 29703


def background(work, *arguments):
    threading.Thread(target=work, args=arguments, daemon=True).start()


def run_the_door(gate, where, ports, world=None):
    """The door has a thread of its own. Returns once it is open, or raises what went wrong."""
    ready, wrong = threading.Event(), []

    async def work():
        try:
            if world:
                await world.open()
            await gate.open(where, *ports)
        except OSError as error:
            wrong.append(error)
            return
        finally:
            ready.set()
        await asyncio.Event().wait()
    background(asyncio.run, work())
    ready.wait()
    if wrong:
        raise wrong[0]


def keep_the_till(page, desk, money):
    """Opens the till once the chain runs, then packs waiting payments into blocks."""
    try:
        money.start()
    except (monero.MoneyError, OSError) as error:
        page.money = "stuck"
        print(f"The practice money did not start: {error}", flush=True)
        return
    desk.wallet, page.pay, page.money = money.shop, money.pay, "open"
    print("The till of the address book is open too (worthless practice coins).", flush=True)
    while True:
        try:
            if money.waiting():
                time.sleep(4)  # long enough to see "on its way" on the page
                money.mine(10)
        except monero.MoneyError as error:
            print(f"The practice chain is stuck: {error}", flush=True)
        time.sleep(1.5)


def renew(page):
    """While a ticket lasts, the whole book is fetched again once a week, whatever is in the home."""
    while True:
        time.sleep(3600)
        bought = page.talk.book._bought
        if bought.exists() and time.time() - bought.stat().st_mtime > 7 * 86400:
            try:
                page.act("/api/book/fetch", {})
            except book.NoBook as reason:
                print(f"The address book was not renewed: {reason}", flush=True)


def practice_flat(chosen):
    folder = chosen.data / "practice"
    if chosen.fresh and (folder / "house.json").exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True, exist_ok=True)
    time_there = clock.PracticeClock(0)
    home = house.House(folder, time_there, book.Book(folder))
    time_there.set(home.facts.get("now", practice.sunday()))
    voice, world = talk.Talk(home), internet.Internet()
    gate = door.Door(home, internet.WAY, reach=lambda address: address.startswith("127.77.0."))
    desk = till.Till(folder / "tickets.json")
    page = web.Page(("127.0.0.1", PAGE), home, voice, book.Seller(f"http://127.0.0.1:{SHOP}"))
    page.flat = flat = practice.Flat(home, voice, world)
    background(shop.shop(("127.0.0.1", SHOP), desk).serve_forever)
    run_the_door(gate, practice.DOOR, (practice.QUESTIONS, practice.LETTERS), world)
    print("A week passes in the practice flat ...", flush=True) if "began" not in home.facts else None
    flat.start()
    background(flat.run)
    money = monero.Chain(chosen.monero, folder / "chain")
    if chosen.no_money:
        page.money = "off"
    else:
        page.money = "opening"
        background(keep_the_till, page, desk, money)
    print(f"Housemates is open:  http://127.0.0.1:{PAGE}/    (Ctrl+C stops it)", flush=True)
    return page, lambda: (flat.stop(), money.stop())


def step_down(folder):
    """Port 53 needs the administrator for a moment; everything after that is done as the person who typed sudo."""
    if os.geteuid() or "SUDO_UID" not in os.environ:
        return
    user, group = int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
    for path in (folder.parent, folder, *folder.iterdir()):
        os.chown(path, user, group)
    os.setgroups([])
    os.setgid(group)
    os.setuid(user)


def real_home(chosen):
    if not chosen.listen or not chosen.upstream:
        sys.exit("A real home needs --listen (the address of this computer at home) and --upstream (who knows the way now, usually the address of the router).\n"
                 "The page Help builds the whole line for you; open it in the practice flat: python3 start.py")
    for address in (chosen.listen, chosen.upstream):
        try:
            ipaddress.ip_address(address)
        except ValueError:
            sys.exit(f"{address} is not an address such as 192.168.1.2.")
    if chosen.listen == chosen.upstream and chosen.dns_port == chosen.upstream_port:
        sys.exit("The door cannot ask itself for the way. --upstream is the address of the router, --listen that of this computer.")
    folder = chosen.data / "home"
    folder.mkdir(parents=True, exist_ok=True)
    home = house.House(folder, clock.HomeClock(), book.Book(folder))
    voice, known = talk.Talk(home), {}

    def name_of(address):
        if address not in known or time.time() - known[address][1] > 300:
            known[address] = (door.neighbours().get(address, address), time.time())
        return known[address][0]

    def reach(address):  # nobody may use the door to get at this computer or at other things at home
        ip = ipaddress.ip_address(address)
        return ip.is_global and not ip.is_multicast
    gate = door.Door(home, (chosen.upstream, chosen.upstream_port), name_of, reach)
    page = web.Page((chosen.listen, chosen.page_port), home, voice, book.Seller(chosen.seller),
                    home={"listen": chosen.listen, "letters": chosen.letters_port})
    page.hosts |= {f"{n}:{chosen.page_port}" for n in web.own_names(chosen.listen)}
    try:
        run_the_door(gate, chosen.listen, (chosen.dns_port, chosen.letters_port))
    except PermissionError:
        sys.exit(f"This computer lets only its administrator listen on port {chosen.dns_port}. Start the line with sudo in front, as the page Help says.")

    step_down(folder)

    def listen():
        while True:
            time.sleep(1)
            voice.tick()
    background(listen)
    print(f"The door is open.   Page of the flat: http://{chosen.listen}:{chosen.page_port}/\nHouse code, asked once on every phone or computer: {home.facts['code']}", flush=True)
    return page, lambda: None


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--data", default=HERE / "data", type=Path, help="folder for everything that is kept")
    options.add_argument("--fresh", action="store_true", help="begin the practice flat again, with its coins and tickets")
    options.add_argument("--no-money", action="store_true", help="practice flat without the private Monero chain")
    options.add_argument("--monero", default=HERE.parent.parent / ".tools" / "monero", type=Path, help="folder with monerod and monero-wallet-rpc")
    real = options.add_argument_group("a real home (off unless you ask for it)")
    real.add_argument("--home", action="store_true", help="be the door of a real home; read the page Help first")
    real.add_argument("--listen", metavar="ADDRESS", help="address of this computer in the home network")
    real.add_argument("--upstream", metavar="ADDRESS", help="who knows the way now: usually the router")
    real.add_argument("--upstream-port", type=int, default=53, help=argparse.SUPPRESS)
    real.add_argument("--dns-port", type=int, default=53)
    real.add_argument("--page-port", type=int, default=PAGE)
    real.add_argument("--letters-port", type=int, help="also take letters (SOCKS5) from things that can be told to use a proxy")
    real.add_argument("--seller", default=f"http://127.0.0.1:{SHOP}", help="address of a seller of the address book")
    chosen = options.parse_args()
    os.umask(0o077)
    if not chosen.home and not chosen.no_money and not (chosen.monero / "monerod").exists():
        sys.exit(f"There is no monerod in {chosen.monero}. Name its folder with --monero, or start with --no-money.")
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        page, stop = (real_home if chosen.home else practice_flat)(chosen)
    except OSError as error:
        sys.exit(f"A door or port that is needed is taken: {error}. Is Housemates running already?")
    web.serve(page)
    background(house.keep_saving, page.house)
    background(renew, page)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print("\nClosing.", flush=True)
        stop()
        page.house.save()


if __name__ == "__main__":
    main()

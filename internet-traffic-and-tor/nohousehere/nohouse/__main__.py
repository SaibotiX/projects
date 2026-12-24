"""The house on the computer at home:  python3 -m nohouse open --home FOLDER --live"""

import argparse
import getpass
import os
import signal
import sys
import threading
import time
from pathlib import Path

from . import backup, card, practice
from .eyes import Eyes
from .hall import Hall, hall_door
from .house import HALL, OWNER, PLAN, House
from .letterbox import Letterbox
from .rooms import MadeUpHeating, RealHeating, Rooms
from .tor import TorError, Visitor, private_network
from .vault import Mistake, private_folder, write_private
from .web import serve

PORT = 29850


def open_house(chosen):
    if bool(chosen.network) == chosen.live:
        raise Mistake("This would put your doors on the real Tor network, where people with a key can reach them. If that is what you want, add --live. "
                      "To try everything without the internet, run: python3 start.py")
    network = private_network(chosen.network) if chosen.network else ""
    house = House(chosen.home, network)
    heating = MadeUpHeating() if chosen.practice else RealHeating(chosen.heating) if chosen.heating else None
    rooms = Rooms(house, heating)
    if chosen.practice:
        practice.fill(house, rooms)
    hall = Hall(house, rooms, chosen.practice)
    try:
        serve(chosen.port, hall.respond)
    except OSError as error:
        raise Mistake(f"Port {chosen.port} is taken. Is the house open already? Otherwise choose another one with --port. ({error.strerror})") from error
    word = house.guest(OWNER)["words"][HALL]
    print(f"Your hall, on this computer only:  http://127.0.0.1:{chosen.port}/{'' if chosen.practice else word + '/'}", flush=True)
    for room in PLAN:
        serve(house.doors.socket(room), rooms.at_door(room))
    serve(house.doors.socket(HALL), hall_door(hall))
    visitor = None
    try:
        house.open()
        visitor = Visitor(house.home / "eyes-tor", network)
        house.doors.wait_until_ready()
        visitor.wait_until_ready()
        hall.eyes, hall.letterbox = Eyes(house, visitor, rooms.looking), Letterbox(house, visitor)
        hall.ready = True
        print("The doors stand.", flush=True)

        def ask_the_porter():
            while True:
                hall.letterbox.look()
                time.sleep(6 if chosen.practice else 300)
        threading.Thread(target=ask_the_porter, daemon=True).start()
        while True:
            house.tick()
            time.sleep(1)
    except TorError as error:
        hall.trouble = f"Tor has a problem: {error}"
        raise
    finally:
        if visitor:
            visitor.stop()
        house.doors.close()


def main():
    options = argparse.ArgumentParser(prog="python3 -m nohouse", description="A house at home that only people with a key can find.")
    todo = options.add_subparsers(dest="what", required=True)
    home = argparse.ArgumentParser(add_help=False)
    home.add_argument("--home", required=True, type=Path, help="folder for the rooms and all secrets, on this computer's own disk")
    opening = todo.add_parser("open", parents=[home], help="open the house, until Ctrl+C")
    opening.add_argument("--live", action="store_true", help="put the doors on the real Tor network")
    opening.add_argument("--port", type=int, default=PORT, help="where the hall is on this computer")
    opening.add_argument("--heating", help="your program that reads and turns the heating")
    opening.add_argument("--network", help=argparse.SUPPRESS)
    opening.add_argument("--practice", help=argparse.SUPPRESS)
    again = todo.add_parser("restore", parents=[home], help="set up a house from a backup")
    again.add_argument("file", type=Path)
    mine = todo.add_parser("card", parents=[home], help="write your own card into a file, if you cannot get into the hall")
    mine.add_argument("file", type=Path)
    chosen = options.parse_args()
    os.umask(0o077)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        if chosen.what == "open":
            open_house(chosen)
        elif chosen.what == "restore":
            backup.restore(chosen.home, chosen.file.read_bytes(), getpass.getpass("The phrase of the backup: "))
            print("The house is back. Open it with: python3 -m nohouse open --home", chosen.home, "--live")
        else:
            house = House(private_folder(chosen.home))
            if not house.doors.address(HALL):
                raise Mistake("This house was never opened, so it has no address yet.")
            write_private(chosen.file.absolute(), card.page(house, OWNER, house.guest(OWNER)).encode())
            print("Your card is in", chosen.file)
    except KeyboardInterrupt:
        print("The house is closed.", flush=True)
    except (Mistake, TorError, FileNotFoundError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()

"""Measures on a private Tor network how fast a new key opens and how fast one that was taken back stops.

    python3 tests/measure.py --network FOLDER_OF_PRIVATE_NET --folder NEW_PRIVATE_FOLDER [--rounds 5]

While "python3 start.py" runs, its network is /dev/shm/nohousehere-<uid>/net.
"""

import argparse
import statistics
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nohouse.house import PLAN, House  # noqa: E402
from nohouse.rooms import Rooms  # noqa: E402
from nohouse.tor import NoWay, Visitor, private_network  # noqa: E402
from nohouse.web import serve  # noqa: E402

ROOM = "films"


def knock(tor, url):
    """What a browser would get: "in", or how it was turned away."""
    _, _, address, word, _ = url.split("/")
    try:
        status, _, _ = tor.fetch(address, f"/{word}/", timeout=40)
        return "in" if status == 200 else str(status)
    except NoWay as no:
        return no.meaning
    except OSError:
        return "hung up"


def main():
    options = argparse.ArgumentParser()
    options.add_argument("--network", required=True)
    options.add_argument("--folder", required=True, type=Path)
    options.add_argument("--rounds", type=int, default=5)
    chosen = options.parse_args()
    network = private_network(chosen.network)
    house = House(chosen.folder / "house", network)
    rooms = Rooms(house)
    (house.home / "rooms/films/long.bin").write_bytes(bytes(3 * 2**20))
    for room in PLAN:
        serve(house.doors.socket(room), rooms.at_door(room))
    guest, other = Visitor(chosen.folder / "guest", network), Visitor(chosen.folder / "other", network)
    found = {}

    def note(name, seconds, more=""):
        found.setdefault(name, []).append(seconds)
        print(f"  {name}: {seconds:.2f} s {more}", flush=True)
    try:
        house.open()
        for tor in (house.doors._tor, guest, other):
            tor.wait_until_ready()
        stays = house.cut("Stays", {ROOM: False}, "always")
        others = house.address(stays, ROOM)
        other.put_key(others.split("/")[2], house.guest(stays)["secret"])
        house.doors.announced([others.split("/")[2]], 60)
        start, asked = time.monotonic(), False
        while (answer := knock(other, others)) != "in":
            if time.monotonic() - start > 15 and not asked:
                print(f"  knocked before the door was announced, and still turned away ({answer}); New Identity", flush=True)
                other.forget()
                asked = True
            time.sleep(.5)
        threading.Thread(target=lambda: [(house.tick(), time.sleep(1)) for _ in range(10**6)], daemon=True).start()
        for turn in range(chosen.rounds):
            print(f"Round {turn + 1}", flush=True)
            start = time.monotonic()
            who = house.cut("Guest", {ROOM: False}, "always")
            url, key = house.address(who, ROOM), house.guest(who)["secret"]
            address, word = url.split("/")[2:4]
            guest.put_key(address, key)
            while knock(guest, url) != "in":
                time.sleep(.05)
            note("a new key opens", time.monotonic() - start)
            # The guest is inside: one open line to the room, and a download half way.
            line = guest.connect(address)
            ask = f"GET /{word}/ HTTP/1.1\r\nHost: {address}\r\n\r\n".encode()
            line.sendall(ask)
            assert line.recv(65536).startswith(b"HTTP/1.1 200")
            load = guest.connect(address)
            mark = next(iter(rooms.kinds[ROOM].answer.__globals__["found"](rooms.kinds[ROOM].folder)))
            load.sendall(f"GET /{word}/fetch?f={mark} HTTP/1.1\r\nHost: {address}\r\n\r\n".encode())
            load.recv(65536)
            start = time.monotonic()
            done = threading.Event()

            def take():
                house.take_back(who)
                done.set()
            threading.Thread(target=take).start()
            while house.guest(who):
                time.sleep(.001)
            line.settimeout(30)
            try:
                line.recv(2**20)  # what was still on its way of the first page
                line.sendall(ask)
                more = line.recv(65536)
            except OSError:
                more = b""
            assert not more.startswith(b"HTTP/"), "somebody inside got another page"
            note("somebody inside is turned away", time.monotonic() - start)
            got = 65536
            try:
                while piece := load.recv(65536):
                    got += len(piece)
            except OSError:
                pass
            note("a running download breaks off", time.monotonic() - start, f"(after {got // 1024} of 3072 KB)")
            answer = knock(guest, url)  # its Tor still has the directions in memory
            note("the address in memory leads nowhere", time.monotonic() - start, f"({answer})")
            assert answer != "in"
            done.wait()
            answer = knock(guest, url)
            assert answer == "needs-key", answer
            guest.drop_key(address)
            while knock(other, others) != "in":
                time.sleep(.05)
            note("other guests in the room are back", time.monotonic() - start)
        print("A key that runs out by itself, with Tor's list left as it was:")
        who = house.cut("Late", {ROOM: False}, "always")
        url = house.address(who, ROOM)
        guest.put_key(url.split("/")[2], house.guest(who)["secret"])
        while knock(guest, url) != "in":
            time.sleep(.1)
        with house.busy:  # nobody can touch the lists meanwhile, as if they were late
            house.kept["keys"][who]["until"] = house.clock()
            answer = knock(guest, url)
        print(f"  the room itself: {answer}")
        assert answer == "hung up"
        time.sleep(4)
        print(f"  a few seconds later, Tor: {knock(guest, url)}")
        print("Middle and longest:")
        for name, times in found.items():
            print(f"  {name}: {statistics.median(times):.1f} s, {max(times):.1f} s")
    finally:
        guest.stop()
        other.stop()
        house.doors.close()


if __name__ == "__main__":
    main()

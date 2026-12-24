"""Somebody else's eyes: knocks at the doors from outside, with a guest's key or with none, and tells what came back.

Everything here goes out into the Tor network and comes back to the house through its onion addresses, by a tor
program that knows nothing of the house. What is shown is what the guest's own browser would get at this moment.
"""

import base64
import hashlib
import threading
import time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .house import HALL, PLAN
from .tor import NoWay, TorError

WORLD, FINDER = "world", "finder"


def invented_address():
    """A well-formed onion address that has never existed: that of a key which is thrown away at once."""
    public = Ed25519PrivateKey.generate().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    check = hashlib.sha3_256(b".onion checksum" + public + b"\x03").digest()[:2]
    return base64.b32encode(public + check + b"\x03").decode().lower() + ".onion"


class Eyes:
    def __init__(self, house, visitor, looking):
        self._house, self._visitor, self._looking = house, visitor, looking
        self._turn = threading.Lock()  # a tor program can hold one key for each address
        self._looks, self._lock = {}, threading.Lock()

    def ready(self):
        return self._visitor is not None

    def look(self, who, again=False):
        """The newest look as this person: {"done", "at", "doors": [...]}. Starts one if there is none from this minute."""
        with self._lock:
            last = self._looks.get(who)
            fresh = 20 if last and all(d["what"] == "open" for d in last["doors"]) else 2
            if not last or (last["done"] and (again or time.time() - last["at"] > fresh)):
                last = self._looks[who] = {"done": False, "at": time.time(), "doors": []}
                threading.Thread(target=self._go, args=(who, last), daemon=True).start()
            return last

    def forget(self):
        with self._lock:
            self._looks.clear()

    def _targets(self, who):
        """[(room or None, onion address, path, key or None)]"""
        if who == WORLD:
            return [(None, invented_address(), "/", None)]
        if who == FINDER:
            keys = [k for k in self._house.keys().values() if HALL not in k["rooms"]]
            room = next((r for k in reversed(keys) for r in PLAN if r in k["rooms"]), "photos")
            return [(room, self._house.doors.address(room), "/", None)]
        key = self._house.guest(who)
        if key:
            doors = {room: self._house.address(who, room) for room in key["rooms"]}
        else:
            key = self._house.gone().get(who)
            doors = key["doors"] if key else {}
        return [(room, a.split("/")[2], "/" + a.split("/")[3] + "/", key["secret"]) for room in [HALL, *PLAN] if (a := doors.get(room))]

    def _go(self, who, look):
        try:
            targets = self._targets(who)
            if not self._house.doors.announced([a for room, a, _, _ in targets if room]):
                self._visitor.forget()
            with self._turn:
                self._keys(targets, True)
                try:
                    runs = [threading.Thread(target=self._knock, args=(look, *t[:3], self._house.guest(who) is not None)) for t in targets]
                    for run in runs:
                        run.start()
                    for run in runs:
                        run.join()
                finally:
                    self._keys(targets, False)
        except TorError:
            look["trouble"] = True
        order = [HALL, *PLAN, None]
        if any(d["what"] in ("nothing", "asleep") for d in look["doors"] if d["room"]):
            self._visitor.forget()  # so that the next look asks the address book anew
        look["doors"].sort(key=lambda d: order.index(d["room"]))
        look["at"], look["done"] = time.time(), True

    def _keys(self, targets, put):
        for _, address, _, secret in targets:
            if secret and put:
                self._visitor.put_key(address, secret)
            elif secret:
                self._visitor.drop_key(address)

    def _knock(self, look, room, address, path, expected):
        """expected: this key is on the rack, so that a door which does not know it yet is asked again: the keepers of
        the address book do not all get a new entry in the same moment."""
        start = time.monotonic()
        for _ in range(6):
            try:
                status, _, _ = self._visitor.fetch(address, path, head={"Looking": self._looking}, timeout=60)
                what = "open" if status == 200 else "trouble"
            except NoWay as no:
                what = no.meaning
            except OSError:
                what = "silent"  # Tor led there, and the room hung up without a word
            if what not in ("trouble", "needs-key" if expected else ""):
                break
            time.sleep(.6)
        look["doors"].append({"room": room, "what": what, "took": time.monotonic() - start, "address": address})

    def page(self, who, room, path):
        """(status, headers, body) of a page as this guest gets it. Raises OSError if there is none."""
        target = next((t for t in self._targets(who) if t[0] == room), None)
        if not target:
            raise ConnectionError("no such door")
        _, address, start, secret = target
        with self._turn:
            self._keys([target], True)
            try:
                return self._visitor.fetch(address, start + path, head={"Looking": self._looking})
            finally:
                self._keys([target], False)


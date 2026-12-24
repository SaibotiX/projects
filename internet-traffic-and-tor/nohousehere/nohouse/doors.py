"""The doors: one onion service for each room, each with its own list of keys.

Tor reads the lists only when it is told to, and a list alone does not stop everybody: a guest who is inside, and one
whose Tor still has the directions in memory, keep walking in after their name is off the list. Tor keeps the same
meeting points when it reads a list again. So a key that is taken back also takes the door away for a moment. Tor
then forgets the meeting points and hangs up on everybody there, and the door comes back with new ones, whose
directions the old key cannot read. Other guests in that room lose the line and get it back by themselves.
"""

import base64
import re
import shutil
import threading
import time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from .tor import Tor, TorError
from .vault import private_folder, write_private


def new_key():
    """(what the guest gets, what the door keeps), in the letters Tor uses."""
    secret = X25519PrivateKey.generate()
    raw = secret.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    public = secret.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return tuple(base64.b32encode(x).decode().rstrip("=") for x in (raw, public))


class Doors:
    def __init__(self, home, network, rooms):
        self._folder = private_folder(home / "doors")
        self._sockets = private_folder(home / "sockets")
        self._rooms = list(rooms)
        self._lock = threading.Lock()
        self.heard = {}  # address: when Tor's address book last took our entry for it
        self._changed = {}  # address: when its entry last had to change
        # A list without a single key would make the room public. A key that nobody has is therefore always on it.
        self._nobody = new_key()[1]
        self._tor, self._home, self._network = None, home, network

    def socket(self, room):
        return self._sockets / room

    def open(self, lists):
        for room in self._rooms:
            self._write(room, lists.get(room, {}))
        self._tor = Tor(self._home / "tor", self._network, self._settings(self._rooms), self._event)
        self._tor.say("SETEVENTS HS_DESC")

    def wait_until_ready(self):
        self._tor.wait_until_ready()

    def _event(self, words):
        if words[:2] == ["HS_DESC", "UPLOADED"]:
            self.heard[words[2] + ".onion"] = time.time()

    def _settings(self, rooms):
        text = "SocksPort 0\n"
        for room in rooms:
            text += (f"HiddenServiceDir {self._folder / room}\nHiddenServicePort 80 unix:{self.socket(room)}\n"
                     "HiddenServiceMaxStreams 60\nHiddenServiceMaxStreamsCloseCircuit 0\n")
        return text

    def _write(self, room, keys):
        """keys: {name of the key's file: public half}"""
        folder = self._folder / room
        folder.mkdir(mode=0o700, exist_ok=True)
        ring = folder / "authorized_clients"
        ring.mkdir(mode=0o700, exist_ok=True)
        wanted = {**keys, "nobody": self._nobody}
        for name, public in wanted.items():
            write_private(ring / f"{name}.auth", f"descriptor:x25519:{public}\n".encode())
        for old in ring.iterdir():
            if old.stem not in wanted:
                old.unlink()

    def address(self, room):
        path = self._folder / room / "hostname"
        return path.read_text().strip() if path.exists() else None

    def add(self, room_lists):
        with self._lock:
            for room, keys in room_lists.items():
                self._write(room, keys)
                self._changed[self.address(room)] = time.time()
            self._tor.reload(self._settings(self._rooms))

    def remove(self, room_lists, move=()):
        """New lists without somebody. Rooms in `move` also get a new address, and the old one is gone for good."""
        with self._lock:
            for room, keys in room_lists.items():
                self._write(room, keys)
            gone = [self.address(r) for r in room_lists]
            self._tor.reload(self._settings([r for r in self._rooms if r not in room_lists]))
            self._until(lambda: not any(self._knows(a) for a in gone))
            for room in move:
                for name in ("hs_ed25519_secret_key", "hs_ed25519_public_key", "hostname"):
                    (self._folder / room / name).unlink(missing_ok=True)
            self._tor.reload(self._settings(self._rooms))
            self._until(lambda: all(self.address(r) for r in room_lists))
            for room in room_lists:
                self._changed[self.address(room)] = time.time()

    def announced(self, addresses, seconds=15):
        """Waits until Tor's address book has the newest entries. False if that takes too long. Knocking earlier is
        worse than waiting: a tor asks each keeper of the address book only once in fifteen minutes."""
        end = time.monotonic() + seconds
        while any(self.heard.get(a, 0) <= self._changed.get(a, 0) for a in addresses):
            if time.monotonic() > end:
                return False
            time.sleep(.05)
        return True

    def _knows(self, address):
        try:
            self._tor.say(f"GETINFO hs/service/desc/id/{address.removesuffix('.onion')}")
            return True
        except TorError as error:
            if "refused" not in str(error):
                raise
            return False

    @staticmethod
    def _until(done):
        end = time.monotonic() + 30
        while not done():
            if time.monotonic() > end:
                raise TorError("Tor did not take the change")
            time.sleep(0.05)

    def secrets(self):
        """What a backup needs so that the addresses stay the same."""
        return {room: base64.b64encode((self._folder / room / "hs_ed25519_secret_key").read_bytes()).decode()
                for room in self._rooms}

    @staticmethod
    def restore(home, kept):
        folder = private_folder(home / "doors")
        for room, secret in kept.items():
            if re.fullmatch("[a-z]{1,20}", room):
                (folder / room).mkdir(mode=0o700, exist_ok=True)
                write_private(folder / room / "hs_ed25519_secret_key", base64.b64decode(secret))

    def close(self):
        if self._tor:
            self._tor.stop()
        shutil.rmtree(self._sockets, ignore_errors=True)

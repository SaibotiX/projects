"""Onion addresses: one for the place, and one for each road of a group, made and taken away while it runs.

A road's address is a fresh key. Nothing links it to the main address except this process, and when the road
ends the key is thrown away and the address leads nowhere, for good.
"""

import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path


class TorError(Exception):
    pass


class Onions:
    def __init__(self, tor, folder, port):
        """tor: folder with the tor program. folder: private to this user, holds keys. port: where the site listens."""
        self._tor, self._folder, self._port = Path(tor), Path(folder), port
        self._keys = self._folder / "keys"
        self._running, self._line = [], None
        self.main, self._doors = None, {}
        self.socks = None

    def start(self, private=None):
        """private: first of 20 free ports for a Tor network on this machine alone. None: the live network."""
        self._keys.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self._folder, 0o700)
        lines = "SocksPort 0\n"
        if private:
            net = subprocess.Popen([sys.executable, self._tor / "private_net.py", "--dir", self._folder / f"net{os.getpid()}",
                                    "--port", str(private)], stdout=subprocess.PIPE, text=True)
            self._running.append(net)
            said = net.stdout.readline()
            if not said:
                raise TorError("the private Tor network did not start")
            self.socks = json.loads(said)["socks"]
            theirs = (self._folder / f"net{os.getpid()}" / "client" / "torrc").read_text()
            lines += "".join(l + "\n" for l in theirs.splitlines() if re.match("TestingTorNetwork|DirAuthority|PathsNeeded", l))
        door = self._folder / "control"
        door.unlink(missing_ok=True)
        settings = self._folder / "torrc"
        settings.write_text(f"DataDirectory {self._folder}/data\nControlSocket {door}\nCookieAuthentication 1\n"
                            f"CookieAuthFile {self._folder}/cookie\nLog notice file {self._folder}/log\n{lines}")
        self._running.append(subprocess.Popen([self._tor / "tor", "-f", settings, "--quiet"],
                                              env={**os.environ, "LD_LIBRARY_PATH": str(self._tor)}))
        end = time.monotonic() + 60
        while not door.exists() or not (self._folder / "cookie").exists():
            if time.monotonic() > end or self._running[-1].poll() is not None:
                raise TorError(f"Tor did not start; see {self._folder}/log")
            time.sleep(0.2)
        self._line = socket.socket(socket.AF_UNIX)
        self._line.connect(str(door))
        self._heard = self._line.makefile("r")
        self._say("AUTHENTICATE " + (self._folder / "cookie").read_bytes().hex())
        self.main = self.add("main")
        for key in self._keys.glob("*.key"):
            if key.stem != "main":
                self.add(key.stem)

    def add(self, name):
        """The onion address of this name; made now if there is none."""
        kept = self._keys / f"{name}.key"
        key = kept.read_text() if kept.exists() else "NEW:ED25519-V3"
        said = self._say(f"ADD_ONION {key} Port=80,127.0.0.1:{self._port}")
        address = said["ServiceID"] + ".onion"
        if "PrivateKey" in said:
            kept.touch(mode=0o600)
            kept.write_text(said["PrivateKey"])
        if name != "main":
            self._doors[address] = name
        return address

    def door(self, host):
        return self._doors.get(host)

    def address(self, name):
        return next((a for a, n in self._doors.items() if n == name), None)

    def drop(self, name):
        address = self.address(name)
        if address:
            self._say("DEL_ONION " + address.removesuffix(".onion"))
            del self._doors[address]
        (self._keys / f"{name}.key").unlink(missing_ok=True)

    def _say(self, words):
        self._line.sendall(words.encode() + b"\r\n")
        found = {}
        while True:
            line = self._heard.readline().rstrip("\r\n")
            if not line.startswith("250"):
                raise TorError(f"Tor refused: {line}")
            name, _, value = line[4:].partition("=")
            found[name] = value
            if line[3] == " ":
                return found

    def stop(self):
        for process in reversed(self._running):
            process.send_signal(signal.SIGTERM)
        for process in self._running:
            process.wait(30)
        for old in self._folder.glob("net*"):  # the private network and its throwaway authorities
            shutil.rmtree(old, ignore_errors=True)

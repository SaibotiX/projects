"""Tor: the program itself, its control line, and one plain connection through it.

A tor process here is either the *doors* of the house (onion services) or a *visitor* (a client). They are
separate programs, so that a look at the house through a visitor is a look from outside.
"""

import base64
import http.client
import os
import re
import shutil
import signal
import socket
import subprocess
import threading
import time
from pathlib import Path

SHARED = Path(__file__).resolve().parents[3] / ".tools/tor/tor"

# What Tor's SOCKS port says about an onion address (socks-extensions, "ExtendedErrors").
NOTHING, GONE, NEEDS_KEY, WRONG_KEY = 0xF0, 0xF2, 0xF4, 0xF5
MEANING = {
    0xF0: "nothing",      # no entry in Tor's address book
    0xF1: "nothing",      # an entry that is not valid
    0xF2: "asleep",       # an entry, but nobody at the meeting points
    0xF3: "asleep",
    0xF4: "needs-key",    # an entry whose inside is locked, and we have no key
    0xF5: "needs-key",    # the same, and our key does not fit
    0xF6: "nothing",      # not an onion address
    0xF7: "asleep",
}


class TorError(Exception):
    pass


class NoWay(OSError):
    """The connection did not come about. `meaning` is one of MEANING's words, or "trouble"."""

    def __init__(self, code):
        super().__init__(f"Tor answered {code:#x}")
        self.code, self.meaning = code, MEANING.get(code, "trouble")


def binary():
    found = os.environ.get("NOHOUSE_TOR") or shutil.which("tor") or (SHARED.exists() and str(SHARED))
    if not found:
        raise TorError("There is no tor program. Install the package \"tor\", or set NOHOUSE_TOR to its path.")
    return found


def private_network(folder):
    """The settings that make a tor join the private network of private_net.py in this folder."""
    lines = (Path(folder) / "client/torrc").read_text().splitlines()
    return "\n".join(x for x in lines if re.match("TestingTorNetwork|DirAuthority|PathsNeeded", x)) + "\n"


class Tor:
    """One tor process, which ends with this one. Its control line is a socket in a private folder."""

    def __init__(self, folder, network="", settings="", on_event=None):
        self.folder = Path(folder)
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._network, self._on_event = network, on_event or (lambda words: None)
        self._answers, self._turn, self._came = [], threading.Lock(), threading.Condition()
        self._end_the_last_one()
        self._configure(settings)
        control, cookie = self.folder / "control", self.folder / "cookie"
        control.unlink(missing_ok=True)
        cookie.unlink(missing_ok=True)
        program = binary()
        beside = os.path.dirname(program)
        env = dict(os.environ)
        if os.path.exists(os.path.join(beside, "libevent-2.1.so.7")):
            env["LD_LIBRARY_PATH"] = beside
        with open(self.folder / "log", "w") as early:
            self.process = subprocess.Popen([program, "-f", str(self.folder / "torrc")], env=env,
                                            stdin=subprocess.DEVNULL, stdout=early)
        try:
            self._until(lambda: control.exists() and cookie.exists() and len(cookie.read_bytes()) == 32, 30)
            self._socket = socket.socket(socket.AF_UNIX)
            self._socket.connect(str(control))
            threading.Thread(target=self._listen, daemon=True).start()
            self.say("AUTHENTICATE " + cookie.read_bytes().hex())
        except BaseException:
            self.stop()
            raise

    def _end_the_last_one(self):
        """After a crash of ours its tor lives on for some seconds, and would take the new one's sockets away as it ends."""
        try:
            old = int((self.folder / "pid").read_text())
            words = Path(f"/proc/{old}/cmdline").read_bytes().decode(errors="replace").split("\0")
        except (OSError, ValueError):
            return
        if str(self.folder / "torrc") in words:
            os.kill(old, signal.SIGKILL)
            end = time.monotonic() + 10
            while Path(f"/proc/{old}").exists() and time.monotonic() < end:
                time.sleep(.05)

    def _configure(self, settings):
        text = (f"DataDirectory {self.folder}/data\nControlSocket {self.folder}/control\nCookieAuthentication 1\n"
                f"CookieAuthFile {self.folder}/cookie\nLog notice stdout\nSafeLogging 1\n"
                f"PidFile {self.folder}/pid\n__OwningControllerProcess {os.getpid()}\n{self._network}{settings}")
        path = self.folder / "torrc"
        path.touch(mode=0o600)
        path.write_text(text)

    def reload(self, settings):
        self._configure(settings)
        self.say("SIGNAL HUP")

    def _until(self, ready, seconds):
        end = time.monotonic() + seconds
        while not ready():
            if self.process.poll() is not None or time.monotonic() > end:
                raise TorError("Tor did not start. Its last words: " + (self.folder / "log").read_text()[-500:])
            time.sleep(0.1)

    def wait_until_ready(self, seconds=240):
        self._until(lambda: "PROGRESS=100" in "".join(self.say("GETINFO status/bootstrap-phase")), seconds)

    def _listen(self):
        answer = []
        try:
            for line in self._socket.makefile("r", encoding="utf-8", errors="replace", newline="\r\n"):
                line = line.rstrip("\r\n")
                if line.startswith("650"):
                    self._on_event(line[4:].split())
                    continue
                answer.append(line)
                if re.match(r"\d{3} ", line) and not answer[0].startswith("250+") or line == "250 OK":
                    with self._came:
                        self._answers.append(answer)
                        self._came.notify_all()
                    answer = []
        except (OSError, ValueError):
            pass
        with self._came:
            self._answers.append(None)
            self._came.notify_all()

    def say(self, words):
        with self._turn:
            try:
                self._socket.sendall(words.encode() + b"\r\n")
            except OSError as error:
                raise TorError("Tor has stopped") from error
            with self._came:
                if not self._came.wait_for(lambda: self._answers, 60) or self._answers[0] is None:
                    raise TorError("Tor has stopped")
                answer = self._answers.pop(0)
        if not answer[-1].startswith("25"):  # 252 is "done, and it already opened something"
            raise TorError(f"Tor refused {words.split()[0]}: {answer[-1]}")
        return answer

    def stop(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(20)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()


class Visitor(Tor):
    """A tor that only visits: another computer somewhere, with or without keys."""

    def __init__(self, folder, network=""):
        self.port = Path(folder).resolve() / "socks"
        super().__init__(folder, network, f"SocksPort unix:{self.port} ExtendedErrors\n")

    def put_key(self, address, key):
        """key: 32 bytes in the letters A-Z and 2-7, as printed on a card."""
        raw = base64.b64encode(base64.b32decode(key + "=" * (-len(key) % 8))).decode()
        self.say(f"ONION_CLIENT_AUTH_ADD {address.removesuffix('.onion')} x25519:{raw}")

    def drop_key(self, address):
        self.say(f"ONION_CLIENT_AUTH_REMOVE {address.removesuffix('.onion')}")

    def forget(self):
        """Forgets directions and earlier questions, like "New Identity" in Tor Browser. A tor asks each keeper of the
        address book only once in fifteen minutes: whoever knocks before a door is announced waits that long, or does this."""
        self.say("SIGNAL NEWNYM")

    def connect(self, address, port=80, timeout=90):
        link = socket.socket(socket.AF_UNIX)
        try:
            link.settimeout(timeout)
            link.connect(str(self.port))
            link.sendall(b"\x05\x01\x00")
            _exactly(link, 2)
            host = address.encode()
            link.sendall(b"\x05\x01\x00\x03" + bytes([len(host)]) + host + port.to_bytes(2, "big"))
            head = _exactly(link, 4)
            if head[1]:
                raise NoWay(head[1])
            _exactly(link, {1: 4, 4: 16}.get(head[3]) or _exactly(link, 1)[0])
            _exactly(link, 2)
            return link
        except BaseException:
            link.close()
            raise


    def fetch(self, address, path, method="GET", body=None, head=None, limit=40 * 2**20, timeout=90):
        """(status, headers, body) of one request to an onion address."""
        web = http.client.HTTPConnection(address, timeout=timeout)
        web.sock = self.connect(address, timeout=timeout)
        try:
            web.request(method, path, body, {"Connection": "close", **(head or {})})
            answer = web.getresponse()
            data = answer.read(limit + 1)
            if len(data) > limit:
                raise OSError("the answer is too long")
            return answer.status, answer.headers, data
        except http.client.HTTPException as error:
            raise ConnectionError("hung up") from error
        finally:
            web.close()


def _exactly(link, count):
    data = b""
    while len(data) < count:
        part = link.recv(count - len(data))
        if not part:
            raise NoWay(0)
        data += part
    return data

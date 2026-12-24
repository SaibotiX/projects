"""The Tor side: a tor process, its control port, and where descriptors belong on the network."""
import binascii, hashlib, os, re, shutil, socket, subprocess, time
from calendar import timegm
from pathlib import Path

from . import descriptor, ed25519

REPLICAS, SPREAD = 2, 4


class TorError(Exception):
    pass


class Clock:
    """Time periods, in minutes. On the live network a period is a day that starts at noon UTC."""

    def __init__(self, voting_seconds=3600):
        self.length, self.offset = 24 * voting_seconds // 60, 12 * voting_seconds // 60

    def number(self, when):
        return (int(when) // 60 - self.offset) // self.length

    def between_period_and_random(self, when):
        """True in the half of the day after a period began and before the next shared random."""
        return int(when) // 60 % self.length >= self.offset


def network():
    """(torrc lines, clock). SUBLET_PRIVATE_NET names the folder of a private_net.py network."""
    private = os.environ.get("SUBLET_PRIVATE_NET")
    if not private:
        return "", Clock()
    lines = [x for x in (Path(private) / "client/torrc").read_text().splitlines()
             if x.startswith("DirAuthority")]
    return "\n".join(["TestingTorNetwork 1", "PathsNeededToBuildCircuits 0.67", *lines]) + "\n", \
        Clock(20)


def binary():
    shared = Path(__file__).resolve().parents[3] / ".tools/tor/tor"
    found = os.environ.get("SUBLET_TOR") or shutil.which("tor") or (shared.exists() and str(shared))
    if not found:
        raise TorError("no tor program found: install tor, or set SUBLET_TOR to its path")
    return found


class Tor:
    """One tor process that ends with this one. It opens no port to the outside."""

    def __init__(self, folder, extra="", socks="0"):
        folder = Path(folder)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        lines, self.clock = network()
        port_file = folder / "control_port"
        port_file.unlink(missing_ok=True)
        (folder / "torrc").write_text(
            f"DataDirectory {folder}\nLog notice file {folder}/log\nSocksPort {socks}\n"
            f"ControlPort auto\nControlPortWriteToFile {port_file}\nCookieAuthentication 1\n"
            f"__OwningControllerProcess {os.getpid()}\n{lines}{extra}")
        (folder / "log").write_text("")
        self.log = folder / "log"
        path = binary()
        env = {**os.environ, "LD_LIBRARY_PATH": os.path.dirname(path)} \
            if os.path.exists(os.path.join(os.path.dirname(path), "libevent-2.1.so.7")) else None
        with open(self.log, "a") as early:   # errors in the configuration come before tor's own log
            self.process = subprocess.Popen([path, "-f", str(folder / "torrc")], env=env,
                                            stdin=subprocess.DEVNULL, stdout=early)
        try:
            self._until(lambda: port_file.exists() and port_file.read_text().endswith("\n"), 20)
            host, port = port_file.read_text().strip().removeprefix("PORT=").split(":")
            self.socket = socket.create_connection((host, int(port)), 20)
            self.buffer, self.events = b"", []
            self.command("AUTHENTICATE " + (folder / "control_auth_cookie").read_bytes().hex())
            self.command("SETEVENTS HS_DESC HS_DESC_CONTENT")
        except BaseException:
            self.close()
            raise

    def _until(self, ready, seconds):
        deadline = time.time() + seconds
        while not ready():
            if self.process.poll() is not None or time.time() > deadline:
                raise TorError("tor did not start: " + self.log.read_text()[-600:])
            time.sleep(0.1)

    def bootstrap(self, seconds=180):
        self._until(lambda: "PROGRESS=100" in self.get("status/bootstrap-phase"), seconds)

    def close(self):
        self.process.terminate()
        self.process.wait()

    def _line(self):
        while b"\r\n" not in self.buffer:
            data = self.socket.recv(65536)
            if not data:
                raise TorError("tor stopped: " + self.log.read_text()[-600:])
            self.buffer += data
        line, _, self.buffer = self.buffer.partition(b"\r\n")
        return line.decode()

    def _message(self):
        """One reply or event: its code and its text, data blocks included."""
        text = []
        while True:
            line = self._line()
            code, mark, rest = line[:3], line[3:4], line[4:]
            text.append(rest)
            if mark == "+":
                while (line := self._line()) != ".":
                    text.append(line[1:] if line.startswith("..") else line)
            if mark == " ":
                return code, "\n".join(text)

    def command(self, line, data=None):
        raw = line + "\r\n"
        if data is not None:
            raw = "+" + raw + data.replace("\n", "\r\n") + ".\r\n"
        self.socket.settimeout(30)
        self.socket.sendall(raw.encode())
        while True:
            code, text = self._message()
            if code == "650":
                self.events.append(text)
            elif code == "250":
                return text
            else:
                raise TorError(f"tor refused {line.split()[0]}: {code} {text}")

    def get(self, key):
        text = self.command("GETINFO " + key)
        return text.removeprefix(key + "=").removesuffix("\nOK").removeprefix("\n")

    def wait_events(self, seconds):
        """Events until `seconds` have passed, as they come."""
        deadline = time.time() + seconds
        while True:
            while self.events:
                yield self.events.pop(0)
            left = deadline - time.time()
            if left <= 0:
                return
            self.socket.settimeout(left)
            try:
                self.events.append(self._message()[1])
            except TimeoutError:
                return

    def places(self, pub):
        """For each time period in use now: its number and the relays that keep the descriptor.

        Visitors look up the period that contains the present, so that one is marked.
        """
        when = timegm(time.strptime(self.get("consensus/valid-after"), "%Y-%m-%d %H:%M:%S"))
        relays = []
        text = self.get("dir/status-vote/current/consensus-microdesc")
        for entry in re.split(r"^r ", text, flags=re.M)[1:]:
            if re.search(r"^s .*\bHSDir\b", entry, re.M):
                rsa = binascii.a2b_base64(entry.split()[1] + "=").hex().upper()
                try:
                    found = re.search(r"^id ed25519 (\S+)", self.get("md/id/" + rsa), re.M)
                except TorError:
                    continue
                if found:
                    relays.append((rsa, descriptor.unb64(found[1])))
        early, now = self.clock.between_period_and_random(when), self.clock.number(when)
        out = []
        for number, which in ((now - 1, "previous"), (now, "current")) if early else \
                ((now, "previous"), (now + 1, "current")):
            try:
                shared = descriptor.unb64(self.get("sr/" + which).split()[-1])
            except (TorError, IndexError, ValueError):
                shared = b""
            size = self.clock.length.to_bytes(8, "big")
            period = number.to_bytes(8, "big")
            if len(shared) != 32:
                shared = hashlib.sha3_256(b"shared-random-disaster" + size + period).digest()
            ring = sorted((hashlib.sha3_256(b"node-idx" + ed + shared + period + size).digest(), rsa)
                          for rsa, ed in relays)
            blinded = ed25519.blind_public(pub, number, self.clock.length)
            chosen = []
            for replica in range(1, REPLICAS + 1):
                spot = hashlib.sha3_256(b"store-at-idx" + blinded + replica.to_bytes(8, "big")
                                        + size + period).digest()
                after = [r for i, r in ring if i > spot] + [r for i, r in ring if i <= spot]
                chosen += [r for r in after if r not in chosen][:SPREAD]
            out.append({"number": number, "relays": chosen, "visited": number == now})
        return out

    def post(self, address, text, relays, seconds=60):
        """Uploads a descriptor and returns the relays that took it."""
        name, waiting, taken = address.removesuffix(".onion"), set(relays), set()
        for relay in relays:
            self.command(f"HSPOST SERVER={relay} HSADDRESS={name}", text)
        for event in self.wait_events(seconds):
            word = event.split()
            if word[:1] == ["HS_DESC"] and word[1] in ("UPLOADED", "FAILED") and word[2] == name:
                relay = word[4].lstrip("$")[:40]
                waiting.discard(relay)
                if word[1] == "UPLOADED":
                    taken.add(relay)
                if not waiting:
                    break
        return sorted(taken)

    def fetch(self, address, relays, seconds=60):
        """What each relay serves for the address now: {relay: descriptor text or None}."""
        name, found = address.removesuffix(".onion"), {}
        for relay in relays:
            self.command(f"HSFETCH {name} SERVER={relay}")
        for event in self.wait_events(seconds):
            head, _, body = event.partition("\n")
            word = head.split()
            if word[:2] == ["HS_DESC_CONTENT", name]:
                body = body.removesuffix("\nOK").removesuffix("OK").strip("\n")
                found[word[3].lstrip("$")[:40]] = body + "\n" if body else None
            if len(found) == len(relays):
                break
        return found

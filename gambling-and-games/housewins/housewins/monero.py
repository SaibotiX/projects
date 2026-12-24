"""The Monero programs: started here, spoken to over their local ports, and stopped with us."""

import ctypes
import hashlib
import http.client
import json
import re
import secrets
import signal
import socket
import subprocess
import threading
import time
from pathlib import Path

PICO = 10**12


class MoneroError(Exception):
    pass


def _die_with_parent():
    ctypes.CDLL(None).prctl(1, signal.SIGTERM)


def _wait_for_port(port: int, seconds: int = 60) -> None:
    """After a crash the programs of the last run may still be closing their wallets."""
    end = time.time() + seconds
    while True:
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
                return
            except OSError:
                if time.time() > end:
                    raise MoneroError(f"port {port} is in use. Is the table open already? If not, "
                                      "choose other ports with --port") from None
        time.sleep(0.5)


def _md5(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


class Rpc:
    def __init__(self, host: str, port: int, login: str | None = None):
        self._host, self._port, self._login = host, port, login

    def post(self, path: str, body: dict) -> dict:
        content, headers = json.dumps(body), {"Content-Type": "application/json"}
        connection = http.client.HTTPConnection(self._host, self._port, timeout=180)
        try:
            connection.request("POST", path, content, headers)
            answer = connection.getresponse()
            data = answer.read()
            if answer.status == 401 and self._login:
                asked = answer.getheader("WWW-Authenticate", "")
                headers["Authorization"] = self._digest(asked, path)
                connection.request("POST", path, content, headers)
                answer = connection.getresponse()
                data = answer.read()
            if answer.status != 200:
                raise MoneroError(f"HTTP {answer.status}")
            return json.loads(data)
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise MoneroError(f"no answer from {self._host}:{self._port}: {error}") from error
        finally:
            connection.close()

    def _digest(self, challenge: str, path: str) -> str:
        asked = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
        user, _, password = self._login.partition(":")
        realm, nonce, once = asked["realm"], asked["nonce"], secrets.token_hex(8)
        secret = _md5(f"{user}:{realm}:{password}")
        reply = _md5(f"{secret}:{nonce}:00000001:{once}:auth:{_md5('POST:' + path)}")
        return (f'Digest username="{user}", realm="{realm}", nonce="{nonce}", uri="{path}", '
                f'algorithm=MD5, qop=auth, nc=00000001, cnonce="{once}", response="{reply}"')

    def call(self, method: str, **params) -> dict:
        body = {"jsonrpc": "2.0", "id": "0", "method": method, "params": params}
        answer = self.post("/json_rpc", body)
        if "error" in answer:
            raise MoneroError(f"{method}: {answer['error'].get('message')}")
        return answer["result"]


class Programs:
    def __init__(self, folder: Path, data: Path):
        self._folder, self._data, self._running = folder, data, []

    def _start(self, name: str, *arguments: str, ready) -> None:
        log = open(self._data / f"{name}.out", "ab")
        process = subprocess.Popen([str(self._folder / name), *arguments], stdout=log, stderr=log,
                                   stdin=subprocess.DEVNULL, preexec_fn=_die_with_parent)
        self._running.append(process)
        for _ in range(240):
            if process.poll() is not None:
                raise MoneroError(f"{name} stopped at once; see {self._data / (name + '.out')}")
            try:
                ready()
                return
            except MoneroError:
                time.sleep(0.5)
        raise MoneroError(f"{name} did not get ready within two minutes")

    def node(self, port: int) -> Rpc:
        """A private chain on this machine, with coins worth nothing."""
        rpc = Rpc("127.0.0.1", port)
        _wait_for_port(port)
        _wait_for_port(port + 1)
        self._start("monerod", "--regtest", "--keep-fakechain", "--offline",
                    "--fixed-difficulty", "1", "--data-dir", str(self._data / "chain"), "--no-zmq", "--non-interactive", "--log-level", "0",
                    "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", str(port),
                    "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", str(port + 1),
                    ready=lambda: rpc.call("get_info"))
        return rpc

    def wallets(self, name: str, port: int, node: str, network: str) -> "Wallets":
        folder = self._data / name
        folder.mkdir(exist_ok=True)
        _wait_for_port(port)
        login = "house:" + secrets.token_hex(16)
        # The login goes through a file: arguments can be read by every user of the machine.
        settings = self._data / f"{name}.conf"
        settings.write_text(f"rpc-login={login}\n")
        rpc = Rpc("127.0.0.1", port, login)
        extra = ["--allow-mismatched-daemon-version"] if network == "regtest" else ["--stagenet"]
        self._start("monero-wallet-rpc", "--config-file", str(settings), "--wallet-dir",
                    str(folder), "--daemon-address", node, "--rpc-bind-ip", "127.0.0.1",
                    "--rpc-bind-port", str(port), "--log-level", "0",
                    "--log-file", str(self._data / f"{name}.log"), *extra,
                    ready=lambda: rpc.call("get_version"))
        settings.unlink()
        return Wallets(rpc, folder)

    def stop(self) -> None:
        for process in reversed(self._running):
            process.terminate()
        for process in reversed(self._running):
            try:
                process.wait(30)
            except subprocess.TimeoutExpired:
                process.kill()
        self._running.clear()


class Wallets:
    """One wallet program, which has one wallet open at a time: `with wallets.open(name)`."""

    def __init__(self, rpc: Rpc, folder: Path):
        self.rpc, self._folder, self._lock, self._now = rpc, folder, threading.RLock(), None

    def exists(self, name: str) -> bool:
        return (self._folder / f"{name}.keys").exists()

    def open(self, name: str, spend: str | None = None, view: str | None = None,
             address: str | None = None, height: int = 0):
        """Opens the wallet; it is made first if it is not there, from keys if they are given."""
        wallets = self

        class Opened:
            def __enter__(self):
                wallets._lock.acquire()
                try:
                    wallets._use(name, spend, view, address, height)
                except BaseException:
                    wallets._lock.release()
                    raise
                return wallets.rpc

            def __exit__(self, *_):
                wallets._lock.release()

        return Opened()

    def _use(self, name, spend, view, address, height):
        if self._now == name:
            return
        if self._now:
            self.rpc.call("close_wallet")
            self._now = None
        if self.exists(name):
            self.rpc.call("open_wallet", filename=name, password="")
        elif address:
            keys = {"viewkey": view} | ({"spendkey": spend} if spend else {})
            self.rpc.call("generate_from_keys", filename=name, address=address, password="",
                          restore_height=height, **keys)
        else:
            self.rpc.call("create_wallet", filename=name, password="", language="English")
        self._now = name

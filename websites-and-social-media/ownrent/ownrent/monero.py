"""Monero: wallet programs over RPC. The login handshake comes from products/housemates."""

import contextlib
import hashlib
import http.client
import json
import os
import re
import secrets
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path


class MoneyError(Exception):
    pass


class Silence(MoneyError):
    """No answer came, so nobody knows whether the wallet did it."""


def rpc(port, method, params=None, login=None, path="/json_rpc", timeout=300):
    """One call. A wallet ties its challenge to the connection, so both requests use the same one."""
    question = {"jsonrpc": "2.0", "id": 0, "method": method, "params": params or {}} if method else params or {}
    body, headers = json.dumps(question), {"Content-Type": "application/json"}
    link = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        link.request("POST", path, body, headers)
        answer = link.getresponse()
        data = answer.read()
        if answer.status == 401 and login:
            headers["Authorization"] = _answer(answer.getheader("WWW-Authenticate"), login)
            link.request("POST", path, body, headers)
            data = link.getresponse().read()
        result = json.loads(data)
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise Silence(f"no answer from Monero on port {port}: {error}") from error
    finally:
        link.close()
    if not method:
        return result
    if "result" not in result:
        raise MoneyError(result.get("error", {}).get("message", "Monero refused"))
    return result["result"]


def _answer(challenge, login):
    asked = dict(re.findall(r'(\w+)="?([^",]+)"?', challenge))

    def md5(*parts):
        return hashlib.md5(":".join(parts).encode()).hexdigest()
    (user, password), mine, count = login, secrets.token_hex(8), "00000001"
    proof = md5(md5(user, asked["realm"], password), asked["nonce"], count, mine, "auth", md5("POST", "/json_rpc"))
    return (f'Digest username="{user}", realm="{asked["realm"]}", nonce="{asked["nonce"]}", uri="/json_rpc", '
            f'algorithm=MD5, qop=auth, nc={count}, cnonce="{mine}", response="{proof}"')


def clear_leftovers(folder, names):
    """Ends programs that a crash left behind: they would hold the ports and the files that are needed now. Only those
    with one of these names that were started for this very folder."""
    found = []
    for entry in Path("/proc").iterdir():
        try:
            words = (entry / "cmdline").read_bytes().decode().split("\0") if entry.name.isdigit() else []
        except (OSError, UnicodeDecodeError):
            continue
        if any(w.rpartition("/")[2] in names for w in words[:3]) and any(w.startswith(f"{folder}/") for w in words):
            found.append(int(entry.name))
    for number, seconds in ((signal.SIGTERM, 40), (signal.SIGKILL, 10)):
        for pid in found:
            with contextlib.suppress(OSError):
                os.kill(pid, number)
        end = time.monotonic() + seconds
        while found and time.monotonic() < end:
            found = [pid for pid in found if Path(f"/proc/{pid}").exists()]
            time.sleep(0.1)


class Program:
    """One monero-wallet-rpc. It holds one wallet open at a time."""

    def __init__(self, command, port, log):
        self.port, self.name, self.wanted, self.used = port, None, None, 0.0
        self.lock = threading.RLock()
        self._login = ("host", secrets.token_urlsafe(16))
        # The password goes in by a file only this user can read: every program here can read a command line.
        with tempfile.NamedTemporaryFile("w", dir=os.environ.get("XDG_RUNTIME_DIR"), suffix=".conf") as settings:
            settings.write(f"rpc-login={':'.join(self._login)}\n")
            settings.flush()
            with open(log, "ab") as out:
                self._process = subprocess.Popen(
                    [*command, "--config-file", settings.name, "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", str(port)],
                    stdin=subprocess.DEVNULL, stdout=out, stderr=out)
            end = time.monotonic() + 180
            while True:
                try:
                    self("get_version")
                    return
                except Silence as error:
                    if self._process.poll() is not None or time.monotonic() > end:
                        self.stop()
                        raise MoneyError(f"the wallet program did not start on port {port}; see {log}") from error
                    time.sleep(0.2)

    def __call__(self, method, **params):
        return rpc(self.port, method, params, self._login)

    def stop(self):
        if self._process.poll() is None:
            try:
                if self.name:
                    self("store")
            except MoneyError:
                pass  # it finds its coins again on the chain
            self._process.terminate()
            try:
                self._process.wait(30)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()


class Wallets:
    """Many wallets in a few programs. Opening one costs two seconds or more, because Monero's program then makes a
    TLS key that nobody uses, so each program keeps its wallet open until another is needed more."""

    def __init__(self, tools, node, folder, ports, network=""):
        self._folder, self._ports, self._programs, self._lock = folder, list(ports), [], threading.Lock()
        (folder / "wallets").mkdir(parents=True, exist_ok=True)
        clear_leftovers(folder, {"monero-wallet-rpc"})
        self._command = [str(tools / "monero-wallet-rpc"), "--non-interactive", "--wallet-dir", str(folder / "wallets"),
                         "--daemon-address", node, "--daemon-ssl", "disabled", "--rpc-ssl", "disabled", "--no-dns",
                         "--shared-ringdb-dir", str(folder / "rings"), "--log-level", "0",
                         "--log-file", str(folder / "wallets.log")]
        self._command += [f"--{network}"] if network else ["--trusted-daemon", "--allow-mismatched-daemon-version"]

    @contextlib.contextmanager
    def use(self, name, create=False):
        program = self._take(name)
        try:
            if program.name != name:
                if program.name:
                    program("close_wallet")  # before another program may open it
                program.name = None
                if create:
                    program("create_wallet", filename=name, password="", language="English")
                else:
                    program("open_wallet", filename=name, password="")
                program.name = name
            yield program
        finally:
            program.used, program.wanted = time.monotonic(), program.name
            program.lock.release()

    @contextlib.contextmanager
    def any(self):
        """A program with some wallet open: making an address needs one, no matter which."""
        for program in self._programs:
            if program.name and program.lock.acquire(timeout=60):
                try:
                    if program.name:
                        yield program
                        return
                finally:
                    program.lock.release()
        raise MoneyError("no wallet is open yet")

    def _take(self, name):
        """The program that has this wallet open, else a new one, else the one idle for longest."""
        while True:
            with self._lock:
                holder = next((p for p in self._programs if name in (p.wanted, p.name)), None)
                if not holder and len(self._programs) < len(self._ports):
                    holder = Program(self._command, self._ports[len(self._programs)], self._folder / "programs.log")
                    self._programs.append(holder)
                if holder:
                    chosen = [holder]
                else:
                    chosen = sorted(self._programs, key=lambda p: p.used)
                for program in chosen:
                    if program.lock.acquire(blocking=False):
                        program.wanted = name
                        return program
            time.sleep(0.05)

    def stop(self):
        for program in self._programs:
            program.stop()

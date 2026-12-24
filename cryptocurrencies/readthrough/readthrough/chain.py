"""A private Monero chain: one monerod and two monero-wallet-rpc over one folder.

Opening a wallet takes seconds, so the reader's wallet and the one that everybody else shares each
stay open in a process of their own."""

import json
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_ports_lock = threading.Lock()
_ports_given: set[int] = set()


class MoneroError(Exception):
    """What monerod or the wallet answered instead of a result."""


def _take_ports(first: int, last: int, count: int) -> list[int]:
    with _ports_lock:
        found = []
        for port in range(first, last + 1):
            if port in _ports_given:
                continue
            with socket.socket() as probe:
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    probe.bind(("127.0.0.1", port))
                except OSError:
                    continue
            found.append(port)
            if len(found) == count:
                _ports_given.update(found)
                return found
    raise MoneroError(f"fewer than {count} free ports between {first} and {last}")


class Chain:
    """Starts on the folder's existing chain and wallets, or on an empty one."""

    def __init__(self, folder: Path, programs: Path, ports: tuple[int, int]):
        self.folder = folder
        (folder / "wallets").mkdir(parents=True, exist_ok=True)
        self._processes: list[subprocess.Popen] = []
        self._ports = _take_ports(*ports, 4)
        node, peer, reader, others = self._ports
        self._node = f"http://127.0.0.1:{node}"
        self._reader, self._others = f"http://127.0.0.1:{reader}", f"http://127.0.0.1:{others}"
        try:
            self._run(
                programs / "monerod", "--regtest", "--keep-fakechain", "--offline", "--no-zmq",
                "--fixed-difficulty", "1", "--data-dir", folder / "node", "--non-interactive",
                "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", node, "--p2p-bind-ip",
                "127.0.0.1", "--p2p-bind-port", peer, "--log-level", "0",
            )
            self._await(self.node, "get_info")
            for port in (reader, others):
                self._run(
                    programs / "monero-wallet-rpc", "--wallet-dir", folder / "wallets",
                    "--daemon-address", f"127.0.0.1:{node}", "--trusted-daemon", "--rpc-bind-ip",
                    "127.0.0.1", "--rpc-bind-port", port, "--disable-rpc-login",
                    "--allow-mismatched-daemon-version", "--log-file", folder / f"{port}.log",
                )
            self._await(self.reader, "get_version")
            self._await(self.others, "get_version")
        except BaseException:
            self.stop()
            raise

    def _run(self, *command) -> None:
        quiet = subprocess.DEVNULL
        self._processes.append(
            subprocess.Popen([str(c) for c in command], stdin=quiet, stdout=quiet, stderr=quiet)
        )

    def _await(self, call, method: str) -> None:
        for _ in range(240):
            if self._processes[-1].poll() is not None:
                break
            try:
                call(method)
                return
            except OSError:
                time.sleep(0.25)
        raise MoneroError(f"{self._processes[-1].args[0]} did not start")

    def node(self, method: str, **params) -> dict:
        return self._call(self._node, method, params)

    def reader(self, method: str, **params) -> dict:
        return self._call(self._reader, method, params)

    def others(self, method: str, **params) -> dict:
        return self._call(self._others, method, params)

    @staticmethod
    def _call(url: str, method: str, params: dict) -> dict:
        body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": method, "params": params})
        request = urllib.request.Request(
            url + "/json_rpc", body.encode(), {"Content-Type": "application/json"}
        )
        with _DIRECT.open(request, timeout=300) as response:
            answer = json.load(response)
        if "error" in answer:
            raise MoneroError(answer["error"].get("message") or str(answer["error"]))
        return answer.get("result", {})

    def height(self) -> int:
        return self.node("get_block_count")["count"]

    def mine(self, blocks: int, address: str) -> None:
        self.node("generateblocks", amount_of_blocks=blocks, wallet_address=address)

    def stop(self) -> None:
        for process in reversed(self._processes):
            process.terminate()
        for process in reversed(self._processes):
            try:
                process.wait(30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        self._processes = []
        with _ports_lock:
            _ports_given.difference_update(self._ports)

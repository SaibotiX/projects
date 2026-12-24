"""The website: static pages, and the desk that keeps sealed rolls. No request is written down.

A single name never comes here: the pages spell and speak in the browser, and a sign carries its
name behind the # of its address, which browsers do not send."""

import base64
import gzip
import json
import re
import threading
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .monero import PICO, MoneroError
from .rolls import PAGE, ORDER, Refused

WEB = Path(__file__).resolve().parents[1] / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml",
         ".json": "application/json", ".bin": "application/octet-stream", ".txt": "text/plain; charset=utf-8"}
SAFE = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; "
                               "style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; "
                               "media-src 'self' blob:; connect-src 'self' data:; manifest-src 'self'; "
                               "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
}


def coins(pico: int) -> str:
    return format((Decimal(pico) / PICO).normalize(), "f")


def text(data: bytes | None) -> str | None:
    return None if data is None else base64.b64encode(data).decode()


class Site:
    def __init__(self, rolls, chain):
        self.rolls, self.chain = rolls, chain
        self.packed: dict[tuple, tuple[bytes, bool]] = {}
        self.lock = threading.Lock()

    def file(self, path: Path) -> tuple[bytes, bool]:
        """The bytes to send, and whether they are packed. Kept, since packing the voices takes a while."""
        key = (path, path.stat().st_mtime_ns)
        with self.lock:
            if key not in self.packed:
                data = path.read_bytes()
                pack = path.suffix != ".woff2"
                self.packed[key] = (gzip.compress(data, 6) if pack else data, pack)
            return self.packed[key]


class Handler(BaseHTTPRequestHandler):
    site: Site
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "desk", ""
    timeout = 60

    def log_message(self, *_):
        pass

    def do_GET(self):
        self._answer("GET")

    def do_POST(self):
        self._answer("POST")

    def do_PUT(self):
        self._answer("PUT")

    def do_DELETE(self):
        self._answer("DELETE")

    def _answer(self, method: str):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > PAGE + 1000 or "Transfer-Encoding" in self.headers:
                self.close_connection = True
                return self._json(413, {"error": "This is too large. A recording may last six seconds."})
            body = self.rfile.read(length)
            if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
                return self._json(421, {"error": "This desk answers on 127.0.0.1 only."})
            path = self.path.split("?")[0]
            if path.startswith("/api/"):
                return self._desk(method, path[5:], body)
            if method != "GET":
                return self._json(405, {"error": "There is nothing to do here."})
            self._file(path)
        except Refused as error:
            self._json(error.status, {"error": str(error)})
        except MoneroError as error:
            print(f"Monero: {error}", flush=True)
            self._json(503, {"error": "The desk cannot look at the coins right now. Try again in a minute; nothing is lost."})
        except (ValueError, KeyError, TypeError):
            self._json(400, {"error": "The desk did not understand this."})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True

    def _desk(self, method: str, path: str, body: bytes):
        rolls = self.site.rolls
        secret = self.headers.get("Authorization", "").removeprefix("Secret ")
        if path == "terms" and method == "GET":
            return self._json(200, {"price": coins(rolls.price) if rolls.wallet else None, "practice": bool(self.site.chain)})
        if path == "rolls" and method == "POST":
            asked = json.loads(body)
            rolls.create(asked["id"], asked["reader"], base64.b64decode(asked["head"], validate=True))
            return self._json(200, {})
        parts = path.split("/")
        if parts[0] != "rolls" or len(parts) < 2:
            raise Refused(404, "There is no such page.")
        roll, rest = parts[1], parts[2:]
        if method == "GET" and rest == ["door"]:
            door = rolls.door(roll)
            return self._json(200, {**door, "head": text(door["head"])})
        if method == "GET" and not rest:
            seen = rolls.look(roll, secret)
            return self._json(200, {**seen, "head": text(seen["head"]), "place": text(seen["place"]),
                                    **{k: coins(seen[k]) for k in ("paid", "arriving", "held")}})
        if method == "DELETE" and not rest:
            rolls.remove(roll, secret)
        elif method == "PUT" and rest == ["order"]:
            rolls.arrange(roll, secret, body)
        elif method == "POST" and rest == ["practice-pay"] and self.site.chain:
            address = rolls.address(roll, secret)
            try:
                amount = int(Decimal(str(json.loads(body)["amount"])) * PICO)
            except (InvalidOperation, OverflowError):
                amount = 0
            if not 10**6 <= amount <= 5 * PICO:
                raise Refused(400, "Type an amount between 0.000001 and 5.")
            self.site.chain.pay(address, amount)
        elif len(rest) == 2 and rest[0] == "names":
            if method == "GET":
                return self._send(200, "application/octet-stream", rolls.page(roll, rest[1], secret))
            if method == "PUT":
                rolls.put(roll, rest[1], secret, body)
            elif method == "DELETE":
                rolls.drop(roll, rest[1], secret)
            else:
                raise Refused(405, "There is nothing to do here.")
        else:
            raise Refused(404, "There is no such page.")
        self._json(200, {})

    def _file(self, path: str):
        name = "index.html" if path == "/" else path[1:]
        if not re.fullmatch(r"([a-z]+/)*[\w-]+\.\w+", name) or Path(name).suffix not in TYPES or not (WEB / name).is_file():
            return self._json(404, {"error": "There is no such page."})
        data, packed = self.site.file(WEB / name)
        self._send(200, TYPES[Path(name).suffix], data, packed,
                   "max-age=86400" if name.startswith(("voice/", "fonts/")) else "no-cache")

    def _json(self, status: int, data: dict):
        self._send(status, "application/json", json.dumps(data).encode())

    def _send(self, status: int, kind: str, content: bytes, packed: bool = False, keep: str = "no-store"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", keep)
        if packed:
            self.send_header("Content-Encoding", "gzip")
        for name, value in SAFE.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)


def serve(site: Site, port: int) -> ThreadingHTTPServer:
    handler = type("DeskHandler", (Handler,), {"site": site})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    return server

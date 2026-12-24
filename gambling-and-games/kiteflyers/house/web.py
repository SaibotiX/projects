"""The pages and the questions of the browsers. Listens on this machine only."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .table import Refused

ROOT = Path(__file__).resolve().parents[1] / "web"
KINDS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".ttf": "font/ttf"}
MOST = 300_000   # sixteen cheques of 3 kB, written as text, with room to spare
RULES = ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self'; img-src 'self'; font-src 'self'; "
         "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def server(hall, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version, sys_version = "kiteflyers", ""

        def log_message(self, *_):
            pass  # who asked for what, and when, is nobody's business

        def _send(self, status: int, body: bytes, kind: str) -> None:
            self.send_response(status)
            for name, value in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-cache"),
                                ("Content-Security-Policy", RULES), ("X-Content-Type-Options", "nosniff"),
                                ("Referrer-Policy", "no-referrer")):
                self.send_header(name, value)
            try:
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True  # the page was closed or reloaded while it waited

        def _say(self, status: int, what: dict) -> None:
            self._send(status, json.dumps(what).encode(), "application/json")

        def _at_home(self) -> bool:
            """Another website may not talk to this server through the visitor's browser."""
            return self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

        def do_GET(self):
            path = urlsplit(self.path).path
            if not self._at_home():
                return self._say(403, {"error": "Open this page at http://127.0.0.1."})
            if path == "/" or path.startswith("/t/"):
                path = "/index.html"
            wanted = (ROOT / path.lstrip("/")).resolve()
            if not wanted.is_relative_to(ROOT) or not wanted.is_file() or wanted.suffix not in KINDS:
                return self._say(404, {"error": "There is no such page."})
            self._send(200, wanted.read_bytes(), KINDS[wanted.suffix])

        def do_POST(self):
            try:
                size = int(self.headers.get("Content-Length", ""))
            except ValueError:
                size = MOST + 1
            if not self._at_home() or self.headers.get_content_type() != "application/json" or not 0 <= size <= MOST:
                self.close_connection = True
                return self._say(400, {"error": "The exchange did not understand this."})
            body = self.rfile.read(size)
            try:
                asked = json.loads(body)
                self._say(200, self._answer(self.path.strip("/").split("/"), asked))
            except Refused as no:
                self._say(409, {"error": str(no)})
            except (ValueError, KeyError, TypeError, AttributeError):
                self._say(400, {"error": "The exchange did not understand this."})

        def _answer(self, path: list[str], asked: dict) -> dict:
            match path:
                case ["api", "tables"]:
                    return hall.set_up()
                case ["api", "book"]:
                    return hall.page_of(str(asked["spend"]))
                case ["api", "t", table, "sit"]:
                    return hall.sit(table, asked)
                case ["api", "t", table, "begin"]:
                    return hall.begin(table, asked["host"])
                case ["api", "t", table, "do"]:
                    return hall.act(table, asked["token"], asked["what"])
                case ["api", "t", table, "watch"]:
                    return hall.watch(table, list(asked["tokens"])[:4], int(asked["since"]), max(0, int(asked["mail"])), 20)
            raise Refused("There is no such place.")

    class Server(ThreadingHTTPServer):
        daemon_threads = True

    return Server(("127.0.0.1", port), Handler)

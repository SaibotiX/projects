"""The web server: static files, a small JSON API and nothing remembered about who called."""

import io
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import segno

from .demo import Demo
from .monero import MoneroError
from .purse import Purse
from .rooms import Refused, Rooms, same

_WEB = Path(__file__).resolve().parent.parent / "web"
_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
          ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml"}
_POLICY = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; " \
    "font-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; " \
    "frame-ancestors 'none'"
_LONGEST = 20_000


class App:
    def __init__(self, rooms: Rooms, purse: Purse, demo: Demo, host_key: str):
        self.rooms, self.purse, self.demo, self.host_key = rooms, purse, demo, host_key

    def get(self, path: str, query: dict, key: str) -> object:
        if path == "/api/rooms":
            return self.rooms.listed()
        if path == "/api/terms":
            return {"postage": self.purse.postage()}
        if path == "/api/practice":
            return {"received": self.demo.received(query.get("address", ""))}
        if path == "/api/chair":
            return self.demo.chair
        if path == "/api/host":
            self._host(key)
            return self.rooms.reports()
        if match := re.fullmatch(r"/api/rooms/([\w-]+)(/proof)?", path):
            if match[2]:
                return self.purse.proof(match[1])
            return self.rooms.view(match[1], key, int(query.get("since", -1)), 20)
        raise LookupError

    def post(self, path: str, body: dict, key: str) -> object:
        if path == "/api/rooms":
            return self.rooms.ask(body, self.purse.address, self.purse.postage())
        if path == "/api/practice":
            return {"address": self.demo.wallet()}
        if path == "/api/host":
            self._host(key)
            return self.rooms.settle_report(body.get("report"), body.get("action"))
        match = re.fullmatch(r"/api/rooms/([\w-]+)/([a-z-]+)", path)
        if not match:
            raise LookupError
        room, act = match.groups()
        rooms, get = self.rooms, body.get
        acts = {
            "join": lambda: rooms.join(room, get("name", "")),
            "say": lambda: rooms.say(room, key, get("text"), get("side", "none")),
            "move": lambda: rooms.move(room, key, get("to"), get("about")),
            "strike": lambda: rooms.strike(room, key, get("entry")),
            "put-out": lambda: rooms.put_out(room, key, get("person")),
            "leave": lambda: rooms.leave(room, key),
            "close": lambda: rooms.close(room, key, get("decision"), get("reason", ""), get("to")),
            "later": lambda: rooms.later(room, key, get("text")),
            "report": lambda: rooms.report(room, get("entry"), get("reason")),
            "address": lambda: rooms.set_address(
                room, key, self.purse.check_address(get("address"))),
            "practice-pay": lambda: self.demo.pay(room),
            "practice-voices": lambda: self.demo.voices(room),
        }
        if act not in acts:
            raise LookupError
        answer = acts[act]()
        if act in ("close", "address"):
            self.purse.nudge()
        return answer

    def _host(self, key: str) -> None:
        if not same(key, self.host_key):
            raise Refused("This page is for the host. Use the link printed at the start.")


def serve(app: App, port: int) -> ThreadingHTTPServer:
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            """No access log: who reads which question is nobody's business."""

        def _send(self, status: int, kind: str, content: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Content-Security-Policy", _POLICY)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)

        def _json(self, status: int, value: object) -> None:
            self._send(status, "application/json", json.dumps(value).encode())

        def _answer(self, make) -> None:
            if self.headers.get("Host") not in hosts:  # another site's name pointed at us
                self._json(403, {"error": "Open this through 127.0.0.1."})
                return
            try:
                self._json(200, make())
            except Refused as error:
                self._json(400, {"error": str(error)})
            except (LookupError, ValueError, TypeError):
                self._json(404, {"error": "There is nothing here."})
            except MoneroError as error:
                print(f"twominds: {error}", file=sys.stderr)
                self._json(503, {"error": "The wallet is not answering. Try again in a moment."})

        def do_GET(self):
            parts = urlsplit(self.path)
            query = {name: values[0] for name, values in parse_qs(parts.query).items()}
            try:
                if parts.path == "/api/qr.svg":
                    picture = io.BytesIO()
                    segno.make(query.get("text", "")[:400] or "-", error="m").save(
                        picture, kind="svg", scale=4, border=3, light="#fff")
                    self._send(200, _TYPES[".svg"], picture.getvalue())
                elif parts.path.startswith("/api/"):
                    key = self.headers.get("X-Key", "")
                    self._answer(lambda: app.get(parts.path, query, key))
                else:
                    name = parts.path.removeprefix("/web/")
                    page = _WEB / name if re.fullmatch(r"[\w.-]+", name) else _WEB / "index.html"
                    self._send(200, _TYPES.get(page.suffix, "text/plain"), page.read_bytes())
            except FileNotFoundError:
                self._json(404, {"error": "There is nothing here."})
            except (BrokenPipeError, ConnectionResetError):
                pass  # the reader closed the page while we waited for news

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length > _LONGEST or self.headers.get("Content-Type") != "application/json":
                self.close_connection = True
                self._json(400, {"error": "That is too long, or not in the right form."})
                return
            raw = self.rfile.read(length)

            def make():
                body = json.loads(raw)
                if not isinstance(body, dict):
                    raise ValueError
                return app.post(urlsplit(self.path).path, body, self.headers.get("X-Key", ""))

            self._answer(make)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server

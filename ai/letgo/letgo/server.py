"""The web door: a small JSON interface for AIs, another for the page, and the page itself."""

import ipaddress
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .game import Refused

WEB = Path(__file__).parent / "web"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/scene.js": ("scene.js", "text/javascript"),
         "/style.css": ("style.css", "text/css"), "/catch": ("../catch.txt", "text/plain")}
MAX_BODY = 8000


def routes(game, now):
    """Path -> what it does with the body and the visitor's address."""
    return {
        "/work": lambda d, at: game.work(d.get("code"), at, now()),
        "/guess": lambda d, at: game.guess(d.get("code"), d.get("guesses"), now()),
        "/api/practise": lambda d, at: game.practise([s for s in d.get("seen") or [] if isinstance(s, int)] if isinstance(d.get("seen"), list) else []),
        "/api/practise-jump": lambda d, at: game.practise_jump(str(d.get("id")), d.get("answer"), d.get("let")),
        "/api/begin": lambda d, at: game.begin(at, d.get("penny") is True),
        "/api/state": lambda d, at: game.state(d.get("token"), now()),
        "/api/jump": lambda d, at: game.jump(d.get("token"), d.get("id"), d.get("answer"), d.get("let"), now()),
        "/api/again": lambda d, at: game.again(d.get("token")),
        "/api/ask": lambda d, at: game.ask(d.get("token"), d.get("text"), d.get("a"), d.get("b")),
        "/api/report": lambda d, at: game.report(d.get("token"), d.get("id"), at),
        "/api/forget": lambda d, at: game.forget(d.get("token")),
    }


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "letgo", ""
    timeout = 60

    def log_message(self, *args):
        pass

    def send(self, code, kind, body):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                         "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, value, code=200):
        self.send(code, "application/json", (json.dumps(value, ensure_ascii=False) + "\n").encode())

    def visitor(self):
        """The network a request comes from: an IPv4 address, or the first 48 bits of an IPv6 one."""
        text = self.headers.get("X-Forwarded-For", "").rpartition(",")[2].strip() if self.behind_proxy else self.client_address[0]
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            return "unknown"
        return str(address) if address.version == 4 else str(ipaddress.ip_network((address, 48), strict=False))

    def do_GET(self):
        path = self.path.partition("?")[0]
        if path not in FILES:
            return self.send(404, "text/plain", b"There is no such page. The game is at /, and an AI starts at /catch.\n")
        name, kind = FILES[path]
        self.send(200, kind, (WEB / name).read_bytes())

    do_HEAD = do_GET

    def do_POST(self):
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or int(length) > MAX_BODY:
            self.close_connection = True
            return self.json({"error": f"send a JSON body of at most {MAX_BODY} bytes with its length"}, 413)
        body, action = self.rfile.read(int(length)), self.actions.get(self.path)
        if not action:
            return self.json({"error": "POST goes to /work or /guess; GET /catch explains them"}, 404)
        try:
            d = json.loads(body)
            if not isinstance(d, dict):
                raise ValueError
        except (ValueError, RecursionError):
            return self.json({"error": "the body is not a JSON object in UTF-8"}, 400)
        try:
            with self.game.lock, self.game.db:
                self.game.db.execute("begin")
                result = action(d, self.visitor())
            self.json({"ok": True} if result is None else result)
        except Refused as e:
            self.json({"error": str(e)}, 400)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, address)


def server(game, port, behind_proxy=False, now=time.time):
    return Server(("127.0.0.1", port), type("GameHandler", (Handler,), {"game": game, "behind_proxy": behind_proxy, "actions": routes(game, now)}))

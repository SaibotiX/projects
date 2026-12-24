"""The page and its few calls, on 127.0.0.1 only. A browsing history lies behind it, so every call
needs the key from the address the program printed: other websites and other users of this computer
do not have it."""

import hmac
import json
import os
import re
import secrets
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

from . import sources
from .desk import Desk, ExampleDesk, Refused

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".ttf": "font/ttf", ".svg": "image/svg+xml",
         ".txt": "text/plain; charset=utf-8"}
UPLOAD = 2_000_000_000
CALLS = {"suggest": ["id"], "hide": ["id"], "unhide": [], "turn": ["id"], "remove": ["id"],
         "write": ["id", "question", "answer", "place"], "hang": ["place"], "learned": ["id"],
         "forget": [], "wait": []}


def key_for(folder):
    path = os.path.join(folder, "key")
    if not os.path.exists(path):
        with open(os.open(path, os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(18))
    with open(path) as f:
        return f.read().strip()


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, folder):
        super().__init__(("127.0.0.1", port), Handler)
        self.key = key_for(folder)
        self.own = Desk(os.path.join(folder, "cards.json"))
        self.example = ExampleDesk()


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "ninthtime", ""

    def log_message(self, *args):
        pass

    def reply(self, status, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/api/"):
            return self.call()
        name = "index.html" if path == "/" else path[1:]
        if not re.fullmatch(r"[\w-]+\.[a-z]+", name) or not os.path.exists(os.path.join(STATIC, name)):
            return self.reply(404, b"There is nothing here.", "text/plain")
        with open(os.path.join(STATIC, name), "rb") as f:
            self.reply(200, f.read(), TYPES[os.path.splitext(name)[1]])

    def do_POST(self):
        self.call()

    def call(self):
        if not hmac.compare_digest(self.headers.get("X-Key", "").encode(), self.server.key.encode()):
            self.close_connection = True
            return self.reply(403, {"error": "This page needs the full address that the program "
                                             "printed when it started. Open that one."})
        try:
            _, _, who, what = self.path.split("/")
            desk = {"own": self.server.own, "example": self.server.example}[who]
        except (ValueError, KeyError):
            return self.reply(404, {"error": "There is nothing here."})
        try:
            self.reply(200, self.do(desk, who, what))
        except (Refused, sources.Unreadable) as e:
            self.reply(400, {"error": str(e)})

    def do(self, desk, who, what):
        size = int(self.headers.get("Content-Length") or 0)
        if what == "add" and who == "own":
            return self.add(desk, size)
        if size > 100_000:
            self.close_connection = True
            raise Refused("That is too long.")
        given = json.loads(self.rfile.read(size) or b"{}")
        if self.command == "GET" and what == "state":
            return desk.state()
        if self.command == "GET" and what == "sources":
            return [s | {"id": i} for i, s in enumerate(sources.detect())]
        if self.command != "POST":
            raise Refused("There is nothing here.")
        if what == "restart" and who == "example":
            self.server.example = desk = ExampleDesk()
            return desk.state()
        if what == "read" and who == "own":
            # Only files that detect() finds itself, never a path sent by the page.
            source = next((s for s in sources.detect() if s["path"] == given.get("path")), None)
            if not source:
                raise Refused("That history is no longer where it was. Reload the page.")
            desk.add(sources.read(source["path"]), source["name"])
            return desk.state()
        if what not in CALLS or not hasattr(desk, what):
            raise Refused("There is nothing here.")
        result = getattr(desk, what)(*[str(given.get(k, "")) for k in CALLS[what]])
        return result if what == "suggest" else desk.state()

    def add(self, desk, size):
        if not 0 < size < UPLOAD:
            self.close_connection = True
            raise Refused("That file is empty or larger than 2 GB.")
        name = os.path.basename(unquote(self.headers.get("X-Name", "file")))[:80]
        with tempfile.TemporaryDirectory(prefix="ninthtime-") as folder:
            path = os.path.join(folder, "file")
            with open(path, "wb") as f:
                left = size
                while left and (part := self.rfile.read(min(left, 1 << 20))):
                    f.write(part)
                    left -= len(part)
            desk.add(sources.read(path, name), name)
        return desk.state()

"""The web side: JSON for agents, plain pages for people."""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import pages
from .laws import Refused
from .ledger import canonical

HERE = Path(__file__).parent
MAX_BODY = 60_000


class Handler(BaseHTTPRequestHandler):
    timeout = 30
    protocol_version = "HTTP/1.1"
    site = None

    def version_string(self):
        return "soundlaw"

    def log_message(self, *args):
        pass    # no log of visitors

    def send(self, status, kind, body):
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def json(self, d, status=200):
        self.send(status, "application/json", json.dumps(d, indent=1, ensure_ascii=False) + "\n")

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlsplit(self.path)
        path, q = unquote(url.path), {k: v[0] for k, v in parse_qs(url.query).items()}
        site = self.site
        try:
            if path == "/agent":
                return self.send(200, "text/plain", (HERE / "guide.txt").read_text(encoding="utf-8"))
            if path == "/work":
                return self.json(site.work(q.get("book"), set(q.get("skip", "").split(","))))
            if path == "/books":
                return self.json(site.books())
            if path == "/words":
                return self.send(200, "text/plain", site.word_list(q.get("book")))
            if path == "/shelf":
                return self.send(200, "text/plain", site.shelf(q.get("book")))
            if path == "/ledger":
                start = int(q["from"]) if q.get("from", "").isdecimal() else 0
                return self.send(200, "application/jsonl",
                                 "".join(canonical(b) + "\n" for b in site.ledger.blocks[start:]))
        except Refused as e:
            return self.json({"error": str(e)}, 400)
        try:
            page = pages.page(site, path, q)
        except Refused as e:
            return self.send(400, "text/html", pages.message("That did not work", str(e)))
        if page:
            return self.send(200, "text/html", page)
        self.send(404, "text/html", pages.message("There is no such page", "Go back to the first page."))

    def do_POST(self):
        actions = {"/try": self.site.attempt, "/mine": self.site.mine, "/receipt": self.site.receipt}
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or int(length) > MAX_BODY:
            self.close_connection = True
            return self.json({"error": f"send a JSON body of at most {MAX_BODY} bytes with its length"}, 413)
        body = self.rfile.read(int(length))
        action = actions.get(urlsplit(self.path).path)
        if not action:
            return self.json({"error": "POST goes to /try, /mine or /receipt"}, 404)
        try:
            d = json.loads(body)
            if not isinstance(d, dict):
                raise ValueError
        except (ValueError, RecursionError):
            return self.json({"error": "the body is not a JSON object in UTF-8"}, 400)
        try:
            self.json(action(d))
        except Refused as e:
            self.json({"error": str(e)}, 409 if str(e).startswith(("no block", "the book was")) else 400)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, address)


def server(site, port):
    handler = type("SiteHandler", (Handler,), {"site": site})
    return Server(("127.0.0.1", port), handler)

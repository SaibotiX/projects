"""The web side: JSON for agents, plain pages for people."""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import pages
from .compiler import Refused
from .ledger import canonical

GUIDE = Path(__file__).with_name("guide.txt")
MAX_BODY = 400_000


class Handler(BaseHTTPRequestHandler):
    timeout = 30
    protocol_version = "HTTP/1.1"
    site = None

    def version_string(self):
        return "samebytes"

    def log_message(self, *args):
        pass    # no log of visitors

    def send(self, status, kind, body, more=()):
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                         "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for name, value in more:
            self.send_header(name, value)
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

        def number(name, default, base=10):
            try:
                return int(q[name], base) if q.get(name) else default
            except ValueError:
                raise Refused(f"{name} must be a number") from None
        try:
            site.settle()
            if path == "/agent":
                return self.send(200, "text/plain", GUIDE.read_text())
            if path == "/work":
                return self.json(site.work(q.get("piece", "").lower() or None,
                                           set(q.get("skip", "").lower().split(",")),
                                           number("min", 0), number("max", 10 ** 9)))
            if path == "/code":
                return self.send(200, "text/plain", site.code(
                    q.get("piece", "").lower(), q.get("function", ""), number("from", 0, 16)) + "\n")
            if path == "/source":
                return self.send(200, "text/plain", site.source(number("block", 0)))
            if path == "/closed":
                return self.json(site.closed(q.get("name", "")[:60], number("min", 0),
                                             number("max", 10 ** 9)))
            if path == "/ledger":
                blocks = site.ledger.blocks[number("from", 0):]
                return self.send(200, "application/jsonl", "".join(canonical(b) + "\n" for b in blocks))
            if path == "/find":
                piece = site.pieces.find(q.get("address", "")[:80])
                if piece:
                    return self.send(303, "text/plain", "", [("Location", f"/program/{piece}")])
                return self.send(404, "text/html", pages.not_listed(q.get("address", "")[:80]))
            page = pages.page(site, path)
            if page:
                return self.send(200, "text/html", page)
            self.send(404, "text/html", pages.missing())
        except Refused as e:
            self.json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            self.close_connection = True

    def do_POST(self):
        action = {"/try": self.site.attempt, "/mine": self.site.mine, "/note": self.site.note,
                  "/place": self.site.place}.get(self.path)
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > MAX_BODY:
            self.close_connection = True
            return self.json({"error": f"send a JSON body of at most {MAX_BODY} bytes"}, 413)
        try:
            body = self.rfile.read(int(length))
            if not action:
                return self.json({"error": "POST goes to /try, /mine, /note or /place"}, 404)
            try:
                d = json.loads(body)
            except (ValueError, RecursionError):
                raise Refused("the body is not JSON") from None
            if not isinstance(d, dict) or not all(
                    isinstance(v, dict if k == "settings" else str) for k, v in d.items()):
                raise Refused("the body must be a JSON object; settings is an object, all else are texts")
            self.json(action(d))
        except Refused as e:
            self.json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            self.close_connection = True


def serve(site, port):
    Handler.site = site
    ThreadingHTTPServer.request_queue_size = 64
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"samebytes: http://127.0.0.1:{port}/  ({len(site.ledger.blocks) - 1} blocks)", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

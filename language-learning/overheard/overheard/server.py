"""The web door: a machine interface for agents, plain pages for people."""

import ipaddress
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from . import pages
from .ledger import Refused, canonical

GUIDE = (Path(__file__).parent / "guide.txt").read_bytes()
MAX_BODY = 8000


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "overheard", ""
    timeout = 60

    def log_message(self, *args):
        pass

    def send(self, code, kind, body):
        body = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, value, code=200):
        self.send(code, "application/json", json.dumps(value, ensure_ascii=False) + "\n")

    def visitor(self):
        """The network a request comes from: an IPv4 address, or the first 48 bits of an IPv6 one."""
        text = self.headers.get("X-Forwarded-For", "").rpartition(",")[2].strip() if self.behind_proxy else self.client_address[0]
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            return "unknown"
        return str(address) if address.version == 4 else str(ipaddress.ip_network((address, 48), strict=False))

    def do_GET(self):
        url = urlsplit(self.path)
        q, site = dict(parse_qsl(url.query, keep_blank_values=True, max_num_fields=20)), self.site
        if url.path == "/agent":
            return self.send(200, "text/plain", GUIDE)
        if url.path == "/ledger":
            start = int(q["from"]) if q.get("from", "").isdecimal() else 0
            with site.lock:
                blocks = site.ledger.blocks[start:]
            return self.send(200, "application/jsonl", "".join(canonical(b) + "\n" for b in blocks))
        with site.lock:
            page = pages.page(site, unquote(url.path), q)
        if page:
            return self.send(200, "text/html", page)
        self.send(404, "text/html", pages.message("There is no such page", "The first page knows the way."))

    do_HEAD = do_GET

    def do_POST(self):
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or int(length) > MAX_BODY:
            self.close_connection = True
            return self.json({"error": f"send a JSON body of at most {MAX_BODY} bytes with its length"}, 413)
        body, site = self.rfile.read(int(length)), self.site
        action = {"/work": site.work, "/say": site.say, "/check": site.check, "/heard": site.heard, "/leave": site.leave,
                  "/key": site.bind}.get(urlsplit(self.path).path)
        if not action:
            return self.json({"error": "POST goes to /work, /check, /say, /leave, /heard or /key"}, 404)
        try:
            d = json.loads(body)
            if not isinstance(d, dict):
                raise ValueError
        except (ValueError, RecursionError):
            return self.json({"error": "the body is not a JSON object in UTF-8"}, 400)
        try:
            self.json(action(d, self.visitor()))
        except Refused as e:
            self.json({"error": str(e)}, 400)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, address)


def server(site, port, behind_proxy=False):
    return Server(("127.0.0.1", port), type("SiteHandler", (Handler,), {"site": site, "behind_proxy": behind_proxy}))

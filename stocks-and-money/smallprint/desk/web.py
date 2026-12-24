"""The website: static pages, the companies' registers, the search, and the desk for tickets.

No request is written down: not the word somebody looks for, not the company they open.
"""

import io
import json
import re
import threading
import time
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import segno

from .monero import PICO, MoneroError

HERE = Path(__file__).resolve().parents[1]
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".woff2": "font/woff2", ".svg": "image/svg+xml"}
SAFE = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
                               "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
                               "frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache",
}


def coins(pico: int) -> str:
    return format((Decimal(pico) / PICO).normalize(), "f")


class Site:
    """till is None without the practice chain; then the open companies and the search still work."""

    def __init__(self, search, price: int):
        self.search, self.price = search, price
        self.tickets = self.chain = None
        self.companies = {entry["slug"]: entry for entry in json.loads((HERE / "library/catalogue.json").read_text())}
        self.searching = threading.Semaphore(2)
        self.issued: list[float] = []
        self.lock = threading.Lock()

    def may_issue(self) -> bool:
        """At most 30 new tickets a minute, so that nobody fills the wallet with empty addresses."""
        with self.lock:
            now = time.monotonic()
            self.issued = [then for then in self.issued if now - then < 60]
            if len(self.issued) >= 30:
                return False
            self.issued.append(now)
            return True


class Handler(BaseHTTPRequestHandler):
    site: Site
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "register", ""
    timeout = 60

    def log_message(self, *_):
        pass

    def do_GET(self):
        self._answer(self._get)

    def do_POST(self):
        self._answer(self._post)

    def _answer(self, work):
        try:
            if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
                return self._json(421, {"error": "This register answers on 127.0.0.1 only."})
            work()
        except MoneroError as error:
            print(f"Monero: {error}", flush=True)
            self._json(503, {"error": "The desk cannot look at the coins right now. Try again in a minute; nothing is lost."})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def _get(self):
        address = urlsplit(self.path)
        path = address.path
        if path == "/api/desk":
            return self._json(200, {"price": coins(self.site.price), "open": self.site.tickets is not None})
        if path == "/api/search":
            phrase = parse_qs(address.query).get("q", [""])[0][:80]
            with self.site.searching:
                return self._json(200, self.site.search.look(phrase))
        if path == "/api/ticket":
            ticket = self._ticket()
            if not ticket:
                return self._json(404, {"error": "This ticket is not known here. Compare it with your slip, letter by letter."})
            picture = io.BytesIO()
            segno.make("monero:" + ticket["address"], error="m").save(picture, kind="svg", scale=4, border=2)
            return self._json(200, {
                "address": ticket["address"], "until": ticket["until"], "valid": ticket["until"] > time.time(),
                **{name: coins(ticket[name]) for name in ("paid", "arriving", "held")},
                "square": picture.getvalue().decode()})
        company = re.fullmatch(r"/api/company/([a-z0-9]{1,30})", path)
        if company:
            entry = self.site.companies.get(company[1])
            if not entry:
                return self._json(404, {"error": "This company is not in the register."})
            if not entry["free"]:
                ticket = self._ticket()
                if not ticket or ticket["until"] <= time.time():
                    return self._json(402, {"error": "This company needs a valid ticket."})
            return self._send(200, "application/json", (HERE / "library/companies" / f"{company[1]}.json.gz").read_bytes(), True)
        if path in ("/library/catalogue.json", "/library/notices.json"):
            return self._send(200, "application/json", (HERE / path[1:]).read_bytes())
        name = "index.html" if path == "/" else path[1:]
        if re.fullmatch(r"(fonts/)?[\w-]+\.(html|js|css|woff2|svg)", name) and (HERE / "web" / name).is_file():
            return self._send(200, TYPES[Path(name).suffix], (HERE / "web" / name).read_bytes())
        self._json(404, {"error": "There is no such page."})

    def _post(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 <= length <= 1000 or self.headers.get("Content-Type") != "application/json":
            self.close_connection = True
            return self._json(400, {"error": "The desk did not understand this."})
        body = self.rfile.read(length)
        if self.path == "/api/ticket":
            if not self.site.tickets:
                return self._json(503, {"error": "The desk for tickets is still opening. Try again in half a minute."})
            if not self.site.may_issue():
                return self._json(429, {"error": "Too many people at the desk. Try again in a minute."})
            return self._json(200, {"code": self.site.tickets.issue()})
        if self.path == "/api/practice/pay":
            ticket = self._ticket()
            if not ticket:
                return self._json(404, {"error": "This ticket is not known here."})
            try:
                amount = int(Decimal(str(json.loads(body)["amount"])) * PICO)
            except (ValueError, KeyError, TypeError, InvalidOperation, OverflowError):
                amount = 0
            if not 10**6 <= amount <= 5 * PICO:
                return self._json(400, {"error": "Type an amount between 0.000001 and 5."})
            self.site.chain.pay(ticket["address"], amount)
            return self._json(200, {"paid": coins(amount)})
        self._json(404, {"error": "There is no such page."})

    def _ticket(self) -> dict | None:
        kind, _, code = self.headers.get("Authorization", "").partition(" ")
        if kind != "Ticket" or not code:
            return None
        if not self.site.tickets:
            raise MoneroError("the practice chain is not up yet")
        return self.site.tickets.look(code)

    def _json(self, status: int, data: dict):
        self._send(status, "application/json", json.dumps(data).encode())

    def _send(self, status: int, kind: str, content: bytes, packed: bool = False):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        if packed:
            self.send_header("Content-Encoding", "gzip")
        for name, value in SAFE.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)


def serve(site: Site, port: int) -> ThreadingHTTPServer:
    handler = type("RegisterHandler", (Handler,), {"site": site})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    return server

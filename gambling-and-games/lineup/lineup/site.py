"""The website: files, and a small JSON interface that the pages use."""

import base64
import io
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import segno

from .court import JURY, Refused
from .till import MoneyError

WEB = Path(__file__).resolve().parent.parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json", ".ttf": "font/ttf", ".txt": "text/plain; charset=utf-8", ".svg": "image/svg+xml"}
LARGEST = 600_000


def square(address):
    out = io.BytesIO()
    segno.make(f"monero:{address}", error="m").save(out, kind="svg", scale=4, border=2)
    return "data:image/svg+xml;base64," + base64.b64encode(out.getvalue()).decode()


class Site:
    def __init__(self, court, till):
        self.court, self.till = court, till

    def answer(self, what, a):
        court, till, ticket = self.court, self.till, a.get("ticket")
        if what == "new":
            return {"id": court.new(a.get("sheet"), a.get("seal"), a.get("key"))}
        if what == "view":
            return court.view(str(a.get("id")), a.get("key"))
        if what == "look":
            court.look(str(a.get("id")), a.get("voter"), a.get("pick"))
            return {}
        if what == "jury":
            court.call_jury(str(a.get("id")), str(a.get("key")), ticket)
            return self._purse(ticket)
        if what == "open":
            return court.open(str(a.get("id")), str(a.get("key")), a.get("at"), a.get("salt"))
        if what == "bench":
            return {**court.next_sheet(ticket), **court.eyes(ticket)}
        if what == "judge":
            return {**court.judge(ticket, a.get("pick")), **{"now": court.eyes(ticket)}}
        if what == "address":
            till.address(ticket)
        elif what == "practice-pay" and court.practice:
            till.from_purse(ticket)
        elif what == "leave":
            till.leave(ticket, a.get("address"))
        elif what != "purse":
            raise Refused("There is nothing here by that name.")
        return self._purse(ticket)

    def _purse(self, ticket):
        view = {**self.court.eyes(ticket), **self.till.view(ticket), "jury": JURY, "practice": self.court.practice}
        return {**view, "square": square(view["address"]) if view["address"] else None}


def handler(site):
    class Door(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 60

        def version_string(self):
            return "lineup"

        def log_message(self, *_):
            pass  # nobody's visits are written down

        def _send(self, status, kind, body, keep="no-store"):
            self.send_response(status)
            for name, value in {"Content-Type": kind, "Content-Length": len(body), "Cache-Control": keep,
                                "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'",
                                "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"}.items():
                self.send_header(name, str(value))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_GET(self):
            name = self.path.split("?")[0].lstrip("/") or "index.html"
            path = WEB / name
            if "/" in name or path.suffix not in TYPES or not path.is_file():
                return self._send(404, TYPES[".txt"], b"There is no such page. The Line-Up starts at /")
            self._send(200, TYPES[path.suffix], path.read_bytes(), "max-age=86400" if path.suffix == ".ttf" else "no-cache")

        do_HEAD = do_GET

        def do_POST(self):
            size = self.headers.get("Content-Length", "")
            if not size.isdigit() or int(size) > LARGEST:
                self.close_connection = True
                return self._send(413, TYPES[".txt"], b"Too large.")
            body = self.rfile.read(int(size))
            origin = self.headers.get("Origin")
            if self.headers.get("Content-Type") != "application/json" or (
                    origin and origin.split("://")[-1] != self.headers.get("Host")):
                return self._send(403, TYPES[".txt"], b"Only the pages of The Line-Up may ask this.")
            try:
                asked = json.loads(body)
                if not isinstance(asked, dict):
                    raise ValueError
                status, said = 200, site.answer(self.path.removeprefix("/api/"), asked)
            except ValueError:
                status, said = 400, {"error": "This could not be read."}
            except Refused as why:
                status, said = 400, {"error": str(why)}
            except MoneyError as why:
                status, said = 503, {"error": f"The till is stuck: {why}. Please try again in a minute."}
            self._send(status, TYPES[".json"], json.dumps(said).encode())

    return Door


def serve(site, port):
    class Server(ThreadingHTTPServer):
        daemon_threads = True
    return Server(("127.0.0.1", port), handler(site))

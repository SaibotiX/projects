"""The website. It serves the pages and answers the phones; what a phone may know is decided in table.py."""

import io
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import segno

from . import casting
from .table import Trouble
from .till import MoneyError, PRICE

WEB = Path(__file__).parent / "web"
KINDS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".woff2": "font/woff2", ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8"}
WAIT, BODY, GUESSES = 25, 2_000_000, 40  # seconds a phone waits for news; bytes; wrong table names a minute


class Site:
    def __init__(self, tables, port, address="127.0.0.1"):
        self.tables, self.money, self.practice = tables, "closed", None
        self._wrong, self._lock = [], threading.Lock()
        self.sample = self._make_sample()
        self.server = ThreadingHTTPServer((address, port), type("Answer", (Answer,), {"site": self}))
        self.server.daemon_threads = True

    def _make_sample(self):
        """The first lines of the tea party for three phones, one of them held by a child, for the front page."""
        story = self.tables.library.stories["tea"]
        seats = [{"id": "a", "level": casting.ANY}, {"id": "b", "level": casting.ANY}, {"id": "c", "level": casting.FIRST}]
        sheet, _ = casting.cast(story["cut"], seats, seed=4)
        first = next(n for n, p in enumerate(sheet) if p["seat"] == "c")
        return [{"seat": p["seat"], "text": p["text"], "who": story["people"][p["who"]] if p["who"] else None,
                 "cue": casting.cue(p["text"])} for p in sheet[max(0, first - 4):first + 5]]

    def find(self, code):
        """The table of that name. Guessing names is slowed down."""
        table = self.tables.find(code)
        if table:
            return table
        with self._lock:
            now = time.monotonic()
            self._wrong = [t for t in self._wrong if now - t < 60] + [now]
            if len(self._wrong) > GUESSES:
                raise Trouble("Too many wrong table names were tried. Wait a minute.")
        raise LookupError("There is no table of this name. A table that nobody paid for is cleared after a day. "
                          "Check the name, or lay a new table.")


class Answer(BaseHTTPRequestHandler):
    site, protocol_version, server_version, sys_version = None, "HTTP/1.1", "AllEars", ""
    timeout = 70

    def log_message(self, *_):
        pass  # no visitors are written down

    def _send(self, body, kind="application/json; charset=utf-8", status=200, keep=False):
        body = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode()
        self.send_response(status)
        for name, value in {"Content-Type": kind, "Content-Length": len(body), "Cache-Control": "max-age=86400" if keep else "no-store",
                            "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self'; "
                                                       "font-src 'self'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'",
                            "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff"}.items():
            self.send_header(name, str(value))
        self.end_headers()
        self.wfile.write(body)

    def _guard(self, work):
        try:
            work()
        except Trouble as trouble:
            self._send({"trouble": str(trouble)}, status=400)
        except LookupError as missing:
            self._send({"missing": str(missing)}, status=404)
        except MoneyError as error:
            self._send({"trouble": f"The practice money says: {error}"}, status=400)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True

    def do_GET(self):
        self._guard(self._get)

    def do_POST(self):
        self._guard(self._post)

    def _file(self, name, keep=False):
        path = WEB / name
        if not re.fullmatch(r"[\w-]+\.\w+", name) or not path.is_file():
            raise LookupError("There is no such page.")
        self._send(path.read_bytes(), KINDS.get(path.suffix, "application/octet-stream"), keep=keep)

    def _get(self):
        url = urlsplit(self.path)
        path, asked, tables = url.path, parse_qs(url.query), self.site.tables
        if path == "/":
            return self._file("index.html")
        if path == "/about":
            return self._file("about.html")
        if re.fullmatch(r"/t/[a-z]+-[a-z]+-[a-z]+-\d\d", path):
            return self._file("table.html")
        if path.startswith("/web/"):
            return self._file(path[5:], keep=path.endswith(".woff2"))
        if path == "/api/shelf":
            return self._send({"stories": tables.library.shelf(), "sample": self.site.sample})
        if found := re.fullmatch(r"/api/t/([a-z\d-]+)(/\w+)?", path):
            code, what, phone = found[1], found[2], self.headers.get("X-Phone", "")
            if what == "/qr":
                return self._qr(f"http://{self.headers.get('Host', '')}/t/{code}")
            table = self.site.find(code)
            if what == "/book":
                return self._send(table.book(phone))
            if what == "/till":
                return self._send({**tables.account(code), "till": self.site.money})
            if what == "/payqr":
                address = tables.account(code)["address"]
                if not address:
                    raise LookupError("This table has no address yet.")
                return self._qr(f"monero:{address}?tx_amount={PRICE / 10**12:g}")
            if what is None:
                since = int(asked.get("since", ["0"])[0]) if asked.get("since", ["0"])[0].isdigit() else 0
                with table.turned:
                    table.turned.wait_for(lambda: table.state["version"] != since, WAIT)
                    view = {"version": since} if table.state["version"] == since else table.view(phone)
                return self._send(view)
        raise LookupError("There is no such page.")

    def _qr(self, text):
        out = io.BytesIO()
        segno.make(text, error="m").save(out, kind="svg", scale=5, border=3, dark="#1d1a16", light="#fffdf6")
        self._send(out.getvalue(), KINDS[".svg"])

    def _post(self):
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or int(size) > BODY:
            self.close_connection = True
            raise Trouble("That is too much text for one table.")
        body = self.rfile.read(int(size))
        origin = self.headers.get("Origin")
        if self.headers.get("Content-Type") != "application/json" or (origin and urlsplit(origin).netloc != self.headers.get("Host")):
            raise Trouble("Only the pages of this site can do that.")
        try:
            asked = json.loads(body)
        except ValueError:
            asked = None
        if not isinstance(asked, dict):
            raise Trouble("This could not be read. Load the page again.")
        if self.path == "/api/open":
            return self._send({"code": self.site.tables.open(asked.get("story"))})
        found = re.fullmatch(r"/api/t/([a-z\d-]+)/(\w+)", self.path)
        phone = self.headers.get("X-Phone", "")
        if not found or not re.fullmatch(r"[\w-]{16,64}", phone):
            raise Trouble("Load the page again.")
        table = self.site.find(found[1])
        if found[2] == "address":
            self.site.tables.want_address(found[1])
        elif found[2] == "practice":
            self._practice(found[1], asked)
        else:
            return self._send(table.act(phone, found[2], asked) or {})
        self._send({})

    def _practice(self, code, asked):
        address = self.site.tables.account(code)["address"]
        if not self.site.practice or not address:
            raise Trouble("The practice money is not ready yet. Try again in a moment.")
        self.site.practice(address, PRICE if asked.get("all") else PRICE // 4)

"""The page and its few calls, for this machine only."""

import io
import json
import mimetypes
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import segno

from . import games
from .games import Refused
from .monero import MoneroError

STATIC = Path(__file__).parent / "static"
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
    "font-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
}


def _paper_text(paper: dict) -> bytes:
    return (f"THE PAPER OF THE JAR \"{paper['name']}\"\n\n"
            f"The jar opens on {paper['date']}. Normally the program does that. If this computer is\n"
            "gone, any computer with the program can open the jar with this file, from that day on:\n\n"
            "    python3 open_jar.py <this file>\n\n"
            "Before that day the file opens nothing. Keep a copy somewhere else, such as a USB stick.\n"
            "Whoever has it can see what is in the jar, and can open it once the day has come.\n\n"
            "----- do not change anything below -----\n"
            + json.dumps(paper, indent=1) + "\n").encode()


def serve(book, port: int) -> ThreadingHTTPServer:
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    calls = {
        "jar": lambda a: book.new_jar(a.get("name", ""), a.get("date", ""), bool(a.get("friend"))),
        "paper": lambda a: book.paper_kept(a.get("id", "")),
        "open": lambda a: book.open_jar(a.get("id", ""), a.get("slip")),
        "night": lambda a: book.start_night(a.get("jar", ""), a.get("amount", 0)),
        "cancel": lambda a: book.cancel(),
        "cut": lambda a: book.cut(a.get("word", "")),
        "spin": lambda a: book.spin(a.get("bets")),
        "deal": lambda a: book.deal(a.get("stake")),
        "move": lambda a: book.move(a.get("move")),
        "close": lambda a: book.close(),
        "limits": lambda a: book.set_limits(a),
        "home": lambda a: book.set_home(a.get("address", "")),
        "pay": lambda a: book.pay_from_pocket(),
        "jump": lambda a: book.jump(a.get("to", "tomorrow")),
    }

    class Page(BaseHTTPRequestHandler):
        server_version, sys_version = "housewins", ""

        def log_message(self, *_):
            pass

        def _answer(self, status: int, body: bytes, kind: str, **extra) -> None:
            self.send_response(status)
            for name, value in {**HEADERS, **extra}.items():
                self.send_header(name.replace("_", "-"), value)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, what) -> None:
            self._answer(status, json.dumps(what).encode(), "application/json")

        def do_GET(self):
            # The host is checked so that no web page elsewhere can point its own name at this port.
            if self.headers.get("Host") not in hosts:
                return self._json(403, {"error": "Open this page as http://127.0.0.1."})
            path = self.path.split("?")[0]
            try:
                if path == "/api/state":
                    return self._json(200, book.state())
                if match := re.fullmatch(r"/paper/([0-9a-f]{8})", path):
                    return self._answer(200, _paper_text(book.paper(match[1])),
                                        "text/plain; charset=utf-8", Content_Disposition=
                                        f'attachment; filename="jar-{match[1]}.txt"')
                if match := re.fullmatch(r"/api/record/(\d{1,6})", path):
                    record = book.record(int(match[1]))
                    return self._json(200, {"wrong": games.check_evening(record), "record": record})
                if match := re.fullmatch(r"/qr/([0-9A-Za-z]{90,110})\.svg", path):
                    out = io.BytesIO()
                    segno.make("monero:" + match[1], error="m").save(
                        out, kind="svg", scale=4, border=2, dark="#1d2440", light="#fffaf0")
                    return self._answer(200, out.getvalue(), "image/svg+xml")
            except Refused as why:
                return self._json(404, {"error": str(why)})
            file = STATIC / ("index.html" if path == "/" else path.removeprefix("/"))
            if ".." in path or not file.is_file():
                return self._json(404, {"error": "There is nothing here."})
            kind = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            self._answer(200, file.read_bytes(), kind)

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(min(size, 20000))
            # A form on another site cannot send this content type without asking first.
            if self.headers.get("Host") not in hosts \
                    or self.headers.get("Content-Type") != "application/json":
                return self._json(403, {"error": "This call did not come from the page."})
            call = calls.get(self.path.removeprefix("/api/"))
            try:
                asked = json.loads(body)
                if not call or not isinstance(asked, dict):
                    raise ValueError
                self._json(200, call(asked) or {})
            except Refused as why:
                self._json(409, {"error": str(why)})
            except MoneroError as why:
                self._json(502, {"error": f"The money part did not answer: {why}. Nothing was "
                                          "lost; try again in a moment."})
            except ValueError:
                self._json(400, {"error": "The page and the program do not match. Reload it."})

    server = ThreadingHTTPServer(("127.0.0.1", port), Page)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server

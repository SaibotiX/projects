"""HTTP: the pages of web/ and one JSON call for each thing a caller can do."""

import json
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import practice
from .numbers import COUNTRIES
from .words import Refused

WEB = Path(__file__).resolve().parent.parent / "web"
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/familjen.ttf": ("familjen.ttf", "font/ttf"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
}
JOINS_AN_HOUR = 30
CALLS_A_MINUTE = 240


class Limits:
    """Counts per address, in memory only, so that no address is ever written down."""

    def __init__(self):
        self.seen = defaultdict(deque)

    def check(self, key, count, seconds):
        now = time.monotonic()
        if len(self.seen) > 20000:
            self.seen.clear()
        times = self.seen[key]
        while times and times[0] < now - seconds:
            times.popleft()
        if len(times) >= count:
            raise Refused("Too much at once from your connection. Try again in a while.")
        times.append(now)


def serve(hotline, port, behind_proxy=False):
    lock, limits = threading.Lock(), Limits()

    def text(body, key):
        value = body.get(key, "")
        if not isinstance(value, str):
            raise Refused("Something in that request is not text.")
        return value

    def number(body, key):
        value = body.get(key)
        if type(value) is not int:
            raise Refused("Something in that request is missing.")
        return value

    def room(body):
        token = text(body, "token")
        me, line = hotline.who(token)
        played = practice.play(hotline, token) if line["speed"] != 1 else None
        return {**hotline.room(token), "practice": played}

    def start_practice(body):
        hour = body.get("hour")
        return practice.start(hotline, hour if type(hour) is int else None)

    def then_room(act):
        def call(body):
            act(text(body, "token"), body)
            return room(body)
        return call

    calls = {
        "join": lambda b: hotline.join(text(b, "country"), text(b, "number"), text(b, "company"),
                                       b.get("already", 0), b.get("hour")),
        "practice": start_practice,
        "room": room,
        "say": then_room(lambda t, b: hotline.say(t, text(b, "text"))),
        "ask": then_room(lambda t, b: hotline.ask(t, text(b, "text"))),
        "want": then_room(lambda t, b: hotline.want(t, number(b, "id"))),
        "pickup": then_room(lambda t, b: hotline.pick_up(t)),
        "back": then_room(lambda t, b: hotline.back_to_waiting(t)),
        "answer": then_room(lambda t, b: hotline.answer(t, number(b, "id"), text(b, "text"))),
        "heard": then_room(lambda t, b: hotline.heard(t, number(b, "id"), b.get("same"))),
        "finish": then_room(lambda t, b: hotline.finish(
            t, b.get("settled_by"), b.get("minutes"), text(b, "keys"))),
        "report": then_room(lambda t, b: hotline.report(t, text(b, "kind"), number(b, "id"))),
        "later": lambda b: hotline.later([t for t in text(b, "tokens").split() if t]),
        "countries": lambda b: sorted(([k, v[0]] for k, v in COUNTRIES.items()), key=lambda c: c[1]),
    }

    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version = "web", ""
        protocol_version = "HTTP/1.1"
        timeout = 30

        def log_message(self, *_):
            """No record of who came."""

        def reply(self, status, body, kind):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store" if kind.startswith("application") else "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' "
                             "'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(body)

        def json(self, status, value):
            self.reply(status, json.dumps(value).encode(), "application/json")

        def do_GET(self):
            name, kind = FILES.get(self.path.split("?")[0], (None, None))
            if not name:
                return self.reply(404, b"There is nothing here. The front page is at /", "text/plain")
            self.reply(200, (WEB / name).read_bytes(), kind)

        def do_POST(self):
            size = self.headers.get("Content-Length", "")
            if not size.isdigit() or int(size) > 10000:
                self.close_connection = True
                return self.json(413, {"error": "That is too much at once."})
            raw = self.rfile.read(int(size))
            # A page of another site can send neither this content type nor its own origin unnoticed.
            if self.headers.get("Content-Type") != "application/json":
                return self.json(415, {"error": "This address is for the page itself."})
            address = self.client_address[0]
            if behind_proxy:
                address = self.headers.get("X-Forwarded-For", address).split(",")[-1].strip()
            name = self.path.removeprefix("/api/")
            try:
                body = json.loads(raw)
                if name not in calls or not isinstance(body, dict):
                    return self.json(404, {"error": "There is nothing here."})
                with lock:
                    limits.check(("any", address), CALLS_A_MINUTE, 60)
                    if name in ("join", "practice"):
                        limits.check((name, address), JOINS_AN_HOUR, 3600)
                    result = calls[name](body)
            except Refused as refusal:
                return self.json(400, {"error": str(refusal)})
            except ValueError:
                return self.json(400, {"error": "That request could not be read."})
            self.json(200, result)

    def housekeeping():
        while True:
            with lock:
                hotline.tidy()
                practice.tidy(hotline)
            time.sleep(3600)

    threading.Thread(target=housekeeping, daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server

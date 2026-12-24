#!/usr/bin/env python3
"""Say When: serves the page, and passes on between two phones who holds and who has let go."""

import argparse
import json
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = Path(__file__).resolve().parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}
FILES = {"/" + f.name: f for f in WEB.iterdir() if f.suffix in TYPES} | {"/": WEB / "index.html"}
HEADERS = {"Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                      "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
           "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"}
LONGEST_POUR, LONGEST_ANSWER = 45, 6   # seconds; then the other phone counts as gone
ROOM_LIFE, MOST_ROOMS = 24 * 3600, 2000


class Refused(Exception):
    pass


class Room:
    """Two seats. A mark is a plain count; what is counted never reaches the site."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.changed = clock, threading.Condition()
        self.seats, self.lines = [], {}
        self.held, self.said = [False, False], {}
        self.phase, self.round, self.result, self.version = "wait", 0, None, 0
        self.since = self.used = clock()

    def seat(self, me):
        if me not in self.seats:
            if len(self.seats) < 2:
                self.seats.append(me)
            else:                      # a seat whose phone is gone may be taken by the next one
                away = [i for i in (0, 1) if self.seats[i] not in self.lines]
                if not away:
                    raise Refused("two are already here")
                self.seats[away[0]] = me
        return self.seats.index(me)

    def view(self, me):
        """What one seat may know. It never holds a mark that did not become the result."""
        here = [len(self.seats) > i and self.seats[i] in self.lines for i in (0, 1)]
        return {"seat": self.seats.index(me), "here": here, "held": list(self.held),
                "phase": self.phase, "round": self.round, "result": self.result}

    def _turn(self, phase, result=None):
        self.phase, self.result, self.since = phase, result, self.clock()
        if phase in ("wait", "done"):
            self.held, self.said = [False, False], {}

    def _tell(self):
        self.used = self.clock()
        self.version += 1
        self.changed.notify_all()

    def do(self, me, what, round_=None, mark=None):
        with self.changed:
            if me not in self.seats:
                raise Refused("no seat")
            i, pouring = self.seats.index(me), self.phase in ("pour", "stop")
            if what == "hold" and not pouring:
                self.held[i] = True
                if all(self.held):
                    self.round += 1
                    self._turn("pour")
            elif what == "free" and not pouring:
                self.held[i] = False
            elif what == "said" and pouring and round_ == self.round and i not in self.said:
                if mark is None and self.phase == "pour":
                    raise Refused("nobody has let go yet")
                self.said[i], self.held[i] = mark, False
                if len(self.said) == 1:
                    self._turn("stop")
                else:
                    marks = [m for m in self.said.values() if m is not None]
                    self._turn("wait") if min(marks) < 0 else self._turn("done", min(marks))
            self._tell()

    def arrive(self, me, line):
        with self.changed:
            self.seat(me)
            self.lines[me] = line
            self._tell()

    def gone(self, me, line):
        with self.changed:
            if self.lines.get(me) is line:
                del self.lines[me]
                self.held[self.seats.index(me)] = False
                if self.phase in ("pour", "stop"):
                    self._turn("wait")
                self._tell()

    def look(self):
        """Puts the jug back when a phone has fallen silent in the middle of a pour."""
        with self.changed:
            limit = {"pour": LONGEST_POUR, "stop": LONGEST_ANSWER}.get(self.phase)
            if limit and self.clock() - self.since > limit:
                self._turn("wait")
                self._tell()


class Site(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address):
        super().__init__(address, Handler)
        self.rooms, self.lock = {}, threading.Lock()

    def new_room(self):
        with self.lock:
            now = time.monotonic()
            for name in [n for n, r in self.rooms.items() if now - r.used > ROOM_LIFE and not r.lines]:
                del self.rooms[name]
            if len(self.rooms) >= MOST_ROOMS:
                raise Refused("full")
            name = secrets.token_urlsafe(16)
            self.rooms[name] = Room()
            return name


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "saywhen", ""
    timeout = 60

    def log_message(self, *_):
        pass

    def answer(self, status, body, kind="application/json"):
        self.send_response(status)
        for name, value in HEADERS.items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def room(self, path):
        return self.server.rooms.get(path[6:]) if path.startswith("/room/") else None

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path in FILES:
            return self.answer(200, FILES[path].read_bytes(), TYPES[FILES[path].suffix])
        room, me = self.room(path), re.fullmatch(r"me=([0-9a-f]{32})", query)
        if not room or not me:
            return self.answer(404, b"There is nothing here.", "text/plain")
        self.listen(room, me[1])

    def listen(self, room, me):
        line = object()
        try:
            room.arrive(me, line)
        except Refused:
            return self.answer(409, b"{}")
        try:
            self.send_response(200)
            for name, value in (HEADERS | {"Content-Type": "text/event-stream"}).items():
                self.send_header(name, value)
            self.end_headers()
            seen = -1
            while room.lines.get(me) is line:
                with room.changed:
                    if room.version == seen:
                        room.changed.wait(3)
                    new = room.version != seen
                    seen, state = room.version, json.dumps(room.view(me))
                self.wfile.write(f"data: {state}\n\n".encode() if new else b": still here\n\n")
                room.look()
        except OSError:
            pass
        finally:
            room.gone(me, line)
            self.close_connection = True

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 <= size <= 300:
                return self.answer(413, b"{}")
            said = json.loads(self.rfile.read(size))
            if self.path == "/room":
                return self.answer(200, json.dumps({"room": self.server.new_room()}).encode())
            room = self.room(self.path)
            if not room:
                return self.answer(404, b"{}")
            mark = said.get("mark")
            if mark is not None and (type(mark) is not int or not -1 <= mark <= 1000):
                raise ValueError
            room.do(said.get("me"), said.get("do"), said.get("round"), mark)
            self.answer(200, b"{}")
        except Refused:
            self.answer(409, b"{}")
        except (ValueError, AttributeError):
            self.answer(400, b"{}")


def main():
    options = argparse.ArgumentParser(description="Say When")
    options.add_argument("--port", type=int, default=30550)
    options.add_argument("--host", default="127.0.0.1", help="0.0.0.0 lets phones in your own wifi in")
    chosen = options.parse_args()
    try:
        site = Site((chosen.host, chosen.port))
    except OSError as error:
        raise SystemExit(f"Port {chosen.port} cannot be used ({error.strerror}). Try --port {chosen.port + 1}.")
    print(f"Say When: http://127.0.0.1:{chosen.port}    Ctrl+C stops it", flush=True)
    try:
        site.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()

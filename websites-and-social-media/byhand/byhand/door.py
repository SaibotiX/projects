"""The visitors' door: takes real connections, finds the desk they belong to and holds the line."""

import itertools
import queue
import socket
import threading
import time
from urllib.parse import parse_qs, quote

from . import pages, wire
from .desk import OWN, Exchange

PRACTICE_PATIENCE = 290  # seconds a practice line is held; Firefox itself gives up after 300
HOUSE_PATIENCE = 120
HELD_AT_MOST = 30  # lines one desk may hold
LINES_AT_MOST = 400
LINES = itertools.count(1)
PORTER = ("/favicon.ico", "/robots.txt", "/apple-touch-icon")  # asked by programs, so no bell rings in a house


class Door:
    def __init__(self, desks, base, is_open):
        """is_open(desk): is this house paid for right now?"""
        self._desks, self._base, self._is_open = desks, base, is_open
        self._room = threading.BoundedSemaphore(LINES_AT_MOST)

    def listen(self, port):
        server = _listener(port)
        threading.Thread(target=self._accept, args=(server, None, OWN), daemon=True).start()
        return server

    def side_door(self, desk, who, ports):
        """A door of its own for one computer guest, so that no guest has to say in its request who it is."""
        for port in ports:
            try:
                server = _listener(port)
            except OSError:
                continue
            threading.Thread(target=self._accept, args=(server, desk, who), daemon=True).start()
            return server, port
        raise OSError("all side doors are taken; try again in a minute")

    def _accept(self, server, desk, who):
        while True:
            try:
                sock, peer = server.accept()
            except OSError:
                return
            if not self._room.acquire(blocking=False):
                sock.close()
                continue
            threading.Thread(target=self._serve, args=(sock, peer[0], desk, who), daemon=True).start()

    def _serve(self, sock, peer, desk, who):
        line, number = wire.Line(sock), next(LINES)
        try:
            while self._one(line, number, peer, desk, who):
                pass
        except OSError:
            pass
        finally:
            line.close()
            self._room.release()

    def _one(self, line, number, peer, side_desk, who):
        """Serves one request; True if the line stays up for another."""
        try:
            request = self._slow_read(line, number, side_desk, who) if side_desk else line.read(20)
        except wire.BadRequest as error:
            line.send(pages.notice(f"{error.status} Refused", "That request cannot be taken", str(error)))
            return False
        if not request:
            return False
        desk = side_desk or self._desk_of(request, peer, line)
        if not desk:
            return False
        page = desk.page(request.target) if request.method in ("GET", "HEAD") else None
        if page:
            return self._kept(line, number, desk, who, request, page)
        if not desk.practice and not side_desk and not self._rang(line, desk, request):
            return True
        if len(desk.waiting()) >= HELD_AT_MOST:
            line.send(pages.notice("503 Busy", "Too many people at the door", "Please try again in a minute."))
            return False
        return self._hold(line, number, desk, who, request)

    @staticmethod
    def _slow_read(line, number, desk, who):
        """Waits long and shows an unfinished letter as it grows, so that the desk can hang up on a guest
        who never comes to the end."""
        partial = Exchange(who, number, wire.Request(b"", "…", "…"), "arriving")

        def arriving(data):
            if partial.request.raw != data:
                partial.request.raw = data
                if partial not in desk.history:
                    desk.arrive(partial)
                desk.bump()

        end = time.monotonic() + PRACTICE_PATIENCE
        outcome = "silent"
        try:
            while time.monotonic() < end:
                request = line.read(0.5, arriving)
                if request:
                    outcome = "whole"
                    return request
                if not partial.inbox.empty():
                    outcome = "done"
                    return None
                if line.left():
                    outcome = "gone"
                    return None
            return None
        finally:
            if partial in desk.history:
                if outcome == "whole":
                    desk.withdraw(partial)
                else:
                    desk.end(partial, outcome)

    def _desk_of(self, request, peer, line):
        host = request.get("Host").split(":")[0].lower()
        name, _, rest = host.partition(".")
        desk = self._desks.by_name(name) if rest in (self._base, "house." + self._base) else None
        if not desk or desk.practice != (rest == self._base):
            line.send(pages.notice("404 Not Found", "No house by that name", "Check the address for a slip."))
        elif desk.practice and peer not in desk.watchers:
            line.send(pages.notice("503 Service Unavailable", "The practice desk is closed",
                                   "It answers only while its desk is open in a browser."))
        elif not desk.practice and not self._is_open(desk):
            line.send(pages.notice("503 Service Unavailable", "This house is closed",
                                   "Its owner has closed it for now. What was written here is not lost."))
        else:
            return desk
        return None

    def _rang(self, line, desk, request):
        """In a house only somebody who pressed the button reaches the desk; programs that wander the
        internet do not press buttons. True if the letter may go on."""
        if request.path == "/.ask":
            question = parse_qs(request.target.partition("?")[2]).get("q", [""])[0]
            self._send_to(line, pages.target_of(question))
        elif request.path == "/.ring" and request.method == "POST":
            to = parse_qs(request.body.decode("utf-8", "replace")).get("to", ["/"])[0]
            safe = quote(to, safe="/%?=&-_~.") if to.startswith("/") and not to.startswith("//") else "/"
            self._send_to(line, safe, "Set-Cookie: rang=yes; Path=/; Max-Age=3600; HttpOnly; SameSite=Lax")
        elif request.path.startswith(PORTER + ("/.",)):
            line.send(pages.notice("404 Not Found", "Nothing here", "There is no such file.").replace(
                b"Connection: close\r\n", b""))
        elif "rang=yes" in request.get("Cookie"):
            return True
        else:
            answer = pages.unasked(request.target)
            line.send(answer.partition(b"\r\n\r\n")[0] + b"\r\n\r\n" if request.method == "HEAD" else answer)
        return False

    @staticmethod
    def _send_to(line, where, *headers):
        line.send("\r\n".join(["HTTP/1.1 303 See Other", f"Location: {where}", "Content-Length: 0", *headers,
                               "\r\n"]).encode())

    @staticmethod
    def _kept(line, number, desk, who, request, page):
        data = page["reply"]
        if request.method == "HEAD":
            data = data.partition(b"\r\n\r\n")[0] + b"\r\n\r\n"
        exchange = Exchange(who, number, request, "kept")
        exchange.pieces.append((time.time(), data))
        exchange.ended = time.time()
        desk.used(page["target"])
        desk.arrive(exchange)
        line.send(data)
        return wire.ending(request.method, request.version, data) == "keep"

    @staticmethod
    def _hold(line, number, desk, who, request):
        exchange = Exchange(who, number, request)
        desk.arrive(exchange)
        end = time.monotonic() + (PRACTICE_PATIENCE if desk.practice else HOUSE_PATIENCE)
        while True:
            try:
                order, data, more = exchange.inbox.get(timeout=0.2)
            except queue.Empty:
                if line.left():
                    desk.end(exchange, "gone")
                    return False
                if time.monotonic() < end + (PRACTICE_PATIENCE if exchange.pieces else 0):
                    continue
                desk.end(exchange, "silent")
                if desk.practice or exchange.pieces:
                    return False
                line.send(pages.later(request.target))
                return True
            if order == "hang up":
                desk.end(exchange, "done")
                return False
            exchange.pieces.append((time.time(), data))
            try:
                line.send(data)
            except OSError:
                desk.end(exchange, "gone")
                return False
            outcome = wire.ending(request.method, request.version, exchange.sent)
            if more or outcome == "short":
                exchange.status = "open" if more else "short"
                desk.bump()
                continue
            desk.end(exchange, "done")
            return outcome == "keep"


def shut(server):
    """Closing alone leaves the port open for as long as a thread waits for visitors on it."""
    try:
        server.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass  # it was shut before
    server.close()


def _listener(port):
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server.bind(("127.0.0.1", port))
    except OSError:
        server.close()
        raise
    server.listen(64)
    return server

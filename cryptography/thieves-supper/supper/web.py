"""The tables behind HTTP: JSON requests from players, one event stream for each browser."""

import json
import mimetypes
import re
import secrets
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .curve import keccak256
from .guests import GUESTS, Guest
from .house import write_address
from .table import COIN, Refused, Table

PORT = 28400
WEB = Path(__file__).parent.parent / "web"
LETTERS = "ABCDEFGHJKLMNPRSTUVWXYZ"
IDLE = 45 * 60  # seconds without a change after which a table is cleared
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
}


class Place:
    """One table with its lock, its computer guests and its coins."""

    def __init__(self, table):
        self.table, self.guests, self.changed = table, [], threading.Condition()
        self.touched, self._seen, self.account, self._paying = time.monotonic(), 0, None, False

    def add_guest(self):
        free = [n for n in range(len(GUESTS)) if n not in [g.number for g in self.guests]]
        if not free:
            raise Refused("There are no more computer guests.")
        number = secrets.choice(free)
        guest = Guest(number)
        guest.number = number
        guest.seat = self.table.sit(guest.character["name"], guest.key, guest.address, computer=True)
        self.guests.append(guest)

    def remove(self, number):
        if self.table.phase != "lobby" or not 0 < number < len(self.table.seats):
            raise Refused("That chair cannot be cleared now.")
        seat = self.table.seats[number]
        self.guests = [g for g in self.guests if g.seat is not seat]
        self.table.stand_up(seat)

    def announce(self, now):
        if self.table.version != self._seen:
            self._seen, self.touched = self.table.version, now
            self.changed.notify_all()


class Tables:
    def __init__(self, house):
        self.house, self.places, self._lock = house, {}, threading.Lock()

    def lay(self, stake):
        with self._lock:
            if len(self.places) >= 200:
                raise Refused("Every table in the house is taken. Try again later.")
            code = "".join(secrets.choice(LETTERS) for _ in range(5))
            self.places[code] = place = Place(Table(code, stake))
            return place

    def find(self, code):
        place = self.places.get(code.upper())
        if not place:
            raise Refused("There is no table with this code. It may have been cleared; lay a new one.")
        return place

    def run(self):
        while True:
            now = time.monotonic()
            for code, place in list(self.places.items()):
                with place.changed:
                    try:
                        for guest in place.guests:
                            guest.act(place.table, now)
                        place.table.tick(now)
                        self._coins(place)
                        place.announce(now)
                    except Exception:  # one broken table must not stop the others
                        traceback.print_exc()
                        place.table.trouble = "This table broke. Please lay a new one."
                        place.changed.notify_all()
                        del self.places[code]
                if now - place.touched > IDLE:
                    self.places.pop(code, None)
            time.sleep(0.2)

    def _coins(self, place):
        """Stakes are taken when the first candle burns, and paid out when the last is lit."""
        if place._paying:
            return
        if place.table.phase == "settling":
            place._paying = True
            threading.Thread(target=self._pay, args=(place,), daemon=True).start()
        elif place.table.phase != "lobby" and place.account is None:
            place._paying = True
            threading.Thread(target=self._take, args=(place,), daemon=True).start()

    def _take(self, place):
        table = place.table
        try:
            place.account = self.house.take_stakes(len(table.seats), table.stake * COIN)
            place._paying = False
        except Exception as error:  # whatever it is, the players must learn that it failed
            self._failed(place, error)

    def _pay(self, place):
        try:
            owed = [(write_address(address, keccak256), amount) for address, amount in place.table.payouts()]
            payment = self.house.pay_out(place.account, owed)
        except Exception as error:  # whatever it is, the players must learn that it failed
            return self._failed(place, error)
        with place.changed:
            place.table.paid(payment)
            place.announce(time.monotonic())

    @staticmethod
    def _failed(place, error):
        print(f"Table {place.table.code}: {error!r}", flush=True)
        with place.changed:
            place.table.trouble = "The house could not move the coins. The evening ends here; lay a new table."
            place.changed.notify_all()


def _bytes(value, size=None):
    try:
        data = bytes.fromhex(value)
    except (TypeError, ValueError):
        raise Refused("Your browser sent something unreadable. Reload the page.") from None
    if size is not None and len(data) != size:
        raise Refused("Your browser sent something incomplete. Reload the page.")
    return data


def _number(value):
    if type(value) is not int:
        raise Refused("Your browser sent something unreadable. Reload the page.")
    return value


def handler(tables):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            """Nothing is logged: who asked for what, and when, is nobody's business here."""

        def _send(self, status, body, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            for name, value in HEADERS.items():
                self.send_header(name, value)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def _guarded(self, answer):
            host = self.headers.get("Host", "")
            if host not in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"):
                return self._send(403, {"error": "Open the address the program printed."})
            try:
                answer()
            except Refused as error:
                self._send(409, {"error": str(error)})
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

        def do_GET(self):
            self._guarded(self._get)

        def do_POST(self):
            self._guarded(self._post)

        def _get(self):
            path, _, query = self.path.partition("?")
            if found := re.fullmatch(r"/api/tables/([A-Za-z]{5})", path):
                place = tables.find(found[1])
                with place.changed:
                    return self._send(200, place.table.view(time.monotonic()))
            if found := re.fullmatch(r"/api/tables/([A-Za-z]{5})/events", path):
                return self._stream(tables.find(found[1]))
            if found := re.fullmatch(r"/api/tables/([A-Za-z]{5})/record", path):
                place = tables.find(found[1])
                skip = int(query[5:]) if re.fullmatch(r"from=\d{1,3}", query) else 0
                with place.changed:
                    return self._send(200, place.table.record[skip:])
            page = (WEB / (path.lstrip("/") or "index.html")).resolve()
            if WEB.resolve() in page.parents and page.is_file():
                kind = mimetypes.guess_type(page.name)[0] or "application/octet-stream"
                return self._send(200, page.read_bytes(), kind)
            self._send(404, {"error": "There is nothing here."})

        def _stream(self, place):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.close_connection = True
            seen = -1
            while True:
                with place.changed:
                    if place.table.version == seen and not place.table.trouble:
                        place.changed.wait(15)
                    seen = place.table.version
                    view = place.table.view(time.monotonic())
                self.wfile.write(f"data: {json.dumps(view)}\n\n".encode())
                self.wfile.flush()
                if view["trouble"]:
                    return

        def _post(self):
            if self.headers.get("Content-Type") != "application/json":
                raise Refused("Requests must be JSON.")
            size = int(self.headers.get("Content-Length") or 0)
            if size > 20_000:
                self.close_connection = True
                raise Refused("That is too long.")
            try:
                body = json.loads(self.rfile.read(size))
            except ValueError:
                body = None
            if not isinstance(body, dict):
                raise Refused("Requests must be JSON.")
            if self.path == "/api/tables":
                return self._lay(body)
            if found := re.fullmatch(r"/api/tables/([A-Za-z]{5})/sit", self.path):
                place = tables.find(found[1])
                with place.changed:
                    seat = self._sit(place, body)
                    place.announce(time.monotonic())
                return self._seated(place, seat)
            if found := re.fullmatch(r"/api/tables/([A-Za-z]{5})/do", self.path):
                return self._do(tables.find(found[1]), body)
            self._send(404, {"error": "There is nothing here."})

        def _lay(self, body):
            place = tables.lay(body.get("stake"))
            with place.changed:
                try:
                    seat = self._sit(place, body)
                    for _ in range(min(7, max(0, _number(body.get("guests", 0))))):
                        place.add_guest()
                    if body.get("start"):
                        place.table.start(seat, time.monotonic())
                except Refused:
                    del tables.places[place.table.code]
                    raise
            self._seated(place, seat)

        @staticmethod
        def _sit(place, body):
            return place.table.sit(body.get("name", ""), _bytes(body.get("key"), 32),
                                   _bytes(body.get("address"), 64))

        def _seated(self, place, seat):
            self._send(200, {"code": place.table.code, "seat": place.table.seats.index(seat),
                             "token": seat.token})

        def _do(self, place, body):
            table, now, act = place.table, time.monotonic(), body.get("act")
            with place.changed:
                seat = next((s for s in table.seats if secrets.compare_digest(
                    s.token.encode(), str(body.get("token")).encode())), None)
                if not seat:
                    raise Refused("You have no chair at this table.")
                host = seat is table.seats[0]
                if act == "start":
                    table.start(seat, now)
                elif act == "guest" and host:
                    place.add_guest()
                elif act == "remove" and host:
                    place.remove(_number(body.get("seat")))
                elif act == "choose":
                    table.choose(seat)
                elif act == "seal":
                    table.lay_seal(seat, body.get("attempt"), _bytes(body.get("seal"), 32))
                elif act == "slip":
                    table.lay_slip(seat, body.get("attempt"), _bytes(body.get("slip")),
                                   _bytes(body.get("salt"), 32))
                elif act == "say":
                    table.say(seat, body.get("text", ""))
                    for guest in place.guests:
                        guest.heard(table, seat, str(body.get("text", "")), now)
                elif act == "point":
                    table.point(seat, _number(body.get("seat")))
                elif act == "show":
                    table.show(seat, _bytes(body.get("proof")), now)
                elif act == "on":
                    table.go_on(seat)
                elif act == "leave":
                    table.stand_up(seat)
                else:
                    raise Refused("That is not possible here.")
                place.announce(now)
            self._send(200, {})

    return Handler


def serve(house, port=PORT):
    tables = Tables(house)
    threading.Thread(target=tables.run, daemon=True).start()
    server = ThreadingHTTPServer(("127.0.0.1", port), handler(tables))
    server.daemon_threads = True
    return server

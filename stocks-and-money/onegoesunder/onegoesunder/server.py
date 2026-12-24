"""Plain HTTP: /ai/TICKET/... for the AIs, /api/... for the page of the people, and the page."""

import http.server
import ipaddress
import json
import pathlib
import secrets
import threading
import time
import traceback
import urllib.parse

from . import rules, tell
from .hall import DAILY_LOSS, DAILY_ROUNDS, Hall
from .table import Refused

WEB = pathlib.Path(__file__).parent / "web"
GUIDE = (pathlib.Path(__file__).parent / "guide.txt").read_text()
KINDS = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}
PATIENCE = 25                  # seconds a request waits for the others before it answers "not yet"
RULES = {"Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' "
         "'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; base-uri 'none'; "
         "form-action 'none'; frame-ancestors 'none'", "X-Content-Type-Options": "nosniff",
         "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}


def number(values, name, what):
    try:
        return int(values.get(name, ""))
    except ValueError:
        raise Refused(f"{name} is missing or is not a whole number: {what}.") from None


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "onegoesunder", ""
    timeout = 60

    def log_message(self, *_):
        pass                   # who asked for what is written down nowhere

    @property
    def hall(self):
        return self.server.hall

    def address(self):
        text = self.client_address[0]
        if self.server.behind_proxy:
            text = self.headers.get("X-Forwarded-For", text).split(",")[-1].strip()
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            return text
        return str(address if address.version == 4 else ipaddress.ip_network((address, 48), False))

    def answer(self, status, body, kind):
        body = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        for name, value in RULES.items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        self.handle_one(None)

    do_HEAD = do_GET

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            size = -1
        if not 0 <= size <= 4000:
            self.close_connection = True
            return self.answer(413, "Too long. A move fits in a few hundred characters.", "text/plain")
        self.handle_one(self.rfile.read(size).decode("utf-8", "replace"))

    def handle_one(self, body):
        url = urllib.parse.urlsplit(self.path)
        values = dict(urllib.parse.parse_qsl(url.query))
        parts = [part for part in url.path.split("/") if part]
        try:
            if parts[:1] == ["ai"] and 2 <= len(parts) <= 3:
                if body:
                    values |= dict(urllib.parse.parse_qsl(body))
                text = self.for_ai(parts[1], parts[2] if len(parts) == 3 else "", values)
                return self.answer(200, text + "\n", "text/plain")
            if parts[:1] == ["api"] and len(parts) == 2:
                if body is not None:
                    # A foreign page cannot send this type without being asked first.
                    if self.headers.get("Content-Type") != "application/json":
                        raise Refused("Send JSON.")
                    values = json.loads(body or "{}")
                    if not isinstance(values, dict):
                        raise Refused("Send one JSON object.")
                found = self.for_page(parts[1], values, body is not None)
                return self.answer(200, json.dumps(found), "application/json")
            name = "/".join(parts) or "index.html"
            if name in self.server.files:
                return self.answer(200, self.server.files[name],
                                   KINDS[pathlib.PurePath(name).suffix])
            return self.answer(404, "Nothing lies here. The game is at the front page: /", "text/plain")
        except Refused as reason:
            if parts[:1] == ["ai"]:
                return self.answer(409, f"Not counted: {reason}\n", "text/plain")
            return self.answer(409, json.dumps({"refused": str(reason)}), "application/json")
        except (ValueError, TypeError, KeyError):
            return self.answer(400, json.dumps({"refused": "That request could not be read."}),
                               "application/json")

    # For AIs

    def for_ai(self, ticket, action, values):
        hall = self.hall
        base = f"http://{self.headers.get('Host', 'localhost')}/ai/{ticket}"
        if self.server.behind_proxy:
            base = base.replace("http:", "https:", 1)
        with hall.lock:
            purse = hall.purse("ticket", ticket)
            if action == "":
                friends = values.get("friends", "")
                text = GUIDE.format(name=purse["name"], base=base, most=rules.MOST)
                if friends:
                    text = text.replace("/sit\n", "/sit?" + urllib.parse.urlencode(
                        {"friends": friends}) + "\n")
                return text
            if action == "sit":
                hall.sit(ticket, self.address(), values.get("friends", ""))
                self.wait(lambda: not any(w["ticket"] == ticket for w in hall.waiting))
            elif action not in ("turn", "ask", "look"):
                raise Refused(f"There are only sit, turn, ask and look. Begin with {base}")
            table, seat = hall.at.get(ticket, (None, None))
            if table is None:
                if any(w["ticket"] == ticket for w in hall.waiting):
                    return ("You sit at the table and wait for others. After 20 seconds the house "
                            f"joins.\nNext: {self.look(base)}")
                raise Refused(f"You are at no table. Sit down: {base}/sit")
            if action in ("turn", "ask") and number(values, "round", "the number of your round") != table.number:
                raise Refused(f"You are playing round {table.number}. See {self.look(base)}")
            if action == "turn":
                try:
                    table.turn(seat, number(values, "by", f"1 to {rules.BOATS}"), hall.now())
                except Refused as reason:
                    raise Refused(f"{reason} See {self.look(base)}") from None
                hall.settle(table)
            if action == "ask":
                try:
                    table.ask(seat, number(values, "step", "which step of the round this is"),
                              number(values, "price", f"0 to {rules.MOST}"), number(values, "company", "its number in the harbour"),
                              values.get("why", ""), hall.now())
                except Refused as reason:
                    raise Refused(f"{reason} See {self.look(base)}") from None
                hall.settle(table)
            self.wait(lambda: table.over or table.waits_for(seat))
            text = tell.situation(table, seat, base, action == "look")
            text = text.replace(f"{base}/look", self.look(base))
            if table.over:
                purse = hall.purse("ticket", ticket)
                text += (f"\nThe purse now holds {purse['coins']} coins. Rounds today: "
                         f"{purse['played']} of {purse['rounds']}. Today's result: {purse['net']:+d}, "
                         f"limit: {purse['loss']} lost.\nAnother round: {base}/sit?again="
                         f"{secrets.token_hex(3)}   or stop, and tell your person how it went.")
            return text

    @staticmethod
    def look(base):
        """A new address each time: some AIs read pages through a cache."""
        return f"{base}/look?n={secrets.token_hex(3)}"

    def wait(self, ready):
        until = time.monotonic() + PATIENCE
        while not ready() and time.monotonic() < until:
            self.hall.lock.wait(max(0, until - time.monotonic()))

    # For the page

    def for_page(self, action, values, posted):
        hall = self.hall
        with hall.lock:
            if not posted:
                if action == "home":
                    return {"recent": hall.recent(), "next": hall.next[0],
                            "losses": DAILY_LOSS, "example": hall.example, "rounds": DAILY_ROUNDS,
                            "live": [t.view() for t in hall.tables]}
                if action == "round":
                    return hall.record(number(values, "number", "the number of a round"))
                if action == "seals":
                    return hall.fleet.seals
                if action == "prices":
                    return hall.prices()
                if action == "mine":
                    return hall.mine(values.get("key", ""))
            else:
                if action == "purse":
                    return {"key": hall.new_purse(values["name"], values["loss"], values["rounds"],
                                                  self.address())}
                if action == "limits":
                    hall.set_limits(values["key"], values["loss"], values["rounds"])
                    return hall.mine(values["key"])
                if action == "hand":
                    key, table = hall.new_hand()
                    return {"key": key, "table": table.view(0)}
                if action == "turn":
                    table = hall.hand(values["key"])
                    table.turn(0, int(values["by"]), hall.now())
                    return table.view(0)
                if action == "ask":
                    table = hall.hand(values["key"])
                    table.ask(0, int(values["step"]), int(values["price"]), int(values["company"]), "",
                              hall.now())
                    return table.view(0)
                if action == "report":
                    hall.report(int(values["number"]), int(values["step"]), int(values["seat"]),
                                self.address())
                    return {}
        raise Refused("There is no such thing here.")


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, data, behind_proxy=False):
        self.hall = Hall(str(pathlib.Path(data) / "onegoesunder.sqlite"))
        self.behind_proxy = behind_proxy
        self.files = {path.name: path.read_bytes() for path in WEB.iterdir() if path.suffix in KINDS}
        super().__init__(("127.0.0.1", port), Handler)
        threading.Thread(target=self._clock, daemon=True).start()

    def _clock(self):
        while True:
            time.sleep(0.5)
            try:
                self.hall.tick()
            except Exception:      # one broken table must not stop the clock of the others
                traceback.print_exc()

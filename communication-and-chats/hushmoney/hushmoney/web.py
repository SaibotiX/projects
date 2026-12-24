"""The page and its JSON interface.

A request says nothing by its size: bodies come padded from the page and answers are padded here,
and an action is answered in the same way whatever was chosen. Nothing about requests is logged.
"""

import json
import mimetypes
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor"))
import segno  # noqa: E402

from .chain import Chain, Refused, Silent  # noqa: E402
from .house import Stairwell  # noqa: E402
from .neighbours import NEEDED, Neighbours  # noqa: E402
from .purse import COIN, COMPUTER, Purse, Sorry  # noqa: E402
from .store import Store  # noqa: E402

WEB = ROOT / "web"
BLOCK = 4096
LONGEST = 16384
WORTHLESS = 60
RESERVE = 3 * NEEDED


def picture(text: str) -> str:
    return segno.make(text, error="m").svg_data_uri(scale=4, border=2, dark="#1d2b26")


class Site:
    def __init__(self, store: Store, chain: Chain):
        self.store, self.chain = store, chain
        self.purse = Purse(store, chain.till, chain.mine)
        self.stairs = Stairwell(store, self.purse)
        self.neighbours = Neighbours(store, self.purse, self.stairs)
        self._giving = threading.Lock()
        self._coming: dict[str, int] = {}
        if not store.row("SELECT 1 FROM flats WHERE id = ?", COMPUTER):
            store.run("INSERT INTO flats(id, house, computer) VALUES (?, '', 'reserve')", COMPUTER)
            self.purse.open(COMPUTER)

    # Time and coins

    def run(self) -> None:
        """Fill the reserve of the computer neighbours, look for payments, let time pass."""
        while True:
            try:
                if self.purse.balance(COMPUTER) < RESERVE and not self._coming.get(COMPUTER):
                    self.give(COMPUTER, RESERVE * 2)
                self.purse.collect()
                for house in self.store.rows("SELECT * FROM houses"):
                    self.pass_time(house)
            except (Silent, Refused) as error:
                print("Monero:", error, file=sys.stderr, flush=True)
            time.sleep(2)

    def pass_time(self, house) -> float:
        now = time.time() + house["skew"]
        with self.store.change():
            self.stairs.tick(house["id"], now)
            if house["trial"]:
                self.neighbours.act(house["id"], now)
        return now

    def give(self, flat: str, amount: int) -> None:
        """Worthless coins from the trial's outside wallet, over the private chain."""
        address = self.store.row("SELECT address FROM flats WHERE id = ?", flat)["address"]
        self._coming[flat] = amount

        def pay():
            try:
                with self._giving:
                    self.chain.give(address, amount)
                    self.purse.collect()
            except (Silent, Refused) as error:
                print("Monero:", error, file=sys.stderr, flush=True)
            finally:
                self._coming.pop(flat, None)
        threading.Thread(target=pay, daemon=True).start()

    # Requests

    def public(self, name: str, ask: dict, origin: str) -> dict:
        if name == "trial":
            if self.purse.balance(COMPUTER) < NEEDED:
                raise Sorry("The computer neighbours are still fetching their coins. Try again in "
                            "half a minute.")
            slip, spare = self.neighbours.move_in(time.time())
            return {"key": self._enter(slip), "spare": spare}
        if name == "enter":
            return {"key": self._enter(ask.get("slip"))}
        if name == "build":
            _, codes = self.stairs.build(ask.get("name"), ask.get("flats"), ask.get("cap"))
            return {"slips": [{"code": code, "picture": picture(f"{origin}/#/slip/{code}")}
                              for code in codes]}
        raise Sorry("There is no such thing here. Reload the page.")

    def _enter(self, slip) -> str:
        secret, flat = self.stairs.enter(slip)
        self.purse.open(flat)
        return secret

    def look(self, key: str) -> dict:
        flat = self.stairs.flat(key)
        now = self.pass_time(self.stairs.house(flat["house"]))
        seen = self.stairs.view(flat, now)
        seen["me"]["coming"] = self._coming.get(flat["id"], 0) / COIN
        if seen["house"]["trial"]:
            seen["next"] = (self.stairs.moments(flat["house"], now) or [None])[0]
            for notice in seen["notices"]:
                if notice["mine"] or notice["half"] is not None:
                    notice["music"] = self.stairs.notice(flat, notice["id"])["music"]
        return seen

    def act(self, key: str, ask: dict) -> dict:
        flat = self.stairs.flat(key)
        house = self.stairs.house(flat["house"])
        now, what, notice = self.pass_time(house), ask.get("what"), ask.get("notice")
        stairs, done = self.stairs, {"ok": True}
        if what == "announce":
            done["id"] = stairs.announce(flat, ask, now)
        elif what == "wish":
            done["id"] = stairs.wish(flat, ask, now)
        elif what == "answer":
            stairs.answer(flat, notice, ask.get("coins"), now)
        elif what == "agree":
            stairs.agree(flat, notice, now)
        elif what == "call off":
            stairs.call_off(flat, notice, now)
        elif what == "hear":
            stairs.hear(flat, notice, now)
        elif what == "verdict":
            stairs.verdict(flat, notice, ask.get("quiet") is True, now)
        elif what == "say":
            stairs.say(flat, notice, ask.get("text"))
        elif what == "strike":
            stairs.strike(flat, notice, ask.get("note"))
        elif what == "picture":
            done["picture"] = picture("monero:" + flat["address"])
        elif what == "take out":
            self.purse.take_out(flat["id"], str(ask.get("address") or "").strip())
        elif house["trial"]:
            self._trial(what, flat, house, ask, now, done)
        else:
            raise Sorry("There is no such thing here. Reload the page.")
        return done

    def _trial(self, what, flat, house, ask, now: float, done: dict) -> None:
        if what == "coins":
            if self._coming.get(flat["id"]):
                raise Sorry("Your coins are on their way already.")
            self.give(flat["id"], WORTHLESS * COIN)
        elif what == "outside":
            done["address"] = self.chain.pocket_address
        elif what == "skip":
            coming = self.stairs.moments(house["id"], now)
            if not coming:
                raise Sorry("Nothing is planned on this wall. Put up a notice first.")
            skew = coming[0]["at"] - time.time() + 1
            self.store.run("UPDATE houses SET skew = ? WHERE id = ?", skew, house["id"])
            self.pass_time(self.stairs.house(house["id"]))
            self.pass_time(self.stairs.house(house["id"]))  # neighbours answer what just changed
        elif what == "music":
            row = self.stairs.notice(flat, ask.get("notice"))
            if row["author"] == flat["id"]:
                self.store.run("UPDATE notices SET music = ? WHERE id = ?",
                               int(ask.get("on") is True), row["id"])
        else:
            raise Sorry("There is no such thing here. Reload the page.")


def serve(site: Site, port: int) -> ThreadingHTTPServer:
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version, sys_version = "hushmoney", ""

        def log_message(self, *_):
            pass

        def _send(self, status: int, body: bytes, kind: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; "
                             "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, said: dict) -> None:
            body = json.dumps(said).encode()
            self._send(status, body + b" " * (-len(body) % BLOCK), "application/json")

        def _answer(self, work) -> None:
            try:
                self._json(200, work())
            except Sorry as sorry:
                self._json(400, {"sorry": str(sorry)})
            except (Silent, Refused):
                self._json(503, {"sorry": "The wallet of this house does not answer. Nothing was "
                                          "changed; try again in a minute."})

        def do_GET(self):
            if self.headers.get("Host") not in hosts:
                return self._send(421, b"Wrong address.", "text/plain")
            path = self.path.split("?")[0]
            if path == "/api/wall":
                return self._answer(lambda: site.look(self.headers.get("X-Key", "")))
            found = (WEB / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
            if not found.is_relative_to(WEB) or not found.is_file():
                return self._send(404, b"Nothing here.", "text/plain")
            kind = mimetypes.guess_type(found.name)[0] or "application/octet-stream"
            return self._send(200, found.read_bytes(), kind)

        def do_POST(self):
            size = self.headers.get("Content-Length", "")
            self.close_connection = True
            if self.headers.get("Host") not in hosts or not size.isdigit() \
                    or int(size) > LONGEST \
                    or self.headers.get("Content-Type") != "application/json":
                return self._send(400, b"Not understood.", "text/plain")
            try:
                ask = json.loads(self.rfile.read(int(size)))
            except ValueError:
                ask = None
            if not isinstance(ask, dict):
                return self._send(400, b"Not understood.", "text/plain")
            if self.path == "/api/act":
                return self._answer(lambda: site.act(self.headers.get("X-Key", ""), ask))
            origin = f"http://{self.headers['Host']}"
            return self._answer(lambda: site.public(self.path.removeprefix("/api/"), ask, origin))

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)

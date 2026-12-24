"""The seller of the address book. It gives everybody the same whole book for a paid ticket, so it never learns which names
or things matter in a home. It keeps tickets, and no record of who asked when or from where."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .monero import MoneyError
from .till import PRICE, Trouble, coins

BOOK = Path(__file__).resolve().parent / "book.json.gz"


def shop(address, till):
    book = BOOK.read_bytes()

    def hand_over(asked):
        till.check(asked.get("code", ""))
        return book

    desks = {"/offer": lambda asked: {"price": coins(PRICE), "days": 365, "bytes": len(book), "open": till.wallet is not None},
             "/ticket": lambda asked: till.issue(), "/look": lambda asked: till.look(asked.get("code", "")), "/book": hand_over,
             "/return": lambda asked: till.give_back(asked.get("code", ""), str(asked.get("address", "")))}

    class Desk(BaseHTTPRequestHandler):
        protocol_version, timeout = "HTTP/1.1", 30

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if self.path not in desks or not 0 <= size < 2000:
                return self._say(404, {"error": "There is nothing here."})
            try:
                asked = json.loads(self.rfile.read(size) or "{}")
                self._say(200, desks[self.path](asked if isinstance(asked, dict) else {}))
            except ValueError:
                self._say(400, {"error": "This request could not be read."})
            except Trouble as trouble:
                self._say(402, {"error": str(trouble)})
            except MoneyError as error:
                print(f"Till: {error}", flush=True)
                self._say(503, {"error": "The till has a problem of its own. Nothing was lost; try again later."})

        def _say(self, code, answer):
            data = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/gzip" if isinstance(answer, bytes) else "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *arguments):
            pass  # no record of visitors

    server = ThreadingHTTPServer(address, Desk)
    server.daemon_threads = True
    return server

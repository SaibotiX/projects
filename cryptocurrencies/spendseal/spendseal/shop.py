"""The seller's HTTP interface for buying agents: JSON in, JSON out, loopback only."""

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from nacl.exceptions import CryptoError

from .monero import MoneroError
from .seller import Refused, Seller

_MAX_BODY = 100_000
_SETTLE_SECONDS = 30


def open_shop(seller: Seller, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        timeout = 60

        def _answer(self, work) -> None:
            try:
                status, body = 200, work()
            except Refused as refusal:
                status, body = 409, {"error": str(refusal)}
            except MoneroError as error:
                print(f"spendseal shop: {error}", file=sys.stderr)
                status, body = 503, {"error": "the seller's wallet does not answer"}
            except (KeyError, TypeError, ValueError, RuntimeError, CryptoError):
                status, body = 400, {"error": "malformed request"}
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            head, _, name = self.path.strip("/").partition("/")
            if head == "":
                self._answer(lambda: {"spendseal": 1, "works": seller.catalogue()})
            elif head == "listing":
                self._answer(lambda: seller.listing(name))
            else:
                self.send_error(404)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            if length > _MAX_BODY:
                self.send_error(413)
                return
            raw = self.rfile.read(length)
            routes = {
                "/offer": lambda: seller.offer(json.loads(raw)),
                "/seal": lambda: seller.seal(json.loads(raw)["trade"], json.loads(raw)["pick"]),
                "/release": lambda: seller.release(json.loads(raw)["trade"]),
            }
            if self.path in routes:
                self._answer(routes[self.path])
            else:
                self.send_error(404)

        def log_message(self, *_) -> None:
            pass

    def keep_settling() -> None:
        # An underpaid output must be frozen before it unlocks, ten blocks after it is mined.
        while True:
            try:
                seller.settle()
            except MoneroError as error:
                print(f"spendseal shop: {error}", file=sys.stderr)
            time.sleep(_SETTLE_SECONDS)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=keep_settling, daemon=True).start()
    return server

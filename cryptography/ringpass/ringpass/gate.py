"""The gate: a reverse proxy that admits whoever proves a qualifying Monero output.

Runs as its own process, `python3 -m ringpass.gate <folder>`, started by the operator tools. The
folder is the interface between them: gate.json (terms), members.db (members and bans), run.json
(present while running) and stop (its appearance ends the process).
"""
import base64
import hashlib
import hmac
import http.client
import json
import logging
import os
import secrets
import signal
import sys
import threading
import time
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .admission import AdmissionError, Terms, member_id, verify
from .chain import SETTLED, Chain, ChainError
from .members import Members

ADMIT_PATH = "/.well-known/ringpass/admit"
PASS_HEADER = "RingPass"
MEMBER_HEADER = "X-RingPass-Member"
NONCE_SECONDS = 180
PASS_SECONDS = 3600
MAX_BODY = 16 * 1024 * 1024
MAX_PROOF_BODY = 64 * 1024
HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te",
              "trailer", "transfer-encoding", "upgrade"}


class Refusal(Exception):
    def __init__(self, status, error, **extra):
        super().__init__(error)
        self.status = status
        self.body = {"error": error, **extra}


class Gate:
    """Admission decisions, independent of HTTP. Passes live in memory: a restart asks again."""

    def __init__(self, terms, per_minute, rules, chain, members):
        self.terms, self.per_minute, self.rules = terms, per_minute, rules
        self.chain, self.members = chain, members
        self.key = secrets.token_bytes(32)
        self.lock = threading.Lock()
        self.verifying = threading.BoundedSemaphore(2)
        self.used = {}      # nonce -> when it may be forgotten
        self.passes = {}    # hash of the pass -> (member, first height in the bucket, expiry)
        self.allowance = {}  # member -> (requests left, when counted)
        self.height = (0, 0.0)

    def tip(self):
        height, read_at = self.height
        if time.monotonic() - read_at > 20:
            height = self.chain.tip()
            self.height = (height, time.monotonic())
        return height

    def challenge(self):
        issued = int(time.time()).to_bytes(8, "big") + secrets.token_bytes(8)
        nonce = issued + hmac.digest(self.key, issued, "sha256")[:16]
        return {"ringpass": 1, "terms": asdict(self.terms), "nonce": nonce.hex(),
                "admit": ADMIT_PATH, "requests_per_minute": self.per_minute, "rules": self.rules,
                "how": "Prove, with the ringpass visit tool, that you control a Monero output of "
                       "at least min_atomic created in the last window blocks. Nothing is paid."}

    def _check_nonce(self, nonce):
        issued, mark = nonce[:16], nonce[16:]
        good = hmac.compare_digest(hmac.digest(self.key, issued, "sha256")[:16], mark)
        if not good or time.time() - int.from_bytes(issued[:8], "big") > NONCE_SECONDS:
            raise Refusal(401, "the challenge is unknown or expired", **self.challenge())

    def admit(self, body):
        try:
            nonce, bucket = bytes.fromhex(body["nonce"]), body["bucket"]
            proof = base64.b64decode(body["proof"], validate=True)
            if type(bucket) is not int or not 0 <= bucket < 2**48:
                raise ValueError("bucket out of range")
        except (KeyError, TypeError, ValueError) as error:
            raise Refusal(400, f"malformed admission: {error}") from error
        self._check_nonce(nonce)
        if not self.verifying.acquire(timeout=20):
            raise Refusal(503, "too many admissions at once, try again")
        try:
            crowd = self.chain.bucket(bucket, self.terms.bucket_size)
            tip = self.tip()
            if crowd.newest > tip - SETTLED:
                raise Refusal(403, "that bucket is not settled yet")
            if crowd.oldest < tip - self.terms.window:
                raise Refusal(403, "that bucket is older than the window")
            tag = verify(self.terms, nonce, bucket, crowd.ring, proof)
        except AdmissionError as error:
            raise Refusal(403, f"proof rejected: {error}") from error
        finally:
            self.verifying.release()
        member = member_id(tag)
        with self.lock:
            now = time.time()
            self.used = {n: until for n, until in self.used.items() if until > now}
            if nonce in self.used:
                raise Refusal(401, "the challenge was already used", **self.challenge())
            self.used[nonce] = now + NONCE_SECONDS + 5
            self._refuse_banned(member)
            self.members.admitted(member)
            token = secrets.token_urlsafe(32)
            # One live pass per member: a new one replaces the old.
            self.passes = {k: v for k, v in self.passes.items() if v[0] != member and v[2] > now}
            self.passes[self._hash(token)] = (member, crowd.oldest, now + PASS_SECONDS)
        return {"pass": token, "member": member, "expires_in": PASS_SECONDS}

    @staticmethod
    def _hash(token):
        return hashlib.sha256(token.encode()).digest()

    def _refuse_banned(self, member):
        reason = self.members.banned.get(member)
        if reason is not None:
            raise Refusal(403, "this member is banned", banned=True, reason=reason, member=member)

    def enter(self, token):
        """The member behind a pass, counted against its rate, or a Refusal."""
        tip = self.tip()
        with self.lock:
            member, oldest, expiry = self.passes.get(self._hash(token or ""), (None, 0, 0))
            if member is None or expiry < time.time() or oldest < tip - self.terms.window:
                raise Refusal(401, "admission required", **self.challenge())
            self._refuse_banned(member)
            now = time.monotonic()
            left, counted = self.allowance.get(member, (self.per_minute, now))
            left = min(self.per_minute, left + (now - counted) * self.per_minute / 60)
            if left < 1:
                self.allowance[member] = (left, now)
                raise Refusal(429, "rate limit reached",
                              retry_after=int((1 - left) * 60 / self.per_minute) + 1)
            self.allowance[member] = (left - 1, now)
            self.members.seen(member)
            return member


def handler_for(gate, upstream):
    target = urlsplit(upstream)

    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version = "ringpass", ""
        timeout = 60
        body_read = False

        def log_message(self, form, *args):
            pass  # a log of addresses and paths would undo the visitor's anonymity

        def _json(self, status, body):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            if status == 401:
                self.send_header("WWW-Authenticate", "RingPass")
            if "retry_after" in body:
                self.send_header("Retry-After", str(body["retry_after"]))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def _body(self, limit):
            if self.headers.get("Transfer-Encoding"):
                raise Refusal(411, "send a Content-Length")
            length = self.headers.get("Content-Length", "0")
            if not (length.isascii() and length.isdigit()):
                raise Refusal(400, "bad Content-Length")
            if int(length) > limit:
                raise Refusal(413, f"the body exceeds {limit} bytes")
            self.body_read = True
            return self.rfile.read(int(length))

        def _discard_body(self):
            """Closing with unread data resets the connection, and the refusal could get lost."""
            length = self.headers.get("Content-Length", "0")
            left = int(length) if length.isascii() and length.isdigit() else 0
            while 0 < left <= MAX_BODY and (chunk := self.rfile.read(min(left, 65536))):
                left -= len(chunk)

        def _serve(self):
            try:
                if urlsplit(self.path).path == ADMIT_PATH:
                    if self.command != "POST":
                        raise Refusal(405, "POST a proof here")
                    try:
                        body = json.loads(self._body(MAX_PROOF_BODY))
                    except ValueError as error:
                        raise Refusal(400, "the admission is not JSON") from error
                    self._json(200, gate.admit(body))
                else:
                    member = gate.enter(self.headers.get(PASS_HEADER))
                    self._forward(member, self._body(MAX_BODY))
            except Refusal as refusal:
                if not self.body_read:
                    self._discard_body()
                self._json(refusal.status, refusal.body)
            except ChainError as error:
                logging.error("chain: %s", error)
                self._json(503, {"error": "the gate cannot read the Monero chain right now"})

        def _forward(self, member, body):
            drop = HOP_BY_HOP | {"host", "content-length", PASS_HEADER.lower(),
                                 MEMBER_HEADER.lower()}
            headers = {k: v for k, v in self.headers.items() if k.lower() not in drop}
            headers.update({MEMBER_HEADER: member, "Host": target.netloc, "Connection": "close"})
            link = http.client.HTTPConnection(target.hostname, target.port or 80, timeout=60)
            try:
                try:
                    link.request(self.command, self.path, body or None, headers)
                    answer = link.getresponse()
                except (OSError, http.client.HTTPException) as error:
                    logging.error("upstream: %s", error)
                    raise Refusal(502, "the service behind the gate did not answer") from error
                self.send_response(answer.status, answer.reason)
                for name, value in answer.getheaders():
                    if name.lower() not in HOP_BY_HOP:
                        self.send_header(name, value)
                self.end_headers()
                while chunk := answer.read(65536):
                    self.wfile.write(chunk)
            finally:
                link.close()

        do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _serve

    return Handler


def main(folder):
    folder = Path(folder)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = json.loads((folder / "gate.json").read_text())
    members = Members(folder / "members.db")
    gate = Gate(Terms(**config["terms"]), config["per_minute"], config["rules"],
                Chain(config["daemon"]), members)
    gate.tip()  # fail at start, not at the first visitor
    server = ThreadingHTTPServer(("127.0.0.1", config["port"]),
                                 handler_for(gate, config["upstream"]))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    run, stop = folder / "run.json", folder / "stop"
    run.write_text(json.dumps({"pid": os.getpid()}))
    logging.info("open on 127.0.0.1:%s for %s", config["port"], config["terms"]["audience"])
    try:
        while not stop.exists():
            time.sleep(0.3)
            members.sync()
    finally:
        server.shutdown()
        members.sync()
        run.unlink(missing_ok=True)
        stop.unlink(missing_ok=True)


if __name__ == "__main__":
    main(sys.argv[1])

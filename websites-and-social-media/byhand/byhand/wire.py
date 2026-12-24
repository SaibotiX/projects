"""HTTP as bytes: reads a request exactly as it came and works out where a reply ends."""

import re
import select
import socket
import time
from dataclasses import dataclass, field

HEAD_LIMIT = 32 * 1024
BODY_LIMIT = 64 * 1024


class BadRequest(Exception):
    """What came is no request this server can hold. Carries the status to answer with."""

    def __init__(self, status, reason):
        super().__init__(reason)
        self.status = status


@dataclass
class Request:
    raw: bytes
    method: str = "GET"
    target: str = "/"
    version: str = "HTTP/0.9"
    headers: list = field(default_factory=list)
    body: bytes = b""

    def get(self, name, default=""):
        return next((v for n, v in self.headers if n.lower() == name.lower()), default)

    @property
    def path(self):
        return self.target.split("?")[0]


@dataclass
class Reply:
    status: int = 0  # 0: no status line, as in 1991
    headers: list = field(default_factory=list)
    body: bytes = b""
    headed: bool = False  # the empty line after the head has been sent

    def get(self, name, default=""):
        return next((v for n, v in self.headers if n.lower() == name.lower()), default)

    def all(self, name):
        return [v for n, v in self.headers if n.lower() == name.lower()]


def fields(block):
    found = []
    for line in block.decode("latin-1").splitlines():
        name, colon, value = line.partition(":")
        if colon:
            found.append((name.strip(), value.strip()))
    return found


def parse_reply(data):
    if not data.startswith(b"HTTP/"):
        return Reply(body=data)
    head, empty, body = data.partition(b"\r\n\r\n")
    first, _, rest = head.partition(b"\r\n")
    status = re.match(rb"HTTP/\d(?:\.\d)? (\d{3})", first)
    return Reply(int(status[1]) if status else 0, fields(rest), body, bool(empty))


def unchunk(data):
    """(content, bytes used) of a complete chunked body, or None while it is unfinished or malformed."""
    content, at = b"", 0
    while True:
        end = data.find(b"\r\n", at)
        size = re.fullmatch(rb"\s*([0-9a-fA-F]+)\s*(;.*)?", data[at:end]) if end >= 0 else None
        if not size:
            return None
        length, at = int(size[1], 16), end + 2
        if length == 0:
            finish = at if data[at:at + 2] == b"\r\n" else data.find(b"\r\n\r\n", at) + 2
            return (content, finish + 2) if finish >= at else None
        if data[at + length:at + length + 2] != b"\r\n":
            return None
        content, at = content + data[at:at + length], at + length + 2


def ending(method, version, data):
    """What the reply so far means for the line: 'keep' it for the next request, 'short' because more
    was promised, or 'close' because only hanging up tells the other side that this was all."""
    reply = parse_reply(data)
    if not reply.headed or version != "HTTP/1.1":
        return "close"
    after = "close" if "close" in reply.get("Connection").lower() else "keep"
    if method == "HEAD" or reply.status in (204, 304):
        return after if not reply.body else "close"
    if "chunked" in reply.get("Transfer-Encoding").lower():
        whole = unchunk(reply.body)
        return "short" if whole is None else after if whole[1] == len(reply.body) else "close"
    if reply.get("Content-Length").isdigit():
        missing = int(reply.get("Content-Length")) - len(reply.body)
        return "short" if missing > 0 else after if missing == 0 else "close"
    return "close"


def typed(text, count_for_me=False):
    """The bytes of a reply a person typed. HTTP ends the lines of a head with two characters, and a
    keyboard makes one, so the head is mended here; so is a body sent in chunks."""
    text = text.replace("\r\n", "\n")
    if not text.startswith("HTTP/"):
        return text.encode()
    head, empty, body = text.partition("\n\n")
    if "transfer-encoding: chunked" in head.lower():
        body = body.replace("\n", "\r\n")
    head = head.rstrip("\n").replace("\n", "\r\n")
    if count_for_me and empty and not re.search(r"^(content-length|transfer-encoding):", head, re.I | re.M):
        if not re.match(r"HTTP/\S+ (1\d\d|204|304)", head):
            head += f"\r\nContent-Length: {len(body.encode())}"
    return head.encode() + (b"\r\n\r\n" if empty else b"\r\n") + body.encode()


class Line:
    """One connection. Whatever has been read but not used yet waits in the buffer."""

    def __init__(self, sock):
        self.sock = sock
        self._buffer = b""
        sock.settimeout(20)

    def _more(self, deadline):
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError
        self.sock.settimeout(left)
        data = self.sock.recv(16384)
        self._buffer += data
        return bool(data)

    def read(self, patience, arriving=None):
        """The next request, or None when the other side hung up or stayed silent."""
        deadline = time.monotonic() + patience
        while True:
            self._buffer = self._buffer.lstrip(b"\r\n")
            first, ended, _ = self._buffer.partition(b"\n")
            if ended and re.fullmatch(rb"GET \S+\s*", first):  # 1991: one line is the whole letter
                self._buffer = self._buffer[len(first) + 1:]
                return Request(first + b"\n", target=first.split()[1].decode("latin-1"))
            end = re.search(rb"\r?\n\r?\n", self._buffer)
            if end:
                break
            if len(self._buffer) > HEAD_LIMIT:
                raise BadRequest(431, "the head of the request is too long")
            if arriving and self._buffer:
                arriving(self._buffer)
            try:
                if not self._more(deadline):
                    return None
            except OSError:
                return None
        head, self._buffer = self._buffer[:end.end()], self._buffer[end.end():]
        first, _, rest = head.partition(b"\n")
        words = first.decode("latin-1").split()
        if len(words) != 3 or not words[2].startswith("HTTP/"):
            raise BadRequest(400, "the first line is not a request")
        request = Request(head, words[0], words[1], words[2], fields(rest))
        try:
            request.body = self._body(request, deadline)
        except (OSError, EOFError):
            return None
        return request

    def _body(self, request, deadline):
        if request.get("Expect").lower() == "100-continue":
            self.sock.sendall(b"HTTP/1.1 100 Continue\r\n\r\n")
        if "chunked" in request.get("Transfer-Encoding").lower():
            while (whole := unchunk(self._buffer)) is None:
                self._grow(BODY_LIMIT * 2, deadline)
            self._buffer = self._buffer[whole[1]:]
            return whole[0]
        length = request.get("Content-Length", "0")
        if not length.isdigit():
            raise BadRequest(400, "Content-Length is not a number")
        if int(length) > BODY_LIMIT:
            raise BadRequest(413, "the body is too long for a desk")
        while len(self._buffer) < int(length):
            self._grow(BODY_LIMIT * 2, deadline)
        body, self._buffer = self._buffer[:int(length)], self._buffer[int(length):]
        return body

    def _grow(self, limit, deadline):
        if len(self._buffer) > limit:
            raise BadRequest(413, "the body is too long for a desk")
        if not self._more(deadline):
            raise EOFError

    def left(self):
        """Has the other side hung up?"""
        try:
            if not select.select([self.sock], [], [], 0)[0]:
                return False
            return self.sock.recv(1, socket.MSG_PEEK) == b""
        except (OSError, ValueError):
            return True

    def send(self, data):
        self.sock.settimeout(20)
        self.sock.sendall(data)

    def close(self):
        """Says goodbye first: closing with unread bytes would make the system tear up what was sent."""
        try:
            self.sock.shutdown(socket.SHUT_WR)
            self.sock.settimeout(1)
            while self.sock.recv(16384):
                pass
        except OSError:
            pass
        self.sock.close()

"""Tor as a client: what state is an onion site in, and one plain HTTP request to it."""

import socket
import time

# The states a house can be in. Tor names them with the extended errors of its SOCKS port.
LIT, SHUT, LEFT, DARK, LOCKED, UNSURE = "lit", "shut", "left", "dark", "locked", "unsure"

_REPLIES = {
    0xF0: DARK,      # no descriptor in the directory
    0xF2: LEFT,      # a descriptor, but nobody at its introduction points
    0xF3: LEFT,      # met, but the service never came to the meeting point
    0xF7: LEFT,      # introduction timed out
    0xF4: LOCKED,    # needs a client key
    0xF5: LOCKED,    # wrong client key
}
_CLOSED = 0x01       # Tor on the other side ended the stream; it does not say why


class NoTor(OSError):
    """The porch's own way into Tor does not work; this says nothing about the house."""


class Refused(OSError):
    def __init__(self, code):
        super().__init__(f"Tor answered {code:#x}")
        self.code = code


def connect(socks, onion, port=80, timeout=90):
    try:
        link = socket.create_connection(socks, timeout=10)
    except OSError as error:
        raise NoTor(str(error)) from error
    try:
        link.settimeout(timeout)
        link.sendall(b"\x05\x01\x00")
        if _exactly(link, 2) != b"\x05\x00":
            raise NoTor("not a SOCKS port without password")
        host = f"{onion}.onion".encode()
        link.sendall(b"\x05\x01\x00\x03" + bytes([len(host)]) + host + port.to_bytes(2, "big"))
        head = _exactly(link, 4)
        if head[1]:
            raise Refused(head[1])
        _exactly(link, {1: 4, 4: 16}.get(head[3]) or _exactly(link, 1)[0])
        _exactly(link, 2)
        return link
    except BaseException:
        link.close()
        raise


def _exactly(link, count):
    data = b""
    while len(data) < count:
        part = link.recv(count - len(data))
        if not part:
            raise NoTor("the connection to Tor broke off")
        data += part
    return data


def look(socks, onion):
    """One look at a house. Sends the smallest ordinary request and reads only its first line."""
    try:
        with connect(socks, onion) as link:
            link.settimeout(40)
            link.sendall(f"HEAD / HTTP/1.1\r\nHost: {onion}.onion\r\nConnection: close\r\n\r\n".encode())
            answer = link.recv(64)
    except Refused as refusal:
        if refusal.code == _CLOSED:
            return SHUT if _refuses_at_once(socks, onion) else UNSURE
        return _REPLIES.get(refusal.code, UNSURE)
    except NoTor:
        return UNSURE
    except OSError:
        return SHUT  # we were let in, and then nothing was said
    if not answer.startswith(b"HTTP/"):
        return SHUT
    return SHUT if answer[9:10] == b"5" and answer[9:12] != b"501" else LIT


def _refuses_at_once(socks, onion):
    """Tor gives the same code when a web server is down and for troubles of its own. Only the first
    leaves a working path to the other side, so that a second try is turned away without delay."""
    start = time.monotonic()
    try:
        connect(socks, onion).close()
    except Refused as refusal:
        return refusal.code == _CLOSED and time.monotonic() - start < 10
    except OSError:
        pass
    return False


def request(socks, onion, method, path, body=b"", port=80):
    """(status, body) of a request to an onion site. socks None means a porch on this machine."""
    if socks:
        link = connect(socks, onion, port)
        host = f"{onion}.onion"
    else:
        link, host = socket.create_connection(("127.0.0.1", port), timeout=60), f"127.0.0.1:{port}"
    with link:
        link.sendall(f"{method} {path} HTTP/1.0\r\nHost: {host}\r\nContent-Type: application/json\r\n"
                     f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
        answer = b""
        while part := link.recv(65536):
            answer += part
            if len(answer) > 8_000_000:
                raise OSError("the answer is too long")
    head, _, rest = answer.partition(b"\r\n\r\n")
    return int(head.split()[1]), rest

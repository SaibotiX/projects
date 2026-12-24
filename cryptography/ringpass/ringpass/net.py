"""One HTTP request, optionally through SOCKS5 with a separate Tor circuit for every origin."""
import http.client
import secrets
import socket
import ssl
from dataclasses import dataclass
from urllib.parse import urlsplit

MAX_RESPONSE = 2 * 1024 * 1024
_circuits = {}  # origin -> SOCKS password; Tor isolates streams by SOCKS credentials


class NetError(RuntimeError):
    pass


@dataclass(frozen=True)
class Response:
    status: int
    headers: dict     # lower-case names
    body: bytes
    truncated: bool


def origin_of(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        raise ValueError("the URL must be http or https, with a host and no credentials")
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    default = {"http": 80, "https": 443}[parts.scheme]
    return f"{parts.scheme}://{host}" + ("" if parts.port in (None, default) else f":{parts.port}")


def _read(sock, count):
    data = b""
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise NetError("the SOCKS proxy closed the connection")
        data += chunk
    return data


def _through_socks(proxy, host, port, origin, timeout):
    """The proxy resolves the name, so no DNS query leaves this machine and .onion works."""
    proxy_host, _, proxy_port = proxy.rpartition(":")
    sock = socket.create_connection((proxy_host, int(proxy_port)), timeout)
    try:
        user = b"ringpass"
        password = _circuits.setdefault(origin, secrets.token_hex(16)).encode()
        sock.sendall(b"\x05\x02\x00\x02")
        method = _read(sock, 2)[1]
        if method == 2:
            sock.sendall(b"\x01" + bytes([len(user)]) + user + bytes([len(password)]) + password)
            if _read(sock, 2)[1] != 0:
                raise NetError("the SOCKS proxy refused the credentials")
        elif method != 0:
            raise NetError("the SOCKS proxy offers no usable method")
        name = host.encode("idna")
        sock.sendall(b"\x05\x01\x00\x03" + bytes([len(name)]) + name + port.to_bytes(2, "big"))
        reply = _read(sock, 4)
        if reply[1] != 0:
            raise NetError(f"the SOCKS proxy could not reach {host} (code {reply[1]})")
        _read(sock, {1: 4, 4: 16}.get(reply[3]) or _read(sock, 1)[0])
        _read(sock, 2)
        return sock
    except BaseException:
        sock.close()
        raise


def request(method, url, headers, body, proxy, timeout=90):
    parts, origin = urlsplit(url), origin_of(url)
    secure = parts.scheme == "https"
    port = parts.port or (443 if secure else 80)
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    link = http.client.HTTPConnection(parts.hostname, port, timeout=timeout)
    try:
        if proxy:
            link.sock = _through_socks(proxy, parts.hostname, port, origin, timeout)
        else:
            link.sock = socket.create_connection((parts.hostname, port), timeout)
        if secure:
            link.sock = ssl.create_default_context().wrap_socket(link.sock,
                                                                 server_hostname=parts.hostname)
        host = origin.split("://", 1)[1]
        link.request(method, path, body, {**headers, "Host": host, "Connection": "close"})
        answer = link.getresponse()
        data = answer.read(MAX_RESPONSE + 1)
        return Response(answer.status, {k.lower(): v for k, v in answer.getheaders()},
                        data[:MAX_RESPONSE], len(data) > MAX_RESPONSE)
    except (OSError, http.client.HTTPException) as error:
        raise NetError(f"{origin} did not answer: {error}") from error
    finally:
        link.close()

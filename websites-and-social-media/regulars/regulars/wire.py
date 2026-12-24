"""One HTTP exchange with the site under test, or with the live one.

A route says where to dial for an origin, so a version that is not public yet can be visited under
its real name. Answers are kept for the life of a World, so replaying many visitors at many moments
asks the server each distinct question once.
"""
import gzip
import hashlib
import http.client
import os
import random
import socket
import ssl
import struct
import zlib
from urllib.parse import urlsplit

LIMIT = 8_000_000
TIMEOUT = 15


class Failure(Exception):
    """The browser would show an error page instead of the site."""


class RouteError(ValueError):
    """The agent described the site wrongly."""


def origin(url):
    p = urlsplit(url)
    default = {"http": 80, "https": 443}.get(p.scheme)
    port = "" if p.port in (None, default) else f":{p.port}"
    return f"{p.scheme}://{p.hostname}{port}"


class World:
    """The web as it is for one version of the site."""

    def __init__(self, routes, own_hosts, bodies):
        self.routes, self.bodies, self.answers, self.found, self.trust = {}, bodies, {}, {}, {}
        for name, route in (routes or {}).items():
            route = {"dial": route} if isinstance(route, str) else dict(route)
            dial = route.get("dial")
            if urlsplit(name).scheme not in ("http", "https") or not urlsplit(name).hostname:
                raise RouteError(f"route key {name!r} must be an origin like https://example.org")
            if dial != "off" and (not isinstance(dial, str) or urlsplit(dial).scheme not in
                                  ("http", "https") or not urlsplit(dial).hostname):
                raise RouteError(f"route {name}: dial must be http://host:port, https://host:port or off")
            self.routes[origin(name)] = route
        self.routed_hosts = {urlsplit(o).hostname for o in self.routes}
        self.own_hosts = set(own_hosts) | self.routed_hosts

    def is_own(self, url):
        p = urlsplit(url)
        host = p.hostname or ""
        return p.scheme in ("http", "https") and any(
            host == h or host.endswith("." + h) or h.endswith("." + host) and "." in host
            for h in self.own_hosts)

    def lookup(self, url):
        """{address, ttl, dial} for the host, as DNS would answer a visitor who asks now."""
        host, name = urlsplit(url).hostname, origin(url)
        if self.routes:
            route = self.routes.get(name)
            if route is None:
                route = {"dial": "off"} if host in self.routed_hosts or not self._live(host) else None
            if route is not None:
                address = route.get("address") or next(
                    (r["address"] for o, r in self.routes.items()
                     if urlsplit(o).hostname == host and r.get("address")), None)
                ttl = route.get("ttl") or next(
                    (r["ttl"] for o, r in self.routes.items()
                     if urlsplit(o).hostname == host and r.get("ttl")), 3600)
                return {"address": address, "ttl": ttl, "dial": route["dial"], "ca": route.get("ca")}
        address, ttl = self._live(host) or (None, 0)
        if not address:
            raise Failure(f"no address found for {host}")
        p = urlsplit(url)
        port = p.port or (443 if p.scheme == "https" else 80)
        return {"address": address, "ttl": ttl, "dial": f"{p.scheme}://{address}:{port}", "ca": None}

    def _live(self, host):
        if host not in self.found:
            self.found[host] = resolve(host)
        return self.found[host]

    def ask(self, url, dial, headers, ca=None):
        """(status, headers, body hash) from the server, or Failure."""
        key = (dial, url, tuple(sorted(headers.items())))
        if key not in self.answers:
            try:
                self.answers[key] = self._ask(url, dial, headers, ca)
            except Failure as failure:
                self.answers[key] = failure
        answer = self.answers[key]
        if isinstance(answer, Failure):
            raise Failure(str(answer))
        return answer

    def _ask(self, url, dial, headers, ca):
        p = urlsplit(url)
        if dial == "off":
            raise Failure(f"nothing answers at {origin(url)}")
        d = urlsplit(dial)
        port = d.port or (443 if d.scheme == "https" else 80)
        if d.scheme == "https":
            if ca not in self.trust:
                try:
                    self.trust[ca] = ssl.create_default_context(cafile=ca)
                except (OSError, ssl.SSLError) as e:
                    raise RouteError(f"ca file {ca}: {e}")
            context = self.trust[ca]
            connection = NamedTLS(d.hostname, port, p.hostname, context)
        else:
            connection = http.client.HTTPConnection(d.hostname, port, timeout=TIMEOUT)
        try:
            path = (p.path or "/") + (f"?{p.query}" if p.query else "")
            connection.putrequest("GET", path, skip_host=True, skip_accept_encoding=True)
            connection.putheader("Host", p.netloc.rpartition("@")[2])
            for name, value in headers.items():
                connection.putheader(name, value)
            connection.endheaders()
            reply = connection.getresponse()
            body = reply.read(LIMIT)
            got = [[k, v] for k, v in reply.getheaders()]
        except ssl.SSLCertVerificationError as e:
            raise Failure(f"certificate refused at {origin(url)}: {e.verify_message}")
        except ssl.SSLError as e:
            raise Failure(f"TLS failed at {origin(url)}: {e.reason}")
        except (OSError, http.client.HTTPException, ValueError) as e:
            raise Failure(f"no answer at {origin(url)}: {type(e).__name__}")
        finally:
            connection.close()
        coding = (reply.getheader("Content-Encoding") or "").lower()
        try:
            if coding == "gzip":
                body = gzip.decompress(body)
            elif coding == "deflate":
                body = zlib.decompress(body)
        except (OSError, EOFError, zlib.error):
            pass  # keep the bytes as sent; they still compare
        return reply.status, got, self.bodies.put(body)


class NamedTLS(http.client.HTTPSConnection):
    """Dials one address and checks the certificate for another name."""

    def __init__(self, host, port, name, context):
        super().__init__(host, port, timeout=TIMEOUT, context=context)
        self._name, self._tls = name, context

    def connect(self):
        raw = socket.create_connection((self.host, self.port), self.timeout)
        self.sock = self._tls.wrap_socket(raw, server_hostname=self._name)


class Bodies:
    """Bodies by hash: read from a folder if one is given, and written there only when keep is set."""

    def __init__(self, folder=None, keep=False):
        self.folder, self.keep, self.held, self.read = folder, keep, {}, {}

    def put(self, data):
        name = hashlib.sha256(data).hexdigest()[:32]
        self.held[name] = data
        if self.keep:
            path = os.path.join(self.folder, name)
            if not os.path.exists(path):
                with open(path + ".part", "wb") as f:
                    f.write(data)
                os.replace(path + ".part", path)
        return name

    def once(self, how, name, *place):
        """how(*place, bytes), worked out once per body: many visits read the same few bodies."""
        key = (how, name, place)
        if key not in self.read:
            self.read[key] = how(*place, self.get(name))
        return self.read[key]

    def get(self, name):
        if name not in self.held:
            with open(os.path.join(self.folder, name), "rb") as f:
                self.held[name] = f.read()
        return self.held[name]


# --- DNS: the lifetime the zone itself gives, not what is left of it in a resolver ---

def _name(data, at):
    labels, jumped = [], None
    for _ in range(128):
        size = data[at]
        if size == 0:
            at += 1
            break
        if size >= 0xC0:
            jumped = jumped or at + 2
            at = struct.unpack("!H", data[at:at + 2])[0] & 0x3FFF
            continue
        labels.append(data[at + 1:at + 1 + size].decode("ascii", "replace"))
        at += 1 + size
    return ".".join(labels).lower(), jumped or at


def _query(server, name, kind):
    number = random.randrange(65536)
    asked = b"".join(bytes([len(x)]) + x.encode("idna") for x in name.split(".")) + b"\0"
    packet = struct.pack("!6H", number, 0x0100, 1, 0, 0, 0) + asked + struct.pack("!2H", kind, 1)
    family = socket.AF_INET6 if ":" in server else socket.AF_INET
    with socket.socket(family, socket.SOCK_DGRAM) as s:
        s.settimeout(4)
        s.connect((server, 53))
        s.send(packet)
        data = s.recv(4096)
    if data[:2] != packet[:2]:
        return []
    _, _, _, answers, _, _ = struct.unpack("!6H", data[:12])
    at = _name(data, 12)[1] + 4
    found = []
    for _ in range(answers):
        owner, at = _name(data, at)
        rtype, _, ttl, size = struct.unpack("!HHIH", data[at:at + 10])
        at += 10
        if rtype == 1:
            found.append((owner, rtype, ttl, socket.inet_ntoa(data[at:at + 4])))
        elif rtype in (2, 5):
            found.append((owner, rtype, ttl, _name(data, at)[0]))
        at += size
    return found


def resolve(host):
    """(IPv4 address, lifetime in seconds), or None. Asks the zone's own server for the lifetime."""
    try:
        with open("/etc/resolv.conf") as f:
            local = next(line.split()[1] for line in f if line.startswith("nameserver"))
        answer = _query(local, host, 1)
        parts = host.split(".")
        for i in range(len(parts) - 1):
            servers = [r[3] for r in _query(local, ".".join(parts[i:]), 2) if r[1] == 2]
            if servers:
                direct = _query(socket.gethostbyname(servers[0]), host, 1)
                own = {(r[0], r[1]): r[2] for r in direct}
                answer = [(o, t, own.get((o, t), ttl), v) for o, t, ttl, v in answer]
                break
        addresses = sorted(r[3] for r in answer if r[1] == 1)
        if addresses:
            return addresses[0], min(r[2] for r in answer)
    except (OSError, StopIteration, IndexError, struct.error, UnicodeError):
        pass
    try:
        return socket.gethostbyname(host), 0
    except OSError:
        return None

"""The health library: an ordinary small website over real HTTPS. It knows nothing of any listener."""

import gzip
import html
import json
import re
import secrets
import socketserver
import ssl
import string
import subprocess
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

LETTERS = string.ascii_letters + string.digits
SHOWN = 8  # suggestions under the search field


def simple(text):
    """How a reader would type a title: small letters, no brackets, no dots."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' -]", " ", text.lower())).strip()


class Shelf:
    """The texts, and what the search field suggests."""

    def __init__(self, path, machine):
        pack = json.loads(Path(path).read_text("utf-8"))
        self.topics, self.date, self.machine = pack["topics"], pack["date"], machine
        self._starts = {}
        for slug, topic in sorted(self.topics.items(), key=lambda item: item[1]["title"].lower()):
            for rank, name in enumerate([topic["title"], *topic["also"]]):
                words = simple(name)
                for place in range(len(words)):
                    if place and words[place - 1] != " ":
                        continue
                    for end in range(place + 1, len(words) + 1):
                        self._starts.setdefault(words[place:end], {}).setdefault((place > 0, rank > 0, name), slug)
        # Titles that begin with the letters come first, then other names, then words further inside.
        self._starts = {start: [[name, slug] for (_, _, name), slug in sorted(found.items(), key=lambda f: (f[0][0], f[0][1], f[0][2].lower()))[:SHOWN]]
                        for start, found in self._starts.items()}

    def suggest(self, typed):
        return self._starts.get(typed.lstrip(), [])

    def article(self, slug):
        topic = self.topics[slug]
        also = f"<p class=also>Also called: {html.escape(', '.join(topic['also']))}</p>" if topic["also"] else ""
        links = "".join(f'<li><a href="/topic/{n}">{html.escape(self.topics[n]["title"])}</a></li>' for n in topic["next"])
        more = f"<h2>Related pages</h2><ul class=next>{links}</ul>" if links else ""
        return f"<h1>{html.escape(topic['title'])}</h1>{also}{topic['text']}{more}"

    def page(self, slug):
        return (f'<!doctype html><html lang=en><meta charset=utf-8><title>{html.escape(self.topics[slug]["title"])} - '
                f'The health library</title><link rel=stylesheet href="/style.css"><body><header><a href="/">The health library</a>'
                f'</header><article>{self.article(slug)}</article><footer>Source: MedlinePlus, National Library of Medicine'
                f'</footer></body></html>').encode()


def filled(head, body, step):
    """An answer whose whole length is a multiple of step: the rest is filled with random letters in a header."""
    start = head + f"Content-Length: {len(body)}\r\n"
    if not step:
        return (start + "\r\n").encode() + body
    bare = len(start) + len("X-Fill: \r\n\r\n") + len(body)
    fill = "".join(secrets.choice(LETTERS) for _ in range(-bare % step))
    return (start + f"X-Fill: {fill}\r\n\r\n").encode() + body


class Desk(socketserver.StreamRequestHandler):
    shelf, timeout = None, 600

    def handle(self):
        try:
            self.request.do_handshake()
            while line := self.rfile.readline(4096):
                headers = {}
                while (row := self.rfile.readline(4096)) not in (b"\r\n", b""):
                    name, _, value = row.decode("latin-1").partition(":")
                    headers[name.lower()] = value.strip()
                self.answer(line.decode("latin-1").split(" ")[1], int(headers.get("x-round", "0")))
        except (OSError, ValueError, IndexError):
            pass  # the visitor went away, or was no browser

    def answer(self, target, step):
        url = urlsplit(target)
        found = re.fullmatch(r"/topic/(\w+)", url.path)
        if url.path == "/suggest":
            body, kind = json.dumps(self.shelf.suggest(parse_qs(url.query).get("q", [""])[0]), ensure_ascii=False).encode(), "application/json"
        elif found and found[1] in self.shelf.topics:
            body, kind = self.shelf.page(found[1]), "text/html; charset=utf-8"
        elif (said := re.fullmatch(r"/machine/(\d)", url.path)) and int(said[1]) < len(self.shelf.machine):
            return self.speak(self.shelf.machine[int(said[1])]["answer"], step)
        else:
            body, kind = b"There is no such page.", "text/plain"
        head = f"HTTP/1.1 200 OK\r\nContent-Type: {kind}\r\n"
        if len(body) > 600:
            body, head = gzip.compress(body, 6, mtime=0), head + "Content-Encoding: gzip\r\n"
        self.request.sendall(filled(head, body, step))

    def speak(self, text, step):
        """Answers as chat machines do: piece after piece, each sent the moment it is there."""
        self.request.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked\r\n\r\n")
        for word in text.split(" "):
            piece = word.encode()
            if step:
                piece += b" " + "".join(secrets.choice(LETTERS) for _ in range(step - len(piece) - 1)).encode()
            self.request.sendall(b"%02x\r\n%s\r\n" % (len(piece), piece))
            time.sleep(0.004)
        self.request.sendall(b"0\r\n\r\n")


class Server(socketserver.ThreadingTCPServer):
    daemon_threads, allow_reuse_address, request_queue_size = True, True, 64

    def __init__(self, port, shelf, keys):
        self._tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self._tls.minimum_version = ssl.TLSVersion.TLSv1_3
        self._tls.num_tickets = 0
        self._tls.load_cert_chain(*keys)
        super().__init__(("127.0.0.1", port), type("Desk", (Desk,), {"shelf": shelf}))

    def get_request(self):
        plain, address = super().get_request()
        plain.settimeout(600)
        return self._tls.wrap_socket(plain, server_side=True, do_handshake_on_connect=False), address

    def handle_error(self, *_):
        pass  # a broken handshake concerns nobody else


def keys(folder):
    """A certificate for this computer only, made at the first start."""
    folder.mkdir(parents=True, exist_ok=True)
    cert, key = folder / "library.crt", folder / "library.key"
    if not (cert.exists() and key.exists()):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "3650",
                        "-subj", "/CN=library.example", "-addext", "subjectAltName=DNS:library.example", "-keyout", str(key), "-out", str(cert)],
                       check=True, capture_output=True)
    return cert, key

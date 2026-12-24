"""A reader's phone: asks the library over HTTPS through the wire, as any browser would."""

import gzip
import http.client
import json
import socket
import ssl
import threading
from urllib.parse import quote


def sealed(cert):
    context = ssl.create_default_context(cafile=str(cert))
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    return context


class Phone:
    def __init__(self, wire, port, context):
        self._wire, self._port, self._context = wire, port, context
        self._link, self.lock = None, threading.RLock()

    def get(self, target, step=0):
        """The library's answer, and what the wire noted about it."""
        with self.lock:
            for attempt in (1, 2):
                try:
                    if not self._link:
                        self._dial()
                    headers = {"Host": "library.example", "User-Agent": "Phone/1", "Accept-Encoding": "gzip", "X-Round": f"{step:04}"}
                    if step:  # the question is filled up as well, so its length does not name the page
                        headers["X-Fill"] = "x" * max(0, 160 - len(target))
                    self._link.request("GET", target, headers=headers)
                    answer = self._link.getresponse()
                    body = answer.read()
                    if answer.getheader("Content-Encoding") == "gzip":
                        body = gzip.decompress(body)
                    seen = self._line.exchanges[-1]
                    return body, {**seen, "down": list(seen["down"])}  # the goodbye of the line would be added later
                except (OSError, http.client.HTTPException, IndexError, AttributeError):
                    self.hang_up()
                    if attempt == 2:
                        raise

    def _dial(self):
        plain = socket.create_connection(("127.0.0.1", self._port), timeout=20)
        plain.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        near = plain.getsockname()[1]
        self._link = http.client.HTTPConnection("library.example")
        self._link.sock = self._context.wrap_socket(plain, server_hostname="library.example")
        self._line = self._wire.line(near)

    def hang_up(self):
        with self.lock:
            if self._link:
                self._link.close()
            self._link = None

    def suggest(self, typed, step=0):
        body, seen = self.get("/suggest?q=" + quote(typed, safe="'- ").replace(" ", "+"), step)
        return json.loads(body), seen

    def topic(self, slug, step=0):
        body, seen = self.get(f"/topic/{slug}", step)
        text = body.decode()
        return text[text.index("<article>") + 9:text.index("</article>")], seen

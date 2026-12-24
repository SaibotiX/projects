"""HTTP, small and silent: requests to calls, uploads to files. No log, no name of a program, no clock.

Every page lies one step below its secret word, /<word>/<page>?..., so all links inside are relative. The same page
then works at the door itself, for the owner at home, and seen through somebody else's eyes.
"""

import os
import re
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, unquote, urlsplit

from .vault import Mistake

RULES = ("default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; form-action 'self'; base-uri 'none'; "
         "frame-ancestors 'none'")
SAFE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "same-origin", "Content-Security-Policy": RULES}
FORM_LIMIT = 64 * 1024
CHUNK = 64 * 1024


class Silence(Exception):
    """Hang up without a word: to whoever has no key, nothing here answers."""


class Answer:
    def __init__(self, body, kind="text/html; charset=utf-8", status=200, **more):
        """body: text, bytes, or an open file (then `size` bytes of it are sent)."""
        self.body = body.encode() if isinstance(body, str) else body
        self.status, self.size = status, more.pop("size", None)
        self.head = {**SAFE, "Content-Type": kind, **{k.replace("_", "-"): v for k, v in more.items()}}


def go(where):
    return Answer(b"", status=303, Location=where)


def download(path, name, head):
    """A file, always as a thing to save and never as a page to show. Can be continued after a broken line."""
    source = open(path, "rb")
    size = os.fstat(source.fileno()).st_size
    first, last, status, more = 0, size - 1, 200, {}
    asked = re.fullmatch(r"bytes=(\d{1,15})-(\d{0,15})", head.get("Range") or "")
    if asked and int(asked[1]) < size:
        first, last = int(asked[1]), min(int(asked[2] or size), size - 1)
        if last >= first:
            status, more = 206, {"Content_Range": f"bytes {first}-{last}/{size}"}
        else:
            first, last = 0, size - 1
    source.seek(first)
    plain = re.sub(r"[^A-Za-z0-9._ -]", "_", name)
    quoted = "".join(chr(b) if chr(b).isalnum() and b < 128 or chr(b) in "-_." else f"%{b:02X}" for b in name.encode())
    return Answer(source, "application/octet-stream", status, size=last - first + 1, Accept_Ranges="bytes", **more,
                  Content_Disposition=f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quoted}")


class Request:
    def __init__(self, handler, page, query):
        self.method, self.page, self.head = handler.command, page, handler.headers
        self.query, self.form, self.many = dict(query), {}, []
        self.uploads = []  # (name as the guest's computer says, path of a private file) after take()
        self._in, self._left = handler.rfile, 0

    def take(self, limit=FORM_LIMIT, folder=None, still=lambda: True, text_limit=FORM_LIMIT):
        """Reads the form. Files go to `folder` under names of our own; without a folder they are refused."""
        self._text_limit = text_limit
        try:
            length = int(self.head.get("Content-Length", ""))
        except ValueError:
            raise Mistake("The form arrived incomplete. Please send it again.") from None
        kind = self.head.get("Content-Type", "")
        edge = re.search(r'multipart/form-data;.*boundary="?([^";]{1,200})', kind)
        if length < 0 or length > (limit if edge else FORM_LIMIT):
            raise Mistake(f"That is too much at once. The limit is {limit // 2**20} MB." if limit >= 2**20 else "That is too long.")
        if edge:
            self._parts(length, edge[1].encode("latin-1"), folder, still)
        else:
            data = self._in.read(length)
            if len(data) < length:
                raise Silence
            self.many = parse_qsl(data.decode("utf-8", "replace"), keep_blank_values=True)
        for name, value in self.many:
            self.form.setdefault(name, value)
        return self

    def raw(self, limit):
        length = int(self.head.get("Content-Length") or 0)
        if not 0 <= length <= limit:
            raise Mistake("That is too much at once.")
        return self._in.read(length)

    def _parts(self, length, edge, folder, still):
        """multipart/form-data, read piece by piece: a file never has to fit into memory."""
        self._left, rest = length, b"\r\n"
        mark = b"\r\n--" + edge

        def more():
            if not self._left:
                raise Mistake("The file arrived incomplete. Please send it again.")
            data = self._in.read(min(CHUNK, self._left))
            if not data or not still():
                raise Silence
            self._left -= len(data)
            return data
        while mark not in rest:
            if len(rest) > 2 * CHUNK:
                raise Mistake("This browser sent a form that cannot be read here.")
            rest += more()
        rest = rest.partition(mark)[2]
        while True:
            while len(rest) < 2:
                rest += more()
            if rest.startswith(b"--"):
                while self._left:
                    more()
                return
            while b"\r\n\r\n" not in rest:
                if len(rest) > 8192:
                    raise Mistake("This browser sent a form that cannot be read here.")
                rest += more()
            head, _, rest = rest.partition(b"\r\n\r\n")
            head = head.decode("utf-8", "replace")
            name = re.search(r'[; ]name="([^"]*)"', head)
            told = re.search(r'filename="([^"]*)"', head)
            if len(self.many) + len(self.uploads) > 100:
                raise Mistake("That is too much at once.")
            if told and folder is None:
                raise Mistake("Files cannot be left here.")
            path = os.path.join(folder, f".coming-{os.urandom(8).hex()}") if told else None
            out = os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") if told else None
            text, count = b"", 0
            try:
                while True:
                    at = rest.find(mark)
                    ready = rest[:at] if at >= 0 else rest[:-len(mark)]
                    count += len(ready)
                    if out:
                        out.write(ready)
                    else:
                        text += ready
                        if len(text) > self._text_limit:
                            raise Mistake("That text is too long.")
                    if at >= 0:
                        rest = rest[at + len(mark):]
                        break
                    rest = rest[len(ready):] + more()
            except BaseException:
                if out:
                    out.close()
                    os.unlink(path)
                self.clear()
                raise
            if out:
                out.close()
                if told[1] and count:
                    self.uploads.append((told[1], path))
                else:
                    os.unlink(path)
            elif name:
                self.many.append((name[1], text.decode("utf-8", "replace")))

    def clear(self):
        """Removes files nobody has taken over."""
        for _, path in self.uploads:
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
        self.uploads = []


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60
    respond = None  # (Request, first part of the path, the rest) -> Answer, set by serve()

    def log_message(self, *_):
        pass

    def address_string(self):
        return ""

    def send_error(self, *_, **__):
        raise Silence  # the library's own error pages name the program

    def handle(self):
        try:
            super().handle()
        except (Silence, OSError):
            self.close_connection = True

    def _all(self):
        url = urlsplit(self.path)
        parts = [unquote(p) for p in url.path.split("/")[1:]]
        request = Request(self, "", parse_qsl(url.query, keep_blank_values=True))
        try:
            answer, still = type(self).respond(request, parts)
        finally:
            request.clear()
        if self.command == "POST":
            self.close_connection = True  # perhaps part of a form is still in the line
        self.send_response_only(answer.status)
        size = answer.size if answer.size is not None else len(answer.body)
        for name, value in {**answer.head, "Content-Length": str(size)}.items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command == "HEAD":
            return
        if isinstance(answer.body, bytes):
            self.wfile.write(answer.body)
            return
        with answer.body as source:
            while size > 0:
                piece = source.read(min(CHUNK, size))
                if not piece or not still():
                    raise Silence
                self.wfile.write(piece)
                size -= len(piece)

    do_GET = do_HEAD = do_POST = _all


class _OnSocket(ThreadingHTTPServer):
    address_family = socket.AF_UNIX

    def server_bind(self):
        self.socket.bind(self.server_address)

    def get_request(self):
        link, _ = self.socket.accept()
        return link, ("", 0)


def serve(where, respond, most=48):
    """Answers at a port of this computer or at a socket file, until the program ends. Returns the server."""
    kind = type("Handler", (Handler,), {"respond": staticmethod(respond)})
    base = ThreadingHTTPServer if isinstance(where, int) else _OnSocket
    room = threading.BoundedSemaphore(most)

    class Server(base):
        daemon_threads, request_queue_size = True, 64

        def process_request(self, request, client):
            if room.acquire(timeout=20):
                super().process_request(request, client)
            else:
                self.shutdown_request(request)

        def process_request_thread(self, request, client):
            try:
                super().process_request_thread(request, client)
            finally:
                room.release()

        def handle_error(self, *_):
            import sys
            import traceback
            kind, error, trace = sys.exc_info()
            if not issubclass(kind, (OSError, Silence)):  # the place in the program, never what a guest sent
                last = traceback.extract_tb(trace)[-1]
                print(f"A page broke: {kind.__name__} at {os.path.basename(last.filename)}:{last.lineno}", flush=True)
    if not isinstance(where, int):
        try:
            os.unlink(where)
        except FileNotFoundError:
            pass
    server = Server(("127.0.0.1", where) if isinstance(where, int) else str(where), kind)
    if not isinstance(where, int):
        os.chmod(where, 0o600)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server

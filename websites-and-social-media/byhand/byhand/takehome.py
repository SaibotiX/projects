"""Turns the answers of a desk into a server of one's own: one file that runs with 'python3 server.py'."""

SERVER = '''#!/usr/bin/env python3
"""A small web server, made at a By Hand desk. Every page in it was once an answer to somebody.

Start it with:  python3 server.py          then open http://127.0.0.1:8000/
Stop it with Ctrl+C. It needs nothing but Python 3.

It answers only this computer. To let others in, change HERE to "0.0.0.0", and put a program such as
Caddy or nginx in front of it that speaks https. When somebody asks for a page that is not here, the
question is printed below, and you can add the answer to ANSWERS by hand."""

import socketserver
from urllib.parse import unquote

HERE, PORT = "127.0.0.1", 8000

# The address, and the whole reply exactly as it goes down the line.
ANSWERS = {
@@ANSWERS@@}

NOT_FOUND = (b"HTTP/1.1 404 Not Found\\r\\nContent-Type: text/plain; charset=utf-8\\r\\nConnection: close\\r\\n\\r\\n"
             b"Nobody has answered this yet.\\n")


def place(target):
    return unquote(target.split("?")[0]).lower().rstrip("/") or "/"


PLACES = {place(target): reply for target, reply in ANSWERS.items()}


class Visitor(socketserver.StreamRequestHandler):
    timeout = 20

    def handle(self):
        words = self.rfile.readline(8192).decode("latin-1").split()
        if len(words) < 2:
            return
        for _ in range(100):  # the notes of the letter, up to the empty line
            if self.rfile.readline(8192) in (b"\\r\\n", b"\\n", b""):
                break
        method, target = words[0], words[1]
        reply = (ANSWERS.get(target) or PLACES.get(place(target))) if method in ("GET", "HEAD") else None
        print("answered:" if reply else "NOT ANSWERED:", method, ascii(target), flush=True)
        reply = reply or NOT_FOUND
        if method == "HEAD":
            reply = reply.partition(b"\\r\\n\\r\\n")[0] + b"\\r\\n\\r\\n"
        try:
            self.wfile.write(reply)
        except OSError:
            pass  # the visitor left


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True


if __name__ == "__main__":
    with Server((HERE, PORT), Visitor) as server:
        print(f"Open http://127.0.0.1:{PORT}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
'''


def server(pages):
    """The file, for [{target, reply}]. Replies are written line by line so that a person can read them."""
    answers = []
    for page in pages:
        lines = page["reply"].splitlines(keepends=True) or [b""]
        answers.append(f"    {page['target']!r}: (\n" + "".join(f"        {line!r}\n" for line in lines) + "    ),\n")
    return SERVER.replace("@@ANSWERS@@", "".join(answers))

"""Fills web pages up, so that their weight does not tell which page was opened.

    from fill_pages import Filled
    application = Filled(application, step=4096)     # around any WSGI site: Django, Flask, Bottle

Every page is packed with gzip. The filling goes into the "extra field" of the gzip header (RFC 1952), which browsers
skip. Headers and page together then always weigh a multiple of the step. Free to use: public domain (CC0)."""

import gzip


class Filled:
    def __init__(self, site, step=4096):
        self._site, self._step = site, step

    def __call__(self, environ, start_response):
        said, early = [], []

        def begin(status, headers, trouble=None):
            said[:] = [status, headers]
            return early.append
        parts = self._site(environ, begin)
        try:
            body = b"".join(parts)
        finally:
            if hasattr(parts, "close"):
                parts.close()
        body = b"".join(early) + body
        status, headers = said
        names = {name.lower(): value for name, value in headers}
        if names.get("content-type", "").startswith("text/html") and "content-encoding" not in names and environ["REQUEST_METHOD"] != "HEAD":
            headers = [(n, v) for n, v in headers if n.lower() != "content-length"]
            headers.append(("Vary", "Accept-Encoding"))
            packed = "gzip" in environ.get("HTTP_ACCEPT_ENCODING", "")
            if packed:
                headers.append(("Content-Encoding", "gzip"))
            body = fill(body, sum(len(n) + len(v) + 4 for n, v in headers), self._step, packed)
            headers.append(("Content-Length", str(len(body))))
        start_response(status, headers)
        return [body]


def fill(body, before, step, packed=True):
    """The body, filled so that it, its Content-Length line and what comes before weigh a multiple of step."""
    plain = gzip.compress(body, mtime=0) if packed else body
    least = len(plain) + (2 if packed else 7)  # the length of the field, or the marks of a comment
    size = least
    while (before + len("Content-Length: \r\n") + len(str(size)) + size) % step:
        size += 1
    room = size - least
    if not packed:
        return plain + b"<!--" + b"." * room + b"-->"
    if room > 65535:
        raise ValueError("The step may be 65,535 bytes at most.")
    return plain[:3] + bytes([plain[3] | 4]) + plain[4:10] + room.to_bytes(2, "little") + bytes(room) + plain[10:]

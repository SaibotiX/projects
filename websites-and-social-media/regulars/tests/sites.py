"""Two versions of small websites, and a server that can switch between them. Written for the tests."""
import http.server
import ssl
import threading
import time
from email.utils import formatdate

HTML = {"Content-Type": "text/html"}
JS = {"Content-Type": "text/javascript"}
YEAR = {"Cache-Control": "max-age=31536000"}
NOCACHE = {"Cache-Control": "no-cache"}


def page(body, **headers):
    return 200, {**HTML, **NOCACHE, **{k.replace("_", "-"): v for k, v in headers.items()}}, body


def script(body, *more):
    headers = dict(JS)
    for m in more:
        headers.update(m)
    return 200, headers, body


def feed(ids):
    items = "".join(f"<item><title>Post {n}</title><link>http://a.example/{n}</link>"
                    f"<guid>{g}</guid></item>" for n, g in ids)
    return 200, {"Content-Type": "application/rss+xml"}, f"<rss><channel>{items}</channel></rss>"


class Site:
    """Serves {(host, path) or path: (status, headers, body)}; swap .pages to deploy."""

    def __init__(self, pages, port=0, cert=None):
        self.pages, self.log = pages, []
        site = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                host = self.headers["Host"].split(":")[0]
                path = self.path
                answer = site.pages.get((host, path)) or site.pages.get(path) or (404, HTML, "gone")
                if callable(answer):
                    answer = answer(self.headers)
                status, headers, body = answer
                tag = headers.get("ETag")
                if status == 200 and tag and self.headers.get("If-None-Match") == tag:
                    status, body = 304, ""
                if path != "/favicon.ico":
                    site.log.append(f"{host}{path} {status}")
                data = body.encode()
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                if status != 304:
                    self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.server.daemon_threads = True
        if cert:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(*cert)
            self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def moved(to, **headers):
    return 301, {"Location": to, **{k.replace("_", "-"): v for k, v in headers.items()}}, ""


def aged(days):
    return {"Last-Modified": formatdate(time.time() - days * 86400, usegmt=True)}


# name: (old version, new version, address visited both times)
CHANGES = {
    "redirect turned round": (
        {"/": moved("/en"), "/en": page("old")},
        {"/": page("new home"), "/en": moved("/")}, "/"),
    "redirect removed": (
        {"/": moved("/start"), "/start": page("old start")},
        {"/": page("new home")}, "/"),
    "script kept under one name": (
        {"/": page("<script src=/app.js></script>"), "/app.js": script("1", YEAR)},
        {"/": page("<p id=x><script src=/app.js></script>"), "/app.js": script("2", YEAR)}, "/"),
    "page cached, script deleted": (
        {"/": (200, {**HTML, "Cache-Control": "max-age=86400"}, "<script src=/app.1.js></script>"),
         "/app.1.js": script("1", NOCACHE)},
        {"/": page("<script src=/app.2.js></script>"), "/app.2.js": script("2", NOCACHE)}, "/"),
    "no lifetime, old file": (
        {"/": page("<script src=/app.js></script>"), "/app.js": script("1", aged(100))},
        {"/": page("<script src=/app.js></script>"), "/app.js": script("2", aged(0))}, "/"),
    "tag did not change": (
        {"/": page("old", ETag='"v"')},
        {"/": page("new", ETag='"v"')}, "/"),
    "missing file remembered": (
        {"/": page("<script src=/app.js></script>"), "/app.js": (404, YEAR, "none")},
        {"/": page("<script src=/app.js></script>"), "/app.js": script("2", YEAR)}, "/"),
    "hashed names, page revalidated": (
        {"/": page("<script src=/app.1.js></script>"), "/app.1.js": script("1", YEAR)},
        {"/": page("<script src=/app.2.js></script>"), "/app.2.js": script("2", YEAR)}, "/"),
    "temporary redirect removed": (
        {"/": (302, {"Location": "/start"}, ""), "/start": page("old start")},
        {"/": page("new home")}, "/"),
    "temporary redirect with a lifetime": (
        {"/": (302, {"Location": "/start", **YEAR}, ""), "/start": page("old start")},
        {"/": page("new home")}, "/"),
    "missing page remembered": (
        {"/": (404, {**HTML, **YEAR}, "not yet")}, {"/": page("new")}, "/"),
    "page said gone": (
        {"/": (410, HTML, "gone")}, {"/": page("back")}, "/"),
    "script name now answers with the home page": (
        {"/": (200, {**HTML, "Cache-Control": "max-age=86400"}, "<script src=/app.1.js></script>"),
         "/app.1.js": script("1", NOCACHE)},
        {"/": page("<script src=/app.2.js></script>"), "/app.2.js": script("2", NOCACHE),
         "/app.1.js": page("new home")}, "/"),
    "old cookie refused": (
        {"/": page("old", Set_Cookie="cart=v1; Max-Age=999999")},
        {"/": lambda h: (500, HTML, "cannot read cart") if h.get("Cookie") else page("new")}, "/"),
    "answer depends on the cookie": (
        {"/": (200, {**HTML, **YEAR, "Vary": "Cookie", "Set-Cookie": "a=1; Max-Age=99999999"}, "old")},
        {"/": page("new")}, "/"),
    "lifetime already used up on the way": (
        {"/": (200, {**HTML, "Cache-Control": "max-age=600", "Age": "601"}, "old")},
        {"/": page("new")}, "/"),
    "background renewal": (
        {"/": page("<script src=/app.js></script>"),
         "/app.js": script("1", {"Cache-Control": "max-age=0, stale-while-revalidate=9999"})},
        {"/": page("<script src=/app.js></script>"), "/app.js": script("2")}, "/"),
}

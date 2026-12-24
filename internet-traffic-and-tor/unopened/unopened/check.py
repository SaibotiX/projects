"""Weighs all pages of one website, as somebody on the line would, for the person who runs it."""

import html
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import threading
import time
import http.client
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from .tickets import Trouble

FREE, MOST = 10, 500  # pages weighed without a ticket; pages in one check
PAUSE, LARGEST, PATIENCE = 1.0, 3_000_000, 15  # seconds between two requests; bytes; seconds
AGENT = "Mozilla/5.0 (compatible; page-weigher)"
DAY = 86400


class Links(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self._page, self.found, self.title, self._in = page, [], "", False

    def handle_starttag(self, tag, attrs):
        self._in = tag == "title" and not self.title
        if tag == "a" and (target := dict(attrs).get("href")):
            try:
                self.found.append(urldefrag(urljoin(self._page, target.strip()))[0])
            except ValueError:
                pass  # not an address

    def handle_endtag(self, tag):
        self._in = False

    def handle_data(self, data):
        if self._in:
            self.title = (self.title + data)[:200]


class Visitor:
    """Fetches from one site only, and never from inside this network, except from the practice site."""

    def __init__(self, address, practice):
        parts = urlsplit(address if "://" in address else "https://" + address)
        try:
            port = parts.port
        except ValueError:
            port = -1
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or port == -1:
            raise Trouble("This is not the address of a website. It looks like https://example.org")
        self.root = f"{parts.scheme}://{parts.netloc.lower()}"
        self.start = self.root + (parts.path or "/")
        self._host, self._tls = parts.hostname, parts.scheme == "https"
        self._port = port or (443 if self._tls else 80)
        self._practice = self.root == practice
        self._last = 0

    def _where(self):
        try:
            found = {entry[4][0] for entry in socket.getaddrinfo(self._host, self._port, type=socket.SOCK_STREAM)}
        except (OSError, UnicodeError):
            raise Trouble(f"No website answers under the name {self._host}. Is it spelt right?") from None
        if not self._practice and not all(ipaddress.ip_address(a.split("%")[0]).is_global for a in found):
            raise Trouble("This address lies inside a private network. Only public websites can be weighed from here.")
        return sorted(found, key=lambda a: ":" in a)[0]

    def fetch(self, url, hops=3):
        """(address, status, headers, body, weight). The weight is all that came back, as it came."""
        time.sleep(max(0, self._last + (0 if self._practice else PAUSE) - time.monotonic()))
        parts, link = urlsplit(url), None
        try:
            # Connects to the very address that was looked at, so a name cannot point elsewhere a moment later.
            plain = socket.create_connection((self._where(), self._port), timeout=PATIENCE)
            link = http.client.HTTPConnection(self._host, self._port, timeout=PATIENCE)
            link.sock = ssl.create_default_context().wrap_socket(plain, server_hostname=self._host) if self._tls else plain
            link.request("GET", (parts.path or "/") + (f"?{parts.query}" if parts.query else ""),
                         headers={"User-Agent": AGENT, "Accept-Encoding": "gzip", "Accept": "text/html,*/*"})
            answer = link.getresponse()
            body = answer.read(LARGEST + 1)
        except ssl.SSLCertVerificationError:
            raise Trouble("The certificate of this website is not valid, so nothing was read.") from None
        except (OSError, http.client.HTTPException, UnicodeError):
            return url, 0, {}, b"", 0
        finally:
            self._last = time.monotonic()
            if link:
                link.close()
        headers = {name.lower(): value for name, value in answer.getheaders()}
        if answer.status in (301, 302, 303, 307, 308) and hops and "location" in headers:
            target = urldefrag(urljoin(url, headers["location"]))[0]
            if target.startswith(self.root + "/"):
                return self.fetch(target, hops - 1)
        weight = sum(len(name) + len(value) + 4 for name, value in answer.getheaders()) + len(body)
        return url, answer.status, headers, body, weight

    def page(self, url):
        """A page of text with its title and links, or None."""
        url, status, headers, body, weight = self.fetch(url)
        if status != 200 or "text/html" not in headers.get("content-type", "") or len(body) > LARGEST:
            return None
        if headers.get("content-encoding") == "gzip":
            body = unpacked(body)
        links = Links(url)
        links.feed(body.decode("utf-8", "replace"))
        return {"url": url, "title": " ".join(links.title.split()) or urlsplit(url).path, "weight": weight,
                "links": [u for u in links.found if u.startswith(self.root + "/")]}


def unpacked(body):
    """Unpacks at most a fixed amount, so a small file cannot fill the memory."""
    import zlib
    try:
        return zlib.decompressobj(31).decompress(body, LARGEST)
    except zlib.error:
        return b""


class Checks:
    def __init__(self, folder, tickets, practice):
        self._folder, self._tickets, self.practice = folder, tickets, practice
        folder.mkdir(parents=True, exist_ok=True)
        self._lock, self._known = threading.Lock(), {}
        for path in folder.glob("*.json"):
            check = json.loads(path.read_text("utf-8"))
            self._known[check["id"]] = check
            if check["state"] == "weighing":
                self._stop(check, "The program was closed while it was weighing. Start the check again.")

    def _keep(self, check):
        path = self._folder / f"{check['id']}.json"
        fresh = path.with_suffix(".new")
        fresh.write_text(json.dumps(check, ensure_ascii=False), "utf-8")
        os.replace(fresh, path)

    def _stop(self, check, why):
        self._settle(check)
        check["state"], check["trouble"] = "trouble", why
        self._keep(check)

    def _settle(self, check):
        """Pages that were set aside and not weighed go back to the ticket."""
        unused = check["aside"] - max(0, len(check["pages"]) - FREE)
        if check["ticket"] and unused:
            self._tickets.put_back(check["ticket"], unused)
        check["aside"] -= max(0, unused)

    def tidy(self):
        """Forgets checks: without a ticket after a day, with one after ninety."""
        for check in list(self._known.values()):
            if check["state"] != "weighing" and time.time() - check["made"] > (90 if check["ticket"] else 1) * DAY:
                self.forget(check["id"])

    def forget(self, name):
        check = self.find(name)
        if check["state"] == "weighing":
            raise Trouble("It is still weighing. Wait until it is done.")
        self._known.pop(name, None)
        (self._folder / f"{name}.json").unlink(missing_ok=True)

    def find(self, name):
        if name not in self._known:
            raise LookupError("There is no such check. Without a ticket a check is forgotten after a day.")
        return self._known[name]

    def begin(self, address):
        visitor = Visitor(str(address).strip()[:300], self.practice)
        if len(self._known) > 5000:
            raise Trouble("Too many checks are waiting. Try again tomorrow.")
        check = {"id": secrets.token_urlsafe(12), "root": visitor.root, "start": visitor.start, "proof": secrets.token_hex(8),
                 "made": time.time(), "state": "prove", "trouble": "", "ticket": "", "aside": 0, "pages": [], "more": False, "sway": 0}
        self._known[check["id"]] = check
        self._keep(check)
        return check["id"]

    def weigh(self, name, code):
        """Starts weighing once the person has shown that the site is theirs."""
        check = self.find(name)
        with self._lock:
            if check["state"] == "weighing":
                return
            if sum(c["state"] == "weighing" for c in self._known.values()) >= 4:
                raise Trouble("Four sites are being weighed at the moment. Try again in a few minutes.")
            before, check["state"] = check["state"], "weighing"
        try:
            visitor = Visitor(check["start"], self.practice)
            _, status, _, body, _ = visitor.fetch(f"{check['root']}/weigh-{check['proof']}.txt")
            if status != 200 or body.strip() != check["proof"].encode():
                raise Trouble(f"The file weigh-{check['proof']}.txt is not there yet, or something else is in it.")
            check.update(pages=[], more=False, trouble="", ticket="", aside=0)
            if code:
                check["ticket"], check["aside"] = self._tickets.take(code, MOST - FREE)
        except BaseException:
            check["state"] = before
            raise
        self._keep(check)
        threading.Thread(target=self._work, args=(check, visitor), daemon=True).start()

    def _work(self, check, visitor):
        try:
            self._walk(check, visitor)
            self._settle(check)
            check["state"] = "done"
            self._keep(check)
        except Trouble as trouble:
            self._stop(check, str(trouble))
        except Exception as error:  # whatever a strange site does, the ticket gets its pages back
            self._stop(check, f"The check broke off: {type(error).__name__}. Nothing was taken from the ticket for pages not weighed.")

    def _walk(self, check, visitor):
        rules, most = RobotFileParser(), FREE + check["aside"]
        _, status, _, body, _ = visitor.fetch(check["root"] + "/robots.txt")
        rules.parse(body.decode("utf-8", "replace").splitlines() if status == 200 else [])
        waiting, seen = [check["start"]], {check["start"]}
        while waiting:
            url = waiting.pop(0)
            if not rules.can_fetch("page-weigher", url):
                continue
            if len(check["pages"]) >= most:
                check["more"] = True
                break
            page = visitor.page(url)
            if not page or any(page["url"] == p["url"] for p in check["pages"]):
                continue
            # The second visit shows how much a page sways by itself, for a date or a number that changes each time.
            again = visitor.page(page["url"])
            check["sway"] = max(check["sway"], abs(again["weight"] - page["weight"]) if again else 0)
            check["pages"].append({key: page[key] for key in ("url", "title", "weight")})
            for link in page["links"]:
                if link not in seen and len(seen) < 5000:
                    seen.add(link)
                    waiting.append(link)
        if not check["pages"]:
            raise Trouble("No page could be read there. Either the site did not answer, or its robots.txt keeps programs out.")


class Practice(BaseHTTPRequestHandler):
    """The website of an advice centre that does not exist, to try a check on."""

    pages, protocol_version = {}, "HTTP/1.1"

    def log_message(self, *_):
        pass

    def do_GET(self):
        proof = re.fullmatch(r"/weigh-(\w+)\.txt", self.path)
        page = self.pages.get(self.path.strip("/"))
        if proof:
            body, kind, status = proof[1].encode(), "text/plain", 200
        elif page:
            menu = "".join(f'<li><a href="/{slug}">{html.escape(p["title"])}</a></li>' for slug, p in self.pages.items())
            body, kind, status = (f'<!doctype html><html lang=en><meta charset=utf-8><title>{html.escape(page["title"])}</title><h1>'
                                  f'{html.escape(page["title"])}</h1><p>{html.escape(page["text"])}</p><nav><ul>{menu}</ul></nav></html>'
                                  ).encode(), "text/html; charset=utf-8", 200
        else:
            body, kind, status = b"There is no such page.", "text/plain", 404
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def practice_site(port, path):
    pages = {page["slug"]: page for page in json.loads(path.read_text("utf-8"))}
    server = ThreadingHTTPServer(("127.0.0.1", port), type("Practice", (Practice,), {"pages": pages}))
    server.daemon_threads = True
    return server

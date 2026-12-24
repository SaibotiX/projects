"""Saved versions of web pages, from the Wayback Machine of the Internet Archive.

Asks for the list of saved days once, then for one page at each look, never faster than one request in
PAUSE seconds. The Archive sees this computer's address and which page is asked for; nothing else is sent."""
import gzip, html.parser, re, threading, time, urllib.error, urllib.parse, urllib.request, zlib

HOST = "https://web.archive.org"
AGENT = "Mozilla/5.0 (foldtheyears)"
PAUSE = 1.5
MOST = 4_000_000  # bytes of one page
_turn, _last = threading.Lock(), [0.0]


class Trouble(Exception):
    """Something the person can be told in one sentence. lost: this version will never be readable."""

    def __init__(self, words, lost=False):
        super().__init__(words)
        self.lost = lost


def _get(path, seconds):
    with _turn:
        time.sleep(max(0, _last[0] + PAUSE - time.monotonic()))
        try:
            ask = urllib.request.Request(HOST + path, headers={"User-Agent": AGENT, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(ask, timeout=seconds) as r:
                if urllib.parse.urlsplit(r.url).hostname != "web.archive.org":
                    raise Trouble("The Archive pointed to another site. That is not followed.", True)
                raw, url, kind = r.read(MOST), r.url, r.headers.get_content_charset()
        except urllib.error.HTTPError as e:
            raise Trouble("The Archive asks for a rest. Wait a minute, then try again." if e.code == 429 else
                          "The Archive has no readable page there." if e.code in (403, 404) else
                          f"The Archive answered with error {e.code}. Try again in a moment.", e.code in (403, 404)) from e
        except OSError as e:
            raise Trouble("The Internet Archive does not answer right now. It does that when it was asked a lot; wait a minute, then try again.") from e
        finally:
            _last[0] = time.monotonic()
    if raw[:2] == b"\x1f\x8b":
        try:
            raw = zlib.decompressobj(31).decompress(raw, MOST)
        except zlib.error as e:
            raise Trouble("The saved page is damaged.", True) from e
    return raw, url, kind


def address(typed):
    """What somebody typed, as an address the Archive knows, or Trouble."""
    typed = typed.strip()
    parts = urllib.parse.urlsplit(typed if "://" in typed else "http://" + typed)
    if parts.scheme not in ("http", "https") or not re.fullmatch(r"[^\s@/]+\.[^\s@/.]{2,}", parts.netloc) or len(typed) > 500:
        raise Trouble("That is not the address of a web page. It looks like this: example.com/terms")
    return urllib.parse.urlunsplit(("", parts.netloc, parts.path or "/", parts.query, "")).lstrip("/")


def versions(url, since="", until=""):
    """The saved versions of a page, at most one a day, oldest first, as 14-digit moments. since, until: years."""
    ask = {"url": url, "fl": "timestamp", "filter": "statuscode:200", "collapse": "timestamp:8", "limit": 12000}
    if since:
        ask["from"] = since
    if until:
        ask["to"] = until
    query = urllib.parse.urlencode(ask)
    raw, _, _ = _get("/cdx/search/cdx?" + query, 90)
    found = sorted(set(re.findall(r"^\d{14}$", raw.decode("ascii", "replace"), re.M)))
    if len(found) < 3:
        raise Trouble("The Archive has fewer than three saved versions of this page in that time. Check the address, or take a page that more people visit.")
    return found


class _Lines(html.parser.HTMLParser):
    QUIET = {"script", "style", "noscript", "template", "svg", "option", "title"}
    INLINE = {"a", "b", "i", "em", "strong", "span", "u", "small", "sup", "sub", "font", "abbr", "code", "mark", "wbr"}

    def __init__(self):
        super().__init__()
        self.out, self.quiet = [""], []

    def handle_starttag(self, tag, attrs):
        if tag in self.QUIET:
            self.quiet.append(tag)
        elif tag not in self.INLINE:
            self.out.append("")

    def handle_endtag(self, tag):
        if tag in self.quiet:
            while self.quiet.pop() != tag:
                pass
        elif tag not in self.INLINE:
            self.out.append("")

    def handle_data(self, data):
        if not self.quiet:
            self.out[-1] += data


def lines(source):
    """The words of a page, one line for each block."""
    p = _Lines()
    p.feed(source)
    p.close()
    return [t for t in (" ".join(x.split()) for x in p.out) if t]


def page(url, moment):
    """(moment really delivered, lines) of one saved version."""
    raw, real, kind = _get(f"/web/{moment}id_/http://{url}", 60)
    said = kind or (re.search(rb"charset=[\"']?([\w-]+)", raw[:3000]) or [b"", b"utf-8"])[1].decode()
    try:
        text = raw.decode(said, "replace")
    except LookupError:
        text = raw.decode("utf-8", "replace")
    at = re.search(r"/web/(\d{14})", real)
    return (at[1] if at else moment), lines(text)

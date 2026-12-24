"""Opens one page the person has already visited, once, when they press the button, and picks the
lines that look like an answer. Nothing about the person is sent: no cookies, no referrer."""

import html.parser
import ipaddress
import re
import socket
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .things import tokens

LIMIT = 2_000_000


class NoPage(Exception):
    """Its text is shown to the person."""


def _public(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise NoPage("This page has no address on the web.")
    try:
        found = socket.getaddrinfo(parts.hostname, None, proto=socket.IPPROTO_TCP)
    except OSError:
        raise NoPage(f"{parts.hostname} could not be found. Are you online?") from None
    if not all(ipaddress.ip_address(a[4][0].split("%")[0]).is_global for a in found):
        raise NoPage("This page is inside your own network, so I leave it alone. Open it yourself.")


class _Careful(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    _public(url)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible)",
                                                   "Accept": "text/html"})
    host = urlsplit(url).hostname
    try:
        opener = urllib.request.build_opener(_Careful)
        with opener.open(request, timeout=12) as answer:
            if "html" not in answer.headers.get("Content-Type", ""):
                raise NoPage("That is not a page of text. Open it yourself and write the answer.")
            charset = answer.headers.get_content_charset() or "utf-8"
            return answer.read(LIMIT).decode(charset, "replace")
    except urllib.error.HTTPError as e:
        raise NoPage(f"{host} does not hand its pages to programs (it said {e.code}). "
                     "Open it yourself and write the answer.") from None
    except (OSError, LookupError):
        raise NoPage(f"{host} did not answer. Open it yourself and write the answer.") from None


class _Text(html.parser.HTMLParser):
    SKIP = {"script", "style", "nav", "footer", "header", "aside", "form", "noscript", "svg", "button",
            "sup"}
    NOISE = re.compile(r"\b(reflist|references|navbox|mw-editsection|citation|catlinks|printfooter)\b")
    BREAK = {"p", "div", "li", "h1", "h2", "h3", "h4", "tr", "dd", "dt", "br", "section",
             "table", "ul", "ol", "dl", "blockquote", "figcaption", "main", "article"}

    def __init__(self):
        super().__init__()
        self.blocks, self.senses, self.now = [], [], ""
        self.skipping, self.depth, self.pre, self.lists = None, 0, 0, []

    def flush(self):
        text = self.now.strip("\n") if self.pre else " ".join(self.now.split()).strip(" ·")
        if text.strip():
            self.blocks.append((text, bool(self.pre)))
            if self.lists == ["ol"]:
                self.senses.append(text)
        self.now = ""

    def handle_starttag(self, tag, attrs):
        if self.skipping:
            self.depth += tag == self.skipping
        elif tag in self.SKIP or (tag not in ("html", "body", "br", "img")
                                  and self.NOISE.search(dict(attrs).get("class") or "")):
            self.skipping, self.depth = tag, 1
        elif tag == "pre" or tag in self.BREAK:
            self.flush()
            self.pre += tag == "pre"
            if tag in ("ol", "ul", "dl"):
                self.lists.append(tag)
        elif tag in ("td", "th"):
            self.now += " · "

    def handle_endtag(self, tag):
        if self.skipping:
            self.depth -= tag == self.skipping
            if not self.depth:
                self.skipping = None
        elif tag == "pre" or tag in self.BREAK:
            self.flush()
            self.pre = max(0, self.pre - (tag == "pre"))
            if self.lists and tag == self.lists[-1]:
                self.lists.pop()

    def handle_data(self, data):
        if not self.skipping:
            self.now += data


def from_html(source, questions, word=False):
    """word: the page is a dictionary's, whose numbered senses are the answer."""
    reader = _Text()
    reader.feed(source)
    reader.flush()
    if word and reader.senses:
        return list(dict.fromkeys(s for s in reader.senses if len(s) <= 240))[:6]
    return pick(reader.blocks, questions)


def from_text(text, questions):
    plain = re.sub(r"\*\*|__|^#+ |^[-*] ", "", text, flags=re.M)
    blocks = []
    for i, part in enumerate(re.split(r"^\x60{3}.*$", plain, flags=re.M)):
        blocks += [(line.strip(), i % 2 == 1) for line in part.split("\n") if line.strip()]
    return pick(blocks, questions)


def pick(blocks, questions, most=8):
    """The lines that share most with the question; numbers and commands count extra."""
    wanted = {w for q in questions for w in tokens(q)}
    lines, seen = [], set()
    for text, code in blocks:
        parts = text.splitlines() if code else re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ\d\"“(])", text)
        for part in parts:
            part = part.strip()
            if not (3 if code else 20) <= len(part) <= 240 or part in seen:
                continue
            seen.add(part)
            shared = len(wanted & set(tokens(part)))
            if shared:
                score = shared / len(wanted) * (1 + .25 * bool(re.search(r"\d", part)) + .2 * code) \
                    - len(part) / 1200
                lines.append((-score, len(lines), part))
    return [part for _, _, part in sorted(lines)[:most]]

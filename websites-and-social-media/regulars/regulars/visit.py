"""A visitor opens a page: follows redirects, loads what the page needs, and remembers.

Every use of memory in place of asking the server is written down as a step, because the steps are
the explanation of whatever differs from a first visit.
"""
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree

from . import memory as m
from .wire import Failure, origin

AGENT = "Mozilla/5.0 (compatible; site-check/1.0)"
MOST_HOPS = 20
MOST_FILES = 200
NEEDED = ("script", "module", "style")
RISKY_LINK = re.compile(r"log-?out|sign-?out|delete|remove|unsubscribe", re.I)


def absolute(base, link):
    """The link as an address without fragment, or None if it is not a web address."""
    try:
        p = urlsplit(urljoin(base, link.strip()))
        if p.scheme not in ("http", "https") or not p.hostname:
            return None
        host = p.hostname
        if p.port and p.port != {"http": 80, "https": 443}[p.scheme]:
            host += f":{p.port}"
        return urlunsplit((p.scheme, host, p.path or "/", p.query, ""))
    except ValueError:
        return None


class Page(HTMLParser):
    """What a browser would fetch for a document, and where it links."""

    def __init__(self, base, text):
        super().__init__(convert_charrefs=True)
        self.base, self.files, self.links, self.feeds, self.inline = base, [], [], [], []
        self._script = False
        self.feed(text)

    def _add(self, link, kind, integrity=None):
        url = absolute(self.base, link or "")
        if url and link.strip():
            self.files.append((url, kind, integrity))

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "base" and a.get("href"):
            self.base = urljoin(self.base, a["href"])
        elif tag == "script":
            kind = "module" if a.get("type") == "module" else "script"
            if a.get("src") and a.get("type", "") in ("", "module", "text/javascript",
                                                      "application/javascript"):
                self._add(a["src"], kind, a.get("integrity"))
            self._script = not a.get("src")
        elif tag == "link" and a.get("href"):
            rel = a.get("rel", "").lower().split()
            if "stylesheet" in rel and "alternate" not in rel:
                self._add(a["href"], "style", a.get("integrity"))
            elif "modulepreload" in rel:
                self._add(a["href"], "module", a.get("integrity"))
            elif "alternate" in rel and a.get("type", "").lower() in (
                    "application/rss+xml", "application/atom+xml"):
                url = absolute(self.base, a["href"])
                if url:
                    self.feeds.append(url)
        elif tag == "img" and a.get("src"):
            self._add(a["src"], "image")
        elif tag == "a" and a.get("href"):
            url = absolute(self.base, a["href"])
            if url:
                self.links.append(url)

    def handle_endtag(self, tag):
        if tag == "script":
            self._script = False

    def handle_data(self, data):
        if self._script:
            self.inline.append(data)


def style_needs(url, data):
    """Style sheets imported by a style sheet."""
    names = re.findall(r'@import\s+(?:url\()?["\']?([^"\')\s;]+)', data.decode("utf-8", "replace"))
    return [u for u in (absolute(url, n) for n in names) if u]


def read_page(url, data):
    return Page(url, data.decode("utf-8", "replace"))


def script_needs(url, page, data):
    """(files loaded at once, files loaded later, service workers) named literally in a script.

    Imports are relative to the script, a service worker is relative to its page.
    """
    text = data.decode("utf-8", "replace")
    at_once = re.findall(r'(?:^|[;\n}])\s*(?:import|export)\b[^;"\'()]*["\']([^"\']+)["\']', text)
    later = re.findall(r'\bimport\s*\(\s*["\'`]([^"\'`$]+)["\'`]\s*\)', text)
    workers = re.findall(r'serviceWorker\s*\.\s*register\s*\(\s*["\'`]([^"\'`$]+)["\'`]', text)

    def files(names):
        return [u for u in (absolute(url, n) for n in names if re.match(r"\.{0,2}/|https?:", n)) if u]
    return files(at_once), files(later), [u for u in (absolute(page, w) for w in workers) if u]


def feed_entries(data):
    """{entry id: title} of an RSS or Atom feed, or None if it is not one."""
    if not re.search(rb"<(rss|feed|rdf:RDF)\b", data[:3000]):
        return None
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        return None
    entries = {}
    for item in root.iter():
        if item.tag.rpartition("}")[2] not in ("item", "entry"):
            continue
        part, link = {}, ""
        for child in item:
            name = child.tag.rpartition("}")[2]
            part.setdefault(name, (child.text or "").strip())
            if name == "link":
                link = link or child.get("href") or (child.text or "").strip()
        key = part.get("guid") or part.get("id") or link or part.get("title")
        if key:
            entries[key] = part.get("title") or link
    return entries


class Browser:
    def __init__(self, world, memory, now, engine="chromium"):
        self.world, self.memory, self.now, self.engine = world, memory, now, engine

    def _dial(self, url, steps):
        """Where this visitor connects: the address it still remembers, or a fresh lookup."""
        host, name = urlsplit(url).hostname, origin(url)
        held = self.memory["dns"].get(name)
        try:
            found = self.world.lookup(url)
        except Failure:
            if not held or self.now >= held["until"]:
                raise
            found = None
        if held and self.now < held["until"] and held["address"] and (
                found is None or found["address"] and found["address"] != held["address"]):
            steps.append({"by": "address", "of": host, "at": held["at"], "until": held["until"],
                          "words": f"{host} is {held['address']}, lifetime {held['ttl']} s"})
            return held["dial"], held.get("ca")
        if found["address"]:
            self.memory["dns"][name] = {"address": found["address"], "ttl": found["ttl"],
                                        "dial": found["dial"], "ca": found["ca"], "at": self.now,
                                        "until": self.now + found["ttl"]}
        return found["dial"], found["ca"]

    def _answer(self, url, steps):
        """One address, no redirects: (status, headers, body hash, where it came from)."""
        headers = {"User-Agent": AGENT, "Accept": "*/*"}
        cookies = m.cookies_for(self.memory, url, self.now)
        if cookies:
            headers["Cookie"] = "; ".join(f"{c['name']}={c['value']}" for c in cookies)
        entry, fresh = m.usable_answer(self.memory, url, headers, self.now, self.engine)
        if entry:
            step = {"by": "stored answer", "of": url, "at": entry["at"], "until": entry["until"],
                    "words": f"{entry['status']}; {entry['words']}"}
            if fresh:
                steps.append(step)
                return entry["status"], entry["headers"], entry["body"], "memory"
            tag = m.header(entry["headers"], "ETag")
            changed = m.header(entry["headers"], "Last-Modified")
            if tag:
                headers["If-None-Match"] = tag
            if changed:
                headers["If-Modified-Since"] = changed
        dial, ca = self._dial(url, steps)
        status, got, body = self.world.ask(url, dial, headers, ca)
        if url.startswith("https:"):
            m.remember_https_only(self.memory, urlsplit(url).hostname, got, self.now)
        m.wipe(self.memory, url, got)
        m.remember_cookies(self.memory, url, got, self.now)
        if cookies:
            steps.append({"by": "cookies", "of": urlsplit(url).hostname, "at": cookies[0]["at"],
                          "until": max(m.FOREVER if c["until"] is None else c["until"] for c in cookies),
                          "words": "sent " + ", ".join(sorted({c["name"] for c in cookies}))})
        if status == 304 and entry:
            newer = {k.lower() for k, _ in got} - {"content-length", "content-encoding"}
            kept = [h for h in entry["headers"] if h[0].lower() not in newer]
            merged = kept + [h for h in got if h[0].lower() in newer]
            status, body = entry["status"], entry["body"]
            m.remember_answer(self.memory, url, status, merged, body, headers, self.now)
            steps.append({"by": "304", "of": url, "at": entry["at"], "until": m.FOREVER,
                          "words": "the server said 304 Not Modified to "
                                   + (f"ETag {tag}" if tag else f"Last-Modified {changed}")})
            return status, merged, body, "304"
        m.remember_answer(self.memory, url, status, got, body, headers, self.now)
        return status, got, body, "server"

    def fetch(self, url):
        """Follow redirects from url. outcome is ok, or what the visitor sees instead."""
        steps, passed = [], []
        result = {"asked": url, "final": url, "outcome": "ok", "status": None, "body": None,
                  "source": None, "headers": [], "steps": steps}
        for _ in range(MOST_HOPS):
            rule = url.startswith("http:") and m.https_only_rule(
                self.memory, urlsplit(url).hostname, self.now)
            if rule:
                name, held = rule
                steps.append({"by": "https only", "of": name, "at": held["at"],
                              "until": held["until"],
                              "words": f"Strict-Transport-Security: {held['words']}"})
                url = m.upgraded(url)
            result["final"] = url
            if not self.world.is_own(url):
                result["outcome"] = "leaves the site"
                return result
            try:
                status, headers, body, source = self._answer(url, steps)
            except Failure as failure:
                result["outcome"] = str(failure)
                return result
            target = m.header(headers, "Location")
            if status in m.REDIRECTS and target:
                passed.append(url)
                url = absolute(url, target)
                if url is None:
                    result["outcome"] = f"redirect to an address no browser opens: {target}"
                    return result
                continue
            result.update(status=status, headers=headers, body=body, source=source)
            if status >= 400:
                result["outcome"] = f"status {status}"
            return result
        circle = list(dict.fromkeys(passed))  # Chrome gives up here too; its server sees one request
        result["outcome"] = "endless redirect: " + " -> ".join(circle[:4] + circle[:1])
        return result

    def file(self, url, kind, integrity=None):
        """A part of a page. A script or style that arrives as a web page counts as failed."""
        got = self.fetch(url)
        got["kind"] = kind
        if got["outcome"] == "ok" and kind in NEEDED:
            told = (m.header(got["headers"], "Content-Type") or "").split(";")[0].strip().lower()
            if told == "text/html":
                got["outcome"] = f"a web page instead of a {kind}"
            elif integrity and not self._intact(got["body"], integrity):
                got["outcome"] = "blocked: the bytes do not match the page's integrity hash"
        return got

    def _intact(self, body, integrity):
        import base64
        import hashlib
        rank = {"sha256": 1, "sha384": 2, "sha512": 3}
        marks = [x.split("?")[0].partition("-") for x in integrity.split()]
        marks = [(a, h) for a, _, h in marks if a in rank]
        if not marks:
            return True
        best = max(rank[a] for a, _ in marks)
        data = self.world.bodies.get(body)
        return any(rank[a] == best and base64.b64encode(hashlib.new(a, data).digest()).decode() == h
                   for a, h in marks)

    def open(self, url):
        """Open a page with everything it needs."""
        page = self.fetch(url)
        page.update(files={}, later=[], links=[], feeds=[], workers=[], entries=None)
        if page["outcome"] != "ok":
            return page
        bodies = self.world.bodies
        page["entries"] = bodies.once(feed_entries, page["body"])
        told = (m.header(page["headers"], "Content-Type") or "text/html").lower()
        if page["entries"] is not None or "html" not in told:
            return page
        parsed = bodies.once(read_page, page["body"], page["final"])
        page["links"], page["feeds"] = parsed.links, parsed.feeds
        waiting = list(parsed.files)
        for text in parsed.inline:
            at_once, later, workers = script_needs(parsed.base, page["final"], text.encode())
            waiting += [(u, "module", None) for u in at_once]
            page["later"] += later
            page["workers"] += workers
        while waiting and len(page["files"]) < MOST_FILES:
            link, kind, integrity = waiting.pop(0)
            if link in page["files"] or not self.world.is_own(link):
                continue
            got = page["files"][link] = self.file(link, kind, integrity)
            if got["outcome"] != "ok" or kind == "image":
                continue
            if kind == "style":
                waiting += [(u, "style", None)
                            for u in bodies.once(style_needs, got["body"], got["final"])]
            else:
                at_once, later, workers = bodies.once(script_needs, got["body"], got["final"],
                                                      page["final"])
                page["workers"] += workers
                waiting += [(u, "module", None) for u in at_once]
                page["later"] += later
        page["later"] = [u for u in dict.fromkeys(page["later"])
                         if u not in page["files"] and self.world.is_own(u)]
        return page

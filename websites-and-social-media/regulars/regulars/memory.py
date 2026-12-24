"""What one visitor's browser remembers of a site, and for how long, on a clock we choose.

A memory is plain JSON data so it can be stored and copied. Times are seconds since 1970 on the
visitor's clock. FOREVER marks what does not expire by itself.
"""
import copy
import re
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit, urlunsplit

FOREVER = 1e15
REDIRECTS = (301, 302, 303, 307, 308)
# Chrome keeps these until evicted when the server names no lifetime.
KEPT_WITHOUT_LIFETIME = (300, 301, 308, 410)


def empty():
    return {"dns": {}, "hsts": {}, "cache": {}, "cookies": [], "known": {}, "lazy": {},
            "feeds": {}, "workers": {}}


def clone(memory):
    """A copy that can live on by itself. What is filed in a memory is replaced, never changed."""
    return {part: copy.copy(filed) for part, filed in memory.items()}


def header(headers, name, default=None):
    values = [v for k, v in headers if k.lower() == name.lower()]
    return ", ".join(values) if values else default


def http_date(text):
    try:
        return parsedate_to_datetime(text).timestamp()
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


def directives(text):
    found = {}
    for name, quoted, plain in re.findall(r'([\w-]+)(?:\s*=\s*(?:"([^"]*)"|([^\s,;"]+)))?', text or ""):
        found.setdefault(name.lower(), quoted or plain)
    return found


def seconds(text):
    try:
        return max(0, int(text))
    except (TypeError, ValueError):
        return 0


# --- HTTP cache (RFC 9111, as a private browser cache) ---

def lifetime(status, headers, received):
    """(seconds this answer may be reused without asking, the words that say so)."""
    control = header(headers, "Cache-Control")
    rules = directives(control)
    if "no-cache" in rules or "no-store" in rules:
        return 0, f"Cache-Control: {control}"
    if "max-age" in rules:
        return seconds(rules["max-age"]), f"Cache-Control: {control}"
    date = http_date(header(headers, "Date")) or received
    expires = header(headers, "Expires")
    if expires is not None:
        return max(0, (http_date(expires) or date) - date), f"Expires: {expires}"
    if "no-cache" in (header(headers, "Pragma") or "").lower():
        return 0, "Pragma: no-cache"
    if status in KEPT_WITHOUT_LIFETIME:
        return FOREVER, f"status {status} without a lifetime"
    changed = http_date(header(headers, "Last-Modified"))
    if status in (200, 203, 206) and changed and changed < date:
        return (date - changed) * 0.1, "no lifetime given; browsers take a tenth of the file's age"
    return 0, "no lifetime given"


def remember_answer(memory, url, status, headers, body, request_headers, now):
    rules = directives(header(headers, "Cache-Control"))
    vary = (header(headers, "Vary") or "").lower()
    if "no-store" in rules or vary.strip() == "*":
        memory["cache"].pop(url, None)
        return
    span, words = lifetime(status, headers, now)
    if not span and not header(headers, "ETag") and not header(headers, "Last-Modified"):
        memory["cache"].pop(url, None)
        return
    names = [n.strip() for n in vary.split(",") if n.strip()]
    lowered = {k.lower(): v for k, v in request_headers.items()}
    until = FOREVER if span >= FOREVER else now + span - seconds(header(headers, "Age"))
    memory["cache"][url] = {
        "status": status, "headers": headers, "body": body, "at": now, "until": until,
        "grace": seconds(rules.get("stale-while-revalidate")), "words": words,
        "vary": {n: lowered.get(n, "") for n in names}}


def usable_answer(memory, url, request_headers, now, engine):
    """(entry, fresh) for a stored answer that matches this request, or (None, False)."""
    entry = memory["cache"].get(url)
    if not entry:
        return None, False
    # Measured (tests/browsers.py): restarted, Firefox asks again for these whatever their lifetime.
    if engine == "firefox" and entry["status"] in (301, 308, 404):
        return None, False
    lowered = {k.lower(): v for k, v in request_headers.items()}
    if any(lowered.get(name, "") != value for name, value in entry["vary"].items()):
        return None, False
    return entry, now < entry["until"]


# --- HTTPS only (RFC 6797) ---

def remember_https_only(memory, host, headers, now):
    text = header(headers, "Strict-Transport-Security")
    if text is None or re.fullmatch(r"[\d.]+|\[.*\]", host):
        return
    rules = directives(text)
    if "max-age" not in rules:
        return
    if seconds(rules["max-age"]) == 0:
        memory["hsts"].pop(host, None)
        return
    memory["hsts"][host] = {"until": now + seconds(rules["max-age"]), "at": now, "words": text,
                            "subdomains": "includesubdomains" in rules, "preload": "preload" in rules}


def https_only_rule(memory, host, now):
    parts = host.split(".")
    for i in range(len(parts)):
        name = ".".join(parts[i:])
        rule = memory["hsts"].get(name)
        if rule and now < rule["until"] and (i == 0 or rule["subdomains"]):
            return name, rule
    return None


def upgraded(url):
    p = urlsplit(url)
    host = p.hostname if p.port in (None, 80) else f"{p.hostname}:{p.port}"
    return urlunsplit(("https", host, p.path or "/", p.query, ""))


# --- Cookies (RFC 6265) ---

def remember_cookies(memory, url, headers, now):
    p = urlsplit(url)
    for name, line in headers:
        if name.lower() != "set-cookie":
            continue
        first, *rest = line.split(";")
        key, eq, value = first.partition("=")
        if not eq or not key.strip():
            continue
        marks = {}
        for part in rest:
            k, _, v = part.partition("=")
            marks[k.strip().lower()] = v.strip()
        domain = marks.get("domain", "").lstrip(".").lower()
        if domain and not (p.hostname == domain or p.hostname.endswith("." + domain)):
            continue
        if domain and "." not in domain:
            continue
        path = marks.get("path", "")
        if not path.startswith("/"):
            path = p.path.rsplit("/", 1)[0] or "/"
        until = None  # a session cookie: gone when the browser closes
        if re.fullmatch(r"-?\d+", marks.get("max-age", "")):
            until = now + int(marks["max-age"])
        elif http_date(marks.get("expires")):
            sent = http_date(header(headers, "Date")) or now
            until = now + http_date(marks["expires"]) - sent
        cookie = {"name": key.strip(), "value": value.strip(), "host": domain or p.hostname,
                  "exact": not domain, "path": path, "secure": "secure" in marks,
                  "until": until, "at": now}
        same = ("name", "host", "exact", "path")
        memory["cookies"] = [c for c in memory["cookies"] if any(c[k] != cookie[k] for k in same)]
        if until is None or until > now:
            memory["cookies"].append(cookie)


def cookies_for(memory, url, now):
    p = urlsplit(url)
    path = p.path or "/"
    chosen = []
    for c in memory["cookies"]:
        host_ok = p.hostname == c["host"] or (not c["exact"] and p.hostname.endswith("." + c["host"]))
        root = c["path"].rstrip("/")
        path_ok = path == c["path"] or path.startswith(root + "/")
        if host_ok and path_ok and (c["until"] is None or now < c["until"]) \
                and (p.scheme == "https" or not c["secure"]):
            chosen.append(c)
    return sorted(chosen, key=lambda c: (-len(c["path"]), c["at"]))


# --- Leaving and wiping ---

def close_browser(memory):
    memory["cookies"] = [c for c in memory["cookies"] if c["until"] is not None]


def wipe(memory, url, headers):
    """Clear-Site-Data, which browsers obey over HTTPS only."""
    p = urlsplit(url)
    text = header(headers, "Clear-Site-Data")
    if not text or p.scheme != "https":
        return
    kinds = set(re.findall(r'"([^"]+)"', text))
    if kinds & {"cache", "*"}:
        memory["cache"] = {u: e for u, e in memory["cache"].items()
                           if urlsplit(u)[:2] != p[:2]}
    if kinds & {"cookies", "*"}:
        memory["cookies"] = [c for c in memory["cookies"] if not (
            p.hostname == c["host"] or p.hostname.endswith("." + c["host"])
            or c["host"].endswith("." + p.hostname))]
    if kinds & {"storage", "*"}:
        memory["workers"] = {u: w for u, w in memory["workers"].items()
                             if urlsplit(u)[:2] != p[:2]}


def expiries(memory, now):
    """Every moment after now at which this visitor forgets something."""
    times = set()
    for rule in list(memory["dns"].values()) + list(memory["hsts"].values()):
        times.add(rule["until"])
    for entry in memory["cache"].values():
        times.add(entry["until"])
        if entry["grace"] and entry["until"] < FOREVER:
            times.add(entry["until"] + entry["grace"])
    times.update(c["until"] for c in memory["cookies"] if c["until"] is not None)
    return sorted({int(t) + 1 for t in times if now < t < FOREVER})

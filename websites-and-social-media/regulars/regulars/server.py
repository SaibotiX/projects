"""The tools an agent sees, over the Model Context Protocol on standard input and output."""
import json
import os
import sys
import time
import traceback

from .compare import MEANING, day, promises, return_visits
from .store import Site, moment
from .wire import RouteError

HOME = os.environ.get("REGULARS_HOME") or os.path.expanduser("~/.local/share/regulars")

INSTRUCTIONS = """Every check you make of a website is a first visit. Real visitors come back with
redirects, HTTPS-only rules, addresses, files and cookies that earlier versions put in their
browsers, and those can break where you see a working site. Your server's log does not show it.
Call remember while a version is live, before you replace it. Then call return_visits with the new
version on a local port, before it goes live. If the old version was never remembered but you still
have it (git, a backup), serve it locally and call remember with last_live."""

ROUTES = {
    "type": "object",
    "description": "Where to dial for each origin, so a version on a local port is visited under its "
                   "real name. {\"https://example.org\": {\"dial\": \"http://127.0.0.1:8080\"}, "
                   "\"http://example.org\": {\"dial\": \"off\"}}. Give every origin that has an "
                   "answer; a missing scheme of a named host counts as off. Leave routes out to visit "
                   "the live site.",
    "additionalProperties": {
        "type": "object", "required": ["dial"], "additionalProperties": False,
        "properties": {
            "dial": {"type": "string", "description": "http://host:port (for an https origin this means "
                     "TLS is ended in front of it with a good certificate), https://host:port (the "
                     "certificate is checked against the real name), or off"},
            "address": {"type": "string", "description": "Public IP this origin has in DNS in this "
                        "version. Give it in both versions when a server moves"},
            "ttl": {"type": "integer", "description": "DNS lifetime in seconds; 3600 if left out"},
            "ca": {"type": "string", "description": "Path of a CA file for an https dial"}}}}

SITE = {"type": "string", "description": "Your name for the site, for example example.org"}

TOOLS = [
    {"name": "remember",
     "description": "Send a visitor to the version that is live now (or an older one you serve "
                    "locally) and keep what its browser holds afterwards. Follows links and feeds; "
                    "sends only GET.",
     "inputSchema": {"type": "object", "required": ["site", "urls"], "additionalProperties": False,
                     "properties": {
                         "site": SITE,
                         "urls": {"type": "array", "items": {"type": "string"}, "minItems": 1,
                                  "description": "Addresses people open, with every scheme and host "
                                                 "they use, http:// ones included"},
                         "routes": ROUTES,
                         "last_live": {"type": "string", "description": "When this version was last "
                                       "public, if not now: 2026-05-01T12:00:00Z or '3 days ago'"},
                         "max_pages": {"type": "integer", "minimum": 1, "maximum": 100, "default": 15},
                         "cookies": {"type": "array", "items": {"type": "string"},
                                     "description": "Set-Cookie lines this visitor already holds, for "
                                     "example a lasting login of a test account. Kept on disk in plain "
                                     "text"}}}},
    {"name": "return_visits",
     "description": "Send all remembered visitors to a new version and report only where they fare "
                    "worse than a first visit: what they see, which earlier words of the server cause "
                    "it, in which browsers, and when it ends by itself. An empty list means none did.",
     "inputSchema": {"type": "object", "required": ["site"], "additionalProperties": False,
                     "properties": {
                         "site": SITE, "routes": ROUTES,
                         "at": {"type": "string", "description": "When the new version goes live; now "
                                "if left out"}}}},
    {"name": "promises",
     "description": "List what browsers still hold from every remembered version of the site, and "
                    "until when. These bind the site even after the configuration has changed.",
     "inputSchema": {"type": "object", "required": ["site"], "additionalProperties": False,
                     "properties": {"site": SITE, "at": {"type": "string"}}}},
    {"name": "forget",
     "description": "Delete everything kept about a site.",
     "inputSchema": {"type": "object", "required": ["site"], "additionalProperties": False,
                     "properties": {"site": SITE}}},
]


def known_site(name):
    site = Site(HOME, name)
    if not site.known():
        raise ValueError(f"nobody has visited {name} yet: call remember first")
    return site


def remember(site, urls, routes=None, last_live=None, max_pages=15, cookies=()):
    when = moment(last_live, time.time())
    if when > time.time() + 60:
        raise ValueError("last_live lies in the future")
    kept = Site(HOME, site)
    guest, seen = kept.remember(urls, routes, when, max_pages, cookies)
    held = guest["memory"]
    return {"visitor": guest["name"], "visitors_kept": len(kept.guests),
            "pages": len(held["known"]), "files": len(held["cache"]), "feeds": len(held["feeds"]),
            "files_loaded_later": len(held["lazy"]), "service_workers": len(held["workers"]),
            "failed_already": {u: p["outcome"] for u, p in seen.items() if p["outcome"] != "ok"},
            "holds": promises([guest], when)}


def visits(site, routes=None, at=None):
    kept = known_site(site)
    now = moment(at, time.time())
    guests = kept.everyone(now)
    if not guests:
        raise ValueError("every remembered visit is later than 'at'")
    findings, tried = return_visits(guests, routes, kept.hosts, kept.bodies, now)
    kinds = {f["kind"] for f in findings}
    answer = {"findings": findings, "meaning": {k: v for k, v in MEANING.items() if k in kinds},
              "tried": tried, "from": day(now)}
    if any(g["memory"]["workers"] for g in guests):
        answer["not_judged"] = "a service worker is installed; what it serves from its own store was not run"
    return answer


def forget(site):
    known_site(site).forget()
    return {"forgotten": site}


CALLS = {"remember": remember, "return_visits": visits, "forget": forget,
         "promises": lambda site, at=None: {
             "held": promises(known_site(site).everyone(moment(at, time.time())),
                              moment(at, time.time()))}}


def call(name, arguments):
    tool = next((t for t in TOOLS if t["name"] == name), None)
    if not tool:
        raise ValueError(f"no tool named {name}")
    schema = tool["inputSchema"]
    extra = set(arguments) - set(schema["properties"])
    missing = [k for k in schema["required"] if k not in arguments]
    if extra or missing:
        raise ValueError(f"unknown arguments: {sorted(extra)}; missing: {missing}")
    return CALLS[name](**arguments)


def answer(request):
    method, params = request.get("method"), request.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS,
                "serverInfo": {"name": "regulars", "version": "1.0.0"}}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "ping":
        return {}
    if method == "tools/call":
        try:
            result, bad = call(params.get("name"), params.get("arguments") or {}), False
        except (ValueError, TypeError, RouteError) as e:
            result, bad = {"error": str(e)}, True
        except Exception as e:  # a defect here must reach the agent, not end the session
            traceback.print_exc()
            result, bad = {"error": f"defect in regulars: {type(e).__name__}: {e}"}, True
        return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                "isError": bad}
    return None


def main():
    os.makedirs(HOME, exist_ok=True)
    os.chmod(HOME, 0o700)
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            request = json.loads(line)
        except ValueError:
            reply = {"id": None, "error": {"code": -32700, "message": "not JSON"}}
        else:
            if "id" not in request:
                continue
            result = answer(request)
            reply = {"id": request["id"], "result": result} if result is not None else {
                "id": request["id"], "error": {"code": -32601, "message": "unknown method"}}
        print(json.dumps({"jsonrpc": "2.0", **reply}), flush=True)

"""The visitors of each site, kept on disk between the agent's sessions."""
import hashlib
import json
import os
import re
import shutil
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from . import memory as m
from .compare import day
from .visit import RISKY_LINK, Browser, absolute
from .wire import Bodies, World

MOST_GUESTS = 40


def moment(text, default):
    """A time given as 2026-05-01, 2026-05-01T12:00:00Z or '3 days ago'."""
    if not text:
        return default
    ago = re.fullmatch(r"\s*(\d+)\s*(minute|hour|day|week)s?\s+ago\s*", text)
    if ago:
        size = {"minute": 60, "hour": 3600, "day": 86400, "week": 604800}[ago[2]]
        return time.time() - int(ago[1]) * size
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"time {text!r}: write 2026-05-01T12:00:00Z or '3 days ago'")
    return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)).timestamp()


class Site:
    def __init__(self, home, name):
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", name or "") or name.startswith("."):
            raise ValueError("site: a name of letters, digits, dots and dashes, like example.org")
        self.folder = os.path.join(home, name)
        self.path = os.path.join(self.folder, "visitors.json")
        self.hosts, self.guests, self.constant = [], [], None
        if os.path.exists(self.path):
            with open(self.path) as f:
                kept = json.load(f)
            self.hosts, self.guests, self.constant = kept["hosts"], kept["guests"], kept["constant"]
        self.bodies = Bodies()
        if self.known():
            self.bodies = Bodies(os.path.join(self.folder, "bodies"))

    def known(self):
        return os.path.exists(self.path)

    def everyone(self, until):
        people = self.guests + ([self.constant] if self.constant and self.constant["visits"] > 1 else [])
        return [g for g in people if g["last"] <= until]

    def remember(self, urls, routes, when, most_pages, cookies):
        """One new visitor comes now, and the visitor who comes every time comes again."""
        starts = [absolute(u, "") for u in urls]
        if not starts or None in starts:
            raise ValueError("urls: full addresses like https://example.org/")
        hosts = sorted(set(self.hosts) | {urlsplit(u).hostname for u in starts})
        os.makedirs(os.path.join(self.folder, "bodies"), exist_ok=True)
        self.bodies = Bodies(os.path.join(self.folder, "bodies"), keep=True)
        world = World(routes, hosts, self.bodies)
        guest = {"name": f"last here {day(when)}", "first": when, "last": when, "visits": 1,
                 "memory": m.empty()}
        seen = self._walk(world, guest["memory"], starts, when, most_pages, cookies)
        if not any(p["status"] or p["outcome"] == "leaves the site" for p in seen.values()):
            troubles = "; ".join(f"{u}: {p['outcome']}" for u, p in list(seen.items())[:3])
            raise ValueError(f"no page could be opened, so there is nothing to remember. {troubles}")
        guest["print"] = self._print(guest["memory"])
        self.hosts = hosts
        self.guests = [g for g in self.guests if g["print"] != guest["print"] or g["last"] > when]
        self.guests = sorted(self.guests + [guest], key=lambda g: g["last"])[-MOST_GUESTS:]
        if self.constant is None or self.constant["last"] <= when:
            c = self.constant or {**guest, "visits": 0, "memory": m.empty()}
            m.close_browser(c["memory"])
            self._walk(world, c["memory"], starts, when, most_pages, cookies)
            c["visits"] += 1
            c["last"] = when
            c["name"] = f"came {c['visits']} times, {day(c['first'])} to {day(when)}"
            self.constant = c
        self._save()
        return guest, seen

    def _walk(self, world, memory, starts, when, most_pages, cookies):
        browser = Browser(world, memory, when)
        for url in starts[:1]:
            m.remember_cookies(memory, url, [["Set-Cookie", c] for c in cookies], when)
        waiting, seen = list(dict.fromkeys(starts)), {}
        while waiting and len(seen) < max(most_pages, len(starts)):
            url = waiting.pop(0)
            page = seen[url] = browser.open(url)
            memory["known"][url] = {"outcome": page["outcome"], "final": page["final"]}
            if page["outcome"] != "ok":
                continue
            for later in page["later"]:
                if Browser(world, m.empty(), when).file(later, "module")["outcome"] == "ok":
                    memory["lazy"][later] = url
            for worker in page["workers"]:
                p = urlsplit(worker)
                if p.scheme == "https" or p.hostname in ("localhost", "127.0.0.1"):
                    memory["workers"][worker] = url
            if page["entries"] is not None:
                memory["feeds"][url] = page["entries"]
            for link in page["feeds"]:
                if link not in memory["feeds"] and world.is_own(link):
                    entries = Browser(world, m.empty(), when).open(link)["entries"]
                    if entries is not None:
                        memory["feeds"][link] = entries
            waiting += [u for u in page["links"] if u not in seen and u not in waiting
                        and world.is_own(u) and not RISKY_LINK.search(u)]
        # Broken links on the earlier version are not addresses a visitor would come back to.
        for url in [u for u, k in memory["known"].items() if k["outcome"] != "ok" and u not in starts]:
            del memory["known"][url]
        return seen

    @staticmethod
    def _print(memory):
        """Two visitors who were told the same things have the same print, whenever they came."""
        told = {
            "cache": sorted((u, e["status"], e["body"], e["words"]) for u, e in memory["cache"].items()),
            "hsts": sorted((h, r["words"]) for h, r in memory["hsts"].items()),
            "dns": sorted((h, r["address"], r["ttl"]) for h, r in memory["dns"].items()),
            "cookies": sorted((c["name"], c["host"], c["path"]) for c in memory["cookies"]),
            "rest": [sorted(memory["known"]), sorted(memory["lazy"]), sorted(memory["workers"]),
                     sorted((u, sorted(e)) for u, e in memory["feeds"].items())]}
        return hashlib.sha256(json.dumps(told).encode()).hexdigest()[:16]

    def _save(self):
        with open(self.path + ".part", "w") as f:
            json.dump({"hosts": self.hosts, "guests": self.guests, "constant": self.constant}, f)
        os.replace(self.path + ".part", self.path)
        used = {e["body"] for g in self.guests + [self.constant] for e in g["memory"]["cache"].values()}
        folder = os.path.join(self.folder, "bodies")
        for name in os.listdir(folder):
            if name not in used:
                os.remove(os.path.join(folder, name))

    def forget(self):
        shutil.rmtree(self.folder)

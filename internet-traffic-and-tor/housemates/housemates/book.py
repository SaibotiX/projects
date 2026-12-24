"""The address book: who is behind a name, and what is known to break without it. It is looked up here, in the flat;
the seller hands everybody the same whole book and never learns which names were looked up."""

import gzip
import http.client
import json
import os
import re
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent

# What usually happens when names of a kind are refused. A rule of thumb in our own words, and called one.
USUALLY = {
    "advertising": "usually nothing you would miss: advertising, and counting who saw it",
    "measuring": "usually nothing you would miss: they count and measure",
    "company": "often updates, the app, or use from outside the home",
    "video": "often the films or videos that come from there",
    "social": "what you use of it",
    "contact": "usually nothing but help windows and newsletters",
    "helper": "often something the thing needs to work at all",
    "rented": "that depends on who rents it, and nobody can tell from outside",
}
KIND_WORDS = {
    "advertising": "advertising", "measuring": "counting and measuring what people do", "company": "a company",
    "video": "films and videos", "social": "a social network or comments", "contact": "contact with customers",
    "helper": "something that other services lean on", "rented": "computers that others rent",
}


def _suffixes():
    plain, wild, spared = set(), set(), set()
    for line in (HERE / "housemates" / "public_suffixes.dat").read_text("utf-8").splitlines():
        rule = line.strip()
        if rule and not rule.startswith("//"):
            rule = rule.encode("idna").decode() if not rule.isascii() and "*" not in rule else rule
            (wild if rule.startswith("*.") else spared if rule.startswith("!") else plain).add(rule.lstrip("*!."))
    return plain, wild, spared


_PLAIN, _WILD, _SPARED = _suffixes()


def registrable(name):
    """The part of a name that somebody owns: relay.shop.co.uk belongs to shop.co.uk. None for a bare suffix."""
    parts = name.lower().rstrip(".").split(".")
    for start in range(len(parts)):
        rest = ".".join(parts[start:])
        if rest in _SPARED:
            return rest
        if rest in _PLAIN or ".".join(parts[start + 1:]) in _WILD:
            return ".".join(parts[start - 1:]) if start else None
    return ".".join(parts[-2:]) if len(parts) > 1 else None


def is_address(name):
    return bool(re.fullmatch(r"[\d.]+|[0-9a-f:]*:[0-9a-f:]*", name))


def _several(things):
    return things[0] if len(things) == 1 else ", ".join(things[:-1]) + " and " + things[-1]


class Book:
    def __init__(self, folder):
        """The bought book lies in the folder of the flat. Without one there are only the free pages."""
        self._bought = Path(folder) / "book.json.gz"
        self._always = [json.loads((HERE / "book" / "practice.json").read_text("utf-8"))]
        self.load()

    def load(self):
        self.whole = self._bought.exists()
        text = gzip.decompress(self._bought.read_bytes()) if self.whole else (HERE / "book" / "free.json").read_bytes()
        book = json.loads(text)
        self.made, self.shelves = book["made"], self._always + book["shelves"]
        self.size = len({name for shelf in book["shelves"] for name in shelf["entries"]})

    def _find(self, name):
        """Every shelf that knows the name or something above it; the closest match of each."""
        parts = name.split(".")
        for shelf in self.shelves:
            for start in range(len(parts) - 1):
                suffix = ".".join(parts[start:])
                if suffix in shelf["entries"]:
                    yield suffix, shelf["entries"][suffix], shelf
                    break

    def who(self, name):
        """Who gets a letter that goes to this name. 'id' is what a house rule holds on to."""
        name = name.lower().rstrip(".")
        if is_address(name):
            return {"id": name, "name": name, "under": name, "kind": "address", "known": False}
        home = registrable(name) or name
        for suffix, entry, shelf in sorted(self._find(name), key=lambda f: -len(f[0])):
            if "who" not in entry:
                continue
            party = {"id": f"{entry['who']}/{entry['kind']}", "name": entry["who"], "kind": entry["kind"], "known": True,
                     "under": suffix, "what": entry.get("what"), "owner": entry.get("owner"), "source": shelf["source"], "breaks": entry.get("breaks")}
            if entry["kind"] == "rented":  # the landlord is known, the tenant is not: two tenants must not share a rule
                party |= {"id": name, "name": name, "under": name, "landlord": entry["who"]}
            return party
        return {"id": home, "name": home, "under": home, "kind": "unknown", "known": False}

    def about(self, name):
        """The page for one name in words: who they are, and what breaks, each with where it is from."""
        party = self.who(name)
        if party["kind"] == "address":
            who = "An address without a name. The book lists names only, so it cannot say whose it is."
        elif not party["known"]:
            who = (f"The book does not know {party['name']}." if self.whole else
                   f"I know only the name, {party['name']}. The free pages do not say who that is; the whole address book may.")
        elif party["kind"] == "rented":
            who = f"A rented computer at {party['landlord']}. Who rents it cannot be seen."
        else:
            what = party["what"] or KIND_WORDS.get(party["kind"], "")
            who = f"{party['name']}" + (f", which belongs to {party['owner']}" if party["owner"] else "") + (f": {what}." if what else ".")
        seen = [d for _, entry, _ in self._find(name) for d in entry.get("seen", [])][:3]
        if seen:
            who += f" In a laboratory {_several(seen)} asked for it."
        return {"party": party, "who": who, "breaks": self.breaks(name, party), "source": party.get("source")}

    def breaks(self, name, party=None):
        """Sentences about what stops working, the best evidence first."""
        party = party or self.who(name)
        if party.get("breaks"):
            return [party["breaks"]]
        told = []
        for suffix, entry, _ in self._find(name):
            if entry.get("tried"):
                told.append(f"Tried: researchers refused {suffix} to {_several(entry['tried'])} in 2021, and its main job went on.")
            if entry.get("listed"):
                told.append(f"Volunteers list {suffix} among the names a television can often do without. Updates or an app may still suffer.")
        if not told and party["kind"] in USUALLY:
            told.append(f"Not tried with this name. What such a refusal stops: {USUALLY[party['kind']]}.")
        return told or ["What breaks without it is not known."]

    def guess(self, names):
        """Which devices were seen asking for the same names in a laboratory; the likeliest, or None."""
        votes = {}
        for name in names:
            for suffix, entry, _ in self._find(name):
                for device in entry.get("seen", []):
                    votes[device] = votes.get(device, 0) + 1 / len(entry["seen"])
        return max(votes, key=votes.get) if votes else None

    def search(self, words, most=12):
        words = words.lower().strip()
        if len(words) < 2:
            return []
        found = {}
        for shelf in self.shelves:
            for name, entry in shelf["entries"].items():
                if words in name or words in entry.get("who", "").lower():
                    found[name] = min(found.get(name, 9), 0 if name.startswith(words) else 1 if words in name else 2)
        return [{"name": n} | self.about(n) for n in sorted(found, key=lambda n: (found[n], len(n), n))[:most]]

    def sources(self):
        return [{k: s[k] for k in ("name", "source", "url", "licence")} | {"entries": len(s["entries"])} for s in self.shelves[1:]]


class NoBook(Exception):
    """The seller did not hand over a book; the text is for the person."""


class Seller:
    """What the flat says to the seller. 'sent' keeps the last request as it went out, so people can read it."""

    def __init__(self, address):
        self.address, self.sent = address, None

    def ask(self, path, **what):
        url, body = urllib.parse.urlsplit(self.address), json.dumps(what)
        if path == "/book":
            self.sent = f"POST {path}\nHost: {url.netloc}\n\n{body}"
        link = http.client.HTTPConnection(url.hostname, url.port, timeout=60)
        try:
            link.request("POST", path, body, {"Content-Type": "application/json", "User-Agent": "housemates"})
            answer = link.getresponse()
            data = answer.read()
        except (OSError, http.client.HTTPException) as error:
            raise NoBook("The seller of the address book does not answer. The chat works without it. Try again later.") from error
        finally:
            link.close()
        if answer.status != 200:
            raise NoBook(json.loads(data)["error"])
        return data if path == "/book" else json.loads(data)

    def fetch(self, code, book):
        data = self.ask("/book", code=code)
        json.loads(gzip.decompress(data))["shelves"]  # a broken download must not replace a good book
        fresh = book._bought.with_suffix(".new")
        fresh.write_bytes(data)
        os.replace(fresh, book._bought)
        book.load()

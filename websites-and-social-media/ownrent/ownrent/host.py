"""One host: what it keeps, what it asks of the others, and what it does each day.

    python3 -m ownrent.host FOLDER

FOLDER/host.json holds its settings, see SETTINGS. The host makes FOLDER/key and FOLDER/word itself; whoever knows the
word may open the host's desk."""

import http.client
import json
import os
import secrets
import signal
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from . import page as pages
from .book import ABSENT, LOST, Book, date
from .keys import Key, Note, canon, digest, signed
from .monero import MoneyError, Wallets, rpc
from .page import KEEPERS, SIGNERS, NotAPage
from .purse import Purses, Refused
from .store import Store

SETTINGS = {
    "name": "what people call this host", "port": "where it answers on 127.0.0.1", "url": "its address for visitors",
    "peers": "addresses of the hosts it works with; only these can ever share a purse with it",
    "pay_to": "a Monero address for the rent, of a wallet kept elsewhere", "rent": "the least rent for a page and day, in "
    "piconero, for all keepers together", "promise": "for how many days it keeps a page that sleeps",
    "contact": "who answers complaints", "node": "host:port of a Monero node", "network": "'', or stagenet",
    "tools": "folder with monero-wallet-rpc", "wallet_ports": "ports for its wallet programs",
    "clock": "a file with the number of days that practice is ahead; leave it out for real days",
}
GIVEN_UP = 60  # days without any proof after which a waiting host lets its copy go
FORMS = {
    "have": {"host": str, "awake": bool, "version": str},
    "purse": {"n": int, "run": str, "keepers": list, "address": str, "view": str},
    "slip": {"what": str, "purse": int, "since": int, "through": int, "txid": str, "fee": int, "to": list},
    "read": {"host": str, "version": str, "take": bool, "reason": str},
    "leave": {"host": str, "reason": str},
    "word": {"pid": str, "text": str},
    "carry": {"n": int, "gifts": list},
    "card": {"host": str, "name": str, "url": str, "pay_to": str, "promise": int, "contact": str, "rent": int, "at": int},
}


class Host:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.set = json.loads((self.folder / "host.json").read_text())
        self._ahead = (0.0, 0)
        self.key = Key(self._secret("key", 32))
        self.word = self._secret("word", 12)
        self.store = Store(self.folder / "host.db")
        self.wallets = Wallets(Path(self.set["tools"]), self.set["node"], self.folder, self.set["wallet_ports"],
                               self.set.get("network", ""))
        self.purses = Purses(self, self.wallets)
        self.done, self.living, self.coming, self._books = 0, set(), {}, {}
        self._chain, self._reserve, self._again, self._work = None, 0, threading.Event(), threading.RLock()
        self._closing, self._greet_again = False, 0.0
        card = Note.write(self.key, kind="card", page="", day=self.today(), host=self.key.id, name=self.set["name"],
                          url=self.set["url"], pay_to=self.set["pay_to"], promise=self.set["promise"],
                          contact=self.set["contact"], rent=self.set["rent"], at=int(time.time()))
        self.store.run("delete from note where kind='card' and sigs like ?", f'%"{self.key.id}"%')
        self.store.keep(card)

    def _secret(self, name, size):
        path = self.folder / name
        if not path.exists():
            with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
                out.write(secrets.token_hex(size))
        return path.read_text().strip()

    # Time and chain

    def today(self):
        """Practice only moves this number; everything that follows from a new day is the same code."""
        if self.set.get("clock") and time.monotonic() > self._ahead[0]:
            try:
                ahead = json.loads(Path(self.set["clock"]).read_text())
            except ValueError:  # caught while it is being written
                time.sleep(0.05)
                ahead = json.loads(Path(self.set["clock"]).read_text())
            self._ahead = (time.monotonic() + 0.05, ahead)
        return int(time.time() // 86400) + self._ahead[1]

    def _node(self, method):
        return rpc(int(self.set["node"].rpartition(":")[2]), method, timeout=30)

    def reserve(self):
        """What the next payment may cost: 3,000 bytes at the network's lowest fee."""
        if not self._reserve:
            self._reserve = self._node("get_fee_estimate")["fee"] * 3000
        return self._reserve

    # The other hosts

    def cards(self):
        """{host: its newest card}, only of hosts that this one works with."""
        found = {}
        for note in self.store.notes("", "card"):
            says = note.says
            if note.by() == {says["host"]} and says["at"] >= found.get(says["host"], {"at": 0})["at"]:
                found[says["host"]] = says
        return {h: c for h, c in found.items() if h == self.key.id or c["url"] in self.set["peers"]}

    def ask(self, who, path, body, timeout=20):
        """Asks another host. The question is signed, meant for that host only, and goes stale."""
        url = self.cards()[who]["url"]
        text = canon({"to": who, "at": int(time.time()), "path": path, "body": body})
        return self._fetch(url, "/peer", {"by": self.key.id, "text": text, "sig": self.key.sign(text)}, timeout)

    @staticmethod
    def _fetch(url, path, body=None, timeout=20):
        to = urlsplit(url)
        link = (http.client.HTTPSConnection if to.scheme == "https" else http.client.HTTPConnection)(
            to.netloc, timeout=timeout)
        try:
            link.request("POST" if body else "GET", path, canon(body).encode() if body else None,
                         {"Content-Type": "application/json"} if body else {})
            answer = link.getresponse()
            data = json.loads(answer.read(8_000_000))
        except (ValueError, http.client.HTTPException) as error:
            raise OSError(f"{url} answered nonsense: {error}") from error
        finally:
            link.close()
        if answer.status != 200:
            raise Refused(f"{url}: {data.get('error', answer.status)}")
        return data

    def peer(self, by, text, sig):
        """A question from another host."""
        ask = json.loads(text) if signed(by, text, sig) else {}
        if ask.get("to") != self.key.id or abs(ask.get("at", 0) - time.time()) > 600 or by not in self.cards():
            raise Refused("I do not know who asks")
        path, body = ask["path"], ask["body"]
        if path == "hello":
            return self._hello(by, body)
        if path == "notes":
            for wire in body["notes"]:
                if self.take_note(wire) and '"kind":"have"' not in wire["body"]:
                    self._again.set()  # the day's proofs change nothing before tomorrow
            return {}
        if path == "carry":
            return self._same_income(body)
        if path == "all":
            return self._all(by, body["page"])
        if path == "text":
            found = self.store.one("select body, pen, sig from version where page=? and hash=?", body["page"], body["hash"])
            known = self.store.one("select terms from page where id=?", body["page"])
            return {"text": found, "terms": known and known["terms"]}
        if path.startswith("purse/"):
            # Two hosts must never wait for each other with a purse in hand, so this takes no lock of the daily work.
            return self.purses.answer(path[6:], body)
        raise Refused("I do not understand")

    # Pages

    def terms(self, page):
        row = self.store.one("select * from page where id=?", page)
        return {**row, "terms": json.loads(row["terms"]), "terms_text": row["terms"]} if row else None

    def versions(self, page):
        """Newest first. If two pens wrote the same number, all hosts prefer the same one: the lower hash."""
        return self.store.all("select n, hash, day, verdict, pen, sig from version where page=? order by n desc, hash", page)

    def shown(self, page):
        return next((v for v in self.versions(page) if v["verdict"] == "take"), None)

    def body(self, page, hash_):
        return self.store.one("select * from version where page=? and hash=?", page, hash_)

    def receive(self, body, pen, sig, terms=None, gap=False):
        """A version, from a visitor or another host. It is kept unseen until the person who runs this host has read it.
        terms: only needed with a page that is new here. gap: versions in between may be missing, because this host was
        away."""
        if self.store.one("select count(*) c from version where verdict='wait'")["c"] >= 40:
            raise NotAPage("This host has too much to read already. Try again in some days.")
        today = self.today()
        if terms:
            page, agreed = pages.terms(terms)
        else:
            try:
                page = str(json.loads(body)["page"])
            except (ValueError, KeyError, TypeError):
                raise NotAPage("This is not a page.") from None
        known = self.terms(page)
        if known:
            agreed = known["terms"]
            if known["dropped"] or known["forgot"]:
                raise NotAPage("This host has given that page up.")
        elif not terms:
            raise NotAPage("This host does not keep that page.")
        says = pages.version(page, agreed, body, pen, sig)
        n, hash_ = says["n"], digest(body)
        if not known:
            if self.key.id not in agreed["hosts"] or not set(agreed["hosts"]) <= set(self.cards()):
                raise NotAPage("This host does not work with all the hosts you chose.")
            if agreed["rent"] < self.set["rent"]:
                raise NotAPage("The rent is less than this host asks.")
            self.store.run("insert into page(id, terms, day) values(?,?,?)", page, terms, today)
        elif n > 1 and not gap and not any(v["hash"] == says["before"] and v["n"] == n - 1 for v in self.versions(page)):
            raise NotAPage("The page has changed since you began. Load it again and repeat your change.")
        self.store.run("insert or ignore into version values(?,?,?,?,?,?,?,'wait')", page, n, hash_, body, pen, sig, today)
        for old in self.versions(page)[6:]:
            if old["hash"] != (self.shown(page) or {}).get("hash"):
                self.store.run("delete from version where page=? and hash=?", page, old["hash"])
        self._again.set()
        return page

    def judge(self, page, hash_, take, reason=""):
        """The person who runs this host has read a version."""
        if not self.store.run("update version set verdict=? where page=? and hash=?", "take" if take else "refuse", page, hash_):
            raise NotAPage("That version is not here any more.")
        self._say(kind="read", page=page, day=self.today(), host=self.key.id, version=hash_, take=bool(take),
                  reason=str(reason)[:300])

    def drop(self, page, reason):
        """Gives the text and pictures up at once. The key to the purse stays until the coins have moved on: alone it
        opens nothing, and without it they might be locked."""
        self.store.run("update page set dropped=?, reason=? where id=?", self.today(), str(reason)[:300], page)
        self.store.erase_content(page)
        self._say(kind="leave", page=page, day=self.today(), host=self.key.id, reason=str(reason)[:300])

    # Notes

    def _say(self, **says):
        note = Note.write(self.key, **says)
        self.store.keep(note)
        self.spread([note])
        self._again.set()
        return note

    def spread(self, notes):
        """To every host of the page that answers; one that does not will ask for them when it is back."""
        by_host = {}
        for note in notes:
            known = self.terms(note.says["page"])
            for host in (known["terms"]["hosts"] if known else self.cards()):
                if host != self.key.id:
                    by_host.setdefault(host, []).append(note.wire())

        def give(item):
            try:
                self.ask(item[0], "notes", {"notes": item[1]})
            except (OSError, Refused):
                pass
        if by_host:
            with ThreadPoolExecutor(len(by_host)) as pool:
                list(pool.map(give, by_host.items()))

    def take_note(self, wire):
        """Keeps a note only if its form is right and everybody who signed it may say so."""
        try:
            note = Note(wire["body"], wire["sigs"])
            if self.store.has(note):
                return False
            says, form = note.says, FORMS[note.says["kind"]]
            known = self.terms(says["page"])
            allowed = set(known["terms"]["hosts"]) if known else set()
            fits = (set(says) == {"kind", "page", "day", *form} and type(says["day"]) is int
                    and all(type(says[k]) is t for k, t in form.items()) and len(note.body) < 200_000
                    and says["day"] <= self.today() + 1)
            if says["kind"] == "card":
                allowed = {says["host"]}
            if says["kind"] in ("read", "leave"):
                allowed &= {says["host"]}
            if says["kind"] == "slip":
                fits = fits and all(set(t) == {"who", "days", "amount"} and type(t["amount"]) is int and t["amount"] >= 0
                                    for t in says["to"]) and says["fee"] >= 0
            if says["kind"] == "carry":
                fits = fits and all(set(g) == {"txid", "amount", "day", "pid"} and type(g["amount"]) is int
                                    and type(g["day"]) is int for g in says["gifts"])
            if says["kind"] == "purse":
                allowed &= set(says["keepers"])
            if says["kind"] == "word":
                fits = fits and pages.word(says["text"]) == says["text"]
        except (KeyError, TypeError, ValueError, AttributeError, NotAPage):
            return False
        return fits and note.by() <= allowed and note.true() and self.store.keep(note)

    def _all(self, by, page):
        known = self.terms(page)
        if not known or by not in known["terms"]["hosts"]:
            raise Refused("that is not a page of ours")
        notes = self.store.notes(page, "purse", "slip", "read", "leave", "word", "carry")
        notes += self.store.notes(page, "have", since=self.today() - 70)
        return {"notes": [n.wire() for n in notes],
                "days": {r["txid"]: r["day"] for r in self.store.all("select txid, day from income where page=?", page)}}

    def catch_up(self, who, page):
        found = self.ask(who, "all", {"page": page}, 60)
        for wire in found["notes"]:
            self.take_note(wire)
        for txid, day in found["days"].items():
            if type(day) is int and day > 0:
                self.store.run("update income set day=? where page=? and txid=? and day>?", day, page, txid, day)

    # The book

    def book(self, page):
        """Worked out afresh only when something was written since."""
        now = (self.store.state(page), self.today())
        if self._books.get(page, (None, None))[0] != now:
            self._books[page] = (now, self._work_out(page))
        return self._books[page][1]

    def sees(self, page):
        """Only a keeper of the present purse sees what comes into it. A host that waits its turn does not."""
        book = self.book(page)
        return bool(book.purses) and max(book.purses) in self.purses.mine(page)

    def _work_out(self, page):
        known = self.terms(page)
        purses, mine = self.store.notes(page, "purse"), set(self.purses.mine(page))
        ins = {}
        for row in self.store.all("select * from income where page=?", page):
            ins.setdefault(row["purse"], []).append({k: row[k] for k in ("txid", "amount", "day", "pid")})
        for note in self.store.notes(page, "carry"):
            number = note.says["n"]
            keepers = next((set(p.says["keepers"]) for p in purses if p.says["n"] == number), set())
            if number not in mine and len(note.by() & keepers) >= SIGNERS:
                ins[number] = max(ins.get(number, []), note.says["gifts"], key=len)
        return Book(known["terms"], purses, self.store.notes(page, "slip"), ins,
                    self.store.notes(page, "have", since=self.today() - 70), self.today(), self.reserve(), self.left(page))

    def left(self, page):
        return {n.says["host"]: n.says for n in self.store.notes(page, "leave")}

    def takers(self, page):
        """Hosts that have read and taken the version this host shows or waits to show, in the founder's order."""
        known, newest = self.terms(page), {}
        for note in self.store.notes(page, "read"):
            if note.says["take"]:
                newest.setdefault(note.says["host"], set()).add(note.says["version"])
        latest = (self.shown(page) or {}).get("hash")
        gone = self.left(page)
        return [h for h in known["terms"]["hosts"] if h not in gone and (latest in newest.get(h, ()) or
                                                                        (not latest and newest.get(h)))]

    def plan(self, page, n, what, through):
        """What must be paid now, by this host's own book. Both signers work it out separately."""
        book, cards = self.book(page), self.cards()
        purse = book.purses.get(n)
        if not purse or self._open_slips(page):
            return []
        if what == "rent":
            if through >= self.today() + 1 or n != max(book.purses):
                return []
            to = [{"who": h, "days": len(d), "amount": len(d) * book.share, "address": cards[h]["pay_to"]}
                  for h, d in sorted(book.days_proved(through).items()) if h in cards]
            if sum(t["amount"] for t in to) > book.held(n):
                return []  # the coins are still between two purses
        elif what == "move":
            if n == max(book.purses) or book.held(n) <= self.reserve():
                return []
            to = [{"who": str(max(book.purses)), "days": 0, "amount": None, "address": book.purse.says["address"]}]
        elif what == "will":
            heir = self.terms(page)["terms"]["heir"]
            if not heir or not self.terms(heir) or not self.all_gave_up(page) or book.held(n) <= self.reserve():
                return []
            other = self.book(heir).purse
            to = [{"who": heir, "days": 0, "amount": None, "address": other.says["address"]}] if other else []
        else:
            return []
        if len({t["address"] for t in to}) != len(to):
            raise Refused("two hosts want their rent at the same address")
        return to

    def _open_slips(self, page):
        """Slips that only one host signed: something broke while paying. Nothing else is paid until that is clear."""
        return [s for s in self.store.notes(page, "slip") if len(s.by()) < SIGNERS]

    def all_gave_up(self, page):
        """Too few hosts are left to share a purse: all others said that they dropped the page."""
        hosts = self.terms(page)["terms"]["hosts"]
        return len(hosts) - len(self.left(page)) < SIGNERS

    def would_share(self, page, n, keepers):
        known = self.terms(page)
        if not known or known["dropped"] or known["forgot"] or not self.shown(page):
            return False
        if self.key.id not in keepers or not set(keepers) <= set(known["terms"]["hosts"]) - set(self.left(page)):
            return False
        book = self.book(page)
        if not book.purse:
            return n == 1
        old, now = set(book.purse.says["keepers"]), max(book.purses)
        return n == now + 1 and bool(old & set(keepers)) and (len(old & set(keepers)) >= SIGNERS or all(
            h in book.left or book.missing(h) >= LOST for h in old - set(keepers)))

    # A day

    def _meet(self, day):
        """Greets every other host once, and in the same breath asks for the day's proofs."""
        mine = [p["id"] for p in self.store.all("select id from page where forgot is null")]
        asks, notes, living, newest = {}, [], set(), {}
        for page in mine:
            known, book = self.terms(page), self.book(page)
            # Hosts that wait their turn ask too: then a keeper has a witness even when both others are silent.
            if book.purse and self.shown(page) and not known["dropped"]:
                for other in book.purse.says["keepers"]:
                    if other != self.key.id and other not in book.left:
                        # A host that cannot see into the purse writes down what the other says about the light.
                        awake = book.free() >= book.rent if self.sees(page) else None
                        asks.setdefault(other, {})[page] = (secrets.token_hex(16), awake)

        def greet(who):
            try:
                return who, self.ask(who, "hello", {"day": day, "ask": {p: a[0] for p, a in asks.get(who, {}).items()}})
            except (OSError, Refused):
                return who, None
        others = [h for h in self.cards() if h != self.key.id]
        if others:
            with ThreadPoolExecutor(len(others)) as pool:
                for who, answer in pool.map(greet, others):
                    if answer:
                        living.add(who)
                        newest[who] = answer["newest"]
                        for page, (question, awake) in asks.get(who, {}).items():
                            proof = answer["proofs"].get(page)
                            if proof and self._proves(page, question, day, who, proof):
                                notes.append(Note.write(self.key, kind="have", page=page, day=day, host=who,
                                                        awake=proof["awake"] if awake is None else awake,
                                                        version=proof["version"]))
        self.living = living
        for note in notes:
            self.store.keep(note)
        return notes, newest

    def _answer_proof(self, page, question, day, who):
        """The hash runs over a number the other host has just drawn and over every letter and picture of the page."""
        now = self.shown(page)
        text = self.body(page, now["hash"])["body"] if now else None
        book = self.book(page)
        return {"version": now["hash"], "answer": digest(f"{question}|{day}|{who}|{text}"),
                "awake": book.free() >= book.rent} if text else None

    def _proves(self, page, question, day, who, proof):
        mine = self.body(page, proof["version"])
        return bool(mine) and digest(f"{question}|{day}|{who}|{mine['body']}") == proof["answer"]

    def _hello(self, by, body):
        if abs(body["day"] - self.today()) > 1:
            raise Refused("we do not agree what day it is")
        proofs = {}
        for page, question in body["ask"].items():
            known = self.terms(page)
            if known and by in known["terms"]["hosts"] and not known["dropped"]:
                proofs[page] = self._answer_proof(page, question, body["day"], self.key.id)
        newest = {}
        for row in self.store.all("select id, terms from page where dropped is null and forgot is null"):
            if by in json.loads(row["terms"])["hosts"]:
                newest[row["id"]] = [v["hash"] for v in reversed(self.versions(row["id"]))]
        return {"proofs": proofs, "newest": newest}

    def _fetch_new(self, newest):
        """Versions that came while this host was away."""
        for who, theirs in newest.items():
            for page, hashes in theirs.items():
                known = self.terms(page)
                if known and (known["dropped"] or known["forgot"]):
                    continue
                for hash_ in hashes:
                    if not self.body(page, hash_):
                        try:
                            answer = self.ask(who, "text", {"page": page, "hash": hash_}, 60)
                            found = answer["text"]
                            if found:
                                self.receive(found["body"], found["pen"], found["sig"], answer["terms"], gap=True)
                        except (OSError, Refused, NotAPage) as error:
                            self.store.trouble(self.today(), f"could not fetch a version of {page[:8]}: {error}")

    def live(self, day):
        """Everything that a new day asks of a host."""
        with self._work:
            away = day - self.store.get("day", day) > 1 or not self.done
            self._learn_cards()
            notes, newest = self._meet(day)
            self._fetch_new(newest)
            self.spread(notes)
            if away:
                for page in [p["id"] for p in self.store.all("select id from page where forgot is null")]:
                    for who in self.living & set(self.terms(page)["terms"]["hosts"]):
                        self._try(page, self.catch_up, who, page)
            self._keep_house()
            self.store.run("delete from note where kind='have' and day<?", day - 70)
            self.store.put("day", day)
            self.done = day

    def _learn_cards(self):
        known = {c["url"] for c in self.cards().values()}
        for url in self.set["peers"]:
            if url not in known or not self.done:
                try:
                    self.take_note(self._fetch(url, "/api/card", timeout=5))
                except (OSError, Refused):
                    pass

    def _try(self, page, do, *args):
        try:
            return do(*args)
        except (OSError, Refused, MoneyError, StopIteration, KeyError) as error:
            self.store.trouble(self.today(), f"{page[:8]}: {type(error).__name__}: {error}")

    def look(self, old=False):
        """Reads the chain when it has moved."""
        info = self._node("get_info")
        now = (info["height"], info["tx_pool_size"], info["top_block_hash"])
        if now == self._chain and not old:
            return False

        def read(row):
            page, n = row["page"], row["n"]
            coming = self.purses.look(page, n)
            if n == max(self.book(page).purses, default=n):
                self.coming[page] = coming
        # The present purses at every block; those left behind, where only a late coin could arrive, twice a year.
        rows = [r for r in self.store.all("select page, n from purse")
                if old or not self._chain or r["n"] == max(self.book(r["page"]).purses, default=r["n"])]
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(read, rows))
        self._chain = now
        return True

    def _keep_house(self):
        today = date(self.today())
        self.look(old=(today.month, today.day) in ((1, 1), (7, 1)) and self.done != self.today())
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda p: self._try(p["id"], self._tend, p["id"]),
                          self.store.all("select id from page where forgot is null order by day, id")))

    def _tend(self, page):
        """Looks after one page. Whoever comes first among its purse's living keepers leads; the others only answer."""
        known, book, me = self.terms(page), self.book(page), self.key.id
        alive = self.living | {me}
        for slip in self._open_slips(page):
            self._settle(slip)
        if self._open_slips(page):
            return
        # Coins in an older purse are fetched by whoever is left of its keepers, also by one that keeps the page no more.
        for n in book.purses:
            old = [k for k in book.purses[n].says["keepers"] if k in alive]
            if n != max(book.purses) and book.held(n) > self.reserve() and len(old) >= SIGNERS:
                if old[0] == me:
                    self._same_as_others(page, n, old)
                    self._pay(page, n, "move", 0, old)
                return
        if book.purse and not self.sees(page):
            seen = max((n.says["day"] for n in self.store.notes(page, "have")), default=book.purse.says["day"])
            if self.today() - seen > GIVEN_UP and not known["dropped"]:
                self._forget(page)  # nobody keeps it any more, so there is no turn to wait for
            return
        asleep = book.free() < book.rent
        if asleep != bool(known["asleep"]):
            self.store.run("update page set asleep=? where id=?", self.today() if asleep else None, page)
        elif asleep and self.today() - known["asleep"] > self.set["promise"] and not known["dropped"]:
            self._forget(page)
            return
        takers = [h for h in self.takers(page) if h in alive]
        if not book.purse:
            if len(takers) >= KEEPERS and takers[0] == me:
                self._new_purse(page, 1, takers[:KEEPERS])
            return
        keepers, now, left = book.purse.says["keepers"], max(book.purses), book.left
        living = sorted((k for k in keepers if k in alive), key=lambda k: k in left)
        if not living or living[0] != me:
            return
        if self.all_gave_up(page):
            # First what the hosts have earned, then what is left; the second needs the change of the first.
            if not self._pay(page, now, "rent", self.today() - 1, living):
                self._pay(page, now, "will", 0, living)
            return
        silent = [k for k in keepers if k not in alive and book.missing(k) >= ABSENT]
        stay = [k for k in keepers if k not in left and k not in silent]
        others = [h for h in takers if h not in keepers]
        if len(stay) < KEEPERS and len(stay) + len(others) >= KEEPERS and stay:
            patient = len(stay) >= SIGNERS or all(book.missing(k) >= LOST or k in left for k in keepers if k not in stay)
            if patient and me in stay:
                self._new_purse(page, now + 1, (stay + others)[:KEEPERS])
                self._same_as_others(page, now, [k for k in keepers if k in alive])
                self._tend(page)  # the coins follow at once
                return
        if book.payday() and len(living) >= SIGNERS:
            self._pay(page, now, "rent", self.today() - 1, living)

    def _forget(self, page):
        self.store.erase_content(page)
        self.store.run("update page set forgot=? where id=?", self.today(), page)

    def _new_purse(self, page, n, keepers):
        note = self.purses.make(page, n, keepers)
        self.store.keep(note)
        self.spread([note])

    def _pay(self, page, n, what, through, living):
        proofs = [w.wire() for w in self.store.notes(page, "have", since=self.today() - 70)]
        for who in living:
            if who != self.key.id:
                self.catch_up(who, page)
                self.ask(who, "notes", {"notes": proofs}, 60)
        slip = self.purses.pay(page, n, what, through, living)
        if slip:
            self.store.keep(slip)
            self.spread([slip])
        return slip

    def _settle(self, slip):
        if slip.says["purse"] not in self.purses.mine(slip.says["page"]):
            return
        if self.purses.confirm(slip):
            self.store.keep(slip.add(self.key))
            self.spread([slip])
        elif self.today() - slip.says["day"] >= 1:
            self.store.run("delete from note where name=?", slip.name)

    def _income(self, page, n):
        return self.store.all("select txid, amount, day, pid from income where page=? and purse=? order by txid", page, n)

    def _same_as_others(self, page, n, keepers):
        """Writes down what came into a closed purse, signed by two who saw it: newcomers never could."""
        self.purses.look(page, n)
        note = Note.write(self.key, kind="carry", page=page, day=self.today(), n=n, gifts=self._income(page, n))
        for who in keepers:
            if who != self.key.id and len(note.by()) < SIGNERS:
                answer = self.ask(who, "carry", note.wire(), 120)
                if signed(who, note.body, answer["sig"]):
                    note.sigs[who] = answer["sig"]
        self.store.keep(note)
        self.spread([note])

    def _same_income(self, wire):
        note = Note(wire["body"], wire["sigs"])
        says = note.says
        self.purses.look(says["page"], says["n"])
        mine = {(i["txid"], i["amount"], i["pid"]) for i in self._income(says["page"], says["n"])}
        if says["kind"] != "carry" or {(g["txid"], g["amount"], g["pid"]) for g in says["gifts"]} != mine:
            raise Refused("I saw other coins come in")
        return {"sig": self.key.sign(note.body)}

    def run(self):
        """The day's work when a day begins, and in between whatever others or the chain brought."""
        look_again = 0.0
        while not self._closing:
            day = self.today()
            try:
                if day != self.done:
                    self.live(day)
                elif len(self.living) < len(self.set["peers"]) and time.monotonic() > self._greet_again:
                    # Somebody was silent when the day began. A day has room for a second chance.
                    with self._work:
                        self._learn_cards()
                        self.spread(self._meet(day)[0])
                    self._greet_again = time.monotonic() + (20 if len(self.cards()) > len(self.set["peers"]) else 1)
                elif self._again.is_set() or (time.monotonic() > look_again and self.look()):
                    self._again.clear()
                    with self._work:
                        self._keep_house()
            except (OSError, MoneyError, Refused) as error:
                self.store.trouble(day, f"{type(error).__name__}: {error}")
                time.sleep(1)
            if time.monotonic() > look_again:
                look_again = time.monotonic() + 1
            self._again.wait(0.1)

    def close(self):
        self._closing = True
        self._again.set()


def main():
    from .web import serve
    host = Host(sys.argv[1])
    web = serve(host)
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: host.close())
    try:
        host.run()
    finally:
        web.shutdown()
        host.wallets.stop()


if __name__ == "__main__":
    main()

"""The ledger: what a block is, when it is valid, and who gets which points.

A block is a reading of one piece of the list. The first reading of a piece solves it; a later one
counts only if it is better by the measure in "score". The same code adds a block at the site and
checks the whole ledger at anybody else's machine.
"""

import gzip
import hashlib
import json
import re

from . import ed25519
from .accounts import Refused, agree, judge, tied

RULE = ("every table in the forms 10-K, and after them 10-Q, filed with the SEC from 1993 to 2008, as "
        "tools/make_shelf.py takes them from alea-institute/kl3m-data-edgar-10-k at db0a4540aaf4b7409bb07f704d3e17d55bf4db90 "
        "and kl3m-data-edgar-10-q at 62798a429492eb747fff4d5329d7a8d1f78e0b88")
OPEN_PIECES = 60            # so many pieces are open at least, as long as the list has more
POINTS, POINTS_WAITING, POINTS_FACT = 20, 1, 5
FIELDS = {"height", "prev", "piece", "text", "seen", "next", "miner", "sig", "order", "time",
          "points", "shared", "hash", "site_sig"}
SHELF_FIELDS = {"height", "prev", "shelf", "time", "hash", "site_sig"}


def sha256(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def canonical(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def block_hash(block):
    return sha256(canonical({k: v for k, v in block.items() if k not in ("hash", "site_sig")}))


def message(genesis, piece, seen, following, text):
    """What a miner signs."""
    return "\n".join(["missingyears", genesis, piece, seen, following or "-", sha256(text)])


def signed(miner, text, sig):
    """True for a right signature; miners known by a secret carry none, only the site's word."""
    if re.fullmatch(r"site-[0-9a-f]{40}", miner):
        return sig == ""
    if not re.fullmatch(r"[0-9a-f]{64}", miner) or not re.fullmatch(r"[0-9a-f]{128}", sig):
        return False
    return ed25519.verify(bytes.fromhex(miner), text.encode(), bytes.fromhex(sig))


class Shelf:
    """The list of work: tables from reports of companies, in the order in which companies are opened.
    A piece with a "gift" was solved by the plain machine before the ledger began. The first file is
    fixed in the first block; a later one becomes part of the list with a block that names it."""

    def __init__(self, path, more=()):
        self.pieces, self.companies, self.names, self.order = {}, {}, {}, []
        self._gifts, self.reports = {}, {}
        self.files = {}         # hash -> content of files that are not part of the list yet
        self.sha256 = self.bring(path)
        self.add(self.sha256)
        for p in more:
            self.bring(p)

    def bring(self, path):
        with open(path, "rb") as f:
            data = f.read()
        self.files[sha256(data)] = data
        return sha256(data)

    def add(self, name):
        if name not in self.files:
            raise Refused(f"the list with the hash {name} is needed to check this: get it from the site")
        for line in gzip.decompress(self.files.pop(name)).decode().splitlines():
            p = json.loads(line)
            if p["id"] in self.pieces:
                raise Refused(f"{p['id']} is twice in the list")
            self.pieces[p["id"]] = p
            if p["cik"] not in self.companies:
                self.companies[p["cik"]] = []
                self.names[p["cik"]] = p["company"]
                self.order.append(p["cik"])
            self.companies[p["cik"]].append(p["id"])
            self.reports.setdefault(p["accession"], []).append(p["id"])

    def gift(self, number):
        """The accounts of a piece that the machine solved, or None."""
        if number not in self._gifts:
            p = self.pieces[number]
            self._gifts[number] = judge(p, p["gift"]) if "gift" in p else None
        return self._gifts[number]

    def work(self, cik):
        return [n for n in self.companies[cik] if "gift" not in self.pieces[n]]


def first_block(shelf, site_key, time):
    block = {"height": 0, "prev": "", "name": "missingyears", "rule": RULE, "list": shelf.sha256, "time": time,
             "site": site_key, "open_pieces": OPEN_PIECES, "points": [POINTS, POINTS_WAITING, POINTS_FACT]}
    return block | {"hash": block_hash(block)}


class Ledger:
    def __init__(self, shelf, genesis):
        if genesis != first_block(shelf, genesis.get("site"), genesis.get("time")):
            raise Refused("block 0: it does not fit the list or the rules of this program")
        self.shelf, self.blocks = shelf, [genesis]
        self.opened = {}        # piece -> height at which its company was opened
        self.companies = []     # opened companies, in order
        self.read = {}          # piece -> accounts that count now
        self.by = {}            # piece -> heights of its blocks
        self.points, self.miners = {}, {}
        self.joined = {}        # height -> [(what, year, piece that says the same)]
        self.next_in_list = 0
        self.fill(0)

    @property
    def head(self):
        return self.blocks[-1]

    def open_company(self, cik, height):
        self.companies.append(cik)
        for n in self.shelf.work(cik):
            self.opened[n] = height

    def open_pieces(self):
        return [n for n in self.opened if n not in self.read]

    def fill(self, height):
        while len(self.open_pieces()) < OPEN_PIECES and self.next_in_list < len(self.shelf.order):
            cik = self.shelf.order[self.next_in_list]
            self.next_in_list += 1
            if cik not in self.companies:
                self.open_company(cik, height)

    def may_open(self, cik):
        return cik in self.shelf.companies and cik not in self.companies and bool(self.shelf.work(cik))

    def accounts(self, number):
        return self.read.get(number) or self.shelf.gift(number)

    def others(self, number):
        """[(piece, accounts)] of the other main statements of this company that are read."""
        cik = self.shelf.pieces[number]["cik"]
        return [(n, a) for n in self.shelf.companies[cik] if n != number and
                self.shelf.pieces[n]["kind"] != "note" and (a := self.accounts(n))]

    def tie(self, number, accounts, claim):
        """Checks that a line of a note says the same as a line of a main statement of its report."""
        line, column, other, its, year = claim
        p, q, a = self.shelf.pieces[number], self.shelf.pieces.get(other), None
        if q and q["accession"] == p["accession"] and q["kind"] != "note":
            a = self.accounts(other)
        if not a:
            raise Refused(f"tie {line}: {other} is no main statement of this report that is read already")
        row = next((r for r in a.rows if r.line == its), None)
        if not row:
            raise Refused(f"tie {line}: line {its} of {other} is in none of its sums")
        mine = next(r for r in accounts.rows if r.line == line)
        if not tied(accounts, mine, a, row, column, year):
            raise Refused(f"tie {line}: this line and line {its} of {other} do not have the same amounts in "
                          f"the same years. Yours is in {accounts.unit}, the other in {a.unit}; if one is unsaid the "
                          "printed digits must be equal")
        return f"line {its}", year or 0, other

    def joints(self, number, accounts):
        """What this table says that another one says too: [(what, year, piece)]. For a main
        statement a figure of the same year, for a note the line it is tied to."""
        if self.shelf.pieces[number]["kind"] == "note":
            return [self.tie(number, accounts, c) for c in accounts.ties]
        if accounts.ties:
            raise Refused("tie: only a table of the notes can be tied to a main statement")
        out = []
        others = self.others(number)
        for fact, value in sorted(accounts.facts.items()):
            for n, a in others:
                if fact in a.facts and agree(value, a.facts[fact]):
                    out.append((*fact, n))
                    break
        return out

    def clashes(self, number, accounts):
        """[(what, year, piece, its figure)]: another statement gives another figure."""
        return [(*fact, n, a.facts[fact][0]) for fact, value in sorted(accounts.facts.items())
                for n, a in self.others(number) if fact in a.facts and not agree(value, a.facts[fact])]

    def score(self, number, accounts):
        """More figures found again elsewhere, more lines used, fewer set aside."""
        return 2 * len(self.joints(number, accounts)) + len(accounts.rows) - 2 * accounts.others_aside

    def judge(self, number, text):
        """(accounts, points, shares of others) for a reading that would be a block now."""
        if number not in self.shelf.pieces:
            raise Refused(f"there is no piece {number}")
        accounts = judge(self.shelf.pieces[number], text)
        joints = self.joints(number, accounts)
        old = self.accounts(number)
        if old:
            try:
                before = self.score(number, old)
            except Refused:         # the statement it was tied to has got a better reading since
                before = len(old.rows) - 2 * old.others_aside
            better = self.score(number, accounts) - before
            if better <= 0:
                raise Refused(f"{number} is already read, and this reading is not better: it must use more "
                              "lines, set fewer aside, or agree with more figures of other statements")
            return accounts, min(better, POINTS), {}
        if number not in self.opened:
            raise Refused(f"{number} is not open yet")
        points = POINTS + POINTS_WAITING * (len(self.blocks) - 1 - self.opened[number]) + POINTS_FACT * len(joints)
        shared = {}
        for what, year, n in joints:
            # Whoever mined the other half of a joint gets as much for it, once.
            for h in self.by.get(n, [])[-1:]:
                before = any((w, y) == (what, year) for w, y, _ in self.joined.get(h, []))
                if not before:
                    miner = self.blocks[h]["miner"]
                    shared[miner] = shared.get(miner, 0) + POINTS_FACT
        return accounts, points, shared

    def add(self, block):
        """Checks a finished block against everything before it, and takes it in."""
        height = len(self.blocks)

        def need(right, why):
            if not right:
                raise Refused(f"block {height}: {why}")
        shelf = isinstance(block, dict) and set(block) == SHELF_FIELDS
        need(shelf or isinstance(block, dict) and set(block) == FIELDS, "it has other fields than it should")
        need(block["height"] == height, "its height is wrong")
        need(block["prev"] == self.head["hash"], "it does not follow the block before it")
        need(block["hash"] == block_hash(block), "its content was changed: the hash does not fit")
        need(ed25519.verify(bytes.fromhex(self.blocks[0]["site"]), block["hash"].encode(),
                            bytes.fromhex(block["site_sig"])), "the site's signature is wrong")
        if shelf:
            self.shelf.add(block["shelf"])
            self.blocks.append(block)
            self.fill(height)
            return None
        need(any(b["hash"] == block["seen"] for b in self.blocks), "its miner saw another ledger")
        need(block["next"] == "" or block["next"] in self.shelf.companies, "it opens an unknown company")
        need(signed(block["miner"], message(self.blocks[0]["hash"], block["piece"], block["seen"],
                                            block["next"], block["text"]), block["sig"]),
             "the miner's signature is wrong")
        try:
            accounts, points, shared = self.judge(block["piece"], block["text"])
        except Refused as e:
            raise Refused(f"block {height}: {e}") from None
        need(block["points"] == points and block["shared"] == shared, "its points are wrong")
        joints = self.joints(block["piece"], accounts)
        self.blocks.append(block)
        self.read[block["piece"]] = accounts
        self.by.setdefault(block["piece"], []).append(height)
        self.joined[height] = joints
        for what, year, n in joints:
            for h in self.by.get(n, [])[-1:]:
                self.joined[h].append((what, year, block["piece"]))
        for miner, part in [(block["miner"], points), *shared.items()]:
            self.points[miner] = self.points.get(miner, 0) + part
        self.miners.setdefault(block["miner"], []).append(height)
        if self.may_open(block["next"]):
            self.open_company(block["next"], height)
        self.fill(height)
        return accounts

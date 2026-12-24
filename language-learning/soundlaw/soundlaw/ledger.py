"""The ledger: what a block is, when it is valid, and what every book looks like after it.

The site adds blocks with this code and anybody else checks the whole ledger with it.
"""

import hashlib
import json
import re
from pathlib import Path

from . import ed25519
from .laws import MAX_LAWS, SHARED_COST, Law, Refused, Words

HERE = Path(__file__).parent
MIN_GAIN = 3
MAX_CHANGE = 12_000
FIELDS = {"height", "prev", "book", "base", "change", "gain", "miner", "sig", "seen",
          "time", "hash", "site_sig"}
NAME = re.compile(r"[^\W_](?:[\w ,'()-]{0,58}[\w)])?")


def sha256(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def canonical(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def block_hash(block):
    return sha256(canonical({k: v for k, v in block.items() if k not in ("hash", "site_sig")}))


def mine_message(genesis, book, base, seen, change):
    return "\n".join(["soundlaw mine", genesis, book, str(base), seen, sha256(change)])


def signed(miner, message, sig):
    """True for a right signature. Miners known by a secret carry none, only the site's word."""
    if re.fullmatch(r"site-[0-9a-f]{40}", miner):
        return sig == ""
    if not re.fullmatch(r"[0-9a-f]{64}", miner) or not re.fullmatch(r"[0-9a-f]{128}", sig):
        return False
    return ed25519.verify(bytes.fromhex(miner), message.encode(), bytes.fromhex(sig))


def sections(path):
    """The parts of a file in which each part starts with a line "= title"."""
    parts = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("= "):
            parts.append((line[2:], []))
        elif line:
            parts[-1][1].append(line)
    return parts


def load_words(data=HERE):
    return {title.split("\t")[0]: Words(*title.split("\t"), [tuple(x.split("\t")) for x in lines])
            for title, lines in sections(data / "words.tsv")}


def first_block(site_key, time, data=HERE):
    """Fixes the words, the starting books found by a plain program, and the rules of judging."""
    files = {n: sha256((data / n).read_bytes()) for n in ("words.tsv", "start.txt")}
    files["laws.py"] = sha256((HERE / "laws.py").read_bytes())
    block = {"height": 0, "prev": "", "name": "soundlaw", "files": files, "min_gain": MIN_GAIN,
             "site": site_key, "time": time}
    return block | {"hash": block_hash(block)}


class Line:
    """One law in a book, with the block that brought it (0: the start) and the name it got there."""

    def __init__(self, text, by):
        text, semicolon, self.name = (x.strip() for x in text.partition(";"))
        if semicolon and not NAME.fullmatch(self.name):
            raise Refused(f"the name {self.name[:60]!r}: up to 60 letters, digits, spaces and , ' ( ) -")
        self.law, self.by = Law(text), by


class Ledger:
    def __init__(self, genesis, data=HERE):
        if genesis != first_block(genesis.get("site"), genesis.get("time"), data):
            raise Refused("block 0 does not fit the words, starting books or rules of this program")
        self.words = load_words(data)
        self.blocks = [genesis]
        self.books = {key: [Line(x, 0) for x in lines] for key, lines in sections(data / "start.txt")}
        self.versions = {key: {0: lines} for key, lines in self.books.items()}      # after which block
        self.results = {key: self.judge(key, lines)[0] for key, lines in self.books.items()}
        self.start = {key: self.length(key) for key in self.books}
        self.finders = {key: {x.law.text: x for x in lines} for key, lines in self.books.items()}
        self.points, self.mined = {}, {}
        self.shared = {}            # height -> heights of blocks of others that brought its laws to a sister

    @property
    def head(self):
        return self.blocks[-1]

    def judge(self, book, lines):
        return self.words[book].judge([x.law for x in lines])

    def changed(self, book):
        """Height of the block that last changed a book."""
        return max(self.versions[book])

    def earlier(self, book):
        """The books of the family that come before this one in the list."""
        for key in self.words:
            if key == book:
                return
            if self.words[key].family == self.words[book].family:
                yield key

    def costs(self, book, instead=None):
        """Cost of each law of a book. "instead" holds another version of one or more books."""
        books = self.books | (instead or {})
        known = {x.law.text for key in self.earlier(book) for x in books[key]}
        return [min(SHARED_COST, x.law.cost) if x.law.text in known else x.law.cost for x in books[book]]

    def length(self, book):
        return sum(self.costs(book)) + self.results[book]["wrong_sounds"]

    def change(self, book, base, change, height):
        """The present book after a change that was written for the book as it was after block "base".
        Each row is "-12", "=12 law", or "+12 law" to add after line 12, counted in that older book."""
        if len(change) > MAX_CHANGE:
            raise Refused(f"a change has at most {MAX_CHANGE} characters")
        old, now = self.versions[book][base], self.books[book]
        present = {id(x) for x in now}
        gone, put = {}, []
        for row in change.split("\n"):
            row = row.strip()
            if not row:
                continue
            m = re.fullmatch(r"([-+=])\s*(\d{1,4})(?:\s+(.+))?", row)
            if not m or (m[1] == "-") != (m[3] is None):
                raise Refused(f"{row[:80]!r}: a row is  -12  or  =12 LAW  or  +12 LAW  (add after 12)")
            n = int(m[2])
            if n > len(old) or n == 0 and m[1] != "+":
                raise Refused(f"{row[:80]!r}: the book has lines 1 to {len(old)}")
            if m[1] in "-=":
                if id(old[n - 1]) not in present:
                    raise Refused(f"line {n} is no longer in the book, a later block replaced it: get /work again")
                if id(old[n - 1]) in gone:
                    raise Refused(f"line {n} is changed twice")
                gone[id(old[n - 1])] = old[n - 1]
            if m[3]:
                while n and id(old[n - 1]) not in present:
                    n -= 1
                x = Line(m[3], height)
                first = self.finders[book].get(x.law.text)
                if first:
                    x.by, x.name = first.by, first.name
                put.append((id(old[n - 1]) if n else 0, x))
        if not gone and not put:
            raise Refused("the change is empty")
        # A law that is moved, or comes back after it was taken out, stays with its first finder.
        former = {x.law.text: x for x in gone.values()}
        places = {}
        for place, x in put:
            places.setdefault(place, []).append(former.pop(x.law.text, x))
        lines = places.get(0, [])
        for x in now:
            lines += ([] if id(x) in gone else [x]) + places.get(id(x), [])
        if len(lines) > MAX_LAWS:
            raise Refused(f"a book has at most {MAX_LAWS} laws")
        return lines

    def weigh(self, book, base, change):
        """What a change would do: the new book, its result, the words it gives, and the gain, which
        counts all books of the family, since a law can become dearer or cheaper for its sisters.
        Raises when the text breaks a rule, not when it gains nothing."""
        if book not in self.books:
            raise Refused(f"there is no book {str(book)[:40]!r}: see /books")
        if base not in self.versions[book]:
            raise Refused('"base" is not the number that /work gave for this book')
        lines = self.change(book, base, change, len(self.blocks))
        result, got = self.judge(book, lines)
        family = [k for k in self.words if self.words[k].family == self.words[book].family]
        gain = self.results[book]["wrong_sounds"] - result["wrong_sounds"]
        gain += sum(sum(self.costs(k)) - sum(self.costs(k, {book: lines})) for k in family)
        return lines, result, got, gain

    def need_gain(self, gain):
        if gain < MIN_GAIN:
            raise Refused(f"no block: the gain is {gain}, and a block needs at least {MIN_GAIN}")

    def add(self, block):
        """Checks a finished block against everything before it, and takes it in."""
        height = len(self.blocks)

        def need(right, why):
            if not right:
                raise Refused(f"block {height}: {why}")
        need(isinstance(block, dict) and set(block) == FIELDS, "it has other fields than it should")
        need(block["height"] == height, "its height is wrong")
        need(block["prev"] == self.head["hash"], "it does not follow the block before it")
        need(block["hash"] == block_hash(block), "its content was changed: the hash does not fit")
        need(ed25519.verify(bytes.fromhex(self.blocks[0]["site"]), block["hash"].encode(),
                            bytes.fromhex(block["site_sig"])), "the site's signature is wrong")
        need(any(b["hash"] == block["seen"] for b in self.blocks), "its miner saw another ledger")
        book = block["book"]
        message = mine_message(self.blocks[0]["hash"], book, block["base"], block["seen"], block["change"])
        need(signed(block["miner"], message, block["sig"]), "the miner's signature is wrong")
        try:
            lines, result, _, gain = self.weigh(book, block["base"], block["change"])
            self.need_gain(gain)
        except Refused as e:
            raise Refused(f"block {height}: {e}") from None
        need(gain == block["gain"], "it claims another gain")
        origin = {x.law.text: x.by for key in self.earlier(book) for x in self.books[key]}
        for x in lines:
            by = origin.get(x.law.text, 0) if x.by == height else 0
            if by and self.blocks[by]["miner"] != block["miner"]:
                self.shared.setdefault(by, set()).add(height)
        self.books[book], self.results[book] = lines, result
        self.versions[book][height] = lines
        for x in lines:
            self.finders[book].setdefault(x.law.text, x)
        self.blocks.append(block)
        miner = block["miner"]
        self.points[miner] = self.points.get(miner, 0) + gain
        self.mined.setdefault(miner, []).append(height)

    def shelf(self, book):
        """Laws of earlier books of the family that would cost this one only 2: text -> (book, cost)."""
        here = {x.law.text for x in self.books[book]}
        return {x.law.text: (key, x.law.cost) for key in self.earlier(book) for x in self.books[key]
                if x.law.cost > SHARED_COST and x.law.text not in here}

"""The given books: how one is made, filled, read, opened and taken back.

One file per given book. A giver's copy keeps the key, so that a lost book does not mean lost
coins, and so that its giver can see whether it has been opened.
"""

import json
import secrets
import threading
import time
from pathlib import Path

from . import books, cover, edition, hiding, seed
from .books import BadBook
from .chain import Chain, CoinTrouble, to_pico, to_xmr


class NotFound(Exception):
    pass


def _line(text: object, most: int) -> str:
    return " ".join(str(text or "").split())[:most]


def _answer(text: object) -> str:
    return _line(text, 80).lower()


class Shelf:
    def __init__(self, data: Path, chain: Chain) -> None:
        self.chain = chain
        self._gifts_at, self._own_at, self._covers_at = data / "gifts", data / "own", data / "covers"
        for folder in (self._gifts_at, self._own_at, self._covers_at):
            folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._gifts = {}
        for path in self._gifts_at.glob("*.json"):
            gift = json.loads(path.read_text(encoding="utf8"))
            self._gifts[gift["id"]] = gift
        self._own: dict[str, dict] = {}

    # Books

    def book(self, slug: str) -> dict:
        if slug in books.library():
            return books.library()[slug]
        if slug not in self._own:
            path = self._own_at / f"{slug}.json"
            if not slug.isalnum() or not path.exists():
                raise NotFound("That book is not here.")
            self._own[slug] = json.loads(path.read_text(encoding="utf8"))
        return self._own[slug]

    def bring(self, data: bytes, title: str, author: str) -> dict:
        slug = secrets.token_hex(6)
        book = books.bring(data, _line(title, 120), _line(author, 120), slug)
        hiding.choose(book, "both", [])  # refuses a text that is too short
        self._write(self._own_at / f"{slug}.json", book)
        return self.about(book)

    def about(self, book: dict) -> dict:
        minutes = books.length(book) / 200
        return {"slug": book["slug"], "title": book["title"], "author": book["author"],
                "language": books.LANGUAGES[book["lang"]], "blurb": book["blurb"],
                "source": book["source"], "chapters": len(book["chapters"]),
                "minutes": max(5, 5 * round(minutes / 5))}

    def carriers(self, slug: str) -> list[str]:
        return sorted(hiding.usable(self.book(slug), everyday=True))

    # The giver's desk

    def gift(self, number: str) -> dict:
        if number not in self._gifts:
            raise NotFound("That book is not on this shelf.")
        return self._gifts[number]

    def all(self) -> list[dict]:
        return [self.view(g, short=True) for g in
                sorted(self._gifts.values(), key=lambda g: -g["made"])]

    def view(self, gift: dict, short: bool = False) -> dict:
        shown = {k: gift[k] for k in ("id", "to", "from", "dedication", "style", "question",
                                      "answer", "state", "made", "opened_at", "example", "token")}
        shown |= {"book": self.about(self.book(gift["slug"])), "coins": to_xmr(gift["coins"])}
        if not short:
            shown |= {"address": gift["address"], "height": gift["height"],
                      "repeat": gift["repeat"], "wishes": gift["wishes"], "finds": [
                {"word": f["word"], "kind": f["kind"], "riddle": f["riddle"],
                 "before": f["before"], "after": f["after"],
                 "chapter": self.book(gift["slug"])["chapters"][f["c"]]["title"]}
                for f in gift["finds"]]}
        return shown

    def draft(self, asked: dict, example: bool = False) -> dict:
        book = self.book(str(asked.get("slug")))
        style = asked.get("style")
        if style not in hiding.STYLES:
            raise BadBook("Choose how the words are hidden.")
        question, answer = _line(asked.get("question"), 160), _answer(asked.get("answer"))
        if bool(question) != bool(answer):
            raise BadBook("A question needs an answer, and an answer needs a question. "
                          "Fill in both or neither.")
        wishes = [str(w) for w in asked.get("wishes") or []]
        gift = {"id": secrets.token_hex(4), "token": secrets.token_urlsafe(16),
                "slug": book["slug"], "to": _line(asked.get("to"), 60),
                "from": _line(asked.get("from"), 60),
                "dedication": str(asked.get("dedication") or "").strip()[:600], "style": style,
                "question": question, "answer": answer, "wishes": wishes,
                "finds": hiding.choose(book, style, wishes), "address": "", "height": 0,
                "coins": 0, "state": "draft", "made": int(time.time()), "opened_at": None,
                "example": example}
        return self._keep(gift)

    def shuffle(self, number: str) -> dict:
        with self._lock:
            gift = self._drafted(number)
            gift["finds"] = hiding.choose(self.book(gift["slug"]), gift["style"], gift["wishes"])
            return self._keep(gift)

    def swap(self, number: str, n: int) -> dict:
        with self._lock:
            gift = self._drafted(number)
            gift["finds"] = hiding.swap(self.book(gift["slug"]), gift["style"], gift["finds"], n)
            return self._keep(gift)

    def riddle(self, number: str, n: int, text: str) -> dict:
        with self._lock:
            gift = self._drafted(number)
            gift["finds"][n]["riddle"] = _line(text, 240)
            return self._keep(gift)

    def bind(self, number: str) -> dict:
        """From here on the words are fixed, because they are now the key of a real wallet."""
        with self._lock:
            gift = self._drafted(number)
            gift["height"] = max(1, self.chain.height() - 1)
            gift["address"] = self.chain.restore(f"book-{gift['id']}", self._phrase(gift),
                                                 gift["answer"], gift["height"])
            gift["state"], gift["made"] = "empty", int(time.time())
            return self._keep(gift)

    def fill(self, number: str, amount: object) -> dict:
        with self._lock:
            gift = self._bound(number)
            self.chain.send("purse", gift["address"], to_pico(amount))
            return self.look(number)

    def look(self, number: str) -> dict:
        """Asks the chain what is in the book now."""
        with self._lock:
            gift = self._bound(number)
            name = f"book-{gift['id']}"
            coins, settled = self.chain.balance(name)
            if coins:
                state = "full" if settled else "settling"
            else:
                gift["opened_at"] = self.chain.taken_at(name)
                state = gift["state"] if gift["state"] == "back" else (
                    "opened" if gift["opened_at"] else "empty")
            # An opened book keeps showing what was in it.
            if coins or state == "empty":
                gift["coins"] = coins
            gift["state"] = state
            return self._keep(gift)

    def take_back(self, number: str) -> dict:
        with self._lock:
            gift = self._bound(number)
            self.chain.empty(f"book-{gift['id']}", self.chain.address("purse"))
            gift["state"] = "back"
            return self.look(number)

    def remove(self, number: str) -> None:
        with self._lock:
            gift = self.gift(number)
            if gift["state"] not in ("draft", "back"):
                gift = self._gifts[self.look(number)["id"]]
            if gift["state"] in ("full", "settling"):
                raise CoinTrouble("There are still coins in this book. Take them back first.")
            del self._gifts[number]
            (self._gifts_at / f"{number}.json").unlink()

    # The reader's room

    def by_token(self, token: str) -> dict:
        for gift in self._gifts.values():
            if secrets.compare_digest(gift["token"].encode(), token.encode()):
                if gift["state"] != "draft":
                    return gift
        raise NotFound("There is no book at this address. Check that the whole link was copied.")

    def reading(self, token: str) -> dict:
        gift = self.by_token(token)
        book = self.book(gift["slug"])
        return {"title": book["title"], "author": book["author"], "lang": book["lang"],
                "to": gift["to"], "from": gift["from"], "dedication": gift["dedication"],
                "how": edition.how(gift), "source": book["source"], "question": gift["question"],
                "state": gift["state"], "repeat": gift["repeat"], "practice": self.chain.practice,
                "chapters": [c["title"] for c in book["chapters"]],
                "in_chapter": [f["c"] for f in gift["finds"]]}

    def chapter(self, token: str, number: int) -> str:
        gift = self.by_token(token)
        book = self.book(gift["slug"])
        if not 0 <= number < len(book["chapters"]):
            raise NotFound("The book has no such chapter.")
        return edition.chapter(book, gift["finds"], number)

    def check(self, token: str, word: str) -> int | None:
        """The number of a found word, or None."""
        word = _answer(word)
        return next((n for n, f in enumerate(self.by_token(token)["finds"]) if f["word"] == word),
                    None)

    def hint(self, token: str, have: list) -> dict:
        finds = self.by_token(token)["finds"]
        n = next((n for n in range(24) if n not in have), None)
        if n is None:
            raise NotFound("You have all the words.")
        return {"n": n, "chapter": finds[n]["c"], "paragraph": finds[n]["p"]}

    def open(self, token: str, words: list, answer: str) -> dict:
        gift = self.by_token(token)
        self._unlock(gift, words, answer)
        seen = self.look(gift["id"])
        return {"coins": seen["coins"], "state": seen["state"], "words": self._phrase(gift)}

    def claim(self, token: str, words: list, answer: str, address: str) -> dict:
        with self._lock:
            gift = self.by_token(token)
            self._unlock(gift, words, answer)
            practice = self.chain.practice and address == "practice"
            if practice:
                self.chain.make("reader")
                address = self.chain.address("reader")
            got = self.chain.empty(f"book-{gift['id']}", str(address).strip())
            self.look(gift["id"])
            return {"got": to_xmr(got), "practice": practice}

    def _unlock(self, gift: dict, words: list, answer: str) -> None:
        given = [_answer(w) for w in words]
        wrong = [n + 1 for n, f in enumerate(gift["finds"])
                 if n >= len(given) or given[n] != f["word"]]
        if wrong:
            raise BadBook("The lock does not turn yet. Look again at word "
                          + ", ".join(map(str, wrong[:6])) + ("…" if len(wrong) > 6 else "") + ".")
        if gift["answer"] and _answer(answer) != gift["answer"]:
            raise BadBook("All the words are right. The answer to the question is not. "
                          "Try another spelling.")

    # Pictures and files

    def cover(self, slug: str, gift: dict | None = None) -> bytes:
        name = gift["id"] if gift else slug
        path = (self._covers_at if gift or slug not in books.library()
                else books.LIBRARY / "covers") / f"{name}.jpg"
        if not path.exists():
            book = self.book(slug)
            path.write_bytes(cover.cover(name, book["title"], book["author"],
                                         gift["to"] if gift else ""))
        return path.read_bytes()

    def epub(self, number: str) -> tuple[str, bytes]:
        gift = self._bound(number)
        book = self.book(gift["slug"])
        return book["title"], edition.epub(gift, book, self.cover(gift["slug"], gift))

    def printed(self, number: str) -> str:
        gift = self._bound(number)
        return edition.printed(gift, self.book(gift["slug"]))

    # Inside

    def _phrase(self, gift: dict) -> str:
        return seed.phrase(self.book(gift["slug"])["lang"], [f["word"] for f in gift["finds"]])

    def _drafted(self, number: str) -> dict:
        gift = self.gift(number)
        if gift["state"] != "draft":
            raise BadBook("This book is already bound, so its words cannot change any more.")
        return gift

    def _bound(self, number: str) -> dict:
        gift = self.gift(number)
        if gift["state"] == "draft":
            raise BadBook("Bind this book first.")
        return gift

    def _keep(self, gift: dict) -> dict:
        gift["repeat"] = seed.repeated(self.book(gift["slug"])["lang"],
                                       [f["word"] for f in gift["finds"]])
        with self._lock:
            self._gifts[gift["id"]] = gift
            self._write(self._gifts_at / f"{gift['id']}.json", gift)
        return self.view(gift)

    @staticmethod
    def _write(path: Path, content: dict) -> None:
        half = path.with_suffix(".new")
        half.write_text(json.dumps(content, ensure_ascii=False), encoding="utf8")
        half.replace(path)

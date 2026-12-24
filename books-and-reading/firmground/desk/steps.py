"""Keeps readers' steps as weekly counters, one small file for each book."""

import datetime
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import threading
from collections import Counter
from pathlib import Path

from .ground import ENDINGS, WORDS

ENDINGS_A_DAY, WORDS_A_DAY = 3, 12  # from one network for one book


class TooMany(Exception):
    pass


def week_of(day: datetime.date) -> str:
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02}"


class Doors:
    """Remembers for one day how much came from a network, under a key that is thrown away after it."""

    def __init__(self):
        self.day, self.key, self.seen = None, b"", Counter()

    def pass_through(self, address: str, book: str, word: str, today: datetime.date) -> None:
        if today != self.day:
            self.day, self.key, self.seen = today, secrets.token_bytes(32), Counter()
        ip = ipaddress.ip_address(address)
        network = ipaddress.ip_network(f"{ip}/{24 if ip.version == 4 else 48}", strict=False)
        kind, most = ("ending", ENDINGS_A_DAY) if word in ENDINGS else ("word", WORDS_A_DAY)
        door = hmac.new(self.key, f"{network}|{book}|{kind}".encode(), hashlib.sha256).digest()
        if self.seen[door] >= most:
            raise TooMany
        self.seen[door] += 1


class Steps:
    def __init__(self, folder: Path):
        self.folder, self.lock, self.doors = folder, threading.Lock(), Doors()
        folder.mkdir(parents=True, exist_ok=True)

    def weeks(self, book: str) -> dict:
        path = self.folder / f"{book}.json"
        if not path.exists():
            return {}
        kept = json.loads(path.read_text())
        return {week: {(int(key.split(" ")[0]), key.split(" ")[1]): n for key, n in steps.items()} for week, steps in kept.items()}

    def add(self, book: str, place: int, word: str, address: str, today: datetime.date) -> None:
        if word not in ENDINGS + WORDS or not 0 <= place <= 1000:
            raise ValueError("A step is a place from 0 to 1000 and one of the known words.")
        with self.lock:
            self.doors.pass_through(address, book, word, today)
            weeks = self.weeks(book)
            week = weeks.setdefault(week_of(today), {})
            step = (1000 if word == "finished" else place, word)
            week[step] = week.get(step, 0) + 1
            # Sorted, so that the file does not show in which order steps came.
            text = json.dumps({w: {f"{p} {k}": n for (p, k), n in sorted(s.items())} for w, s in sorted(weeks.items())})
            fresh = self.folder / f"{book}.new"
            fresh.write_text(text)
            os.replace(fresh, self.folder / f"{book}.json")

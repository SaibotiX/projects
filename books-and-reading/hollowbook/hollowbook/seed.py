"""Monero's 25-word keys: which words exist, which 24 make a valid key, and which one is repeated.

Three words carry four bytes of the private key. The 25th word is one of the first 24 again,
picked by a checksum, so a wrong or missing word is noticed.
"""

import zlib
from functools import lru_cache
from pathlib import Path

LISTS = Path(__file__).resolve().parent.parent / "wordlists"
SIZE = 1626


@lru_cache
def words(lang: str) -> tuple[str, ...]:
    return tuple((LISTS / f"{lang}.txt").read_text(encoding="utf8").split())


@lru_cache
def index(lang: str) -> dict[str, int]:
    """By lower case, because a book writes a word small or large as the sentence asks."""
    return {word.lower(): number for number, word in enumerate(words(lang))}


def valid(numbers: list[int]) -> bool:
    """A key must be below the order of the curve; staying under 2^252 is enough and simple."""
    for start in range(0, 24, 3):
        a, b, c = numbers[start : start + 3]
        value = a + SIZE * ((b - a) % SIZE) + SIZE * SIZE * ((c - b) % SIZE)
        if value >= (2**28 if start == 21 else 2**32):
            return False
    return True


def repeated(lang: str, first24: list[str]) -> int:
    """Position, from 0, of the word that is said again as the 25th."""
    prefix = 3 if lang == "en" else 4
    listed = [words(lang)[index(lang)[word]] for word in first24]
    return zlib.crc32("".join(word[:prefix] for word in listed).encode()) % 24


def phrase(lang: str, first24: list[str]) -> str:
    listed = [words(lang)[index(lang)[word]] for word in first24]
    return " ".join([*listed, listed[repeated(lang, first24)]])

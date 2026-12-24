"""The ear of the computer players: which word would a local have put differently?

It knows nothing about a player but the text. For each word it tries the words that learners
confuse it with (another ending, another small word) and looks up how often locals wrote each of
them between the same neighbours, in some hundred thousand sentences by people who state that the
language is their own. "von meine" was never written, "von meiner" hundreds of times: that is a
tell, with its cure. It is deaf to tone and meaning, and the page says so.
"""

import lzma
import math
import re
import sqlite3
import threading
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
PAUSE = re.compile(r"[.,;:!?¡¿()…\n\"“”„«»]+| [-–—] ")

# Small words that learners put in each other's place. One line is one group.
CONFUSED = {
    "en": """in on at to for of from by with since until about into
             is are was were be been has have had am
             make do makes does made did
             a an the
             who which that what
             say tell said told
             much many few little
             hear listen see watch look""",
    "de": """in im ins an am auf aus bei mit nach von vom zu zum zur für seit bis um über
             der die das den dem des
             ein eine einen einem einer
             bin bist ist sind war habe hast hat haben wurde wird
             mich mir dich dir sich ihn ihm sie ihr uns
             als wenn wann ob dass""",
    "it": """di a da in con su per tra fra del al dal nel sul della alla dalla nella
             il lo la i gli le l un uno una
             è ha sono ho sei hai siamo abbiamo era aveva c'è
             mi ti si ci vi me te
             buono bene bello
             che chi cui""",
    "es": """de a en con por para desde hasta sin sobre del al
             el la los las lo un una unos unas
             es está son están soy estoy eres estás era estaba fue hay ha he
             ser estar haber tener
             muy mucho mucha
             bueno buen bien
             me te se le nos""",
}


def words(text: str) -> list[str]:
    return WORD.findall(text)


def phrases(text: str) -> list[list[str]]:
    """The words of a text, lower case, cut where a pause is: across it, neighbours say nothing."""
    return [[w.lower().replace("’", "'") for w in words(part)] for part in PAUSE.split(text)]


@dataclass(frozen=True)
class Tell:
    place: int      # number of the word in the text
    written: str    # the words as the player put them, lower case
    better: str     # the words as locals put them
    seen: int       # how often locals wrote the better one
    seen_written: int
    score: float    # 0: no more than chance. About 3 and more: a local would notice


class Ear:
    def __init__(self, language: str, corpus: Path, folder: Path):
        """Build the index from the sentences on first use (some seconds), then open it."""
        index = folder / f"{language}.db"
        if not index.exists():
            folder.mkdir(parents=True, exist_ok=True)
            unfinished = index.with_suffix(".part")
            unfinished.unlink(missing_ok=True)
            base = sqlite3.connect(unfinished)
            base.execute("CREATE VIRTUAL TABLE said USING fts5(text, person UNINDEXED,"
                         " tokenize='unicode61 remove_diacritics 0')")
            with lzma.open(corpus / f"{language}.tsv.xz", "rt", encoding="utf-8") as lines:
                base.executemany("INSERT INTO said VALUES (?, ?)",
                                 (line.rstrip("\n").split("\t") for line in lines))
            base.commit()
            base.close()
            unfinished.rename(index)
        self._base = sqlite3.connect(index, check_same_thread=False)
        self._base.execute("CREATE VIRTUAL TABLE temp.vocabulary USING fts5vocab(main, said, row)")
        self._counts: dict[str, int] = {}
        self._lock = threading.Lock()
        self._groups = defaultdict(set)
        for line in CONFUSED[language].splitlines():
            for word in line.split():
                self._groups[word].update(line.split())
        self._near: dict[str, list[str]] = defaultdict(list)  # first letters -> known words
        for word, seen in self._base.execute("SELECT term, doc FROM vocabulary WHERE doc >= 8"):
            self._near[word[:3]].append(word)
            self._counts[word] = seen

    def _count(self, run: list[str]) -> int:
        """In how many sentences these words stand side by side."""
        key = " ".join(run).replace("'", " ")
        with self._lock:
            if key not in self._counts:
                self._counts[key] = self._base.execute(
                    "SELECT count(*) FROM said WHERE said MATCH ?", (f'"{key}"',)).fetchone()[0]
            return self._counts[key]

    def _others(self, word: str) -> set[str]:
        return (self._forms(word) | self._groups.get(word, set())) - {word}

    def _forms(self, word: str) -> set[str]:
        """Known words that look like another ending of this one."""
        return {w for w in self._near.get(word[:3], ()) if len(word) > 3 and _apart(word, w) <= 2}

    def listen(self, text: str) -> Tell | None:
        """The strangest place of a text, or None."""
        best, best_rank, start = None, 0.0, 0
        for phrase in phrases(text):
            for i, word in enumerate(phrase):
                before, after = phrase[max(0, i - 1):i], phrase[i + 1:i + 2]
                known, forms = self._count([word]), self._forms(word)
                for other in self._others(word):
                    commonness = max(known, 1) / max(self._count([other]), 1)
                    found = None
                    for left, right in ((before, []), ([], after), (before, after)):
                        if not left and not right:
                            continue
                        as_written = self._count(left + [word] + right)
                        as_locals = self._count(left + [other] + right)
                        single = not left or not right
                        if as_locals < as_written or single and not as_locals:
                            found = None  # it would not fit its other neighbour
                            break
                        score = math.log2((as_locals * commonness + 0.5) / (as_written + 0.5))
                        if as_locals >= 8 and as_written <= 2 and (
                                found is None or score > found.score):
                            found = Tell(start + i, " ".join(left + [word] + right),
                                         " ".join(left + [other] + right), as_locals, as_written,
                                         score)
                    # "mit meine": the ending is the likelier slip than the small word before it.
                    rank = found.score + 4 * (other in forms) if found and found.score > 0 else 0
                    if rank > best_rank:
                        best, best_rank = found, rank
            start += len(phrase)
        return best

    def example(self, better: str) -> tuple[str, str] | None:
        """A short sentence by a local that contains these words: (sentence, who wrote it)."""
        with self._lock:
            return self._base.execute(
                "SELECT text, person FROM said WHERE said MATCH ? ORDER BY length(text) LIMIT 1"
                " OFFSET 0", (f'"{better}"',)).fetchone()


def _apart(a: str, b: str) -> int:
    """Edits between two words: letters added, dropped or changed."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        previous, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (x != y))
    return row[-1]

"""The questions, and the lines of the players the computer plays (practice/*.txt)."""

from dataclasses import dataclass, field
from pathlib import Path

from .ear import words

FOLDER = Path(__file__).resolve().parent.parent / "practice"


@dataclass(frozen=True)
class Slip:
    text: str
    place: int  # number of the word that tells
    instead: str
    why: str


@dataclass
class Question:
    text: str
    local: list[str] = field(default_factory=list)
    learner: list[Slip] = field(default_factory=list)


def load(language: str) -> list[Question]:
    questions: list[Question] = []
    for line in (FOLDER / f"{language}.txt").read_text(encoding="utf-8").splitlines():
        kind, rest = line[:1], line[2:].strip()
        if kind == "?":
            questions.append(Question(rest))
        elif kind == "=":
            questions[-1].local.append(rest)
        elif kind == "~":
            text, instead, why = (part.strip() for part in rest.split("|"))
            before = text[:text.index("[")]
            plain = text.replace("[", "").replace("]", "")
            questions[-1].learner.append(Slip(plain, len(words(before)), instead, why))
    return questions

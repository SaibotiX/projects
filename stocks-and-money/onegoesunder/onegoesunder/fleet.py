"""The companies: what the books said, what became of them, and which of them make up a round."""

import hashlib
import hmac
import json
import pathlib

from . import rules

FILE = pathlib.Path(__file__).parent / "companies.json"


class Fleet:
    """Every company is sealed with a salt before anybody plays, so the site can neither swap one nor
    give away the answers by showing the seals."""

    def __init__(self, secret, path=FILE):
        self.under, self.years = [], {}
        for company in json.loads(pathlib.Path(path).read_text()):
            text = json.dumps(company, sort_keys=True, ensure_ascii=True)
            salt = hmac.new(secret.encode(), text.encode(), hashlib.sha256).hexdigest()[:32]
            paper = {"text": text, "salt": salt}
            (self.under if company["under"] else self.years.setdefault(company["year"], [])).append(paper)
        self.fallen_in = [json.loads(paper["text"])["year"] for paper in self.under]
        self.seals = {"under": [[year, rules.seal(paper["salt"] + paper["text"])]
                                for year, paper in zip(self.fallen_in, self.under)],
                      "years": {str(year): [rules.seal(paper["salt"] + paper["text"]) for paper in papers]
                                for year, papers in self.years.items()}}

    def cast(self, seed, turns):
        """The start of the ring, the place of the company that falls, the papers of all companies in
        their places, and whose end each seat is told."""
        start, place, fallen, others, told = cast(self.seals, seed, turns)
        papers = [self.years[self.fallen_in[fallen]][n] for n in others]
        papers.insert(place - 1, self.under[fallen])
        return start, place, papers, told


def cast(seals, seed, turns):
    return rules.deal(seed, turns, [year for year, _ in seals["under"]],
                      {int(year): len(papers) for year, papers in seals["years"].items()})

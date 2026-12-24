"""Rebuild corpus/*.tsv.xz from Tatoeba exports: python3 tools/build_corpus.py <folder of exports>

The folder holds user_languages.csv and <lang>_sentences_detailed.tsv.bz2 from
https://downloads.tatoeba.org/exports/. Kept: sentences owned by somebody who states that the
language is their native one, and that person's name, which the licence (CC BY 2.0) asks for.
"""

import bz2
import collections
import hashlib
import lzma
import sys
from pathlib import Path

LANGUAGES = {"deu": "de", "eng": "en", "ita": "it", "spa": "es"}
MOST = 200_000
MOST_PER_PERSON = 40_000


def main() -> None:
    source = Path(sys.argv[1])
    target = Path(__file__).resolve().parent.parent / "corpus"
    target.mkdir(exist_ok=True)
    natives = collections.defaultdict(set)
    for line in (source / "user_languages.csv").open(encoding="utf-8"):
        parts = line.rstrip("\n").split("\t")
        if len(parts) >= 3 and parts[1] == "5":
            natives[parts[0]].add(parts[2])
    for long, short in LANGUAGES.items():
        rows = []
        with bz2.open(source / f"{long}_sentences_detailed.tsv.bz2", "rt", encoding="utf-8") as f:
            for line in f:
                number, _, text, person, *_ = line.rstrip("\n").split("\t")
                if person in natives[long] and 8 <= len(text) <= 140:
                    rows.append((hashlib.md5(number.encode()).digest(), text, person))
        rows.sort()
        count, kept = collections.Counter(), []
        for _, text, person in rows:
            if count[person] < MOST_PER_PERSON and len(kept) < MOST:
                count[person] += 1
                kept.append(f"{text}\t{person}\n")
        with lzma.open(target / f"{short}.tsv.xz", "wt", encoding="utf-8", preset=6) as f:
            f.writelines(sorted(kept))
        print(short, len(rows), "native,", len(kept), "kept,", len(count), "people")


if __name__ == "__main__":
    main()

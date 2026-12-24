"""Makes overheard/tongues from exports of Tatoeba: words, the sieve of pairs, example sentences.

    python3 tools/make_tongues.py FOLDER     with xxx_sentences.tsv.bz2 and xxx-eng_links.tsv.bz2
"""

import bz2
import gzip
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from overheard.tongue import FOLDER, SIEVE_HASHES, places, words  # noqa: E402

CODES = {"es": "spa", "fr": "fra", "de": "deu", "it": "ita", "pt": "por", "en": "eng"}
WORDS, EXAMPLE_WORDS, EXAMPLES, BITS = 20000, 6000, 3, 9


def rows(path):
    with bz2.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            yield line.rstrip("\n").split("\t")


def packed(text):
    return gzip.compress(text.encode(), 9, mtime=0)


def main(source):
    FOLDER.mkdir(exist_ok=True)
    english = {int(r[0]): r[2] for r in rows(source / "eng_sentences.tsv.bz2") if len(r[2]) < 70}
    for lang, code in CODES.items():
        sentences = [(int(r[0]), r[2]) for r in rows(source / f"{code}_sentences.tsv.bz2")]
        count = Counter(w for _, s in sentences for w in words(s))
        listed = [w for w, _ in sorted(count.items(), key=lambda x: (-x[1], x[0]))[:WORDS]]
        rank = {w: i for i, w in enumerate(listed)}
        pairs = set()
        for _, s in sentences:
            w = words(s)
            pairs.update(f"{a} {b}" for a, b in zip(w, w[1:]) if a in rank and b in rank)
        sieve = bytearray(len(pairs) * BITS // 8 + 1)
        for pair in pairs:
            for p in places(pair, len(sieve) * 8):
                sieve[p >> 3] |= 1 << (p & 7)
        links = {}
        if lang != "en":
            for a, b in rows(source / f"{code}-eng_links.tsv.bz2"):
                if int(b) in english:
                    links.setdefault(int(a), int(b))
        found = {}
        for n, s in sorted(sentences, key=lambda x: (abs(len(x[1]) - 32), x[0])):
            if len(s) > 80 or lang != "en" and n not in links:
                continue
            for w in set(words(s)):
                if rank.get(w, WORDS) < EXAMPLE_WORDS and len(found.setdefault(w, [])) < EXAMPLES:
                    found[w].append(f"{w}\t{n}\t{s}\t{english[links[n]] if lang != 'en' else ''}")
        (FOLDER / f"{lang}.words.gz").write_bytes(packed("\n".join(listed)))
        (FOLDER / f"{lang}.pairs").write_bytes(sieve)
        (FOLDER / f"{lang}.examples.gz").write_bytes(packed("\n".join(x for w in listed for x in found.get(w, []))))
        print(lang, len(sentences), "sentences", len(pairs), "pairs", len(found), "words with examples", flush=True)


main(Path(sys.argv[1]))

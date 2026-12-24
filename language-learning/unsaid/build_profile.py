"""Rebuilds unsaid/profile.json, the habits of native writers, from two Universal Dependencies
treebanks. Not needed to run unsaid; run it after changing a structure.

    git clone --depth 1 https://github.com/UniversalDependencies/UD_English-GUM
    git clone --depth 1 https://github.com/UniversalDependencies/UD_English-EWT
    python3 build_profile.py UD_English-GUM UD_English-EWT

Only the raw sentences are taken; they are parsed again by the parser that will read the learner.
"""

import json
import re
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))

from unsaid import odds
from unsaid.parse import Parser
from unsaid.profile import PATH
from unsaid.structures import STRUCTURES, find

REGISTERS = {
    "talk": ["conversation", "podcast", "interview", "vlog"],
    "notes": ["letter", "email", "answers", "reviews", "newsgroup", "weblog"],
    "prose": ["essay", "speech", "bio", "fiction", "voyage", "news", "textbook", "academic", "whow",
              "weblog"],
}
WORD_RATE = 0.0004
COARSE = re.compile(r"fuck|shit|damn|kill|bomb|dead|sex|terror|crap|gun|war\b|attack", re.I)
parser = None


def texts(folder):
    found, genre = {}, None
    for path in sorted(Path(folder).glob("*.conllu")):
        for line in path.open(encoding="utf-8"):
            if line.startswith("# newdoc id = "):
                name = line[14:].strip()
                genre = name.split("_")[1] if name.startswith("GUM_") else name.split("-")[0]
                found[name] = (genre, [])
            elif line.startswith("# text = "):
                found[name][1].append(line[9:].strip())
    return [(name, genre, lines) for name, (genre, lines) in found.items()]


def read(text):
    global parser
    parser = parser or Parser()
    name, genre, lines = text
    words, counts, examples = 0, {}, {}
    for sentence in parser("\n".join(lines)):
        words += len(sentence.words())
        hits = find(sentence)
        for key, tokens in hits.items():
            counts[key] = counts.get(key, 0) + len(tokens)
        clean = re.fullmatch(r"[A-Z][a-zA-Z ,']{25,75}[.?!]", sentence.text)
        if clean and not name.startswith("GUM_") and not COARSE.search(sentence.text):
            for key in hits:
                examples.setdefault(key, []).append(sentence.text)
    return genre, words, counts, examples


def main(folders):
    with ProcessPoolExecutor(3) as pool:
        read_texts = list(pool.map(read, [t for f in folders for t in texts(f)], chunksize=20))
    profile = {"registers": {}, "examples": {}}
    small_words = {k for _, _, counts, _ in read_texts for k in counts if k.startswith("word:")}
    groups = {name: [(w, c) for genre, w, c, _ in read_texts if genre in genres and w >= 30]
              for name, genres in REGISTERS.items()}
    common = [k for k in small_words if all(
        sum(c.get(k, 0) for _, c in group) >= WORD_RATE * sum(w for w, _ in group)
        for group in groups.values())]
    for name, group in groups.items():
        profile["registers"][name] = {
            key: [round(rate, 7), round(spread, 3)]
            for key in [*STRUCTURES, *sorted(common)]
            for rate, spread in [odds.fit([(c.get(key, 0), w) for w, c in group])]}
    for key in STRUCTURES:
        pool = sorted({e for *_, examples in read_texts for e in examples.get(key, [])},
                      key=lambda e: zlib.crc32(e.encode()))
        profile["examples"][key] = pool[:3]
    PATH.write_text(json.dumps(profile, indent=1), encoding="utf-8")
    print(len(read_texts), "texts,", sum(w for _, w, *_ in read_texts), "words,",
          len(STRUCTURES), "structures,", len(common), "small words")


if __name__ == "__main__":
    main(sys.argv[1:])

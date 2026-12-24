"""What a plain processor finds alone: writes the starting book of every language of a family.

Miners start from the result, so a block is worth only what this search did not find. The search is
machine.cpp; compile it first:  g++ -O3 -march=native -o <program> tools/machine.cpp
Usage: machine.py <program> <seconds for 2000 words> <family>  > part of start.txt
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from soundlaw.laws import Alphabet, kind        # noqa: E402
from soundlaw.ledger import load_words          # noqa: E402


def main(program, seconds, family):
    books = [w for w in load_words().values() if w.family == family]
    sounds = Alphabet()
    out = []
    for w in books:
        counted = [p for p, x in zip(w.pairs, w.witness) if not x]
        out.append(f"{w.key} {len(counted)} {(len(counted) / 2000) ** .5:.3f}")
        for pair in counted:
            for side in pair[:2]:
                sounds.word(side)
                out.append(" ".join(map(str, [len(side.split())] + [list(sounds.char).index(s) for s in side.split()])))
    head = [str(len(sounds.char))] + [f"{s} {'VCT'.index(kind(s))}" for s in sounds.char]
    subprocess.run([program, seconds], input="\n".join(head + out), text=True, check=True)


main(*sys.argv[1:])

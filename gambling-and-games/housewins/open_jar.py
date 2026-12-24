#!/usr/bin/env python3
"""Opens a jar from its paper alone, on any computer, once its day has come."""

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "deps"))


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("paper", type=Path)
    options.add_argument("--slip", help="the friend's slip, to open the jar before its day")
    options.add_argument("--practice-book", type=Path,
                         help="book.json of a practice table, whose clock is not public")
    chosen = options.parse_args()
    from housewins import keys, timelock

    text = chosen.paper.read_text()
    paper = json.loads(text[text.index("\n{") :])
    clock, now = timelock.Drand(), time.time()
    if paper["clock"] == "practice" and not chosen.slip:
        if not chosen.practice_book:
            sys.exit("This is a practice jar: add --practice-book data/regtest/book.json")
        kept = json.loads(chosen.practice_book.read_text())
        clock, now = timelock.PracticeClock(int(kept["clock"])), now + kept["ahead"]
    if chosen.slip:
        if not paper["half"]:
            sys.exit("This jar was made without a friend's slip.")
        spend = bytes(a ^ b for a, b in zip(bytes.fromhex(paper["half"]),
                                            bytes.fromhex(chosen.slip), strict=True))
    else:
        try:
            sealed = paper["sealed"]
            spend = timelock.unlock(sealed, clock.signature(sealed["round"], now))
        except timelock.NotYet as early:
            sys.exit(str(early))
    if int.from_bytes(spend, "little") >= keys.ORDER \
            or keys.address(spend, paper["network"]) != paper["address"]:
        sys.exit("The parts do not belong together; nothing was opened.")
    print("The jar is open. In any Monero wallet choose 'restore from keys' and enter:\n")
    print("  address         ", paper["address"])
    print("  view key        ", paper["view"])
    print("  spend key       ", spend.hex())
    print("  restore height  ", paper["height"])


if __name__ == "__main__":
    main()

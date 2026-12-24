"""Makes the list for a new ledger: what earlier lists asked and an earlier ledger left unsolved.

    python3 tools/next_list.py TARGET LEDGER LIST...

What was solved, and what a machine could do, comes along as known patterns. The ledger belongs to
the first LIST and must have been checked by the version of safematch that wrote it.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from safematch import automata, syntax  # noqa: E402


def main(target, ledger, *lists):
    data = []
    for path in lists:
        with open(path, encoding="utf-8") as fh:
            data.append(json.load(fh))
    pieces = [p for d in data for p in d["pieces"]]
    known = [p | {"by": p.get("by", "machine")} for d in data for p in d.get("known", d.get("by_machine"))]
    items, solved = {p["id"]: p for p in pieces}, {}
    with open(ledger, encoding="utf-8") as fh:
        for line in fh:
            b = json.loads(line)
            if b["height"]:
                full = {n: p["pattern"] for n, p in solved.items()}
                solved[b["piece"]] = items[b["piece"]] | {
                    "pattern": syntax.expand(b["pattern"], full), "by": b["miner"]}
    for name, p in list(solved.items()):     # today's checks must agree; else it is asked again
        try:
            pattern = syntax.parse_pattern(p["pattern"])
            literal = automata.Automaton(syntax.parse_pattern(p["literal"]), False)
            good = automata.readings(automata.Automaton(pattern, True))[0] <= automata.WAYS and \
                not automata.difference(automata.Automaton(pattern, False), literal)
        except syntax.Refused:
            good = False
        if not good:
            print("asked again:", name)
            del solved[name]
    out = data[0] | {
        "source_sha256": {k: v for d in data for k, v in d["source_sha256"].items()},
        "stats": [d["stats"] for d in data],
        "pieces": [p for p in pieces if p["id"] not in solved], "known": known + list(solved.values())}
    out.pop("by_machine", None)
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=0, sort_keys=True)
    print(len(out["pieces"]), "pieces,", len(solved), "solved before,", len(known), "by machine")


if __name__ == "__main__":
    main(*sys.argv[1:])

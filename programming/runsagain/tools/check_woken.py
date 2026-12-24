"""Checks woken.json, the programs that needed no repair, as a repair is checked. With a folder of JSON
files it takes in those that pass, so that a new description needs no work by hand.

    python3 tools/check_woken.py [FOLDER]
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from runsagain.build import Refused  # noqa: E402
from runsagain.pieces import Pieces  # noqa: E402
from runsagain.repair import judge, read_repair, read_rest  # noqa: E402


def main(folder=""):
    pieces, target = Pieces(), HERE / "woken.json"
    known = {d["piece"]: d for d in (json.loads(target.read_text()) if target.exists() else [])}
    new = [json.loads(p.read_text()) for p in sorted(Path(folder).glob("*.json"))] if folder else list(known.values())
    for d in new:
        try:
            if d["changes"] or d["piece"] not in pieces:
                raise Refused("it is not on the list, or changes the text")
            piece = pieces[d["piece"]]
            own = read_repair(d, piece) | read_rest(d, piece)
            judge(piece, own, {})
            known[d["piece"]] = own
            print("right:", d["piece"], flush=True)
        except Refused as e:
            print("WRONG:", d["piece"], str(e)[:1500], flush=True)
    if folder:
        target.write_text(json.dumps([known[k] for k in sorted(known)], indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])

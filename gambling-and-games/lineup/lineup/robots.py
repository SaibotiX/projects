"""Practice jurors, played by the computer, so that one person can try a whole trial alone.

They do not know the question either. Each one measures every picture in a few general ways, how
bunched, how slanted, how uneven, and points at the one that is furthest from the others, with a
shaky hand.
"""

import json
import random
import secrets
from statistics import fmean, pstdev

SHAKE = 0.6


def _slant(values):
    middle = (len(values) - 1) / 2
    spread = pstdev(values) or 1
    return abs(fmean((i - middle) * v for i, v in enumerate(values))) / spread / len(values)


def _touching(values):
    return fmean(a * b for a, b in zip(values, values[1:]))


def _columns(values, cols):
    return pstdev([fmean(values[c::cols]) for c in range(min(cols, len(values)))])


def features(sheet, pic):
    kind = sheet["kind"]
    if kind in ("days", "row"):
        on = [int(x) for x in pic]
        return [_touching(on), _slant(on)] + ([_columns(on, sheet["cols"])] if kind == "days" else [])
    if kind == "pair":
        return [fmean(int(a) * int(b) for a, b in zip(*pic))]
    if kind == "groups":
        return [abs(fmean(pic[0]) - fmean(pic[1]))]
    if kind == "tally":
        return [pstdev(pic) / (fmean(pic) or 1)]
    middle = fmean(pic)
    return [_slant(pic), _touching([x - middle for x in pic])]


def pick(sheet, rng=random):
    """The picture one practice juror points at."""
    table = list(zip(*(features(sheet, pic) for pic in sheet["pics"])))
    best = [0.0] * len(sheet["pics"])
    for column in table:
        middle, spread = fmean(column), pstdev(column) or 1
        best = [max(b, (x - middle) / spread) for b, x in zip(best, column)]
    seen = [b + rng.gauss(0, SHAKE) for b in best]
    return seen.index(max(seen))


def sit(court):
    """One more computer look at every matter that waits for a jury."""
    for row in court.waiting():
        court.look(row["id"], secrets.token_hex(16), pick(json.loads(row["sheet"])), "computer")

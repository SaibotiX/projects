"""What readers' steps say about the ground of a book, and when they may change a map.

A book's steps are counters: {week: {(place, word): how many}}. A place is 0 to 1000 along the book.
Nothing here knows who took a step, or when within the week.
"""

import math
import statistics

ENDINGS = ("stopped", "finished")
WORDS = ("glad", "so-so", "sorry")
FEW, FEW_WEEKS = 20, 4  # below either, readers are counted and shown, but change nothing
START = 10  # readers any single week may weigh, however new the map is


def weights(weeks: dict[str, dict]) -> dict[str, float]:
    """How much one ending of each week counts, 0 to 1. A week weighs at most a quarter of all the
    others together and three times the usual week: a crowd that comes at once is held back, one that
    keeps coming is not."""
    sizes = {week: sum(n for (_, word), n in steps.items() if word in ENDINGS) for week, steps in weeks.items()}
    usual = 3 * statistics.median([size for size in sizes.values() if size] or [0])
    counted = {week: min(float(START), size) for week, size in sizes.items()}
    for _ in range(200):
        total = sum(counted.values())
        grown = {week: max(counted[week], min(size, usual, (total - counted[week]) / 4)) for week, size in sizes.items()}
        if sum(grown.values()) - total < 0.01:
            break
        counted = grown
    return {week: counted[week] / size if size else 1.0 for week, size in sizes.items()}


def between(part: float, whole: float, z: float = 1.96) -> tuple[float, float]:
    """The range in which the true share probably lies (Wilson)."""
    if whole <= 0:
        return 0.0, 1.0
    share, square = part / whole, z * z / whole
    middle, reach = share + square / 2, z * math.sqrt(share * (1 - share) / whole + square / (4 * whole))
    return max(0.0, (middle - reach) / (1 + square)), min(1.0, (middle + reach) / (1 + square))


def survey(weeks: dict[str, dict], stretches: list[dict]) -> dict:
    """The state of a map. `stretches` are {id, from, to} with places from 0 to 1000."""
    weight = weights(weeks)
    stops, finished, given = [0.0] * 1001, 0.0, 0
    weekly = {week: [0.0] * 1001 for week in weeks}
    for week, steps in weeks.items():
        for (place, word), n in steps.items():
            if word == "stopped":
                stops[place] += n * weight[week]
                weekly[week][place] += n * weight[week]
            elif word == "finished":
                finished += n * weight[week]
            if word in ENDINGS:
                given += n
    readers = finished + sum(stops)
    reached = [readers] * 1002
    for place in range(1001):
        reached[place + 1] = reached[place] - stops[place]
    used = sum(1 for week in weeks if weight[week] and any(word in ENDINGS for _, word in weeks[week]))
    ready = readers >= FEW and used >= FEW_WEEKS

    # Stops for each reader and each step of the way, outside everything that is drawn: the even pace.
    drawn = [any(s["from"] <= place <= s["to"] for s in stretches) for place in range(1001)]
    walked = sum(reached[place] for place in range(1001) if not drawn[place])
    pace = (sum(stops[place] for place in range(1001) if not drawn[place]) + 0.5) / (walked + 500)

    def look(start: int, end: int, z: float = 1.96) -> dict:
        came, turned = reached[start], sum(stops[start : end + 1])
        low, high = between(turned, came, z)
        return {"came": came, "turned": turned, "low": low, "high": high, "even": 1 - (1 - pace) ** (end - start + 1)}

    def without_loudest(seen: dict, start: int, end: int, z: float = 1.96) -> float:
        """The low end again, without the week that says most for it: no single week moves a map."""
        loud = max((sum(counts[start : end + 1]) for counts in weekly.values()), default=0.0)
        return between(max(0.0, seen["turned"] - loud), max(0.001, seen["came"] - loud), z)[0]

    said = {}
    for stretch in stretches:
        seen = look(stretch["from"], stretch["to"])
        words = {word: 0.0 for word in WORDS}
        for week, steps in weeks.items():
            # Words are held to the same measure as endings: no week speaks louder than its readers.
            total = sum(n for (_, word), n in steps.items() if word in WORDS)
            most = max(START, sum(n * weight[week] for (_, word), n in steps.items() if word in ENDINGS))
            for (place, word), n in steps.items():
                if word in WORDS and stretch["from"] <= place <= stretch["to"]:
                    words[word] += n * min(1.0, most / total)
        verdict = "drawn"
        if ready and seen["came"] >= FEW:
            if without_loudest(seen, stretch["from"], stretch["to"]) > seen["even"]:
                verdict = "borne out"
            elif seen["high"] < max(2 * seen["even"], 0.05):
                verdict = "walked across"
            else:
                verdict = "open"
        said[stretch["id"]] = {
            "came": round(seen["came"]), "turned": round(seen["turned"]), "verdict": verdict,
            "low": round(seen["low"], 3), "high": round(seen["high"], 3),
            "words": {word: round(n) for word, n in words.items()},
        }

    found = []
    if ready:
        tried = []
        for start in range(0, 1001):
            for end in range(start + 9, min(start + 41, 1001), 4):
                if any(drawn[start : end + 1]):
                    break
                seen = look(start, end, 3.0)  # many places are tried, so chance needs a higher bar
                if seen["came"] >= FEW and seen["turned"] >= 5 and seen["low"] > 1.5 * seen["even"]:
                    tried.append((seen["low"] / seen["even"], start, end, seen))
        for _, start, end, seen in sorted(tried, key=lambda t: -t[0]):
            # The clearest place stands for everything near it.
            if all(start > f["to"] + 40 or end < f["from"] - 40 for f in found) and \
                    without_loudest(seen, start, end, 3.0) > seen["even"]:
                found.append({"from": start, "to": end, "came": round(seen["came"]), "turned": round(seen["turned"])})
        found.sort(key=lambda f: f["from"])

    return {
        "stage": "readers" if ready else "few" if given else "none",
        "readers": round(readers), "given": given, "aside": given - round(readers), "weeks": used,
        "finished": round(finished), "stretches": said, "found": found,
    }

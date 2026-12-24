"""The practice corner: readers played by the computer, to show how a map grows and what a flood does.

They go through the same ground.survey as real ones, live in memory for one answer, and have no way
to the real steps.
"""

import random

from .ground import survey

A_WEEK = 25


def play(book: str, stretches: list[dict], weeks: int, flood: int) -> dict:
    """`weeks` weeks of 25 invented readers who find the first soft stretch hard, do not mind the last
    one, and stop at one more place that nobody has drawn. In the last week `flood` false votes
    claim that everybody stops at the very beginning of the book."""
    dice = random.Random(f"firm ground {book}")
    hole = _dry_place(stretches)
    calm = stretches[-1]["id"] if len(stretches) > 1 else None
    hazard = [0.0004] * 1001
    for i, stretch in enumerate(stretches):
        if stretch["id"] != calm:
            share = 0.24 if i == 0 else 0.12
            for place in range(stretch["from"], stretch["to"] + 1):
                hazard[place] = share / (stretch["to"] - stretch["from"] + 1)
    for place in range(hole, hole + 16):
        hazard[place] = 0.012
    steps: dict[str, dict] = {}
    for week in range(weeks):
        counters = steps.setdefault(f"week {week + 1:02}", {})
        for _ in range(A_WEEK):
            place = next((p for p in range(1001) if dice.random() < hazard[p]), None)
            step = (1000, "finished") if place is None else (place, "stopped")
            counters[step] = counters.get(step, 0) + 1
            for stretch in stretches:
                if (place is None or place > stretch["to"]) and dice.random() < 0.3:
                    word = dice.choices(("glad", "so-so", "sorry"), (7, 2, 1))[0]
                    counters[(stretch["from"], word)] = counters.get((stretch["from"], word), 0) + 1
    if flood and weeks:
        last = steps[f"week {weeks:02}"]
        last[(5, "stopped")] = last.get((5, "stopped"), 0) + flood
    return {"hole": [hole, hole + 15], "calm": calm, "false": flood, **survey(steps, stretches)}


def _dry_place(stretches: list[dict]) -> int:
    """The middle of the widest gap between stretches."""
    edges = [0] + [edge for s in stretches for edge in (s["from"], s["to"])] + [1000]
    gaps = [(edges[i + 1] - edges[i], edges[i]) for i in range(0, len(edges), 2)]
    width, start = max(gaps)
    return start + max(1, width // 2 - 8)

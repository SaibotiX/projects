"""Checks rounds that were played, without trusting the site: every lock, every draw, every coin."""

import json
import urllib.request

from . import rules
from .fleet import cast


def check(record, seals):
    """The first thing that is wrong with a round, or None."""
    if rules.seal(record["seed"]) != record["lock"]:
        return "the opened seed does not fit the lock"
    if record.get("broken"):
        return None
    for seat, player in enumerate(record["seats"]):
        if player["kind"] == "house" and record["turns"][seat] != rules.house_turn(record["seed"], seat):
            return f"{player['name']} did not turn the ring as the seed says"
    start, place, fallen, others, told = cast(seals, record["seed"], record["turns"])
    if [start, place, told] != [record["start"], record["under"], record["told"]]:
        return "the lot fell differently"
    year, seal = seals["under"][fallen]
    expected = [seals["years"][str(year)][n] for n in others]
    expected.insert(place - 1, seal)
    if [rules.seal(paper["salt"] + paper["text"]) for paper in record["papers"]] != expected:
        return "these are not the companies the lot chose"
    again = rules.Round(record["seed"], place, told)
    for number, step in enumerate(record["steps"], 1):
        happened = again.stand(list(zip(step["asked"], step["wanted"])))
        if any(happened[key] != step[key] for key in happened):
            return f"step {number} was not settled by the rules"
    if not again.over or again.winner() != record["winner"]:
        return "the end is not the right one"
    return None


def fetch(url):
    """(number, what is wrong or None) for all rounds of a site, oldest first."""
    def get(path):
        with urllib.request.urlopen(url.rstrip("/") + path, timeout=30) as answer:
            return json.load(answer)
    home, seals = get("/api/home"), get("/api/seals")
    playing = {table["number"] for table in home["live"]}
    for number in range(1, home["next"]):
        if number not in playing:
            yield number, check(get(f"/api/round?number={number}"), seals)

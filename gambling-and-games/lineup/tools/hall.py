#!/usr/bin/env python3
"""Builds web/hall.json, the famous suspicions, from the original files. Usage: hall.py FOLDER-WITH-SOURCES

The folder holds the files named in SOURCES, downloaded by hand from there. Everything else that is
said about a case stands in hall_texts.json.
"""

import csv
import datetime as dt
import json
import sys
from pathlib import Path

SOURCES = {
    "births.csv": "https://raw.githubusercontent.com/fivethirtyeight/data/master/births/US_births_2000-2014_SSA.csv",
    "prussian.csv": "https://vincentarelbundock.github.io/Rdatasets/csv/pscl/prussian.csv",
    "eurofxref-hist.csv": "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip (unpacked)",
    "powerball.csv": "https://data.ny.gov/resource/d6yy-54nr.csv?$limit=5000",
    "quakes.csv": "https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&starttime=1950-01-01"
                  "&endtime=2026-01-01&minmagnitude=8&orderby=time-asc",
    "epl.json": "https://raw.githubusercontent.com/openfootball/football.json/master/2015-16/en.1.json",
    "nyrain.csv": "https://www.ncei.noaa.gov/access/services/data/v1?dataset=daily-summaries&stations=USW00094728"
                  "&startDate=2025-01-01&endDate=2025-12-31&dataTypes=PRCP&format=csv&units=metric",
    "temp.csv": "https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/global/time-series/globe/"
                "land_ocean/12/12/1880-2025/data.csv",
}
WEEK, DAY = dt.timedelta(7), dt.timedelta(1)
MONTH_OF_MOON = 29.530588853  # mean length in days; new moon of 2000-01-06 18:14 UTC


def rows(name):
    with open(SRC / name, encoding="utf-8") as file:
        return list(csv.DictReader(line for line in file if not line.startswith("#")))


def moon_age(day):
    noon = dt.datetime.combine(day, dt.time(17))  # about noon in New York
    return (noon - dt.datetime(2000, 1, 6, 18, 14)).total_seconds() / 86400 % MONTH_OF_MOON


def births():
    return {dt.date(int(r["year"]), int(r["month"]), int(r["date_of_month"])): int(r["births"]) for r in rows("births.csv")}


def friday():
    born = births()
    fridays = [d for d in born if d.weekday() == 4 and d.day == 13 and d - WEEK in born and d + WEEK in born]
    v = [born[d + k * WEEK] for d in fridays for k in (-1, 0, 1)]
    return {"kind": "groups", "v": v, "g": [0, 1, 0] * len(fridays)}


def moon():
    born, bins = births(), [[] for _ in range(30)]
    for day, n in born.items():
        near = [born.get(day + k * WEEK) for k in (-2, -1, 1, 2)]
        if None not in near:  # against the same weekday around it, or weekends would drown everything
            bins[int(moon_age(day) / MONTH_OF_MOON * 30)].append(n / (sum(near) / 4))
    return {"kind": "line", "ask": "trend", "v": [round(sum(b) / len(b), 5) for b in bins]}


def dice():
    # Wolf 1882, table XXIV: rows are the red die, columns the white one.
    table = [[547, 587, 500, 462, 621, 690], [609, 655, 497, 535, 651, 684], [514, 540, 468, 438, 587, 629],
             [462, 507, 414, 413, 509, 611], [551, 562, 499, 506, 658, 672], [563, 598, 519, 487, 609, 646]]
    assert sum(map(sum, table)) == 20000
    return {"kind": "tally", "n": [sum(column) for column in zip(*table)]}


def lottery():
    n = [0] * 26
    for r in rows("powerball.csv"):
        if "2015-10-07" <= r["draw_date"][:10] < "2026-12-01":  # since then 26 red balls
            n[int(r["winning_numbers"].split()[5]) - 1] += 1
    return {"kind": "tally", "n": n}


def horses():
    corps = {}
    for r in rows("prussian.csv"):
        corps[r["corp"]] = corps.get(r["corp"], 0) + int(r["y"])
    assert sum(corps.values()) == 196 and len(corps) == 14
    return {"kind": "tally", "n": list(corps.values())}


def rings():
    whole = [66, 69, 68, 67, 72, 73, 70, 78, 67, 67, 75, 70, 81, 76, 79, 76]
    hurt = [70, 57, 63, 70, 53, 75, 58]
    return {"kind": "groups", "v": whole + hurt, "g": [0] * len(whole) + [1] * len(hurt)}


def maize():
    crossed = [23.5, 12, 21, 22, 19.125, 21.5, 22.125, 20.375, 18.25, 21.625, 23.25, 21, 22.125, 23, 12]
    selfed = [17.375, 20.375, 20, 20, 18.375, 18.625, 18.625, 15.25, 16.5, 18, 16.25, 18, 12.75, 15.5, 18]
    assert (sum(crossed), sum(selfed)) == (302.875, 263.625)  # Darwin's own totals, 302.88 and 263.63
    return {"kind": "groups", "v": selfed + crossed, "g": [0] * 15 + [1] * 15}


def quakes():
    on = [0] * (76 * 12)
    for r in rows("quakes.csv"):
        on[(int(r["time"][:4]) - 1950) * 12 + int(r["time"][5:7]) - 1] = 1
    return {"kind": "days", "ask": "bunches", "cols": 38, "on": on}


def wet(first, last):
    rain = {dt.date.fromisoformat(r["DATE"]): float(r["PRCP"]) >= 1 for r in rows("nyrain.csv")}
    return [(first + i * DAY, int(rain[first + i * DAY])) for i in range((last - first).days + 1)]


def weekend():
    return {"kind": "days", "ask": "weekday", "cols": 7,
            "on": [x for _, x in wet(dt.date(2025, 3, 31), dt.date(2025, 9, 28))]}


def moonrain():
    days = wet(dt.date(2025, 3, 31), dt.date(2025, 9, 28))
    return {"kind": "pair", "cols": 7, "b": [x for _, x in days],
            "a": [int(abs(moon_age(d) - MONTH_OF_MOON / 2) < 1.5) for d, _ in days]}


def leicester():
    on = []
    for m in sorted(json.loads((SRC / "epl.json").read_text("utf-8"))["matches"], key=lambda m: m["date"]):
        if "Leicester City" in (m["team1"], m["team2"]):
            ours, theirs = m["score"]["ft"] if m["team1"] == "Leicester City" else reversed(m["score"]["ft"])
            on.append(int(ours > theirs))
    assert (len(on), sum(on)) == (38, 23)
    return {"kind": "row", "on": on}


def euro():
    return [float(r["USD"]) for r in reversed(rows("eurofxref-hist.csv")) if "2008-01-01" <= r["Date"] <= "2009-12-31"]


def curve():
    return {"kind": "line", "ask": "path", "v": euro()}


def storms():
    v = euro()
    return {"kind": "line", "ask": "storms", "v": [round(100 * (b / a - 1), 4) for a, b in zip(v, v[1:])]}


def warmth():
    return {"kind": "line", "ask": "trend", "v": [float(r["Departure from Average"]) for r in rows("temp.csv")]}


SRC = Path(sys.argv[1])
HERE = Path(__file__).resolve().parent
texts = json.loads((HERE / "hall_texts.json").read_text("utf-8")) if (HERE / "hall_texts.json").exists() else {}
made = [friday, moon, dice, lottery, horses, rings, maize, quakes, weekend, moonrain, leicester, curve, storms, warmth]
cases = {f.__name__: {**texts.get(f.__name__, {}), "data": f()} for f in made}
order = [name for name in texts if name in cases] or list(cases)
(HERE.parent / "web" / "hall.json").write_text(
    json.dumps([{"id": name, **cases[name]} for name in order], ensure_ascii=False, separators=(",", ":")), "utf-8")
print(len(order), "cases")

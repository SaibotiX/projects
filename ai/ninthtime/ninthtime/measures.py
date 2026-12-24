"""Conversions. Somebody who asks for 180 C in F today and for 200 C next month does not lack a
number but the ladder both stand on, so all of them become one ladder with the asked rungs marked."""

import re

# unit: (dimension, factor to the base unit, name on the sheet). Cups, spoons, pints: United States.
UNITS = {
    "c": ("temperature", None, "°C"), "f": ("temperature", None, "°F"),
    "g": ("mass", 1, "g"), "kg": ("mass", 1000, "kg"), "oz": ("mass", 28.349523125, "oz"),
    "lb": ("mass", 453.59237, "lb"),
    "ml": ("volume", 1, "ml"), "cl": ("volume", 10, "cl"), "l": ("volume", 1000, "l"),
    "cup": ("volume", 236.5882365, "US cup"), "tbsp": ("volume", 14.78676478125, "US tbsp"),
    "tsp": ("volume", 4.92892159375, "US tsp"), "floz": ("volume", 29.5735295625, "US fl oz"),
    "pint": ("volume", 473.176473, "US pint"), "gallon": ("volume", 3785.411784, "US gallon"),
    "mm": ("length", .001, "mm"), "cm": ("length", .01, "cm"), "m": ("length", 1, "m"),
    "km": ("length", 1000, "km"), "in": ("length", .0254, "in"), "ft": ("length", .3048, "ft"),
    "yd": ("length", .9144, "yd"), "mi": ("length", 1609.344, "miles"),
    "kmh": ("speed", 1, "km/h"), "mph": ("speed", 1.609344, "mph"),
}
NAMES = {
    "c": "c|°c|celsius|centigrade|grad celsius|degrees c|degrees celsius",
    "f": "f|°f|fahrenheit|grad fahrenheit|degrees f|degrees fahrenheit",
    "g": "g|grams?|gramm|gr", "kg": "kg|kilos?|kilograms?|kilogramm", "oz": "oz|ounces?|unzen?",
    "lb": "lbs?|pounds?", "ml": "ml|millilit(?:er|re)s?|milliliter", "cl": "cl|centilit(?:er|re)s?",
    "l": "l|lit(?:er|re)s?", "cup": "cups?", "tbsp": "tbsp|tablespoons?", "tsp": "tsp|teaspoons?",
    "floz": "fl\\.? ?oz|fluid ounces?", "pint": "pints?", "gallon": "gallons?|gal",
    "mm": "mm|millimet(?:er|re)s?", "cm": "cm|centimet(?:er|re)s?|zentimeter",
    "m": "m|met(?:er|re)s?", "km": "km|kilomet(?:er|re)s?", "in": "in|inch|inches|zoll",
    "ft": "ft|feet|foot|fuß", "yd": "yd|yards?", "mi": "mi|miles?|meilen?",
    "kmh": "km/h|kmh|kph", "mph": "mph",
}
_unit = "|".join(f"(?:{v})" for v in sorted(NAMES.values(), key=len, reverse=True))
_number = r"(?P<n>\d+\s\d/\d|\d/\d|\d+(?:[.,]\d+)?)?"
FORWARD = re.compile(rf"^(?:convert |what is |how much is |was sind |wie viel sind )?{_number}\s*"
                     rf"(?P<a>{_unit})\s+(?:to|in|into|=|as|nach|en|em)\s+(?P<b>{_unit})\s*\??$")
BACKWARD = re.compile(rf"^(?:how many|how much|wie viele?)\s+(?P<b>{_unit})\s+"
                      rf"(?:in|is|are|sind|hat)\s+(?:an? |one |eine?r? )?{_number}\s*(?P<a>{_unit})\s*\??$")


def _which(text):
    return next(u for u, names in NAMES.items() if re.fullmatch(names, text))


def _amount(text):
    if not text:
        return None
    total = 0.0
    for part in text.replace(",", ".").split():
        top, _, bottom = part.partition("/")
        if bottom and float(bottom) == 0:
            return None
        total += float(top) / float(bottom or 1)
    return total


def parse(query):
    """(from unit, to unit, amount or None) if the query is a conversion, else None."""
    text = " ".join(query.lower().split())
    m = FORWARD.match(text) or BACKWARD.match(text)
    if not m:
        return None
    a, b = _which(m["a"]), _which(m["b"])
    # "ounces" beside a volume are fluid ounces.
    if a == "oz" and UNITS[b][0] == "volume":
        a = "floz"
    if b == "oz" and UNITS[a][0] == "volume":
        b = "floz"
    if a == b or UNITS[a][0] != UNITS[b][0]:
        return None
    return a, b, _amount(m["n"])


def convert(x, a, b):
    if a == "c":
        return x * 9 / 5 + 32
    if a == "f":
        return (x - 32) * 5 / 9
    return x * UNITS[a][1] / UNITS[b][1]


def _show(x, unit):
    if unit in "cf":
        return f"{x:.0f}"
    digits = 0 if abs(x) >= 100 else 1 if abs(x) >= 10 else 2
    text = f"{x:.{digits}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def ladder(asked):
    """asked: list of (from, to, amount). Rungs in the unit most often started from."""
    starts = [a for a, _, _ in asked]
    a = max(sorted(set(starts)), key=starts.count)
    b = next(y if x == a else x for x, y, _ in asked)
    marks = {round(n if x == a else convert(n, x, a), 2) for x, _, n in asked if n is not None}
    if marks:
        lo, hi = min(marks), max(marks)
        if hi - lo < hi * .3:
            lo, hi = lo - abs(lo) * .2, hi + abs(hi) * .2
        step = next(s * 10 ** k for k in range(-3, 9) for s in (1, 2, 2.5, 5)
                    if (hi - lo) / (s * 10 ** k) <= 6)
        first = int(lo // step)
        rungs = [round((first + i) * step, 4) for i in range(8) if (first + i - 1) * step < hi]
        if UNITS[a][0] != "temperature":
            rungs = [r for r in rungs if r > 0]
        # A mark close to a round rung replaces it, or the ladder gets two rungs nearly alike.
        rungs = [r for r in rungs if all(abs(r - m) >= step * .35 or r == m for m in marks)]
        rungs = sorted(set(rungs) | set(sorted(marks)[:8]))
    elif a in "cf":
        rungs = [140, 160, 180, 200, 220, 240] if a == "c" else [275, 300, 325, 350, 375, 400, 450]
    else:
        rungs = [.25, .5, .75, 1, 2, 3] if a == "cup" else [1, 2, 3, 5, 10, 20]
    return {"a": UNITS[a][2], "b": UNITS[b][2],
            "rungs": [{"a": _show(r, a), "b": _show(convert(r, a, b), b), "asked": r in marks}
                      for r in rungs]}

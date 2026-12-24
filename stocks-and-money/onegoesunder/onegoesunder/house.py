"""The players of the house: short programs that know no more than any other player at the table."""

import random

from . import rules

# How much each asks compared with the price at which it does not matter who stands, and with how many
# companies left it uses the one it has been told about.
PLAYERS = {"House careful": (1.5, 8), "House plain": (1.2, 6), "House daring": (0.9, 4)}


def danger(figures):
    """How bad the books look to a short program: 0 is calm."""
    owes = figures["owes"] / max(1, figures["owns"])
    return (max(0, owes - 0.5) * 2 + max(0, -figures["profit"]) / 20 + max(0, -figures["flow"]) / 10
            + (figures["interest"] or 0) / 15 + max(0, figures["before"] - 100) / 40
            + max(0, 6 - figures["cash"]) / 6)


def move(name, round_, seat, companies, chance=random.SystemRandom()):
    """Stands behind the company that looks safest, for its share of all the danger that is left."""
    margin, late = PLAYERS.get(name, PLAYERS["House plain"])
    told = round_.told[seat]
    knows = told == round_.under
    others = [place for place in round_.left if place != told]
    weight = {place: 0.3 + danger(companies[place - 1]["figures"]) for place in others}
    company = min(others, key=lambda place: weight[place] * chance.uniform(0.8, 1.25))
    risk = weight[company] / sum(weight.values())
    if not knows and told in round_.left and len(round_.left) <= late:
        company = told
    price = rules.fair_price(round_.piles, seat, risk) * margin * chance.uniform(0.85, 1.15)
    return max(0, min(rules.MOST, round(price))), company

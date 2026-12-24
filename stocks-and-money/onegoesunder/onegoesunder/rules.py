"""The game itself: who may do what, what it costs, and how luck is drawn. No clock, no network."""

import hashlib
import hmac

BOATS = 10       # companies in a round, one of which goes under
SEATS = 4
STAKE = 60       # coins each player lays on the table; nobody can lose more in a round
MOST = 30        # the highest price one may ask from each of the others


def seal(text):
    """What everybody sees before anybody has turned the ring."""
    return hashlib.sha256(text.encode()).hexdigest()


def draw(seed, label, below):
    """A number from 0 to below - 1 that the seed alone decides. 64 bits: the bias is nil."""
    return int(hmac.new(seed.encode(), label.encode(), "sha256").hexdigest()[:16], 16) % below


def house_turn(seed, seat):
    """How far a player of the house turns the ring. The seed fixes it, so the house cannot choose."""
    return draw(seed, f"turn {seat}", BOATS) + 1


def deal(seed, turns, under, years):
    """Which companies are in the ring, where the one lies that goes under, and whose end each seat
    has been told.

    under: the year of each company that fell. years: year -> how many survivors there are of it.
    Returns the place where the ring began, the place now, the number of the fallen company, the
    numbers of the survivors among those of its year, and a place for each seat. Places are 1 to
    BOATS."""
    label = " ".join(map(str, turns))
    start = draw(seed, "start", BOATS)
    place = (start + sum(turns)) % BOATS + 1
    fallen = draw(seed, f"under after {label}", len(under))
    left, others = list(range(years[under[fallen]])), []
    for n in range(BOATS - 1):
        others.append(left.pop(draw(seed, f"boat {n} after {label}", len(left))))
    places, told = list(range(1, BOATS + 1)), []
    for seat in range(SEATS):
        told.append(places.pop(draw(seed, f"told {seat} after {label}", len(places))))
    return start + 1, place, fallen, others, told


class Round:
    """One ring of companies, from the first price to the one that goes under."""

    def __init__(self, seed, under, told):
        self.seed, self.under, self.told = seed, under, told
        self.piles = [STAKE] * SEATS
        self.left = list(range(1, BOATS + 1))
        self.steps = []
        self.over = False

    def stand(self, moves):
        """moves[seat] = (price asked from each other, boat). The cheapest stands behind the boat
        they named. Returns what happened."""
        cheapest = min(price for price, _ in moves)
        ties = [seat for seat in range(SEATS) if moves[seat][0] == cheapest]
        who = ties[draw(self.seed, f"tie {len(self.steps)}", len(ties))]
        boat = moves[who][1]
        paid = [0 if seat == who else -min(cheapest, self.piles[seat]) for seat in range(SEATS)]
        paid[who] = -sum(paid)
        lost = [0] * SEATS
        pile = self.piles[who] + paid[who]
        sunk = boat == self.under
        if sunk:
            # What three cannot share evenly goes on from the seat after the one who lost it.
            for i in range(1, SEATS):
                lost[(who + i) % SEATS] = pile // 3 + (i <= pile % 3)
            lost[who] = -pile
        self.piles = [a + b + c for a, b, c in zip(self.piles, paid, lost)]
        self.left.remove(boat)
        self.over = sunk or len(self.left) == 1
        self.steps.append({"asked": [price for price, _ in moves], "ties": ties, "who": who,
                           "boat": boat, "under": sunk, "paid": paid, "lost": lost,
                           "piles": list(self.piles)})
        return self.steps[-1]

    def winner(self):
        most = max(self.piles)
        best = [seat for seat in range(SEATS) if self.piles[seat] == most]
        return best[draw(self.seed, "winner", len(best))]


def fair_price(piles, seat, risk):
    """The price from each other at which standing and watching are worth the same."""
    others = [piles[s] for s in range(SEATS) if s != seat]
    return (piles[seat] + sum(others) / 9) * risk / 4

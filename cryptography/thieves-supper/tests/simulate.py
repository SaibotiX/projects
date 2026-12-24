"""How evenings among computer guests end. Prints the figures the help page quotes.

python3 tests/simulate.py [evenings] [guests]
"""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from supper.guests import Guest  # noqa: E402
from supper.table import COIN, Table  # noqa: E402


def evening(size, rng):
    table = Table("SIMU", 10)
    guests = [Guest(n, rng) for n in rng.sample(range(7), size)]
    for guest in guests:
        guest.seat = table.sit(guest.character["name"], guest.key, guest.address, True)
    now = 0.0
    table.start(table.seats[0], now)
    while table.phase != "settling":
        for guest in guests:
            guest.act(table, now)
        table.tick(now)
        now += 0.5
    assert sum(amount for _, amount in table.payouts()) == size * 10 * COIN
    return table


def main():
    evenings, size = int((sys.argv + ["40"])[1]), int((sys.argv + ["", "5"])[2]) if len(sys.argv) > 2 else 5
    rng, rounds, thefts, returned, minutes = random.Random(7), {}, 0, 0, 0
    for _ in range(evenings):
        table = evening(size, rng)
        for entry in table.record:
            rounds[entry["what"]] = rounds.get(entry["what"], 0) + 1
        thefts += len(table.loot)
        returned += sum(loot.returned for loot in table.loot)
    total = sum(rounds.values())
    print({what: f"{count / total:.0%}" for what, count in rounds.items()})
    print(f"{thefts} thefts, {returned / thefts:.0%} brought back")


main()

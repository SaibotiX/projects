"""The one rule: you pay exactly what your new piece is worth. Whole numbers only, nothing is lost."""

WHOLE = 10**12  # a thing is this many parts, always all of them handed out
YEAR = 365 * 86400


def divide(amount: int, weights: dict[int, int]) -> dict[int, int]:
    """Splits an amount by weight; what rounding leaves goes to the largest."""
    total = sum(weights.values())
    parts = {who: amount * weight // total for who, weight in weights.items()}
    largest = max(weights, key=lambda who: (weights[who], -who))
    parts[largest] += amount - sum(parts.values())
    return parts


def others(shares: dict[int, int], who: int) -> dict[int, int]:
    return {owner: part for owner, part in shares.items() if owner != who and part > 0}


def due(shares: dict[int, int], who: int, value: int, uses: int, parts: int) -> int:
    """The price of so many uses, when one use passes on one part in `parts` of the thing."""
    foreign = sum(others(shares, who).values())
    passed_on = parts**uses - (parts - 1) ** uses
    return value * foreign * passed_on // (WHOLE * parts**uses)


def buy(shares: dict[int, int], who: int, value: int, paid: int):
    """Moves the piece that `paid` buys. Returns the new shares, the money of each owner, the excess."""
    owners = others(shares, who)
    foreign = sum(owners.values())
    if not foreign or value <= 0:
        return dict(shares), {}, paid
    spent = min(paid, -(-value * foreign // WHOLE))
    piece = min(foreign, WHOLE * spent // value)
    given = divide(piece, owners)
    after = {o: part - given.get(o, 0) for o, part in shares.items()}
    after[who] = after.get(who, 0) + piece
    return after, divide(spent, owners), paid - spent


def repair(shares: dict[int, int], who: int, value: int, cost: int) -> dict[int, int]:
    """The thing is worth `cost` more, and that much more of it belongs to whoever paid the shop."""
    after = {o: part * value // (value + cost) for o, part in shares.items() if o != who}
    after[who] = WHOLE - sum(after.values())
    return after


def worth(value: int, yearly_loss: int, seconds: float) -> int:
    """Value after a time, if the thing loses `yearly_loss` percent of what is left each year."""
    return max(1, round(value * (1 - yearly_loss / 100) ** (max(0, seconds) / YEAR)))

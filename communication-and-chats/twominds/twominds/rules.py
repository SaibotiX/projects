"""Who gets what. Pure arithmetic: no clock, no storage, no Monero.

The purse is always spent on the people who wrote. The person who asked can therefore never save
money by hiding that they were moved, which is what makes the needle worth believing.
"""

STEPS = 100  # paid steps in a purse


def paid_steps(before: int, after: int, already_paid: int) -> int:
    """How many steps of this move the purse still pays for."""
    return min(abs(after - before), STEPS - already_paid)


def shares(purse: int, earned: dict[int, int], otherwise: list[int]) -> dict[int, int]:
    """Split the whole purse by steps earned, or evenly over `otherwise` if nobody moved the needle.

    Amounts are whole piconero and add up to the purse exactly. Empty when there is nobody to pay.
    """
    weights = {who: steps for who, steps in earned.items() if steps > 0}
    weights = weights or {who: 1 for who in otherwise}
    if not weights:
        return {}
    total = sum(weights.values())
    split = {who: purse * weight // total for who, weight in weights.items()}
    split[max(weights, key=weights.get)] += purse - sum(split.values())
    return split

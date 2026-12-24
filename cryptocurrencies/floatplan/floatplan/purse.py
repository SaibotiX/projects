"""A model of Monero's wallet: which coins a payment takes, and when its change can be spent again.

Coin selection follows wallet2.cpp of release 0.18.5.5: pick_preferred_rct_inputs, pop_best_value
and create_transactions_2, for one account and at most 15 destinations.
"""
import random
from dataclasses import dataclass

from .units import COIN, EXTRA, LOW_FEE, fee, weight

SPENDABLE_AGE = 10
GUARD = 1_000_000           # min-outputs-count at which the wallet never adds a needless coin


@dataclass(eq=False)
class Coin:
    amount: int
    height: int
    tx: object              # coins of one transaction share it
    address: int = 0        # index of the subaddress that holds it


@dataclass
class Sent:
    fee: int
    inputs: int
    needless: bool          # the smallest input could have stayed home


def is_needless(inputs: list[int], out: int) -> bool:
    return len(inputs) > 1 and sum(inputs) - min(inputs) >= out


def _relatedness(a: Coin, b: Coin) -> float:
    if a.tx == b.tx:
        return 1.0
    gap = abs(a.height - b.height)
    return 0.9 if gap == 0 else 0.8 if gap == 1 else 0.2 if gap < 10 else 0.0


def _pop(items: list, index: int):
    """Remove as wallet2's pop_index does: the last item takes the free place."""
    items[index], items[-1] = items[-1], items[index]
    return items.pop()


class Purse:
    def __init__(self, coins: list, guard: bool, seed: int, rate: int = LOW_FEE):
        """coins: objects with amount, confirmations, tx and address."""
        self.rate, self.random = rate, random.Random(seed)
        self.min_value, self.min_count = (0, GUARD) if guard else (2 * COIN, 5)
        self.count = 1_000_000                      # blocks in the chain
        self.mempool: list[Coin] = []
        self.coins: list[Coin] = []                 # confirmed and unspent, oldest first
        for c in sorted(coins, key=lambda c: -c.confirmations):
            home = self.coins if c.confirmations else self.mempool
            home.append(Coin(c.amount, self.count - c.confirmations, c.tx, c.address))
        self.change = sum(c.amount for c in self.mempool)

    # What a day needs from a wallet; twin.Twin offers the same.

    def block(self) -> None:
        for coin in self.mempool:
            coin.height = self.count
        self.coins += self.mempool
        self.mempool, self.change = [], 0
        self.count += 1

    def receive(self, amount: int) -> None:
        self.mempool.append(Coin(amount, 0, object()))

    def spendable(self) -> list[int]:
        return [c.amount for c in self._unlocked()]

    def total(self) -> int:
        return sum(c.amount for c in self.coins) + self.change

    def pay(self, amounts: list[int], from_largest: bool = False, to_self: bool = False):
        """Send one transaction. None if the wallet cannot make it now."""
        free = self._unlocked()
        if from_largest:
            free = [max(free, key=lambda c: c.amount)] if free else []
        chosen = self._select(free, sum(amounts), len(amounts) + 1)
        if chosen is None:
            return None
        inputs, paid = chosen
        left = sum(c.amount for c in inputs) - sum(amounts) - paid
        spent = set(map(id, inputs))
        self.coins = [c for c in self.coins if id(c) not in spent]
        tx = object()
        mine = (amounts if to_self else []) + ([left] if left else [])
        self.mempool += [Coin(a, 0, tx) for a in mine]
        self.change += sum(mine)
        return Sent(paid, len(inputs), is_needless([c.amount for c in inputs],
                                                   sum(amounts) + paid))

    # wallet2

    def _unlocked(self) -> list[Coin]:
        return [c for c in self.coins if c.height + SPENDABLE_AGE <= self.count]

    def _preferred(self, free: list[Coin], needed: int) -> list[Coin]:
        for coin in free:
            if coin.amount >= needed:
                return [coin]
        picks, best = [], 1.0
        for i, a in enumerate(free):
            for b in free[i + 1:]:
                if a.amount + b.amount >= needed and a.address == b.address:
                    related = _relatedness(a, b)
                    if related < best:
                        picks, best = [a, b], related
                        if related == 0.0:
                            return picks
        return picks

    def _best(self, unused: list[Coin], chosen: list[Coin], smallest: bool) -> int:
        """Index of the coin least related to those chosen: the smallest such, or any."""
        scores = [max((_relatedness(c, o) for o in chosen), default=0.0) for c in unused]
        low = min(scores)
        candidates = [i for i, s in enumerate(scores) if s == low]
        if smallest:
            return min(candidates, key=lambda i: unused[i].amount)
        return self.random.choice(candidates)

    def _select(self, free: list[Coin], needed: int, outputs: int):
        """The inputs and the fee, or None if wallet2 would refuse."""
        rate = self.rate
        if needed + rate * weight(1, 2) > sum(c.amount for c in free):
            return None
        preferred = self._preferred(free, needed + fee(rate, 2, 2))
        dust = rate * (weight(2, 2) - weight(1, 2))
        by_address: dict[int, list[Coin]] = {}
        for coin in free:
            if coin.amount >= dust:
                by_address.setdefault(coin.address, []).append(coin)
        groups = sorted(by_address.values(), key=lambda g: -sum(c.amount for c in g))
        if preferred:
            at = next((i for i, g in enumerate(groups) if g[0].address == preferred[0].address), 0)
            groups[0], groups[at] = groups[at], groups[0]
        chosen: list[Coin] = []
        have = paid = 0
        while True:
            covered = have >= needed + paid and have >= needed and chosen
            if covered and not preferred:
                paid = fee(rate, len(chosen), outputs, EXTRA)
                covered = have >= needed + paid
            if covered and not preferred:
                if len(chosen) > 1 or not groups[0]:
                    return chosen, paid
                extra = groups[0][self._best(groups[0], chosen, True)]
                many = sum(c.amount >= self.min_value for c in groups[0])
                if extra.amount >= self.min_value and many < self.min_count:
                    return chosen, paid
                if _relatedness(extra, chosen[0]) > 0.0:
                    return chosen, paid
                groups[0].remove(extra)
                coin = extra
            elif preferred:
                coin = preferred.pop()
                if coin in groups[0]:
                    _pop(groups[0], groups[0].index(coin))
            else:
                while len(groups) > 1 and not groups[0]:
                    groups.pop(0)
                if not groups or not groups[0]:
                    return None
                coin = _pop(groups[0], self._best(groups[0], chosen, False))
            chosen.append(coin)
            have += coin.amount

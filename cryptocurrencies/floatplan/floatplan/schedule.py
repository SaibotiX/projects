"""What the agent states: its coins, its payments and its income. And one random day made of them."""
import random
from dataclasses import dataclass, replace

from .units import PlanError, parse_xmr

BLOCK_MINUTES = 2.0
GRACE_MINUTES = 240         # how long a day goes on for payments still waiting at its end
MAX_COINS, MAX_EVENTS, MAX_MINUTES = 300, 1500, 7 * 24 * 60
OLD = 10_000                # confirmations given to coins whose age is not stated


@dataclass(frozen=True)
class StatedCoin:
    amount: int
    confirmations: int
    tx: object
    address: int


@dataclass(frozen=True)
class Stream:
    """A single payment, or a repeated one."""
    amount: int
    most: int               # each amount is drawn evenly between amount and most
    first: float
    every: float            # 0: once
    last: float
    random: bool            # random moments with this average gap, not a fixed beat


@dataclass(frozen=True)
class Day:
    payments: list          # (minute, amount), in order
    income: list
    blocks: list            # minutes at which blocks are found


def _number(item: dict, key: str, default: float) -> float:
    value = item.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not 0 <= value <= MAX_MINUTES:
        raise PlanError(f"{key} must be a number of minutes from 0 to {MAX_MINUTES}")
    return float(value)


def _known(item, keys: set, what: str) -> dict:
    if not isinstance(item, dict) or "xmr" not in item or set(item) - keys:
        raise PlanError(f"{what} needs xmr and may have {', '.join(sorted(keys - {'xmr'}))}; "
                        f"got {item!r}")
    return item


def read_coins(items: list) -> list[StatedCoin]:
    if not items or len(items) > MAX_COINS:
        raise PlanError(f"coins must list 1 to {MAX_COINS} coins")
    coins = []
    for i, item in enumerate(items):
        _known(item, {"xmr", "confirmations", "tx", "address"}, "a coin")
        age, address = item.get("confirmations", OLD + 100 * i), item.get("address", 0)
        if type(age) is not int or age < 0 or type(address) is not int or not 0 <= address < 1000:
            raise PlanError("confirmations and address must be whole numbers, address below 1000")
        coins.append(StatedCoin(parse_xmr(item["xmr"]), age, item.get("tx", i), address))
    for coin in coins:
        if any(c.tx == coin.tx and c.confirmations != coin.confirmations for c in coins):
            raise PlanError(f"coins of tx {coin.tx!r} must state the same confirmations")
    return coins


def read_streams(items: list, what: str) -> list[Stream]:
    streams = []
    for item in items:
        _known(item, {"xmr", "xmr_max", "at", "every", "until", "random"}, what)
        amount = parse_xmr(item["xmr"])
        most = parse_xmr(item.get("xmr_max", item["xmr"]))
        first, every = _number(item, "at", 0), _number(item, "every", 0)
        if "every" in item and (every <= 0 or "until" not in item):
            raise PlanError(f"{what} with every needs every above 0, and until")
        last = _number(item, "until", first)
        if most < amount or last < first:
            raise PlanError(f"{what}: xmr_max is below xmr, or until is before at")
        streams.append(Stream(amount, most, first, every, last, bool(item.get("random"))))
    if sum((s.last - s.first) / s.every + 1 if s.every else 1 for s in streams) > MAX_EVENTS:
        raise PlanError(f"more than {MAX_EVENTS} events; state a shorter stretch of time")
    return streams


def later(streams: list[Stream], minutes: float) -> list[Stream]:
    return [replace(s, first=s.first + minutes, last=s.last + minutes) for s in streams]


def _events(streams: list[Stream], rng: random.Random) -> list:
    events = []
    for s in streams:
        moment = s.first + (rng.expovariate(1 / s.every) if s.random and s.every else 0)
        while moment <= s.last:
            events.append((moment, rng.randint(s.amount, s.most)))
            if not s.every:
                break
            moment += rng.expovariate(1 / s.every) if s.random else s.every
    return sorted(events)


def draw(payments: list[Stream], income: list[Stream], seed: int) -> Day:
    """The same seed always gives the same day, and the same blocks for any payments."""
    paid = _events(payments, random.Random(f"payments {seed}"))
    earned = _events(income, random.Random(f"income {seed}"))
    luck = random.Random(f"blocks {seed}")
    end = max((s.last for s in payments), default=0) + GRACE_MINUTES
    blocks, moment = [], 0.0
    while moment < end:
        moment += luck.expovariate(1 / BLOCK_MINUTES)
        blocks.append(moment)
    return Day(paid, earned, blocks)

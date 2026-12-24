"""Lives one day with a wallet, real or modelled, the way an agent would, and reports on it."""
from dataclasses import dataclass

from .purse import SPENDABLE_AGE
from .units import LOW_FEE, PlanError, fee, show_xmr

MAX_SHARED = 15             # destinations that fit beside the change
LOCK_MINUTES = 21           # typical time from a payment to its spendable change


@dataclass(frozen=True)
class Habits:
    """What the agent changes. The default is an untouched wallet and one transfer per payment."""
    split_into: int = 0
    split_all: bool = False
    guard_coins: bool = False
    batch_minutes: float = 0    # queue payments this long, then send the queue as one transaction
    start_after_minutes: int = 0

    def changes(self) -> int:
        return (bool(self.split_into) + self.guard_coins + bool(self.batch_minutes)
                + bool(self.start_after_minutes))

    def stated(self) -> dict:
        return {k: v for k, v in vars(self).items() if v}


def read_habits(item: dict) -> Habits:
    try:
        habits = Habits(**item)
    except TypeError:
        raise PlanError(f"changes may have {', '.join(Habits.__annotations__)}") from None
    if type(habits.split_into) is not int or habits.split_into not in (0, *range(2, 17)):
        raise PlanError("split_into must be 2 to 16")
    if type(habits.start_after_minutes) is not int or not 0 <= habits.start_after_minutes <= 1440:
        raise PlanError("start_after_minutes must be 0 to 1440")
    if type(habits.batch_minutes) not in (int, float) or not 0 <= habits.batch_minutes <= 1440:
        raise PlanError("batch_minutes must be 0 to 1440")
    if any(type(getattr(habits, k)) is not bool for k in ("split_all", "guard_coins")):
        raise PlanError("split_all and guard_coins must be true or false")
    return habits


@dataclass
class Payment:
    due: float
    amount: int
    sent: float | None = None
    cause: str | None = None    # why it could not go out at once: locked or short


@dataclass
class Lived:
    payments: list[Payment]
    fees: int = 0
    transactions: int = 0
    merged: int = 0             # payments that took a coin they did not need
    coins_at_end: int = 0       # after everything has unlocked again
    split_done: float | None = None


def split_amounts(spendable: list[int], habits: Habits, rate: int = LOW_FEE) -> list[int]:
    """Destinations of the split to oneself; the change is the last part. Empty if too small."""
    source = spendable if habits.split_all else [max(spendable)]
    parts = habits.split_into
    part = (sum(source) - fee(rate, len(source), parts, 44)) // parts
    return [part] * (parts - 1) if part > fee(rate, 2, 2) else []


def live(wallet, day, habits: Habits, split_wait: int = 0,
         step=lambda done, whole: None) -> Lived:
    """wallet: purse.Purse or twin.Twin. split_wait: blocks until the coins to split unlock."""
    lived = Lived([Payment(t, a) for t, a in day.payments])
    must_split, hold = habits.split_into > 1, habits.batch_minutes
    waiting: list[Payment] = []
    events = [(t, 0, a) for t, a in day.income] + [(p.due, 1, p) for p in lived.payments]
    last = max((t for t, _, _ in events), default=0)
    events += [(t, 2, None) for t in day.blocks]
    if hold:
        events += [(p.due + hold, 3, None) for p in lived.payments]
    events.sort(key=lambda e: e[:2])

    def send(amounts, **how) -> bool:
        sent = wallet.pay(amounts, **how)
        if sent:
            lived.fees += sent.fee
            lived.transactions += 1
            lived.merged += sent.needless and not how
        return bool(sent)

    def try_split(now: float) -> None:
        nonlocal must_split, split_wait
        split_wait -= now > 0
        if split_wait > 0:
            return
        free = wallet.spendable()
        amounts = split_amounts(free, habits) if free else []
        if amounts and send(amounts, to_self=True, from_largest=not habits.split_all):
            must_split, lived.split_done = False, now

    def try_payments(now: float) -> None:
        nonlocal waiting
        free = sum(wallet.spendable())
        if hold:
            ripe = lambda: len(waiting) >= MAX_SHARED or waiting and now >= waiting[0].due + hold
            group = waiting[:MAX_SHARED] if ripe() else []
            while group:
                if sum(p.amount for p in group) < free and send([p.amount for p in group]):
                    for p in group:
                        p.sent = now
                    waiting = waiting[len(group):]
                    free = sum(wallet.spendable())
                    group = waiting[:MAX_SHARED] if ripe() else []
                else:
                    group = group[:-1]
        else:
            for p in waiting:
                if p.amount < free and send([p.amount]):
                    p.sent, free = now, sum(wallet.spendable())
            waiting = [p for p in waiting if p.sent is None]
        for p in waiting:
            if p.cause is None and now >= p.due + hold:
                enough = wallet.total() >= p.amount + fee(LOW_FEE, 1, 2)
                p.cause = "locked" if enough else "short"

    if must_split:
        try_split(0.0)
    for number, (now, kind, item) in enumerate(events):
        if now > last and not waiting:
            break
        if kind == 0:
            wallet.receive(item)
        elif kind == 1:
            waiting.append(item)
        elif kind == 2:
            wallet.block()
            if must_split:
                try_split(now)
        if waiting and kind:
            try_payments(now)
        step(number, len(events))
    for _ in range(SPENDABLE_AGE + 1):
        wallet.block()
    lived.coins_at_end = len(wallet.spendable())
    return lived


def on_time(lived: Lived, patience: float) -> float:
    good = sum(p.sent is not None and p.sent - p.due <= patience for p in lived.payments)
    return good / len(lived.payments) if lived.payments else 1.0


def report(days: list[Lived], patience: float) -> dict:
    """One day, or the average of many."""
    n = len(days)
    every = [p for d in days for p in d.payments]
    late = [p for p in every if p.sent is None or p.sent - p.due > patience]
    waits = sorted(p.sent - p.due for p in every if p.sent is not None)
    at = lambda share: round(waits[min(len(waits) - 1, int(share * len(waits)))], 1)
    return {
        "payments": round(len(every) / n, 1),
        "on_time_percent": round(100 * sum(on_time(d, patience) for d in days) / n, 1),
        "late": round(len(late) / n, 1),
        "late_although_the_money_was_there": round(sum(p.cause == "locked" for p in late) / n, 1),
        "late_because_money_was_short": round(sum(p.cause == "short" for p in late) / n, 1),
        "never_sent": round(sum(p.sent is None for p in every) / n, 1),
        "wait_minutes": {"median": at(.5), "p95": at(.95), "longest": round(waits[-1], 1)}
        if waits else None,
        "transactions": round(sum(d.transactions for d in days) / n, 1),
        "needless_merges": round(sum(d.merged for d in days) / n, 1),
        "coins_at_end": round(sum(d.coins_at_end for d in days) / n, 1),
        "fees_xmr": show_xmr(sum(d.fees for d in days) // n),
    }

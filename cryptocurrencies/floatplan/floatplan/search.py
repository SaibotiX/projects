"""Many simulated days, and the search for the smallest change that keeps payments on time."""
from dataclasses import replace

from .day import LOCK_MINUTES, Habits, live, on_time, report, split_amounts
from .purse import SPENDABLE_AGE, Purse
from .schedule import StatedCoin, draw, later
from .units import show_xmr

SPLITS = (0, 2, 3, 4, 5, 6, 8, 10, 12, 14, 16)
SCREEN, FULL = 5, 40        # days per candidate: first look, and the figures reported
EVENT_BUDGET = 20_000       # payments per candidate, so that a dense schedule gets fewer days
SHORTLIST = 10
HEAD_START = 45             # minutes in which a split has settled, nearly always; twice that if
                            # the coin to split is itself still locked


class Case:
    def __init__(self, coins, payments, income, patience: float, goal: float):
        self.coins, self.payments, self.income = coins, payments, income
        self.patience, self.goal = patience, goal
        busy = len(self.day(Habits(), 1).payments) or 1
        self.full = max(10, min(FULL, EVENT_BUDGET // busy))
        self.screen = max(2, SCREEN * self.full // FULL)

    def starts(self) -> tuple:
        """Minutes by which the schedule may be put off."""
        locked = max(self.coins, key=lambda c: c.amount).confirmations < 10
        return (0, HEAD_START, 2 * HEAD_START) if locked else (0, HEAD_START)

    def split_wait(self, habits: Habits, coins=None) -> int:
        """Blocks until the coins that the split takes have unlocked."""
        coins = coins or self.coins
        source = coins if habits.split_all else [max(coins, key=lambda c: c.amount)]
        return max(0, SPENDABLE_AGE - min(c.confirmations for c in source))

    def day(self, habits: Habits, seed: int):
        wait = habits.start_after_minutes
        return draw(later(self.payments, wait), later(self.income, wait), seed)

    def run(self, habits: Habits, seed: int, coins=None):
        purse = Purse(coins or self.coins, habits.guard_coins, seed)
        return live(purse, self.day(habits, seed), habits, self.split_wait(habits, coins))

    def days(self, habits: Habits, count: int, coins=None) -> list:
        return [self.run(habits, seed, coins) for seed in range(1, count + 1)]

    def score(self, days: list) -> float:
        return sum(on_time(d, self.patience) for d in days) / len(days)

    def busiest(self) -> int:
        """Most payments due within one lock time, in the average day."""
        peaks = []
        for seed in range(1, self.full + 1):
            due = [t for t, _ in self.day(Habits(), seed).payments]
            peaks.append(max((sum(t <= u < t + LOCK_MINUTES for u in due) for t in due), default=0))
        return round(sum(peaks) / len(peaks))


def _candidates(case: Case, start: int) -> list[Habits]:
    sources = (False, True) if len(case.coins) > 1 else (False,)
    holds = (0, round(case.patience * 0.8, 2)) if case.patience else (0,)
    return [Habits(n, every, guard, hold, start)
            for n in SPLITS for every in (sources if n else (False,))
            for guard in (False, True) for hold in holds]


def _rank(case: Case, start: int) -> list:
    """(habits, days) of the best candidates: goal met first, then fewest changes, then fee."""
    def order(entry):
        habits, days = entry
        score, fees = case.score(days), sum(d.fees for d in days)
        if score >= case.goal:
            return (0, habits.changes(), fees)
        return (1, -score, habits.changes())
    screened = sorted(((h, case.days(h, case.screen)) for h in _candidates(case, start)), key=order)
    return sorted(((h, case.days(h, case.full)) for h, _ in screened[:SHORTLIST]), key=order)


def _top_up(case: Case):
    """The least extra money, within about 5 percent, with which some arrangement works. A bigger
    change to the wallet is taken only if it saves at least that much."""
    def with_more(extra: int) -> list[StatedCoin]:
        top = max(case.coins, key=lambda c: c.amount)
        return [replace(c, amount=c.amount + extra) if c is top else c for c in case.coins]

    def works(habits: Habits, extra: int) -> bool:
        coins = with_more(extra)
        return all(case.score(case.days(habits, count, coins)) >= case.goal
                   for count in (case.screen, case.full))

    best = None
    high = max(sum(a for _, a in case.day(Habits(), seed).payments)
               for seed in range(1, case.full + 1)) * 2
    candidates = [h for start in case.starts() for h in _candidates(case, start)]
    for habits in sorted(candidates, key=Habits.changes):
        if not works(habits, high * 19 // 20):
            continue
        low, high = 0, high * 19 // 20
        while high - low > high // 20 + 1:
            middle = (low + high) // 2
            low, high = (low, middle) if works(habits, middle) else (middle, high)
        best = habits, high, with_more(high)
    return best


def steps(case: Case, habits: Habits, coins=None) -> list[str]:
    """What the agent does in its own wallet, in order."""
    todo = []
    free = [c.amount for c in coins or case.coins]
    wait = case.split_wait(habits, coins)
    if habits.guard_coins:
        todo.append("Once: close the wallet in monero-wallet-rpc, run monero-wallet-cli "
                    "--wallet-file <file> set min-outputs-count 1000000, open it again. The "
                    "wallet then stops adding coins that a payment does not need.")
    if habits.split_into:
        amounts = split_amounts(free, habits)
        alone = "" if habits.split_all or len(free) == 1 else \
            f"freeze every coin but the largest ({show_xmr(max(free))} XMR), "
        todo.append(f"Once, {f'in {wait} blocks, when it has unlocked' if wait else 'now'}: "
                    f"{alone}call transfer with priority 1 and {len(amounts)} "
                    f"destinations, each your own primary address and {amounts[0]} atomic units"
                    f"{', then thaw' if alone else ''}. With the change this makes "
                    f"{habits.split_into} coins, spendable after 10 blocks.")
    if habits.start_after_minutes:
        todo.append(f"Do this {habits.start_after_minutes} minutes before minute 0 of the "
                    "schedule, or start the schedule that much later.")
    if habits.batch_minutes:
        todo.append("Always: put each payment in a queue. When the oldest has waited "
                    f"{habits.batch_minutes:g} minutes, or 15 are waiting, send them all as "
                    "destinations of one transfer. If it is refused, try again with fewer, and "
                    "after each block.")
    return todo


def _entry(case: Case, habits: Habits, days: list) -> dict:
    return {"changes": habits.stated(), "outcome": report(days, case.patience)}


def plan(case: Case) -> dict:
    now = case.days(Habits(), case.full)
    result = {"goal_percent": round(100 * case.goal, 2), "days_simulated": case.full,
              "as_it_is": report(now, case.patience),
              "most_payments_due_within_one_lock_time": case.busiest()}
    if case.score(now) >= case.goal:
        return result | {"verdict": "fine_as_it_is"}
    for start in case.starts():
        ranked = _rank(case, start)
        habits, days = ranked[0]
        if case.score(days) >= case.goal:
            return result | {
                "verdict": "rearrange", "answer": _entry(case, habits, days)
                | {"steps": steps(case, habits)},
                "also_considered": [_entry(case, h, d) for h, d in ranked[1:4]]}
    found = _top_up(case)
    if found:
        habits, extra, coins = found
        return result | {
            "verdict": "more_money", "answer": _entry(case, habits, case.days(habits, case.full, coins))
            | {"extra_xmr": show_xmr(extra), "steps": [
                f"Have {show_xmr(extra)} XMR more in the largest coin before you begin."]
                + steps(case, habits, coins)},
            "best_without_more_money": _entry(case, *ranked[0])}
    return result | {"verdict": "goal_out_of_reach", "answer": _entry(case, *ranked[0])
                     | {"steps": steps(case, ranked[0][0])},
                     "hint": "More money does not help. Allow more minutes per payment, or "
                             "spread the payments out."}

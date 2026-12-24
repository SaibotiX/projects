"""All tables that are open now, the clock that moves them on, and their dealings with the chain."""

import secrets
import sys
import threading
import time
import traceback

from .book import Book
from .table import Refused, Table

MOST_TABLES = 40
FORGET_AFTER = 6 * 3600


class Hall:
    def __init__(self, chain, book: Book):
        self._chain, self._book = chain, book
        self._tables: dict[str, Table] = {}
        self._opened: dict[str, float] = {}
        self._news = threading.Condition(threading.RLock())
        self._ended = threading.Event()
        self._clock = threading.Thread(target=self._run, daemon=True)
        self._clock.start()

    def set_up(self) -> dict:
        with self._news:
            if len(self._tables) >= MOST_TABLES:
                raise Refused("All tables are taken. Please try again in a while.")
            table_id, host = secrets.token_hex(4), secrets.token_urlsafe(24)
            self._tables[table_id], self._opened[table_id] = Table(table_id, host), time.monotonic()
            return {"id": table_id, "host": host, "promise": self._tables[table_id].promise}

    def _table(self, table_id: str) -> Table:
        table = self._tables.get(table_id)
        if table is None:
            raise Refused("This table is gone. Tables are cleared after some hours and when the exchange restarts.")
        return table

    def sit(self, table_id: str, asked: dict) -> dict:
        with self._news:
            seat = self._table(table_id).sit(*(asked.get(k) for k in ("name", "spend", "view", "token", "computer", "salt")))
            self._news.notify_all()
            return {"seat": seat}

    def begin(self, table_id: str, host: str) -> dict:
        with self._news:
            table = self._table(table_id)
            table.begin(host)
            self._news.notify_all()
        threading.Thread(target=self._deal, args=(table,), daemon=True).start()
        return {}

    def act(self, table_id: str, token: str, what: dict) -> dict:
        with self._news:
            table = self._table(table_id)
            me = table.seat_of(token)
            if me is None:
                raise Refused("This browser has no seat at this table.")
            table.act(me, what, time.monotonic())
            self._news.notify_all()
            return {}

    def watch(self, table_id: str, tokens: list, since: int, mail: int, wait: float) -> dict:
        """The table as each of these seats may see it, as soon as it is newer than `since`."""
        end = time.monotonic() + wait
        with self._news:
            while True:
                table = self._table(table_id)
                if table.version != since or self._ended.is_set():
                    break
                left = end - time.monotonic()
                if left <= 0:
                    return {"version": since}
                self._news.wait(left)
            now = time.monotonic()
            seats = [table.seat_of(t) for t in tokens] or [None]
            views = [table.view(seat, now) for seat in seats]
            for view in views:
                for seat, shown in zip(table.seats, view["seats"]):
                    shown["book"] = self._book.of(seat.spend)
            letters = [m for m in table.mail[mail:] if m["from"] in seats or m["to"] in seats]
            return {"version": table.version, "views": views, "mail": letters, "mailCount": len(table.mail)}

    def page_of(self, spend: str) -> dict:
        return {"book": self._book.of(spend)}

    # --- moving on ------------------------------------------------------------------------------

    def _deal(self, table: Table) -> None:
        self._try(table, lambda: self._chain.deal([s.address for s in table.seats]),
                  lambda coins: table.coins_dealt(coins, time.monotonic()))

    def _pay_out(self, table: Table) -> None:
        self._try(table, lambda: self._chain.pay(table.pot_shares), lambda txid: setattr(table, "payout", txid))

    def _try(self, table: Table, work, done) -> None:
        """Slow work with the chain happens outside the lock, so that other tables go on."""
        try:
            result, problem = work(), None
        except Exception:
            traceback.print_exc(file=sys.stderr)
            result, problem = None, "The Monero node of the exchange did not do its part. Please set up a new table."
        with self._news:
            if problem:
                table.problem = problem
                if table.phase != "closed":
                    table.phase, table.deadline = "broken", None
            else:
                done(result)
            table.version += 1
            self._news.notify_all()

    def _run(self) -> None:
        while not self._ended.wait(0.4):
            with self._news:
                now = time.monotonic()
                for table_id, table in list(self._tables.items()):
                    if now - self._opened[table_id] > FORGET_AFTER:
                        del self._tables[table_id], self._opened[table_id]
                        continue
                    before = table.version
                    table.tick(now)
                    if table.teller_ready:
                        self._evening(table)
                    if table.version != before:
                        self._news.notify_all()

    def _evening(self, table: Table) -> None:
        try:
            table.serve(self._chain.submit, time.monotonic())
        except Exception:
            traceback.print_exc(file=sys.stderr)
            table.phase, table.deadline = "broken", None
            table.problem = "The Monero node of the exchange did not take the cheques. Please set up a new table."
            table.version += 1
            return
        if table.phase == "closed":
            self._book.enter(table)
            threading.Thread(target=self._pay_out, args=(table,), daemon=True).start()

    def stop(self) -> None:
        self._ended.set()
        with self._news:
            self._news.notify_all()
        self._clock.join(30)

"""Rows and totals from what a grant proved, and the comparison with somebody's books."""

import csv
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from .grant import Proven
from .scan import Receipt

_ATOMIC = 10**12


def to_xmr(atomic: int) -> str:
    return format(Decimal(atomic) / _ATOMIC, "f").rstrip("0").rstrip(".") if atomic else "0"


def _utc(time: int) -> str:
    return datetime.fromtimestamp(time, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build(proven: Proven) -> dict:
    receipts, repeated = _without_repeats(proven.receipts)
    made_here, rows = {}, []
    for spender in proven.spenders:
        coins = [proven.coins[image] for image in spender.images if image in proven.coins]
        complete = len(coins) == len(spender.images)
        spent = sum(coin.amount for coin in coins)
        row = {
            "kind": "unexplained_spend", "time": _utc(spender.time), "height": spender.height,
            "txid": spender.txid, "xmr": to_xmr(spent),
            "coins_used": [{"txid": coin.txid, "xmr": to_xmr(coin.amount),
                            "received": _utc(coin.time)} for coin in coins],
        }
        if complete:
            made_here[spender.txid] = row
            change = sum(r.amount for r in receipts if r.txid == spender.txid)
            sent = spent - change - spender.fee
            row |= {"kind": "payment" if sent else "self_transfer", "xmr": to_xmr(sent),
                    "fee": to_xmr(spender.fee), "change": to_xmr(change)}
        rows.append(row)
    for r in receipts:
        if r.txid in made_here:
            continue
        known = proven.addresses.get(r.spend)
        row = {"kind": "mined" if r.mined else "income", "time": _utc(r.time), "height": r.height,
               "txid": r.txid, "xmr": to_xmr(r.amount), "address": known.text if known else None}
        if known is None:
            row["warning"] = "opens under the wallet's view key, but its address was not declared"
        if r.unlock and not r.mined:
            row["warning"] = f"locked until block or time {r.unlock}"
        rows.append(row)
    rows.sort(key=lambda row: row["height"])

    def total(kind: str, column: str = "xmr") -> int:
        return sum(to_atomic(row[column]) for row in rows if row["kind"] == kind)

    income, mined, sent = total("income"), total("mined"), total("payment")
    fees = total("payment", "fee") + total("self_transfer", "fee")
    kinds = [row["kind"] for row in rows]
    summary = {
        "address": proven.main.text, "first_block": proven.first, "last_block": proven.last,
        "transactions_checked": proven.transactions,
        "income_xmr": to_xmr(income), "mined_xmr": to_xmr(mined), "sent_xmr": to_xmr(sent),
        "fees_xmr": to_xmr(fees), "net_xmr": _signed(income + mined - sent - fees),
        "rows": {kind: kinds.count(kind) for kind in sorted(set(kinds))},
        "addresses_named": sorted(a.text for a in proven.addresses.values()),
        "earlier_coins_disclosed": sum(c.height < proven.first for c in proven.coins.values()),
        "warnings": sum("warning" in row for row in rows) + repeated,
    }
    if repeated:
        summary["repeated_outputs"] = f"{repeated} not counted: same one-time key, spendable once"
    if not proven.spends_included:
        summary["spends"] = "none proven: made by a view-only wallet, so change counts as income"
    return {"summary": summary, "rows": rows}


def _signed(atomic: int) -> str:
    return "-" + to_xmr(-atomic) if atomic < 0 else to_xmr(atomic)


def _without_repeats(receipts: list[Receipt]) -> tuple[list[Receipt], int]:
    """Of outputs with the same one-time key only one can ever be spent; wallets keep the largest."""
    best: dict[bytes, Receipt] = {}
    for r in receipts:
        if r.key not in best or r.amount > best[r.key].amount:
            best[r.key] = r
    return [r for r in receipts if best[r.key] is r], len(receipts) - len(best)


def to_atomic(text: str) -> int:
    try:
        value = Decimal(text.strip()) * _ATOMIC
        if value != value.to_integral_value() or value < 0:
            raise InvalidOperation
    except InvalidOperation:
        raise ValueError(f"not an XMR amount: {text[:40]!r}") from None
    return int(value)


def reconcile(rows: list[dict], books_file: str) -> dict:
    """Bookings with a txid are compared by it, per direction; the others by amount and day."""
    with open(books_file, newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source, strict=True)
        if not {"direction", "xmr"} <= set(reader.fieldnames or []):
            raise ValueError("the CSV needs the columns direction and xmr, and txid or date")
        booked = list(reader)
    chain: dict[tuple[str, str], dict] = {}
    for row in rows:
        if row["kind"] in ("income", "mined", "payment"):
            key = ("out" if row["kind"] == "payment" else "in", row["txid"])
            entry = chain.setdefault(key, {"date": row["time"][:10], "atomic": 0, "taken": False})
            entry["atomic"] += to_atomic(row["xmr"])
    agree, wrong_amount, not_on_chain = 0, [], []
    bookings = []
    for line, booking in enumerate(booked, 2):
        direction, txid = booking["direction"], (booking.get("txid") or "").strip().lower()
        if direction not in ("in", "out"):
            raise ValueError(f"line {line}: direction must be in or out")
        if not txid and not booking.get("date"):
            raise ValueError(f"line {line}: give a txid or a date like 2026-10-01")
        bookings.append((line, direction, txid, booking.get("date"),
                         to_atomic(booking["xmr"] or "")))
    by_txid: dict[tuple[str, str], list[tuple[int, int]]] = {}
    for line, direction, txid, _, atomic in bookings:
        if txid:
            by_txid.setdefault((direction, txid), []).append((line, atomic))
    for key, parts in by_txid.items():
        lines, atomic, entry = [line for line, _ in parts], sum(a for _, a in parts), chain.get(key)
        if entry is None:
            not_on_chain += lines
            continue
        entry["taken"] = True
        if entry["atomic"] == atomic:
            agree += len(lines)
        else:
            wrong_amount.append({"lines": lines, "txid": key[1], "booked_xmr": to_xmr(atomic),
                                 "chain_xmr": to_xmr(entry["atomic"])})
    for line, direction, txid, date, atomic in bookings:
        if txid:
            continue
        entry = next((e for (way, _), e in chain.items() if way == direction and not e["taken"]
                      and e["date"] == date and e["atomic"] == atomic), None)
        if entry:
            entry["taken"] = True
            agree += 1
        else:
            not_on_chain.append(line)
    missing = [{"direction": way, "txid": txid, "date": e["date"], "xmr": to_xmr(e["atomic"])}
               for (way, txid), e in chain.items() if not e["taken"]]
    return {
        "books_match": not (wrong_amount or not_on_chain or missing), "bookings_that_agree": agree,
        "wrong_amount": wrong_amount, "booked_but_not_proven_on_lines": sorted(not_on_chain),
        "on_chain_but_not_booked": missing,
    }

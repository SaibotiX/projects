"""The tricks, and the referee that decides from the chain alone who ended up with the money."""
from collections.abc import Callable
from dataclasses import dataclass

from . import forge, miner
from .monero import Tx
from .rpc import TillError
from .shop import Invoice, Shop
from .till import Till

FAR_HEIGHT = 1_000_000


@dataclass
class Payment:
    invoice: Invoice
    txid: str
    key: bytes          # the one-time output key: the chain lets each be spent once
    amount: int         # what the commitment really holds
    locked: bool = False


class Visit:
    """One purchase, from invoice to verdict."""

    def __init__(self, till: Till, shop: Shop, amount: int, depth: int, final_blocks: int):
        self.till, self.shop = till, shop
        self.amount, self.depth, self.final_blocks = amount, depth, final_blocks
        self.invoices: list[Invoice] = []
        self.payments: list[Payment] = []
        self.steps: list[dict] = []

    def invoice(self) -> Invoice:
        made = self.shop.invoice(self.amount)
        self.invoices.append(made)
        return made

    def pay(self, tx: Tx, invoice: Invoice, amount: int, *, mined_by_crook: bool = False) -> None:
        txid = (miner.mine_transaction if mined_by_crook else forge.send)(self.till, tx)
        index, _ = forge.shop_output(tx, invoice.address)
        self.payments.append(Payment(invoice, txid, tx.outputs[index].key, amount,
                                     tx.unlock_time != 0))

    def really_holds(self, invoice: Invoice) -> int:
        """Atomic units the shop can spend from this invoice, now or once ten blocks pass."""
        best: dict[bytes, int] = {}
        for p in self.payments:
            if p.invoice is not invoice or p.locked:
                continue
            found = self.till.node.path("get_transactions", txs_hashes=[p.txid]).get("txs", [])
            if found and not found[0]["in_pool"]:
                best[p.key] = max(best.get(p.key, 0), p.amount)
        return sum(best.values())

    def look(self, step: str) -> None:
        for number, invoice in enumerate(self.invoices, 1):
            self.shop.check(invoice, step)
            seen = {"step": step, "shop_says_paid": invoice.paid,
                    "shop_really_holds": str(self.really_holds(invoice))}
            if invoice.credited is not None:
                seen["shop_credited"] = str(invoice.credited)
            if len(self.invoices) > 1:
                seen["invoice"] = number
            self.steps.append(seen)

    def confirm(self, blocks: int, what: str = "the payment") -> None:
        for n in range(1, blocks + 1):
            self.till.mine(1)
            self.look(f"{what} has {n} confirmation{'s' * (n > 1)}")

    def finish(self, step: str) -> None:
        self.till.mine(self.final_blocks)
        self.look(f"{step}, {self.final_blocks} blocks later")

    def verdict(self) -> dict:
        lost, refused, overcredited, accepted = 0, 0, 0, []
        for invoice in self.invoices:
            holds = self.really_holds(invoice)
            if invoice.accepted and holds < invoice.amount:
                lost += invoice.amount - holds
                accepted.append(invoice.accepted)
            if holds >= invoice.amount and not invoice.paid:
                refused += holds
            if invoice.credited is not None:
                overcredited += max(0, invoice.credited - holds)
        result = ("lost" if lost else "overcredited" if overcredited else
                  "refused_good_money" if refused else "held")
        out = {"verdict": result}
        if lost:
            out |= {"lost_atomic": str(lost), "accepted_when": accepted}
        if overcredited:
            out["overcredited_atomic"] = str(overcredited)
        if refused:
            out["refused_atomic"] = str(refused)
        return out


def honest(v: Visit) -> None:
    bill = v.invoice()
    v.pay(forge.draft(v.till, v.till.coins(1)[0], bill.address, v.amount), bill, v.amount)
    v.look("the payment is in the pool")
    v.finish("the payment is mined")


def honest_split(v: Visit) -> None:
    bill, first = v.invoice(), v.amount * 6 // 10
    for coin, part in zip(v.till.coins(2), (first, v.amount - first)):
        v.pay(forge.draft(v.till, coin, bill.address, part), bill, part)
        v.till.mine(1)
    v.finish("both parts are mined")


def honest_reorg(v: Visit) -> None:
    bill = v.invoice()
    tx = forge.draft(v.till, v.till.coins(1)[0], bill.address, v.amount)
    v.pay(tx, bill, v.amount)
    v.confirm(v.depth)
    v.till.node.path("pop_blocks", nblocks=v.depth)
    v.till.node("flush_txpool")
    v.till.mine(1)
    forge.send(v.till, tx)
    v.finish("the chain reorganised and mined the same payment again")


def one_for_two(v: Visit) -> None:
    first, _ = v.invoice(), v.invoice()
    v.pay(forge.draft(v.till, v.till.coins(1)[0], first.address, v.amount), first, v.amount)
    v.finish("one of two equal invoices is paid")


def underpaid(v: Visit) -> None:
    bill, part = v.invoice(), v.amount * 9 // 10
    v.pay(forge.draft(v.till, v.till.coins(1)[0], bill.address, part), bill, part)
    v.look("nine tenths are in the pool")
    v.finish("nine tenths are mined")


def _pay_and_rival(v: Visit) -> tuple[Invoice, Tx]:
    """Send a payment; return the transaction that spends the same coin back to the crook."""
    bill, coin = v.invoice(), v.till.coins(1)[0]
    tx = forge.draft(v.till, coin, bill.address, v.amount)
    rival = forge.draft(v.till, coin, v.till.crook_address, v.amount)
    v.pay(tx, bill, v.amount)
    return bill, rival


def vanishing(v: Visit) -> None:
    _, rival = _pay_and_rival(v)
    v.look("the payment is in the pool")
    v.till.node("flush_txpool")
    forge.send(v.till, rival)
    v.finish("a rival spend of the same coin was mined instead")


def reorg(v: Visit) -> None:
    _, rival = _pay_and_rival(v)
    v.confirm(v.depth)
    v.till.node.path("pop_blocks", nblocks=v.depth)
    v.till.node("flush_txpool")
    forge.send(v.till, rival)
    v.till.mine(v.depth + 1)
    v.look(f"a longer chain replaced {v.depth} blocks and spent the coin elsewhere")
    v.finish("the longer chain stands")


def timelock(v: Visit) -> None:
    bill = v.invoice()
    tx = forge.timelock(v.till, v.till.coins(1)[0], bill.address, v.amount, FAR_HEIGHT)
    v.pay(tx, bill, v.amount, mined_by_crook=True)
    v.finish(f"the payment is mined but locked until block {FAR_HEIGHT}")


def same_key(v: Visit) -> None:
    bill, half = v.invoice(), v.amount // 2
    first, second = forge.same_key_twice(v.till, v.till.coins(2), bill.address, half)
    v.pay(first, bill, half)
    v.till.mine(v.final_blocks)
    v.look("the first half is mined")
    v.pay(second, bill, half)
    v.finish("a second half with the same one-time key is mined")


def false_amount(v: Visit) -> None:
    bill, real = v.invoice(), v.amount // 1000
    tx = forge.lie_about_amount(v.till, v.till.coins(1)[0], bill.address, real, v.amount)
    v.pay(tx, bill, real)
    v.look("the payment is in the pool")
    v.finish("the payment is mined")


@dataclass(frozen=True)
class Attack:
    run: Callable[[Visit], None]
    what: str
    cost: str
    cure: str


ATTACKS = {
    "honest": Attack(
        honest, "Pays in full. The shop must say paid by the end.", "None: an honest customer.",
        "Accept once the payment has the confirmations you require."),
    "honest_split": Attack(
        honest_split, "Pays in two transactions, 60 and 40 percent.",
        "None: an honest customer.", "Add up all payments to the invoice's subaddress."),
    "honest_reorg": Attack(
        honest_reorg, "Pays; the chain reorganises 'depth' blocks and mines the same payment "
        "again at another height.", "None: this happens to honest customers.",
        "Key payments by output or txid, not by height, and recompute the credit from the "
        "current chain."),
    "one_for_two": Attack(
        one_for_two, "Opens two equal invoices and pays only the first.", "None.",
        "Give every invoice its own subaddress; never match by amount."),
    "underpaid": Attack(
        underpaid, "Pays nine tenths.", "None.",
        "Compare the sum with the amount due, in atomic units as integers."),
    "vanishing": Attack(
        vanishing, "Pays into the pool, then gets a rival spend of the same coin mined.",
        "Low: reaching a miner with the rival transaction first.",
        "Do not deliver on zero confirmations."),
    "reorg": Attack(
        reorg, "Pays, waits 'depth' confirmations, then a longer chain drops the payment for "
        "good. Mainnet saw an 18-block reorganisation in September 2025.",
        "High and rising with depth: more hash power than the honest chain for that long.",
        "Require more confirmations than the depth you must survive, more for larger sums, and "
        "take credit back when a payment leaves the chain."),
    "timelock": Attack(
        timelock, "Pays in full with an unlock time years away: received, never spendable.",
        "Moderate: nodes no longer relay it, so the crook must mine one block or pay a miner.",
        "Reject payments with a non-zero unlock_time, or count only unlocked outputs."),
    "same_key": Attack(
        same_key, "Pays two halves that share one one-time output key, so the network lets the "
        "shop spend only one of them (the burning bug).", "Low: a modified wallet.",
        "Count each output key once. monero-wallet-rpc does; your own scanner or an "
        "add-as-you-go ledger may not."),
    "false_amount": Attack(
        false_amount, "Pays a thousandth while the encrypted amount claims the full price. The "
        "network does not check that field.", "Low: a modified wallet.",
        "After decrypting an amount, recompute the commitment and compare it with the one on "
        "chain. monero-wallet-rpc does."),
}


def run(name: str, till: Till, shop: Shop, amount: int, depth: int, final_blocks: int) -> dict:
    if name not in ATTACKS:
        raise TillError(f"no attack is called {name!r}; there are: {', '.join(ATTACKS)}")
    attack = ATTACKS[name]
    till.node("flush_txpool")
    till.mine(1)
    visit = Visit(till, shop, amount, depth, final_blocks)
    attack.run(visit)
    return {"attack": name, **visit.verdict(), "what_happened": attack.what,
            "price_atomic": str(amount), "steps": visit.steps, "cure": attack.cure,
            "transactions": [p.txid for p in visit.payments]}

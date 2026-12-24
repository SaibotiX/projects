"""The verdict: was this wallet paid by this transaction, by evidence no node can fake cheaply."""
import os
from dataclasses import dataclass

from . import chain
from .crypto import decode_address
from .lightchain import ChainError, Config, LightChain
from .node import NodeError
from .payment import Wallet, scan

ATOMIC = 10**12
_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@dataclass
class Settings:
    nodes: list[str]
    home: str
    address: str | None
    view_key: str | None
    accounts: int
    per_account: int
    fixed_difficulty: int | None
    anchor_depth: int
    min_confirmations: int

    @classmethod
    def from_env(cls, env=os.environ) -> "Settings":
        accounts, per_account = (int(x) for x in env.get("WORKRECEIPT_SUBADDRESSES",
                                                          "1:200").split(":"))
        fixed = env.get("WORKRECEIPT_FIXED_DIFFICULTY")
        return cls([u.strip() for u in env.get("WORKRECEIPT_NODES",
                                                "http://127.0.0.1:18081").split(",") if u.strip()],
                   env.get("WORKRECEIPT_HOME") or os.path.join(_HERE, "data"),
                   env.get("WORKRECEIPT_ADDRESS"), env.get("WORKRECEIPT_VIEW_KEY"),
                   accounts, per_account, int(fixed) if fixed else None,
                   int(env.get("WORKRECEIPT_ANCHOR_DEPTH", "30")),
                   int(env.get("WORKRECEIPT_MIN_CONFIRMATIONS", "10")))


def xmr(atomic: int) -> str:
    return f"{atomic / ATOMIC:.12f}".rstrip("0").rstrip(".")


class Service:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.chain = LightChain(Config(settings.nodes, settings.home, settings.fixed_difficulty,
                                       settings.anchor_depth))
        self._wallet = None
        if settings.fixed_difficulty and self.chain.network() != "regtest":
            raise ChainError("WORKRECEIPT_FIXED_DIFFICULTY is only for private regtest chains")

    def wallet(self) -> Wallet:
        if self._wallet is None:
            if not self.settings.address or not self.settings.view_key:
                raise ChainError("set WORKRECEIPT_ADDRESS and WORKRECEIPT_VIEW_KEY to check "
                                 "payments")
            address = decode_address(self.settings.address)
            if address.kind != "standard":
                raise ChainError("WORKRECEIPT_ADDRESS must be the primary address of the wallet")
            self._wallet = Wallet(bytes.fromhex(self.settings.view_key), address.spend,
                                  address.view, self.settings.accounts, self.settings.per_account)
        return self._wallet

    # --- tools ---------------------------------------------------------------------------------

    def anchor(self, height: int | None = None, hash: str | None = None) -> dict:
        if hash and height is None:
            raise ChainError("a pinned hash needs its height")
        return {"anchor": self.chain.establish_anchor(height, hash),
                "note": "Verified headers were reset; the next call verifies from here."}

    def chain_status(self) -> dict:
        self.chain.sync()
        best = self._best()
        return {"anchor": self.chain.anchor_summary(), "best": self._tip(best),
                "nodes": self.chain.node_report(best)}

    def verify_payment(self, txid: str, expected_atomic: str | None = None,
                       min_confirmations: int | None = None) -> dict:
        wallet = self.wallet()
        txid = txid.strip().lower()
        if len(txid) != 64 or any(c not in "0123456789abcdef" for c in txid):
            raise ChainError("txid must be 64 hexadecimal characters")
        need = self.settings.min_confirmations if min_confirmations is None else min_confirmations
        expected = int(expected_atomic) if expected_atomic is not None else None
        blob, claimed_height, in_pool, problems = self._fetch(txid)
        if self.chain.anchor is None:
            self.chain.establish_anchor(below=claimed_height if isinstance(claimed_height, int)
                                        and not in_pool else None)
        self.chain.sync()
        best = self._best()
        report = {"txid": txid, "anchor": self.chain.anchor_summary(), "best": self._tip(best),
                  "nodes": self.chain.node_report(best)}
        if blob is None:
            report.update(verdict="not_found", explain="No configured node delivered a "
                          "transaction that hashes to this txid.", node_problems=problems)
            return report
        try:
            scanned = scan(wallet, blob)
        except ValueError as error:
            report.update(verdict="unsupported", explain=str(error))
            return report
        good = [r for r in scanned.received if r.commitment_ok]
        total = sum(r.amount for r in good)
        report["received"] = {
            "total_atomic": str(total), "total_xmr": xmr(total),
            "outputs": [{"index": r.output_index, "subaddress": list(r.subaddress),
                         "amount_atomic": str(r.amount), "commitment_ok": r.commitment_ok}
                        for r in scanned.received],
            "payment_id": scanned.payment_id, "unlock_time": scanned.unlock_time}
        if expected is not None:
            report["received"]["expected_atomic"] = str(expected)
        main = self.chain.main_chain(best)
        block = self._find(txid, main, claimed_height)
        if block is None:
            other = [r for r in self.chain.recs.values() if bytes.fromhex(txid) in r.txs]
            if other:
                report.update(verdict="orphaned", explain=(
                    f"The transaction is only in block {other[0].height} of a branch with less "
                    "verified work than the best chain. Do not deliver."))
            elif in_pool:
                report.update(verdict="unconfirmed", explain="A node holds it in its pool. A "
                              "pool entry is a claim, not evidence: it costs nothing to fake and "
                              "can be replaced by a double spend.")
            else:
                report.update(verdict="unconfirmed", explain="Not in any verified block since "
                              "the anchor. If it is older than the anchor, set an earlier anchor.")
            return report
        confirmations = best.height - block.height + 1
        on_top = [main[h] for h in range(block.height, best.height + 1)]
        work = sum(r.difficulty for r in on_top)
        cost = sum(r.reward for r in on_top)
        report["evidence"] = {
            "block_height": block.height, "block_hash": block.hash.hex(),
            "confirmations": confirmations,
            "verified_work_hashes": str(work),
            "forging_cost_xmr": xmr(cost),
            "forging_cost_basis": ("Miners were paid this much for the same work in these "
                                   "blocks. Rewriting them costs about as much in hashing."),
            "honest_network_time_seconds": work * chain.DIFFICULTY_TARGET // best.difficulty}
        locked = scanned.unlock_time and not self._unlocked(scanned.unlock_time, best)
        if not scanned.received:
            verdict, explain = "not_for_you", "Mined and verified, but no output pays this wallet."
        elif not good:
            verdict, explain = "not_for_you", ("Outputs pay this wallet but their encrypted "
                                              "amounts do not match their commitments: worth 0.")
        elif locked:
            verdict, explain = "locked", (f"Paid, but locked until {scanned.unlock_time}. A "
                                          "locked output cannot be spent; treat as unpaid.")
        elif confirmations < need:
            verdict, explain = "unconfirmed", f"{confirmations} of {need} confirmations."
        elif expected is not None and total < expected:
            verdict, explain = "underpaid", f"Received {xmr(total)} of {xmr(expected)} XMR."
        else:
            verdict, explain = "paid", (f"{xmr(total)} XMR, buried under {confirmations} blocks "
                                        "whose proof of work was verified here.")
        report.update(verdict=verdict, explain=explain)
        return report

    # --- helpers -------------------------------------------------------------------------------

    def _best(self):
        try:
            return self.chain.best_tip()
        except ChainError as error:
            raise ChainError(f"{error}: {self.chain.node_report(None)}") from None

    @staticmethod
    def _tip(r) -> dict:
        return {"height": r.height, "hash": r.hash.hex(), "difficulty": str(r.difficulty)}

    @staticmethod
    def _unlocked(unlock_time: int, best) -> bool:
        if unlock_time < 500_000_000:
            return unlock_time <= best.height + 1
        return unlock_time <= best.timestamp

    def _fetch(self, txid: str):
        problems = []
        for node in self.chain.nodes:
            try:
                tx = node.transaction(txid)
            except NodeError as error:
                problems.append(str(error))
                continue
            try:
                if tx.get("as_hex"):
                    blob = bytes.fromhex(tx["as_hex"])
                    computed = chain.transaction_id(blob)
                else:
                    blob = bytes.fromhex(tx["pruned_as_hex"])
                    computed = chain.transaction_id(blob, bytes.fromhex(tx["prunable_hash"]))
            except (ValueError, KeyError) as error:
                problems.append(f"{node.url}: unusable transaction ({error})")
                continue
            if computed.hex() != txid:
                problems.append(f"{node.url}: delivered a transaction that does not hash to it")
                continue
            return blob, tx.get("block_height"), tx.get("in_pool", False), problems
        return None, None, False, problems

    @staticmethod
    def _find(txid: str, main: dict, claimed_height):
        t = bytes.fromhex(txid)
        if isinstance(claimed_height, int) and claimed_height in main \
                and t in main[claimed_height].txs:
            return main[claimed_height]
        for r in main.values():
            if t in r.txs:
                return r
        return None

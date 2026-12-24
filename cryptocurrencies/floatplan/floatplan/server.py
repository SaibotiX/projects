"""The only interface: Model Context Protocol over standard input and output."""
import json
import os
import signal
import sys
import threading

from .day import live, read_habits, report
from .rpc import Rpc
from .schedule import MAX_COINS, read_coins, read_streams
from .search import Case, plan
from .twin import Twin
from .units import PlanError, show_xmr

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
WAIT_SECONDS = 45           # below the time limit of common MCP clients
LISTED = 30                 # late payments named one by one

INSTRUCTIONS = """\
Use this before you pay with Monero more than once in twenty minutes, before you are given a wallet
budget, and whenever a wallet says "not enough unlocked money" although it holds enough. Every
payment locks its change for 10 blocks, and Monero's wallet quietly merges small coins, so a full
wallet can be unable to pay.
1. coins, if FLOATPLAN_WALLET is set; otherwise write the coins yourself. One deposit is one coin.
2. plan, with your payments. It answers whether they would go out on time, and if not, the smallest
   change that helps, with steps for your own wallet.
3. rehearse, with the changes from the answer, to see it happen with the real Monero software before
   you touch your wallet. Then rehearsal until it is done.
Minute 0 is now. floatplan never moves money; you take the steps."""

_XMR = {"type": ["string", "number"], "description": "Amount in XMR, such as \"0.05\"."}
_STREAM = {"type": "object", "additionalProperties": False, "required": ["xmr"], "properties": {
    "xmr": _XMR,
    "xmr_max": {"type": ["string", "number"],
                "description": "If given, each amount is random between xmr and this."},
    "at": {"type": "number", "default": 0, "description": "Minute of the first one."},
    "every": {"type": "number", "description": "Minutes between repeats. Leave out for one only."},
    "until": {"type": "number", "description": "Minute after which it stops. Needed with every."},
    "random": {"type": "boolean", "default": False,
               "description": "Repeats come at random moments, every so many minutes on average."}}}
_CASE = {
    "coins": {"type": "array", "minItems": 1, "maxItems": MAX_COINS, "items": {
        "type": "object", "additionalProperties": False, "required": ["xmr"], "properties": {
            "xmr": _XMR,
            "confirmations": {"type": "integer", "minimum": 0,
                              "description": "Below 10 the coin is locked. Default: old."},
            "tx": {"type": ["string", "integer"],
                   "description": "Any label shared by coins of one transaction."},
            "address": {"type": "integer", "default": 0, "description": "Subaddress index."}}}},
    "payments": {"type": "array", "minItems": 1, "items": _STREAM},
    "income": {"type": "array", "items": _STREAM, "default": []},
    "within_minutes": {"type": "number", "minimum": 0, "maximum": 1440, "default": 2,
                       "description": "A payment sent this long after it is due is on time."}}
_CHANGES = {"type": "object", "additionalProperties": False, "default": {},
            "description": "Take it from an answer of plan. Empty: the wallet as it is.",
            "properties": {
    "split_into": {"type": "integer", "minimum": 2, "maximum": 16},
    "split_all": {"type": "boolean", "description": "Split all coins together, not the largest."},
    "guard_coins": {"type": "boolean", "description": "Wallet setting min-outputs-count 1000000."},
    "batch_minutes": {"type": "number", "minimum": 0, "maximum": 1440,
                      "description": "Queue payments this long and send them as one transaction."},
    "start_after_minutes": {"type": "integer", "minimum": 0, "maximum": 1440}}}
_NOTHING = {"type": "object", "properties": {}, "additionalProperties": False}

TOOLS = [
    {"name": "coins", "inputSchema": _NOTHING, "annotations": {"readOnlyHint": True},
     "description": "Read the coins of your own wallet, in the form plan and rehearse take. Reads "
                    "account 0 of FLOATPLAN_WALLET and changes nothing."},
    {"name": "plan", "annotations": {"readOnlyHint": True},
     "description": "Would these payments go out on time from these coins? Simulates up to 40 days with "
                    "random block times. If not, finds the smallest change that helps: verdict is "
                    "fine_as_it_is, rearrange, more_money or goal_out_of_reach. Seconds to a "
                    "minute.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "required": ["coins", "payments"], "properties": _CASE | {
         "goal_percent": {"type": "number", "minimum": 1, "maximum": 100, "default": 99,
                          "description": "Share of payments that must be on time."}}}},
    {"name": "rehearse", "annotations": {"readOnlyHint": True},
     "description": "Live one of those days with the real Monero wallet on a private chain with "
                    "worthless coins, block by block but without the waiting. Returns the outcome, "
                    "or running after 45 seconds; then call rehearsal.",
     "inputSchema": {"type": "object", "additionalProperties": False,
                     "required": ["coins", "payments"], "properties": _CASE | {
         "changes": _CHANGES,
         "seed": {"type": "integer", "default": 1, "description": "Another seed, another day."}}}},
    {"name": "rehearsal", "inputSchema": _NOTHING, "annotations": {"readOnlyHint": True},
     "description": "Wait up to 45 seconds for the rehearsal under way and return its outcome."},
]


def read_wallet() -> dict:
    url = os.environ.get("FLOATPLAN_WALLET")
    if not url:
        raise PlanError("FLOATPLAN_WALLET is not set; write the coins yourself")
    wallet = Rpc(url, os.environ.get("FLOATPLAN_WALLET_LOGIN", ""))
    height = wallet("get_height")["height"]
    found = wallet("incoming_transfers", transfer_type="available", account_index=0)
    coins, left_out = [], []
    for c in found.get("transfers", []):
        age = max(0, height - c["block_height"])
        if c.get("frozen") or (age >= 10 and not c["unlocked"]):
            left_out.append({"xmr": show_xmr(c["amount"]),
                             "why": "frozen" if c.get("frozen") else "has a longer lock"})
        else:
            coins.append({"xmr": show_xmr(c["amount"]), "confirmations": age,
                          "tx": c["tx_hash"][:16], "address": c["subaddr_index"]["minor"]})
    pending = wallet("get_balance", account_index=0)["balance"] \
        - sum(c["amount"] for c in found.get("transfers", []))
    if pending > 0:
        coins.append({"xmr": show_xmr(pending), "confirmations": 0, "tx": "unconfirmed change"})
    return {"coins": coins, "left_out": left_out}


class Rehearsal(threading.Thread):
    def __init__(self, case: Case, habits, seed: int):
        super().__init__(daemon=True)
        self.case, self.habits, self.seed = case, habits, seed
        self.twin: Twin | None = None
        self.stop = threading.Event()
        self.progress, self.outcome, self.error = "starting a private chain", None, None

    def run(self) -> None:
        try:
            day = self.case.day(self.habits, self.seed)
            self.twin = Twin(self.case.coins, [a for _, a in day.income], self.habits.guard_coins,
                             self._check)
            self.outcome = self._compare(live(
                self.twin, day, self.habits, self.case.split_wait(self.habits), self._step))
        except (PlanError, OSError, KeyError, ValueError) as error:
            self.error = str(error) or repr(error)
        finally:
            if self.twin:
                self.twin.close()

    def _check(self) -> None:
        if self.stop.is_set():
            raise PlanError("stopped")

    def _step(self, done: int, whole: int) -> None:
        self._check()
        self.progress = f"{done} of at most {whole} events lived"

    def _compare(self, real) -> dict:
        patience = self.case.patience
        model = self.case.run(self.habits, self.seed)
        late = [p for p in real.payments if p.sent is None or p.sent - p.due > patience]
        same = sum(a.sent == b.sent for a, b in zip(real.payments, model.payments))
        return {"changes": self.habits.stated(), "seed": self.seed,
                "real_wallet": report([real], patience),
                "model": report([model], patience),
                "payments_sent_at_the_same_moment_in_both": f"{same} of {len(real.payments)}",
                "late_payments": [{
                    "due_minute": round(p.due, 1), "xmr": show_xmr(p.amount), "why": p.cause,
                    "waited_minutes": None if p.sent is None else round(p.sent - p.due, 1)}
                    for p in late[:LISTED]],
                "late_payments_not_listed": max(0, len(late) - LISTED)}


class Server:
    def __init__(self):
        self.under_way: Rehearsal | None = None

    @staticmethod
    def _case(coins, payments, income, within_minutes, goal_percent=99) -> Case:
        if not payments:
            raise PlanError("payments is empty")
        for name, value, low, high in (("within_minutes", within_minutes, 0, 1440),
                                       ("goal_percent", goal_percent, 1, 100)):
            if type(value) not in (int, float) or not low <= value <= high:
                raise PlanError(f"{name} must be {low} to {high}")
        return Case(read_coins(coins), read_streams(payments, "a payment"),
                    read_streams(income, "an income"), within_minutes, goal_percent / 100)

    def coins(self) -> dict:
        return read_wallet()

    def plan(self, coins, payments, income=(), within_minutes=2, goal_percent=99) -> dict:
        return plan(self._case(coins, payments, income, within_minutes, goal_percent))

    def rehearse(self, coins, payments, income=(), within_minutes=2, changes=None, seed=1) -> dict:
        if self.under_way and self.under_way.is_alive():
            raise PlanError("a rehearsal is under way; call rehearsal")
        case = self._case(coins, payments, income, within_minutes)
        self.under_way = Rehearsal(case, read_habits(changes or {}), int(seed))
        self.under_way.start()
        return self.rehearsal()

    def rehearsal(self) -> dict:
        if not self.under_way:
            raise PlanError("no rehearsal was started")
        self.under_way.join(WAIT_SECONDS)
        if self.under_way.is_alive():
            return {"state": "running", "progress": self.under_way.progress}
        if self.under_way.error:
            raise PlanError(f"the rehearsal failed: {self.under_way.error}")
        return {"state": "done"} | (self.under_way.outcome or {})

    def close(self) -> None:
        if self.under_way and self.under_way.is_alive():
            self.under_way.stop.set()
            self.under_way.join(60)

    def call(self, params: dict) -> dict:
        name = params.get("name")
        if name not in {t["name"] for t in TOOLS}:
            raise LookupError(f"unknown tool {name!r}")
        try:
            result, failed = getattr(self, name)(**params.get("arguments") or {}), False
        except (PlanError, OSError) as error:
            result, failed = {"error": str(error)}, True
        except (TypeError, ValueError) as error:
            result, failed = {"error": f"wrong arguments: {error}"}, True
        return {"content": [{"type": "text", "text": json.dumps(result, indent=1)}],
                "structuredContent": result, "isError": failed}

    def answer(self, request: dict) -> dict:
        method, params = request.get("method"), request.get("params") or {}
        if method == "initialize":
            wanted = params.get("protocolVersion")
            return {"protocolVersion": wanted if wanted in PROTOCOLS else PROTOCOLS[0],
                    "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS,
                    "serverInfo": {"name": "floatplan", "version": "1.0.0"}}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "tools/call":
            return self.call(params)
        raise LookupError(f"unknown method {method!r}")

    def serve(self) -> None:
        for line in sys.stdin:
            reply = {"jsonrpc": "2.0", "id": None}
            try:
                request = json.loads(line)
                if "id" not in request:
                    continue
                reply["id"] = request["id"]
                reply["result"] = self.answer(request)
            except LookupError as error:
                reply["error"] = {"code": -32601, "message": str(error)}
            except (ValueError, TypeError, AttributeError) as error:
                reply["error"] = {"code": -32700, "message": f"not a JSON-RPC request: {error}"}
            print(json.dumps(reply), flush=True)


def main() -> None:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    server = Server()
    try:
        server.serve()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()

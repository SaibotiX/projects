"""The only interface: Model Context Protocol over standard input and output."""
import json
import signal
import sys

from .lightchain import ChainError
from .node import NodeError
from .randomx import RandomXUnavailable
from .service import Service, Settings

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")

INSTRUCTIONS = """\
Call verify_payment before you deliver anything paid for in Monero. Your wallet believes whatever
its node says, and a node can show it a payment that never happened. This checks the payment
itself: the transaction must hash to its txid, pay this wallet according to the private view key
and the amount commitments, and sit in a block whose RandomX proof of work, and that of every
block above it, was verified here against a difficulty computed here.
Deliver only on verdict "paid". Read evidence.forging_cost_xmr: it is roughly what an attacker
would spend to fake this evidence. Deliver goods worth more than that only after more blocks.
List several independent nodes in WORKRECEIPT_NODES: one honest node is enough to stop a liar
from hiding the real chain. chain_status shows what each node delivered."""

_NONE = {"type": "object", "properties": {}, "additionalProperties": False}

TOOLS = [
    {"name": "verify_payment",
     "description": "Decide whether a transaction paid this wallet, without trusting any node. "
                    "Verdicts: paid, underpaid, unconfirmed, locked, orphaned, not_for_you, "
                    "not_found, unsupported. The first call after start-up may take minutes "
                    "while it verifies every block since the anchor.",
     "inputSchema": {"type": "object", "additionalProperties": False, "required": ["txid"],
                     "properties": {
         "txid": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"},
         "expected_atomic": {"type": "string", "pattern": "^[0-9]+$",
                             "description": "Price in atomic units (1 XMR = 10^12)."},
         "min_confirmations": {"type": "integer", "minimum": 1, "maximum": 10000,
                               "description": "Default: WORKRECEIPT_MIN_CONFIRMATIONS (10)."}}}},
    {"name": "chain_status", "inputSchema": _NONE,
     "description": "Verify every new block from every node and report the anchor, the best "
                    "verified chain, and which node delivered what or was rejected and why."},
    {"name": "anchor",
     "description": "Choose the one block that is trusted, and forget all verified headers. "
                    "Without arguments: a block 30 below the lowest node top, which all "
                    "configured nodes must agree on. With height and hash: a block your human "
                    "got from a source they trust. Payments older than the anchor cannot be "
                    "checked.",
     "inputSchema": {"type": "object", "additionalProperties": False, "properties": {
         "height": {"type": "integer", "minimum": 1},
         "hash": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"}}}},
]


class Server:
    def __init__(self):
        self.service: Service | None = None
        self.startup_error: str | None = None

    def _service(self) -> Service:
        if self.service is None:
            self.service = Service(Settings.from_env())
        return self.service

    def call(self, params: dict) -> dict:
        name = params.get("name")
        if name not in {t["name"] for t in TOOLS}:
            raise LookupError(f"unknown tool {name!r}")
        try:
            result, failed = getattr(self._service(), name)(**params.get("arguments") or {}), False
        except (ChainError, NodeError, RandomXUnavailable, OSError) as error:
            result, failed = {"error": str(error)}, True
        except (TypeError, KeyError, ValueError) as error:
            result, failed = {"error": f"wrong arguments or data: {error!r}"}, True
        return {"content": [{"type": "text", "text": json.dumps(result, indent=1)}],
                "structuredContent": result, "isError": failed}

    def answer(self, request: dict) -> dict:
        method, params = request.get("method"), request.get("params") or {}
        if method == "initialize":
            wanted = params.get("protocolVersion")
            return {"protocolVersion": wanted if wanted in PROTOCOLS else PROTOCOLS[0],
                    "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS,
                    "serverInfo": {"name": "workreceipt", "version": "1.0.0"}}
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
            except (ValueError, TypeError) as error:
                reply["error"] = {"code": -32700, "message": f"not a JSON-RPC request: {error}"}
            print(json.dumps(reply), flush=True)


def main() -> None:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        Server().serve()
    except KeyboardInterrupt:
        pass

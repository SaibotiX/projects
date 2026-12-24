"""The only interface: Model Context Protocol over standard input and output."""
import json
import signal
import sys

from .attacks import ATTACKS, run
from .rpc import TillError
from .shop import Shop
from .till import COIN, Till

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")

INSTRUCTIONS = """\
Use this before trusting any code you wrote or changed that accepts Monero. It plays a customer who
cheats, on a private chain with worthless coins, and tells you from the chain whether your shop
delivered without being paid.
1. open_till. It gives you a node and an empty shop wallet to point your code at.
2. Write a small shop command. It reads one JSON object on standard input and prints one:
   {"op":"invoice","amount":"<atomic units>"} -> {"id":"...","address":"..."}
   {"op":"status","id":"..."} -> {"paid":true|false,"credited":"<atomic units>"}
   It must call your real payment code, not imitate it. credited is optional. It finds the node and
   the wallet in the environment: SHORTCHANGE_NODE and SHORTCHANGE_WALLET.
3. attack, once for each name in catalogue. Run the honest ones too: a shop that refuses everyone
   loses nothing.
4. Fix what lost, attack again, then close_till."""

_NO_ARGUMENTS = {"type": "object", "properties": {}, "additionalProperties": False}

TOOLS = [
    {"name": "catalogue", "inputSchema": _NO_ARGUMENTS,
     "description": "List every attack: what the crook does, what it would cost on the real "
                    "network, and the cure. Needs no open till."},
    {"name": "open_till", "inputSchema": _NO_ARGUMENTS,
     "description": "Start a private Monero chain, an empty wallet for your shop and a funded "
                    "crook. Takes about half a minute. Returns the addresses to configure your "
                    "shop with. One till is open at a time; an open one is returned as it is."},
    {"name": "attack",
     "description": "Let the crook buy from your shop with one trick and judge the outcome from "
                    "the chain. Verdicts: held (nothing lost), lost (the shop said paid and does "
                    "not have the money), overcredited (it credits more than it holds), "
                    "refused_good_money (it was paid and does not say so).",
     "inputSchema": {"type": "object", "additionalProperties": False, "required": ["name", "shop"],
                     "properties": {
         "name": {"type": "string", "enum": list(ATTACKS)},
         "shop": {"type": "object", "additionalProperties": False, "required": ["command", "cwd"],
                  "description": "The command that connects the crook to your payment code.",
                  "properties": {
             "command": {"type": "array", "items": {"type": "string"}, "minItems": 1,
                         "description": "Program and arguments; not passed through a shell."},
             "cwd": {"type": "string", "description": "Absolute folder to run it in."}}},
         "amount": {"type": "string", "pattern": "^[0-9]+$", "default": str(COIN),
                    "description": "Price in atomic units, 1000000 to 5000000000000."},
         "depth": {"type": "integer", "minimum": 1, "maximum": 30, "default": 3,
                   "description": "Blocks replaced by reorg and honest_reorg. Set it to the "
                                  "confirmations your shop requires to see it lose, and one "
                                  "below to see it hold."},
         "final_blocks": {"type": "integer", "minimum": 10, "maximum": 200, "default": 20,
                          "description": "Blocks mined before the last look. Raise it if your "
                                         "shop needs more confirmations than this."},
         "settle_seconds": {"type": "number", "minimum": 0, "maximum": 30, "default": 0,
                            "description": "How long to keep asking at each step. Set it above "
                                           "the polling interval of a shop that watches the "
                                           "chain in the background."}}}},
    {"name": "close_till", "inputSchema": _NO_ARGUMENTS,
     "description": "Stop the chain and the wallets and delete their data."},
]


class Server:
    def __init__(self):
        self.till: Till | None = None

    def catalogue(self) -> dict:
        return {"attacks": [{"name": n, "what": a.what, "real_cost": a.cost, "cure": a.cure}
                            for n, a in ATTACKS.items()]}

    def open_till(self) -> dict:
        self.till = self.till or Till()
        return {"node_url": self.till.node.url, "shop_wallet_rpc_url": self.till.shop.url,
                "shop_primary_address": self.till.shop_address, "height": self.till.height(),
                "notes": "Regtest chain with mainnet-format addresses. No RPC login. Your own "
                         "wallet works too if it uses this node. New blocks appear only while "
                         "an attack runs."}

    def attack(self, name: str, shop: dict, amount: str = str(COIN), depth: int = 3,
               final_blocks: int = 20, settle_seconds: float = 0) -> dict:
        if self.till is None:
            raise TillError("no till is open; call open_till first")
        if not 10**6 <= int(amount) <= 5 * COIN:
            raise TillError("amount must be between 1000000 and 5000000000000 atomic units")
        if not 1 <= depth <= 30 or not 10 <= final_blocks <= 200 or not 0 <= settle_seconds <= 30:
            raise TillError("depth is 1 to 30, final_blocks 10 to 200, settle_seconds 0 to 30")
        return run(name, self.till, Shop(shop["command"], shop["cwd"], settle_seconds, {
            "SHORTCHANGE_NODE": self.till.node.url, "SHORTCHANGE_WALLET": self.till.shop.url}),
            int(amount), depth, final_blocks)

    def close_till(self) -> dict:
        was_open = self.till is not None
        if self.till:
            self.till.close()
            self.till = None
        return {"closed": was_open}

    def call(self, params: dict) -> dict:
        name = params.get("name")
        if name not in {t["name"] for t in TOOLS}:
            raise LookupError(f"unknown tool {name!r}")
        try:
            result, failed = getattr(self, name)(**params.get("arguments") or {}), False
        except (TillError, OSError) as error:
            result, failed = {"error": str(error)}, True
        except (TypeError, KeyError, ValueError) as error:
            result, failed = {"error": f"wrong arguments: {error!r}"}, True
        return {"content": [{"type": "text", "text": json.dumps(result, indent=1)}],
                "structuredContent": result, "isError": failed}

    def answer(self, request: dict) -> dict:
        method, params = request.get("method"), request.get("params") or {}
        if method == "initialize":
            wanted = params.get("protocolVersion")
            return {"protocolVersion": wanted if wanted in PROTOCOLS else PROTOCOLS[0],
                    "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS,
                    "serverInfo": {"name": "shortchange", "version": "1.0.0"}}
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
    server = Server()
    try:
        server.serve()
    except KeyboardInterrupt:
        pass
    finally:
        server.close_till()

"""The agent's interface: a Model Context Protocol server on standard input and output."""

import hashlib
import json
import sys
from collections.abc import Callable
from pathlib import Path

from . import address, grant, ledger, wallet
from .chain import Node, NodeError
from .scan import FalseGrant

_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
_INSTRUCTIONS = """\
A grant is a file that proves every receipt of one Monero wallet in one period, and which of its
coins it spent, without the view key. It says nothing about other periods.
If you keep a wallet and are asked for its history: ask which period, call preview_grant, let your
human approve what it lists, then make_grant and hand over the file. Never hand over a view key.
If you keep books or audit: name the period, bring an address you know from an invoice or a payment
and not from the grant, call open_grant, and use only what it proves. Then rows, or reconcile
against a CSV. Read limits before you call the result complete: another wallet, or a spend without
change that the wallet kept quiet about, cannot be seen."""
_LIMITS = [
    "It covers this address and all its subaddresses, not other wallets of the same owner.",
    "Undisclosed spends cannot be ruled out; their change would stand here as income.",
    "Mining rewards to a subaddress not listed in addresses_named would be missed.",
    "Dates are block times.",
]


def _tool(name: str, description: str, properties: dict, required: tuple) -> dict:
    return {"name": name, "description": description, "inputSchema": {
        "type": "object", "properties": properties, "required": list(required),
        "additionalProperties": False}}


_WHEN = {"type": ["string", "integer"]}
_PERIOD = {
    "first": _WHEN | {"description": "First day, like 2026-10-01 (UTC), or a block height"},
    "last": _WHEN | {"description": "Last day, included, or a block height"},
}
_ADDRESSES = {"type": "array", "items": {"type": "string"}}
_COVER = {"cover": _ADDRESSES | {
    "description": "Subaddresses the reader asked about, to be named even if nothing came in"}}
_GRANT = {"grant": {"type": "string", "description": "The grant id that open_grant returned"}}
TOOLS = [
    _tool("preview_grant",
          "Wallet's side. What a grant for this period would disclose. Writes nothing.",
          _PERIOD | _COVER, ("first", "last")),
    _tool("make_grant",
          "Wallet's side. Writes the grant file for this period. Whoever gets the file can read the "
          "period for ever, so have your human approve the preview first.",
          _PERIOD | _COVER, ("first", "last")),
    _tool("open_grant",
          "Reader's side. Proves a grant against your own node and returns totals, or says why it "
          "is false. Give the period you asked for and the addresses you know.",
          {"file": {"type": "string"}} | _PERIOD | {"addresses": _ADDRESSES | {
              "minItems": 1, "description": "Addresses of the wallet, known to you from elsewhere"}},
          ("file", "first", "last", "addresses")),
    _tool("rows",
          "Rows of an opened grant, oldest first. Each spend lists the coins it used and when they "
          "were received.",
          _GRANT | {
              "kind": {"enum": ["income", "mined", "payment", "self_transfer",
                                "unexplained_spend"]},
              "address": {"type": "string", "description": "Only income to this address"},
              "offset": {"type": "integer", "minimum": 0},
              "limit": {"type": "integer", "minimum": 1, "maximum": 500}},
          ("grant",)),
    _tool("reconcile",
          "Compares an opened grant with books. The CSV has the columns direction (in or out), xmr, "
          "and txid or date (UTC day). An outgoing amount is without the fee.",
          _GRANT | {"books_file": {"type": "string"}}, ("grant", "books_file")),
]


class Service:
    def __init__(self, node: str, wallet_url: str | None, login: tuple[str, str] | None,
                 home: Path):
        self._node, self._wallet, self._login = Node(node), wallet_url, login
        self._home = home

    def run(self, name: str, arguments: dict, progress: grant.Progress) -> dict:
        tool = next((tool for tool in TOOLS if tool["name"] == name), None)
        if tool is None:
            raise ValueError("no such tool")
        schema = tool["inputSchema"]
        missing = [key for key in schema["required"] if key not in arguments]
        unknown = [key for key in arguments if key not in schema["properties"]]
        if missing or unknown:
            raise ValueError(f"missing: {missing}, unknown: {unknown}")
        return getattr(self, "_" + name)(arguments, progress)

    def _make(self, a: dict, progress: grant.Progress) -> tuple[bytes, grant.Proven, dict]:
        if not self._wallet:
            raise ValueError("set VIEWSLICE_WALLET to a monero-wallet-rpc with the wallet open")
        first, last = self._node.period(a["first"], a["last"])
        cover = [address.parse(text) for text in a.get("cover", [])]
        keys = wallet.read(self._wallet, self._login)
        data, proven = grant.make(self._node, keys, first, last, cover, progress)
        told = ledger.build(proven)["summary"]
        return data, proven, {"discloses": told, "file_bytes": len(data)}

    def _preview_grant(self, a: dict, progress: grant.Progress) -> dict:
        _, proven, told = self._make(a, progress)
        earlier = [{"txid": c.txid, "xmr": ledger.to_xmr(c.amount), "height": c.height}
                   for c in proven.coins.values() if c.height < proven.first]
        return told | {"earlier_coins": earlier, "written": False}

    def _make_grant(self, a: dict, progress: grant.Progress) -> dict:
        data, proven, told = self._make(a, progress)
        folder = self._home / "grants"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{proven.first}-{proven.last}-{_id(data)}.viewslice"
        path.write_bytes(data)
        return told | {"file": str(path)}

    def _open_grant(self, a: dict, progress: grant.Progress) -> dict:
        known = [address.parse(text) for text in a["addresses"]]
        if not known:
            raise ValueError("give at least one address you know from elsewhere")
        first, last = self._node.period(a["first"], a["last"])
        data = Path(a["file"]).read_bytes()
        try:
            proven = grant.check(self._node, data, progress)
        except FalseGrant as error:
            return {"verdict": "false", "why": str(error)}
        unmet = []
        if proven.first > first or proven.last < last:
            unmet.append(f"asked for blocks {first} to {last}, got {proven.first} to {proven.last}")
        shown = {proven.main} | set(proven.addresses.values())
        unmet += [f"not shown to belong to this wallet: {k.text}" for k in known if k not in shown]
        book = ledger.build(proven)
        folder = self._home / "ledgers"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{_id(data)}.json").write_text(json.dumps(book))
        return {"verdict": "does not answer your question" if unmet else "proven",
                "unmet": unmet, "grant": _id(data), **book["summary"], "limits": _LIMITS}

    def _opened(self, name: str) -> list[dict]:
        path = self._home / "ledgers" / f"{name}.json"
        if not name.isalnum() or not path.is_file():
            raise ValueError("no such grant: call open_grant first")
        return json.loads(path.read_text())["rows"]

    def _rows(self, a: dict, progress: grant.Progress) -> dict:
        rows = [row for row in self._opened(a["grant"])
                if a.get("kind") in (None, row["kind"])
                and a.get("address") in (None, row.get("address"))]
        start = a.get("offset", 0)
        return {"total": len(rows), "rows": rows[start : start + a.get("limit", 50)]}

    def _reconcile(self, a: dict, progress: grant.Progress) -> dict:
        return ledger.reconcile(self._opened(a["grant"]), a["books_file"])


def _id(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def serve(service: Service) -> None:
    def call(params: dict) -> dict:
        token = (params.get("_meta") or {}).get("progressToken")

        def progress(done: int, total: int) -> None:
            if token is not None:
                _send({"method": "notifications/progress",
                       "params": {"progressToken": token, "progress": done, "total": total}})

        try:
            result = service.run(params.get("name"), params.get("arguments") or {}, progress)
            failed = False
        except (NodeError, ValueError, TypeError, OSError) as error:
            result, failed = {"error": str(error)}, True
        text = json.dumps(result, ensure_ascii=False, indent=1)
        return {"content": [{"type": "text", "text": text}], "isError": failed}

    def initialize(params: dict) -> dict:
        asked = params.get("protocolVersion")
        return {"protocolVersion": asked if asked in _VERSIONS else _VERSIONS[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "viewslice", "version": "1.0.0"},
                "instructions": _INSTRUCTIONS}

    methods: dict[str, Callable[[dict], dict]] = {
        "initialize": initialize, "ping": lambda params: {},
        "tools/list": lambda params: {"tools": TOOLS}, "tools/call": call,
    }
    for text in sys.stdin:
        try:
            message = json.loads(text)
        except ValueError:
            _send({"id": None, "error": {"code": -32700, "message": "not JSON"}})
            continue
        if not isinstance(message, dict) or "id" not in message:
            continue
        method = methods.get(message.get("method"))
        if method is None:
            answer = {"error": {"code": -32601, "message": "unknown method"}}
        else:
            answer = {"result": method(message.get("params") or {})}
        _send({"id": message["id"]} | answer)


def _send(message: dict) -> None:
    sys.stdout.write(json.dumps({"jsonrpc": "2.0"} | message, ensure_ascii=False) + "\n")
    sys.stdout.flush()

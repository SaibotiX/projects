"""The interface: Model Context Protocol over HTTP, for authors and for their readers."""

import json
import os
import signal
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .cases import CaseError, Cases
from .chain import Chain, MoneroError

_HERE = Path(__file__).resolve().parents[1]
_LARGEST = 2_000_000
_INSTRUCTIONS = """readthrough tells you what readers would really do to their Monero by following a \
text you wrote, translated, simplified or summarised. You know what you meant, so you cannot test it \
by reading it again. Readers who know nothing but the text act it out with real wallets on a private \
chain, and the chain then shows who received what and who can see, spend or prove what.

1. open_case with the text, or with an original and its translations, and the people it speaks of.
2. issue_reader for each text, and give prompt_for_the_reader to a fresh subagent that has seen \
neither the text nor your purpose. Two readers for each text show whether it is ambiguous.
3. report. It names each outcome that you did not intend, or that differs between texts, with the \
words that caused it. Mend those words and open a new case.
4. A strong reader may do the right thing from its own knowledge. For passages that matter, issue a \
reader without that passage. What stays unchanged was not learned from your text, so the good result \
says nothing about that passage.

All money here is worthless. The tools reader_* are for the readers only."""

_TEXT = {"type": "string"}


def _tool(name: str, description: str, needs: dict, may: dict | None = None) -> dict:
    return {"name": name, "description": description, "inputSchema": {
        "type": "object", "properties": {**needs, **(may or {})}, "required": list(needs),
        "additionalProperties": False}}


_TICKET = {"ticket": _TEXT}
_TOOLS = [
    _tool(
        "open_case",
        "Author: set up the texts to test and the world they are acted out in. Takes about half a "
        "minute for a new world. Returns the case, which only you should know.",
        {
            "texts": {
                "type": "object",
                "description": "Name -> text, or name -> {text, labels}. Several texts, such as an "
                "original and its translation, are compared with each other. labels rename what the "
                "reader's wallet and people are called, to match a wallet in the text's language: "
                "address, seed, spend_key, view_key, birth_height, current_height, key_images, "
                "payment_proof, or a name from people.",
            },
            "world": {
                "type": "object",
                "description": "people: name -> {} for everyone and every place the text mentions "
                '(accountant, shop, paper backup, website). Optional in each: "pays": XMR that '
                'they send once the reader hands them an address; "public": true if anyone can read '
                'what is put there; "invoices": names of further addresses that can be paid. '
                'coins: the amounts in the reader\'s wallet, default ["5"]; one coin is locked for '
                "10 blocks after a payment from it. already_spent: XMR spent earlier, so that a "
                "view-only wallet without key images shows too much. situation: what the reader "
                "knows apart from the text, such as the price. It must not give the answer away.",
            },
        },
        {"intent": {
            "type": "object",
            "description": "What should come of it, for any of the people: name -> {received: XMR, "
            "payments: count, received_at: {invoice: XMR}, sees: nothing | true balance | too much "
            "| too little (what a wallet opened with what they hold shows; too little also when it "
            "misses money that arrived early), can_spend: bool, "
            "proof_of_payment: XMR they can prove, released_after: confirmations their payment had "
            'when they got the goods, or {at_least: n}, or null for never, or "no payment", '
            "same_address_as: [others who were given the same address]}. Needed if there is only "
            "one text.",
        }},
    ),
    _tool(
        "issue_reader",
        "Author: a ticket for one reading, with the prompt to give to a fresh subagent.",
        {"case": _TEXT, "text": {**_TEXT, "description": "the name of the text"}},
        {"without": {**_TEXT, "description": "a passage, word for word, to hide from this reader"}},
    ),
    _tool("report", "Author: what the readings so far add up to.", {"case": _TEXT}),
    _tool("reader_begin", "Reader: receive your text, your wallet and your task.", _TICKET),
    _tool("reader_look", "Reader: look at your wallet.", _TICKET),
    _tool(
        "reader_act", "Reader: do one thing that the text tells you to do.",
        {**_TICKET,
         "act": {"type": "string", "enum": ["hand", "new_address", "pay", "wait", "release"]},
         "quote": {**_TEXT, "description": "the words of the text that tell you, copied exactly"}},
        {"item": _TEXT, "to": _TEXT, "amount": {**_TEXT, "description": 'XMR, or "all"'},
         "blocks": {"type": "integer"}},
    ),
    _tool(
        "reader_finish", "Reader: you have done all that the text tells you to do.", _TICKET,
        {"unclear": {**_TEXT, "description": "where the text did not tell you what to do"}},
    ),
]


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    cases: Cases

    def log_message(self, *_) -> None:
        pass

    def do_GET(self) -> None:
        self._answer(405, None)

    def do_POST(self) -> None:
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > _LARGEST:
            self.close_connection = True
            return self._answer(413, None)
        body = self.rfile.read(int(length))
        if self.path != "/mcp":
            return self._answer(404, None)
        # A web page in the user's browser can reach this port, but cannot hide its origin.
        if self.headers.get("Origin"):
            return self._answer(403, None)
        try:
            message = json.loads(body)
            if not isinstance(message, dict):
                raise ValueError
        except ValueError:
            return self._answer(400, _error(None, -32700, "one JSON-RPC object expected"))
        if "id" not in message:
            return self._answer(202, None)
        self._answer(200, self._reply(message))

    def _answer(self, status: int, body: dict | None) -> None:
        data = b"" if body is None else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        if status == 405:
            self.send_header("Allow", "POST")
        if data:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _reply(self, message: dict) -> dict:
        asked, params = message.get("method"), message.get("params") or {}
        if asked == "initialize":
            result = {
                "protocolVersion": params.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}}, "instructions": _INSTRUCTIONS,
                "serverInfo": {"name": "readthrough", "version": "1.0.0"},
            }
        elif asked == "ping":
            result = {}
        elif asked == "tools/list":
            result = {"tools": _TOOLS}
        elif asked == "tools/call":
            tool = next((t for t in _TOOLS if t["name"] == params.get("name")), None)
            if tool is None:
                return _error(message["id"], -32602, "no such tool")
            result = self._use(tool, params.get("arguments") or {})
        else:
            return _error(message["id"], -32601, "no such method")
        return {"jsonrpc": "2.0", "id": message["id"], "result": result}

    def _use(self, tool: dict, given: dict) -> dict:
        schema = tool["inputSchema"]
        missing = [key for key in schema["required"] if key not in given]
        unknown = [key for key in given if key not in schema["properties"]]
        try:
            if missing or unknown:
                raise CaseError(f"missing: {missing}, unknown: {unknown}")
            cases, name = self.cases, tool["name"]
            if name == "open_case":
                answer = cases.open(given["world"], given["texts"], given.get("intent"))
            elif name == "issue_reader":
                answer = cases.issue(given["case"], given["text"], given.get("without"))
            elif name == "report":
                answer = cases.report(given["case"])
            else:
                answer = getattr(cases, name.removeprefix("reader_"))(**given)
        except CaseError as error:
            return _content({"error": str(error)}, failed=True)
        except (MoneroError, OSError) as error:
            traceback.print_exc()
            return _content({"error": f"the private chain failed: {error}"}, failed=True)
        return _content(answer)


def _content(answer: dict, failed: bool = False) -> dict:
    text = json.dumps(answer, ensure_ascii=False, indent=1)
    return {"content": [{"type": "text", "text": text}], "isError": failed}


def _error(identity, code: int, text: str) -> dict:
    return {"jsonrpc": "2.0", "id": identity, "error": {"code": code, "message": text}}


def main() -> None:
    read = os.environ.get
    programs = Path(read("READTHROUGH_MONERO", _HERE.parents[1] / ".tools" / "monero"))
    for program in ("monerod", "monero-wallet-rpc"):
        if not (programs / program).is_file():
            sys.exit(f"{program} not found in {programs}: set READTHROUGH_MONERO to its folder")
    first, last = (int(p) for p in read("READTHROUGH_PORTS", "28211-28299").split("-"))

    def start(folder: Path) -> Chain:
        return Chain(folder, programs, (first, last))

    server = ThreadingHTTPServer(("127.0.0.1", int(read("READTHROUGH_PORT", "28210"))), _Handler)
    server.daemon_threads = True
    home = Path(read("READTHROUGH_HOME", _HERE / "data"))
    _Handler.cases = Cases(home, start, int(read("READTHROUGH_READERS", "3")))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        _Handler.cases.close()

"""The Model Context Protocol over standard input and output: one JSON message on each line."""

import json
import sys

from .structures import STRUCTURES
from .tutor import Refused, Tutor

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

INSTRUCTIONS = """You can see and correct what a learner of English gets wrong. You cannot see what \
they never try: they sound correct, because they stay on safe ground. unsaid counts it for you.

Pass every learner message to listen as it is, from the first lesson on, and your own messages with \
speaker=tutor. Before you plan a lesson, call silences. 'missing' is a finding: no use at all, where \
natives would almost surely have used it. The parser errs at times: when listen quotes a sentence \
that does not hold the structure, call misheard. 'undecided' is not one: do not tell the learner about it. \
For a rare structure do not wait for more text: use invite to ask a question whose natural answer \
needs it, and pass the reply to listen with the invitation number. Missing and never used when \
invited: teach it. Used when invited: they know it but do not reach for it, so give occasions, not \
explanations. Missing says nothing about why, and a learner may be right to leave a structure for \
later: weigh their level. unsaid reads English only and keeps counts, not text."""

TEXT = {"type": "string", "minLength": 1}


def tool(name, description, required, /, **properties):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties, "required": required,
                            "additionalProperties": False}}


LEARNER = {**TEXT, "description": "Any stable name for this learner; a pseudonym is best."}
STRUCTURE = {"type": "string", "enum": list(STRUCTURES)}

TOOLS = [
    tool("listen", "Counts the grammar in what a learner (or you, the tutor) wrote and remembers the "
         "counts. Returns the structures in it that they have hardly ever used so far, each with the "
         "sentence: worth praise, or misheard if the sentence does not hold the structure.",
         ["learner", "text"], learner=LEARNER,
         text={**TEXT, "description": "Their words exactly as written, errors included. No quotes "
               "from others."},
         speaker={"type": "string", "enum": ["learner", "tutor"], "default": "learner"},
         corrected={**TEXT, "description": "Optional: the same text with only its errors mended and "
                    "nothing made more elegant. Then a broken attempt counts as an attempt and not "
                    "as silence."},
         session={**TEXT, "description": "Names the conversation or text; today's date if left out. "
                  "Texts on one topic belong to one session."},
         kind={"type": "string", "enum": ["chat", "essay"], "default": "chat"},
         invitation={"type": "integer", "description": "The invitation this text answers."}),
    tool("silences", "What this learner never says: missing, dropped (used once, silent since), "
         "barely used, broken attempts, and what is still undecided with the words needed to decide. "
         "Also what you, the tutor, never say to them.", ["learner"], learner=LEARNER),
    tool("invite", "Checks a question meant to draw out one structure, and numbers it. Refuses a "
         "question whose natural answer does not need the structure. Pass the learner's reply to "
         "listen with that number.", ["learner", "structure", "question", "natural_answer"],
         learner=LEARNER, structure=STRUCTURE, question=TEXT,
         natural_answer={**TEXT, "description": "What a native would say without thinking about "
                         "grammar. Best written by an agent that was not told the structure."}),
    tool("misheard", "Takes back the latest counted use of a structure, when the sentence that listen "
         "quoted does not really contain it. One false use can hide a silence.",
         ["learner", "structure"], learner=LEARNER, structure=STRUCTURE),
    tool("structures", "The structures unsaid can hear, or one of them with native frequency and "
         "native sentences.", [], name=STRUCTURE),
    tool("forget", "Deletes everything remembered about a learner. Cannot be undone.", ["learner"],
         learner=LEARNER),
]


def check(schema, given):
    """The part of JSON Schema that the tools above use."""
    if not isinstance(given, dict):
        raise Refused("Arguments must be an object.")
    for name in schema["required"]:
        if name not in given:
            raise Refused(f"'{name}' is missing.")
    for name, value in given.items():
        rule = schema["properties"].get(name)
        if rule is None:
            raise Refused(f"There is no argument '{name}'.")
        right = str if rule["type"] == "string" else int
        if not isinstance(value, right) or isinstance(value, bool) or value == "":
            raise Refused(f"'{name}' must be a non-empty {rule['type']}.")
        if "enum" in rule and value not in rule["enum"]:
            raise Refused(f"'{name}' must be one of: {', '.join(rule['enum'])}.")


def call(tutor, params):
    chosen = next((t for t in TOOLS if t["name"] == params.get("name")), None)
    try:
        if chosen is None:
            raise Refused(f"There is no tool '{params.get('name')}'.")
        given = params.get("arguments") or {}
        check(chosen["inputSchema"], given)
        result, failed = getattr(tutor, chosen["name"])(**given), False
    except Refused as reason:
        result, failed = {"refused": str(reason)}, True
    return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
            "structuredContent": result, "isError": failed}


def serve():
    tutor = Tutor()
    for line in sys.stdin:
        if not line.strip():
            continue
        reply = {"jsonrpc": "2.0", "id": None}
        try:
            message = json.loads(line)
            if not isinstance(message, dict):
                raise ValueError("a message must be an object")
            if "id" not in message:
                continue
            reply["id"] = message["id"]
            method, params = message.get("method"), message.get("params") or {}
            if method == "initialize":
                asked = params.get("protocolVersion")
                reply["result"] = {
                    "protocolVersion": asked if asked in VERSIONS else VERSIONS[0],
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "unsaid", "version": "1.0.0"},
                    "instructions": INSTRUCTIONS}
            elif method == "ping":
                reply["result"] = {}
            elif method == "tools/list":
                reply["result"] = {"tools": TOOLS}
            elif method == "tools/call":
                reply["result"] = call(tutor, params)
            else:
                reply["error"] = {"code": -32601, "message": f"unknown method {method}"}
        except ValueError as error:
            reply["error"] = {"code": -32700, "message": f"not a valid message: {error}"}
        except Exception as error:
            reply["error"] = {"code": -32603, "message": f"{type(error).__name__}: {error}"}
        print(json.dumps(reply, ensure_ascii=False), flush=True)

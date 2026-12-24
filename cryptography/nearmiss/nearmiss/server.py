"""The MCP interface: JSON-RPC lines on standard input and output. Nothing is stored."""

import json
import sys

from .engine import Value, diagnose, execute
from .routines import ROUTINES, Values

INSTRUCTIONS = """nearmiss names the mistake in Monero cryptography you wrote, in any language, from
its wrong output alone. It never sees your code.
1. routines: pick what you implement. Start with the lowest layer.
2. cases: get test inputs. Run YOUR code on them; do not compute outputs any other way.
3. diagnose: send your outputs, right or wrong. An explanation is a change that turns the right
   computation into exactly your output. Fix it and send the new outputs.
If diagnose finds nothing, send intermediate values as checkpoints, or read trace.
Never send real keys: every input comes from cases. 'correct' means the values are right, not that
the code is constant-time, checks its inputs or draws good random numbers."""

_SEED = {"type": "string", "description": "Any text; each gives other inputs. Default '1'."}
_ROUTINE = {"type": "string", "enum": list(ROUTINES)}
_READ_ONLY = {"readOnlyHint": True, "openWorldHint": False}


def _schema(required, **properties):
    return {"type": "object", "properties": properties, "required": required,
            "additionalProperties": False}


TOOLS = [
    {"name": "routines", "annotations": _READ_ONLY, "inputSchema": _schema([]),
     "description": "Lists the Monero routines that can be diagnosed, with the form of the output."},
    {"name": "cases", "annotations": _READ_ONLY,
     "inputSchema": _schema(["routine"], routine=_ROUTINE, seed=_SEED),
     "description": "Test inputs for one routine. Byte strings are hexadecimal; scalars are"
     " little-endian; 'derived' is a key derivation; amounts are decimal text in atomic units."},
    {"name": "diagnose", "annotations": _READ_ONLY,
     "description": "Takes what your code gave for the cases of a routine and names the mistakes"
     " that produce exactly that. Several explanations mean the cases cannot tell them apart."
     " Can take as long as 'seconds' when no single mistake fits.",
     "inputSchema": _schema(
         ["routine", "outputs"], routine=_ROUTINE, seed=_SEED,
         outputs={"type": "array", "items": {"type": ["string", "null"]},
                  "description": "One output per case, in order; null where your code failed."},
         checkpoints={"type": "object", "additionalProperties": {
             "type": "array", "items": {"type": ["string", "null"]}},
             "description": "Optional intermediate values by name, one per case, in hexadecimal."
             " The names are listed by routines. They narrow the search to the first wrong one."},
         seconds={"type": "number", "minimum": 1, "maximum": 300,
                  "description": "Time for combinations of mistakes. Default 25."})},
    {"name": "trace", "annotations": _READ_ONLY,
     "inputSchema": _schema(["routine", "case"], routine=_ROUTINE, seed=_SEED,
                            case={"type": "integer", "minimum": 1}),
     "description": "The formula of a routine and every right intermediate value for one case, for"
     " when diagnose finds no explanation. Do not copy these values into the code under test."},
]


def _shown(name, value):
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, list):
        return [_shown(name, item) for item in value]
    return str(value) if name == "amount" else value


def _read(routine, name, values, count):
    if not isinstance(values, list) or len(values) != count:
        raise ValueError(f"{name}: give {count} values, one per case, null where there is none")
    if any(value is not None and not isinstance(value, str) for value in values):
        raise ValueError(f"{name}: values are text or null")
    if name == "output" and routine.kind == "text":
        return [value if value is None else value.strip() for value in values]
    try:
        return [value if value is None else bytes.fromhex(value.strip().removeprefix("0x"))
                for value in values]
    except ValueError:
        raise ValueError(f"{name}: not hexadecimal") from None


def _routine(arguments):
    try:
        routine = ROUTINES[arguments["routine"]]
    except (KeyError, TypeError):
        raise ValueError(f"routine must be one of: {', '.join(ROUTINES)}") from None
    seed = arguments.get("seed", "1")
    if not isinstance(seed, str):
        raise ValueError("seed must be text")
    return routine, routine.cases(Values(seed))


def _routines(_):
    listed = []
    for name, routine in ROUTINES.items():
        run = execute(routine, routine.cases(Values("1"))[0])
        listed.append({"name": name, "computes": routine.gives, "output": routine.output,
                       "checkpoints": [n for n in run.values if n != "output"]})
    return {"routines": listed}


def _cases(arguments):
    routine, cases = _routine(arguments)
    return {"computes": routine.gives, "output": routine.output,
            "cases": [{name: _shown(name, value) for name, value in case.items()} for case in cases]}


def _diagnose(arguments):
    routine, cases = _routine(arguments)
    checkpoints, seconds = arguments.get("checkpoints") or {}, arguments.get("seconds", 25)
    if not isinstance(checkpoints, dict) or "output" in checkpoints:
        raise ValueError("checkpoints maps names of intermediate values to lists")
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 1 <= seconds <= 300:
        raise ValueError("seconds must be from 1 to 300")
    observed = {name: _read(routine, name, values, len(cases))
                for name, values in {"output": arguments.get("outputs"), **checkpoints}.items()}
    if all(value is None for values in observed.values() for value in values):
        raise ValueError("no value to diagnose")
    return diagnose(routine, cases, observed, seconds)


def _trace(arguments):
    routine, cases = _routine(arguments)
    number = arguments.get("case")
    if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= len(cases):
        raise ValueError(f"case must be from 1 to {len(cases)}")
    values = execute(routine, cases[number - 1]).values
    return {"formula": routine.formula,
            "values": {name: _shown(name, Value(*value).data) for name, value in values.items()}}


_HANDLERS = {"routines": _routines, "cases": _cases, "diagnose": _diagnose, "trace": _trace}


def _call(params):
    handler = _HANDLERS.get(params.get("name"))
    try:
        if handler is None:
            raise ValueError(f"no such tool: {params.get('name')}")
        result, failed = json.dumps(handler(params.get("arguments") or {}), indent=1), False
    except ValueError as error:
        result, failed = str(error), True
    return {"content": [{"type": "text", "text": result}], "isError": failed}


def _answer(request):
    method, params = request.get("method"), request.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS,
                "serverInfo": {"name": "nearmiss", "version": "1.0.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        return _call(params)
    return None


def serve():
    for line in sys.stdin:
        if not line.strip():
            continue
        reply = {"jsonrpc": "2.0", "id": None}
        try:
            request = json.loads(line)
            if not isinstance(request, dict):
                raise ValueError
        except ValueError:
            reply["error"] = {"code": -32700, "message": "not a JSON-RPC message"}
        else:
            if "id" not in request:
                continue
            reply["id"] = request["id"]
            result = _answer(request)
            if result is None:
                reply["error"] = {"code": -32601, "message": f"unknown: {request.get('method')}"}
            else:
                reply["result"] = result
        print(json.dumps(reply), flush=True)

"""The Model Context Protocol server, on standard input and output."""
import json, sys

from . import jobs, owner

TEXT, WHOLE = {"type": "string"}, {"type": "integer"}


def _tool(run, about, required=(), **properties):
    return run, {"description": about, "inputSchema": {
        "type": "object", "properties": properties, "required": list(required),
        "additionalProperties": False}}


NAME = {**TEXT, "description": "name of an identity in identity_list"}
TOOLS = {
    "identity_create": _tool(
        owner.create, "OWNER. Make an onion address whose key stays on this machine, or import one "
        "from Tor's hs_ed25519_secret_key file. Do this where you trust the machine, not on the "
        "host that will serve.", ["name"], name=TEXT,
        import_path={**TEXT, "description": "an existing hs_ed25519_secret_key file"}),
    "identity_list": _tool(
        owner.listing, "OWNER. Your addresses, every lease given out, and until when a lost host "
        "could still speak for each (lent_until)."),
    "ticket_create": _tool(
        jobs.ticket, "HOST, first step. Returns a public ticket to send to the owner of the "
        "address. Run it on the machine that will serve."),
    "lease_grant": _tool(
        owner.lend, "OWNER. Lend the address to the machine that made the ticket, for a number of "
        "hours. Works offline. The lease cannot be extended by its holder and does not contain the "
        "identity key. Prefer short leases and renew them: until it ends, a holder can put any "
        "content at the address. To renew or to move to another host, grant again; the newer lease "
        "outranks the older.", ["name", "ticket", "hours", "label", "save_to"],
        name=NAME, ticket=TEXT, hours={**WHOLE, "minimum": 1, "maximum": owner.LONGEST,
                                       "description": "the lease ends on the first full hour after this many"},
        label={**TEXT, "description": "who gets it, for your own records"},
        save_to={**TEXT, "description": "new file for the sealed lease, to send to the host"},
        start={**TEXT, "description": "ISO time in UTC, default now. Use starts with the time "
                                      "period, noon UTC, that contains it"}),
    "serve": _tool(
        jobs.serve, "HOST, second step. Put a local web server at the leased address. Runs in the "
        "background after this session ends and stops by itself when the lease does. Waits up to "
        "two minutes for the address to be up.", ["path", "local_port"],
        path={**TEXT, "description": "the lease file from the owner"},
        local_port={**WHOLE, "description": "port of your service on 127.0.0.1"},
        onion_port={**WHOLE, "description": "port visitors use, default 80"}),
    "status": _tool(
        jobs.status, "Jobs on this machine: what each serves, until when, how many relays hold it, "
        "and whether a newer lease or a second copy has taken over."),
    "stop": _tool(jobs.stop, "End a job on this machine.", ["job"], job=TEXT),
    "who_serves": _tool(
        owner.who_serves, "OWNER. Ask the Tor network who publishes your address right now, and "
        "match it to your leases. Also reveals somebody who publishes it without a lease, which "
        "means the identity key is out. Takes up to three minutes.", ["name"], name=NAME),
    "shut": _tool(
        owner.shut, "OWNER. Close the address before its leases end, in the background, until the "
        "last of them is over. Stops a host that runs sublet or a plain copy of its lease; a thief "
        "who changed the program to upload the highest possible counter keeps the address until "
        "the lease ends. To reopen, stop the job and grant a new lease.", ["name"], name=NAME),
}
ABOUT = ("sublet lends an onion address to another machine for some hours without giving away its "
         "key. Order: ticket_create on the host, lease_grant at the owner, serve on the host. "
         "Never copy the key file from identity_create to a host.")


def call(name, arguments):
    if name not in TOOLS:
        raise ValueError(f"no tool called {name}")
    run, about = TOOLS[name]
    schema = about["inputSchema"]
    unknown = set(arguments) - set(schema["properties"])
    missing = set(schema["required"]) - set(arguments)
    if unknown or missing:
        raise ValueError(f"missing: {sorted(missing)}; unknown: {sorted(unknown)}")
    for key, value in arguments.items():
        kind = int if schema["properties"][key]["type"] == "integer" else str
        if type(value) is not kind:
            raise ValueError(f"{key} must be a {schema['properties'][key]['type']}")
    if name == "serve":
        arguments = {"onion_port": 80, **arguments}
        if not all(0 < arguments[p] < 65536 for p in ("local_port", "onion_port")):
            raise ValueError("ports are 1 to 65535")
    return run(**arguments)


def answer(message):
    method, params = message.get("method"), message.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}}, "instructions": ABOUT,
                "serverInfo": {"name": "sublet", "version": "1.0.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [{"name": n, **about} for n, (_, about) in TOOLS.items()]}
    if method == "tools/call":
        try:
            result, failed = call(params["name"], params.get("arguments") or {}), False
        except Exception as e:   # the agent must see every failure, and the server must go on
            result, failed = {"error": str(e) or type(e).__name__}, True
        return {"content": [{"type": "text", "text": json.dumps(result, indent=1)}],
                "isError": failed}
    return None


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        message = json.loads(line)
        if "id" not in message or "method" not in message:
            continue
        result = answer(message)
        reply = {"jsonrpc": "2.0", "id": message["id"]}
        reply |= {"error": {"code": -32601, "message": "unknown method"}} if result is None \
            else {"result": result}
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()

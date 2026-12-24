"""Runs a built program on examples, in the closed room, and says what it did."""

import base64
import json

from .build import Refused
from .kit import HERE, NODE
from .room import MEGA, Broken, run

LIB = "/usr/lib/x86_64-linux-gnu"
SEES = {"/node": NODE, "/web": HERE / "web", LIB: LIB, "/lib/x86_64-linux-gnu": LIB, "/lib64": "/usr/lib64"}


def play(program, files, runs, seconds=25):
    """runs: [{args, keys, stdin, size, seed, date, name}]. One outcome for each."""
    job = {"program": base64.b64encode(program).decode(), "runs": runs,
           "files": {p: base64.b64encode(b).decode() for p, b in files.items()}}
    try:
        code, out, err = run(["/node", "--no-warnings", "--max-old-space-size=600", "/web/check.js"], SEES,
                             stdin=json.dumps(job).encode(), seconds=seconds, memory=None, largest=64 * MEGA)
    except Broken:
        raise Refused(f"the program did not come to an end or to a wait within {seconds} seconds of computing. If it waits "
                      "by counting, let it sleep instead") from None
    lines = [json.loads(line) for line in out.decode().splitlines()]
    if len(lines) != len(runs):
        raise Refused("the machine stopped: " + (err.decode("utf-8", "replace")[-600:] or f"code {code}"))
    for r in lines:
        if r["end"] == "refused":
            raise Refused(r["error"])
    return lines

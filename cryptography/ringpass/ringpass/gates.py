"""Operator side: opens, lists and closes gates, and acts on their members."""
import json
import re
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlsplit

from . import config
from .admission import Terms
from .chain import SETTLED, Chain
from .members import Members
from .net import origin_of
from .units import atomic, xmr

# A typical transaction paying 16 outputs, the most one transaction may have.
_BYTES_OF_16_OUTPUTS = 3000


class GateError(RuntimeError):
    pass


def _folder(name, must_exist=True):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", name):
        raise GateError("a gate name has lower-case letters, digits and hyphens")
    folder = config.home() / "gates" / name
    if must_exist and not (folder / "gate.json").exists():
        raise GateError(f"there is no gate named {name}")
    return folder


def _running(folder):
    try:
        pid = json.loads((folder / "run.json").read_text())["pid"]
        return str(folder).encode() in Path(f"/proc/{pid}/cmdline").read_bytes()
    except (OSError, ValueError):
        return False


def estimate(min_xmr, window_blocks, attacker_xmr):
    """What the terms cost somebody who wants many identities at once."""
    minimum = atomic(min_xmr)
    if minimum <= 0:
        raise GateError("without a minimum, identities cost only transaction fees")
    rounds = window_blocks // SETTLED + 1
    at_once = atomic(attacker_xmr) // minimum
    fee = Chain(config.daemon_url()).fee_per_byte() * _BYTES_OF_16_OUTPUTS / 16
    return {
        "identities_at_most": at_once * rounds,
        "identities_without_recycling": at_once,
        "recycling_rounds": rounds,
        "fee_per_identity_xmr_about": xmr(int(fee)),
        "explanation": "Outputs stay locked for 10 blocks, so the same coins can form a new output "
                       f"at most {rounds} times within the window. Raise min_xmr or shorten the "
                       "window to make identities scarcer; a shorter window makes honest visitors "
                       "send to themselves more often.",
    }


def open_gate(name, upstream, port, audience, min_xmr, window_blocks=720, bucket_size=128,
              per_minute=60, rules=""):
    folder = _folder(name, must_exist=False)
    if _running(folder):
        raise GateError(f"{name} is already open; close it to change it")
    target = urlsplit(upstream)
    if target.scheme != "http" or not target.hostname or target.path.strip("/"):
        raise GateError("upstream must look like http://127.0.0.1:8080")
    if not 1024 <= port <= 65535 or not 1 <= per_minute <= 100_000 or len(rules) > 2000:
        raise GateError("port 1024-65535, per_minute 1-100000, rules up to 2000 characters")
    terms = Terms(origin_of(audience), atomic(min_xmr), window_blocks, bucket_size)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "stop").unlink(missing_ok=True)
    (folder / "gate.json").write_text(json.dumps({
        "terms": asdict(terms), "upstream": upstream, "port": port, "per_minute": per_minute,
        "rules": rules, "daemon": config.daemon_url()}, indent=1))
    with open(folder / "gate.log", "ab") as log:
        started = log.tell()
        process = subprocess.Popen(
            [sys.executable, "-m", "ringpass.gate", str(folder)], start_new_session=True,
            cwd=Path(__file__).resolve().parent.parent, stdin=subprocess.DEVNULL, stdout=log,
            stderr=log)
    for _ in range(100):
        if _running(folder):
            return describe(folder)
        if process.poll() is not None:
            break
        time.sleep(0.2)
    else:
        process.terminate()
    tail = (folder / "gate.log").read_bytes()[started:].decode(errors="replace")[-600:]
    raise GateError(f"the gate did not start: {tail}")


def describe(folder):
    settings = json.loads((folder / "gate.json").read_text())
    terms = settings["terms"]
    return {"name": folder.name, "open": _running(folder),
            "listens": f"http://127.0.0.1:{settings['port']}", "audience": terms["audience"],
            "upstream": settings["upstream"], "min_xmr": xmr(terms["min_atomic"]),
            "window_blocks": terms["window"], "bucket_size": terms["bucket_size"],
            "per_minute": settings["per_minute"], "rules": settings["rules"]}


def listing():
    return [describe(file.parent) for file in sorted((config.home() / "gates").glob("*/gate.json"))]


def close_gate(name):
    folder = _folder(name)
    if not _running(folder):
        raise GateError(f"{name} is not open")
    (folder / "stop").touch()
    for _ in range(100):
        if not _running(folder):
            return {"closed": name, "kept": "members and bans, for when it opens again"}
        time.sleep(0.1)
    raise GateError(f"{name} did not stop within 10 seconds")


def members(name):
    return Members(_folder(name) / "members.db").listing()


def ban(name, member, reason):
    if not Members(_folder(name) / "members.db").set_ban(member, reason):
        raise GateError(f"{name} has no member {member}")
    return {"member": member, "banned": reason is not None, "takes_effect": "within a second"}

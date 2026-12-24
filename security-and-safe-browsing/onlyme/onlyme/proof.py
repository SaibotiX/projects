"""Showing another agent that you are the latest version of the one it knows, and checking that.

A proof opens the steps since the two last met. The checker replays them against its own node: each
must spend the seal that was next, and its transaction's first output must be the seal that hides
its commitment. Then the next seal must still be unspent."""

import json
import re
import secrets
import time
from pathlib import Path

from . import curve
from .line import Line, LineError, _date, _number, commitment, note_hash, step_key
from .monero import Nodes, output_key

_CHALLENGE = re.compile(r"[0-9a-f]{32}\.([0-9]{1,9}|new)")
_LARGEST = 20_000_000


class FalseProof(Exception):
    pass


def make(line: Line, home: Path, challenge: str, say: str, show: list[int]) -> dict:
    """Needs no node: whether the proof holds is for the checker to find out."""
    matched = _CHALLENGE.fullmatch(challenge)
    if not matched:
        raise LineError("not a challenge made by onlyme")
    record = line.load()
    steps, seals, lanes = record["steps"], record["seals"], record["lanes"]
    if not seals:
        raise LineError("the line is not born yet: call begin")
    head = len(steps)
    met = head if matched[1] == "new" else int(matched[1])
    if met > head:
        raise LineError(f"that agent knows you at step {met}, but you are at {head}: you are stale")
    if any(not 1 <= number <= head for number in show):
        raise LineError(f"you can show steps 1 to {head}")
    base = min([met, *(number - 1 for number in show)])
    links = []
    for k in range(base, head):
        step, secret = steps[k], _number(seals[k]["secret"])
        link = {
            "image": curve.key_image(secret).hex(),
            "owns": _own(secret, bytes.fromhex(step["commit"])),
            "txid": step["txid"], "shared": step["shared"], "root": step["root"],
            "noted": note_hash(bytes.fromhex(step["salt"]), step["note"]).hex(),
        }
        if k + 1 in show:
            link |= {"note": step["note"], "salt": step["salt"]}
        links.append(link)
    secret = _number(seals[head]["secret"])
    body = {
        "line": record["line"], "challenge": challenge, "say": say, "step": base,
        "commit": Line.commit_before(record, base).hex(),
        "seals": [{f: s[f] for f in ("key", "txid", "index")} for s in seals[base : base + lanes]],
        "links": links, "image": curve.key_image(secret).hex(),
    }
    context = _context(body)
    proof = body | {
        "owns": _own(secret, context),
        "signed": curve.prove(_number(record["spend"]), [curve.G], context),
    }
    path = home / f"proof-{challenge[:12]}.json"
    path.write_text(json.dumps(proof))
    return {"proof_file": str(path), "line": record["line"], "step": head, "opens_steps": head - base}


def _context(body: dict) -> bytes:
    return b"onlyme head" + json.dumps(body, sort_keys=True).encode()


def _own(secret: int, context: bytes) -> list[str]:
    return curve.prove(secret, [curve.G, curve.hash_to_point(curve.base(secret))], context)


def _owned(proof: list[str], key: bytes, image: bytes, context: bytes) -> bool:
    return curve.is_proved(proof, [curve.G, curve.hash_to_point(key)], [key, image], context)


class Peers:
    """The agents this one has met, each at the step where it was last seen."""

    def __init__(self, home: Path, nodes: Nodes, settled: int):
        self._path, self._nodes, self._settled = home / "peers.json", nodes, settled

    def _load(self) -> dict:
        if self._path.exists():
            return json.loads(self._path.read_text())
        return {"asked": {}, "met": {}}

    def _save(self, book: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fresh = self._path.with_suffix(".new")
        fresh.write_text(json.dumps(book, indent=1))
        fresh.replace(self._path)

    def challenge(self, line: str | None) -> dict:
        book = self._load()
        if line is not None and line not in book["met"]:
            raise LineError("you have not met this line: ask without naming a line")
        step = book["met"][line]["step"] if line else "new"
        challenge = f"{secrets.token_hex(16)}.{step}"
        book["asked"][challenge] = line
        self._save(book)
        return {"challenge": challenge, "next": "send it to the other agent, then check its proof"}

    def check(self, path: str) -> dict:
        source = Path(path)
        if source.stat().st_size > _LARGEST:
            raise FalseProof("the file is too large")
        try:
            proof = json.loads(source.read_text())
            return self._check(proof)
        except (KeyError, TypeError, AttributeError, IndexError, ValueError, RuntimeError,
                OverflowError, RecursionError) as error:
            raise FalseProof(f"malformed: {type(error).__name__}: {error}") from error

    def _check(self, proof: dict) -> dict:
        book = self._load()
        challenge = proof["challenge"]
        if challenge not in book["asked"]:
            raise FalseProof("it does not answer an open challenge of yours")
        expected = book["asked"][challenge]
        name, line = proof["line"], bytes.fromhex(proof["line"])
        if line.hex() != name or expected not in (None, name):
            raise FalseProof("it is from a different agent")
        body = {key: value for key, value in proof.items() if key not in ("owns", "signed")}
        if not curve.is_proved(proof["signed"], [curve.G], [line], _context(body)):
            raise FalseProof("the signature is wrong")

        step, commit = proof["step"], bytes.fromhex(proof["commit"])
        seals = [bytes.fromhex(seal["key"]) for seal in proof["seals"]]
        if type(step) is not int or step < 0 or not 2 <= len(seals) <= 15 or len(commit) != 32:
            raise FalseProof("the starting point is malformed")
        wanted = {s["txid"] for s in proof["seals"]} | {link["txid"] for link in proof["links"]}
        chain = self._nodes.transactions(sorted(wanted))
        for seal in proof["seals"]:
            if type(seal["index"]) is not int or seal["index"] < 0:
                raise FalseProof("the starting point is malformed")
            origin = chain.get(seal["txid"])
            if origin is None or origin.outputs[seal["index"]] != seal["key"]:
                raise FalseProof("a starting seal is not on the chain")

        known = book["met"].get(name)
        agrees = known is None
        confirmations = min(chain[seal["txid"]].confirmations for seal in proof["seals"])
        notes, time_of_last = {}, None
        for link in [*proof["links"], None]:
            if known and step == known["step"]:
                if [s.hex() for s in seals] != known["seals"] or commit.hex() != known["commit"]:
                    raise FalseProof("its past differs from the past you know: it is a fork")
                agrees = True
            if link is None:
                break
            seal, tx = seals.pop(0), chain.get(link["txid"])
            root, noted = bytes.fromhex(link["root"]), bytes.fromhex(link["noted"])
            shared = bytes.fromhex(link["shared"])
            if not len(root) == len(noted) == len(shared) == 32:
                raise FalseProof("a step is malformed")
            commit = commitment(line, step, commit, root, noted)
            if not _owned(link["owns"], seal, bytes.fromhex(link["image"]), commit):
                raise FalseProof(f"step {step + 1} does not belong to its seal")
            if tx is None or link["image"] not in tx.images:
                raise FalseProof(f"step {step + 1} is not on the chain, or lost to another copy")
            created = output_key(shared, 0, curve.add(line, curve.base(step_key(commit))))
            if tx.outputs[0] != created.hex():
                raise FalseProof(f"the chain does not confirm the content of step {step + 1}")
            if "note" in link:
                if note_hash(bytes.fromhex(link["salt"]), link["note"]) != noted:
                    raise FalseProof(f"the note of step {step + 1} is false")
                notes[str(step + 1)] = link["note"]
            seals.append(created)
            step += 1
            confirmations = min(confirmations, tx.confirmations)
            time_of_last = tx.time
        image = bytes.fromhex(proof["image"])
        if not _owned(proof["owns"], seals[0], image, _context(body)):
            raise FalseProof("it does not hold the next seal")

        spent = self._nodes.spent([image.hex()])[0]
        if spent or (known and step < known["step"]):
            verdict = "stale"
        elif not agrees:
            verdict = "unconnected"
        elif confirmations < self._settled:
            verdict = "unsettled"
        else:
            verdict = "latest"
        del book["asked"][challenge]
        if verdict == "latest":
            book["met"][name] = {
                "step": step, "commit": commit.hex(), "seals": [s.hex() for s in seals],
                "seen": int(time.time()),
            }
        self._save(book)
        return {
            "verdict": verdict, "meaning": _MEANING[verdict], "line": name, "step": step,
            "first_meeting": known is None, "says": proof["say"], "notes": notes,
            "last_step_at": _date(time_of_last) if time_of_last else None,
            "confirmations": confirmations,
        }


_MEANING = {
    "latest": "No version of this agent has gone further, and it still has the past you know.",
    "stale": "A later version of this agent exists. This one may have forgotten what you agreed.",
    "unconnected": "You know this line from earlier, and the proof does not reach back to that step. "
    "Challenge it again and name the line.",
    "unsettled": "Its last step could still lose to another copy. Challenge it again later.",
}

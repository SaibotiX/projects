"""The agent's line: a chain of steps, each of which spends the seal the step before left open.

A line has n seals at birth. Step k spends seal k and creates seal k + n, whose key hides the
commitment of step k. Every copy of the agent that stands at step k must spend the same seal k, and
the Monero network accepts one spend of it."""

import contextlib
import fcntl
import json
import os
import secrets
import time
from collections.abc import Iterator
from pathlib import Path

from . import curve, memory
from .monero import UNLOCK_BLOCKS, Built, Nodes, Wallets, address, output_key, output_secret, to_xmr

_TYPICAL_BYTES = 1600  # weight of a transaction with one input and two outputs


class LineError(Exception):
    pass


def birth_key(line: bytes, lane: int) -> int:
    return curve.hash_to_scalar(b"onlyme lane", line, bytes([lane]))


def birth_commitment(line: bytes, seals: list[bytes]) -> bytes:
    return curve.keccak(b"onlyme birth", line, *seals)


def note_hash(salt: bytes, note: str) -> bytes:
    return curve.keccak(b"onlyme note", salt, note.encode())


def commitment(line: bytes, step: int, before: bytes, root: bytes, noted: bytes) -> bytes:
    return curve.keccak(b"onlyme step", line, step.to_bytes(8, "little"), before, root, noted)


def step_key(commit: bytes) -> int:
    return curve.hash_to_scalar(b"onlyme key", commit)


class Line:
    def __init__(self, home: Path, folder: Path, nodes: Nodes, wallets: Wallets, settled: int):
        self._home, self._folder = home, folder
        self._nodes, self._wallets, self._settled = nodes, wallets, settled
        self._path = home / "line.json"

    # The record. It is written before anything is sent, so a crash never forgets a spend.

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        self._home.mkdir(parents=True, exist_ok=True)
        with (self._home / "lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def load(self) -> dict:
        try:
            return json.loads(self._path.read_text())
        except FileNotFoundError:
            raise LineError("this agent has no line yet: call begin") from None

    def _save(self, record: dict) -> None:
        fresh = self._path.with_suffix(".new")
        fresh.touch(0o600)
        with fresh.open("w") as stream:
            json.dump(record, stream, indent=1)
            stream.flush()
            os.fsync(stream.fileno())
        fresh.replace(self._path)

    # Birth

    def begin(self, lanes: int) -> dict:
        with self._locked():
            if not self._path.exists():
                if not 2 <= lanes <= 15:
                    raise LineError("lanes must be from 2 to 15")
                spend = curve.random_scalar()
                self._save({
                    "network": self._nodes.network(),
                    "spend": curve.scalar_bytes(spend).hex(),
                    "view": curve.scalar_bytes(
                        curve.hash_to_scalar(curve.scalar_bytes(spend))
                    ).hex(),
                    "line": curve.base(spend).hex(),
                    "since": max(self._nodes.height() - UNLOCK_BLOCKS, 0),
                    "lanes": lanes,
                    "seals": [],
                    "steps": [],
                })
            record = self.load()
            if record["seals"]:
                return {"state": "already begun", "next": "call wake"}
            return self._give_birth(record)

    def _give_birth(self, record: dict) -> dict:
        spend, view = _number(record["spend"]), _number(record["view"])
        line, lanes = bytes.fromhex(record["line"]), record["lanes"]
        total, ready, blocks = self._wallets.balance(view, spend, record["since"])
        fee = self._nodes.fee_per_byte() * _TYPICAL_BYTES
        least = 2 * lanes * fee
        if ready < least or ready < total:
            return {
                "state": "waiting for money",
                "pay_to": address(record["network"], line, curve.base(view)),
                "received_xmr": to_xmr(total),
                "blocks_until_usable": blocks,
                "least_xmr": to_xmr(least),
                "each_claim_costs_about_xmr": to_xmr(fee),
                "next": "have your human pay the address once, then call begin again",
            }
        keys = [birth_key(line, lane) for lane in range(lanes)]
        publics = [curve.add(line, curve.base(key)) for key in keys]
        built = self._wallets.split(view, spend, record["since"], publics)
        for key, public, amount in zip(keys, publics, built.amounts, strict=True):
            index = next(
                i for i, output in enumerate(built.outputs)
                if output == output_key(built.shared, i, public).hex()
            )
            record["seals"].append(_seal(built, index, spend + key, amount))
        record["birth"] = {"txid": built.txid, "blob": built.blob, "fee": built.fee}
        self._save(record)
        return {
            "state": "being born",
            "line": record["line"],
            "sending": self._nodes.send(built.blob),
            "next": f"call wake; the first claim is possible after {UNLOCK_BLOCKS} blocks",
        }

    # Standing

    def _standing(self, record: dict) -> dict:
        """Where this copy stands: being born, racing, latest or stale."""
        if not record["seals"]:
            raise LineError("the line is not born yet: call begin")
        steps = record["steps"]
        last = steps[-1] if steps else record["birth"]
        seen = self._nodes.transactions([last["txid"]]).get(last["txid"])
        lost = {"standing": "stale", "lost_last": True, "confirmations": 0}
        if seen is None and self._nodes.send(last["blob"]) == "double spend":
            return lost
        confirmations = seen.confirmations if seen else 0
        if not confirmations and steps:
            if self._nodes.spent([_image(record, len(steps) - 1)])[0] == 1:
                again = self._nodes.transactions([last["txid"]]).get(last["txid"])
                if again is None or not again.confirmations:
                    return lost
                confirmations = again.confirmations
        ahead = range(len(steps), len(record["seals"]))
        newer = self._nodes.spent([_image(record, k) for k in ahead])
        if newer[0]:
            return {
                "standing": "stale", "lost_last": False, "confirmations": confirmations,
                "newer_steps_at_least": next((i for i, s in enumerate(newer) if not s), len(newer)),
            }
        if confirmations >= self._settled:
            standing = "latest"
        else:
            standing = "racing" if steps else "being born"
        return {"standing": standing, "lost_last": False, "confirmations": confirmations}

    def wake(self) -> dict:
        with self._locked():
            record = self.load()
            found = self._standing(record)
        steps = record["steps"]
        standing, lost = found["standing"], found.pop("lost_last")
        answer = found | {
            "line": record["line"],
            "step": len(steps),
            "confirmations_needed": self._settled,
        }
        if steps:
            files = memory.scan(self._folder)
            answer["last_claim"] = steps[-1]["note"]
            answer["memory_is_as_sealed"] = files == steps[-1]["files"]
            if not answer["memory_is_as_sealed"]:
                answer["memory_differences"] = memory.differences(steps[-1]["files"], files)
        if standing == "stale":
            passed = len(steps) - 1 if lost and steps else len(steps)
            if passed or not lost:
                source = record["seals"][passed]["txid"]
                origin = self._nodes.transactions([source]).get(source)
                when = origin and origin.height and self._nodes.when_spent(
                    _image(record, passed), origin.height, 20
                )
                answer["overtaken_at"] = _date(when) if when else "not found in 20 seconds"
        else:
            blocks = self._blocks_until_open(record)
            answer["next_claim_possible_in_blocks"] = blocks
            fee = (steps[-1] if steps else {}).get("fee") or (
                self._nodes.fee_per_byte() * _TYPICAL_BYTES
            )
            waiting = record["seals"][len(steps) :]
            answer["claims_left_about"] = sum(seal["amount"] // fee for seal in waiting)
        answer["advice"] = _advice(standing, lost, steps)
        return answer

    def _blocks_until_open(self, record: dict) -> int:
        source = record["seals"][len(record["steps"])]["txid"]
        seen = self._nodes.transactions([source]).get(source)
        return max(0, UNLOCK_BLOCKS - (seen.confirmations if seen else 0))

    # Steps

    def claim(self, note: str) -> dict:
        if not note.strip():
            raise LineError("say in the note what you claim")
        with self._locked():
            record = self.load()
            found = self._standing(record)
            if found["standing"] == "stale":
                raise LineError("another copy of you has moved on: do NOT act; call wake")
            if not found["confirmations"]:
                raise LineError("your last step is not in a block yet: wait, then call wake")
            blocks = self._blocks_until_open(record)
            if blocks:
                raise LineError(f"every seal is resting: claim again in {blocks} blocks")
            sent = self._step(record, note)
        return {
            "standing": "stale" if sent == "double spend" else "racing",
            "step": len(record["steps"]),
            "sending": sent,
            "txid": record["steps"][-1]["txid"],
            "next": "do NOT act yet: call wake until the standing is latest",
        }

    def _step(self, record: dict, note: str) -> str:
        spend, view = _number(record["spend"]), _number(record["view"])
        line, k = bytes.fromhex(record["line"]), len(record["steps"])
        seal = record["seals"][k]
        files, salt = memory.scan(self._folder), secrets.token_bytes(32)
        root = memory.root(files)
        before = self.commit_before(record, k)
        commit = commitment(line, k, before, root, note_hash(salt, note))
        key = step_key(commit)
        height = self._nodes.transactions([seal["txid"]])[seal["txid"]].height
        built = self._wallets.move(
            view, _number(seal["spend"]), height, _image(record, k),
            curve.add(line, curve.base(key)),
        )
        if built.images != [_image(record, k)]:
            raise LineError("the wallet spent something else than the seal")
        record["seals"].append(_seal(built, 0, spend + key, built.amounts[0]))
        record["steps"].append({
            "note": note, "salt": salt.hex(), "root": root.hex(), "files": files,
            "commit": commit.hex(), "shared": built.shared.hex(), "txid": built.txid,
            "blob": built.blob, "fee": built.fee, "claimed_at": int(time.time()),
        })
        self._save(record)
        return self._nodes.send(built.blob)

    @staticmethod
    def commit_before(record: dict, step: int) -> bytes:
        if step:
            return bytes.fromhex(record["steps"][step - 1]["commit"])
        first = [bytes.fromhex(seal["key"]) for seal in record["seals"][: record["lanes"]]]
        return birth_commitment(bytes.fromhex(record["line"]), first)

    def history(self, last: int) -> dict:
        steps = self.load()["steps"]
        first = max(0, len(steps) - last)
        return {"steps": [
            {"step": number, "claimed_at": _date(step["claimed_at"]), "note": step["note"],
             "files": len(step["files"]), "txid": step["txid"]}
            for number, step in enumerate(steps[first:], first + 1)
        ]}


def _advice(standing: str, lost: bool, steps: list) -> str:
    if standing == "latest":
        return "No copy of you has gone further. " + (
            "Your last claim is yours alone." if steps else "You can make your first claim."
        )
    if standing == "stale":
        start = "Your last claim LOST to another copy of you: do not do what it says. " if lost else ""
        return start + (
            "You are an old version or a copy that was overtaken. Your memory lacks what the newer "
            "one did. Do nothing irreversible; tell your human, fetch the newer memory and its "
            "onlyme home, or begin a new line in an empty home as a separate agent."
        )
    return "Wait: another copy could still win. Call wake again after the next blocks."


def _seal(built: Built, index: int, spend: int, amount: int) -> dict:
    secret = output_secret(built.shared, index, spend)
    key = curve.base(secret).hex()
    if key != built.outputs[index]:
        raise LineError("the wallet built an output this line cannot open")
    return {
        "key": key, "secret": curve.scalar_bytes(secret).hex(), "amount": amount,
        "spend": curve.scalar_bytes(spend).hex(), "txid": built.txid, "index": index,
    }


def _number(text: str) -> int:
    return int.from_bytes(bytes.fromhex(text), "little")


def _image(record: dict, step: int) -> str:
    return curve.key_image(_number(record["seals"][step]["secret"])).hex()


def _date(seconds: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))

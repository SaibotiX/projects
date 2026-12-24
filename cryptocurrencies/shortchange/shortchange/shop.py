"""The shop under test, reached through the small command its author supplies."""
import json
import os
import subprocess
import time
from dataclasses import dataclass, field

from .monero import decode_address
from .rpc import TillError

CALL_TIMEOUT = 30


@dataclass
class Invoice:
    id: str
    address: str
    amount: int
    paid: bool = False
    credited: int | None = None
    accepted: str | None = None         # the first step at which the shop said it was paid


@dataclass
class Shop:
    command: list[str]
    cwd: str
    settle_seconds: float
    env: dict[str, str] = field(default_factory=dict)

    def _ask(self, question: dict) -> dict:
        try:
            done = subprocess.run(self.command, input=json.dumps(question), capture_output=True,
                                  text=True, cwd=self.cwd, env={**os.environ, **self.env},
                                  timeout=CALL_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise TillError(f"the shop command gave no answer to {question} in "
                            f"{CALL_TIMEOUT} seconds") from None
        except OSError as error:
            raise TillError(f"the shop command cannot be started: {error}") from None
        if done.returncode:
            raise TillError(f"the shop command failed on {question} with code {done.returncode}: "
                            f"{done.stderr[-1500:]}")
        try:
            answer = json.loads(done.stdout)
        except ValueError:
            answer = None
        if not isinstance(answer, dict):
            raise TillError(f"the shop command must print one JSON object; for {question} it "
                            f"printed {done.stdout[:500]!r}")
        return answer

    def invoice(self, amount: int) -> Invoice:
        answer = self._ask({"op": "invoice", "amount": str(amount)})
        if not {"id", "address"} <= answer.keys():
            raise TillError(f"an invoice needs id and address, the shop answered {answer}")
        try:
            decode_address(answer["address"])
        except (ValueError, TypeError) as error:
            raise TillError(f"invoice address {answer['address']!r}: {error}") from None
        return Invoice(str(answer["id"]), answer["address"], amount)

    def check(self, invoice: Invoice, step: str) -> None:
        """Ask until the shop says paid or its settling time is over."""
        deadline = time.monotonic() + self.settle_seconds
        while True:
            answer = self._ask({"op": "status", "id": invoice.id})
            if not isinstance(answer.get("paid"), bool):
                raise TillError(f"a status needs paid as true or false, the shop said {answer}")
            invoice.paid = answer["paid"]
            try:
                invoice.credited = int(answer["credited"]) if "credited" in answer else None
            except (TypeError, ValueError):
                raise TillError(f"credited must be atomic units, the shop said {answer}") from None
            if invoice.paid or time.monotonic() >= deadline:
                break
            time.sleep(0.5)
        if invoice.paid and invoice.accepted is None:
            invoice.accepted = step

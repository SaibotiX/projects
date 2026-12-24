"""JSON-RPC to monerod and monero-wallet-rpc, and nothing else of Monero."""

import http.client
import json
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation

PICO = 10**12


class MoneroError(Exception):
    pass


def to_pico(xmr: object) -> int:
    try:
        pico = Decimal(str(xmr)) * PICO
        if pico != int(pico) or pico <= 0:
            raise ValueError
    except (InvalidOperation, ValueError, OverflowError):
        raise ValueError(f"not an amount of Monero: {xmr!r}") from None
    return int(pico)


class Rpc:
    def __init__(self, port: int):
        self._url = f"http://127.0.0.1:{port}/json_rpc"
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open

    def call(self, method: str, **params) -> dict:
        body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": method, "params": params})
        request = urllib.request.Request(
            self._url, body.encode(), {"Content-Type": "application/json"}
        )
        try:
            with self._open(request, timeout=120) as response:
                answer = json.load(response)
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as error:
            raise MoneroError(f"{method}: no answer ({error})") from error
        if "error" in answer:
            raise MoneroError(f"{method}: {answer['error'].get('message', answer['error'])}")
        return answer["result"]

"""JSON-RPC to monerod. Every answer is treated as a claim to check, never as a fact."""
import json
import time
import urllib.error
import urllib.request


class NodeError(RuntimeError):
    pass


class Node:
    def __init__(self, url: str, timeout: float = 30):
        self.url, self.timeout = url.rstrip("/"), timeout

    def _post(self, path: str, body: dict) -> dict:
        request = urllib.request.Request(self.url + path, json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
        for attempt in range(3):  # public nodes drop connections under load
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    return json.loads(response.read())
            except (urllib.error.URLError, OSError, ValueError) as error:
                if attempt == 2:
                    raise NodeError(f"{self.url}{path}: {error}") from None
                time.sleep(1 + attempt)

    def call(self, method: str, **params) -> dict:
        answer = self._post("/json_rpc", {"jsonrpc": "2.0", "id": 0, "method": method,
                                          "params": params})
        if "error" in answer:
            raise NodeError(f"{self.url} {method}: {answer['error'].get('message')}")
        result = answer.get("result") or {}
        if result.get("status", "OK") != "OK":
            raise NodeError(f"{self.url} {method}: {result.get('status')}")
        return result

    def height(self) -> int:
        """Number of blocks the node claims to have; the top block is height - 1."""
        return int(self.call("get_block_count")["count"])

    def block_blob(self, height: int) -> bytes:
        return bytes.fromhex(self.call("get_block", height=height)["blob"])

    def headers(self, start: int, end: int) -> list[dict]:
        """Claimed headers for heights start..end inclusive, at most 1000 per request."""
        out = []
        while start <= end:
            stop = min(end, start + 999)
            out += self.call("get_block_headers_range", start_height=start,
                             end_height=stop)["headers"]
            start = stop + 1
        return out

    def transaction(self, txid: str) -> dict:
        """The transaction blob(s) and the height the node claims it is mined at."""
        answer = self._post("/get_transactions", {"txs_hashes": [txid], "decode_as_json": False,
                                                  "prune": False})
        if answer.get("status") != "OK":
            raise NodeError(f"{self.url} get_transactions: {answer.get('status')}")
        txs = answer.get("txs") or []
        if not txs:
            raise NodeError(f"{self.url} does not know transaction {txid}")
        return txs[0]

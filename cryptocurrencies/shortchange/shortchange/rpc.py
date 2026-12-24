"""JSON-RPC to the node and the wallets."""
import json
import urllib.request


class TillError(Exception):
    """Something the calling agent must know about; its text is sent back as it is."""


def _post(url: str, body: dict) -> dict:
    request = urllib.request.Request(url, json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as reply:
        return json.load(reply)


class Rpc:
    def __init__(self, port: int):
        self.url = f"http://127.0.0.1:{port}"

    def __call__(self, method: str, **params) -> dict:
        reply = _post(self.url + "/json_rpc",
                      {"jsonrpc": "2.0", "id": "0", "method": method, "params": params})
        if "error" in reply:
            raise TillError(f"{method}: {reply['error'].get('message')}")
        result = reply["result"]
        if result.get("status", "OK") != "OK":
            raise TillError(f"{method}: {result['status']}")
        return result

    def path(self, name: str, **params) -> dict:
        reply = _post(f"{self.url}/{name}", params)
        if reply.get("status") != "OK":
            raise TillError(f"{name}: {reply.get('reason') or reply.get('status')}")
        return reply

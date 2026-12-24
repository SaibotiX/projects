"""JSON-RPC over one kept connection, with the digest login of monero-wallet-rpc."""
import hashlib
import http.client
import json
import os
import re
from urllib.parse import urlsplit

from .units import PlanError


class RpcError(PlanError):
    def __init__(self, method: str, error: dict):
        super().__init__(f"{method}: {error.get('message')}")
        self.code = error.get("code")


class Rpc:
    def __init__(self, url: str, login: str = ""):
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise PlanError(f"{url!r} is not an http address")
        kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        self.connection = kind(parts.hostname, parts.port, timeout=180)
        self.login = login

    def _post(self, body: bytes, headers: dict):
        self.connection.request("POST", "/json_rpc", body,
                                {"Content-Type": "application/json"} | headers)
        reply = self.connection.getresponse()
        return reply, reply.read()

    def _answer(self, challenge: str) -> dict:
        given = dict(re.findall(r'(\w+)="?([^",]+)"?', challenge))
        user, _, password = self.login.partition(":")
        md5 = lambda text: hashlib.md5(text.encode()).hexdigest()
        cnonce, count = os.urandom(8).hex(), "00000001"
        proof = md5(":".join((md5(f"{user}:{given['realm']}:{password}"), given["nonce"], count,
                              cnonce, "auth", md5("POST:/json_rpc"))))
        return {"Authorization": f'Digest username="{user}", realm="{given["realm"]}", '
                f'nonce="{given["nonce"]}", uri="/json_rpc", algorithm=MD5, qop=auth, '
                f'nc={count}, cnonce="{cnonce}", response="{proof}"'}

    def __call__(self, method: str, **params) -> dict:
        body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": method,
                           "params": params}).encode()
        try:
            reply, data = self._post(body, {})
            if reply.status == 401 and self.login:
                reply, data = self._post(body, self._answer(reply.getheader("WWW-Authenticate")))
        except http.client.HTTPException as error:
            self.connection.close()
            raise PlanError(f"{method}: connection failed: {error!r}") from None
        except OSError:
            self.connection.close()
            raise
        if reply.status != 200:
            raise PlanError(f"{method}: HTTP status {reply.status}")
        answer = json.loads(data)
        if "error" in answer:
            raise RpcError(method, answer["error"])
        return answer["result"]

"""Monero: the wallet of the porter, behind the RPC program that comes with Monero."""

import hashlib
import http.client
import json
import re
import secrets

UNIT = 10**12


class MoneyError(Exception):
    pass


class Wallet:
    """monero-wallet-rpc with a password. Its challenge is tied to the connection, so both requests of the
    handshake use one."""

    def __init__(self, port, login):
        self._port, (self._user, self._password) = port, login

    def __call__(self, method, **params):
        body = json.dumps({"jsonrpc": "2.0", "id": 0, "method": method, "params": params})
        link = http.client.HTTPConnection("127.0.0.1", self._port, timeout=180)
        try:
            headers = {"Content-Type": "application/json"}
            link.request("POST", "/json_rpc", body, headers)
            answer = link.getresponse()
            data = answer.read()
            if answer.status == 401:
                headers["Authorization"] = self._answer(answer.getheader("WWW-Authenticate"))
                link.request("POST", "/json_rpc", body, headers)
                data = link.getresponse().read()
            result = json.loads(data)
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise MoneyError(f"the wallet does not answer: {error}") from error
        finally:
            link.close()
        if "result" not in result:
            raise MoneyError(result.get("error", {}).get("message", "the wallet refused"))
        return result["result"]

    def _answer(self, challenge):
        asked = dict(re.findall(r'(\w+)="?([^",]+)"?', challenge))

        def md5(*parts):
            return hashlib.md5(":".join(parts).encode()).hexdigest()
        mine, count = secrets.token_hex(8), "00000001"
        proof = md5(md5(self._user, asked["realm"], self._password), asked["nonce"], count, mine, "auth",
                    md5("POST", "/json_rpc"))
        return (f'Digest username="{self._user}", realm="{asked["realm"]}", nonce="{asked["nonce"]}", uri="/json_rpc", '
                f'algorithm=MD5, qop=auth, nc={count}, cnonce="{mine}", response="{proof}"')


def coins(amount):
    return f"{amount / UNIT:.12f}".rstrip("0").rstrip(".")

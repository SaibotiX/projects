"""Talks to monerod and monero-wallet-rpc, on this machine only."""

import hashlib
import http.client
import json
import re
import secrets

PICO = 10**12


class MoneroError(Exception):
    pass


def _md5(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()


def _digest(challenge: str, login: str, path: str) -> str:
    asked = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
    user, _, password = login.partition(":")
    once = secrets.token_hex(8)
    secret = _md5(f"{user}:{asked['realm']}:{password}")
    reply = _md5(f"{secret}:{asked['nonce']}:00000001:{once}:auth:{_md5('POST:' + path)}")
    return (
        f'Digest username="{user}", realm="{asked["realm"]}", nonce="{asked["nonce"]}", '
        f'uri="{path}", algorithm=MD5, qop=auth, nc=00000001, cnonce="{once}", response="{reply}"'
    )


class Rpc:
    def __init__(self, port: int, login: str | None = None):
        self.port, self.login = port, login

    def call(self, method: str, **params) -> dict:
        body = json.dumps({"jsonrpc": "2.0", "id": "0", "method": method, "params": params})
        headers = {"Content-Type": "application/json"}
        # The wallet ties its nonce to one connection, so the answer goes over the same one.
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=180)
        try:
            link.request("POST", "/json_rpc", body, headers)
            answer = link.getresponse()
            content = answer.read()
            if answer.status == 401 and self.login:
                proof = _digest(answer.getheader("WWW-Authenticate", ""), self.login, "/json_rpc")
                link.request("POST", "/json_rpc", body, headers | {"Authorization": proof})
                answer = link.getresponse()
                content = answer.read()
            if answer.status != 200:
                raise MoneroError(f"{method}: HTTP {answer.status}")
            result = json.loads(content)
        except (OSError, http.client.HTTPException, ValueError, KeyError) as error:
            raise MoneroError(f"{method}: no answer ({error})") from error
        finally:
            link.close()
        if "error" in result:
            raise MoneroError(f"{method}: {result['error'].get('message')}")
        return result["result"]

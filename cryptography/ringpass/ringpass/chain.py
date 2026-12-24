"""What ringpass reads from a Monero daemon: the chain tip and buckets of outputs."""
import hashlib
import http.client
import json
import re
import secrets
from dataclasses import dataclass
from urllib.parse import urlsplit

from .group import is_member

# Buckets this deep no longer change in a reorganisation: Monero locks outputs for 10 blocks too.
SETTLED = 10


class ChainError(RuntimeError):
    pass


@dataclass(frozen=True)
class Bucket:
    number: int
    ring: list        # [(output key, amount commitment)] of the usable outputs
    oldest: int       # height of the first output
    newest: int       # height of the last output
    transactions: list


def _digest(challenge, login, path):
    """The Authorization header (RFC 7616, MD5, qop=auth) that answers Monero's challenge."""
    fields = dict(re.findall(r'(\w+)="?([^",]+)"?', challenge))
    user, _, password = login.partition(":")
    realm, nonce, once = fields["realm"], fields["nonce"], secrets.token_hex(8)

    def md5(*parts):
        return hashlib.md5(":".join(parts).encode()).hexdigest()

    answer = md5(md5(user, realm, password), nonce, "00000001", once, "auth", md5("POST", path))
    return (f'Digest username="{user}", realm="{realm}", nonce="{nonce}", uri="{path}", '
            f'algorithm=MD5, qop=auth, nc=00000001, cnonce="{once}", response="{answer}"')


def post(url, body, login=None, timeout=30):
    """POST JSON. The login answers on the same connection: Monero ties its challenge to it."""
    parts, data = urlsplit(url), json.dumps(body).encode()
    kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    link = kind(parts.hostname, parts.port, timeout=timeout)
    headers = {"Content-Type": "application/json"}
    try:
        link.request("POST", parts.path, data, headers)
        answer = link.getresponse()
        text = answer.read()
        if answer.status == 401 and login:
            headers["Authorization"] = _digest(answer.getheader("WWW-Authenticate"), login,
                                               parts.path)
            link.request("POST", parts.path, data, headers)
            answer = link.getresponse()
            text = answer.read()
        if answer.status != 200:
            raise ChainError(f"{url} answered {answer.status} {answer.reason}")
        return json.loads(text)
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise ChainError(f"{url} did not answer: {error}") from error
    finally:
        link.close()


class Chain:
    def __init__(self, url):
        self.url = url.rstrip("/")

    def _call(self, path, body):
        answer = post(f"{self.url}/{path}", body)
        if answer.get("status") != "OK":
            raise ChainError(f"daemon refused {path}: {answer.get('status')}")
        return answer

    def tip(self):
        return self._call("get_height", {})["height"] - 1

    def _method(self, method, **params):
        body = {"jsonrpc": "2.0", "id": "0", "method": method, "params": params}
        answer = post(f"{self.url}/json_rpc", body)
        if "result" not in answer:
            raise ChainError(f"daemon refused {method}: {answer.get('error')}")
        return answer["result"]

    def fee_per_byte(self):
        return self._method("get_fee_estimate")["fee"]

    def outputs_up_to(self, height):
        """How many outputs with hidden or reward amounts exist at this height."""
        answer = self._method("get_output_distribution", amounts=[0], from_height=height,
                              to_height=height, cumulative=True, binary=False)
        return answer["distributions"][0]["distribution"][-1]

    def bucket(self, number, size):
        """Outputs number*size up to (number+1)*size, the same for everybody who asks.

        Outputs whose key or commitment lies outside the prime-order subgroup are left out: the
        network accepts them, so one could otherwise make a whole bucket unusable.
        """
        wanted = [{"amount": 0, "index": i} for i in range(number * size, (number + 1) * size)]
        outs = self._call("get_outs", {"outputs": wanted, "get_txid": True})["outs"]
        if len(outs) != size:
            raise ChainError("the daemon returned an incomplete bucket")
        ring = [(bytes.fromhex(out["key"]), bytes.fromhex(out["mask"])) for out in outs]
        heights = [out["height"] for out in outs]
        return Bucket(number, [pair for pair in ring if all(map(is_member, pair))],
                      min(heights), max(heights), [out["txid"] for out in outs])

    def transactions(self, ids):
        found = {}
        ids = sorted(set(ids))
        for start in range(0, len(ids), 100):  # the limit of a restricted daemon
            batch = ids[start:start + 100]
            answer = self._call("get_transactions", {"txs_hashes": batch, "decode_as_json": True})
            for tx in answer.get("txs", []):
                found[tx["tx_hash"]] = json.loads(tx["as_json"])
        if len(found) != len(ids):
            raise ChainError("the daemon does not know every transaction of the bucket")
        return found

    def crowd(self, bucket):
        """Outputs whose amount is hidden. A block reward is public, so it hides nobody."""
        known = self.transactions(bucket.transactions)
        return sum("gen" not in known[i]["vin"][0] for i in bucket.transactions)

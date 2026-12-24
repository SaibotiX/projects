"""Looks into purses with their view keys, through nothing but a Monero node."""

import functools
import http.client
import json

from . import curve

READY = 10  # blocks until the network lets a coin move on, about twenty minutes
UNIT = 10**12


class MoneyError(Exception):
    pass


def _post(where, path, body, timeout=120):
    link = http.client.HTTPConnection(*where, timeout=timeout)
    try:
        link.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        return json.loads(link.getresponse().read())
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise MoneyError(f"{where[0]}:{where[1]} does not answer: {error}") from error
    finally:
        link.close()


def call(where, method, **params):
    answer = _post(where, "/json_rpc", {"jsonrpc": "2.0", "id": 0, "method": method, "params": params})
    if "result" not in answer:
        raise MoneyError(f"{method}: {answer.get('error', {}).get('message', answer)}")
    return answer["result"]


def amount(units):
    whole, part = divmod(units, UNIT)
    return f"{whole}.{part:012d}".rstrip("0").rstrip(".") if part else str(whole)


class Purses:
    """What a node knows about purses. It is asked for whole blocks, so it does not learn which matter."""

    def __init__(self, node):
        self._node = node
        self.network = call(node, "get_info")["nettype"]

    def height(self):
        return call(self._node, "get_block_count")["count"]

    def block(self, height):
        """[(transaction keys, outputs)] of the payments in a block."""
        hashes = call(self._node, "get_block", height=height).get("tx_hashes", [])
        payments = []
        for at in range(0, len(hashes), 50):
            answer = _post(self._node, "/get_transactions", {"txs_hashes": hashes[at:at + 50], "decode_as_json": True})
            if len(answer.get("txs", [])) != len(hashes[at:at + 50]):
                raise MoneyError("the node left out payments")
            for item in answer["txs"]:
                body = json.loads(item["as_json"])
                if body["unlock_time"] == 0 and body["version"] == 2:  # a coin locked for years is no gift
                    payments.append((_transaction_keys(bytes(body["extra"])), list(zip(
                        body["vout"], body["rct_signatures"]["ecdhInfo"], body["rct_signatures"]["outPk"]))))
        return payments

    def find(self, payments, height, view, spend_public):
        """The coins among them that belong to a purse: {key, amount, height, offset}."""
        found = []
        for transaction_keys, outputs in payments:
            for at, key in enumerate(transaction_keys):
                # Beyond the first key they are one for each output.
                for index in range(len(outputs)) if at == 0 else [at - 1]:
                    if index >= len(outputs):
                        break
                    coin = _coin(key, index, outputs[index], view, spend_public)
                    if coin:
                        found.append({**coin, "height": height})
        return found

    def spent(self, images):
        """For each key image: has the coin been moved, by whichever side?"""
        if not images:
            return []
        answer = _post(self._node, "/is_key_image_spent", {"key_images": [image.hex() for image in images]})
        if "spent_status" not in answer:
            raise MoneyError("the node does not say which coins are spent")
        return [status != 0 for status in answer["spent_status"]]


@functools.lru_cache(64)
def _shared(view, key):
    try:
        return curve.encode(curve.mul(8 * view, curve.decode(key)))
    except ValueError:
        return None


def _coin(key, index, output, view, spend_public):
    out, sealed, commitment = output
    shared = _shared(view, key)
    target = out["target"].get("tagged_key")
    if not shared or not target:
        return None
    place = bytes([index]) if index < 128 else bytes([index & 127 | 128, index >> 7])
    if curve.keccak256(b"view_tag" + shared + place)[:1].hex() != target["view_tag"]:
        return None
    offset = _scalar(shared + place)
    if curve.encode(curve.add(curve.mul(offset, curve.G), curve.decode(spend_public))).hex() != target["key"]:
        return None
    secret = offset.to_bytes(32, "little")
    mask = curve.keccak256(b"amount" + secret)[:8]
    units = int.from_bytes(bytes(a ^ b for a, b in zip(bytes.fromhex(sealed["amount"]), mask)), "little")
    # The amount is only the payer's word until it fits the commitment that the network checked.
    blinding = _scalar(b"commitment_mask" + secret)
    if curve.encode(curve.add(curve.mul(blinding, curve.G), curve.mul(units, curve.H))).hex() != commitment:
        return None
    return {"key": bytes.fromhex(target["key"]), "amount": units, "offset": offset}


def _scalar(data):
    return int.from_bytes(curve.keccak256(data), "little") % curve.L


def _transaction_keys(extra):
    """The public keys in a transaction's extra field: tag 1 is one, tag 4 a list, one per output."""
    found, at = [], 0
    while at < len(extra):
        tag = extra[at]
        if tag == 1:
            found.append(extra[at + 1:at + 33])
            at += 33
        elif tag == 4 and at + 1 < len(extra):
            count = extra[at + 1]
            found += [extra[at + 2 + 32 * i:at + 34 + 32 * i] for i in range(count)]
            at += 2 + 32 * count
        elif tag == 2:
            at += 2 + extra[at + 1]
        else:
            break
    return found

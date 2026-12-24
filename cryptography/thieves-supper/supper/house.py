"""The house: a private Monero chain, a jar of worthless coins, and one wallet that holds the stakes.

Each supper has an account of its own in that wallet, and each chair an address in that account.
"""

import http.client
import json
import subprocess
import threading
import time
from pathlib import Path

NODE, PEERS, WALLET = 28401, 28402, 28403
FEE_FLOAT = 5 * 10**10  # the jar pays the network fee, so that players get out all they put in
LOCK_BLOCKS = 10
BLOCKS_PER_CALL = 10  # a busy machine needs seconds for each, and _post waits 120 for an answer


class HouseError(Exception):
    pass


def _post(port, path, body):
    link = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    try:
        link.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        return json.loads(link.getresponse().read())
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise HouseError(f"port {port} does not answer: {error}") from error
    finally:
        link.close()


def _call(port, method, **params):
    answer = _post(port, "/json_rpc", {"jsonrpc": "2.0", "id": 0, "method": method, "params": params})
    if "result" not in answer:
        raise HouseError(f"{method}: {answer.get('error', {}).get('message', answer)}")
    return answer["result"]


_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_SIZES = (0, 2, 3, 5, 6, 7, 9, 10, 11)


def write_address(keys, keccak256):
    """The usual text of a Monero address, from its two public keys. A private chain uses prefix 18."""
    data = bytes([18]) + keys
    data += keccak256(data)[:4]
    text = ""
    for at in range(0, len(data), 8):
        block = data[at:at + 8]
        number, part = int.from_bytes(block, "big"), ""
        for _ in range(_SIZES[len(block)]):
            number, digit = divmod(number, 58)
            part = _ALPHABET[digit] + part
        text += part
    return text


class House:
    def __init__(self, tools: Path, data: Path):
        self._tools, self._data = tools, data
        self._processes, self._wallet = [], threading.Lock()

    def open(self):
        for name in ("chain", "wallet"):
            (self._data / name).mkdir(parents=True, exist_ok=True)
        self._run("monerod", "--regtest", "--keep-fakechain", "--offline", "--fixed-difficulty", "1", "--data-dir",
                  self._data / "chain", "--no-zmq", "--non-interactive", "--log-level", "0",
                  "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", NODE,
                  "--p2p-bind-ip", "127.0.0.1", "--p2p-bind-port", PEERS)
        self._wait(lambda: _call(NODE, "get_block_count"))
        self._run("monero-wallet-rpc", "--daemon-address", f"127.0.0.1:{NODE}", "--trusted-daemon",
                  "--rpc-bind-ip", "127.0.0.1", "--rpc-bind-port", WALLET, "--disable-rpc-login",
                  "--wallet-dir", self._data / "wallet", "--log-level", "0",
                  "--log-file", self._data / "wallet.log", "--allow-mismatched-daemon-version")
        self._wait(lambda: _call(WALLET, "get_version"))
        name = {"filename": "house", "password": ""}
        if (self._data / "wallet" / "house.keys").exists():
            _call(WALLET, "open_wallet", **name)
        else:
            _call(WALLET, "create_wallet", language="English", **name)
        self._jar = _call(WALLET, "get_address", account_index=0)["address"]
        _call(WALLET, "refresh")
        if _call(WALLET, "get_balance", account_index=0)["unlocked_balance"] < 400 * 10**12:
            self._mine(90)

    def _run(self, program, *arguments):
        with open(self._data / f"{program}.out", "wb") as log:
            self._processes.append(subprocess.Popen(
                [str(self._tools / program), *map(str, arguments)],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True))

    def _wait(self, ready):
        until = time.monotonic() + 60
        while True:
            try:
                return ready()
            except HouseError as error:
                if self._processes[-1].poll() is not None or time.monotonic() > until:
                    raise HouseError(f"{Path(self._processes[-1].args[0]).name} did not start; is"
                                     f" another copy running? See {self._data}. ({error})") from None
                time.sleep(0.3)

    def close(self):
        if len(self._processes) > 1 and self._processes[1].poll() is None:
            try:
                _call(WALLET, "close_wallet")
            except HouseError as error:
                print(f"The wallet did not close by itself: {error}")
        for process in reversed(self._processes):
            process.terminate()
        for process in self._processes:
            try:
                process.wait(30)
            except subprocess.TimeoutExpired:
                process.kill()

    def _mine(self, blocks):
        for done in range(0, blocks, BLOCKS_PER_CALL):
            _call(NODE, "generateblocks", wallet_address=self._jar,
                  amount_of_blocks=min(BLOCKS_PER_CALL, blocks - done))
        _call(WALLET, "refresh")

    def _confirm(self, payment, deep=1):
        """Mine until the payment lies that many blocks deep. The node may leave a payment it has
        only just heard of out of the next block or two, so mining once is not enough."""
        for _ in range(60):
            self._mine(1)
            found = self._payment(payment)
            if "block_height" in found:
                if deep > 1:
                    self._mine(deep - 1)
                return found
            time.sleep(0.5)
        raise HouseError(f"payment {payment} did not get into a block")

    @staticmethod
    def _payment(payment):
        found = _post(NODE, "/get_transactions", {"txs_hashes": [payment], "decode_as_json": True})
        return found.get("txs", [{}])[0]

    def take_stakes(self, chairs, stake):
        """Pay one stake from the jar to the address of each chair. Returns the account."""
        with self._wallet:
            account = _call(WALLET, "create_account", label="supper")
            fresh = _call(WALLET, "create_address", account_index=account["account_index"], count=chairs)
            pay = [{"address": address, "amount": stake} for address in fresh["addresses"]]
            pay.append({"address": account["address"], "amount": FEE_FLOAT})
            sent = _call(WALLET, "transfer", destinations=pay, account_index=0)
            self._confirm(sent["tx_hash"], LOCK_BLOCKS)
            return account["account_index"]

    def pay_out(self, account, payments):
        """All payments of an evening in one transaction, as the browsers need it to find their own."""
        with self._wallet:
            pay = [{"address": address, "amount": amount} for address, amount in payments]
            sent = _call(WALLET, "transfer", destinations=pay, account_index=account)
            found = self._confirm(sent["tx_hash"])
        body = json.loads(found["as_json"])
        outputs = [{
            "key": out["target"]["tagged_key"]["key"], "amount": info["amount"], "commitment": sealed,
        } for out, info, sealed in zip(body["vout"], body["rct_signatures"]["ecdhInfo"],
                                       body["rct_signatures"]["outPk"])]
        return {"id": sent["tx_hash"], "height": found["block_height"],
                "key": self._public_key(bytes(body["extra"])), "outputs": outputs,
                "ring": len(body["vin"][0]["key"]["key_offsets"])}

    @staticmethod
    def _public_key(extra):
        if extra[0] != 1:
            raise HouseError("the wallet wrote a payment in a form this game cannot read")
        return extra[1:33].hex()

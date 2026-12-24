"""Three small shops to be cheated: python3 shops.py hasty|scanner|careful"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shortchange import monero  # noqa: E402
from shortchange.rpc import Rpc  # noqa: E402

node = Rpc(int(os.environ["SHORTCHANGE_NODE"].rsplit(":", 1)[1]))
wallet = Rpc(int(os.environ["SHORTCHANGE_WALLET"].rsplit(":", 1)[1]))


def hasty(index: int) -> int:
    """Asks the wallet, and takes whatever it lists, pool included."""
    found = wallet("get_transfers", **{"in": True, "pool": True}, subaddr_indices=[index],
                   account_index=0)
    return sum(t["amount"] for kind in found.values() for t in kind)


def careful(index: int) -> int:
    """Asks the wallet, and takes what is ten blocks deep and not locked."""
    found = wallet("get_transfers", **{"in": True}, subaddr_indices=[index], account_index=0)
    return sum(t["amount"] for t in found.get("in", [])
               if t["confirmations"] >= 10 and t["unlock_time"] == 0)


def scanner(index: int) -> int:
    """Reads the chain itself with the view key, and believes every decrypted amount."""
    view = monero.scalar(bytes.fromhex(wallet("query_key", key_type="view_key")["key"]))
    address = wallet("get_address", account_index=0, address_index=[index])["addresses"][0]
    spend = monero.decode_address(address["address"]).spend
    top, total = node("get_block_count")["count"], 0
    for height in range(max(1, top - 60), top - 9):
        hashes = node("get_block", height=height).get("tx_hashes", [])
        for entry in node.path("get_transactions", txs_hashes=hashes)["txs"] if hashes else []:
            tx = monero.Tx.parse(bytes.fromhex(entry["as_hex"]))
            main, more = tx.public_keys()
            for i, output in enumerate(tx.outputs):
                shared = monero.shared_scalar(view, more[i] if more else main, i)
                if monero.onetime_key(shared, spend) == output.key:
                    total += int.from_bytes(tx.amounts[i], "little") ^ monero.amount_pad(shared)
    return total


question = json.load(sys.stdin)
if question["op"] == "invoice":
    made = wallet("create_address", account_index=0)
    print(json.dumps({"id": f"{made['address_index']}:{question['amount']}",
                      "address": made["address"]}))
else:
    wallet("refresh")
    index, amount = map(int, question["id"].split(":"))
    credited = {"hasty": hasty, "careful": careful, "scanner": scanner}[sys.argv[1]](index)
    print(json.dumps({"paid": credited >= amount, "credited": str(credited)}))

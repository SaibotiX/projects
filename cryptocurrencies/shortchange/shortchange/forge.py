"""The crook's hand: real transactions, and tampered ones that the network still accepts.

A wallet makes the honest base transaction. The crook then changes what it wants and signs again
with its own keys; the range proof stays valid because it covers nothing but the commitments.
"""
from . import monero
from .monero import Spend, Tx
from .rpc import TillError
from .till import CROOK_COIN, Till


def draft(till: Till, coin: dict, address: str, amount: int) -> Tx:
    """A complete, unsent payment spending exactly this coin."""
    made = till.crook("transfer", destinations=[{"address": address, "amount": amount}],
                      subaddr_indices=[coin["subaddr_index"]["minor"]], do_not_relay=True,
                      get_tx_hex=True, get_tx_key=True)
    tx = Tx.parse(bytes.fromhex(made["tx_blob"]))
    if len(tx.inputs) != 1 or tx.inputs[0].key_image.hex() != coin["key_image"]:
        raise TillError("the crook's wallet did not spend the chosen coin")
    tx.key = monero.scalar(bytes.fromhex(made["tx_key"][:64]))
    return tx


def shop_output(tx: Tx, address: str) -> tuple[int, int]:
    """Index of the output that pays this address, and its shared scalar."""
    to = monero.decode_address(address)
    for i, output in enumerate(tx.outputs):
        shared = monero.shared_scalar(tx.key, to.view, i)
        if monero.onetime_key(shared, to.spend) == output.key:
            return i, shared
    raise TillError("the payment does not pay the invoice address")


def _spend(till: Till, coin: dict, tx: Tx) -> Spend:
    """The secrets behind a coin, with the ring the wallet chose for it."""
    source = till.node.path("get_transactions", txs_hashes=[coin["tx_hash"]], prune=False)
    made = Tx.parse(bytes.fromhex(source["txs"][0]["as_hex"]))
    index = [o.key.hex() for o in made.outputs].index(coin["pubkey"])
    main, more = made.public_keys()
    shared = monero.shared_scalar(till.crook_view, more[index] if more else main, index)
    where = coin["subaddr_index"]
    secret = (shared + till.crook_spend + monero.subaddress_offset(
        till.crook_view, where["major"], where["minor"])) % monero.L

    absolute, total = [], 0
    for offset in tx.inputs[0].offsets:
        total += offset
        absolute.append({"amount": 0, "index": total})
    outs = till.node.path("get_outs", outputs=absolute)["outs"]
    ring = [(bytes.fromhex(o["key"]), bytes.fromhex(o["mask"])) for o in outs]
    return Spend(ring, secret, monero.output_mask(shared), CROOK_COIN)


def _output_masks(till: Till, tx: Tx, address: str) -> list[int]:
    paid, shared = shop_output(tx, address)
    main, more = tx.public_keys()
    masks = []
    for i in range(len(tx.outputs)):
        if i != paid:
            shared_i = monero.shared_scalar(till.crook_view, more[i] if more else main, i)
        masks.append(monero.output_mask(shared if i == paid else shared_i))
    return masks


def resign(till: Till, coin: dict, tx: Tx, address: str) -> None:
    tx.sign([_spend(till, coin, tx)], _output_masks(till, tx, address))


def timelock(till: Till, coin: dict, address: str, amount: int, unlock_time: int) -> Tx:
    """A payment that arrives now and can be spent only at a far-off height."""
    tx = draft(till, coin, address, amount)
    tx.unlock_time = unlock_time
    resign(till, coin, tx, address)
    return tx


def lie_about_amount(till: Till, coin: dict, address: str, real: int, claimed: int) -> Tx:
    """A payment whose encrypted amount says more than its commitment holds."""
    tx = draft(till, coin, address, real)
    index, shared = shop_output(tx, address)
    tx.amounts[index] = (claimed ^ monero.amount_pad(shared)).to_bytes(8, "little")
    resign(till, coin, tx, address)
    return tx


def same_key_twice(till: Till, coins: list[dict], address: str, amount: int) -> tuple[Tx, Tx]:
    """Two payments with one one-time key between them: the shop can only ever spend one."""
    first = draft(till, coins[0], address, amount)
    second = draft(till, coins[1], address, amount)
    second.outputs, second.extra, second.fee = first.outputs, first.extra, first.fee
    second.amounts, second.commitments = first.amounts, first.commitments
    second.proof, second.proof_l, second.proof_r = first.proof, first.proof_l, first.proof_r
    second.key = first.key
    resign(till, coins[1], second, address)
    return first, second


def send(till: Till, tx: Tx) -> str:
    till.node.path("send_raw_transaction", tx_as_hex=tx.blob().hex(), do_not_relay=False)
    return tx.txid()

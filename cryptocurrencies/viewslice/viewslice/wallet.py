"""What a grant needs from the open wallet. Nothing here changes the wallet or sends anything."""

from dataclasses import dataclass

from . import address, curve
from .chain import NodeError, rpc


@dataclass(frozen=True)
class Coin:
    txid: str
    offset: int  # secret of its subaddress; 0 for the main address


@dataclass(frozen=True)
class Keys:
    main: address.Address
    view: int
    spend: int | None  # None in a view-only wallet
    addresses: dict[bytes, address.Address]  # every address in use, by spend key
    coins: dict[bytes, Coin]  # every coin with a known key image, by key image


def read(url: str, login: tuple[str, str] | None = None) -> Keys:
    def call(method: str, **params) -> dict:
        return rpc(url.rstrip("/"), method, params, login)

    call("refresh")
    main = address.parse(call("get_address", account_index=0)["address"])
    view = int.from_bytes(bytes.fromhex(call("query_key", key_type="view_key")["key"]), "little")
    try:
        spend = int.from_bytes(
            bytes.fromhex(call("query_key", key_type="spend_key")["key"]), "little")
    except NodeError:  # a watch-only wallet refuses
        spend = 0
    if curve.base(view) != main.view or (spend and curve.base(spend) != main.spend):
        raise NodeError("the wallet's keys do not belong to its address")
    addresses, coins = {}, {}
    for account in call("get_accounts")["subaddress_accounts"]:
        major = account["account_index"]
        for entry in call("get_address", account_index=major)["addresses"]:
            known = address.parse(entry["address"])
            addresses[known.spend] = known
        found = call("incoming_transfers", transfer_type="all", account_index=major)
        for coin in found.get("transfers", []) if spend else []:
            minor = coin["subaddr_index"]["minor"]
            image = bytes.fromhex(coin["key_image"])
            coins[image] = Coin(coin["tx_hash"], _offset(view, major, minor))
    return Keys(main, view, spend or None, addresses, coins)


def _offset(view: int, major: int, minor: int) -> int:
    if major == minor == 0:
        return 0
    return curve.hash_to_scalar(b"SubAddr\0", curve.scalar_bytes(view),
                                major.to_bytes(4, "little"), minor.to_bytes(4, "little"))

"""Monero address text to keys and back."""

from dataclasses import dataclass

from .curve import keccak

_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_BYTES = {11: 8, 10: 7, 9: 6, 7: 5, 6: 4, 5: 3, 3: 2, 2: 1}
_STANDARD, _INTEGRATED, _SUBADDRESS = (18, 53, 24), (19, 54, 25), (42, 63, 36)


@dataclass(frozen=True)
class Address:
    spend: bytes
    view: bytes
    network: int  # 0 mainnet and regtest, 1 testnet, 2 stagenet
    subaddress: bool

    @property
    def text(self) -> str:
        prefix = (_SUBADDRESS if self.subaddress else _STANDARD)[self.network]
        data = bytes([prefix]) + self.spend + self.view
        data += keccak(data)[:4]
        out = ""
        for start in range(0, len(data), 8):
            block = data[start : start + 8]
            number, digits = int.from_bytes(block, "big"), ""
            for _ in range(11 if len(block) == 8 else 7):
                number, digit = divmod(number, 58)
                digits = _ALPHABET[digit] + digits
            out += digits
        return out


def parse(text: str) -> Address:
    """An integrated address is read as the standard address inside it."""
    try:
        data = b""
        for start in range(0, len(text), 11):
            block, number = text[start : start + 11], 0
            for digit in block:
                number = number * 58 + _ALPHABET.index(digit)
            data += number.to_bytes(_BYTES[len(block)], "big")
    except (ValueError, KeyError, OverflowError):
        raise ValueError("not a Monero address") from None
    if len(data) not in (69, 77) or keccak(data[:-4])[:4] != data[-4:]:
        raise ValueError("not a Monero address, or mistyped")
    for kind in (_STANDARD, _INTEGRATED, _SUBADDRESS):
        if data[0] in kind:
            return Address(data[1:33], data[33:65], kind.index(data[0]), kind is _SUBADDRESS)
    raise ValueError("not a Monero address")

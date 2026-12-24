"""XMR amounts in atomic units, and the weight and fee of a transaction as wallet2 estimates them."""
from decimal import Decimal, InvalidOperation

COIN = 10**12
RING = 16
EXTRA = 44                  # bytes of tx_extra in an ordinary two-output transaction
FEE_STEP = 10_000           # wallets round fees up to a multiple of this
LOW_FEE = 20_000            # atomic units per byte: lowest tier at the 0.6 XMR tail reward


class PlanError(Exception):
    """Something the calling agent must know about; its text is sent back as it is."""


def parse_xmr(value) -> int:
    try:
        atomic = Decimal(str(value)) * COIN
        if atomic == atomic.to_integral_value() and 0 < atomic < 2**64:
            return int(atomic)
    except InvalidOperation:
        pass
    raise PlanError(f"{value!r} is not a positive XMR amount with at most 12 decimals")


def show_xmr(atomic: int) -> str:
    text = f"{Decimal(atomic) / COIN:.12f}".rstrip("0")
    return text + "0" if text.endswith(".") else text


def weight(inputs: int, outputs: int, extra: int = 0) -> int:
    padded = max(1, (outputs - 1).bit_length())
    proof = 32 * (6 + 2 * (6 + padded))
    size = 7 + inputs * (7 + 2 * RING + 32) + outputs * 38 + extra + 1 + proof + 3
    size += inputs * (32 * RING + 64) + outputs + 32 * inputs + 40 * outputs + 4
    if outputs > 2:
        size += (320 * 2**padded - proof) * 4 // 5
    return size


def fee(rate: int, inputs: int, outputs: int, extra: int = 0) -> int:
    return -(-rate * weight(inputs, outputs, extra) // FEE_STEP) * FEE_STEP

"""XMR as decimal strings at the interface, atomic units (1e-12 XMR) inside."""
from decimal import Decimal, InvalidOperation

_ATOMIC = 10**12


def atomic(amount):
    try:
        value = Decimal(str(amount)) * _ATOMIC
    except InvalidOperation as error:
        raise ValueError(f"not an amount of XMR: {amount}") from error
    if not value.is_finite() or value != int(value) or not 0 <= value < 2**64:
        raise ValueError(f"not an amount of XMR: {amount}")
    return int(value)


def xmr(value):
    return f"{Decimal(value) / _ATOMIC:f}"

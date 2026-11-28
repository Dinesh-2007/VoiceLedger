"""Deterministic money and quantity helpers."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

PAISE = Decimal("1")
QTY = Decimal("0.001")
ZERO = Decimal("0")


def rupees_to_paise(value: Decimal | int | float | str) -> int:
    amount = Decimal(str(value)) * 100
    return int(amount.quantize(PAISE, rounding=ROUND_HALF_UP))


def paise_to_rupees(value: int | None) -> float:
    return float(Decimal(int(value or 0)) / 100)


def paise(value: Decimal | int | float | str) -> int:
    return int(Decimal(str(value)).quantize(PAISE, rounding=ROUND_HALF_UP))


def qty(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(QTY, rounding=ROUND_HALF_UP)


def line_total(unit_price_paise: int, quantity: Decimal) -> int:
    return int((Decimal(unit_price_paise) * Decimal(quantity)).quantize(PAISE, rounding=ROUND_HALF_UP))


def money(value: int | None) -> str:
    """Human readable INR, used in spoken replies and insight text."""
    amount = Decimal(int(value or 0)) / 100
    return f"₹{amount:,.2f}"

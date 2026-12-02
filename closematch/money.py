"""Money handling. All amounts are integer paise; floats never touch money."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

MAX_PAISE = 10_000_000_00  # ₹1 crore per line: anything larger is outside a small-shop daily close.

_STRIP = re.compile(r"[₹,\s]|^(rs\.?|inr)", re.IGNORECASE)


class MoneyError(ValueError):
    pass


def parse_paise(text: str) -> int:
    """Parse a rupee amount such as '₹2,450.00', '2450', 'Rs. 1,24,500.5' into paise.

    Rejects negatives, more than 2 decimal places, and empty or non-numeric text.
    """
    if text is None:
        raise MoneyError("amount is missing")
    cleaned = _STRIP.sub("", str(text).strip())
    if not cleaned:
        raise MoneyError("amount is empty")
    if not re.fullmatch(r"\d+(\.\d{1,2})?", cleaned):
        raise MoneyError(f"not a positive rupee amount with at most 2 decimals: {text!r}")
    try:
        paise = int((Decimal(cleaned) * 100).to_integral_exact())
    except InvalidOperation as exc:  # pragma: no cover - regex already guards this
        raise MoneyError(f"invalid amount: {text!r}") from exc
    if paise <= 0:
        raise MoneyError("amount must be greater than zero")
    if paise > MAX_PAISE:
        raise MoneyError("amount exceeds the supported maximum of ₹1,00,00,000")
    return paise


def format_inr(paise: int) -> str:
    """Format paise as ₹ with Indian digit grouping: 12450000 -> '₹1,24,500.00'."""
    rupees, p = divmod(int(paise), 100)
    s = str(rupees)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return f"₹{s}.{p:02d}"

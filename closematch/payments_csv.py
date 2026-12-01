"""The one supported payment-export schema.

Required header columns (any order): payment_id, date, amount, reference, payer
- date: YYYY-MM-DD
- amount: rupees, positive, at most 2 decimals (e.g. 2450.00)

A file with any invalid row is rejected as a whole: partial imports would silently
drop money from the close.
"""

from __future__ import annotations

import csv
import io
from datetime import date

from .models import Payment
from .money import MoneyError, parse_paise

REQUIRED = ("payment_id", "date", "amount", "reference", "payer")
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 10_000


class PaymentCSVError(ValueError):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors[:5]) + (" …" if len(errors) > 5 else ""))


def parse_payments(data: bytes | str) -> list[Payment]:
    if isinstance(data, bytes):
        if len(data) > MAX_BYTES:
            raise PaymentCSVError([f"file is larger than {MAX_BYTES // 1024} KB"])
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise PaymentCSVError(["file is not UTF-8 text; export the payments as CSV"]) from None
    else:
        text = data
    if not text.strip():
        raise PaymentCSVError(["file is empty"])
    reader = csv.DictReader(io.StringIO(text))
    header = [h.strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise PaymentCSVError([f"missing required column(s): {', '.join(missing)}; expected {', '.join(REQUIRED)}"])
    reader.fieldnames = header

    payments: list[Payment] = []
    errors: list[str] = []
    seen: set[str] = set()
    for line_no, row in enumerate(reader, start=2):
        if line_no - 1 > MAX_ROWS:
            errors.append(f"more than {MAX_ROWS} rows; split the export by day")
            break
        if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
            continue  # blank line
        pid = (row.get("payment_id") or "").strip()
        if not pid:
            errors.append(f"line {line_no}: payment_id is empty")
            continue
        if pid in seen:
            errors.append(f"line {line_no}: duplicate payment_id {pid!r}")
            continue
        seen.add(pid)
        try:
            d = date.fromisoformat((row.get("date") or "").strip())
        except ValueError:
            errors.append(f"line {line_no}: date must be YYYY-MM-DD, got {row.get('date')!r}")
            continue
        try:
            amt = parse_paise(row.get("amount") or "")
        except MoneyError as exc:
            errors.append(f"line {line_no}: {exc}")
            continue
        payments.append(
            Payment(
                payment_id=pid,
                date=d,
                amount_paise=amt,
                reference=(row.get("reference") or "").strip(),
                payer=(row.get("payer") or "").strip(),
            )
        )
    if errors:
        raise PaymentCSVError(errors)
    if not payments:
        raise PaymentCSVError(["no payment rows found"])
    return payments

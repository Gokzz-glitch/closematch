from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class Payment:
    payment_id: str
    date: date
    amount_paise: int
    reference: str
    payer: str


@dataclass
class FieldReading:
    """One OCR-extracted field. Provisional until the operator verifies it."""

    value: str | None
    status: str  # found | missing | ambiguous
    confidence: float | None = None  # mean Tesseract word confidence 0-100, if known
    note: str = ""


@dataclass
class InvoiceFields:
    amount_paise: int | None
    date: date | None
    reference: str | None
    verified: bool = False  # True only after an operator reviewed/corrected the fields
    readings: dict[str, FieldReading] = field(default_factory=dict)

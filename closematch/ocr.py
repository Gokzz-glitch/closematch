"""OCR for invoice images (Tesseract, local, free) and field extraction from text.

Every extracted field is provisional. A field is:
  found      - one clear value, OCR confidence above threshold
  uncertain  - one value, but OCR confidence is low (operator must check)
  ambiguous  - several conflicting values (e.g. two different totals)
  missing    - nothing usable
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from datetime import date

from .models import FieldReading, InvoiceFields
from .money import MoneyError, parse_paise

LOW_CONFIDENCE = 70.0
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 25_000_000


class OCRUnavailable(RuntimeError):
    pass


@dataclass
class OCRLine:
    text: str
    confidences: list[float]  # per word, Tesseract 0-100

    def conf_for(self, token: str) -> float | None:
        # Mean confidence of the line's words is a conservative proxy for the token.
        vals = [c for c in self.confidences if c >= 0]
        return sum(vals) / len(vals) if vals else None


def tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


def ocr_image(path: str) -> list[OCRLine]:
    """Run Tesseract and return text lines with word confidences."""
    if not tesseract_available():
        raise OCRUnavailable("Tesseract is not installed; enter invoice fields manually or use Docker.")
    import pytesseract
    from PIL import Image, ImageOps

    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img).convert("L")
        if img.width < 1200:  # upscale small photos; Tesseract prefers ~300 dpi glyphs
            scale = 1200 / img.width
            img = img.resize((int(img.width * scale), int(img.height * scale)))
        data = pytesseract.image_to_data(img, lang="eng", config="--psm 6", output_type=pytesseract.Output.DICT)
    lines: dict[tuple[int, int, int], OCRLine] = {}
    for i, word in enumerate(data["text"]):
        if not word.strip():
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        line = lines.setdefault(key, OCRLine("", []))
        line.text = f"{line.text} {word}".strip()
        line.confidences.append(float(data["conf"][i]))
    return list(lines.values())


def lines_from_text(text: str) -> list[OCRLine]:
    """For manual/text input and tests: treat text as perfectly read."""
    return [OCRLine(t.strip(), [99.0]) for t in text.splitlines() if t.strip()]


# --- extraction -----------------------------------------------------------

_MONEY = r"(?:₹|rs\.?|inr)?\s*(\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)"
_AMOUNT_KEYS = [  # (priority, pattern) — lower number wins
    (0, re.compile(r"\b(grand\s*total|net\s*payable|amount\s*payable|amount\s*due|balance\s*due|total\s*due|total\s*payable)\b", re.I)),
    (1, re.compile(r"\btotal\b", re.I)),
]
_EXCLUDE_AMOUNT = re.compile(r"\b(sub\s*-?\s*total|tax|gst|cgst|sgst|igst|discount|qty|quantity|rate)\b", re.I)
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b"), "dmy"),
    (re.compile(r"\b(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?,?\s+(\d{4})\b"), "dMy"),
]
_REF = re.compile(r"\b(?:invoice|inv|bill)\s*(?:no|number|num|#)?\s*[.:#]?\s*[:#]?\s*([A-Z0-9][A-Z0-9/-]{2,})\b", re.I)


def _status(values: list, confs: list[float | None]) -> tuple[str, float | None]:
    distinct = set(values)
    if not distinct:
        return "missing", None
    if len(distinct) > 1:
        return "ambiguous", None
    known = [c for c in confs if c is not None]
    conf = min(known) if known else None
    if conf is not None and conf < LOW_CONFIDENCE:
        return "uncertain", conf
    return "found", conf


def _parse_date(m: re.Match, kind: str) -> date | None:
    try:
        if kind == "ymd":
            return date(int(m[1]), int(m[2]), int(m[3]))
        if kind == "dmy":  # Indian invoices are day-first
            return date(int(m[3]), int(m[2]), int(m[1]))
        month = _MONTHS.get(m[2][:3].lower())
        return date(int(m[3]), month, int(m[1])) if month else None
    except ValueError:
        return None


def extract_fields(lines: list[OCRLine]) -> InvoiceFields:
    # Amount: take values from the highest-priority keyword lines only.
    best_priority = None
    amounts: list[int] = []
    amount_confs: list[float | None] = []
    for line in lines:
        if _EXCLUDE_AMOUNT.search(line.text):
            continue
        for priority, pat in _AMOUNT_KEYS:
            km = pat.search(line.text)
            if not km:
                continue
            tail = line.text[km.end():]
            mm = re.search(_MONEY, tail, re.I)
            if not mm:
                break
            try:
                value = parse_paise(mm[1])
            except MoneyError:
                break
            if best_priority is None or priority < best_priority:
                best_priority, amounts, amount_confs = priority, [], []
            if priority == best_priority:
                amounts.append(value)
                amount_confs.append(line.conf_for(mm[1]))
            break
    a_status, a_conf = _status(amounts, amount_confs)
    amount = amounts[0] if a_status in ("found", "uncertain") else None

    # Date: prefer lines mentioning 'date' but not 'due'.
    dates: list[date] = []
    date_confs: list[float | None] = []
    fallback: list[tuple[date, float | None]] = []
    for line in lines:
        labelled = re.search(r"\bdate[d]?\b", line.text, re.I) and not re.search(r"\bdue\b", line.text, re.I)
        for pat, kind in _DATE_PATTERNS:
            for m in pat.finditer(line.text):
                d = _parse_date(m, kind)
                if not d:
                    continue
                if labelled:
                    dates.append(d)
                    date_confs.append(line.conf_for(m[0]))
                elif not re.search(r"\bdue\b", line.text, re.I):
                    fallback.append((d, line.conf_for(m[0])))
    if not dates and fallback:
        dates = [d for d, _ in fallback]
        date_confs = [c for _, c in fallback]
    d_status, d_conf = _status(dates, date_confs)
    inv_date = dates[0] if d_status in ("found", "uncertain") else None

    refs: list[str] = []
    ref_confs: list[float | None] = []
    for line in lines:
        for m in _REF.finditer(line.text):
            if any(ch.isdigit() for ch in m[1]):
                refs.append(m[1].upper())
                ref_confs.append(line.conf_for(m[1]))
    r_status, r_conf = _status(refs, ref_confs)
    ref = refs[0] if r_status in ("found", "uncertain") else None

    def note(status: str, values: list) -> str:
        if status == "ambiguous":
            return "conflicting values: " + ", ".join(sorted({str(v) for v in values}))
        if status == "uncertain":
            return "low OCR confidence; check against the paper invoice"
        if status == "missing":
            return "not found on the invoice"
        return ""

    return InvoiceFields(
        amount_paise=amount,
        date=inv_date,
        reference=ref,
        verified=False,
        readings={
            "amount": FieldReading(str(amount) if amount else None, a_status, a_conf, note(a_status, amounts)),
            "date": FieldReading(inv_date.isoformat() if inv_date else None, d_status, d_conf, note(d_status, dates)),
            "reference": FieldReading(ref, r_status, r_conf, note(r_status, refs)),
        },
    )


def validate_image(data: bytes) -> str:
    """Return the image format ('PNG'/'JPEG') or raise ValueError. Guards size and decompression bombs."""
    from io import BytesIO

    from PIL import Image

    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("image is larger than 5 MB")
    try:
        with Image.open(BytesIO(data)) as img:
            fmt = img.format
            if fmt not in ("PNG", "JPEG"):
                raise ValueError(f"unsupported image type {fmt}; use PNG or JPEG")
            if img.width * img.height > MAX_PIXELS:
                raise ValueError("image has too many pixels")
            img.verify()
    except ValueError:
        raise
    except Exception:
        raise ValueError("file is not a readable PNG or JPEG image") from None
    return fmt

from datetime import date

from closematch.ocr import OCRLine, extract_fields, lines_from_text, validate_image

INVOICE = """Ganesh Kirana Store
Invoice No: INV-2041        Date: 18/11/2026
Basmati rice 5kg  2  1,200.00
Sub Total 2,333.34
GST 5% 116.66
Grand Total Rs. 2,450.00
Due date: 25/11/2026
"""


def test_extracts_fields_ignoring_subtotal_gst_and_due_date():
    f = extract_fields(lines_from_text(INVOICE))
    assert f.amount_paise == 245000
    assert f.date == date(2026, 11, 18)
    assert f.reference == "INV-2041"
    assert f.readings["amount"].status == "found"
    assert f.verified is False


def test_two_conflicting_totals_are_ambiguous_not_guessed():
    f = extract_fields(lines_from_text(INVOICE + "Grand Total Rs. 2,500.00\n"))
    assert f.amount_paise is None
    assert f.readings["amount"].status == "ambiguous"


def test_missing_total():
    f = extract_fields(lines_from_text("Invoice No: INV-9\nDate: 01/11/2026\n"))
    assert f.amount_paise is None and f.readings["amount"].status == "missing"


def test_low_confidence_is_uncertain():
    f = extract_fields([OCRLine("Grand Total Rs. 2,450.00", [40.0, 55.0, 60.0])])
    assert f.readings["amount"].status == "uncertain"


def test_validate_image_rejects_non_images():
    import pytest
    with pytest.raises(ValueError):
        validate_image(b"not an image")
    with pytest.raises(ValueError):
        validate_image(b"GIF89a" + b"\x00" * 50)

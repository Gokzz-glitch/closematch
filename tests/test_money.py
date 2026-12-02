import pytest

from closematch.money import MoneyError, format_inr, parse_paise


@pytest.mark.parametrize("text,paise", [
    ("2450", 245000), ("2,450.00", 245000), ("₹2,450.5", 245050), ("Rs. 1,24,500.05", 12450005),
    ("INR 0.01", 1), ("  99.9 ", 9990),
])
def test_parse(text, paise):
    assert parse_paise(text) == paise


@pytest.mark.parametrize("text", ["", "-5", "0", "0.00", "12.345", "abc", "1e3", "2,450.00.00", None, "100000001"])
def test_parse_rejects(text):
    with pytest.raises(MoneyError):
        parse_paise(text)


def test_no_float_drift():
    # 0.1 + 0.2 style errors must be impossible: sum of paise is exact
    assert sum(parse_paise("0.10") for _ in range(3)) == parse_paise("0.30")


def test_format_indian_grouping():
    assert format_inr(12450000) == "₹1,24,500.00"
    assert format_inr(245000) == "₹2,450.00"
    assert format_inr(5) == "₹0.05"

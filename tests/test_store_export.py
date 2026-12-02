import csv
import io
from datetime import date

import pytest

from closematch.export import export_reviewed, safe_cell
from closematch.models import FieldReading, Payment
from closematch.store import DecisionError, Store

D = date(2026, 11, 18)


@pytest.fixture
def store():
    s = Store(":memory:")
    s.replace_payments([Payment("P1", D, 245000, "=HYPERLINK(\"http://evil\")", "+CMD"),
                        Payment("P2", D, 100000, "INV-2", "B"), Payment("P3", D, 145000, "INV-2", "B")])
    for iid, amt in (("I-1", 245000), ("I-2", 245000), ("I-3", 99900)):
        s.add_invoice(iid, f"@{iid}", None, "", {"amount": FieldReading(str(amt), "found")}, amt, D, None)
    return s


def test_confirm_requires_verified_fields(store):
    with pytest.raises(DecisionError, match="verify"):
        store.confirm("I-1", ("P1",), [])


def test_payment_cannot_be_confirmed_twice(store):
    store.update_fields("I-1", 245000, D, None)
    store.update_fields("I-2", 245000, D, None)
    store.confirm("I-1", ("P1",), ["amount"])
    with pytest.raises(DecisionError, match="already confirmed"):
        store.confirm("I-2", ("P1",), [])
    assert store.invoice("I-2")["status"] == "open"  # failed confirm leaves no partial state


def test_partial_double_allocation_rolls_back(store):
    store.update_fields("I-2", 245000, D, None)
    store.update_fields("I-1", 245000, D, None)
    store.update_fields("I-3", 100000, D, None)
    store.confirm("I-3", ("P2",), [])
    with pytest.raises(DecisionError):
        store.confirm("I-2", ("P3", "P2"), [])  # P3 free, P2 taken: neither may be allocated
    assert "P3" not in store.allocations()


def test_sum_must_be_exact(store):
    store.update_fields("I-2", 245000, D, None)
    with pytest.raises(DecisionError, match="sum"):
        store.confirm("I-2", ("P2",), [])


def test_reopen_frees_payment_and_logs(store):
    store.update_fields("I-1", 245000, D, None)
    store.confirm("I-1", ("P1",), [])
    store.reopen("I-1")
    assert store.allocations() == {}
    assert [e["action"] for e in store.events("I-1")][-1] == "reopen"


def test_cannot_replace_payments_after_confirmations(store):
    store.update_fields("I-1", 245000, D, None)
    store.confirm("I-1", ("P1",), [])
    with pytest.raises(DecisionError):
        store.replace_payments([])


def test_export_only_reviewed_rows_and_no_formulas(store):
    store.update_fields("I-1", 245000, D, None)
    store.confirm("I-1", ("P1",), [])
    store.leave_unmatched("I-3")
    text = export_reviewed(store)
    rows = list(csv.reader(io.StringIO(text)))
    ids = [r[0] for r in rows[1:]]
    assert ids == ["I-1", "I-3"]  # I-2 is open: never exported
    for row in rows[1:]:
        for cell in row:
            assert not cell.startswith(("=", "+", "-", "@", "\t", "\r")), cell
    assert rows[1][1] == "'@I-1"
    assert rows[1][8].startswith("'=HYPERLINK")


@pytest.mark.parametrize("v,expected", [("=1+1", "'=1+1"), ("-2", "'-2"), ("a\nb", "a b"), (None, ""), ("ok", "ok")])
def test_safe_cell(v, expected):
    assert safe_cell(v) == expected

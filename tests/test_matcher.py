from datetime import date

from closematch.matcher import InvoiceInput, baseline_exact_amount, match_invoices, ref_in
from closematch.models import Payment

D = date(2026, 11, 18)


def pay(pid, paise, ref="", days=1):
    return Payment(pid, date.fromordinal(D.toordinal() + days), paise, ref, "X")


def test_exact_amount_required():
    r = match_invoices([InvoiceInput("A", 245000, D, "INV-1")], [pay("P1", 244999, "INV-1")])
    assert r["A"].label == "none" and r["A"].proposal is None


def test_reference_makes_strong_proposal():
    r = match_invoices([InvoiceInput("A", 245000, D, "INV-1041")],
                       [pay("P1", 245000, "UPI/CR/1/X/INV-1041"), pay("P2", 99900)])
    assert r["A"].label == "strong" and r["A"].proposal.payment_ids == ("P1",)


def test_duplicate_amounts_without_reference_are_ambiguous():
    invs = [InvoiceInput("A", 245000, D, "INV-1"), InvoiceInput("B", 245000, D, "INV-2")]
    r = match_invoices(invs, [pay("P1", 245000, "payment"), pay("P2", 245000, "")])
    assert r["A"].proposal is None and r["B"].proposal is None
    assert r["A"].label == r["B"].label == "ambiguous"


def test_two_invoices_one_payment_reference_decides():
    invs = [InvoiceInput("A", 245000, D, "INV-2041"), InvoiceInput("B", 245000, D, "INV-2042")]
    r = match_invoices(invs, [pay("P1", 245000, "UPI/CR/9/PRIYA/INV-2042")])
    assert r["B"].label == "strong" and r["B"].proposal.payment_ids == ("P1",)
    assert r["A"].proposal is None  # never hand A the payment that belongs to B


def test_split_payment_found_with_reference():
    r = match_invoices([InvoiceInput("A", 1260000, D, "INV-2043")],
                       [pay("P1", 700000, "INV 2043 part 1"), pay("P2", 560000, "NEFT 2043 bal", 2), pay("P3", 560001)])
    assert r["A"].proposal.payment_ids == ("P2", "P1") or set(r["A"].proposal.payment_ids) == {"P1", "P2"}
    assert any("split across 2" in e for e in r["A"].proposal.evidence)


def test_split_is_bounded_to_three_parts():
    pays = [pay(f"P{i}", 10000) for i in range(4)]
    r = match_invoices([InvoiceInput("A", 40000, D, None)], pays)
    assert r["A"].candidates == []


def test_uncertain_amount_blocks_proposal():
    r = match_invoices([InvoiceInput("A", 245000, D, "INV-1", amount_ok=False)], [pay("P1", 245000, "INV-1")])
    assert r["A"].label == "blocked" and r["A"].proposal is None


def test_missing_amount_blocked():
    r = match_invoices([InvoiceInput("A", None, D, "INV-1")], [pay("P1", 245000)])
    assert r["A"].label == "blocked"


def test_date_far_away_is_not_proposed():
    r = match_invoices([InvoiceInput("A", 245000, D, "INV-1")], [pay("P1", 245000, "other", days=-20)])
    assert r["A"].proposal is None


def test_allocated_and_rejected_payments_excluded():
    inv = [InvoiceInput("A", 245000, D, "INV-1")]
    pays = [pay("P1", 245000, "INV-1"), pay("P2", 245000, "INV-1", 3)]
    assert match_invoices(inv, pays, allocated={"P1"})["A"].proposal.payment_ids == ("P2",)
    r = match_invoices(inv, pays, excluded={"A": {("P1",)}})
    assert all(c.payment_ids != ("P1",) for c in r["A"].candidates)


def test_ref_tail_digits_match_but_not_substring_of_longer_number():
    assert ref_in("INV-2043", "NEFT-HDFC-2043 bal")
    assert not ref_in("INV-2043", "UPI/CR/120435/X")


def test_baseline_takes_first_amount_match():
    invs = [InvoiceInput("A", 100, D, None), InvoiceInput("B", 100, D, None)]
    assert baseline_exact_amount(invs, [pay("P1", 100), pay("P2", 100)]) == {"A": ("P1",), "B": ("P2",)}

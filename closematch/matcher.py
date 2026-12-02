"""Candidate ranking. Exact integer-paise amounts are a hard requirement.

Nothing here confirms anything. The matcher returns ranked candidates with the
evidence for each, and at most one *proposal*; a human must confirm it.

Scoring (additive, documented so a reviewer can recompute it by hand):
  reference found in payment note(s)   +2.0
  paid 0-3 days after invoice date     +1.0
  paid 4-7 days after invoice date     +0.5
  paid 1-2 days *before* invoice date  -0.5
  more than 7 days away / >2 days before -1.0
  split payment (2-3 parts)            -0.5
  payment is top candidate elsewhere   (contention; blocks a proposal unless reference decides)

Proposal rules (conservative):
  - invoice amount must be present and verified-or-'found' by OCR;
  - top candidate score must be >= 0;
  - runner-up within 1.0 of the top => 'ambiguous', no proposal;
  - a payment contended by another invoice with no reference evidence => 'ambiguous'.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations

from .models import Payment
from .money import format_inr

MAX_SPLIT_PARTS = 3
MAX_SPLIT_POOL = 60  # cap on payments considered for split search (C(60,3) = 34,220 combos)
DATE_WINDOW_DAYS = 7
AMBIGUITY_MARGIN = 1.0


@dataclass
class InvoiceInput:
    invoice_id: str
    amount_paise: int | None
    date: date | None
    reference: str | None
    amount_ok: bool = True  # False when OCR amount is uncertain/ambiguous and not yet verified


@dataclass
class Candidate:
    payment_ids: tuple[str, ...]
    score: float
    evidence: list[str]
    warnings: list[str] = field(default_factory=list)
    ref_match: bool = False


@dataclass
class MatchResult:
    invoice_id: str
    label: str  # strong | weak | ambiguous | none | blocked
    proposal: Candidate | None
    candidates: list[Candidate]
    reasons: list[str]


def normalize_ref(s: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def ref_in(invoice_ref: str | None, payment_ref: str) -> bool:
    """Invoice reference appears in the payment note (alphanumerics only), or its
    trailing digit group (>= 4 digits) does — UPI notes often drop the prefix."""
    inv = normalize_ref(invoice_ref)
    pay = normalize_ref(payment_ref)
    if not inv or not pay:
        return False
    if inv in pay:
        return True
    digits = re.findall(r"\d+", inv)
    tail = digits[-1] if digits else ""
    return len(tail) >= 4 and re.search(rf"(?<!\d){tail}(?!\d)", re.sub(r"[^0-9A-Z]", " ", (payment_ref or "").upper())) is not None


def _date_evidence(inv_date: date | None, pay_date: date) -> tuple[float, str]:
    if inv_date is None:
        return 0.0, "invoice date unknown; date not used"
    delta = (pay_date - inv_date).days
    if 0 <= delta <= 3:
        return 1.0, f"paid {delta} day(s) after invoice date"
    if 4 <= delta <= DATE_WINDOW_DAYS:
        return 0.5, f"paid {delta} days after invoice date"
    if -2 <= delta < 0:
        return -0.5, f"paid {-delta} day(s) before invoice date"
    if delta < 0:
        return -1.0, f"paid {-delta} days before invoice date"
    return -1.0, f"paid {delta} days after invoice date (outside {DATE_WINDOW_DAYS}-day window)"


def _score(inv: InvoiceInput, parts: tuple[Payment, ...]) -> Candidate:
    total = sum(p.amount_paise for p in parts)
    ids = tuple(p.payment_id for p in parts)
    evidence = [f"amount {format_inr(total)} equals invoice exactly"
                + (f" ({' + '.join(format_inr(p.amount_paise) for p in parts)})" if len(parts) > 1 else "")]
    score = 0.0
    ref_hits = [ref_in(inv.reference, p.reference) for p in parts]
    ref_match = bool(inv.reference) and all(ref_hits)
    if ref_match:
        score += 2.0
        evidence.append(f"reference {inv.reference} found in payment note" + ("s" if len(parts) > 1 else ""))
    elif inv.reference and any(ref_hits):
        evidence.append(f"reference {inv.reference} found in only some parts")
    elif inv.reference:
        evidence.append(f"reference {inv.reference} not found in payment note")
    else:
        evidence.append("invoice has no reference; reference not used")
    date_scores = [_date_evidence(inv.date, p.date) for p in parts]
    worst = min(date_scores, key=lambda x: x[0])
    score += worst[0]
    evidence.append(worst[1] if len(parts) == 1 else f"latest-fitting part: {worst[1]}")
    if len(parts) > 1:
        score -= 0.5
        evidence.append(f"split across {len(parts)} payments")
    return Candidate(ids, round(score, 2), evidence, ref_match=ref_match)


def candidates_for(inv: InvoiceInput, payments: list[Payment]) -> tuple[list[Candidate], list[str]]:
    notes: list[str] = []
    if inv.amount_paise is None:
        return [], notes
    target = inv.amount_paise
    cands = [_score(inv, (p,)) for p in payments if p.amount_paise == target]

    pool = [p for p in payments if p.amount_paise < target]
    if inv.date is not None:
        pool = [p for p in pool if -2 <= (p.date - inv.date).days <= DATE_WINDOW_DAYS]
    if len(pool) > MAX_SPLIT_POOL:
        ref_pool = [p for p in pool if ref_in(inv.reference, p.reference)]
        notes.append(f"split search limited to {len(ref_pool)} reference-matching payments "
                     f"({len(pool)} were in range)")
        pool = ref_pool[:MAX_SPLIT_POOL]
    pool.sort(key=lambda p: p.amount_paise)
    for k in range(2, MAX_SPLIT_PARTS + 1):
        for combo in combinations(pool, k):
            if sum(p.amount_paise for p in combo) == target:
                cands.append(_score(inv, combo))
    cands.sort(key=lambda c: (-c.score, len(c.payment_ids), c.payment_ids))
    return cands, notes


def match_invoices(invoices: list[InvoiceInput], payments: list[Payment],
                   allocated: set[str] | frozenset[str] = frozenset(),
                   excluded: dict[str, set[tuple[str, ...]]] | None = None) -> dict[str, MatchResult]:
    """Rank candidates for every open invoice against unallocated payments.

    `excluded` maps invoice_id -> candidate payment-id tuples the operator rejected.
    """
    open_payments = [p for p in payments if p.payment_id not in allocated]
    excluded = excluded or {}
    raw: dict[str, tuple[list[Candidate], list[str]]] = {}
    for inv in invoices:
        cands, notes = candidates_for(inv, open_payments)
        rej = excluded.get(inv.invoice_id, set())
        if rej:
            kept = [c for c in cands if tuple(sorted(c.payment_ids)) not in {tuple(sorted(r)) for r in rej}]
            if len(kept) < len(cands):
                notes.append(f"{len(cands) - len(kept)} rejected candidate(s) hidden")
            cands = kept
        raw[inv.invoice_id] = (cands, notes)
    # Which payments are a viable (score >= 0) candidate for more than one invoice?
    claimants: dict[str, set[str]] = {}
    for inv_id, (cands, _) in raw.items():
        for c in cands:
            if c.score >= 0:
                for pid in c.payment_ids:
                    claimants.setdefault(pid, set()).add(inv_id)

    results: dict[str, MatchResult] = {}
    for inv in invoices:
        cands, notes = raw[inv.invoice_id]
        reasons = list(notes)
        for c in cands:
            others = sorted({o for pid in c.payment_ids for o in claimants.get(pid, ()) if o != inv.invoice_id})
            if others:
                c.warnings.append("payment also fits invoice(s) " + ", ".join(others))
        if inv.amount_paise is None:
            results[inv.invoice_id] = MatchResult(inv.invoice_id, "blocked", None, [],
                                                  ["invoice amount missing; enter it from the paper invoice"])
            continue
        if not cands:
            results[inv.invoice_id] = MatchResult(inv.invoice_id, "none", None, [],
                                                  reasons + ["no payment or 2-3 part split sums to this amount exactly"])
            continue
        top = cands[0]
        label, proposal = "weak", top
        if not inv.amount_ok:
            label, proposal = "blocked", None
            reasons.append("OCR amount is uncertain; verify it before any proposal")
        elif top.score < 0:
            label, proposal = "none", None
            reasons.append("only candidates have contradicting date evidence")
        elif len(cands) > 1 and cands[1].score >= top.score - AMBIGUITY_MARGIN:
            label, proposal = "ambiguous", None
            reasons.append(f"{len(cands)} candidates score within {AMBIGUITY_MARGIN} of each other; choose manually")
        elif top.warnings and not top.ref_match:
            label, proposal = "ambiguous", None
            reasons.append("the best payment also fits another invoice and no reference separates them")
        elif top.ref_match:
            label = "strong"
        results[inv.invoice_id] = MatchResult(inv.invoice_id, label, proposal, cands, reasons)
    return results


def baseline_exact_amount(invoices: list[InvoiceInput], payments: list[Payment]) -> dict[str, tuple[str, ...] | None]:
    """The baseline a spreadsheet user would build: first unused payment with the same amount."""
    used: set[str] = set()
    out: dict[str, tuple[str, ...] | None] = {}
    for inv in invoices:
        out[inv.invoice_id] = None
        if inv.amount_paise is None:
            continue
        for p in payments:
            if p.payment_id not in used and p.amount_paise == inv.amount_paise:
                used.add(p.payment_id)
                out[inv.invoice_id] = (p.payment_id,)
                break
    return out

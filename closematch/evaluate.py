"""Exact-amount baseline vs CloseMatch on the same 30 labeled cases.

Two passes:
  raw_ocr   - fields as Tesseract read them, no human correction (worst case);
  verified  - fields as an operator would verify them (= ground truth fields),
              isolating the matcher from OCR errors.

Per invoice we count: correct proposals, false proposals, abstentions (left for
human review) and correct abstentions (no payment exists and none was proposed).
Review time is NOT measured here: it needs timed sessions with real operators.
"""

from __future__ import annotations

import json
import platform
import subprocess
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

from .fixtures import Case, HELDOUT_SEED, DEV_SEED, write_cases
from .matcher import InvoiceInput, baseline_exact_amount, match_invoices
from .models import Payment
from .ocr import extract_fields, ocr_image
from .payments_csv import parse_payments


def _git_rev() -> str:
    try:
        rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip()
        # The receipt itself is excluded: regenerating it must not mark the code revision dirty.
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no", "--", ".",
                                ":(exclude)docs/EVIDENCE.md", ":(exclude)docs/EVIDENCE.json"],
                               capture_output=True, text=True, timeout=5).stdout.strip()
        return (rev or "unknown") + ("-dirty" if dirty else "")
    except Exception:
        return "unknown"


def _tally() -> dict:
    return {"invoices": 0, "correct": 0, "false": 0, "abstained": 0, "correct_abstain": 0}


def _score(t: dict, proposal, truth):
    t["invoices"] += 1
    if proposal is None:
        t["abstained"] += 1
        if truth is None:
            t["correct_abstain"] += 1
    elif truth is not None and tuple(sorted(proposal)) == tuple(sorted(truth)):
        t["correct"] += 1
    else:
        t["false"] += 1


def run(seed: int = HELDOUT_SEED, workdir: Path = Path("data/eval"), use_ocr: bool = True) -> dict:
    cases_dir = workdir / f"seed-{seed}"
    cases: list[Case] = write_cases(seed, cases_dir)
    passes = ["raw_ocr", "verified"] if use_ocr else ["verified"]
    totals = {p: {"baseline": _tally(), "closematch": _tally()} for p in passes}
    by_cat = {p: defaultdict(lambda: {"baseline": _tally(), "closematch": _tally()}) for p in passes}
    failures: list[dict] = []
    ocr_times: list[float] = []
    match_times: list[float] = []
    ocr_amount_ok = 0
    n_inv = 0

    for c in cases:
        payments: list[Payment] = parse_payments((cases_dir / c.case_id / "payments.csv").read_text())
        for pname in passes:
            invs: list[InvoiceInput] = []
            for spec in c.invoices:
                if pname == "verified":
                    invs.append(InvoiceInput(spec.invoice_id, spec.amount_paise, date.fromisoformat(spec.date),
                                             spec.reference, True))
                else:
                    t0 = time.perf_counter()
                    fields = extract_fields(ocr_image(str(cases_dir / c.case_id / f"{spec.invoice_id}.png")))
                    ocr_times.append(time.perf_counter() - t0)
                    n_inv += 1
                    ocr_amount_ok += int(fields.amount_paise == spec.amount_paise)
                    invs.append(InvoiceInput(spec.invoice_id, fields.amount_paise, fields.date, fields.reference,
                                             fields.readings["amount"].status == "found"))
            t0 = time.perf_counter()
            results = match_invoices(invs, payments)
            match_times.append(time.perf_counter() - t0)
            base = baseline_exact_amount(invs, payments)
            for inv in invs:
                truth = c.truth[inv.invoice_id]
                prop = results[inv.invoice_id].proposal
                mvp = prop.payment_ids if prop else None
                _score(totals[pname]["closematch"], mvp, truth)
                _score(totals[pname]["baseline"], base[inv.invoice_id], truth)
                _score(by_cat[pname][c.category]["closematch"], mvp, truth)
                _score(by_cat[pname][c.category]["baseline"], base[inv.invoice_id], truth)
                for method, got in (("closematch", mvp), ("baseline", base[inv.invoice_id])):
                    ok = (got is None and truth is None) or (got is not None and truth is not None
                                                             and sorted(got) == sorted(truth))
                    if not ok and got is not None:
                        failures.append({"pass": pname, "method": method, "case": c.case_id,
                                         "invoice": inv.invoice_id, "proposed": list(got), "truth": truth,
                                         "label": results[inv.invoice_id].label if method == "closematch" else "-"})

    report = {
        "seed": seed,
        "set": "held-out" if seed == HELDOUT_SEED else ("dev" if seed == DEV_SEED else "custom"),
        "revision": _git_rev(),
        "machine": {"platform": platform.platform(), "python": platform.python_version(),
                    "processor": platform.processor() or platform.machine()},
        "cases": len(cases),
        "totals": totals,
        "by_category": {p: {k: v for k, v in sorted(d.items())} for p, d in by_cat.items()},
        "false_suggestions": failures,
        "ocr": {"invoices": n_inv, "amount_read_exactly": ocr_amount_ok,
                "seconds_per_invoice_mean": round(sum(ocr_times) / len(ocr_times), 3) if ocr_times else None,
                "seconds_per_invoice_max": round(max(ocr_times), 3) if ocr_times else None},
        "matching_ms_per_case_mean": round(1000 * sum(match_times) / len(match_times), 2) if match_times else None,
        "review_time": "not measured (requires timed operator sessions)",
    }
    return report


def to_markdown(r: dict) -> str:
    lines = [f"# Evaluation receipt ({r['set']} set, seed {r['seed']})", "",
             f"- Revision: `{r['revision']}`",
             f"- Machine: {r['machine']['platform']}, Python {r['machine']['python']}",
             f"- Cases: {r['cases']} (10 clear, 5 duplicate-amount, 5 split, 5 unmatched, 5 blurry/incomplete); "
             "synthetic data generated by `closematch.fixtures`.",
             f"- Review time: {r['review_time']}", ""]
    for p, t in r["totals"].items():
        lines += [f"## Pass: {p}", "",
                  "| Method | Invoices | Correct proposals | False proposals | Left for review | of which correctly unmatched |",
                  "|---|---:|---:|---:|---:|---:|"]
        for m in ("baseline", "closematch"):
            x = t[m]
            lines.append(f"| {'Exact-amount baseline' if m == 'baseline' else 'CloseMatch'} | {x['invoices']} | "
                         f"{x['correct']} | {x['false']} | {x['abstained']} | {x['correct_abstain']} |")
        lines += ["", "| Category | Baseline correct / false | CloseMatch correct / false / left for review |", "|---|---|---|"]
        for cat, d in r["by_category"][p].items():
            b, c = d["baseline"], d["closematch"]
            lines.append(f"| {cat} | {b['correct']} / {b['false']} | {c['correct']} / {c['false']} / {c['abstained']} |")
        lines.append("")
    if r["ocr"]["invoices"]:
        lines += ["## OCR", "",
                  f"- Amount read exactly: {r['ocr']['amount_read_exactly']} / {r['ocr']['invoices']} invoices",
                  f"- OCR time per invoice: mean {r['ocr']['seconds_per_invoice_mean']} s, "
                  f"max {r['ocr']['seconds_per_invoice_max']} s", ""]
    lines += [f"Matching time per case: mean {r['matching_ms_per_case_mean']} ms", "", "## False proposals (every one)", ""]
    if not r["false_suggestions"]:
        lines.append("None.")
    else:
        lines += ["| Pass | Method | Case | Invoice | Proposed | Truth | Label |", "|---|---|---|---|---|---|---|"]
        for f in r["false_suggestions"]:
            lines.append(f"| {f['pass']} | {f['method']} | {f['case']} | {f['invoice']} | {', '.join(f['proposed'])} | "
                         f"{', '.join(f['truth']) if f['truth'] else 'no payment'} | {f['label']} |")
    return "\n".join(lines) + "\n"


def main(seed: int, out: Path | None, use_ocr: bool = True):
    r = run(seed, use_ocr=use_ocr)
    md = to_markdown(r)
    print(md)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.with_suffix(".json").write_text(json.dumps(r, indent=2))
        out.with_suffix(".md").write_text(md)

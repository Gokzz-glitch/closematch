# CloseMatch | Test plan

**Automated part run; see [EVIDENCE.md](EVIDENCE.md) for the receipt (revision, machine, every false proposal). Still open: an independent reviewer and timed review sessions.** Assign a reviewer who did not tune the MVP. Record fixture/dataset version and rights, build revision, device/browser if applicable, baseline results, observed result, and reproduction notes.

## Test cases and controls

30 labeled cases: 10 clear matches, 5 duplicate amounts, 5 split payments, 5 unmatched, 5 blurry or incomplete invoices. Add invariants: a payment cannot be confirmed twice and exported rows cannot become spreadsheet formulas.

## Acceptance criteria

Compare exact-amount baseline and MVP on the same input. Report false suggestions, correct suggestions, unreviewed coverage, and review time separately. No ambiguous or incomplete case may auto-confirm.

## Release checks

- [x] Negative case and unsupported inputs fail cleanly (`tests/test_payments_csv.py`, `tests/test_web.py::test_bad_uploads_fail_cleanly`).
- [x] Demo interaction works from a clean local setup (`docker compose up --build`; scripted run recorded in `docs/media/demo.gif`).
- [ ] Independent reviewer can reproduce at least one positive and one negative case.
- [x] Baseline, limitations and failure examples are visible in the evidence (README and EVIDENCE.md).

## Invariants covered by tests

- A payment cannot be confirmed twice, including partially inside a split: `tests/test_store_export.py`.
- Exported cells never start with `= + - @` TAB or CR: `tests/test_store_export.py`.
- Ambiguous, uncertain-amount and missing-amount invoices never get a proposal: `tests/test_matcher.py`.
- Confirmation requires verified fields and an exact paise sum: `tests/test_store_export.py`, `tests/test_web.py`.

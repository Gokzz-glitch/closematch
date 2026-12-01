# CloseMatch | Test plan

**Planned, not run.** Assign a reviewer who did not tune the MVP. Record fixture/dataset version and rights, build revision, device/browser if applicable, baseline results, observed result, and reproduction notes.

## Test cases and controls

30 labeled cases: 10 clear matches, 5 duplicate amounts, 5 split payments, 5 unmatched, 5 blurry or incomplete invoices. Add invariants: a payment cannot be confirmed twice and exported rows cannot become spreadsheet formulas.

## Acceptance criteria

Compare exact-amount baseline and MVP on the same input. Report false suggestions, correct suggestions, unreviewed coverage, and review time separately. No ambiguous or incomplete case may auto-confirm.

## Release checks

- [ ] Negative case and unsupported inputs fail cleanly.
- [ ] Demo interaction works from a clean browser or local setup.
- [ ] Independent reviewer can reproduce at least one positive and one negative case.
- [ ] Baseline, limitations and failure examples are visible in the evidence.

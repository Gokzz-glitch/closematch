# CloseMatch | Simulated 40-judge review

**Basis:** an AI simulation using 40 roles across eight groups, not an external panel, independent votes, a scored competition result, or organizer approval.

| Roles | Review group | Rejection question |
|---|---|---|
| 1–5 | User need | Is there a specific operator and a painful repeated task? |
| 6–10 | Market | Would an existing product or a spreadsheet do this well enough? |
| 11–15 | Technical design | Is the core result reproducible, with uncertain inputs handled explicitly? |
| 16–20 | Data quality | Are rights, representative data and holdouts documented? |
| 21–25 | Evaluation | Could a negative result be seen, or does the benchmark only support the pitch? |
| 26–30 | Safety and trust | Could a suggested result cause harm, data exposure or an unintended action? |
| 31–35 | Demo and delivery | Can a judge independently reproduce the important workflow? |
| 36–40 | Rules and claims | Do event rules and independent evidence support the claims? |

## Round 1: Reject original concept as submitted

Reconciliation is already built into accounting products; OCR mistakes and arbitrary tie-breaking create financial cleanup; a synthetic benchmark may flatter the app.

## Correction made to the plan

Narrow to one closeout screen with no bookkeeping setup; make OCR corrections visible and require explicit human confirmation. Compare against both the exact-amount baseline and participants’ current process; stop if the review workflow is not easier.

See the revised [MVP](MVP.md), [tests](TEST-PLAN.md) and [demo](DEMO.md).

## Round 2: Revised plan, conditional green light to test only

Compare exact-amount baseline and MVP on the same input. Report false suggestions, correct suggestions, unreviewed coverage, and review time separately. No ambiguous or incomplete case may auto-confirm.

Do not mark finalist-ready until this is measured, unfavorable outcomes are shown, and the repository, live demo, and pitch agree. See the [deliverables](DELIVERABLES.md). No code, product or demo was tested as part of this review.

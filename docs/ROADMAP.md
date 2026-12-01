# CloseMatch roadmap

**Current state: M1 and M2 implemented as a portfolio build (v0.1.0); M3 pending founder-machine numbers and an independent reviewer.** Role names below are suggestions, not assignments. Deliverable status is tracked in [DELIVERABLES.md](DELIVERABLES.md).

## Goal and scope
Duplicate amounts and split payments make amount-only matches unreliable. Review should show why an item was proposed and what is still uncertain.

**MVP:** Import invoice image and one sample payment CSV schema. OCR produces provisional fields; the operator can correct amount/date/reference. Rank candidates with exact amounts in integer paise and optional date/reference; test bounded split payments. Confirm, reject or leave unmatched; export reviewed results only.

## Milestones and exit gates

### M0 · Portfolio vs. competition decision [done: portfolio build, 2026-12-01]
**Proposed owner:** project lead. Confirm whether to build a standalone portfolio app now or preserve Rack It Up backup eligibility. Keep it docs-only until that choice is explicit.

**Exit:** written scope decision, constraints confirmed, and a named owner for implementation and QA.

### M1 · First end-to-end slice [done]
**Proposed owner:** builder. Take one synthetic invoice image and one CSV; allow OCR correction, show why one payment matched, and require confirmation.

**Exit:** a teammate can reproduce the first slice, including one failure case, from documented steps.

### M2 · Baseline and held-out evaluation [done, see EVIDENCE.md]
**Proposed owner:** QA/data reviewer. Test duplicate amounts, split payments, unreadable inputs, and double allocation using 30 cases. Compare to exact-amount matching and record false suggestions and coverage separately.

**Exit gate:** Compare exact-amount baseline and MVP on the same input. Report false suggestions, correct suggestions, unreviewed coverage, and review time separately. No ambiguous or incomplete case may auto-confirm.

### M3 · Demo package and release review [current]
**Proposed owner:** release/demo lead. Complete a daily close in a clean session and export only confirmed rows. Keep any pilot opt-in and consented.

**Exit:** exact revision, observed QA, limitations, and deliverables agree. An organizer receipt is a separate item, not implied by release readiness.

## Decisions to record
- **In scope:** one end-to-end use case in the [MVP](MVP.md).
- **Hard boundary:** No bank credentials, transfers, or automatic confirmation.
- **Open:** who owns each milestone, data access, and the smallest stack that can meet M1.
- **Pause if:** M0 cannot clear, the baseline is not reproducible, or the dominant risk in [JURY-REVIEW.md](JURY-REVIEW.md) cannot be tested.

## Event reference
Potential [Rack It Up Local Business & Commerce](https://rackitup.karmaenterprises.tech/) fit only if built within event rules; otherwise portfolio-first.

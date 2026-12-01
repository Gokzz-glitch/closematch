# CloseMatch | MVP brief

## Demoable scope

Import invoice image and one sample payment CSV schema. OCR produces provisional fields; the operator can correct amount/date/reference. Rank candidates with exact amounts in integer paise and optional date/reference; test bounded split payments. Confirm, reject or leave unmatched; export reviewed results only.

## Explicit exclusions

No live banking, real money movement, accounting filing advice, accounting-suite sync or auto-approval. Start with synthetic ledgers; never collect bank logins.

## Build sequence, once permitted

1. Freeze the supported input, data rights and a simple baseline. Reserve unseen cases for the final run.
2. Implement one end-to-end flow first; persist evidence for reproducible verdicts and display uncertainty clearly.
3. Finish error states, keyboard access and obvious limits before adding scope.
4. Run the [test plan](TEST-PLAN.md) and repeat the demo from a clean environment.

## Definition of done

Compare exact-amount baseline and MVP on the same input. Report false suggestions, correct suggestions, unreviewed coverage, and review time separately. No ambiguous or incomplete case may auto-confirm.

Planning only. If implemented before the Rack It Up window, treat that implementation as a standalone portfolio build, not an eligible Rack It Up entry.

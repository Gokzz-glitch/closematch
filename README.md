# CloseMatch

**Small-business finance** · Close the day with invoice-to-payment matches a shopkeeper can verify.

> **Status: documentation and research only.** Planning only. If implemented before the Rack It Up window, treat that implementation as a standalone portfolio build, not an eligible Rack It Up entry.

## What we are focusing on

Import invoice image and one sample payment CSV schema. OCR produces provisional fields; the operator can correct amount/date/reference. Rank candidates with exact amounts in integer paise and optional date/reference; test bounded split payments. Confirm, reject or leave unmatched; export reviewed results only.

## Why it matters

Duplicate amounts and split payments make amount-only matches unreliable. Review should show why an item was proposed and what is still uncertain.

**First user:** Owner or bookkeeper of a small shop who reconciles payment exports with paper invoices; start with one shop, one daily close.

## Where to start

- **Team:** [Roadmap and milestone gates](docs/ROADMAP.md)
- **Coding agents:** [Repository instructions](AGENTS.md)
- **Current status:** planning only. The roadmap identifies the first build step and what must be confirmed before coding.

## Start here

1. [Market research](docs/MARKET-RESEARCH.md)
2. [MVP scope and implementation plan](docs/MVP.md)
3. [Simulated 40-judge rejection and corrections](docs/JURY-REVIEW.md)
4. [Validation and QA plan](docs/TEST-PLAN.md)
5. [Three-minute demo outline](docs/DEMO.md)
6. [Deliverables, pitch outline and release gates](docs/DELIVERABLES.md)

## Opportunity and rules

Potential [Rack It Up Local Business & Commerce](https://rackitup.karmaenterprises.tech/) fit only if built within event rules; otherwise portfolio-first.

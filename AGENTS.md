# CloseMatch: contributor and coding-agent guide

## Repository purpose
Close the day with invoice-to-payment matches a shopkeeper can verify.

**Audience:** Owner or bookkeeper of a small shop who reconciles payment exports with paper invoices; start with one shop, one daily close.

## Current state and authority
v0.1.0 is implemented as a standalone portfolio build (project owner's direction, 2026-12-01). It is not an eligible Rack It Up entry. Follow the latest explicit project-owner direction. Do not assume teammates, data access, credential access, or release permission.

## Read in this order
1. [README](README.md) for the problem and navigation.
2. [Roadmap](docs/ROADMAP.md) for the current gate and first deliverable.
3. [MVP scope](docs/MVP.md) for boundaries.
4. [Jury review](docs/JURY-REVIEW.md) and [test plan](docs/TEST-PLAN.md) for known failure modes.

## Implementation rules
- Start with exactly one use case: Take one synthetic invoice image and one CSV; allow OCR correction, show why one payment matched, and require confirmation.
- No bank credentials, transfers, or automatic confirmation.
- Use synthetic or rights-cleared inputs. Keep secrets and private raw data out of Git. Explain uncertainty and fail conservatively.
- Verify the public-facing or local entry point from a clean environment and record commands, observed results, revision, and unresolved failures. Do not report unrun tests as passes.
- Do not publish, deploy externally, submit to an organizer, or invite collaborators solely because this plan exists.

## Current check
- `make test` (or `python -m pytest -q`): unit, invariant and end-to-end web tests. The web tests need Tesseract.
- `make eval`: regenerates `docs/EVIDENCE.md` from the held-out seed. Commit it only from a clean tree so the revision is not `-dirty`.
- `docker compose build && docker compose run --rm closematch python -m pytest -q`: the same suite in the shipped image.
- Never tune the matcher against the held-out seed (`HELDOUT_SEED`); use `--seed 7` (dev).
- Keep the invariants: integer paise only, no auto-confirm, no double allocation, reviewed-only export, formula-safe CSV.

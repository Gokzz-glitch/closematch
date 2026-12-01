# CloseMatch: contributor and coding-agent guide

## Repository purpose
Close the day with invoice-to-payment matches a shopkeeper can verify.

**Audience:** Owner or bookkeeper of a small shop who reconciles payment exports with paper invoices; start with one shop, one daily close.

## Current state and authority
This is a private planning repository; implementation is not authorized by this file. Follow the latest explicit project-owner direction and official event rules. Planning only. If implemented before the Rack It Up window, treat that implementation as a standalone portfolio build, not an eligible Rack It Up entry. Do not assume teammates, data access, credential access, or release permission.

## Read in this order
1. [README](README.md) for the problem and navigation.
2. [Roadmap](docs/ROADMAP.md) for the current gate and first deliverable.
3. [MVP scope](docs/MVP.md) for boundaries.
4. [Jury review](docs/JURY-REVIEW.md) and [test plan](docs/TEST-PLAN.md) for known failure modes.

## If implementation becomes authorized
- Start with exactly one use case: Take one synthetic invoice image and one CSV; allow OCR correction, show why one payment matched, and require confirmation.
- No bank credentials, transfers, or automatic confirmation.
- Use synthetic or rights-cleared inputs. Keep secrets and private raw data out of Git. Explain uncertainty and fail conservatively.
- Verify the public-facing or local entry point from a clean environment and record commands, observed results, revision, and unresolved failures. Do not report unrun tests as passes.
- Do not publish, deploy externally, submit to an organizer, or invite collaborators solely because this plan exists.

## Current check
No app build command or runtime suite exists yet. For documentation, verify Markdown links, preserve the README navigation, and keep roadmap status consistent with the evidence.

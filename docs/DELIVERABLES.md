# CloseMatch | Deliverables and verification

## Included now

- [x] Overview, target user, and problem framing
- [x] Source-linked market research and competitor comparison
- [x] MVP scope and exclusions
- [x] Simulated 40-judge rejection and revised concept
- [x] QA plan and acceptance gates
- [x] Three-minute demo outline
- [x] Pitch outline and release checklist (below)

## Pitch outline

1. **Problem:** Duplicate amounts and split payments make amount-only matches unreliable. Review should show why an item was proposed and what is still uncertain.
2. **User:** Owner or bookkeeper of a small shop who reconciles payment exports with paper invoices; start with one shop, one daily close.
3. **Solution:** Close the day with invoice-to-payment matches a shopkeeper can verify.
4. **Proof:** Compare exact-amount baseline and MVP on the same input. Report false suggestions, correct suggestions, unreviewed coverage, and review time separately. No ambiguous or incomplete case may auto-confirm.
5. **Close:** exact build, trial instructions, limitations, and the next validation step.

## Produce only when permitted and applicable

- [x] Working source, setup steps, and placeholder configuration if needed; no secrets (gitleaks v8.24.0 over full history: no leaks)
- [x] Rights-cleared or synthetic fixtures and baseline evidence (`closematch/fixtures.py`, `docs/EVIDENCE.md`)
- [x] Executed QA receipt tied to exact revision (`docs/EVIDENCE.md`)
- [ ] Slides / PDF built from verified claims
- [ ] Actual demo video and independently verified playback
- [ ] Live link if required; verify signed-out access and the core task
- [ ] Disclosure of tools, prior work, data, and limitations as applicable
- [ ] Organizer receipt only after authorized submission

Potential [Rack It Up Local Business & Commerce](https://rackitup.karmaenterprises.tech/) fit only if built within event rules; otherwise portfolio-first.

Implemented as a standalone portfolio build (v0.1.0), not an eligible Rack It Up entry. The demo GIF in `docs/media/demo.gif` is a scripted screen capture, not the three-minute video.

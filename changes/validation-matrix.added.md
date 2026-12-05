- **A generated validation matrix, measured at each release cut (#413, tier M, 2026-12-05).**
  `docs/20_theory/VALIDATION.md` lists every printed figure each oracle gate
  asserts: page, printed, computed, Δ, tolerance and its reason.
  `scripts/build_validation.py` writes it; a guard keeps it on the latest
  release, so the tagged tree is the release's verification baseline.

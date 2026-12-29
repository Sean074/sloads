# `concept_regional_jet.project.json` — data sources register

**A constructed test fixture, not an airplane.** The "RJ-50", a 50-seat regional
jet (MTOW 33,000 lb, two engines, `certification_basis` `part25`), written as
the full-airframe concept reference. No value in the file is cited to a
published document, and no number it produces is evidence about any real
airplane.

**What it is for.** It is the one concept fixture with every component entered:
wing, aileron, horizontal and vertical tail, elevator, rudder, fuselage outline
and landing gear. It is the flagship of the solver round-trip
(`tests/test_sbeam_roundtrip.py`, `MATRIX` and `LRA_SOLVE_MATRIX`), and its
dive speed comes from the Mach-margin route.

For a fixture built from published data, see
[`atr42_300.sources.md`](atr42_300.sources.md) and
[`baron_58.sources.md`](baron_58.sources.md).

## At #487 (2026-12-28): the tail loads use the distributed inertia

Total tail load, lb LIMIT:

| Condition | Was | Now |
|---|---|---|
| CHECKED MAN UP, DN | 2,509, -5,549 | 2,606, -5,588 (+3.9 %, +0.7 %) |
| SIDE GUST | 7,083 | 7,087 (+0.1 %) |

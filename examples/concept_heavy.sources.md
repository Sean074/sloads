# `concept_heavy.project.json` — data sources register

**A constructed test fixture, not an airplane.** A 10-place commuter twin above
the Part 23 weight limit (MTOW 18,000 lb, category C), written to exercise
concept mode. No value in the file is cited to a published document, and no
number it produces is evidence about any real airplane.

**What it is for.**

- A wing whose load case names only a V-n case reference, so its cards come from
  the derived lift-coefficient and speed route (`tests/test_sbeam_roundtrip.py`,
  `WING_MATRIX`).
- A concentrated wing item offset in two directions: a 600 lb store per side.
- A weight above 12,500 lb on the Part 23 method.

**What it leaves out, by design.** The geometry is the wing alone: no fuselage
outline, empennage or landing gear. The LRA beam-model exporter therefore
**refuses** it on the side-of-body datum
(`tests/test_lra_model.py::test_missing_data_refuses_with_the_datum_named`).
The refusal is the tested behaviour, not a defect in the fixture.

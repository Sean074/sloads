# Scorecard

> **Generated file — do not edit by hand.** Produced by [`scripts/scorecard.py`](../../scripts/scorecard.py) from the examples, the tests that check them and the validation matrix.

What runs for each example, from its project file to the deck a stress team is handed, and how far each check of it is independent of sloads. Start here; the long record per module, every printed figure with its difference and tolerance, is the [Validation Matrix](../20_theory/VALIDATION.md).

## What runs

*Modules* counts the registered modules that run on the project, of 23; a module that lacks its input does not run, and one that refuses an input says why. *Package* is the issue package's files (report, case index, load files). *LRA deck* is the beam model deck, one subcase a delivered case. *Cases* are the balanced cases delivered. *Worst residual* is the largest pre-closure residual the deck states, force over n*W and pitching moment over n*W*MAC, over the cases the residual gate judges; the ground, tail, powered, engine-mount and engine-out families carry an applied load in full there, and a case whose body axial force was clamped is gated on its own measured value (`modules/balance/queries.py`). A package or deck with a judged case past the 2.5 % force acceptance is refused; the pitch gate is 1 %.

| Example | What it is | Modules | Package | LRA deck | Cases | Worst residual, force | Worst residual, pitch | Cases judged, clamped |
|---|---|---:|---|---|---:|---:|---:|---|
| `atr42_300` | The concept-mode turboprop twin | 23 | 129 files | 120 subcases | 120 | 2.419 % (PHAA-P) | 0.297 % | 35, 2 |
| `baron_58` | The oracle GUI user guide's worked twin (design note 34, UG-9) | 23 | 113 files | 90 subcases | 90 | 1.172 % (NLAA-P) | 0.075 % | 33, 0 |
| `concept_heavy` | A constructed test fixture, not an airplane: a 10-place commuter twin above the Part 23 weight limit | 12 | 47 files | refused: no side of body resolves (no entered sob_y_in and no fuselage width) | 9 | 1.214 % (PHAA) | 0.515 % | 8, 1 |
| `concept_regional_jet` | A constructed test fixture, not an airplane: the "RJ-50", a 50-seat regional jet | 22 | 104 files | 83 subcases | 83 | 1.001 % (NLAA) | 0.087 % | 16, 4 |
| `ga6_normal` | The Appendix A GA-6 single of Ref 1 (McMaster's manual, `FAR23Loads_Code.pdf`) | 22 | 106 files | 67 subcases | 67 | 0.979 % (FDDN) | 0.114 % | 24, 0 |

Modules that do not run for want of input:

- `atr42_300`: none.
- `baron_58`: none.
- `concept_heavy`: `aileron`, `balloads`, `landing`, `tail_span`, `engine`, `flap`, `mach_limit`, `one_engine_out`, `tab`, `taildist`, `weight_envelope`.
- `concept_regional_jet`: `one_engine_out`.
- `ga6_normal`: `one_engine_out`.

## The validation layers

In the terms of process rule 2 (`docs/10_standard/00_process_standard_P1.md`): an **independent source** is a closed form, a printed oracle or a reference program; a **physics closure** is a law the result must obey, here scored outside the code under test; a check that shows only that the output agrees with itself or with an earlier run is **consistency only**. The sbeam solve is [`test_the_lra_model_solves_and_reacts_only_the_residual`](../../tests/test_sbeam_roundtrip.py); the digests are `tests/fixtures_imperial/digests.json`; the package check is [`test_package_matches_deck.py`](../../tests/test_package_matches_deck.py).

| Example | Independent source | Physics closure | Consistency only |
|---|---|---|---|
| `atr42_300` | reference program: `airloads`, the span-load shape on the atr42_300 wing against OpenVSP's VSPAERO, a vortex-lattice solver | solved in sbeam, free-free, reactions zero (Imperial and SI) | 60 Imperial channels frozen by digest; package files match the deck |
| `baron_58` | none | solved in sbeam, free-free, reactions zero (Imperial and SI) | 60 Imperial channels frozen by digest; package files match the deck |
| `concept_heavy` | none | not solved: no deck is written | 31 Imperial channels frozen by digest; package files match the deck |
| `concept_regional_jet` | none | solved in sbeam, free-free, reactions zero (Imperial; the SI deck is refused by sbeam's condition heuristic) | 58 Imperial channels frozen by digest; package files match the deck |
| `ga6_normal` | printed oracle: 807 figures of Reference 1 Appendix A over 18 modules, 112 of them allowed wider than ±0.1 % with a stated reason | solved in sbeam, free-free, reactions zero (Imperial; the SI deck is refused by sbeam's condition heuristic) | 58 Imperial channels frozen by digest; package files match the deck |

## Per module

From the [Validation Matrix](../20_theory/VALIDATION.md), measured on sloads 0.12.1. Of the 23 registered modules, 18 are oracle-locked, with 807 printed figures, and 17 of those have an independent physics closure beside the figure (the others state why none can exist); 5 are closure-locked, having no printed figure; 1 is compared with a source sloads does not contain: `airloads`. Gates passed: 23 of 23.

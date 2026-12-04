# The exported decks are standard NASTRAN bulk data (design note 81; #436)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: SHIPPED 2026-12-04 (#436).** AGREED the same day: the owner ruled in session, under the solo profile
(rule 1's working-alone branch): every recommendation in §4 is agreed as written. PROPOSED
the same day, drafted from #436 and a measurement of every deck the suite exports. Amends note 56 (the export contract). Closes the #400 class.

**Scope.** #436 was raised because the mass files use `MASSSET` with a meaning only an old
sbeam reads. Measuring the decks found two more defects, and one is in the primary
deliverable: **the LRA beam deck breaks MSC's SUBCASE rule, and sbeam v0.4.0 and v0.4.2
refuse it.** This note makes every exported deck follow the MSC manual, adds pyNastran as a
second reader in CI, and moves the sbeam pin.

Out of scope:
- any load, mass, case id or `SUBCASE` number (none changes);
- the unconnected mass grids (note 56 D-56.6 stands);
- a run in MSC Nastran itself: no licence is available, so "standard" means the manual's
  text, pyNastran and sbeam.

Authority: *MSC Nastran 2024.1 Quick Reference Guide* ("QRG"; PDF page numbers).
Conventions: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md) §1 (deck frame; inertia never
applied twice), §3 (LIMIT, the factor stated per subcase), §4 (deck-side case identity).

## 1. What was measured

Every example project, both unit systems: 10 LRA decks (722 subcases; `concept_heavy` is
refused by design) and 12 each of the mass, mass-check and OEW files.

| # | Finding | Rule | Extent |
|---|---|---|---|
| **M-1** | **`SUBCASE` ids are not in ascending order.** | Each must be greater than all before it (QRG p.651). | All 10 LRA decks; 13 to 18 descents in each. |
| **M-2** | **`CONM2` puts `I11` in field 9.** That field is blank; `I11` starts the continuation (QRG p.1449). Every inertia is read one place off, or dropped. | QRG p.1449, p.1049. | All 912 cards. Non-zero inertias: 11 cards in `ga6_normal`, 3 in `baron_58`. Mass and CG are unaffected. |
| **M-3** | **`MASSSET` is written in sbeam's old layout.** In MSC it is a combination of mass increments. | QRG p.482, p.2018. | Every mass and mass-check file. |
| **M-4** | **No `CEND`.** MSC inserts one (QRG p.150), but pyNastran then finds no subcases. | — | Every deck with case control. |
| **M-5** | **`TITLE` lines run to 167 columns.** | Case control lines are 72 columns (QRG p.209). | 378 lines. |

The round-trip gate on sbeam v0.4.0 and on v0.4.2: **21 failed, 9 passed, 2 xfailed**. 12
failures are M-2 and 9 are M-1; M-3 is hidden behind M-2. The other cards (`GRID`, `MAT1`,
`PBAR`, `CBAR`, `RBE2`, `SPC1`, `FORCE`, `MOMENT`, `GRAV`) were read by pyNastran without error.

A scratch rewrite of the same decks with M-1 to M-4 corrected gave:
- sbeam v0.4.0 and v0.4.2 recover all 66 payload cases' mass and CG to **1.2e-7**, the
  precision of the printed cards;
- all 722 LRA subcases solve, with displacements, reactions and bar forces **identical** to
  the pinned sbeam's on today's decks;
- pyNastran 1.4.1 reads the inertias, the subcases and the mass sections.

## 2. Decisions

| # | Decision | Rationale |
|---|---|---|
| **D-81.1** | **A payload case is an MSC mass combination.** The always-aboard `CONM2`s are the base. Each overlay `CONM2` sits in its own `BEGIN MASSID` section. One `MASSSET` per payload case adds the base and the sections it carries, every scale factor 1.0 (Q1). | It is today's baseline-plus-overlay split, card for card. Combinations only add, and so does the current writer. |
| **D-81.2** | **The section's `MASSID` is its `CONM2`'s EID.** `MASSSET` ids stay 9301+. | Increment and combination ids must differ (QRG p.2018); the EID bands already exclude 9301–9400. No new band. |
| **D-81.3** | **Mass sections come last in the file, and the header says so.** All `GRID`s stay in the main bulk data. | Everything after `BEGIN MASSID` belongs to that section, and MSC ignores grids there (QRG p.482). A `_mass.bdf` must be included last. |
| **D-81.4** | **`CONM2` is written on two lines**, inertias on the continuation, by the one owner `_conm2_line`. | M-2. Covers the mass, mass-check and OEW files together. |
| **D-81.5** | **Cases are sorted by `SUBCASE` id once, before anything is written**, in both the LRA and the assembled deck. The case map and the load blocks follow the same order. | M-1. The ids are minted from the case id (CONVENTIONS §4) and do not move; only the order does. |
| **D-81.6** | **`CEND` is written, and `TITLE` is held to 72 columns.** The full case label stays in the `$` case map. | M-4, M-5. |
| **D-81.7** | **The mass-check deck asks for the weight table: `PARAM, GRDPNT, 0`.** | MSC prints none by default (QRG p.885), and the table is that deck's purpose. |
| **D-81.8** | **The 8-character `MASSSET` label and its uniqueness rule are removed**, with `mass_case_rows`. The section `LABEL` carries the item name and the subcase `LABEL` the case name. | MSC's card has no label field. Neither function has a caller outside `mass_cards.py`; `PROGRAM_SPEC.md` and `SUMMARY_REPORT.md` still describe one and are corrected. |
| **D-81.9** | **pyNastran reads every exported deck in CI**, in its own job with its own pins (1.4.1 needs numpy below 2). It is a test-only dependency. Values are compared with the model sloads wrote from, not with the deck text. | The sbeam #83 pattern. A reader sloads does not own catches what M-1 to M-5 show sbeam alone did not. |
| **D-81.10** | **The sbeam pin moves to v0.4.2** (`1a30858`), still by commit (Q2). The gate reads the renamed bar-force fields: `shear1`→`v1`, `shear2`→`v2`, `bm1_a`→`m2_a`, `bm2_a`→`−m1_a`. | Measured exact over 69,894 bar results. |

## 3. Gates

| Gate | Statement | Expected numbers |
|---|---|---|
| **G-81.1** | **pyNastran reads every exported deck**, every project, both systems: no parse error, and the only card stored unread is the bulk `MASSSET`. | 10 LRA decks, 12 of each mass file. |
| **G-81.2** | **Field agreement.** Grids, loads, sections, masses, offsets and all six inertias equal the sloads model at the printed precision. | rel 1e-6. `ga6_normal` reads 11 non-zero inertia cards, `baron_58` 3; today, 0. |
| **G-81.3** | **`SUBCASE` ids strictly ascend** in every deck, and the set of ids equals the parent commit's. A text gate, because pyNastran accepts M-1. | 0 descents; today, 13 to 18. |
| **G-81.4** | **Payload cases.** sbeam recovers each case's mass and CG from the file as shipped. This is the check on the `MASSSET` fields pyNastran does not read. | 66 cases, rel 1e-6 (measured 1.2e-7). |
| **G-81.5** | **No load moves.** Per `SUBCASE`, the `FORCE`/`MOMENT` cards are identical to the parent commit's; G-OR-72 and G-OR-73 stay green. | Byte-identical cards. |
| **G-81.6** | **Same solution.** `ga6_normal` and the ATR decks solve on the new pin with the parent's reactions and bar forces. | ±1e-9 (measured identical). |
| **G-81.7** | **`pytest -m roundtrip` is green on the new pin**, and #400 closes on the next green weekly run. | 0 failures; today, 21. |
| **G-81.8** | **Mutations.** Moving `I11` back to field 9 fails G-81.2; swapping two `SUBCASE` blocks fails G-81.3; dropping one `MASSSET` term fails G-81.4. | Each fails by name. |

## 4. Questions

| # | Question | Recommendation |
|---|---|---|
| **Q1** — ruled **one file using `MASSSET`** | **One file using `MASSSET`, or one plain file per payload case?** Plain files (`GRID` and `CONM2` only) need no `MASSSET`, so any NASTRAN reader takes them and pyNastran checks every field. They cost up to 8 files per project and lose the per-case `SUBCASE`. `MASSSET` needs a solver with mass combinations, and pyNastran reads its sections only with a non-default parser option. | **One file using `MASSSET`.** It keeps one artifact and today's ids, and sbeam already reads it (sbeam #102). The plain OEW file remains for any other solver. |
| **Q2** — ruled **v0.4.2** | **Pin sbeam v0.4.0, as #436 says, or v0.4.2?** | **v0.4.2.** It is the latest release and gave the same results as v0.4.0 on every deck. |
| **Q3** — ruled **wait for 0.12.0** | **Do M-1 and M-2 wait for 0.12.0?** v0.11.0 is released with both. | **Yes, wait.** No load, mass or CG is wrong. If a stress team is using a v0.11.0 deck in MSC Nastran now, release the two fixes first as a patch. |

## 5. Closure (tier L)

`PROGRAM_SPEC.md` and `PROJECT_GUIDE.md` export sections, `SUMMARY_REPORT.md`,
`CAPABILITIES.md` and `CONVENTIONS.md` §4 restated; the QRG cited in `00_theory_sources.md`;
note 56 gains a pointer here; this note flipped to shipped.

As built: the loads file for an imported model (`lra_import`) follows the same case order.
The gates are `tests/test_nastran_conformance.py` (G-81.1 to G-81.3, G-81.8) and
`tests/test_sbeam_roundtrip.py` (G-81.4, G-81.6 to G-81.8). G-81.5 was measured at the build:
the load, grid and element cards of all 46 files are identical to the parent commit's.

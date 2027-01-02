# Chapter 11 — Export and the sbeam Bridge

## Scope

The delivery boundary: `FORCE`/`MOMENT`/`CONM2` bulk data for the sbeam solver, the
coordinate mapping, the consistent-unit solver channel, and the two gates that hold the
deliverable itself: equilibrium re-derived from the emitted card text, and an independent
solve of the deck as it ships.

**What ships.** One solver deck, the **LRA beam model** of the whole free-free airplane,
plus the **CONM2 mass model**, which is a mass statement rather than a solve (chapter 10).
The assembled balanced load set, each load at its own position, stays inside the package:
it is what the beam model's re-aggregated set is checked against.

## Method

Code: `export.lra_model.build_lra_model`

`build_lra_model` builds the skeleton of the deck: geometry and topology, no loads and no
units. Node lines run on the load reference axes (the assumed elastic axis at each
surface's entered `ref_axis_pct`, about which torsion is taken), joined by `CBAR` chains;
one rigid wing post stands at the wing station; rigid elements tie the attachments, the
gear and the engines. Named nodes carry a `$ SLOADS-NODE <family> <side>` tag, the identity
contract an imported model is mapped by. The sections are placeholder `PBAR`/`MAT1` pairs,
one per section family and identical: only the **determinate** paths give honest internal
loads (the wing outboard of each side-of-body node, the fin, the two body cantilever sums
at the spar grids, the wing reaction through the post, and the rigid gear and engine
links). The box between the spars is a load path and reports nothing (chapter 6). sloads
takes no section input; a sizing tool overwrites the four section pairs with its own. Each
missing datum is refused with the datum named, because "enter it" is the fix, never a
default; a joint the geometry places by rule is written as `ASSUMED` in the deck
(`sloads/export/lra_model.py`).

The balanced cases' load sets (chapter 9) are then transferred onto the nodes by the
lumping rule, which moves no resultant, and written as one SOL 101 deck
(`lra_model.lra_model_bdf`). A statically determinate support, one node with six DOF on
the forward fuselage chain and touched by no rigid element, carries whatever each case
fails to balance: the free-free proof.

### The contract in one place

- **The frame is the identity.** sloads axes are already NASTRAN basic CID 0, and
  `export/coordinates.py` is the only place anything is multiplied on the way out
  (chapter 2 §2.1).
- **Solver decks use the consistent-unit channel** (N·mm, MPa in SI; all-1.0 Imperial
  except mass), resolved once per bundle; every file states its unit set in band
  (chapter 2 §2.6).
- **Every load is LIMIT and every deck states, per subcase, the factor it did not apply**
  (chapter 2 §2.7). Closure is exact rather than scaled, and the assembled reference set's
  resultant is asserted against `nz × W` *without* the factor, the one check the
  scale-invariant gates structurally cannot provide. It is asserted on the internal
  assembled set, where that load set is held at full precision; the shipped beam deck
  inherits the basis, because its cards are the same set re-aggregated.
- **Subcase identity derives from the case id**, never from position in an export
  (chapter 2 §2.8).
- **Beam torsion is not rigid-body moment.** The wing's `MOMENT` cards carry each strip's
  *free* torsion at its own node, so the sweep and dihedral transfer of the outboard shear
  is the solver's to generate (`CONVENTIONS.md` §1).

## Assumptions and limitations

- **No cut model ships.** The deck is the whole airplane, so it has one reference and no
  cut reaction to double-apply. The invariant `Σ FORCE = n·W` holds for the whole airplane
  only: a component cut closes to its own cut loads (the body to zero, the wing root to its
  root shear, which is not `n·W/2`), and the antisymmetric cases cannot be doubled.
- **The beam mesh is a discretisation, and it costs something.** The beam's nodes are
  decided from geometry, not from the load stations, so the distributed set is
  re-aggregated onto them by the lumping transfer. That moves no resultant (a gate), but it
  does move the *internal* load at a cut. How much, per surface and per channel, is
  published rather than assumed: oracle report Appendix G, and `00_theory_sources.md`
  *The lumping rule*.
- **The solver has no inertia relief in SOL 101**, so the free-free deck carries a
  statically determinate support; "reactions ≈ 0" is the free-free proof, computed from
  geometry sbeam derives itself (Validation).
- **`GRAV` makes no rotational inertia load** (sbeam has no `RFORCE`). The rotational field
  is checked on sbeam's mass matrix instead, grid by grid (chapter 10, Validation).
- **The placeholder sections make the indeterminate paths meaningless.** The h-tail span
  between its two attachments (conventional layout) depends on the placeholder stiffness.

## Worked example

The LRA deck of Appendix A's six-place single, written by

    .venv/bin/python cli.py --export-sbeam <prefix> --export-target lra examples/ga6_normal.project.json

to `<prefix>.lra_model.bdf`, with the case index, `data/case_index.csv`, from the same
project's issue package. The excerpts below are from that deck, trimmed with `...`.

**The header** states the basis once for every case, before `SOL 101`:

```text
$ BASIS: All loads reported here are LIMIT -- the safety factor is stated but NOT applied,
$ anywhere in sloads, including the exported sbeam deck. APPLY IT IN THE SIZING ANALYSIS.
$ Every case states its factor in an 'SF' column or an 'SF=' marker; the default is 1.5
$ per 14 CFR 23.303, ...
```

**The case map** names every subcase by its case id, condition and loading, with the V-n
run it came from:

```text
$ ------------------------------------------------- CASE MAP
$ SUBCASE 5101 = W-01 -- PHAA -- CG2 -- Nz 3.8016 stated, 3.79068 in the
$     inertia set -- run STALL +N, CG2, 0 ft, CRUISE
...
$ SUBCASE 5615 = LG-15 -- braked roll (nose down) -- fwd light -- Nz
...
$ SUBCASE 8303 = VT-03L -- YAW 15 NEUTRAL-L -- CG1 -- ...
```

Below it, CONDITIONS NOT ASSEMBLED lists every SELECT condition the deck does not carry,
and why: a fuselage condition that is the same flight condition as a wing case (F-01 is
W-03's point), the reflected side-load twins, the supplementary nose-wheel family, the
engine side load and the control-surface loads, each delivered elsewhere.

**The subcase structure.** The case control holds one `SUBCASE` per case, in ascending id
order:

```text
SUBCASE 5101
  LABEL = W-01
  TITLE = W-01 PHAA (Nz=3.8016, CG2)
  SPC = 1
  LOAD = 5101
  DISPLACEMENT = ALL
  SPCFORCE = ALL
  FORCE = ALL
```

The `SUBCASE` integer and the `LOAD` set id are one number derived from the case id
(`case_ids.balanced_subcase_id`): a symmetric case in the 5000 block (`W-01` → 5101), a
starboard case in 7000 and a port case in 8000 (`VT-03L` → 8303). The `LABEL` *is* the case
id. The `TITLE`'s `Nz` is the case's stated load factor; the inertia set, with its closure
field, carries the second figure the case map prints.

**The join to the case index.** A stress engineer joins a subcase to its definition by the
`LABEL`, the key `ID` of `case_index.csv`:

```text
ID,LOAD/SUBCASE (component),LOAD/SUBCASE (assembled),Component,Condition,Load type,V-n case,Run,Config,CG,Speed (kt),Altitude (ft),FAR,SF
W-01,101,5101,wing,PHAA,PHAA,22,STALL +N,CRUISE,CG2,117.5,0.0,23.333(b)(1),1.500
LG-15,615,5615,landing_gear,braked roll (nose down) (case 15),BRAKED ROLL NOSE DOWN,,,,fwd light,,,23.493,1.500
VT-03L,,8303,vtail,YAW 15 NEUTRAL,YAW 15 NEUTRAL,14,BAL A,CRUISE,CG1,121.3,0.0,23.441(a)(3),1.500
```

The deck's `SUBCASE` is the `LOAD/SUBCASE (assembled)` column; the component column is the
id the same case has in the component files, and is blank for a handed twin, which exists
only in the assembled model (`CONVENTIONS.md` §4). `V-n case` is the row of
`vn_conditions.csv` the flight case was taken from; a ground case has none. `SF` is the
factor the case states and nothing has applied.

**Where the safety factor is stated.** The `$` comment above each load set states it for
that set, beside what the set's closure field is:

```text
$ LRA model case W-01 -- PHAA, SID 5101: the balanced case's load set
$ transferred onto the beam nodes. Loads are LIMIT. The 14 CFR 23.303
$ safety factor SF=1.5 is NOT applied here -- apply it in the sizing
$ analysis. Identical resultant to the assembled set by the transfer
$ rule (note 25 LM-1). Closure field = the pre-closure residual, 0.29 %
$ of n*W, spread over the masses as a rigid-body relief field on the
$ members that carry them (acceptance 2.5 %; a case past it is refused,
$ not written). ...
FORCE, 5101, 20002, 0, 1.0, -6.189482E+01, 0.000000E+00, 3.646061E+02
MOMENT, 5101, 20002, 0, 1.0, 1.023296E+03, 4.490191E+03, 1.737127E+02
...
```

Every `FORCE` and `MOMENT` card carries the scale `1.0`: the vector on the card is the
limit load. A ground case's comment states instead that its closure field is the inertia
set and no residual remains. The constraint is one `SPC1` with six DOF at grid 22012, the
determinate support.

**How the stress engineer applies 1.5.** The contract is that the sizing step applies the
factor, reading it per case (`CONVENTIONS.md` §3: the deck "states, per subcase, the
factor it did not apply … and the recipient applies it"). In sbeam the card for that is
`LOAD`, a linear combination of `FORCE`/`MOMENT` sets whose applied load is
`S × Σ(Sᵢ × Loadᵢ)`, and the case-control `LOAD` may select it
(sbeam `docs/10_standard/02_card_reference.md`, *LOAD — Load Superposition* and the
case-control table). For W-01, a new set under a set id no other card uses:

```text
LOAD, <sid>, 1.5, 1.0, 5101
```

and `LOAD = <sid>` in `SUBCASE 5101`. The factor is the case's own `SF`, from the comment
or the case index, not a constant: the load-type table may state another, and an
already-ultimate case (14 CFR 23.367(a)(2), none on this single-engine airplane) states its
own factor and takes nothing further. Only loads are factored: the `Nz` in the titles and
the geometry, masses and inertias stay as written (`CONVENTIONS.md` §3, *Loads only*).

```check
from sloads import case_ids
from sloads.export.lra_model import lra_model_bdf, build_lra_model
from sloads.modules.balance import build_balanced_cases
ga6 = example("ga6_normal")
cases = {(c.case_ref.case_id, c.hand): c for c in build_balanced_cases(ga6)}
w01 = cases[("W-01", "")]
len(cases)  ->  67
case_ids.balanced_subcase_id("W-01")  ->  5101
case_ids.balanced_subcase_id("LG-15")  ->  5615
case_ids.balanced_subcase_id("VT-03L")  ->  8303
case_ids.subcase_id("W-01")  ->  101
w01.vn_case  ->  22
w01.nz  ->  3.8016
w01.nz + w01.delta_n  ->  3.79068
100 * w01.force_residual_fraction  ->  0.29
w01.safety_factor  ->  1.5
max(c.safety_factor for c in cases.values())  ->  1.5
min(c.safety_factor for c in cases.values())  ->  1.5
deck = lra_model_bdf(ga6)
deck.count("\nSUBCASE ")  ->  67
float(next(l for l in deck.splitlines() if l.startswith("FORCE, 5101, 20002,")).split(",")[-1])  ->  364.6061
build_lra_model(ga6).support_gid  ->  22012
```

## Validation

**The export-boundary closure gate** reads the deliverable itself, the deck a solver reads
rather than the objects it was rendered from (P1 rule 2: concept mode has no printed
oracle). `sloads/export/equilibrium.py` re-derives Σ`FORCE` and Σ`MOMENT` **from the
emitted card text**, and `tests/test_export_equilibrium.py` sweeps every shipped example in
both unit systems. The identities are properties of the applied load set, whatever file
carries it:

| Set | Force closure | Moment closure | Basis |
|---|---|---|---|
| Wing | Σ`FORCE`.Fz/Fx = root `Sz`/`Sx` | the full rigid-body `m` about the root station = root `Mxx`/`Myy`/`−Mzz`, at every station | Ch 14 (net loads); WINGINER quadrature |
| Body | Σ`FORCE`.Fz = 0 | Σ`FORCE` moment about the aft-most `GRID` = 0 | Ch 15 p103: the fuselage beam is free-free |
| Tail | Σ`FORCE` = `LT25`+`LT50` on the surface's normal axis (h-tail `Fz`, fin `Fy`) | chordwise first moment = the profile's own | Ch 10 |
| Control | Σ`FORCE`.Fz = critical load | — (chord-fraction profile) | AILERON, FLAPLOAD, TABLOADS |

The wing's six-component resultant reproduces `Sx`/`Sz`/`Mxx`/`Myy`/`−Mzz` at every
station of every case to machine precision
(`tests/test_applied.py::test_the_applied_set_reproduces_the_whole_vmt_at_every_station`;
from the deck's own text,
`tests/test_export_equilibrium.py::test_wing_deck_reproduces_the_station_table_at_every_node`).

Tolerances have one owner (`equilibrium.REL_TOL`, `ZERO_REL_TOL`): `1e-4` relative against
a non-zero target, and against a **zero** target `1e-6 × Σ|term| + 1e-3` in deck units,
summed rather than maxed, because the error bounded is accumulated `%.6E` card truncation
(about 5e-7 per card). A moment term is summed **before** the cross product cancels, and
against the absolute coordinate the card format rounds rather than the arm: a swept,
dihedralled wing's torsion is a small difference of two large products.

**The solver round trip** hands the deck to another program. Where no printed oracle
exists, an independent consumer reproducing the numbers is the strongest substitute, and
it is the only form that covers whether the deliverable is solvable at all. sbeam parses
and solves the deck exactly as it ships (`parse_bdf`, `run_sol101`), and
`tests/test_sbeam_roundtrip.py` asserts on the shipped examples, in both unit systems, that
the deck solves and **all six** reaction components at the determinate support are zero,
and that the named-node internal loads are the cut-side sums. "Reactions ≈ 0" is the
free-free proof: the support carries exactly the residual the applied set fails to
balance, computed from the lever arms *sbeam* derives from the deck's `GRID` cards, so a
geometry error no card sum can see shows here. Comparisons are never made on a root-node
moment, because a clamped node offset from station 0 does not react station 0's moment.
The two gates share `equilibrium.closes`, so they cannot disagree about what "equal" means.

**The gate is shown to bite.** Mutation tests assert it *fails* on two subcases' `LOAD` ids
swapped, one `GRID` displaced (which leaves every force sum closing exactly, so only the
solve catches it), a flipped fin load, and a dropped mass increment.

**The basis statement is gated.** Every deck and its companion document states the factor
it did not apply (G-OR-73, `tests/test_deck_basis.py`); no path in `sloads/` multiplies a
load by a factor (G-OR-71, `tests/test_limit_channel.py`); the assembled set's resultant is
`nz × W` (G-OR-72). The case header's wording is `tests/test_lra_model.py` and
`tests/test_deck_text.py`; the package's files and the deck name the same cases
(`tests/test_package_matches_deck.py`, `tests/test_case_lookup.py`).

Standing: [`SCORECARD.md`](../60_guide/SCORECARD.md) and
[`VALIDATION.md`](VALIDATION.md). The retired per-component decks, the wrapped-deck
harness and the findings recorded along the way are in the
[record](../90_record/68_ch11_export_sbeam_record.md).

## Sources

- `CONVENTIONS.md` §1 to §4: the frame, units, LIMIT and case-identity contracts the export
  honours.
- Reference 1 ([MCMASTER-1996]) Ch 10, Ch 14, Ch 15 p103 (the closure identities' bases).
- sbeam `docs/10_standard/02_card_reference.md`: `FORCE`, `MOMENT`, `LOAD`, `SUBCASE`,
  `LABEL` (the recipient's cards).
- Design notes: [56](../25_notes/56_export_reduction_note.md) (one solver deck: D-56.2 the
  per-component decks deleted, D-56.4 and D-56.9 the mesh, D-56.8 the assembled deck kept
  inside); [24](../25_notes/24_lra_beam_model_review_note.md) (the LRA beam, R-1, R-7c,
  R-7d); the missing-datum refusals and the named-node tags are decisions BM-3, LM-4 and
  BM-5 and the transfer is lumping rule LM-1, as `lra_model` and the deck cite them;
  [46](../25_notes/46_applied_wing_load_set_note.md) (the wing's free-torsion cards,
  OR-67, OR-68); [49](../25_notes/49_stated_never_applied_note.md) (stated, never applied:
  OR-116, OR-117); [17](../25_notes/17_sbeam_roundtrip_ci_harness_plan.md) (the round-trip
  harness; decision S-6, no root-node moment comparison);
  [64](../25_notes/64_wing_body_joint_note.md) (the box and the wing post);
  [81](../25_notes/81_standard_nastran_deck_note.md) (subcases in ascending order).
- [`00_theory_sources.md`](00_theory_sources.md): the concept-closure identity table this
  boundary is the last row of, and *The lumping rule*.

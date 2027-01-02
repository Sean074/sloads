# Parked Items — off the mission path

Created 2026-08-05 (development process review,
[`../50_reviews/2026-08-05_development_process_review.md`](../50_reviews/2026-08-05_development_process_review.md),
R6). Items here are genuine and keep their full write-ups, but they are **not on the
path to the mission** stated in [`00_backlog.md`](00_backlog.md) (a demonstrated
concept-loads → sbeam sizing loop) — general completeness, GUI polish, and
reference-blocked oracle work. Nothing here is scheduled or ranked. To activate an item,
move it back to `00_backlog.md` with a mission tag; do not work parked items without
moving them first.

---

## M4 deferrals

### M4-10b — Retire the `tail_loads`/`vtail_loads` property proxies
`Project.tail_loads`/`.vtail_loads` are properties over
`geometry.empennage.htail`/`.vtail` whose setter **silently no-ops** when
assigning `None` to a project with no geometry (`models/project.py`, warning block
beside the definition). Replacing them with plain reads of `geometry.empennage.*`
is a ~90-site mechanical change (**73 reads, 19 writes** across 21 files), and the
risk is the **writes**: each of the 19 changes assignment semantics, so each needs
looking at rather than a regex. Kept separate from M4-10's migration chain
(shipped) so any regression is attributable.

**Acceptance:** the properties and their setters are gone from `models/project.py`;
all 6 examples still round-trip byte-identically; the frozen fixture in
`tests/fixtures_schema/` still loads; `test_empennage.py`'s
`test_the_tail_slice_properties_read_the_empennage` — which is what the retired
`test_pre_g6_file_lands_its_tail_slices_on_the_empennage` became at #93 — is
rewritten against the direct path or deleted with the properties.

## Phase F25 deferrals

(F25-1 and F25-4 are not parked: they are issues #410 and #411, which carry
their scope, and L-4's VB and 66 fps line went into #410. Details and the full gap table in
[`04_far25_gap_analysis.md`](04_far25_gap_analysis.md).)

- **F25-3 — Maneuver & tail surrogates (M).** Checked-maneuver 25.331(c)(2)
  static evaluation; 25.427/25.349 schedule checks. *(The yaw overswing case
  activated 2026-11-01 into #412, the ATR's Part 25 gaps; the 23.423 checked
  coefficient is #407.)*
- **F25-5 — Small gaps (S).** The 23.415/25.415 ground-gust module (serves both
  parts). *(The Part 25 ΔP combination rules that were the item's other half are
  out of scope as of 2026-08-14 — decision **D-24**, pressurization removed.)*

---

## Long tail — refinements & scope extensions

### L-2 — Flaps-extended tail loads: printed oracle completion
SELECT's four flaps-extended conditions meet their printed loads (Appendix A
pp. 195–197, cases 81/106/88/108) since #491. Left: their printed TAILDIST
chordwise tables. Also fold in the LEV LAND balanced point (Appendix A case 90, the
sink-speed/attitude iteration `FLTLOADS.BAS` lines 3410–3600) — currently
omitted from the flap corner set and undocumented.

### Flap chord ratio E derived from the drawn flap *(parked 2026-10-16, design note 69 D-69.9)*
FLAPLOAD's E stays a typed input while SF (D-69.8) and the aileron halves
(D-69.7) derive from their polylines. The drawn flap's chord fraction at
mid-span gives **0.245–0.252 on the Appendix A airplane against the printed
0.27** (7–9 % off) and 0.279–0.286 against `atr42_300`'s 0.30: the polylines do
not carry E as Abbott & von Doenhoff Fig 98 uses it (the reference chord, or the
extended chord of a slotted or Fowler flap), so a derived E would contradict the
oracle's own input by more than the method's sensitivity. It stays typed, with
no derivation and no marking. Reopen only with a flap-type model that states
the chord E is a fraction of.

### Faired flap edge in the flaps-down span load *(parked 2026-12-29, design note 89 D-89.4)*
The cosine fairing of [MCMASTER-1996] p. 47 is not applied: Appendix A's landing
run (p. 173) is unfaired. It would move root bending by **2 %** and leave a false
net lift. Reopen only for local flap-edge structure: against a lifting line the
strip beside the edge is loaded about a fifth high on the Appendix A single, and
more on the slender ATR wing.

### Dynamic gust response (25.341(a) tuned gust, 25.341(b) continuous turbulence) — out of scope, sbeam's *(parked 2027-01-01, owner ruling, #432)*
sloads delivers the gust as Pratt's quasi-static load factor (23.341; 25.341
before Amdt 25-86). The Part 25 tuned discrete gust and continuous turbulence
need the dynamic response of the flexible airplane, and that analysis is **out of
scope for sloads**: it belongs to sbeam, which carries the stiffness and mass
model (SOL 146 and its gust card; sbeam #18). Ranked by #432 under rule 6: on
`atr42_300` at VC the rigid airplane under the tuned gust is **7 to 17 % below**
the Pratt load (`scripts/gust_tuned_vs_pratt.py`), so the rigid part is
conservative. The flexible response is per component; the owner's assessment
from large-transport practice (the 767 among them) is that the static gust is
conservative for the fuselage and **unconservative for the engine mounts and
wingtips**. Regulation text: `reference/14CFR_25_341_gust_and_turbulence.md`.
The static surrogate (VB, the 66 fps line, U_ref/F_g) stays sloads' (#410).
**Activation:** none in sloads; a Part 25 gust-critical component is run in sbeam.

---

### Acrobatic rolling conditions (23.349(a)(1)) *(parked 2027-01-01, owner ruling)*
An acrobatic project (category `A`) is refused by name with
`UnsupportedCategoryError` (`sloads/constants.py`; design note 52 D-52.7,
D-52.13) rather than given the normal category's rule: 23.349(a)(1) asks for
60 % on the other side in place of 75 %, and condition F, neither of which is
built. Note 52 §8 planned them with an acrobatic fixture, which has no source yet.
No delivered load is affected: the project is not analysed.
**Activation:** an acrobatic design to analyse, with a sourced acrobatic fixture;
design note 52 is amended first.

---

### Engine-out yaw-damping angle on true airspeed *(parked 2027-01-01, #529 item 28)*
`one_engine_out.simulate` forms the fin's yaw-damping angle as
`atan(vdamp / V)` with the yaw-rate lateral speed `vdamp` a true speed and `V`
the entered equivalent airspeed, as `ONENGOUT.BAS` does ([MCMASTER-1996]
p. 493). Kept, faithful to the listing (owner, 2027-01-01). The damping angle
opposes the yaw, so the low angle is **unconservative**. On `atr42_300`, true
airspeed in the denominator raises the 23.367 peak fin load at VD by **+1.0 %**
(23,650.9 to 23,891.7 lb), and by **+2.3 %** (24,194.0 lb) with a 0.005 s step
in place of the entered 0.05 s; +0.95 % at VC, +0.55 % at VS. Below the
method's uncertainty. Reopen with a printed one-engine-out oracle (#20) or a
fin sized within these margins.

### L-3 — V-tail large-deflection factor EFV → SELECT ⚠️
**Not a simple wire-in — the naive fix breaks the 591-lb oracle by −47%**
(investigated 2026-07-16: `large_deflection_factor(30°, 0.353)=0.53`, not
~1.0). Reopen only after re-reading `SELECT.BAS` subroutines 8300/10000 to pin
down exactly what quantity the rudder EFV multiplies. The default-1.0
pass-through matches the oracle and stays until then.

### P-5 — Standard atmosphere above the tropopause *(parked 2026-11-01, physics review P-5; measured and re-parked 2026-12-07, #450)*

`constants.standard_atmosphere` is McMaster's curve fit (Ref 1 Ch 6) with the
tropopause at 35,332 ft; the U.S. Standard Atmosphere 1976 puts it at
36,089 ft. Measured against the standard built from its defining constants
(`tests/helpers.isa_1976`):

| Altitude | Speed of sound | Density ratio |
|---|---:|---:|
| 0 to 35,000 ft | −0.10 % | 0 to −0.13 % |
| 36,000 to 40,000 ft | +0.20 to +0.24 % | −0.60 to −0.69 % |
| 50,000 ft | +0.24 % | −0.32 % |

**The number that parks it:** above 35,000 ft a Mach-limited equivalent
airspeed moves by about −0.1 % and its dynamic pressure by about −0.2 %,
against the 5–10 % base-method band (rule 6). No shipped fixture has a load
case above 25,000 ft; the only shipped numbers above 35,000 ft are the 36,000
and 37,000 ft rows of `concept_regional_jet`'s Mach-limit table. Below
35,000 ft the closure gates hold the fit to the standard within 0.2 %
(`tests/test_structural_speeds.py`, `tests/test_mach_limit.py`), and they stop
there for this reason.

Activate when a fixture carries a load case above 35,000 ft, or when
`constants.standard_atmosphere` is next touched: move the owner to the 1976
standard, check no Appendix A oracle moves (all are below 25,000 ft) and extend
both closures to every row.

### L-5 — FLTLOADS enroute / speed-control config
Third config — enroute (partial flaps / dive brakes / spoilers) with VPF
(UG §11.2.3, 23.373). Add an enroute `AeroCoeffSet` + VPF, or document the
omission (only then add 23.373 to the citation string).

### L-6 — AIRLOADS airplane-less-tail coefficient generation
The guide's windows 4/6/8 (fuselage/nacelle CM, gear aero, per-station stall
CL) — implement the coefficient generator or keep as a tracked scope gap
(coefficients are entered by hand today, documented).

### L-7 — WINGINER Table 15.1 completeness
Confirm vs WINGINER.BAS whether a THETADOT pitch-acceleration case is expected;
surface `DMYY` if a per-strip incremental torsion column is wanted.

### L-8h — Three result units still have no SI mapping
`units._RESULT_TO_SI` has no entry for `ft^2` (6 values, wing area), `lb/ft^2`
(6, wing loading) or `ft/s` (5, sink rate), so those cells stay Imperial inside an
otherwise-converted SI table — the same class of defect M4-20 step 1 fixed for
`lb-in` and `lb/in^2`, at ~1/90th the count. (`ft`, 104 values, is altitude and is
correctly carved out.) Deferred from M4-20 step 1 because none is a *load*
quantity, so none reaches a deliverable through the ultimate boundary.

### L-9 — FAR23 printed-oracle backfills ⛔ *blocked on reference material*
Close each as a mini-step **only if** a legible Appendix B / `.INP`/`.OUT`
surfaces (see backlog decision D-5): AIRLOAD4 swept printed spanwise table;
ONENGOUT printed twin oracle; LANDLOAD printed wheel-load matrix (p231–233 is
OCR-garbled — the reaction matrix stays closure-/legible-cell-locked).

### [V] Certification basis / case-coverage matrix *(parked 2026-09-11, owner ruling — scope-reduction review)*
Raised at review 2026-08-20 §6 rank 7 (#47, closed not-planned): a per-condition
certification-basis matrix as a deliverable, generated from the case registry
with a drift guard, so the next FAR 25 case lands against a stated basis. Parked
as **off the mission bar** (loads → sbeam + oracle report, owner 2026-09-10):
it is a DER-package feature, the same direction as the "Methods manual / DER
package" placeholder below, and no FAR 25 case build is scheduled. The full
body (definition of done, design-note scope) is preserved on the closed issue.
**Activation:** with the methods-manual/DER-package direction, or before the
next FAR 25 case build — whichever comes first; design note first (tier L).

---

## Parked 2026-08-16 — scope and deficiency review

Moved here by the 2026-08-16 review ([`../50_reviews/2026-08-16_scope_and_deficiency_review.md`](../50_reviews/2026-08-16_scope_and_deficiency_review.md) §2.2/§2.3): each item's stated effect on a delivered load is below the base method's own error bar, or the item is outside the FAR 23 mission (the Part 25 pack), or its consumer does not exist yet. Bodies are kept in full. **Power effects:** the seven-step plan of note 21 is parked; the *thrust `FORCE` at the engine hub* was carved out of it and stays ranked in the backlog. **Step 14:** the indeterminate-path half is parked below with its own body (stub added 2026-09-08, #190); the descoped row shipped 2026-08-17 as **consumer-editable** per-family `PBAR`/`MAT1` cards in the LRA deck (`lra_model.SECTION_FAMILIES`) — no input path, by decision: section properties are the sizing tool's output, so the seam is the deck, not the schema.

### [V] Step 14, the indeterminate-path half — real stiffness on redundant load paths *(stub body added 2026-09-08, #190; parked 2026-08-16 without one)*
Note 24 R-12's list: a **continuous fuselage** beam through the wing box, a
**carry-through element**, and **redundant hinge/attachment sets** — every
place the LRA model's load path is statically indeterminate, so member loads
depend on member stiffness the loads analysis does not model. The shipped
posture (2026-08-16 review §2.3, unchanged): sloads delivers applied loads and
a determinate skeleton with consumer-editable per-family `PBAR`/`MAT1` cards
(`lra_model.SECTION_FAMILIES`); the stiffness that resolves an indeterminate
path is the **sizing tool's output**, so the seam stays at the deck.
**Rule 6:** no delivered load moves until sloads itself resolves such a path,
and doing so would make it a sizing tool — this is a scope boundary, not a
fidelity gap with a number. Activation needs an owner decision that moves the
mission boundary (the OR-184 completeness ruling points the other way:
deliver every case, let the sizing discipline own the paths).

### [V] M4-19 — Distributed fuselage aero pitching moment (Multhopp/Nelson)
Step G4's `sloads/fuselage_moment.py` returns a **scalar** Munk slope
`dCm/dα = (k2-k1)*Vol/(S*mac)`, folded into `M1` for the trim solve only — the
body's own aero moment never reaches the beam, and the Munk form is the ideal-flow
limit (it assumes the local flow angle equals free-stream α at every station, so
it over-predicts the destabilizing slope for a real wing-body, typically by
10–40 %, because the aft body sits in downwash). Replace/extend with the Multhopp
strip form (Nelson, *Flight Stability and Automatic Control* §2.3, Eqs. 2.62–2.63;
same core as DATCOM 4.2.1.1 with its viscous cross-flow addition; primary sources
Multhopp NACA TM-1036, Gilruth & White NACA TR-711):

    Cm0,fus = (k2-k1)/(36.5*S*c̄) * ∫ w_f^2 * (α_0w + i_f) dx
    Cmα,fus =        1/(36.5*S*c̄) * ∫ w_f^2 * (∂ε_u/∂α)  dx

This buys three things Munk cannot: a **Cm0** (via body incidence `i_f`), wing
interference realism (`∂ε_u/∂α` > 1 ahead of the wing, small and recovering aft
of it), and a **per-station integrand** — a genuine distributed body pitching load
for `body_loads`, which also shifts `M_ub`. Keep the G4 scalar API as the integral
of the distribution so `flight_envelope._apply_fuselage_moment` is unchanged and
off-by-default stays off (Appendix A/B bit-for-bit). New inputs: `i_f` and the
wing root-chord station for the `∂ε_u/∂α` curve. Update
`reference/fuselage_pitching_moment.md` (which currently documents the Munk-only
scope and its deliberate omissions) alongside the calc.
**Rule 6 — the number that parks it is 0** (stated 2026-09-08, #190): the
fuselage-moment term is **off by default** and, when enabled, feeds only the
trim solve via `flight_envelope._apply_fuselage_moment` — no delivered
distributed load carries it today, so refining its slope moves no delivered
load until the per-station integrand gains a `body_loads` consumer.
Activation: move to the backlog when that consumer is built, with the
10–40 % slope over-prediction restated against the load it then changes.

### [V] M4-21 — Fuselage pitching load factor (Ch 15's missing half)
Ch 15 (Ref 1 p103) says to multiply the station weights by the **linear and
pitching** load factors; `body_loads` applies only `NZ`. Add the d'Alembert pitch
term at each station, `f_i += -m_i * θ̈ * (x_i - x_cg)`, for the unbalanced /
abrupt-pitch conditions (23.423). It is self-equilibrating by construction —
`Σ m_i (x_i - x_cg) ≡ 0` by definition of the CG, so it adds **zero net force**
and a net moment of `-Iyy*θ̈`; i.e. the mass-weighted form of a linear
distribution with net moment and no net shear. **Not a closure mechanism:** for
the balanced trim points `θ̈ = 0`, so M4-1 (shipped) stands on its own. Needs `θ̈`,
hence `Iyy` and an unbalanced pitching condition (`build_envelope` emits only
balanced trim points today); `Iyy` per loading is `airplane_inertia.flight_inertias`.
**Rule 6 — the number that parks it is 0** (stated 2026-09-08, #190): the term
is `-m_i·θ̈·(x_i - x_cg)` and every condition `build_envelope` emits is a
balanced trim point with `θ̈ = 0`, so on every delivered case the term
evaluates to exactly zero — its consumer (an unbalanced 23.423 pitching
condition in the envelope) does not exist. Activation: arrives with that
condition, at which point the number to state is `-Iyy·θ̈` per case.

### [V] M4-3 — ONENGOUT data-flow + turboprop gate
(a) v-tail geometry provenance (`vtail_loads` slice vs `geometry`) — derive or
document; (b) gate 23.367 on `is_turboprop` (or caption) so it can't silently
run for a reciprocating/turbofan multi (23.367(a) is turbopropeller-specific,
Ref 1 Ch 11 p87); (c) the Ch 11 Method allows **VSF** (flapped stall) as an
alternative VMC substitute — the case table uses only VS (clean) today; add VSF
or document the omission.

**(b) sharpened by the fixture-data step (2026-08-13).** The turbofan case is now
a *stated* limitation rather than an unexamined one: `PROPELLER_ONLY_NOTE` owns
the wording and it ships as the `engine-failure-propeller-only` standing
limitation in every methods-and-limitations stamp. `concept_regional_jet` was
therefore **dropped** from that step and enters no `one_engine_out` slice — run
with a shaft-power surrogate it produced ~41–52 klb fin loads that never recover
(windmill drag identically zero on a 0-in propeller disc), i.e. exactly the
"wrong card outranks a missing card" case. **(b) closed 2026-08-16:** the run
is refused when the failed engine has no propeller diameter (`_case_inputs`
raises `MissingInputError`); (a) and (c) remain parked here. **(c) narrowed at
#333 (2026-10-03):** an entered, cited VMC (`OneEngineOutInput.vmc_kt`) now
replaces the substitute outright; only VSF as a *second* substitute when no VMC
is entered stays parked.

### [V] `concept_heavy` has no landing-gear geometry and no `landing` slice *(new 2026-08-14, from step 10 decision G-13)*
It is the one shipped fixture with neither, so it produces no LANDLOAD output, no
gear load report and no ground cases of any kind. Two things it would buy, both
unavailable elsewhere: a **sixth** gear-report fixture (that artifact needs only
LANDLOAD output and gear geometry — no derivable mass loading — so its coverage
is 5 of 6 where the assembled ground cases reach only 2), and the only
**concept-mode** exercise of the FAR 23.473(g) `N ≥ 2.67` / `NLG ≥ 2.0` floor
warning, which is warn-only and has never fired on a shipped fixture. It would
**not** buy assembled ground cases — its single CG case is not derivable from its
weight database, the same pinned finding as the twins. Pure fixture data: gear
axle geometry at three strut states, tread, tyre/hub, strut stroke, tail-down
angle and three roled `GROUND` cases. Tier S. Effort: S.

### [V] M4-8 Layer 2 — agreed named failure-case factors (25.302) **[architecture]**
Layer 1 shipped 2026-08-14 as the **governing safety-factor table**
(`sloads/safety_factors.py`; history entry "Step 10 piece 1"). What remains is
Layer 2, which has a **different source of authority**: a `Project` slice of
**named** system-failure factors — `(name, far_reference="25.302", agreed_sf,
basis)`, e.g. **`25.302 — MLA Loss → SF 1.25`**. These are not code constants and
are not computed from a probability by the tool: in practice loads and systems
**agree** the factor per program, from the demonstrated system reliability, so it
is an engineering **input**. Each entry (a) renders as its own ULTIMATE load case
(`25.302 MLA Loss`, `SF=1.25`, `lbs-ULT`) and (b) records a **design requirement
levied on the system** — a loads↔systems interface artifact the tool can later
surface as a "system reliability requirements" list.

The shipped table is already the right shape to carry them: a named failure case
is one more row, with `status = override`'s declaration machinery (mandatory
basis, report + methods-stamp marking) reused unchanged. What it needs is the
input slice, the case-generation side, and `classify()` learning to route a named
failure case to its own row rather than to the family its FAR reference implies.
This is a *practical* 25.302, distinct from the full probabilistic **Appendix K**
method, which the F25 gap analysis keeps out of scope — see
[`04_far25_gap_analysis.md`](04_far25_gap_analysis.md).
**Acceptance:** a Layer-2 named case round-trips through `io.py` and renders as
`lbs-ULT SF=1.25`, and the governing table states it with its basis. Coordinates
with Phase F25. Effort: M.

### [V] CG-dependent MTOW — a non-flat weight–CG envelope top edge *(new 2026-08-14, from step 10 decision G-14)*
G-14 fixes MTOW as a **single scalar, constant between the forward and aft CG
limits** — the common case, and a stated assumption in the weights basis. On some
airplanes (the Boeing 777 among them) the maximum take-off weight **varies with
CG**, so the weight–CG envelope's top edge is not flat and the permissible weight
falls off toward one or both CG limits. Closing this means a permissible-weight
*boundary* rather than a scalar, plus the check that every entered loading sits
under it. The machinery is not as far away as it looks: the envelope is already
non-rectangular in the other direction — `WeightEnvelopeInput.fwd_regardless_weight`
makes the **forward** CG limit weight-dependent (ga6: 2,800 lb against a 3,400 lb
gross) — so this is a change to an existing boundary concept, not a new one.
Needs a decision on the input form (breakpoint pairs vs a second gross-weight
anchor) before code. Tier M. Effort: M.

### [V] F25-0 — Verify pass (S, precedes any F25 build step)
Pull current CFR text for every *(verify)* row into
`reference/14CFR_Part25_loads_extracts.md`; correct the gap table; freeze
parameters. *(Done so far: 2026-07-20 `reference/14CFR_MC_MD_speed_margin.md`; 2026-08-08 `reference/14CFR_25_335_design_airspeeds.md` — 25.335(a)/(b)/(d) verbatim, which cleared the three *(verify)* tags in gap-analysis §1.3.)*

### [V] Upset-criterion speed increase (25.335(b)(1) / 23.335(b)(4)(i)) *(new 2026-08-08, from F25-2)*
25.335(b) requires the **greater of** the Mach margin and the (b)(1) upset
criterion: from stabilized flight at VC/MC, upset, flown 20 s along a path 7.5°
below the initial one, then pulled up at 1.5 g (0.5 g increment) — per
AC 25.335-1A. F25-2 shipped the Mach term only, so the margin check is
explicitly **not a sufficiency demonstration** and every margin-route output
says so. This closes that gap. Needs a drag/thrust model over the 20 s dive (the
rule permits calculation "if reliable or conservative aerodynamic data is
used"), so it is a real piece of work, not a formula. Effort: M. Reference text
already captured: `../../reference/14CFR_25_335_design_airspeeds.md`.

### [V] Mach-margin route for the FAR 23 categories *(new 2026-08-08, from F25-2)*
23.335(b)(4) offers the margin route to normal/utility/acrobatic (0.05 M) and to
commuter (0.07 M, rational analysis down to 0.05). F25-2 withheld it from all of
them (decision F25-2-a) so the Appendix A oracles stayed provably untouched;
`vd_basis = "mach_margin"` in a FAR 23 category currently raises. The machinery
is already in place — this is a category gate plus a per-category default in
`resolve_mach_margin`, and an oracle-unchanged test. Pairs with the dormant
"Distinct Commuter category" item. Effort: S.

### [V] Mach-capped past-fit marker — rows published with coefficients extrapolated past the fitted stall alpha (#32) *(parked 2026-09-22 with the number zero)*

**Was** band C row "Mach-capped balanced points are published with their
coefficients extrapolated past the fitted stall alpha, and nothing says so"
(from the #13 closure, D-30): a derived past-fit marker wherever a per-point
quantity is published, reading `EnvelopeResult.is_clamped` (#33's owner).
**Parked at the 2026-09-22 re-cut with the number that parks it: zero.** After
#260 rebuilt the ATR fixture no shipped fixture reaches the Mach-capped
clamped state at all — the small wing was what put the ATR's 25,000 ft
manoeuvre points on the cap — and D-30's clamped state is exercised by
`tests/test_convergence.py` on the same airplane balanced at 35,000 ft, a test
case and not a deliverable. **Restated 2026-10-03 (#331, owner):** the first
trigger fired -- with the POH's 4.2 g entered as its chosen n, `baron_58`
clamps two rows, MAN A and MAN C at 20,000 ft at `fwd gross` (V-n cases
223/224, CL 1.274) -- and the owner kept the item parked on the new number:
**2 published BALLOADS rows unmarked, 0 governing, 0 deck loads**. SELECT
governs on neither, so no critical-condition table, deck or exported load
carries the extrapolation. **Activation:** a clamped row SELECT governs on, or
the owner's request; the marker is then tier M / S as the row stated, and the
design is unchanged (`is_clamped` read, never re-derived).

### [V] Flutter-clearance Mach basis for transport concepts *(new 2026-08-08, from F25-2)*
MACHLIM's `MFC = 1.2·MD` is GA-lineage (MACHLIM.BAS, Ref 1 Ch 6). Even with the
RJ's dive speed corrected it gives **MFC 1.021** — transonic nonsense for a
subsonic transport, where flutter clearance is conventionally MD + ~0.05–0.10 M
(and 23.629/25.629 are framed as a margin, not a ratio). Noticed while
reproducing the F25-2 dive-speed defect. Needs a verified reference and a
recorded decision **before** any change — the 1.2 factor is oracle-locked to
Appendix A p160 (MFC 0.4836), so a change must be an opt-in variant, not an edit
to the GA path. Effort: S (study + decision) then S (variant).

### [V] Power effects on the wing — propeller-wake loads *(new 2026-08-15, user; design note agreed; the **hub thrust card** carved out and shipped 2026-08-17, #10 — the wake stays parked)*
Every wing case in the suite **was** exactly zero-thrust when this was parked
(measured: no powerplant `source` in any balanced case; the x-closure is the
drag alone, GA-6 PHAA `n_x = −0.61 g`) — and still is unless a thrust is
entered. The **hub thrust card was carved out of this item and shipped
2026-08-17** (#10): an entered `EngineInput.thrust_lb` puts one `engine-thrust`
source per engine into every flight case, and the x-closure becomes
`n_x = (D − ΣT)/W`. What stays parked is everything this item is really
about — the wake. The only power physics the suite models is FLAPLOAD's
slipstream, which stops at the flap panel, and ENGLOADS' 23.361/23.371
torque/gyro stop at the mount, although for a wing-mounted engine the rule
names "the mount **and its supporting structure**". Design note
[`21_power_effects_wing_note.md`](../25_notes/21_power_effects_wing_note.md) — **agreed
2026-08-15, decisions P-0…P-12** — settles: DATCOM §4.6.1–4.6.3 as the default
estimator (Digital DATCOM ex3 case 4 vs 3 is the printed oracle) with
field-by-field user override and the momentum-theory band as the single
distribution rule; `N_p` included; take-off power flaps-down / max-continuous
flaps-up; a `power_policy.py` table (the `safety_factors.py` pattern) minting a
`-P` variant of every clean wing family + `SLIP-P` on `BAL 1.4VSF` + Kind I
`361A1/361A2/371-k` (at VA) into the wing box; re-trim at V-n level then
assemble (the 1 % gate applies); pair torque reacted by an aileron-trim couple;
V-n and design speeds stay power-off; h-tail `-P` families under the same table;
v-tail terms deferred to L-7; user-defined thrust line (hub + incidence + toe);
`AeroCoeffSet.power_state` provenance flag. Sequencing in the note §8:
**the ATR/`dhc8_dash8` prerequisite is discharged** (Pri 5 / D-26,
2026-08-15, gave both their flight balanced cases; the note was written when
neither assembled one on HEAD) and the pre-Amdt-64 CFR pull. Rule basis pre-Amdt-64
FAR 23. Tier L. Effort: L (7 steps). Next artefact: the code implementation plan.

### [V] Equivalent gust Δα on the h-tail gust conditions *(new 2026-08-26, from note 35 AS-2)*
Note 35 (#100) has the GUST UP/DN conditions state their **trim** aero state
(AT, δ at the governing point) with the gust stated as the existing load
increment — the state the method actually used. The fuller display would also
state the gust as an **equivalent tail Δα** (from the same `Kg·Ude·V` term the
increment is built from, divided back through the `AHT·q·ST` chain), so the
page reads "trim AT + Δα_gust" instead of "trim AT + a load". Parked because
it is new derived physics beyond C210-32's display-only scope with **zero
effect on any delivered load** (rule 6: the number that parks it is 0 — it is
a restatement of an already-printed increment), and no printed oracle states a
gust Δα to check it against. Activation: move to the backlog with a stated
closure identity (Δα reconstructs the increment exactly) if a reader of the
TAILDIST page asks for the angle form.

---

## Future directions (not yet scoped — placeholders, much later)

- **OpenVSP interface.** Geometry **import/export** (`.vsp3`/DegenGeom ↔
  `GeometryInput`) and **aero import** (VSPAERO results as an
  `AeroCoeffSet`/span-load source). Deliberately unscoped; note that an aero
  import would also provide the natural cross-check whose absence D-3 accepted
  (revisit D-3's "closure proves insufficient" trigger when this lands — see the
  [resolved-decision register](../25_notes/03_resolved_decisions.md)).
- **Deeper sbeam integration** beyond L-1 (loads → sizing → updated
  weights/stiffness loop), and eventual **smodal** hand-off.
- **Additional load-case families** beyond the current FAR23 + Part 25
  supplemental set, as concept needs dictate.
- **Methods manual / DER package**: a consolidated front section (scope,
  assumptions, method per FAR condition group, approved deviations,
  oracle-vs-closure table) assembled from theory-sources + PROGRAM_SPEC +
  docstrings; then per-module walkthroughs in the `ch07_engine_loads.md` style
  (SELECT and FLTLOADS first).

# Chapter 8 — Ground and Landing Loads

## Scope

The landing-gear reactions and the ground conditions of 14 CFR 23.471 to 23.511: level
landing, tail-down landing, one-wheel landing, side load, braked roll and the
supplementary nose-wheel conditions. Every multiplier these sections embed is a limit
quantity (the ground row of the governing safety-factor table). The programs are
LGFACTOR and LANDLOAD (Reference 1 Ch 20). Tricycle gear only.

Ground cases come from their own FAR sections. Nothing passes through SELECT and no V-n
point exists for them. Like the empennage, the family runs all its conditions, and the
critical one falls out of the two-sided envelope downstream.

Two rules shape how the results are read:

- **Ground and flight are separate governing families.** They are never compared for a
  maximum or merged into one envelope, because their fuselage extremes belong to different
  total load states, whose companion pressure cases sloads does not model
  (`CONVENTIONS.md` §1).
- **A ground case is a balanced free-free case with no base load factor.** Its inertia
  enters at `n_z = 0` and the whole rigid-body field is solved, which is what 23.471's
  "rational or conservative manner" asks for. That solve, and why the 1 % residual gate
  does not apply to it, is [chapter 9](ch09_balanced_airplane.md) §9. This chapter does
  not repeat it.

## Method

Code: `modules.landing.run`

The module runs the two programs in turn and emits the LGFACTOR condition, one
critical-reaction summary per FAR ground family, and the full 33-case reaction matrix.
Each step below is one function.

### The landing load factor from the drop energy

Code: `modules.landing.drop_energy_ratio`

LGFACTOR (LGFACTOR.BAS line 120, Reference 1 Appendix C p483) balances the work of the
drop. The limit descent velocity is `V = 4.4 (W/S)^0.25`, held to 7 to 10 ft/s
(23.473(d)). The descent kinetic energy plus the net weight `(1 − L) W` working through
the stroke equals the gear force's work, `η F_max × stroke`, with the tyre's efficiency
on the flat-tyre deflection `(OD − hub)/6` and the strut's (oleo or spring) on its
stroke. The ratio is `F_max / W`: the gear factor `NLG`, the ground reaction factor of
23.473(e), with the wing lift credited once. The airplane's inertia factor is
`N = NLG + L` (Reference 1 p125). LGFACTOR.BAS prints the ratio as `N` and `N − L` as the
gear factor, which subtracts the lift twice; sloads departs from it (approved
correction §23.473(e), below).

### The governing factors

Code: `modules.landing.governing_load_factors`

The reaction solve runs at one pair `(N, NLG)`. `N` is the entered airplane load factor
when there is one (the manual's LANDLOAD runs at a rounded design `N`), otherwise the
energy value, and `NLG = N − L` is derived and never entered, so the wing lift factor
always moves the gear reaction. `N ≤ L` is refused by name: it would leave no gear
reaction to solve. In a FAR 23 category the 23.473(g) floors, `N ≥ 2.67` and
`NLG ≥ 2.0`, are refused when not met; in concept mode they are a warning.

### The wheel reactions

Code: `modules.landing.landing_reactions`

LANDLOAD (LANDLOAD.BAS, Reference 1 Appendix C p468) computes the reactions per wheel for
the 24 main-wheel and 33 nose-wheel cases, at **two design weights**: the design landing
weight for the level, tail-down and one-wheel cases, and the take-off weight
(`WR = MTOW/MLW`) for the side, braked-roll and supplementary nose cases (23.473(b),
(c)). The drag factor of 23 Appendix C is scaled to drag as if no lift were assumed,
`K = N/NLG × K0`. The lever arms of Appendix C Fig. C23.1 are formed for each attitude and
loading. The reactions are stated in airplane axes (V up, D aft, S starboard), at the
point Appendix A's own columns name: the **axle** on the landing attitudes, the
**ground contact point** on the handling ones. Moving them to the gear reference point is
a change of description, not of load (`CONVENTIONS.md` §1).

The three loadings are the project's roled `GROUND` mass cases, in the order aft
maximum landing, forward maximum landing, forward light. The role fixes the order, never
the name.

### The gear as a free body

Code: `gear_loads.gear_case_loads`

Every LANDLOAD case is also written as a free body of the gear: the reactions at the
wheels and the same loads at the gear reference point. This path reaches the load
factors through the lever arms alone, with no mass matrix in it. All 33 cases are here.
The assembled deck carries 24 of them: the supplementary nose-wheel family (23.499) loads
the nose gear alone, with no airplane in equilibrium, so the deck skips it with its reason.

## Assumptions and limitations

- **Wing lift through impact is a certification-basis choice, not physics.** FAR 23
  assumes a lift of at most 2/3 of the weight; FAR 25 allows lift equal to the weight.
  `L` is a free input with both bases captioned. The hard bound is the 23.473(g) floors.
- **The reduced landing weight is fuel burned off, not payload left behind.** A `GROUND`
  loading burns its consumable rows before any discretionary item is dropped. On a
  wing-fuel airplane the difference matters, because burning fuel removes wing inertia
  relief.
- **The take-off weight is one number for the whole CG range.** On some airplanes it
  varies with CG; sloads does not model that.
- **The gear reaction's carrier, the body or the wing, is an input.** A wing-carried
  reaction relieves inboard wing bending and reaches the fuselage only through the
  carry-through. Guessing the carrier is wrong in both directions at once, and the mass
  model must agree with it (`CONVENTIONS.md` §1).
- **The single-mass energy balance leaves out the unsprung mass's kinetic energy**, which
  puts the factor 3 to 6 % below a two-mass drop. That is inside the base method's band,
  and 23.473(f) replaces the estimate with a drop test.
- **Three approved corrections stand against the printed source**
  ([register](02_approved_corrections.md)): LANDLOAD's `BETA` has the wrong sign on
  attitudes 2 and 3; its airplane-datum lift term and moment transform have the same wrong
  sign; and LGFACTOR's energy ratio is the gear factor, not the airplane load factor. The
  code follows the corrected physics, and the tests keep both the printed and the
  corrected figures.

## Worked example

Appendix A's six-place single, `ga6_normal`: a 3,230 lb design landing weight on an oleo
main gear with a 7 in stroke and 19 in tyres on 7 in hubs, lift factor `L = 0.667`.

LGFACTOR gives a descent velocity of 9.0044 ft/s and a gear factor `NLG` of 3.0970, so
`N = NLG + L = 3.7640`. Appendix A p236 prints 9.0048 and 3.0951. The velocity differs by
the wing area the planform integrates to (184.121 ft² against the printed 184.125), the
factor by sloads' `g = 32.174` against the program's 32.2. Both are inside ±0.1 %. The page
prints 3.0951 as the airplane load factor: that is the correction above.

LANDLOAD runs at the manual's rounded design factor, `N = 3.167` entered, so
`NLG = 3.167 − 0.667 = 2.5`. In the 3-wheel level landing (case 1, 23.479(a), aft maximum
landing loading) each main wheel carries 3,144.1 lb up and 1,020.2 lb of drag, and the
nose wheel 1,786.8 lb up: the 3,144 and 1,787 of Appendix A p231. The solved field's
vertical inertia factor is the entered `N`, 3.167. In the side load (case 19, 23.485, at
the 3,400 lb take-off weight) the main wheel carries 2,261 lb up and a side load of −1,700 lb.

```check
from sloads.modules.landing import build_landing
factor, reactions = build_landing(example("ga6_normal"))
case = {c.case: c for c in reactions}
factor.sink_rate_fps  ->  9.0044
factor.gear_load_factor  ->  3.0970
factor.airplane_load_factor  ->  3.7640
case[1].vmp  ->  3144.1
case[1].dmp  ->  1020.2
case[1].vnp  ->  1786.8
case[1].nvp  ->  3.167
case[19].weight_lb  ->  3400
case[19].vmp  ->  2261
case[19].smp  ->  -1700
```

## Validation

**LGFACTOR** is held to Appendix A p236: the descent velocity and the energy ratio at
±0.1 %, the ratio as the gear factor. An energy-balance closure checks the same equation
from its terms.

**LANDLOAD** is held to every printed cell of Appendix A p230 to p233: the ground angles,
`BETA` and the lever arms (p230), the ground-line reactions (p231), the airplane-datum
reactions (p232) and the unbalanced moments (p233), all 33 cases, at ±0.1 %. The cells of
p231 to p233 are transcribed from the rendered pages, not taken from the PDF's text layer,
which is garbled there (provenance rule P-1 of the theory hub).

**An independent witness.** The gear free-body path reaches the same load factors through
the lever arms, with no mass matrix and no derivation shared with LANDLOAD. Downstream,
the balanced ground cases are gated by LANDLOAD's own closed-form inertia factors: rotated
back to the ground line through the case's own attitude, the solved field reproduces all
three exactly ([chapter 9](ch09_balanced_airplane.md) §9).

The tests are `tests/test_landing.py`, `tests/test_landing_gear_geometry.py`,
`tests/test_gear_report.py` and `tests/test_landing_deliverable.py`. How the transcribed
pages came to be read is in the [record](../90_record/68_ch08_ground_loads_record.md).

## Sources

- Reference 1 ([MCMASTER-1996]) Ch 20; p125; Appendix A p230 to p233 and p236 (the
  oracles, transcribed); Appendix C p468 (LANDLOAD.BAS) and p483 (LGFACTOR.BAS).
- 14 CFR 23.471 to 23.511; 23.473(b), (c), (d), (e), (f), (g); 23.479(a); 23.485; 23.499.
- [`02_approved_corrections.md`](02_approved_corrections.md): the `BETA` sign (#133), the
  airplane-datum lift term and moment transform (#134), and the gear factor (§23.473(e),
  #401, design note 72).
- Design notes: [40](../25_notes/40_landing_load_factor_note.md) (the factor entered as `N`;
  decisions LF-1 to LF-9), [42](../25_notes/42_ground_frame_note.md) (the ground frame,
  GF-1), [43](../25_notes/43_application_point_note.md) (the application point, AP-1),
  [72](../25_notes/72_lgfactor_lift_double_count_note.md) (the lift counted once). The
  ground-case decisions G-1 to G-14 are those of plan
  [23](../25_notes/23_step10_ground_cases_plan.md); separate governing families is G-9
  with D-28.

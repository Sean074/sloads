# Chapter 6 — Fuselage (Body) Loads

## Scope

The net fuselage beam analysis, the body analogue of NETLOADS, from Reference 1 Ch 15
("Net Fuselage Loads"). Ch 15 gives a *suggested procedure* rather than a ported `.BAS`
program: the fuselage is a simple beam carrying the inertia of the fuselage mass items,
reacted by the tail air load and the wing-attach reaction. Module:
`sloads/modules/body_loads.py`.

The module computes the fuselage's running vertical shear `Sz` and bending `Myy` per
station for the critical symmetric flight conditions. The regulatory loads themselves are
the flight conditions' (14 CFR 23.331ff, through the load factor `NZ` and the balancing
tail load); Ch 15 is method, not regulation. Ground conditions load the fuselage through
the assembled balanced deck instead (chapters 8 and 9), and pressurization is permanently
out of scope (`CONVENTIONS.md` §1, ground/flight family separation).

### Cases analyzed: through SELECT, like the wing

The fuselage is the second family on the **prune-before** pipeline: its critical
conditions are selected by SELECT (chapter 4, *Cases analyzed*) from the balanced V-n
matrix, and each arrives with its load factor `NZ` and its balancing tail load `LT`.
There is no fuselage-specific FAR condition list, unlike the empennage (chapter 5) and
ground (chapter 8) families.

## Method

Code: `modules.body_loads.run`

The module takes SELECT's critical fuselage conditions, integrates the body beam for each
and publishes the conditions as the manual's CRITICAL FUSELAGE LOADS summary (blocks 1, 2,
3 and 7 of Reference 1 p198). The station table behind them is delivered through the
fuselage CSV and the LRA deck, because no result type carries stations
(`body_loads.run` docstring).

### The critical fuselage conditions

Code: `modules.select.select_fuselage`, `modules.select.substitute_conditions`

SELECT searches the whole balanced V-n matrix (Reference 1 Ch 9) for four conditions:

- **MAX DOWN LOAD ON WING**: the point where the fuselage load reacted at the wing is
  largest. That load is `LZW − NZ·W_carried`, with everything the wing carries in the
  point's own loading taken off (structure, wing fuel, wing-mounted engines and gear), so
  the published value is the reaction the body beam delivers. The manual takes off the
  wing's own weight only, `LZW − NZ·WW` (Reference 1 p198); the difference is an approved
  correction.
- **AFT DOWN BENDING** and **AFT UP BENDING**: the largest signed product of the manual's
  proxy `LZW − NZ·WW` and the tail load. The two searches keep the manual's proxy with its
  wing weight `WW`; the value they publish is the body's all the same.
- **GREATEST NZ**: the greatest vertical inertia factor, for concentrated-weight
  installations.

The wing reaction is keyed `fuselage_load_on_wing` and the tail load `tail_load` on every
block, the sign carrying the sense.

**A condition whose loading the weight items cannot produce gets a stand-in.** Such a
condition has no inertia set, so no balanced case can carry it. The stand-in is the same
search over the V-n points that sit on derivable loadings: a real condition, less severe
by the difference its note states, under its own label and id. The critical condition is
untouched and stays in the set. A family the restricted search does not name gets no
stand-in (`NNZ` where it coincides with `NMAA`), nor does one past the end of its id band;
the assembly record says which. A flaps-down point is replaced, and offered, where the
project carries the landing wing a balanced case there needs (`select.substitute_conditions`
docstring). The body beam delivers the stand-in and states the condition it leaves out.

### The two cantilevers off the wing station

Code: `modules.body_loads.body_distribution`

For each condition, following Reference 1 p103 with the reaction placed where the beam
model has a member:

1. Multiply each fuselage station weight of the case's loading (chapter 10) by the load
   factor to get its inertia force (`fz = −NZ·w`, down for positive `NZ`).
2. Apply the balancing tail air load `LT`. Its line of action is the station the trim
   solves it at (`flight_loads.xtc`, or `xtf` flaps down). The body receives it at the
   tail's joint, as the beam model does: the horizontal tail attachment on a conventional
   tail, the fin root on a T-tail. So the row sits at the joint and carries the force and
   the couple of the offset, `−(x_trim − x_joint)·LT`. Forward of the joint that is the
   same as the force on its line; between the two stations only the joint is right. A
   project that resolves no tail joint takes the load at the trim station as a plain
   force, and its fuselage file says so. Reference 1 p103 says only "include the air load
   on the tail".
3. Close the free body at the **wing station**, the side of body's own fuselage station,
   where the LRA model's wing post stands: the reaction is `R = −ΣFz` and the couple that
   zeroes the whole set's moment about that station.
4. Integrate the **forward body from the nose to the front spar** and the **aft body from
   the tail to the rear spar**, each from its free end toward the wing, shear and bending
   **positive for an up load in both bodies**. A station at or between the spars belongs
   to the box: its load is applied there and carried by neither cantilever.

In either body (`body_loads` module docstring): forward `V(x) = Σ fz_i (x_i ≤ x)`,
`M(x) = Σ fz_i (x − x_i)`; aft `V(x) = Σ fz_i (x_i ≥ x)`, `M(x) = Σ fz_i (x_i − x)`. A
positive-`NZ` inertia set therefore bends both bodies down, negative. The aft body's
bending is the negative of the right-handed `My` about the cut (`body_loads.cantilever_sign`).

The condition's longitudinal inertia factor `nx` (`aero_curves.inertia_drag_factor`) is
applied as `fx = nx·w` at each mass's own waterline: the inertia WINGINER applies to the
wing's masses, on the body's too, so the beam's axial column carries the load the
airplane carries. Its couple about the beam line, `dz·fx`, joins the bending, and the wing
reaction closes both (`body_distribution` docstring).

The beam's mass table is *derived* from the tagged weight database (chapter 10), and the
beam carries everything except the wing: the empennage hangs off the aft fuselage, while
the wing enters only as the one reaction at the wing station (applying it as mass too
would count it twice).

**p103's two spar reactions survive as the reported fitting pair.** The manual reacts the
unbalanced moment at the front and rear spar attachments; sloads reports that pair as the
static equivalent of the one reaction `(R, M_w)` at the two spars
(`body_loads._spar_reactions`):

    R_r = (R (x_w − x_f) − M_w) / (x_r − x_f)          R_f = R − R_r

so `R_f + R_r = R` and the pair's moment about the wing station recovers the couple. The
pair is **applied nowhere**, so a consumer can carry it into their own box model. Nothing
is integrated through the carry-through, where the model has no beam. A project that
cannot place the wing post is refused by name.

### The body's free moment

Code: `fuselage_moment.munk_slope_per_rad`

A closed slender body at a small angle of incidence carries a free couple in ideal flow,
`M_fus = (k2 − k1) q Vol α` (Munk, NACA TR-184, Eq. (22) p13). Per radian, on a reference
area `S` and length `l_ref`, the slope is

    dCm/dα = (k2 − k1) Vol / (S l_ref)

with `l_ref = mac` in pitch and `l_ref = b` in yaw. `k2 − k1` is Munk's apparent-mass
factor of the prolate spheroid of the same fineness ratio (TR-184 Table I p20, from Lamb,
*Hydrodynamics* §114; DATCOM Fig. 4.2.1.1-20a). The section is an ellipse of the outline's
width and height, `Vol` its trapezoidal integral. Positive is destabilizing about either
axis (`sloads/fuselage_moment.py`). The balanced case applies the fuselage's share of the
airplane-less-tail pitching moment as one free moment (chapter 9); the body beam does not
distribute it (below).

## Assumptions and limitations

- **A vertical symmetric-flight beam.** Ch 15 solves the body in `Sz`/`Myy` only: no
  lateral bending, no torsion, no longitudinal load path beyond the axial column above.
  The lateral and three-dimensional fuselage states exist only in the assembled balanced
  model (chapter 9). The beam's waterline is a structural statement distinct from where
  its masses sit, and neither coordinate enters this chapter's shear or bending
  (`CONVENTIONS.md` §7.2).
- **Station masses.** The longitudinal mass distribution is the Ch 15 station table
  derived from the weight database: each row at its own station, and a structure row
  tagged `PANEL` as strips along the body outline (chapter 10). A structure row left as
  one lump makes the bending depend on which side of the spar the lump falls: on
  `atr42_300` it sits 16 in ahead of the front spar, and the lump reads that spar's
  bending 36 % below the strips'. The lump-against-strips comparison on four examples is
  in the [record](../90_record/68_ch06_body_loads_record.md). The entered
  `fuselage_mass.stations` override is reported against the derived table, never silently
  taken (chapter 10).
- **The box is not analysed here.** Between the spars the body is the wing-body box,
  whose load path is not a beam; the fitting pair is reported so a consumer can apply
  their own box model, and the deck's front-spar, rear-spar and post elements carry the
  cut loads without integrating them.
- **The station weights must already exclude** the wing mass outside the fuselage, per
  Ch 15: an input obligation, checked by the mass-partition identity (chapter 10), not by
  this module.
- **One lumped term is stated rather than distributed:** the fuselage's share of the
  airplane-less-tail pitching moment (the Munk moment, above) has no per-station carrier;
  its measured size is stated with the balanced cases (chapter 9).
- **The pitching half of p103's "linear and pitching load factors" is not applied.** The
  balanced trim cases have no pitch acceleration, so it does not affect this closure
  (`body_loads` module docstring).

## Worked example

Appendix A's six-place single, `ga6_normal`, condition F-01, MAX DOWN LOAD ON WING. SELECT
picks V-n case 146 (GUST +C, CG2, 12,000 ft) at `NZ = 4.2456` with a tail load of
−220.6 lb. The spars are at the assumed 20 % and 60 % of the root chord, stations 65.2 in
and 105.6 in, and the wing post at 89.76 in (the deck states all three as assumed,
chapter 12).

The forward body ends at the front spar with a shear of −4,716.9 lb and a bending of
−187,017 lb-in; the aft body ends at the rear spar with −3,318.3 lb and −146,487 lb-in.
Both bend down, as a positive load factor must. The wing reaction is 13,254.6 lb up with a
couple of 150,452 lb-in, and its fitting pair is 8,921.4 lb at the front spar and
4,333.1 lb at the rear: the pair sums to the reaction. The reaction is also SELECT's
published fuselage load on the wing for the condition, to the pound, because both are
`LZW − NZ·W_carried` on the same loading. The two cantilevers, the box's rows and the
reaction close to zero force and moment.

Appendix A p198 prints 13,347.6 lb for this block, on the manual's `LZW − NZ·WW` with the
Ch 9 stand-in `WW = 306` lb. Evaluated at the shipped matrix's point, that expression gives
13,356.4 lb (0.07 % from the page). The delivered value takes off the loading's 330 lb
wing row instead (approved correction *SELECT fuselage*).

```check
from sloads.modules.body_loads import build_body_loads, closure_residuals
from sloads.modules.select import default_envelope
body = {r.case_ref.case_id: r for r in build_body_loads(example("ga6_normal"))}
f01 = body["F-01"]
front = next(s for s in f01.stations if s.source == "root" and s.region == "forward")
rear = next(s for s in f01.stations if s.source == "root" and s.region == "aft")
front.x  ->  65.2
rear.x  ->  105.6
f01.x_wing  ->  89.76
front.sz  ->  -4716.9
front.myy  ->  -187017
rear.sz  ->  -3318.3
rear.myy  ->  -146487
f01.r_wing  ->  13254.6
f01.m_wing  ->  150452
f01.r_front  ->  8921.4
f01.r_rear  ->  4333.1
f01.r_front + f01.r_rear - f01.r_wing  ->  0.0000
closure_residuals(f01)[0]  ->  0.0000
closure_residuals(f01)[1]  ->  0.000
shown("ga6_normal", "body_loads", "fuselage_load_on_wing", condition="MAX DOWN LOAD ON WING")  ->  13254.6
shown("ga6_normal", "body_loads", "load_factor_nz", condition="MAX DOWN LOAD ON WING")  ->  4.2456
shown("ga6_normal", "body_loads", "tail_load", condition="MAX DOWN LOAD ON WING")  ->  -220.6
vn = {p.case: p for p in default_envelope(example("ga6_normal")).vn}
vn[146].lzw - vn[146].nz * 306  ->  13356.4
```

## Validation

**There is no printed station-by-station oracle.** Ch 15 ships no program and Appendix A
prints no fuselage beam table, so the gate is **equilibrium closure with an independent
witness** (P1 rule 2; the hub's provenance table: a physical invariant the module nowhere
encodes). The forward body's terminal shear and moment at the front spar, the aft body's
at the rear spar, the loads applied within the box and the wing reaction sum to zero force
and zero moment about the wing station, and a positive load factor bends both bodies down.
The same free body is re-checked downstream from the deliverable itself: the LRA deck's
front-spar, rear-spar and post elements recover the two cantilever sums and the wing
reaction from the solver (chapter 12).

A closure gate of this shape could not catch a *missing mass*: the beam closes on a light
table just as well as on the right one. That is why the mass-partition identities of
chapter 10 exist alongside it.

**SELECT's fuselage conditions are oracle-locked** to Appendix A p198 on the manual's own
expression `LZW − NZ·WW`, evaluated at the points the search picks, and the greatest `NZ`
at ±0.1 %. The delivered load is held to the body beam's reaction on every example. The
substitutes are held to being the worst derivable conditions. The Munk factor is held to
TR-184 Table I and DATCOM's curve.

The tests are `tests/test_body_loads.py`, `tests/test_body_tail_entry.py`,
`tests/test_fuselage_load_on_wing.py`, `tests/test_select.py`,
`tests/test_fuselage_spread.py`, `tests/test_fuselage_withheld_cases.py`,
`tests/test_tail_fuselage_cases.py` and `tests/test_fuselage_moment.py`. Their standing
is in [`SCORECARD.md`](../60_guide/SCORECARD.md) and [`VALIDATION.md`](VALIDATION.md).
How the method reached its present form is in the
[record](../90_record/68_ch06_body_loads_record.md).

## Sources

- Reference 1 ([MCMASTER-1996]) Ch 9 (SELECT), p198 (CRITICAL FUSELAGE LOADS, the
  oracle); Ch 15 ("Net Fuselage Loads"), p103 (the two-pass procedure).
- 14 CFR 23.301, 23.331ff.
- Munk, NACA TR-184 (1924), Eq. (22) p13 and Table I p20; Lamb, *Hydrodynamics*, 4th ed.
  §114; USAF DATCOM §4.2.1.1, Fig. 4.2.1.1-20a; `reference/fuselage_pitching_moment.md`.
- [`02_approved_corrections.md`](02_approved_corrections.md): *SELECT fuselage*, the load
  on the wing less everything the wing carries (#519).
- Design notes: [64](../25_notes/64_wing_body_joint_note.md) (the wing-station reaction,
  the two cantilevers, the sign rule and the box rule: D-64.2, D-64.4, D-64.5; gates 4
  and 5); [88](../25_notes/88_tail_and_fuselage_deck_cases_note.md) (the substitutes,
  D-88.5, #490); [21](../25_notes/21_power_effects_wing_note.md) (the longitudinal
  inertia on the body's masses, P-16, #218); the tail load received at its joint (#509);
  [04](../25_notes/04_m4-1_body_moment_closure.md) (the retired linear carry-through
  distribution, M4-1). The undistributed Munk moment is M4-19; the pitching load factor
  M4-21; pressurization out of scope is decision D-24. The Munk slope's single owner is
  L-7 decision L-7.7.
- [`00_theory_sources.md`](00_theory_sources.md): the `body_loads`, `select` and
  `fuselage_moment` provenance rows and the concept-closure identity table.

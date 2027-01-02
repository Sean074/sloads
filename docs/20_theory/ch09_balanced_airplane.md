# Chapter 9 — The Balanced Free-Free Airplane: the Balancing Method

## Scope

How `sloads/modules/balance/` assembles a **full-span, free-free airplane load case**
(aero and inertia together, wing tip to wing tip, nose to tail) and closes it, so the
exported deck solves in sbeam with **no constraint doing any work**. The families
assembled are the symmetric and antisymmetric (rolling) wing cases, the ±β empennage
cases, the horizontal-tail conditions including the unsymmetrical load of 14 CFR
23.427(a), the fuselage conditions, the ground and landing families of 23.471 to 23.499,
the engine-mount conditions of 23.361 and 23.371 and the one-engine-out fin conditions of
23.367. Worked examples run on the shipped airplanes: a symmetric wing case, a rolling
wing case, the ±β cases on a conventional tail and on a T-tail, and three ground cases.

- **Authority.** Axes, signs, the seam rule and the closure charter are
  [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md) §1 and §7; this chapter explains
  and never overrides them. The module specification is
  [`PROGRAM_SPEC.md`](../10_standard/PROGRAM_SPEC.md), "Balanced cases and the
  assembled deck". The decisions behind each rule are listed under Sources.
- **Where the code is.** `sloads/modules/balance/` (`air.py` and `ground.py` assemble,
  `closure.py` is the six-degree-of-freedom closure, `applied.py` the applied sets,
  `engine_cases.py` and `engine_out_cases.py` the engine families); `sloads/rigid_body.py`
  (the relief field, its single owner); `sloads/gear_loads.py` (the gear free body the
  ground families apply); `sloads/export/balanced_deck.py` (the deck);
  `sloads/export/coordinates.py` (reflection, its single owner).
- **Units and frame.** Imperial internal (lb, in, lb-in). Every load here is **LIMIT**:
  the 14 CFR 23.303 factor is stated per case and applied nowhere, per the load-output
  contract. Frame: `x` +aft, `y` +starboard, `z` +up; moments by the right-hand formulas
  of `balance.resultant6`.

### The problem, and the shape of the solution

The airplane balances **at trim**: the flight-envelope balance closes `LZW + LT = Nz·W`
exactly (`test_concept_closure`). The **distributed** load set does not inherit that
balance by itself: the wing spanwise distribution, the tail load, the fuselage inertia
and the trim solve are four separate calculations, and this module is what assembles
them.

A free-free deck needs that assembly. sbeam's SOL 101 has no inertia relief and no
`SUPORT` entry, so a full-airplane model must balance **by construction**: every applied
load card, summed over the whole deck, produces zero force and zero moment about any
point. The method, in one sentence:

> **Assemble every load the airplane actually carries, at the flight condition the case
> actually describes, from the one mass model; measure what fails to balance; then close
> the remainder the way flight does, by accelerating the airplane, with the residual
> stated, gated, and part of the deliverable.**

The proof is structural: the deck is exported on a **determinate support** (one node, six
degrees of freedom), so the support reaction *is* the residual, and the CI gate is that
sbeam's recovered reactions are ≈ 0. A constraint that carries no load is the free-free
demonstration.

## Method

Code: `modules.balance.run`, `modules.balance.air.build_balanced_cases`

`build_balanced_cases` returns one balanced case per condition SELECT picked, and **two**
for a condition that has a hand. The families come in a fixed order: the wing conditions
(symmetric, plus `ACRL`'s applied aileron couple, and the flaps-down ones where the
project carries landing section data); the vertical-tail conditions; the horizontal-tail
conditions; the fuselage conditions; the substitutes; the ground families; the
engine-mount cases; the one-engine-out cases. A condition is assembled only when the whole
chain exists for it: SELECT named it, it has a V-n point, and its CG case resolves to a
**derivable** loading. A case whose CG the weight database cannot produce has no honest
inertia set, and none is invented. **Every condition that does not assemble is recorded**
as a skipped condition with its reason. `run` renders the cases as a reportable result
whose last condition is always that record, so a consumer can state what the assembled
deliverable does *not* cover.

### The applied set

Code: `modules.balance.air.assemble`

`assemble` builds one case and closes its residual. One `BalancedLoad` list per case, each
load tagged with its `source`:

| source | What it is | Where it acts |
|---|---|---|
| `wing-air` | Spanwise strip lift/drag + **free** section moment, both wings | strip 25 % chord, per side |
| `tail-air` | The balancing tail load `LT` from the case's own V-n point, spread by strip area with the couple that keeps its moment (below) | h-tail strip 25 % chord, both halves |
| `wing-inertia` | The loading's `WING`-tagged item mass, spread over WINGINER's spanwise shape, × `−n_z` | strip 50 % chord moved onto the row's own CG, per side: the wing chain's line too |
| `htail-inertia`, `vtail-inertia` | The tail rows, spread over their surface by strip area about their own CG, × `−n_z` | strip 50 % chord |
| `body-inertia` | The fuselage structure spread along the body outline ([chapter 10](ch10_mass_model.md)), and every item the assembly does not spread, × `−n_z` | strip centre; each item's own `(x, y, z)` |
| `body-axial` | The airplane's non-wing drag (rule 6 below) | body stations, at the stated waterline |
| `fuselage-cm` | The fuselage's share of the trim pitching moment (lumped free moment) | wing AC, centreline |
| `aileron-roll` | The FAR 23.349 unbalanced rolling moment `−UNB` (rolling cases only, lumped free couple) | wing AC, centreline |
| `vtail-air` | The fin's distributed side load from `tail_span` (`fy` per strip, `mzz` torsion) | fin strip stations, on the fin's resolved waterline |
| `htail-air` | The h-tail condition's own tail load from `tail_span`, distributed full span (`fz` per strip, `myy` torsion); **replaces** `tail-air` on that case | h-tail strip stations, both halves |
| `htail-induced-roll` | A T-tail fin condition's induced rolling moment on the horizontal tail (below) | h-tail strips, 25 % chord |
| `body-aero` | The wing-body sideslip term, when enabled (below) | body side-area centroid, centreline |
| `engine-thrust` | The user-entered `EngineInput.thrust_lb`, one axial force per engine, `fx = −T` (flight families only, below) | that engine's hub, `prop_cg` |
| `gear-main`, `gear-nose` | LANDLOAD's own wheel reaction + its patch→node couple (ground families only) | the leg's reference point |
| `ground-lift` | `L × W` on the AIRLOADS spanwise shape, along the ground line (ground cases 1–12 only) | strip stations, per side |
| `closure-n`, `closure-roll/pitch/yaw`, `closure-self` | The rigid-body relief (below) | on the modelled masses |

The ground families are the exception to the first two rows: they have no flight
condition, so they carry no `wing-air` and no `tail-air`, and their only aero is
`ground-lift`.

Six rules govern the set. Each states what breaking it costs, measured on the shipped
airplanes (the module docstring of `sloads/modules/balance/__init__.py`):

1. **The wing load is computed at the balanced case's own flight condition** (the V-n
   point's `cl`/`V`/`n_z`), the same point the wing load files are computed at: a project
   names its wing cases and states no condition for them. Assembling two halves at
   different conditions puts the force residual at 10–37 % of `n·W`.
2. **A cumulative torsion is not a free moment.** `WingStationLoad.myy` is the torsion
   about the root reference and already contains the sweep and dihedral transfer of
   outboard shear. An assembly applies position offsets itself, so only the **section
   `Cm` free moment** rides on the strip, recovered by subtracting the transfer
   accumulations back out (`balance._free_moments`). Using the cumulative figure
   double-counts the transfer: 20.5 % of `n·W·MAC` on `ga6_normal` PHAA instead of a
   fraction of a percent.
3. **The mass is `weight.items`, once** (the mass single source). Wing inertia is the
   loading's `WING`-tagged items, read as reacted parts (a fuel row partly carried by the
   wing contributes its wing share here and its body share to the body set), spread over
   WINGINER's spanwise *shape* and shifted so the set's centroid is the items' own;
   everything else is carried at each item's entered position. Taking WINGINER's own
   panel mass instead double-counts whatever is in both models (wing-tank fuel: 12–13 %
   of `n·W`). The guard: Σ modelled mass equals the payload case's weight to 1e-9, every
   case.
4. **A load that a free-body cut introduces is never applied in the assembled model**
   (the seam rule). The wing carry-through reaction is *internal* to a full-span model:
   the solver recovers it. `assemble` never reads `body_loads`, and
   `carry_sources_absent` is the drift guard.
5. **A real load with no distributed carrier is lumped and labelled, never dropped.** The
   trim's `Cm` covers wing *and* fuselage; the distributed wing carries only its own
   section `Cm`. The difference, the fuselage's Munk moment, is applied as one free moment
   (`fuselage-cm`), which preserves the total exactly. Omitting it would leave a moment
   residual of the same size for the closure to absorb silently: a real aero load
   disguised as a correction. It is a slope term in `α`, so its size and sign move with
   the case; each case states its value.
6. **The airplane's non-wing drag is carried, and where it acts is stated.** The FLTLOADS
   trim balances the airplane-less-tail drag from the *polar*; the wing strips carry only
   their own chordwise force. The difference is the fuselage, the nacelles and the rest of
   the parasite drag, carried by the `body-axial` load (`balance.body_axial_set`): the
   polar's body-axis `x` force (`drag_cd(config, cl)`) less what the wing strips carry
   (`airloads`' section profile plus lifting-line induced drag), resolved through the same
   `α`. Left out, `residual_fx` *equals* the wing's drag, and the couple the missing force
   leaves about the CG stands as the whole pitch residual. Two things about it:

   - **It is parasite drag.** Both models resolve through the same `α`, so the body-axis
     gap splits exactly into wind-axis parts; the lift parts agree closely while the drag
     part is a `C_D` offset nearly independent of `C_L`, which a lift-model disagreement
     would not produce. The `ΔC_D` is reported per case.
   - **Where it acts is a stated input.** `z_b` is its only free parameter (a pure axial
     force contributes `my = (z − z_cg)·fx`, with no `x` term), and the suite has **no
     body-centreline datum** to derive it from: `root_waterline_z` is the *wing* root.
     Absent an entered `body_drag_waterline_z` it is the wing reference plane, marked
     `assumed`, which is where the trim itself assumes the whole airplane's drag acts
     (single owner `derived_geometry.body_drag_waterline`).
   - **Outside the polar's trusted window it is not applied forward.** Outside
     `constants.POLAR_TRUSTED_ALPHA_DEG` = (−10°, +15°) the difference can invert sign;
     a forward value there is **not applied**, `ΔC_D` is still reported unclamped, and
     `body_axial_clamped` is set. Such a *clamped* case is out of trim by exactly that
     force and its couple.

#### Engine thrust: the one load nothing balances

The user enters one thrust per engine (`EngineInput.thrust_lb`), and it becomes a `FORCE`
at that engine's hub, the node the LRA skeleton carries for every engine. Four rules, all
in the single owner `balance.hub_thrust_set`:

1. **Sign and station.** `x` is +aft (`CONVENTIONS.md` §1), so thrust is `fx = −T`, acting
   at `prop_cg`. `engine_cg` is the fallback for a project that entered a mount and no
   propeller, and thrust with **neither** raises, naming the datum, rather than being
   placed on a guess.
2. **The line is axial.** The thrust-line incidence `i_T` and toe `τ` have no fields and no
   estimator; inventing them would put a lateral and a vertical component into every case
   on an assumed geometry. The propeller normal force, the slipstream band and every
   DATCOM power derivative are outside this method (design note 21).
3. **Flight families only.** A ground case's thrust rating (take-off on a ground roll,
   maximum continuous elsewhere) is a power policy sloads does not hold, and the input is
   one value with no rating. The ground case *states* the entered thrust and does not
   apply it.
4. **Nothing balances it, and that is the physics.** The V-n point the case is assembled at
   is thrust-free: FLTLOADS balances the airplane's drag from the polar and knows nothing
   about power. So the applied thrust is a genuine unbalance in two degrees of freedom,
   `Fx` in full and its couple `−T·(z_hub − z_cg)` in pitch, and the closure carries both:

   ```
   n_x = (D − ΣT) / W          (the closure's longitudinal DOF, +aft)
   ```

   A powered case is therefore not in longitudinal or pitch trim by construction, and the
   1 % pre-closure gate does not apply to its `My`: the residual *is* the thrust, in
   closed form. A case whose entered thrust equals its own net drag closes at `n_x = 0`.

**Asymmetric installations are stated, not handled.** A different thrust per engine (or
one engine of a pair) yaws the airplane, and that yaw is a moment `is_handed` cannot see:
handedness reads lateral force and rolling moment, and a pure `fx` off the centreline makes
neither. So the case is emitted unhanded, the closure's `ṙ` carries the moment in full, and
the case note says both that no twin was minted from the asymmetry *and* that a twin got
from another source (a fin load, a 23.427(a) split) mirrors the installation along with
everything else, making that twin the mirror-image airplane's case, not this one's. The
mirror installation is a project the user enters. Thrust is off unless entered, which is
every shipped example.

#### The balancing tail load along the tail

`LT` comes from the trim as one force at station `xt`. It is spread over the horizontal
tail's strips in proportion to strip area, both halves alike, at each strip's 25 % chord
point `x_i`:

    f_i = LT · (c_i Δs_i) / S          m_i = f_i · (x̄ − xt),   x̄ = Σ f_i x_i / LT

The free pitching couple `m_i` makes the set's force and pitching moment the trim's
exactly, so no case residual depends on the spread. The area shape is a stated modelling
assumption, the same one `tail_span` uses for the surface's own design loads; the trim
supplies no spanwise distribution. The tail's mass is spread over the same strips, so the
member carries the difference of the two. A project with no tail planform keeps one force
on the centreline and its tail mass at a point, and the case says so. Owner:
`balance.trim_tail_set`.

#### Checking the balancing tail load's centre of pressure

Code: `modules.balloads.run`

BALLOADS (Reference 1 Ch 8 and 9; BALLOADS.BAS, Appendix C p497) is an off-pipeline
cross-check of the trim tail load above. FLTLOADS balances the V-n envelope with an
*approximate* tail centre of pressure (`XTC`, about 5 % of the tail MAC flaps up; `XTF`,
about 25 % flaps down; Ch 8, "Assumption"). BALLOADS recomputes the balancing load
**rationally**, resolving it into the angle-of-attack load at 25 % tail MAC (`LT25`) and the
camber and elevator load at 50 % (`LT50`), for every flaps-retracted V-n point. It reuses
SELECT's balance routine (`select.htail_balance`) rather than re-deriving it, so the check
cannot drift from the production balance. Its contribution is the comparison: the rational
centre of pressure converted back to a fuselage station, `XT = xt25 + (CP − 25)(xt50 −
xt25)/25`, reported against FLTLOADS' assumed `XTC`, with the difference `DXT`. It also
reports the elevator load beside the total (SELECT's `elevator_load`), which makes Ch 9's
point that the elevator load is **not** always opposite the stabilizer load.

### The residual: measured before closure, and part of the deliverable

The six-component resultant of the applied set is taken about the case's CG
(`balance.resultant6`) **before** any relief is applied. That number is the physics: how
well the independently computed wing, tail and inertia sets agree. The acceptance gate sits
on it, not on the corrected result:

```
|ΣFz| / (n·W)        < 2.5 %    (force -- `balance.FORCE_RESIDUAL_ACCEPTANCE`)
|ΣMy| / (n·W·MAC)    < 1 %      (pitch  -- `balance.RESIDUAL_GATE`)
```

**The two halves carry different numbers.** Pitch meets 1 % everywhere with an order of
magnitude to spare. Force is bounded by the strip lift distribution's integral against the
trim's closed-form `CL·q·S`, a *model* difference rather than a quadrature error (it
converges to a finite floor as `elements` → ∞), and its size tracks the **quality of the
airplane's lift model** rather than the assembly: `ga6_normal`, whose aero and planform come
from a printed source, is the best of the shipped examples, and the concept configurations
are the worst. None of them is a printed oracle; the balanced full-span model has no
Appendix A figure behind it, and the FAR 23 replication core stays oracle-locked
independently of this number. So the force acceptance is the value `tests/test_balance.py`
enforces as its hard stop, and its per-example, per-family ratchet stays beneath it as the
regression guard. A **clamped** case (above) is gated per case instead and is split out by
`balance.residual_gate_family`.

The pitch residual, with the non-wing drag carried, is the same lift-model floor and is flat
in `elements`. The residual and the relief applied are stated in the result, the UI and the
deck `$` header (`CONVENTIONS.md` §1: *the residual is part of the deliverable*).

**Some degrees of freedom are deliberately not gated this way**, because in them the
airplane is *supposed* not to balance:

- **`Fx` (drag).** Nothing else in the assembled model reacts drag: the suite has no
  distributed thrust. The longitudinal closure *is* FAR 23's `n_x`.
- **`Mx`/`Mz` on a handed case.** A rolling case's `Mx` residual is exactly the applied
  aileron couple; a yawing case's `Mz` residual is the fin load's whole yaw moment. The
  airplane rolls, or yaws: the residual is the case's content, and its gates are identities
  and pinned values, not smallness.
- **`Fz`/`My` on a horizontal-tail case.** Its applied tail load is the condition's own and
  replaces the trim tail load its V-n point balances at, so the airplane is genuinely out
  of trim: the residual is that mismatch in full and the vertical and pitch closure is the
  motion it causes. What is gated at 1 % is the case's **trim half**, the same case with
  the trim load restored.
- **Every component of a ground case.** The inertia set enters at `n_z = 0`, so the
  pre-closure resultant *is* the gear reactions plus the lift, and the load factors are the
  answer rather than an error. The gate is LANDLOAD's own closed form.
- **A powered, engine-mount or one-engine-out case.** The thrust couple, the engine
  increment or the engine pair's couple is applied in full; the flight case each rides on
  is gated as itself.

The exemption has one code owner, `balance.residual_gate_applies` (`CONVENTIONS.md` §7),
and every surface that reports a worst residual asks it which cases the maximum is taken
over. A lateral case is **not** exempt: what 23.441/23.443 exempts is the `Fy`/`Mz` pair,
and neither appears in the force and pitch fractions, which measure its symmetric half.

### The closure: one rigid-body field

Whatever the applied set fails to balance is closed the way flight closes it: the airplane
accelerates, and every mass reacts. The relief is the **rigid-body d'Alembert field**,
written once in `sloads/rigid_body.py`. It is the standard result for a free body
accelerating under an unbalanced load; no suite program assembles an airplane, so no suite
source states it, and it is validated by independent producers instead (Validation):

```
f_i = −w_i (n + ω̇ × r_i)          moment about the CG:  −[I]{ω̇}

translation:  n = (n_x, n_y, n_z) = ΣF / W        (decoupled ratios, in g)
rotation:     [I]{ω̇} = {ΣM}                       (one coupled 3×3 solve)

roll   ṗ  →  fy = +w·ṗ·dz ,  fz = −w·ṗ·dy
pitch  q̈  →  fx = −w·q̈·dz ,  fz = +w·q̈·dx
yaw    ṙ  →  fx = +w·ṙ·dy ,  fy = −w·ṙ·dx
```

Six degrees of freedom, six properties worth knowing:

- **The translational three stay decoupled ratios** `n = F/W` because the mass set's
  centroid *is* the reference: a uniform load factor produces no moment, and the load
  factors come out directly in g, the way FAR 23 states them. Everything is
  **weight-space**: items contribute `w_i` (lb), inertias are `Σw·d²` (lb-in², directly
  comparable with `MassItem.ixx` and WTONECG), and angular accelerations come out in `1/in`
  (g per inch of arm); `rigid_body.radians_per_s2` is the only conversion.
- **The rotational three are one coupled solve**, because `Ixz` is first-order (on
  `ga6_normal` about 5 % of the pitch inertia; Worked example). Three independent ratios
  would be wrong, not approximate: a rolling airplane with non-zero `Ixz` yaws.
- **Every angular acceleration applies two force components.** The omitted companion is the
  whole difference between `Σw·d²` and a moment of inertia, and its size differs from one
  degree of freedom to the next, which is why the field has one owner instead of special
  cases per axis.
- **A mass still resists rotation about its own centre**, and contributes `−[I_self]{ω̇}` as
  a free moment at its node. A point row's `I_self` is its entered inertia. A wing or tail
  strip's is that of a uniform chordwise line of mass, `w·c²/12` about both axes across the
  chord, in yaw as in pitch. A spread row's *entered* inertia is dropped, because the spread
  already is that inertia. One owner decides, `sloads/mass_points.py`.
- **The relief is spread over the inertia loads already in the model**: the same masses, at
  the places the assembled model carries them (wing mass out along the span, not on the
  centreline where the database enters it), so no relief lands on a node the airplane has no
  mass at.
- **The relief is referred to the mass set's own centroid**, not to the entered CG. The two
  coincide on nearly every loading, but an angular acceleration about the wrong point leaves
  `−ω̇ × Σ wᵢrᵢ` of unclosed force, which grows with `ω̇`. The reported residual is still
  stated about the CG; only the relief is solved where it is exact.
- **After closure, all six resultants about the CG are zero to machine precision**, and the
  same closure is re-derived from the exported deck's own `GRID`/`FORCE`/`MOMENT` card text,
  which is what catches distinct loads collapsing onto shared nodes.

**Handedness.** The starboard case is computed; the port twin is its **reflection** through
the single owner in `export/coordinates.py` (`y → −y`; forces `fy` negates; moments `mx`/`mz`
negate, `my` does not, a moment being an axial vector). The FAR 23 core never sees
handedness; the case id gains an `L`/`R` suffix. Everything even under the mirror is
*identical* in the twin (vertical, longitudinal, pitch); everything odd reverses (`ṗ`, `ṙ`,
`n_y`, the couple). A case is handed iff its **applied** set carries lateral content or a net
rolling moment, evaluated before closure: read from `Σ|fy|` and applied couples, not from a
net that may cancel, and the net rolling moment against `HANDEDNESS_TOL · n·W · b/2`.

**The rolling case.** `ACRL` (FAR 23.349 accelerated roll) carries the unbalanced rolling
moment, derived as −(1 − 0.75) × condition A's root bending (design note 52), as a single
labelled free couple `mx = −UNB` at the wing AC. WINGINER's Appendix-A-locked model never
distributes the aileron's own lift increment (the suite has no aileron butt lines; stated in
band), so neither does the assembly. The pre-closure `Mx` residual is therefore **exactly**
the applied couple, gated as such, and the case is emitted as a handed pair.

### The lateral balance: the empennage cases

Code: `modules.balance.lateral.lateral_aero_terms`

Each of the four SELECT vertical-tail conditions, `SUDDEN RUDDER`, `YAW TO SIDESLIP`,
`YAW 15 NEUTRAL` and `SIDE GUST`, becomes a balanced full-span case: the symmetric machinery
at the condition's V-n point (all four sit near `n_z` ≈ 1) **plus** the fin's distributed
side load, closed in six degrees of freedom and emitted as a handed pair. No new
aerodynamics enters: the fin load is SELECT's, `LV` per FAR 23.441(a)(1)–(a)(3) and
23.443(c) (Reference 1 Ch 9, `SELECT.BAS` subroutine 8300), distributed along the span by
`tail_span`'s chord-proportional shape and mapped to airplane axes by
`export/coordinates.py`. The lateral equilibrium about the CG:

```
ΣFy:   L_v − W·n_y = 0                    →  n_y = L_v / W
ΣMz:   L_v·(x_v − x_cg) + Σ mzz = Izz·ψ̈   →  ψ̈  from the coupled solve
ΣMx:  −L_v·(z_v − z_cg) = Ixx·ṗ + Ixz·ψ̈   →  ṗ  from the coupled solve
```

**The pre-closure lateral residual is the entire applied lateral aero, by construction.**
Unlike the symmetric case, where aero and inertia nearly cancel, there is nothing for a
rudder kick to cancel against: the lateral aero (the fin's load, plus the wing-body term
below when enabled) is reacted by rigid-body motion alone. So the 1 % smallness gate is
meaningless laterally, and the gates that replace it are in Validation.

**The wing-body term is off by default**, and with it off the two lateral degrees of freedom
err in opposite directions: `ψ̈` is over-stated (the body's couple opposes the fin's;
conservative) and `n_y` is **under**-stated (the body-and-wing side force adds to the fin's;
not conservative). Every lateral case states which state it is in and the numbers; the fin's
own design load is SELECT's, unchanged.

#### Where the fin sits

The roll equation needs the fin's height above the CG. It is resolved once, by the single
owner `tail_geometry.vtail_root_waterline`, with the provenance (`assumed`) carried into the
result and the deck header:

```
vtail root waterline (tail_geometry.vtail_root_waterline):
  entered vtail polyline   →  its own root waterline                    (assumed = False)
  explicit input           →  use it                                    (assumed = False)
  T-tail with h_tail_z     →  root_waterline_z + h_tail_z − vtail_span  (assumed = True)
  fuselage outline present →  z_centre(x_vtail) + height(x_vtail) / 2   (assumed = True)
  otherwise                →  root_waterline_z                          (assumed = True)
  no layout / no data      →  0.0, with a loud note
```

The polyline leads because it is the airplane's own statement of where its fin is; every
other branch reconstructs that placement from something else. A disagreement between the
polyline and an explicit input is refused, not resolved by precedence. The conventional
branch is the top of the fuselage (where the three-view draws every fin from); the T-tail
branch is the inverse of the three-view's own default, which puts a T-tail's horizontal
surface at the fin tip. With no outline the wing root alone stands in, stated. The fin's
height is a load quantity: it is the lever arm of the roll moment every side load makes
(`CONVENTIONS.md` §7.2).

#### The T-tail's induced rolling moment

On a T-tail fin condition the case also carries the horizontal tail's induced rolling
moment, AC 23-9 ¶5a `M_r = 0.3 q S_H b_H β` (23.427(c)), as the `htail-induced-roll` strips:
chord-proportional at 25 % chord, upward on one side and downward on the other, no net lift
and half the moment at each root, in the sense of the fin's own root rolling moment (¶5d);
the closure's roll acceleration reacts it. Its owner is `tail_span.induced_roll_moment`,
explained in [chapter 5](ch05_empennage_loads.md); static strength only, not a flutter
input.

#### The wing-body sideslip term

Method, signs and the DATCOM oracle: `00_theory_sources.md` (`lateral_body_aero` row);
conventions: `CONVENTIONS.md` §1 and §7. Here, what the term does to the lateral balance.

`lateral_aero_terms` computes the term for every lateral case, whether or not it is applied,
so the case can say what it did. With `aero_coeffs.lateral_body_aero.enabled` the applied
lateral set gains one `body-aero` load: the wing-body side force `Y = Cy_β·q·S·β` at the body
side-area centroid on the fuselage centreline, and a free couple such that the pair's yawing
moment about the wing 25 %-MAC station `xw` is exactly `N = Cn_β·q·S·b·β`. `β` and the fin's
own derivatives come from SELECT's condition; the body's come from DATCOM 5.2.1.1 / 5.2.3.1
on the fuselage outline at the case's own Reynolds number (`K_Rl` is a Reynolds-number
function, so the computed default is per case), unless entered, when the entered value
stands for every case. About the case CG the pair reads `N_cg = N − (x_cg − xw)·Y`
(`lateral_body_aero.transfer_cn_beta`). The lateral equilibrium becomes

```
ΣFy:   L_v + Y − W·n_y = 0                          →  n_y = (L_v + Y)/W
ΣMz:   L_v·(x_v − x_cg) + N_cg + Σ mzz = Izz·ψ̈       →  ψ̈  from the coupled solve
ΣMx:  −L_v·(z_v − z_cg) − Y·(z_b − z_cg) = Ixx·ṗ + Ixz·ψ̈
```

At `+β` `Y < 0` (port) like the fin's restoring load, so `|n_y|` rises; the body couple
`N > 0` (nose port, destabilizing) opposes the fin's, so `|ψ̈|` falls, and on
`YAW TO SIDESLIP` (23.441(a)(2)) can reverse, which is the regulation's overswing under full
rudder, not a failure (design note 19 §4). The gate that does apply is static directional
stability, fin + body `Cn_β` restoring about `xw`, stated on every case and flagged when it
fails. `SUDDEN RUDDER` (`β = 0`) is untouched exactly. Munk's isolated-body couple, retained
as the independent producer (`fuselage_moment.munk_yaw_slope_per_deg`), sits below DATCOM's
wing-body value. DATCOM's `S_0` sits at 90 % of the body length, so on a coarse outline (a
linear cone from the maximum section to the tail) `Cy_β` can be well above an estimate taken
from the base area; a finer entered outline moves it, and the case note carries the number
either way.

### The horizontal-tail conditions

One h-tail condition has a genuine hand: 23.427(a) takes the largest-magnitude symmetric tail
load and applies 100 % of half of it on one side and `pc = min(100 − 10(n−1), 80)` percent on
the other. SELECT owns that split (`select_htail_unsymmetrical`, oracle-locked, with the
approved M1-4 deviation; SELECT.BAS 6030-6180, Reference 1 Appendix C p440-441); the assembly
**distributes** it and never recomputes it.

**The tail load replaces the trim load.** `RH + LH` *is* the condition's whole tail load, so a
case carrying `vn.lt` beside it would count the balancing part twice. The strips come from the
full-span `tail_span` table, **air only**: the surface's mass items stay in `htail-inertia`
and are accelerated by the closure field, so each mass enters one set, as with the fin.

**The residual is the maneuver.** The governing condition on both examples below is an
unchecked maneuver, and its V-n point is a balanced one at `n_z ≈ 1`: an abrupt elevator
input, with the wing still at trim lift.

| | ga6_normal (V-n 74, CG4) | concept_regional_jet (V-n 34) |
|---|---|---|
| applied tail load (RH / LH) | −700.3 / −504.2 lb (pc 72 %) | +6,076.8 / +4,861.5 lb (pc 80 %) |
| trim tail load at that point | −177.5 lb | −1,428.3 lb |
| pre-closure `Fz` | −1,023.6 lb (−49.8 % `n·W`) | +12,272.7 lb (+37.1 %) |
| pre-closure `My` | +205,143 lb-in (144.0 % `n·W·MAC`) | −5,977,951 lb-in (−177.9 %) |
| pre-closure `Mx` (roll) | −6,627 lb-in (−1.60 % `n·W·b/2`) | +72,547 lb-in (+0.55 %) |
| closure | Δn −0.496 g, q̇ +642.9 °/s², ṗ −30.7 °/s² | Δn +0.372 g, q̇ −112.1 °/s², ṗ +9.2 °/s² |

```check
from sloads.modules.balance.air import build_balanced_cases
from sloads.modules.select import default_envelope
from sloads.rigid_body import G_IN_S2
deg = lambda a: math.degrees(a * G_IN_S2)
ga = next(c for c in build_balanced_cases(example("ga6_normal")) if c.label == "UNSYMMETRICAL" and c.hand == "R")
rj = next(c for c in build_balanced_cases(example("concept_regional_jet")) if c.label == "UNSYMMETRICAL" and c.hand == "R")
half = lambda c, s: sum(l.fz for l in c.loads if l.source == "htail-air" and l.side == s)
ybar = lambda c: sum(l.y * l.fz for l in c.loads if l.source == "htail-air") / (half(c, "R") - half(c, "L"))
ga.vn_case  ->  74
half(ga, "R")  ->  -700.3
half(ga, "L")  ->  -504.2
half(ga, "L") / half(ga, "R")  ->  0.72
gapts = {p.case: p for p in default_envelope(example("ga6_normal")).vn}
gapts[74].lt  ->  -177.5
ga.residual_fz  ->  -1023.6
100 * ga.residual_fz / (ga.nz * ga.weight_lb)  ->  -49.8
ga.residual_my  ->  205143
100 * ga.residual_my / (ga.nz * ga.weight_lb * ga.mac)  ->  144.0
ga.residual_mx  ->  -6627
100 * ga.residual_mx / (ga.nz * ga.weight_lb * ga.semi_span)  ->  -1.60
ga.delta_n  ->  -0.496
deg(ga.q_dot)  ->  642.9
deg(ga.p_dot)  ->  -30.7
ybar(ga)  ->  33.80
rj.vn_case  ->  34
half(rj, "R")  ->  6076.8
half(rj, "L")  ->  4861.5
half(rj, "L") / half(rj, "R")  ->  0.80
rjpts = {p.case: p for p in default_envelope(example("concept_regional_jet")).vn}
rjpts[34].lt  ->  -1428.3
rj.residual_fz  ->  12272.7
100 * rj.residual_fz / (rj.nz * rj.weight_lb)  ->  37.1
rj.residual_my  ->  -5977951
100 * rj.residual_my / (rj.nz * rj.weight_lb * rj.mac)  ->  -177.9
rj.residual_mx  ->  72547
100 * rj.residual_mx / (rj.nz * rj.weight_lb * rj.semi_span)  ->  0.55
rj.delta_n  ->  0.372
deg(rj.q_dot)  ->  -112.1
deg(rj.p_dot)  ->  9.2
ybar(rj)  ->  59.69
```

Rule 7's invariants hold first: each half's applied `fz` sums to SELECT's own RH and LH, and
the LH/RH ratio is 23.427(a)'s `pc` (72 % at `n` ≈ 3.8 on the ga6, the 80 % cap on the
regional jet). That is the standard treatment of an unbalanced pitching maneuver: the pitch
acceleration is what 23.423/23.427 are about, and inertia relief is what sizes the fuselage
under it. The case is a **tail and fuselage** design case: its wing loads carry about 0.5 g of
relief and are not the wing's critical set.

**Two closed forms check what is applied**, because concept mode has no printed oracle here
(P1 rule 2):

```
Σ fz over each half   =  SELECT's own RH, LH            (exact, both examples)
Σ y·fz                =  (RH − LH) · ȳ                  (ratio 1.000000000)
```

with `ȳ` the chord-weighted centroid of the half planform (33.80 in on the ga6, 59.69 in on
the regional jet): the chord-proportional distribution puts the same shape on both halves, so
only the scale differs.

**Handedness comes from the distribution.** The case carries no side force and no free `mx`,
so `is_handed` reads the **net applied rolling moment** against `HANDEDNESS_TOL · n·W · b/2`.
The two populations do not overlap: a mirror-symmetric applied set nets about 1e-17 of that
scale, this case of order 1e-2. The port twin is the starboard case reflected, which is
precisely 23.427(a)'s "either side": the two halves' loads swap, and both hands are in the
deck.

#### The symmetric tail conditions and the fuselage conditions

SELECT's flaps-retracted balancing (23.421), manoeuvre (23.423) and gust (23.425) loads are
the trim load **plus** an increment the wing cases do not carry, so a tail or aft body sized
on the wing cases alone is sized short (design note 88 §1, with the measured shortfall per
airplane). Each is assembled as above: its own total in place of `vn.lt`, no hand, emitted
once. Two routes give the pitching moment of an unchecked manoeuvre: SELECT multiplies the
elevator increment by its arm, and the closure sums every load of the assembled airplane.
They agree within the gate of `tests/test_balance.py`; the trim half closes inside the same
gates as a wing case.

A **checked** manoeuvre is the one with a limit. Its load answers the pitch acceleration of
23.423(b), `39 n (n − 1.5) / V`, through the pitch inertia of the case's own masses, which is
also what the closure divides by. The increment acts at the tail's 50 % chord, the arm it is
sized on (Reference 1 Ch 9 p74: "the distance of the cg to .5 mac of the tail";
`LT50UNBALH7CASE` in SELECT.BAS, Appendix C p436), and the balanced load keeps its own split,
so the assembled airplane accelerates as the rule says. Appendix A p237 prints the split so
for the push-over and leaves the balanced 50 % chord share, 5.34 lb, out of the pull-up;
sloads keeps it in both. On the `rod_estimate` inertia basis the case's acceleration is the
rule's times the ratio of the rod inertia to the masses'; the deck says so on each such case.

The **flaps-extended** tail conditions, the balancing loads of 23.421 and the gust of
23.425(a)(2), are assembled the same way on the landing wing, as is any other tail or fuselage
condition SELECT finds at a flaps-down V-n point. That wing needs landing section data; where
a project enters none, the condition is not assembled and the record states its tail load.
The trim half of such a case takes its tail load at `XTF`, the station FLTLOADS balanced it at.

A **fuselage** condition (Ch 9) is a V-n point and nothing more, so its case is the plain
symmetric one there. Where a symmetric wing case already sits at that point the two are the
same loads, and the record names the wing case instead.

A condition on a loading the weight items cannot produce has no inertia to balance it with.
Its **substitute** (`select.substitute_conditions`) is the result of the same search over the
derivable loadings: a real condition, less severe by an amount that depends on the airplane's
loadings and is stated on the case with both loads.

### The ground families: FAR 23.471 to 23.499

Code: `modules.balance.ground.build_ground_cases`

The ground families have **no V-n point**. The LANDLOAD conditions (level and tail-down
landing, one-wheel landing, braked roll, side load; [chapter 8](ch08_ground_loads.md)) are
assembled here, and only here, because a ground case is irreducibly three-dimensional: the
wheel reactions act at a contact patch well below the CG and far off the centreline (Worked
example). **Those lever arms are the load case**, and a per-component fuselage deck is planar
by construction, so the assembled free-free deck is where ground cases are born.

#### What a ground case does not have

| | flight families | ground families |
|---|---|---|
| case source | SELECT's condition + its V-n point | `landing.py` cases 1–24, through `gear_loads` |
| load factor | **given** by the V-n point | **solved**: the inertia set enters at `n_z = 0` |
| aero | the wing distribution at the point's `cl`/`V` | none, except `L × W` lift on cases 1–12 |
| balancing tail load | `tail-air` (`vn.lt`) | none: Ch 20 has no balancing tail load to invent |
| weight / CG | the payload case at the V-n point's CG | the roled landing loading at the **case's own design weight** (23.473(a): 23.479/481/483 at the design landing weight, 23.485/23.493 at take-off weight) |
| acceptance | force < `FORCE_RESIDUAL_ACCEPTANCE`, pitch < `RESIDUAL_GATE` | the LANDLOAD closed-form identity (below) |

The weight split is why the loadings are keyed by **case number**, not by name: cases 1–12 and
19–22 both name `aft max landing` at different design weights, and a name lookup would return
whichever was derived first. A ground case whose loading the weight database cannot produce is
skipped and **recorded**, never invented, through the same skipped-condition path the flight
families use.

**Which cases assemble.** 1–24, one balanced case each plus a twin where the family has a hand.
The even members of the three 23.485 pairs (20, 22, 24) are LANDLOAD's *own* opposite drift
direction and are minted by **reflecting** the odd member, so the reflection operator gains an
external check: `reflect(19)` reproduces case 20's `NS`/`ROLLP`/`YAWP` sign-flipped and equal.
Cases **25–33**, the 23.499 supplementary nose-wheel family, carry nose reactions only (no
main-gear reaction exists in them), so they are gear-design cases, not an airplane in
equilibrium. They are recorded as `gear-design-only`, and the gear load report carries all 33.
The two deliverables therefore carry different case sets, 24 against 33, and say so.

#### The applied set

| source | What it is | Where it acts |
|---|---|---|
| `gear-main`, `gear-nose` | LANDLOAD's own reaction, per wheel, **unchanged** | the leg's reference point, with the patch→node lever-arm couple |
| `ground-lift` | `L × W_case` on the AIRLOADS spanwise **shape**, both wings (cases 1–12 only) | strip stations, along the **ground line** |
| `wing-inertia`, `htail-inertia`, `vtail-inertia`, `body-inertia`, `closure-*` | exactly as for the flight families, entered at `n_z = 0` | unchanged |

Three rules:

1. **The reaction is LANDLOAD's, and the transfer is exact.** `gear_loads` is a pure consumer of
   the oracle-locked reaction table, so assembling a ground case puts no Appendix A figure at
   risk. Each wheel arrives as a force **and** the couple `M = (patch − node) × F`, so the pair
   has the identical resultant the reaction had at the patch, taken about a deliberately
   arbitrary reference (about the CG a dropped couple could cancel). Applying the force without
   the couple still sums to zero at a determinate support, which is why the guard exists and
   why a negative control drops the couple on purpose.
2. **Lift is on the landing families only, and it acts along the ground line.**
   `L = lift_factor × W_case` on cases 1–12: the manual's own split, since
   `landing.landing_reactions` carries the `lf·WL` term for exactly those cases, and 23.473(a)
   draws the same line. Only the *shape* is borrowed from AIRLOADS, so no speed, `CL` or V-n
   point is involved; the section `Cm` and the induced `fx` are deliberately **not** carried,
   because they scale with `q·CL` and this case has neither. The vector is
   `(L sin ρ, 0, L cos ρ)`: lift is perpendicular to the flight path, at touchdown the flight
   path is the runway, and the airplane sits at `ρ` to it. Since LANDLOAD sums `lf·WL` into the
   **ground-line** vertical, a lift applied along `z` would enter that sum short by `cos ρ`;
   applying it along the ground line keeps the gate an identity rather than a tolerance.
3. **The ground-handling families carry no lift at all** (23.485/23.493), and the wing is not
   load-free there: it still carries its own inertia at the case's solved load factor.
   `GROUND_NO_LIFT_NOTE` says exactly that, in band, because "no lift" and "no load" are easy
   to confuse.

The masses are rule 3 of the flight families unchanged: one model, `weight.items`, spread for
the wing and carried at its own node for everything else. The legs' own weights ride that same
field (`LandingGearInput.weight_lb`, per leg, `0.0` = *not stated*), so each mass enters exactly
one set.

#### Nothing is given, so everything is solved

The inertia set enters at `n_z = 0` and the whole rigid-body field is solved. That is what the
regulation asks for:

> **FAR 23.471.** *"the external reactions must be placed in equilibrium with the linear and
> angular inertia forces in a rational or conservative manner."*

A six-degree-of-freedom rigid-body closure over the itemized mass model is that sentence, and
the solved field has an independent closed-form check, because LANDLOAD reaches its own inertia
factors by lever arms and FAR percentages with no mass matrix anywhere in it. Rotate the solved
translation back to the ground line (`frames.to_ground_line`):

```
NVP = n_z cos ρ − n_x sin ρ        NDP = n_x cos ρ + n_z sin ρ
NS  = n_y                          (lateral, normal to the rotation — unrotated)

Iyy·q̈ = PITCHP + the ground-line lift term       Ixx·ṗ = ROLLP       Izz·ṙ = YAWP
```

The translational three are an **exact identity**. The rotational three are compared after
three named frame moves (centroid → CG, contact patch → whichever arm point that family's own
formula measures to, body axes → ground line), with the lift term rebuilt in closed form and
subtracted: an identity on the one-wheel family's shared tread arms, bounded elsewhere because
the BASIC truncates its printed lever arms to three decimals. Both corrections are shown to be
non-trivial by a negative control.

**`ρ` is measured, never re-derived.** It is `atan2(dm, vm) − atan2(DMP, VMP)`, the angle
between LANDLOAD's own two resolutions of one reaction (`gear_loads.ground_rotation_deg`), so
the check is independent of how `beta` is built. `ρ` is `−GRA` in **every** attitude: the
printed `LANDLOAD.BAS` builds `beta` as `gamma − GRA(1)` for the level attitude but `+GRA(2)` /
`+GRA(3)` for the other two, the wrong sign, corrected as an approved deviation
([`02_approved_corrections.md`](02_approved_corrections.md)). **`ρ` appears in the check and in
the lift axis, and nowhere in the load path.**

**Handedness** works as for the flight families, with one exception the manual owns: for the
23.485 pairs the hand is *passed in*, because LANDLOAD supplies both drift directions under ids
of their own (`LG-19` port, `LG-20` starboard). Every other family's hand is **measured** by
`is_handed`, including the one-wheel family, which the net-rolling-moment test catches: all the
vertical reaction sits at one `y` and there is no side force at all. Its two hands are
`LG-10L`/`LG-10R`.

#### Why `RESIDUAL_GATE` does not apply

**The pre-closure residual is the whole applied load, by construction**, the same standing as
the lateral and horizontal-tail cases and for the same reason: there is nothing to cancel
against. At `n_z = 0` the inertia sets contribute exactly zero force, so `ΣF` before closure *is*
the gear reactions plus the lift, and `n = ΣF/W` is the answer rather than an error. Nothing
trims the case in pitch either: distributing the lift on the wing, where LANDLOAD nets it at the
CG, leaves a pitching moment the manual never forms, reacted by pitch acceleration alone. An
airplane at touchdown is an accelerating body, not a trimmed one. The gates that apply in place
of smallness are in Validation.

### The engine-mount cases

Code: `modules.balance.engine_cases.build_engine_cases`

ENGLOADS ([chapter 7](ch07_engine_loads.md)) publishes every 23.361/23.363/23.371 condition as a
mount-local load at the engine's combined CG: the torque, the gyroscopic couples, the thrust and
a vertical `n·W` on the engine alone. The regulation pairs most of them with a flight state of
the whole airplane: 23.361(a)(1) take-off torque "acting simultaneously with 75 percent of the
limit loads from flight condition A"; (a)(2) maximum-continuous torque with 100 %; (a)(3) and
FAR 25.361(a)(3)(i)/(ii) with "1 g level flight loads"; 23.371(b) the gyroscopic couples, the
gyro thrust and `n = 2.5`; FAR 25.371 the same at the A2 load factor.

**The case is a scaled parent plus the engine increment.** The parent is an assembled flight case
at a V-n point in the block of SELECT's delivered PHAA run (condition A: its own point; 1 g:
`BAL C`; the gyro: `MAN A`; table `EM_BALANCED`), scaled to the load factor ENGLOADS states for
the engine. A closed balanced set scaled by a constant stays closed, so the parent's air, inertia
and relief scale together and the engine increment is the only new content. The engine's
**vertical is not re-applied**: its mass is already in the parent's inertia, at the parent's `n`,
and adding ENGLOADS's `n·W` at the mount would count it twice.

**The increment lands on the engine's own nodes**: the couples at the mount (`engine_cg`), the
thrust at the hub (`prop_cg`), each load carrying `carrier = "engine-<i>"` so the LRA router puts
it on that engine's pair. **The propeller torque is trimmed by aileron**: an equal and opposite
`aileron-trim` free couple at the wing aerodynamic centre, so the case stays unhanded and in roll
balance; a counter-rotating pair applies none. The gyroscopic couples and the thrust are reacted
by the closure (`q̇`, `ṙ`, `n_x`).

**A gyroscopic case applies every engine at one airplane state.** 23.371(b) is a flight state (a
yaw rate, a pitch rate, `n = 2.5` and the gyro thrust) and every engine is in it: each engine's
ENGLOADS thrust at its hub and gyroscopic couples at its mount, at the sub-case with the same
airplane rates (a counter-rotating engine's couples come out reversed through its signed angular
momentum). The ENGLOADS thrust replaces each engine's entered hub thrust, which the parent is
assembled without; the net axial force is reacted by the airplane's longitudinal inertia and
stated in band. A torque case applies no thrust of its own and keeps every entered thrust.

Engine-mount cases are **per engine and never mirrored**: ENGLOADS computes every engine and every
gyroscopic sign combination, so a reflected twin would be a second copy of a delivered case. They
follow the ground families, and the conditions not assembled are recorded: 23.363 ("may be
assumed to be independent of other flight conditions") and the turbine's sudden stoppage,
23.361(b)(1), are mount-local (`EM_MOUNT_LOCAL`).

### The one-engine-out cases

Code: `modules.balance.engine_out_cases.build_engine_out_cases`

ONENGOUT marches a twin's yaw transient after one engine fails (14 CFR 23.367; Reference 1 Ch 11
p87-88) and SELECT names its peak as a fin condition; on a wing-mounted twin it is the largest
fin load the airplane sees. **The transient is not re-run; its governing instant is assembled**:
the instant of peak total fin load ONENGOUT already names, taken quasi-statically, which is what
every other fin condition is. Each case is

- a **1 g parent**: FLTLOADS's `BAL C` / `BAL D` / `STALL 1G` for the VC / VD / VS case
  (`OEI_PARENT`; the low end, VMC when entered, is on the 1 g stall point), at the flight CG case
  whose march governs and the V-n altitude nearest ONENGOUT's (`oei_parent_point`, the one owner
  of the pairing, which `tail_span` also uses);
- the **fin distribution** at the peak, the one `tail_span` already builds for the condition;
- the **engine pair** at that instant: the live engine's thrust at the mirror of the failed hub
  (ONENGOUT's own arm) and the failed engine's remaining thrust and windmill drag at its hub, from
  `one_engine_out.engine_forces_at`, the schedule the march turned into its yawing moment. With
  them the closure's yaw is the march's (fin moment less engine moment), not a fin-only yaw. The
  windmill drag is the failed engine's own when entered (`EngineInput.windmill_drag_cd`), else
  ONENGOUT's Glauert term, which the manual calls the most it can be, delivered as that bound and
  stated so in band. The march is forced by the same drag, so the hub drag, the fin load and the
  closure's yaw are one airplane state;
- **no wing-body sideslip term**: ONENGOUT's angle is a yaw angle, not a sideslip
  (`OEI_L7_NOTE`).

One engine's failure is computed per speed; the mirrored engine's is its **reflected twin under
its own id** (the `LG-19`/`LG-20` precedent), valid on a mirror-symmetric installation and
computed on its own otherwise. A case that did not recover is recorded, not assembled. The
23.367(a)(2) cases state `ULT SF=1.0`.

## Assumptions and limitations

- **The closure is rigid-body.** The relief is the d'Alembert field of a rigid airplane; no
  elastic, aeroelastic or dynamic response is modelled. Angular accelerations are those of a
  rigid body under the applied unbalance.
- **The fuselage's pitching moment is lumped.** The Munk moment has no distributed carrier and is
  applied as one labelled free moment (`fuselage-cm`) at the wing AC.
- **The aileron's lift increment is not distributed.** The `ACRL` couple is one free couple at
  the wing AC, because WINGINER's model has no aileron butt lines.
- **The non-wing drag's waterline is assumed** at the wing reference plane unless
  `body_drag_waterline_z` is entered, because the suite has no body-centreline datum; outside the
  polar's trusted `α` window a forward value is not applied.
- **Thrust is axial and user-entered.** No thrust-line incidence or toe, no propeller normal
  force, no slipstream; ground cases state the thrust and do not apply it. An asymmetric
  installation is emitted unhanded; its mirror is a project the user enters.
- **The wing-body sideslip term is off by default**, so `n_y` is under-stated and `ψ̈`
  over-stated on the lateral cases unless it is enabled; every case states which.
- **The horizontal tail's spanwise shape** for the trim tail load is proportional to strip area,
  a stated assumption: the trim supplies no spanwise distribution.
- **Ground cases:** unsprung-mass impact amplification is **not** modelled and says so wherever
  it renders; the section `Cm` and induced drag of the landing lift are not carried; the 23.499
  supplementary nose-wheel cases are in the gear report, not the deck.
- **The one-engine-out case is quasi-static** at the march's peak instant, on a 1 g parent.
- **The force residual floor is a lift-model difference** between the strip distribution and the
  trim's closed form, accepted at `FORCE_RESIDUAL_ACCEPTANCE`, not driven to zero.

## Worked example

The worked examples below are on the shipped airplanes; every number quoted is the code's,
checked by the block beside it. `ga6_normal` is Appendix A's six-place single.

### Symmetric wing case (ga6_normal, PHAA)

Condition **PHAA** at V-n point 22 (STALL +N), CG2 (x 77.49, z 93.0), `n_z` = 3.8016,
W = 3,400 lb. Target `n·W` = 12,925.4 lb.

**The vertical ledger** (both wings assembled, LIMIT):

| source | ΣFz (lb) |
|---|---|
| `wing-air` (both sides) | +12,930.5 |
| `tail-air` (`LT`) | −42.2 |
| `wing-inertia` | −1,254.5 |
| `htail-inertia` | −159.7 |
| `vtail-inertia` | −87.4 |
| `body-inertia` | −11,423.8 |
| **residual `ΣFz`** | **−37.1** |

The invariant first (rule 7): the inertia rows sum to `−n·W` exactly, because the mass model
weighs the case. The air rows fall 37.1 lb short of it, **0.287 % of n·W**: the strip-lift floor
of the force residual. The lumped `fuselage-cm` moment for this case is +44,306 lb-in; the
`body-axial` load carries 175.1 lb of non-wing drag, a `ΔC_D` of −0.0208.

**The residual, about CG2:**

| DOF | residual | fraction | closed by |
|---|---|---|---|
| `Fz` | −37.1 lb | 0.287 % of n·W | `Δn_z` = −0.0109 g |
| `Fx` | −2,073.1 lb | (axial; nothing reacts it) | `n_x` = −0.6097 g |
| `My` | +128.0 lb-in | 0.0143 % of n·W·MAC | `q̈` = +0.312 deg/s² |
| `Fy`, `Mx`, `Mz` | 0 | — | lateral DOF solve to 0 (mirror symmetry) |

`n_x` is negative in the +aft frame: the net applied axial force on this case points forward.
Its magnitude is close to the 0.6065 the manual's user typed for this condition (Appendix A
p222). The pitch relief solves on the **real** `Iyy` of the assembled set, 1,959.7 slug-ft²
including `Σw·dz²` and the self-inertia, not on `Σw·dx²`; `Ixz` is 4.7 % of it. After relief, all
six resultants are zero to machine precision, in memory and re-derived from the deck's cards.

```check
from sloads.modules.balance.air import build_balanced_cases
from sloads.rigid_body import G_IN_S2
deg = lambda a: math.degrees(a * G_IN_S2)
slugft2 = lambda i: i / (G_IN_S2 * 12)
cases = build_balanced_cases(example("ga6_normal"))
phaa = next(c for c in cases if c.label == "PHAA")
fz = lambda src: sum(l.fz for l in phaa.loads if l.source == src)
nW = phaa.nz * phaa.weight_lb
phaa.vn_case  ->  22
phaa.cg_x  ->  77.49
phaa.nz  ->  3.8016
phaa.weight_lb  ->  3400
nW  ->  12925.4
fz("wing-air")  ->  12930.5
fz("tail-air")  ->  -42.2
fz("wing-inertia")  ->  -1254.5
fz("htail-inertia")  ->  -159.7
fz("vtail-inertia")  ->  -87.4
fz("body-inertia")  ->  -11423.8
# the invariant: the inertia rows weigh the case
fz("wing-inertia") + fz("htail-inertia") + fz("vtail-inertia") + fz("body-inertia") + nW  ->  0.000
phaa.residual_fz  ->  -37.1
100 * phaa.residual_fz / nW  ->  -0.287
phaa.delta_n  ->  -0.0109
phaa.residual_fx  ->  -2073.1
phaa.delta_nx  ->  -0.6097
phaa.residual_my  ->  128.0
100 * phaa.residual_my / (nW * phaa.mac)  ->  0.0143
deg(phaa.q_dot)  ->  0.312
phaa.residual_fy  ->  0
phaa.residual_mx  ->  0
phaa.fuselage_cm  ->  44306
phaa.body_axial  ->  175.1
phaa.delta_cd  ->  -0.0208
slugft2(phaa.closure_inertia.iyy)  ->  1959.7
phaa.closure_inertia.ixz / phaa.closure_inertia.iyy  ->  0.047
```

### Antisymmetric wing case (ga6_normal, ACRL)

Condition **ACRL** (FAR 23.349 accelerated roll) at V-n point 40, CG2, `n_z` = 3.3250. The
symmetric half is the PHAA case over again (residuals `Fz` −0.261 %, `My` 0.0130 %). What is new is
the hand.

**The applied couple is lumped; the reaction is distributed.** The unbalanced rolling moment is
derived, `UNB` = −(1 − 0.75) × condition A's root bending = −129,141.6 lb-in on the shipped ga6,
applied as `mx = −UNB` at the wing AC. The invariant: the pre-closure `Mx` residual is **exactly**
the applied couple. The airplane is *meant* not to balance it. It rolls.

**The coupled rotational solve** on the assembled tensor (`Ixx` 1,182.0, `Izz` 2,931.5, `Ixz`
91.3 slug-ft²; `Ixy` = `Iyz` = 0 by mirror symmetry):

| quantity | ga6 ACRL | RJ ACRL |
|---|---|---|
| applied couple `−UNB` | +129,141.6 lb-in | +600,000 lb-in (entered) |
| roll acceleration `ṗ` | 522.9 deg/s² | 76.0 deg/s² |
| **induced yaw `ṙ` (via `Ixz`)** | **+16.29 deg/s²** | **+4.021 deg/s²** |
| companion `fy` at the peak node | 58.0 lb | 311.1 lb |
| roll field's own `fz` at the peak node | 30.3 lb | 245.2 lb |
| wing-span share of the roll moment | 0.7849 | pinned in `tests/test_balance.py` |

Three physical facts in that table:

1. **A rolling airplane with non-zero `Ixz` yaws.** The induced yaw vanishes when `Ixz` is zeroed
   (asserted in the test): it is the coupling, not an artifact.
2. **The companion `fy = +w·ṗ·dz` is larger than the roll term already in the deck**, because
   `fz = −w·ṗ·dy` reaches only what is off the centreline (the wing and horizontal tail strips)
   while the companion throws every mass off the roll axis sideways. It nets no side force.
3. **The two-producer check.** The closure's roll strips reproduce WINGINER's oracle-locked
   unit-roll distribution `ur·fz_r` **strip for strip in shape** (same ratio on every strip, to
   1e-9), and the ratio, the wing span's share of the roll moment, equals `ṗ / (Mx / Σw·y²)`. The
   share is below 1.0 because the assembled airplane reacts about a fifth of the aileron moment on
   mass off the roll axis (`Σw·dz²` + self-`Ixx`), which a wing-only model has no term for.

The case is emitted as a **handed pair**: `ACRL·R` computed, `ACRL·L` = `handed_twin(R)` by
reflection. The twin's `Fz`/`Fx`/`My`/`Δn`/`q̈` are bit-identical; its `ṗ`, `ṙ`, `Δn_y` and couple
negate; the pairwise load-by-load mirror is asserted, not just the totals.

```check
from sloads.modules.balance.air import build_balanced_cases
from sloads.rigid_body import G_IN_S2
deg = lambda a: math.degrees(a * G_IN_S2)
slugft2 = lambda i: i / (G_IN_S2 * 12)
cases = build_balanced_cases(example("ga6_normal"))
acrl = next(c for c in cases if c.label == "ACRL" and c.hand == "R")
twin = next(c for c in cases if c.label == "ACRL" and c.hand == "L")
roll = [l for l in acrl.loads if l.source == "closure-roll"]
nW = acrl.nz * acrl.weight_lb
acrl.vn_case  ->  40
acrl.nz  ->  3.3250
100 * acrl.residual_fz / nW  ->  -0.261
100 * acrl.residual_my / (nW * acrl.mac)  ->  0.0130
acrl.unbal_moment  ->  -129141.6
# the invariant: the Mx residual is the applied couple
acrl.residual_mx + acrl.unbal_moment  ->  0.0
slugft2(acrl.closure_inertia.ixx)  ->  1182.0
slugft2(acrl.closure_inertia.izz)  ->  2931.5
slugft2(acrl.closure_inertia.ixz)  ->  91.3
acrl.closure_inertia.ixy  ->  0.0
deg(acrl.p_dot)  ->  522.9
deg(acrl.r_dot)  ->  16.29
max(abs(l.fy) for l in roll)  ->  58.0
max(abs(l.fz) for l in roll)  ->  30.3
sum(l.fy for l in roll)  ->  0.0
# the wing span's share: the wing strips lie forward of x = 200 in on this airplane
sum(-l.fz * l.y for l in roll if l.x < 200) / acrl.residual_mx  ->  0.7849
twin.residual_fz - acrl.residual_fz  ->  0.0
deg(twin.p_dot + acrl.p_dot)  ->  0.0
deg(twin.r_dot + acrl.r_dot)  ->  0.0
rj = next(c for c in build_balanced_cases(example("concept_regional_jet")) if c.label == "ACRL" and c.hand == "R")
rjroll = [l for l in rj.loads if l.source == "closure-roll"]
-rj.unbal_moment  ->  600000
deg(rj.p_dot)  ->  76.0
deg(rj.r_dot)  ->  4.021
max(abs(l.fy) for l in rjroll)  ->  311.1
max(abs(l.fz) for l in rjroll)  ->  245.2
```

### Lateral cases: a conventional tail and a T-tail (SUDDEN RUDDER)

`SUDDEN RUDDER` on `ga6_normal` (conventional tail, fin from its entered polyline) and on
`concept_regional_jet` (T-tail), starboard case, wing-body term off:

| quantity | ga6_normal | concept_regional_jet |
|---|---|---|
| fin side load `L_v` (SELECT's, read not recomputed) | +585.6 lb | +6,907.6 lb |
| lateral load factor `n_y = L_v / W` | +0.1722 g | +0.2093 g |
| fin load arm behind the CG, `x_v − x_cg` | 187.1 in | 433.6 in |
| fin load centroid above the CG, `z_v − z_cg` | 44.9 in | 90.3 in |
| yaw moment about the CG (pre-closure `Mz`) | +112,034 lb-in | +3,075,429 lb-in |
| yaw acceleration `ψ̈` | +174.9 deg/s² | +40.5 deg/s² |
| pre-closure roll moment `Mx` | −26,290 lb-in | −890,429 lb-in |
| of which the fin's own `−L_v·(z_v − z_cg)` | −26,290 lb-in | −623,701 lb-in |
| of which the T-tail's induced roll | — | −266,728 lb-in |
| roll acceleration `ṗ` | −84.8 deg/s² | −96.4 deg/s² |
| roll moment against the `ACRL` couple | 0.20 | 1.48 |

The invariant first: `n_y·W` is the fin load exactly, the structural statement `n_y = L_v/W`. On
the ga6 the fin's roll moment is its side load times its height above the CG, and its roll
moment is about a quarter of its yaw moment and a fifth of the airplane's design aileron couple.
On the T-tail the roll input is larger than the airplane's design aileron couple, and a third of
it is the horizontal tail's induced rolling moment: a T-tail's `SUDDEN RUDDER` is a rolling case
as much as a yawing one, and the coupled `[Ixx, Ixz; Ixz, Izz]` solve is mandatory, not a
refinement. Solving roll and yaw as independent ratios would mis-assign load between the two
largest lateral inertia sweeps in the model. The case's structural content is the yaw inertia
sweep (`fx = +w·ṙ·dy` fore-and-aft loads at the wing tips, `fy = −w·ṙ·dx` side loads along the
fuselage) and the roll sweep reacting the fin load.

```check
from sloads.modules.balance.air import build_balanced_cases
from sloads.rigid_body import G_IN_S2
deg = lambda a: math.degrees(a * G_IN_S2)
kick = lambda name: next(c for c in build_balanced_cases(example(name)) if c.label == "SUDDEN RUDDER" and c.hand == "R")
roll_of = lambda name: next(c for c in build_balanced_cases(example(name)) if c.label == "ACRL" and c.hand == "R")
fin = lambda c: [l for l in c.loads if l.source == "vtail-air"]
lv = lambda c: sum(l.fy for l in fin(c))
ga = kick("ga6_normal")
rj = kick("concept_regional_jet")
lv(ga)  ->  585.6
ga.delta_ny  ->  0.1722
ga.delta_ny * ga.weight_lb - lv(ga)  ->  0.00
sum(l.fy * l.x for l in fin(ga)) / lv(ga) - ga.cg_x  ->  187.1
sum(l.fy * l.z for l in fin(ga)) / lv(ga) - ga.cg_z  ->  44.9
ga.residual_mz  ->  112034
deg(ga.r_dot)  ->  174.9
ga.residual_mx  ->  -26290
deg(ga.p_dot)  ->  -84.8
ga.residual_mx / ga.residual_mz  ->  -0.23
ga.residual_mx / roll_of("ga6_normal").unbal_moment  ->  0.20
lv(rj)  ->  6907.6
rj.delta_ny  ->  0.2093
rj.delta_ny * rj.weight_lb - lv(rj)  ->  0.00
sum(l.fy * l.x for l in fin(rj)) / lv(rj) - rj.cg_x  ->  433.6
sum(l.fy * l.z for l in fin(rj)) / lv(rj) - rj.cg_z  ->  90.3
rj.residual_mz  ->  3075429
deg(rj.r_dot)  ->  40.5
rj.residual_mx  ->  -890429
-lv(rj) * (sum(l.fy * l.z for l in fin(rj)) / lv(rj) - rj.cg_z)  ->  -623701
sum(l.mx + (l.y * l.fz - (l.z - rj.cg_z) * l.fy) for l in rj.loads if l.source == "htail-induced-roll")  ->  -266728
deg(rj.p_dot)  ->  -96.4
rj.residual_mx / roll_of("concept_regional_jet").unbal_moment  ->  1.48
```

### Three ground cases (ga6_normal)

`LG-04` (2-wheel level landing, nose clear; 23.479, lift), `LG-13` (braked roll nose-down; 23.493,
no lift) and `LG-19` (side load; 23.485, handed by the manual). The main-wheel contact patch sits
41.4 in below the CG waterline and 57.25 in off the centreline.

| | LG-04 | LG-13 | LG-19 |
|---|---|---|---|
| design weight / CG case | 3,230 lb, `aft max landing` | 3,400 lb, `aft max landing at 3,400 lb` | 3,400 lb, same |
| `ρ` | −4.057° | −4.724° | −4.724° |
| applied gear (`ΣFx`, `ΣFz`) | +2,042.3, +8,240.1 lb (2 wheels) | +2,161.9, +3,213.0 main; −123.4, +1,492.9 nose | −372.4, +4,506.6 lb, `ΣFy` −2,822.0 |
| applied lift | 2,154.4 lb (`0.667 × W`), −152.4 lb along `x` | none | none |
| pre-closure `Fx`/`Fz` | +1,889.9 / +10,389.1 lb | +2,038.5 / +4,705.9 lb | −372.4 / +4,506.6 lb |
| pre-closure `My` | −158,271 lb-in | −0.7 lb-in | −39,838 lb-in |
| solved `n_z` / `n_x` / `n_y` | 3.2165 / 0.5851 / 0 | 1.3841 / 0.5996 / 0 | 1.3255 / −0.1095 / −0.8300 |
| rotated to the ground line | `NVP` 3.1670, `NDP` 0.8112 | `NVP` 1.3300, `NDP` 0.7115 | `NVP` 1.3300, `NS` −0.8300 |
| LANDLOAD prints (corrected) | 3.1670 / 0.8112 | 1.3300 / 0.7115 | 1.3300 / −0.8300 |
| `q̈` (1/in) | −0.017133 | −7.5e-8 | −0.0042492 |

On the braked roll each main wheel carries 1,512.0 lb vertical against 1,209.6 lb of drag on the
ground line; in the side load the main wheel LANDLOAD prints carries 2,261 lb vertical and
−1,700 lb of side load ([chapter 8](ch08_ground_loads.md)), and the two wheels together −2,822.0 lb.

> **Reading the table.** Two conventions set it. `LG-13` and `LG-19` resolve at `ρ = −GRA(2)` under
> the `BETA(2)` correction, which the level attitude is not subject to; `LG-04` is applied at the
> **axle** and not at the tyre, which is where the landing families act. Only `My` and `q̈` are
> sensitive to either: the forces are LANDLOAD's own and neither convention touches them, which is
> why `n_z`, `n_x` and the rotated `NVP`/`NDP` agree with the printed row throughout.

The invariant first: at `n_z = 0` the pre-closure force *is* the gear plus the lift, and the
solved field rotated to the ground line is LANDLOAD's own `NVP`/`NDP`/`NS`. `n_z` is an **output**:
3.2165 in body axes, LANDLOAD's 3.1670 once rotated. The braked roll's pre-closure `My` is
**−0.7 lb-in** against the landing case's −158,271: a ground-handling case carries no lift, so
nothing pitches it but the drag arm, and with the corrected lever arms that arm closes to
essentially nothing. The landing case's residual is **not** slack: it is LANDLOAD's own `PITCHP`
(−168,056.9) plus the lift moment the manual nets at the CG and this suite distributes on the wing
(+9,787 lb-in, 1.360 % of `n·W·MAC`, computed in `tests/test_gear_report.py`), and the two agree to
about 1 lb-in. The residual is measured against LANDLOAD's own unbalanced moments, which the
`BETA(2)` correction does not touch, so this figure is the correction's independent witness.
`LG-19`'s `n_y` is LANDLOAD's `NS` to the last digit, and its twin `LG-20`, the reflection, carries
+0.8300 and the mirrored `ṗ`/`ṙ`: the manual's own second drift direction is the check on the
reflection operator.

```check
from sloads.modules.balance.air import build_balanced_cases
from sloads.modules.landing import build_landing
from sloads.gear_loads import gear_case_loads, ground_rotation_deg
from sloads.frames import to_ground_line
ga6 = example("ga6_normal")
lg = {c.case_ref.case_id: c for c in build_balanced_cases(ga6) if c.case_ref and c.case_ref.case_id.startswith("LG-")}
gear = {c.case: c for c in build_landing(ga6)[1]}
applied = lambda c, src, f: sum(getattr(l, f) for l in c.loads if l.source.startswith(src))
patch = gear_case_loads(ga6)[18].legs[0].patch
lg["LG-19"].cg_z - patch[2]  ->  41.4
patch[1]  ->  57.25
a, b, s = lg["LG-04"], lg["LG-13"], lg["LG-19"]
a.weight_lb  ->  3230
ground_rotation_deg(gear[4])  ->  -4.057
applied(a, "gear-", "fx")  ->  2042.3
applied(a, "gear-", "fz")  ->  8240.1
math.hypot(applied(a, "ground-lift", "fx"), applied(a, "ground-lift", "fz"))  ->  2154.4
applied(a, "ground-lift", "fx")  ->  -152.4
a.residual_fx  ->  1889.9
a.residual_fz  ->  10389.1
a.residual_my  ->  -158271
a.delta_n  ->  3.2165
a.delta_nx  ->  0.5851
a.q_dot  ->  -0.017133
to_ground_line(a.delta_n, a.delta_nx, ground_rotation_deg(gear[4]))[0]  ->  3.1670
to_ground_line(a.delta_n, a.delta_nx, ground_rotation_deg(gear[4]))[1]  ->  0.8112
gear[4].nvp  ->  3.1670
gear[4].ndp  ->  0.8112
gear[4].pitchp  ->  -168056.9
b.weight_lb  ->  3400
ground_rotation_deg(gear[13])  ->  -4.724
applied(b, "gear-main", "fx")  ->  2161.9
applied(b, "gear-main", "fz")  ->  3213.0
applied(b, "gear-nose", "fx")  ->  -123.4
applied(b, "gear-nose", "fz")  ->  1492.9
b.residual_fx  ->  2038.5
b.residual_fz  ->  4705.9
b.residual_my  ->  -0.7
b.delta_n  ->  1.3841
b.delta_nx  ->  0.5996
b.q_dot * 1e8  ->  -7.5
to_ground_line(b.delta_n, b.delta_nx, ground_rotation_deg(gear[13]))[0]  ->  1.3300
to_ground_line(b.delta_n, b.delta_nx, ground_rotation_deg(gear[13]))[1]  ->  0.7115
gear[13].vmp  ->  1512.0
gear[13].dmp  ->  1209.6
ground_rotation_deg(gear[19])  ->  -4.724
s.residual_fx  ->  -372.4
s.residual_fz  ->  4506.6
s.residual_fy  ->  -2822.0
s.residual_my  ->  -39838
s.delta_n  ->  1.3255
s.delta_nx  ->  -0.1095
s.delta_ny  ->  -0.8300
gear[19].ns  ->  -0.8300
s.q_dot  ->  -0.0042492
lg["LG-20"].delta_ny  ->  0.8300
```

## Validation

The FAR 23 core is validated against Appendix A. The *assembled airplane* has no printed oracle
at all, so its validation is equilibrium itself, closed forms, and independent producers of the
same quantity (P1 rule 2: oracle where one exists, closure and independent producers where it
does not). The per-example status is [`SCORECARD.md`](../60_guide/SCORECARD.md), and the full
generated record is [`VALIDATION.md`](VALIDATION.md).

**Equilibrium.** The pre-closure force and pitch residuals are judged against
`FORCE_RESIDUAL_ACCEPTANCE` and `RESIDUAL_GATE`, per example and per family, on the cases
`residual_gate_applies` selects; after closure all six resultants are zero to machine precision;
the same closure is re-derived from the deck's own card text and by **sbeam** from the deck's own
`GRID` cards, in both unit systems. The symmetric half of a lateral case, with the fin load
removed, still closes; the trim half of a horizontal-tail case, with the trim tail load restored,
closes inside the gate. A powered case's residual is the entered thrust and its arm in closed
form, asserted as an identity (`tests/test_hub_thrust.py`).

**Independent producers of the relief field**, one per rotational degree of freedom, which is what
makes this a substitute for an oracle rather than a self-check:

| DOF | Independent producer | Gate |
|---|---|---|
| **yaw** | `ONENGOUT.BAS` 282-286, `THETA2DOT = MOM/12/IZZ·57.3`, Reference 1 Ch 11 p87-88 (FAR 23.367): oracle-locked FAR 23 code, checked step by step against its own time history | exact |
| **roll** | WINGINER's `fz_r`/`iwxx` unit-roll recurrence (Appendix A-locked): the **shape** strip for strip; the **magnitude** ratio is the wing span's share of the roll moment | shape exact; ratio pinned per example |
| **pitch** | none: `Iyy` has no second producer in the suite. Carried by the closure identity `Σ r × f = −[I]{ω̇}` and by the six-degree-of-freedom closure itself | identity only |
| **the tensor** | WTONECG (Appendix A p137 oracle), via `Izz(closure) = Izz(WTONECG) − wing self-Izz + Σw·y²(WINGINER spread)` | reconciled per example |

The two producers meet in one case: the one-engine-out family's closure yaw reproduces the march's
`ψ̈` after the `Izz` ratio, within the band of `tests/test_engine_out_cases.py`
(`test_the_closure_yaw_is_onengouts`); the difference is the CG arm and the coupled tensor's `Ixz`,
which a single-degree-of-freedom march does not have.

**The horizontal-tail and lateral cases.** The 23.427(a) case's applied halves equal SELECT's own
RH/LH and its roll equals `(RH − LH)·ȳ`, both exact. The lateral cases' `n_y`, `ψ̈` and `ṗ` are
pinned in both directions, with `n_y` also asserted structurally as `L_v/W`; their fin loads are
SELECT's, which reconcile with Appendix A's printed vertical-tail totals (the `select` row of
[`00_theory_sources.md`](00_theory_sources.md)), since the balance consumes SELECT and never
recomputes it.

**The ground cases.** The solved field reproduces LANDLOAD's `NVP`/`NDP`/`NS` at `rel_tol 1e-9` on
every case; its rotational half reproduces LANDLOAD's unbalanced moments after the named frame
moves; the reflected 23.485 twin reproduces LANDLOAD's own opposite drift; the reaction sbeam
recovers at each gear `GID` is the gear report's own reference-point reaction, in both unit
systems, which stops the "reactions ≈ 0" leg passing vacuously (a transfer that dropped its lever
arm *consistently* would still sum to zero at the support). Two negative controls: dropping the
offset couple, and computing a level landing at the **static** contact patch, the second asserted
on the *moment*, because moving the patch does not change the vertical force factor.

**BALLOADS** is held to Reference 1 Ch 9's case-202 hand calculation of the up balancing load,
flaps retracted (`tests/test_balloads.py`, on the Appendix A tail inputs), and its split must equal
SELECT's exactly, since it reuses SELECT's routine.

**Where each statement is asserted:**

| Statement | Test |
|---|---|
| which conditions assemble, and handedness | `test_which_conditions_assemble_is_pinned` |
| pre-closure residuals inside the gates (per example, per family) | `test_the_pre_closure_residual_is_within_the_gate` |
| Σ modelled mass = case weight | `test_the_inertia_set_weighs_the_case` |
| seam rule (no cut reaction applied) | `test_no_free_body_cut_reaction_is_applied` |
| six-DOF closure to machine precision | `test_the_case_closes_in_all_six_dof` |
| deck re-balances from its own card text; every load its own node | `test_the_deck_balances_from_its_own_cards`, `test_every_load_has_its_own_node` |
| `Mx` residual = the applied couple, exactly | `test_the_roll_moment_is_the_applied_couple` |
| WINGINER shape + pinned span share | `test_roll_closure_reproduces_winginer` |
| companion `fy` and induced yaw, pinned | `test_acrl_gained_the_companion_field_and_an_induced_yaw` |
| closure `Izz` pinned + WTONECG reconciliation identity | `test_the_closure_izz_is_pinned_and_reconciles` |
| yaw DOF ≡ ONENGOUT's `ψ̈ = M/Izz`, step by step | `test_the_yaw_dof_reproduces_onengout` |
| symmetric reduction (`n_y` = 0, `q̈ = My/Iyy`) | `test_a_symmetric_case_reduces_to_three_dof` |
| twins are load-by-load mirror images; reflection is an involution | `test_the_handed_twins_are_mirror_images`, `test_the_reflection_operator_is_an_involution` |
| the lateral `n_y`/`ψ̈`/`ṗ` | `test_the_lateral_cases_are_pinned` |
| the 23.427(a) RH/LH split = SELECT's, and the twins swap it | `test_the_unsymmetrical_case_carries_selects_own_split` |
| the 23.427(a) roll closed form `(RH − LH)·ȳ` | `test_the_unsymmetrical_roll_is_the_closed_form` |
| the 23.427(a) trim half closes inside 1 % | `test_the_trim_half_of_an_unsymmetrical_case_still_closes` |
| the relief field referred to the mass centroid | `test_the_closure_is_solved_at_the_mass_centroid` |
| which ground cases assemble, and which are recorded instead | `test_which_ground_cases_assemble_is_pinned`, `test_every_condition_is_either_assembled_or_recorded` |
| the ground `NVP`/`NDP`/`NS` identity (`rel_tol 1e-9`, every case) | `test_the_ground_closure_reproduces_landload` |
| the ground rotational half + the two departures' negative control | `test_the_ground_closure_reproduces_landloads_unbalanced_moments`, `test_the_rotational_gates_two_departures_are_not_no_ops` |
| the ground worked example, figure for figure | `test_the_ground_worked_example_is_pinned` |
| patch→node transfer preserving the resultant, and the control that drops the couple | `test_the_transfer_to_the_reference_point_preserves_the_resultant`, `test_dropping_the_offset_couple_breaks_the_transfer` |
| the static-patch negative control on the moment | `test_the_static_contact_patch_breaks_the_level_landing_gate` |
| six-DOF ground closure; the deck applying the report's own reaction | `test_the_ground_case_closes_in_all_six_dof`, `test_the_deck_applies_the_reports_reference_point_reaction` |
| the reflected 23.485 twin reproducing LANDLOAD's own opposite drift | `test_the_reflected_side_case_reproduces_landloads_own_twin` |
| `ρ` measured from the two resolutions; `ρ = −GRA` in every attitude | `test_the_two_frames_round_trip_through_the_rotation`, `test_rho_is_minus_the_ground_angle_in_every_attitude` |
| hub thrust: the residual is the thrust in closed form; thrust equal to drag closes at `n_x = 0` | `tests/test_hub_thrust.py` |
| engine-mount cases: scaled parent plus increment, torque trimmed in roll, ruled set | `tests/test_engine_mount_cases.py` |
| one-engine-out cases: closure yaw is ONENGOUT's, twins, 1 g half closes | `tests/test_engine_out_cases.py` |
| wing-body sideslip term and its static-stability gate | `tests/test_l7_lateral_balance.py`, `tests/test_lateral_body_aero.py` |
| BALLOADS case-202 hand calculation | `tests/test_balloads.py` |

The test files are `tests/test_balance.py`, `tests/test_rigid_body.py` and
`tests/test_gear_report.py` unless named above. The gate record that stood in the theory hub, with
its achieved values and dated measurements, is in the
[record](../90_record/68_ch09_balanced_airplane_record.md).

## Sources

- Reference 1 ([MCMASTER-1996]) Ch 8 and 9 (the balancing tail load; p74, the 50 % chord arm),
  Ch 11 p87-88 (ONENGOUT), Ch 20 (LANDLOAD); Appendix A p137 (WTONECG), p222 (`n_x`), p237 (the
  checked-manoeuvre split); Appendix C p436 (`LT50UNBALH7CASE`), p440-441 (SELECT.BAS 6030-6180,
  the 23.427(a) split), p497 (BALLOADS.BAS); `ONENGOUT.BAS` 282-286; `SELECT.BAS` subroutine 8300
  (the fin load).
- 14 CFR 23.303, 23.349, 23.361, 23.363, 23.367, 23.371(b), 23.421, 23.423(b), 23.425,
  23.427(a) and (c), 23.441(a)(1)–(a)(3), 23.443(c), 23.471, 23.473(a), 23.479, 23.481, 23.483,
  23.485, 23.493, 23.499; 14 CFR 25.361(a)(3), 25.371.
- AC 23-9 ¶5a and ¶5d (the T-tail induced rolling moment); DATCOM 5.2.1.1 and 5.2.3.1 (the
  wing-body sideslip derivatives), via [`00_theory_sources.md`](00_theory_sources.md).
- [`02_approved_corrections.md`](02_approved_corrections.md): the LANDLOAD `BETA` sign (design
  note 38 GF-1/GF-2′); the 23.427(a) split's M1-4 deviation.
- Plans and design notes, with the decisions each rule above comes from:
  [11](../25_notes/11_balanced_airframe_cases_plan.md) (B-1 to B-8: the assembly, the mass single
  source B-2, the closure B-3, handedness B-6/B-7; the seam rule §4; the acceptance §6; the
  strip-lift floor R3);
  [13](../25_notes/18_b8a_lateral_closure_plan.md) (L-1 to L-8: the fin waterline L-1, the
  rigid-body field L-2, self-inertia L-3, the lateral gates L-5, handedness L-6, the wing-body term
  L-7, steps B8a-1 to B8a-3);
  [18](../25_notes/23_step10_ground_cases_plan.md) (G-1 to G-13: the ground families; lift along
  the ground line G-7/G-7a; reflection of the 23.485 pairs G-8; the record G-3; separate governing
  families G-9);
  decision D-R8 in [`03_resolved_decisions.md`](../25_notes/03_resolved_decisions.md) (the
  23.427(a) family, review finding F-R5; the residual exemption owner closes CR-C-2);
  [19](../25_notes/33_l7_lateral_body_aero_note.md) (the wing-body term, rev. 3; §4 and §6;
  L-7.16 the case statement; G3 the static-stability gate);
  [20](../25_notes/24_body_drag_carrier_note.md) (the body-drag carrier, §8.1, D-4 the clamp);
  [21](../25_notes/21_power_effects_wing_note.md) (power effects, P-6 and P-9; the entered hub
  thrust, #10, gates G-1 to G-11 of `tests/test_hub_thrust.py`);
  [38](../25_notes/42_ground_frame_note.md) (the ground frame, GF-1/GF-2′);
  [39](../25_notes/43_application_point_note.md) (the application point AP-1, #139);
  [51](../25_notes/51_ttail_asymmetric_transfer_note.md) (the T-tail method, D-51.3a, D-51.4b);
  [52](../25_notes/52_wing_roll_cases_note.md) (the derived `ACRL` couple, #306);
  [66](../25_notes/66_engine_and_oei_deck_cases_note.md) (the engine-mount and one-engine-out
  families, D-66.1 to D-66.16, Q1, #285, #286, #319, #334);
  [86](../25_notes/86_distributed_mass_model_note.md) (the tail mass spread and strip
  self-inertia, D-86.8, #485);
  [88](../25_notes/88_tail_and_fuselage_deck_cases_note.md) (the symmetric tail and fuselage
  conditions and substitutes, D-88.4, D-88.5, D-88.8, G-88.2);
  [89](../25_notes/89_flaps_down_airplane_cases_note.md) (the flaps-down conditions, D-89.7,
  D-89.8).
- The fuselage Munk moment's distribution is backlog item M4-19; the h-tail riding at the fin tip
  is plan 09 decision T-7/T-8; the residual exemption's owner closes review finding CR-C-2; the
  skipped-condition record is review finding F-C7.

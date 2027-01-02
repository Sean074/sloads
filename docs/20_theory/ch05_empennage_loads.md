# Chapter 5 — Empennage Loads: Horizontal Tail, Vertical Tail, and One Engine Out

## Scope

The empennage's design conditions and their distributed loads: horizontal-tail balancing
(14 CFR 23.421), manoeuvring (23.423), gust (23.425) and unsymmetrical (23.427) conditions;
vertical-tail manoeuvring (23.441), gust (23.443), the T-tail interaction (23.427(c) and
23.445) and the one-engine-out yaw transient (23.367). The programs are SELECT's tail
searches (Reference 1 Ch 9), TAILDIST (Ch 10) and ONENGOUT (Ch 11); the spanwise
distribution (`tail_span`), the discrete control-surface path with its hinge moment, and
the T-tail transfer have no `.BAS` of their own. The aileron, flap and tab loads are
[chapter 11](ch11_control_surfaces.md); the lateral balanced-airplane cases built on these
fin loads are [chapter 9](ch09_balanced_airplane.md).

### Cases analyzed: two pipelines, no SELECT pruning

Unlike the wing ([chapter 4](ch04_wing_loads.md)), the empennage's cases never pass through
a critical-condition prune. Two pipelines feed it.

**Envelope-derived balancing loads.** For every balanced V-n point
([chapter 3](ch03_airspeeds_envelope.md)) there is a balancing horizontal-tail load. SELECT
resolves each into the angle-of-attack load at 25 % tail MAC and the camber (elevator) load
at 50 %, and selects the largest up and largest down balancing load, flaps retracted and,
where the flapped envelope exists, flaps extended (23.421). These cases trace to the
envelope inventory.

**Regulation-prescribed discrete conditions**, evaluated at the chapter-3 design speeds but
not selected from the matrix:

| Surface | Condition | FAR basis |
|---|---|---|
| H-tail | unchecked / checked pitch manoeuvres | 23.423 |
| H-tail | vertical gust at VC/VD (flaps retracted), at VF (flaps extended) | 23.425(a)(1), (a)(2) |
| H-tail | unsymmetrical distribution (100 % / (100 − 10(n − 1)) % sides, at most 80 %, of the largest symmetric case) | 23.427(a) |
| V-tail | sudden full rudder at VA | 23.441(a)(1) |
| V-tail | yaw to 19.5° sideslip, rudder held | 23.441(a)(2) |
| V-tail | 15° yaw, rudder neutral | 23.441(a)(3) |
| V-tail | lateral gust at VC | 23.443(c) |
| V-tail | **one engine out**: the yaw transient after an engine failure | 23.367 |
| T-tail | horizontal-tail loads carried by the fin: the symmetric transfer, the 23.427(a) case and the induced rolling moment | 23.427(c); AC 23-9 |

**The down-select is deferred, not absent.** All conditions run, and criticality is
decided by the **two-sided spanwise envelope** (maximum *and* minimum per station, both
edges; chapter 2 §2.3). SELECT prunes the wing *before* analysis; the empennage envelopes
*after*. Both chapters state the contrast, because losing it is how a governing down-load
case disappears.

### One engine out: three ways unlike the rest of the chapter

1. **It is the suite's only time-marching simulation.** ONENGOUT integrates the
   post-failure yaw transient (the thrust and windmill-drag asymmetry, the pilot's full
   rudder at the peak yaw rate but not before 2 s (23.367(b)), the recovery) step by step,
   and reports the maximum vertical-tail load. Every other fin case is static.
2. **One of its cases is already ultimate.** 23.367(a)(2)'s compressor-disconnection or
   blade-loss loads are prescribed ultimate (`ULT SF=1.0`, apply nothing further), one of
   the two condition families in the project that carry the `-ULT` marker (chapter 2 §2.7).
3. **It has no printed oracle.** The manual's one-engine-out example is Appendix B (the
   10-place twin), absent from the available copy of Reference 1, so the module is held at
   the sub-formula level to `ONENGOUT.BAS` (Validation).

It shares the fin aerodynamic terms (lift-curve slope, rudder effectiveness, the
large-deflection factor) with the static rudder cases through one owner, which is why it is
in this chapter; the engine-mount chapter ([chapter 7](ch07_engine_loads.md)) only
cross-references it.

## Method

Code: `modules.tail_span.run`, `modules.taildist.run`, `modules.one_engine_out.run`

The data flow is one way. SELECT's tail searches produce each critical condition's two
loads, `LT25` at 25 % chord and `LT50` at 50 %, and the aerodynamic state that made them.
TAILDIST spreads each condition's pair chordwise; `tail_span` spreads the same pair
spanwise with the surface's inertia; ONENGOUT adds the 23.367 fin conditions beside
SELECT's. The two distribution views read SELECT's loads and never recompute them, so no
printed total moves between them. All loads are LIMIT; the safety factor is stated per
case and applied nowhere (chapter 2 §2.7).

### The shared aerodynamic terms

Code: `modules._vtail.lift_curve_slope`, `modules._vtail.rudder_effectiveness`, `modules._vtail.large_deflection_factor`

Both tail surfaces use the finite-surface lift-curve slope (Reference 1 Ch 9):

```
a = 2π / (1 + 2/AR)        per radian; AHT on the h-tail's AR, AVT on the fin's
```

A tail surface carries two loads: one from its angle of attack and one from the
deflection of its control. The control's load is the same slope applied to an
*equivalent* angle of attack, the deflection scaled by two factors:

```
L25 = a · α        · q · S         angle-of-attack load, at 25 % chord
L50 = a · τ · EF · δ · q · S       camber (deflection) load, at 50 % chord
```

with `q = ½ρ₀V²` of the equivalent airspeed (the listings' `V²/295`, V in knots, taken
exact by the approved correction for truncated `.BAS` constants) and the slope taken per
degree (`a/57.3`) where the angles are in degrees.

- **`τ = dα/dδ`** is the small-deflection effectiveness: the angle of attack that one
  degree of control is worth. It depends on how much of the surface the control is.
- **`EF(δ, ratio)`** is the large-deflection factor: the fraction of that linear
  effectiveness still delivered at deflection `δ`. It is 1 for small deflections and falls
  as the flow over the deflected control separates.

Both come from the same test data: Dommasch, Sherby & Connolly, *Airplane Aerodynamics*,
§12:3 (pp. 382–386), section lift of an NACA 0009 with a plain, unsealed flap of chord
ratio 0.15 to 0.40. The programs enter the charts with the control-to-surface **area**
ratio in place of the book's chord ratio, which is the same number only for a full-span
control of constant chord fraction.

#### Small deflections: `τ`

The book's fig 12:4 gives the flap effectiveness parameter `dC_L/dδ` against chord ratio;
dividing by the section lift slope `dC_L/dα` gives `τ` (the book's Eq. 12:1). Each surface
gets its `τ` differently:

| Surface | `τ` | Source |
|---|---|---|
| Rudder | `EFFECTV = 0.014844 + 2.7358 r − 4.4679 r² + 3.0306 r³`, `r = S_R/S_V`, the cubic both SELECT.BAS and ONENGOUT.BAS list | `rudder_effectiveness` |
| Elevator | entered (`EFFECT` in the manual, "dependent on `S_e/S_t`") | the h-tail input |

![Small-deflection effectiveness: the EFFECTV cubic against Dommasch fig 12:4](figures/control_effectiveness.svg)

The listings name no source for the cubic. Against fig 12:4 it agrees within 5 % at area
ratios 0.30 to 0.38, and sits above the figure at smaller ratios, by a quarter at 0.15,
which is the larger-load direction. Fig 12:4 is itself the secant slope to 15°, a little
below the initial slope.

#### Large deflections: `EF`

The book's fig 12:3 plots the lift change `ΔC_L` against deflection for the four chord
ratios. The curves are near linear to about 15° and flatten beyond. Dividing a curve by its
own small-deflection slope `k` gives the factor:

```
EF(δ) = ΔC_L(δ) / (k · δ)
```

Subroutine 10000 of the programs is a cubic fit of `EF` in `δ` at each of the four ratios.
Between ratios it interpolates linearly; below 0.15 it interpolates towards `EF = 1` at
ratio 0; above 0.40 it extrapolates on the 0.30–0.40 slope.

**The two listings carry different fits.** The 0.20 and 0.40 curves are the same; the 0.15
and 0.30 curves are not. ONENGOUT.BAS's follow the figure; SELECT.BAS's 0.30 curve sits
about 15 % below it:

![Subroutine 10000's two listings against Dommasch fig 12:3](figures/ef_chart_fits.svg)

`large_deflection_factor` therefore holds both sets and its caller names the surface
(`"elevator"` for SELECT.BAS's curves, `"rudder"` for ONENGOUT.BAS's). The families each
surface actually uses:

![EF against deflection for a family of area ratios, per surface](figures/ef_family.svg)

#### Where each load applies them

| Load | `τ` | `EF` |
|---|---|---|
| SELECT unchecked elevator manoeuvre (23.423) | entered | chart, SELECT.BAS's curves, at the full elevator deflection |
| SELECT sudden rudder and yaw to sideslip (23.441) | `EFFECTV` | **entered**, `rudder_large_deflection_factor`, 1.0 |
| One engine out (23.367) | `EFFECTV` | chart, ONENGOUT.BAS's curves, at the rudder deflection of each time step |

The second row is deliberately linear. SELECT.BAS as listed calls the chart for the rudder
without setting the deflection, and the printed Appendix A fin loads correspond to a factor
of 1.009, no large-deflection reduction. At 1.0 the static fin manoeuvre loads are within
1 % of the page and conservative against the chart, which at 30° and area ratio 0.35
delivers about 0.6 of the linear load:

![Rudder camber load against deflection, linear and with EF](figures/rudder_camber_load.svg)

The digitised figures are one data file, `tests/data/dommasch_fig_12.json`, read by the
closure tests in `tests/test_one_engine_out.py` and by `scripts/render_theory_figures.py`,
which draws the four figures above from the calc package's own chart functions.

### The horizontal-tail conditions

Code: `modules.select.select_htail`

SELECT searches the whole balanced V-n matrix for each h-tail condition (Reference 1 Ch 9;
SELECT.BAS, Appendix C). Every condition states `LT25`, `LT50`, their total and the
aerodynamic state its method used.

#### Balancing (23.421)

At each balanced V-n point (Reference 1 Ch 9 p71):

```
E     = 114.6 · CL / (π · ARW)                      downwash, deg
AT    = α_wl + IT − E                               tail angle of attack, deg
LT25  = (AT · AHT/57.3) · q · ST
M     = M_wf − DX·(z_cg − z_w) + LZW·(x_cg − x_w) − LT25·(XT25 − x_cg)  [+ thrust moment]
δ     = M / ((EFFECT · AHT/57.3) · q · ST · (XT50 − x_cg))
LT50  = (EFFECT · AHT/57.3) · q · ST · δ
LT    = LT25 + LT50,        CP = (25·LT25 + 50·LT50)/LT   % tail MAC
```

The elevator deflection `δ` is the one that balances the pitching moment about the CG. The
largest up and largest down `LT` are selected, flaps retracted and (excluding the level
landing point) flaps extended.

#### Manoeuvres (23.423)

**Unchecked** (23.423(a), Reference 1 Ch 9 pp73–74), at the 1 g `BAL A` points: the
balanced `LT25` plus the full-throw camber load,

```
LT50 = ± δ_full · EFFECT · EF(δ_full, S_E/S_T) · AHT/57.3 · q · ST
```

TE up (down load) and TE down (up load), the largest of each.

**Checked** (23.423(b)), at the `BAL C`/`BAL D` points (down) and `MAN C`/`MAN D` points
(up): the balanced load plus a pitch-acceleration increment acting at 50 % tail MAC
(Reference 1 Ch 9 p74; SELECT.BAS `LT50UNBALH7CASE`, Appendix C p436),

```
θ̈ = 39 · n · (n − 1.5) / V                   rad/s², V in knots (Reference 1 p73; CAM 3.216(c))
T = Iyy · θ̈ / ((XT50 − x_cg)/12)
```

`Iyy` is the point's own loading's pitch inertia (chapter 10), else the manual's estimate
`0.44 · W · LF²/g/12` (Reference 1 p75). The `−26` nose-down term of 25.331(c)(2) is not
used; `+39` both ways is the conservative reading.

Each manoeuvre publishes the unbalanced moment about the CG, nose-up positive, as the
manual prints it in its fuselage summary (Appendix A p198): `M = −ΔF · (XT50 − x_cg)`,
`ΔF` the unbalanced tail force (approved correction for the checked sign, below).

#### Gust (23.425)

At the `BAL C`/`BAL D` points, the balanced load plus a gust increment at 25 % chord
(Reference 1 Ch 9 p75):

```
μg  = 2 (W/S) / (ρ · c̄ · a_w · g),    Kg = 0.88 μg / (5.3 + μg)
ΔLT = Kg · Ude · V · ST · AHT · (1 − 36 · (a_w/57.3)/ARW) / 498
```

Flaps extended (23.425(a)(2), p76) use the `BAL VF` points with a 25 ft/s gust at sea-level
density.

#### Unsymmetrical (23.427(a))

The largest-magnitude symmetric h-tail load among all the conditions above governs; one
side carries half of it, the other `p` % of that half:

```
p  = min(100 − 10 (n − 1), 80)
RH = ½ · LT_gov,    LH = (p/100) · RH
```

The candidate set includes the unchecked manoeuvres, as SELECT.BAS's listing (lines
6070–6175, Appendix C pp440–441) and 23.427(a)'s "23.421 through 23.425" do (approved
correction §23.427(a)). The chordwise shape is the governing condition's.

### The elevator and rudder loads

Code: `modules.select.elevator_load`, `modules.select.rudder_load_parts`

The load the control surface itself carries is the aft-of-hinge share of the camber load
plus a share of the angle-of-attack load (SELECT.BAS 5216–5218):

```
elevator:  (SE_fwd + ½ SE_aft) · LT50 / (ST − SE_aft)  +  ½ · (SE/(0.75 ST)) · LT25/ST · SE
rudder:    (SR_fwd + ½ SR_aft) · L_rud / (SV − SR_aft) +  ½ · (SR/(0.75 SV)) · L_yaw/SV · SR
```

`elevator_load` is published on every h-tail condition (on the unsymmetrical case scaled by
its total over the governing one, beside the RH/LH split); `rudder_load_parts` returns the
two rudder terms separately, because the discrete control path below removes each at its
own chord station.

### The vertical-tail conditions

Code: `modules.select.select_vtail`, `modules.select.vtail_sideslip_derivatives`

SELECT.BAS subroutine 8300 (Reference 1 Ch 9 p77), searched over the `BAL A` (VA) and
`BAL C` (VC) points, with `AVT` and `EFFECTV` above:

| Condition | Load | Pick |
|---|---|---|
| Sudden full rudder, 23.441(a)(1) | `LV = RD · EFV · EFFECTV · AVT/57.3 · q · SV` at 50 % | largest, `BAL A` |
| Yaw to 19.5°, rudder held, 23.441(a)(2) | `LV + (−19.5) · AVT/57.3 · q · SV` | most negative, `BAL A` |
| Yaw 15°, rudder neutral, 23.441(a)(3) | `−15 · AVT/57.3 · q · SV` at 25 % | most negative, `BAL A` |
| Lateral gust, 23.443(c) | `Kgt · Ude · V · AVT · SV / 498` at 25 % | largest, `BAL C` |

The lateral gust's mass ratio is the regulation's (14 CFR 23.443(c), Amdt 23-48):

```
μgt = [2W / (ρ · c_t · g · a_vt · S_vt)] · (K / l_vt)²,    Kgt = 0.88 μgt / (5.3 + μgt)
```

`K` the yaw radius of gyration from the loading's `Izz` (chapter 10), else SELECT.BAS's
two-rod estimate `(W_wing/g)·B²/12 + ((0.62 GW − W_wing)/g)·LF²/12` (line 8884). The
sideslip the gust is worth, `β = Kgt · Ude / V` (V in ft/s), is published with the load.
SELECT.BAS divides by `(K/l)²` instead (Appendix C p447); sloads follows the regulation
(approved correction §23.443(c)).

Every fin condition also carries the fin's sideslip derivatives about the wing reference,
for the static-stability gate of [chapter 9](ch09_balanced_airplane.md):

```
Cyβ,fin = −(AVT/57.3) · S_v / S_w               per degree
Cnβ,fin = Cyβ,fin · (x_v25 − x_w) / b           negative, restoring, for an aft fin
```

### The chordwise distribution

Code: `modules.taildist.chordwise_pressures`

TAILDIST (TAILDIST.BAS subroutine 3000; Reference 1 Ch 10 pp82–84) spreads each condition's
`LT25` and `LT50` over the average chord as two piecewise-linear distributions on five
stations, and sums them. In full (both-sides) areas, square inches:

```
CT = CAVE = S / span                   average chord
X1, X2, X3 = 0, 0.25·CT, CT
X4 = CEAFTHL = (S_aft/S) · CT          hinge-line station
X5 = CT − X4
WATT = LT25 / S                        additive (angle-of-attack) average pressure
WATT1 = 4·WATT,  WATT2 = WATT,  WATT3 = 0
WATT4 = WATT                       if X4 = X2
      = 4·WATT − X4·3·WATT/X2      if X4 < X2
      = WATT − (X4−X2)·WATT/(X3−X2) if X4 > X2
WATT5 = WATT − (X5−X2)·WATT/(X3−X2)
WCAM = LT50 / (S − S_aft)              camber pressure at the hinge
WCAM1 = WCAM3 = 0,  WCAM4 = WCAM5 = WCAM,  WCAM2 = (X2/X4)·WCAM if X4 > X2, else WCAM
PSI(Xi) = WATTi + WCAMi
```

The additive part is four times the average at the leading edge, the average at the
quarter chord and zero at the trailing edge; the camber part is the stabiliser/elevator
two-line shape. The listing takes both-sides loads over the half tail area; working in the
full area folds the two factors of two into the `LT/S` form above. The net trailing-edge
pressure is identically zero, which the hinge moment below relies on. These distributions
replace FAR 23 Appendix B's pre-amendment-42 figures (Reference 1 Ch 10).

### The spanwise distribution

Code: `modules.tail_span.build_tail_span`

Each surface's `LT25` and `LT50` are spread **chord-proportionally** per strip `j` of the
whole planform area `S` (the strip quadrature's own `Σ c_j·dy`, so the strips sum to the
SELECT total exactly), with TAILDIST's chordwise placement kept:

```
w25 = k_side · LT25 · (c_j·dy)/S       w50 = k_side · LT50 · (c_j·dy)/S
fz  = w25 + w50 + fi                   net strip load, air plus inertia
tor = w25·(x_lra − x_25) + w50·(x_lra − x_50)          torsion about the LRA
fi  = −n_n · W_surf · (c_j·dy)/S       d'Alembert inertia, n_n the surface's normal-axis factor
fa  = −n_a · W_surf · (c_j·dy)/S       axial along the span (the vertical tail only)
```

- **The h-tail beam is full span, tip to tip**, reacted at fuselage attachment stations the
  module defines (the entered butt line, else half the fuselage outline's width at the
  h-tail LRA station, stated as assumed), not clamped at a root. It is the only topology
  that carries the 23.427(a) asymmetry in one deck: `k_side` is 1 on both sides of a
  symmetric case and the RH/LH fractions on the unsymmetrical one.
- **Cumulative quantities run tip to root on each half** (`sz`, `mxx`, `myy`), as on the
  wing; a station's own `fz` is the applied strip load the deck emits directly.
- **The inertia is signed by the load factor alone.** On the h-tail `n_n = n_z`; on the fin
  the normal axis is lateral, so `n_n = n_y = (LT25 + LT50)/W_case` bends it and `n_z` runs
  axially along it. `W_surf` is derived from the `htail`/`vtail`-tagged weight items
  ([chapter 10](ch10_mass_model.md)); an entered panel weight overrides it.
- A condition that names no V-n point takes the documented fallback load factor, stated in
  the result.

#### The discrete control-surface path and the hinge moment

The default (`smeared`) mode leaves the control load inside the distribution: `LT50` is the
camber/elevator part and is spread with the rest. In the `discrete` mode the control
surface's own load (SELECT's `elevator_load` or rudder load, decomposed by
`rudder_load_parts` and its elevator counterpart) leaves the strips at the chord stations
TAILDIST placed each part at, and enters the parent surface at its hinges:

```
c_e  = (S_aft/S) · CAVE                aft-of-hinge chord (TAILDIST)
e    = c_e / 3                         centroid of the aft-of-hinge block
HM   = L_cs · e                        hinge moment
hinge i:  F_i = k_side · L_cs · t_i,   chord-weighted tributary, Σ t_i = 1
          M_i = F_i · (x_lra − x_hl)
actuator: M_a = −HM
```

The third line is exact, not a rule of thumb: TAILDIST's net trailing-edge pressure is
zero, so the pressure block aft of the hinge line is always a triangle running from its
hinge-line value to nothing, whatever the condition or deflection, and a triangle's
centroid is a third of its base. A condition that publishes no control load of its own gets
one derived by integrating that block, and every artifact marks it derived. The discrete
mode needs hinge and actuator stations and refuses without them.

#### The T-tail transfer

Where the layout puts the horizontal tail on the fin, the fin is its supporting structure
(23.427(c)), and the fin's last node carries three horizontal-tail sets:

- each fin case's **balancing** h-tail load and that surface's inertia at the case's own
  V-n point, or, for a one-engine-out case, at the 1 g parent the deck assembles it on;
- the **23.427(a) case** itself, as the fin condition `HTAIL UNSYM`: its roll reaches the
  fin root in the LRA deck as strips on a centreline rigid to the fin tip;
- the **induced rolling moment** below.

Conventional layouts are untouched.

### The T-tail induced rolling moment

Code: `modules.tail_span.induced_roll_moment`

FAA AC 23-9 ¶5a p3, in lieu of a rational analysis:

```
M_r = 0.3 · q · S_H · b_H · β          lb-ft, β in radians; stated in lb-in at the fin tip
```

- **β** is the fin's own side load as an angle on SELECT's slope,
  `|LT25 + LT50| / (AVT/57.3 · q · S_V)`: exactly `RD · EFV · EFFECTV` for the sudden
  rudder, the net angle (19.5° less the held rudder's) for the yaw to sideslip, 15° for the
  neutral yaw, and the peak fin load as an angle for a one-engine-out case. The lateral gust
  uses the AC's own `1.2 U/V` (U and V equivalent, ft/s), since SELECT's gust angle carries
  the alleviation factor and is not the AC's.
- **Sense.** It adds to the fin's own bending (¶5d pp5–6).
- **Where it goes.** A couple at the fin tip in the fin view (`TipTransfer.mxx`), in all
  four 23.441/23.443 conditions and the one-engine-out ones; the horizontal tail carries
  it as the 23.427(a) case's chord-proportional strips, antisymmetric, in the deck, and as
  one `INDUCED ROLL` h-tail condition per fin condition with that condition's balancing
  pairing (¶5d p5). Each case states `M_r/2` per side against the horizontal tail's
  governing root bending, and warns above 100 %.
- `None` off a T-tail, for a condition with no flight state, or with no h-tail planform.

### The one-engine-out transient

Code: `modules.one_engine_out.windmill_drag`, `modules.one_engine_out.march_states`, `modules.one_engine_out.vtail_cases`

ONENGOUT (ONENGOUT.BAS, Appendix C pp492–494; Reference 1 Ch 11 pp87–88). Per speed case,
with `Q = V²/295`:

```
VTFPS  = (V/√σ) · 1.15 · 88/60                          true airspeed, ft/s
THRUST = MAXHP · 550 · 0.85 / VTFPS                     live engine, lb
DRAG   = 0.85 · 0.232 · (0.002378 σ) · VTFPS² · DIA²    windmill drag, lb (Glauert)
LT25   = (θ + θ_damp) · AVT/57.3 · Q · SVT/144          25 % MAC
LT50   = EF · EFFECTV · AVT/57.3 · δ_rud · Q · SVT/144  50 % MAC
MOM    = schedule · BLENG − LT25·(XT25 − XCG) − LT50·(XT50 − XCG)
θ̈      = MOM / 12 / IZZ · 57.3
```

Areas are in square inches, stations in inches, `IZZ` in slug-ft², angles in degrees. The
damping angle is `atan(θ̇ · (XT25 − XCG) / V)`, the fin's lateral speed from the yaw rate
over the airspeed (p493).

- **The schedule.** The failed engine's thrust falls from full to zero over the decay
  time; its windmill drag then rises to full over the build-up time and holds; the live
  engine gives full thrust throughout. `windmill_drag` owns the full drag: the entered
  disc coefficient's `C_D · q · πD²/4` when there is one (23.367(a) prescribes the drag of
  "a single malfunction of the propeller drag limiting system", substantiated under
  (a)(3)), else the Glauert term, which is a disc coefficient of `0.85 · 0.232 · 8/π`, the
  manual's "can not be more than" (Ch 11 p88).
- **The pilot.** Rudder travel begins at the first step at or after 2 s where the yaw rate
  stops rising (23.367(b)), ramps to full over the entered travel time and holds. The march
  stops when the yaw angle swings back through zero (recovery), or at a 60 s bound, where
  the case is published as not recovering and reaches no envelope.
- **The step.** Each step updates the yaw rate by `θ̈·Δt` and the yaw angle by
  `θ̇·Δt + ½θ̈·Δt²` with the updated rate, in ONENGOUT.BAS's statement order (lines
  203–410). `EF` is evaluated at each step's rudder deflection on ONENGOUT.BAS's curves.
- **The peak.** The delivered fin load is the largest total `LT25 + LT50` in the march,
  with the pair standing at that instant.
- **The cases.** 23.367(a)(1), fuel-flow interruption, LIMIT, VMC to VD; 23.367(a)(2),
  compressor disconnection or blade loss, ULTIMATE (factor 1.0), VMC to VC, with the
  thrust lost abruptly over its own decay time (Lomax p151: 0.02–0.10 s) and no feather;
  and the low-end point, the entered VMC or VS substituted for it (Ch 11 p87), flown at
  the take-off altitude, LIMIT. VC and VD are flown at the shoulder altitude (p87). Each
  range is marched at eleven equal speeds and delivered at the recovered speed with the
  largest peak fin load, the top end winning a tie.
- **The feather.** Where a blade travel time is entered, the pilot feathers from 2 s (or
  once the thrust has gone, if later): the drag ramps to the feathered propeller's
  `0.00125 · B_p · D_p²` drag area (Torenbeek App. G-8.2 Eq. G-83 p554) over the travel
  time. The (a)(2) case never feathers.
- **The airplane state.** `march_states` lists the loadings marched: on the distributed
  mass basis every FLIGHT case, each with its own CG and yaw inertia, the mass-basis case
  first (a heavier loading resists the yaw more but recovers later, so all are marched);
  on the rod basis the one loading, or the entered `IZZ` and CG.
- **Every engine.** `vtail_cases` is the one enumeration of every entered engine's failure
  at every case, recovered or not, that the module's results, the fin critical set and the
  balanced one-engine-out family ([chapter 9](ch09_balanced_airplane.md)) all read.

**Sign.** The fin load is published in airplane axes with the sense that *resists* the
failed engine's yaw: a starboard engine's failure loads the fin to starboard (`+y`), the
sense SELECT's static conditions use (a nose-left sideslip `β > 0` carries a negative fin
load). The published yaw angle is the nose's, toward the failed engine. The mirrored
engine's case is the exact negative.

## Assumptions and limitations

- **The spanwise shape is chord-proportional**, not a lifting-surface solution. It is
  deliberate: it makes every closure target analytic (Validation), and the base-method
  uncertainty band already covers the shape difference.
- **Tail inertia is signed by `−n` unconditionally.** The intuitive "inertia opposes air
  load" rule is wrong for a tail in the unconservative direction: the conditions that size
  a GA horizontal tail are down-load, and an opposing rule would relieve exactly them.
- **The attachment stations are geometry, not load.** No Appendix A figure moves with
  them, so the h-tail attachment returns its stations *with their provenance*, and the
  consumer reads the stated basis rather than inferring one.
- **Conditions publishing no control-surface load of their own** get one derived by
  integrating the aft-of-hinge block, and every artifact marks it derived.
- **The control-effectiveness charts are for one aerofoil and one flap type**: NACA 0009,
  plain flap, unsealed 0.005c gap. Sealing the gap or adding aerodynamic balance raises the
  effectiveness (Dommasch p386); a horn or a tab changes it either way. Area ratio stands
  in for chord ratio, and a part-span control has a smaller area ratio than its local chord
  ratio. Above ratio 0.40 `EF` is extrapolated with no data behind either fit; on
  SELECT.BAS's curves the extrapolation exceeds 1 near 5° at ratio 0.50.
- **The elevator stays on SELECT.BAS's curves** although they follow the figure less well:
  the Appendix A unchecked-manoeuvre loads were printed from them, and above 0.40 they give
  the larger load (approved correction §Subroutine 10000).
- **The static rudder cases are linear in deflection** (`EFV` entered, 1.0), conservative
  against the chart (Method).
- **The one-engine-out model is propeller-only**, and 23.367(a) is itself
  turbopropeller-specific (Reference 1 Ch 11 p87); the statement travels with the results.
  The engine's own windmilling drag and a jammed engine's extra drag are not modelled.
- **The yaw-damping angle divides a true lateral speed by the equivalent airspeed**, as
  `ONENGOUT.BAS` does (p493), which is unconservative on the fin load: +1.0 % at the ATR 42's
  VD on true airspeed, +2.3 % with a 0.005 s step (registered in
  [LIMITATIONS](../60_guide/LIMITATIONS.md)).
- **The T-tail induced moment** is sized for the fin. It has no compressibility (Mach
  stated, and warned above 0.6, an engineering threshold the AC does not give) and no
  dihedral effect (stated and warned; AC 23-9 ¶5a p4: 6° can raise it 50 %), and it is for
  static strength only.
- The lateral *airplane* response built on these fin loads (`n_y`, `ψ̈`, `ṗ`, the
  wing-body sideslip term and its conservatism statement) is
  [chapter 9](ch09_balanced_airplane.md)'s; the fin's own inertia relief and its stated
  unconservative direction is [chapter 10](ch10_mass_model.md)'s.

## Worked example

Appendix A's six-place single, `ga6_normal`. Its h-tail has aspect ratio 4.017, so
`AHT = 4.1947` per radian; its fin has aspect ratio 1.52, so `AVT = 2.7132`, the 2.7132
Appendix A p199 prints, and a rudder area ratio of 0.3528 gives `EFFECTV = 0.5570`.

**Balancing, up, flaps retracted** (23.421): SELECT picks `STALL +N`, loading CG1, 18,000 ft,
the point Appendix A p195 prints (case 202). The tail angle of attack is 7.771° against the
printed 7.74, `LT25` is 907.62 lb, exactly the page's, and the balancing elevator deflection
is −5.383°, giving `LT50 = −386.00` lb against the printed −387.77 and a total of 521.6 lb
against 519.85 (+0.34 %: the approved closed-form wing MAC and FLTLOADS' stall band on the
`STALL +N` point, `tests/test_select.py`). The invariant: the total is `LT25 + LT50`.

**Unchecked manoeuvre, down** (23.423(a)(1)): the 30° TE-up throw at `EF = 0.5419` adds a
camber load of −1346.4 lb (p196: −1346.496) to a total of −1400.6 lb (p196: −1397.835). The
page picks the 18,000 ft `BAL A` point, sloads its sea-level twin, 0.24 % larger.

**Unsymmetrical** (23.427(a), n = 3.8, so `p = 72 %`): the unchecked down manoeuvre governs,
so the total is `0.5 × (1 + 0.72) × −1400.6 = −1204.5` lb. Appendix A p197 prints −1111.8,
governed by the down gust; that printout excludes the unchecked cases its own listing
searches (approved correction §23.427(a)).

**Fin** (Appendix A p199): the sudden rudder gives 585.6 lb (printed 591; `EFV` entered at
1.0 where the page corresponds to 1.009, −0.91 %); the 19.5° yaw an angle-of-attack load of
−683.4 lb (−684); the 15° neutral yaw −525.7 lb (−526). The lateral gust delivers 585.7 lb
on 23.443(c)'s mass ratio; the page's 604 is SELECT.BAS's form of it (approved correction
§23.443(c)).

```check
from sloads.modules.select import build_critical, effective_tail_inputs, effective_vtail_inputs
from sloads.modules._vtail import lift_curve_slope, rudder_effectiveness
p = example("ga6_normal")
ti, vt = effective_tail_inputs(p), effective_vtail_inputs(p)
lift_curve_slope(ti.aspect_ratio_htail)  ->  4.1947
lift_curve_slope(vt.aspect_ratio_vtail)  ->  2.7132
rudder_effectiveness(vt.rudder_area_sqft / vt.vtail_area_sqft)  ->  0.5570
c = {k.label: k for k in build_critical(p).conditions if k.component in ("htail", "vtail")}
v = lambda label, key: next(x.value for x in c[label].loads if x.key == key)
c["BAL UP RETRACTED"].alpha_tail_deg  ->  7.771
c["BAL UP RETRACTED"].lt25  ->  907.62
c["BAL UP RETRACTED"].lt50  ->  -386.00
c["BAL UP RETRACTED"].delta_deg  ->  -5.383
v("BAL UP RETRACTED", "total_tail_load")  ->  521.6
v("UNCHECKED MAN DN", "elevator_deflection_increment_cp_50_pct")  ->  -1346.4
v("UNCHECKED MAN DN", "total_tail_load")  ->  -1400.6
v("UNSYMMETRICAL", "other_side_percent")  ->  72
v("UNSYMMETRICAL", "total_tail_load")  ->  -1204.5
v("SUDDEN RUDDER", "total_tail_load")  ->  585.6
v("YAW TO SIDESLIP", "load_due_to_yaw_19_5deg_cp_25_pct")  ->  -683.4
v("YAW 15 NEUTRAL", "total_tail_load_cp_25_pct")  ->  -525.7
v("SIDE GUST", "total_tail_load_cp_25_pct")  ->  585.7
```

**Chordwise** (Appendix A p237, condition 1, on the page's own geometry: 2 × 2660 in² of
tail, 2 × 1065 in² of elevator aft of the hinge, 2 × 73.1 in of span): the printed
`LT25 = 907.62`, `LT50 = −387.77` give the five pressures 0.682, 0.095, 0, 0.015 and
−0.030 lb/in², the page's to the digit. The fin's condition 2 (p245: 2137 in², 667 in² aft
of the hinge, 57 in span, `LT25 = −1076`, `LT50 = 679`) gives −2.014 at the leading edge and
0.252 at X5, the page's. The invariant: the trailing-edge pressure (X3) is zero.

**Spanwise**: the `BAL UP RETRACTED` strips carry the 521.6 lb air load in total, and the
h-tail's 42 lb at `n_z = 3.797` takes 159.5 lb off it, so the strips' net `Σ fz` is
362.2 lb: the force and inertia closures below.

```check
from sloads.modules.taildist import chordwise_pressures
ht = [s.psi for s in chordwise_pressures(907.62, -387.77, 2 * 2660.0, 2 * 1065.0, 2 * 73.1)]
ht[0]  ->  0.682
ht[1]  ->  0.095
ht[2]  ->  0.000
ht[3]  ->  0.015
ht[4]  ->  -0.030
fin = [s.psi for s in chordwise_pressures(-1076.0, 679.0, 2137.0, 667.0, 57.0)]
fin[0]  ->  -2.014
fin[4]  ->  0.252
from sloads.modules.tail_span import build_tail_span
r = {x.case: x for x in build_tail_span(example("ga6_normal"))["htail"]}["BAL UP RETRACTED"]
r.air_total  ->  521.6
r.n_case * r.surface_weight_lb  ->  159.5
sum(s.fz for s in r.stations)  ->  362.2
```

**One engine out** has no Appendix A figure; `baron_58` shows the march. At VD (248 kt,
23.367(a)(1)) the port engine's failure leaves the live engine 278.9 lb of thrust against
3382.9 lb of windmill drag (the Glauert bound, disc coefficient 0.502); the yaw rate peaks
at 4.436 °/s and the airplane recovers at 2.30 s. The peak fin load is −2231.1 lb, the sum
of −638.65 lb at 25 % MAC and −1592.48 lb at 50 %, to port, resisting the port engine's
yaw; the starboard engine's case is its exact negative.

```check
from sloads.modules.one_engine_out import GLAUERT_DISC_CD_BOUND
GLAUERT_DISC_CD_BOUND  ->  0.502
vd = "VD (limit) (engine 1)"
shown("baron_58", "one_engine_out", "engine_thrust", condition=vd)  ->  278.9
shown("baron_58", "one_engine_out", "windmill_drag", condition=vd)  ->  3382.9
shown("baron_58", "one_engine_out", "max_yawing_velocity", condition=vd)  ->  4.436
shown("baron_58", "one_engine_out", "time_to_recovery", condition=vd)  ->  2.30
shown("baron_58", "one_engine_out", "load_at_25_pct_mac_at_peak", condition=vd)  ->  -638.65
shown("baron_58", "one_engine_out", "load_at_50_pct_mac_at_peak", condition=vd)  ->  -1592.48
shown("baron_58", "one_engine_out", "fy_side", condition=vd)  ->  -2231.1
shown("baron_58", "one_engine_out", "fy_side", condition="VD (limit) (engine 2)")  ->  2231.1
```

## Validation

**SELECT's tail totals and TAILDIST's chordwise profiles are oracle-locked.** The h-tail
conditions are held to Appendix A pp195–197 and the fin conditions to p199, on a
three-altitude fixture that selects the printed points (`tests/test_select.py`), each gap
named in its test: the approved wing MAC, FLTLOADS' load-factor band, the rudder's entered
`EFV`, and the approved corrections for 23.427(a) and 23.443(c), whose printed figures are
reproduced from the programs' own forms beside the delivered ones. The chordwise pressures
are held to every cell of p237 (13 h-tail conditions) and p245 (4 fin conditions) at ±0.1 %
(`tests/test_taildist.py`); the published aerodynamic state of every tail condition
reconstructs its `LT25`/`LT50` through the Ch 9 equations (`tests/test_taildist_aero_state.py`).

**Everything spanwise is closure-locked**, with analytic targets rather than a re-run of
the quadrature (`tests/test_tail_span.py`).

| Closure | Analytic target | Why it is not a tautology |
|---|---|---|
| **Force** | Σ air = `LT25 + LT50` exactly | The target is SELECT's own total; a factor-of-two in the half/full bookkeeping lands here |
| **Bending** | root = `L_half · ȳ`, with `ȳ = (b/3)(c_r + 2c_t)/(c_r + c_t)` | The centroid is computed from the planform, not from the load table |
| **Centreline rolling** | `(L_RH − L_LH)·ȳ`, identically zero for every symmetric case | A per-side deck cannot state it, and a mirrored-wrong half or mis-signed side scale is invisible to a force sum |
| **Torsion** | `(LT25+LT50)·x̄_lra − LT25·x̄_25 − LT50·x̄_50`, area-weighted | Assembled from area-weighted chordwise means, a different computation from the per-strip sum |
| **Inertia** | Σ = `−n·W_surf`, signed by `n` alone | A companion test asserts a down-load case comes out larger in magnitude than air alone |
| **Reduction** | LRA at 25 % chord ⇒ the `LT25` torsion term vanishes identically | The same property the wing's LRA transfer is pinned by |

All six are also checked on a **tapered and swept** planform, because every shipped fixture
takes the derived rectangle, on which the torsion transfer term is identically zero. On the
deck side, the invariant sweep has a spanwise h-tail row (force, and the centreline rolling
moment: zero symmetric, non-zero for 23.427(a)) and a fin row (the load is `Fy` and the
torsion `Mzz`; a force-only check in the wrong component would still close), and the
round-trip harness solves both decks in sbeam ([chapter 12](ch12_export_sbeam.md)).

**The discrete control path and the hinge moment** are closure-locked the same way. The
control load is SELECT's, oracle-locked and only read here.

| Closure | Analytic target | Why it is not a tautology |
|---|---|---|
| **Cross-mode force** | `ΣF(discrete) == ΣF(smeared)`, `rel_tol 1e-12` | A property of the construction (exactly `L_cs` removed, exactly `L_cs` applied), not of the strip quadrature |
| **Hinge set** | `Σ F_hinge == L_cs`; the actuator carries no force | The tributary rule is derived independently in the test |
| **Chordwise identity** | hinge torsion + actuator couple = `L_cs·(x_lra − x_cp)`, `x_cp = x_hl + c_e/3` | Reverse the actuator's sign and the sum lands on the hinge *line*, a 4.86 in chordwise error on `ga6_normal` with nothing else in the deck to notice it |
| **Cross-mode torsion** | moves by exactly `att·x_25 + cam·x_50 − L_cs·x_cp` | An identity, so the difference is explained rather than bounded |
| **Mode isolation** | no attachment geometry ⇒ every shipped deck and Imperial digest unchanged | The default path is pinned byte for byte |

**The T-tail transfer** is a free-body statement read from the deck's card text: the fin
deck's resultant about the origin equals the fin-only resultant plus the transferred set at
its stated node, and flipping `tail_type` back to conventional returns the deck exactly.
**The induced rolling moment** is closure-locked (`tests/test_ttail_induced_roll.py`): the
formula identity, the 23.427(a) roll at the deck's fin root, the deck fin root equal to the
fin's own load plus `M_r`, and the AC's own ¶5d statement that a T-tail's moment is 4 to 6
times the 100–80 split's, a printed witness outside the code. Appendix A has no T-tail; the
shipped T-tails are `concept_regional_jet` and `atr42_300`.

**One engine out** is closure-locked (`tests/test_one_engine_out.py`,
`tests/test_oei_feathering.py`, `tests/test_engine_out_cases.py`): each step is exact to
`ONENGOUT.BAS` (thrust, windmill drag, the two tail-load terms, the moment equation and the
integration); the rudder's large-deflection chart closes on the published figure it fits;
the march converges under step halving; the published state reconstructs the split it came
from, each through its own method's `EF`; the mirrored engine's load is the exact negative;
a case that does not recover reaches no envelope; and the twin fixtures run the module end
to end. The printed twin oracle (Appendix B) is not in hand; the family is the most exposed
in the provenance table ([`00_theory_sources.md`](00_theory_sources.md)).

The oracle, closure and consistency counts are in [SCORECARD](../60_guide/SCORECARD.md) and
[VALIDATION](VALIDATION.md). How the spanwise gates and the fin sign came to be is in the
[record](../90_record/68_ch05_empennage_loads_record.md).

## Sources

- Reference 1 ([MCMASTER-1996]) Ch 9 p71 (balancing), pp73–74 (manoeuvres), p75 (gust, the
  `Iyy` estimate), p76 (flaps-extended gust, 23.427), p77 (vertical tail); Ch 10 pp82–84
  (TAILDIST); Ch 11 pp87–88 (ONENGOUT); Appendix A pp195–199 (critical tail loads), p237 and
  p245 (chordwise, the oracles); Appendix C: SELECT.BAS (lines 5216–5218, 8884; p436,
  pp440–441, p447), TAILDIST.BAS subroutine 3000, ONENGOUT.BAS pp492–494.
- 14 CFR 23.367, 23.421, 23.423, 23.425, 23.427, 23.441, 23.443 (Amdt 23-48), 23.445;
  25.331(c)(2); CAM 3.216(c).
- FAA AC 23-9, ¶5a pp3–4, ¶5d pp5–6 (`reference/AC23-9_Empennage_Flight_Loads.pdf`).
- Dommasch, Sherby & Connolly, *Airplane Aerodynamics* (Pitman), §12:3 Control
  Effectiveness, figs 12:3 and 12:4, pp382–386.
- Torenbeek, *Synthesis of Subsonic Airplane Design* (1982), App. G-8.2 Eq. G-83 pp554–555;
  Lomax, *Structural Loads Analysis for Commercial Transport Aircraft* (1996) §9.3.1 p151.
- [`02_approved_corrections.md`](02_approved_corrections.md): §23.427(a) (the unsymmetrical
  candidate set, M1-4), §Subroutine 10000 (#453), §23.443(c) (#510), the checked pull-up's
  moment sign (#529 item 23), `FS 50 PERCENT HORIZ TAIL`, the closed-form wing MAC, and
  truncated `.BAS` constants going exact (#26).
- Design notes and decisions: plan [09](../25_notes/09_distributed_empennage_loads_plan.md)
  (spanwise distribution steps T1–T7; decisions T-2 chord-proportional shape, T-3 smeared
  surface mass, T-4 control modes, T-5 the T-tail pairing, T-7 loads read not recomputed,
  T-8/T-8a full-span beam and attachment stations, T-9 d'Alembert inertia, T-12/T-13 the
  discrete path and hinge centroid); plan 13 decisions L-7 and L-8 (fin inertia);
  [51](../25_notes/51_ttail_asymmetric_transfer_note.md) (T-tail asymmetric transfer,
  D-51.1a to D-51.13, VT-20); note 35 (published aero state, AS-2 to AS-6); note 44
  (OR-109/OR-111, OR-128/OR-132, OR-172 to OR-175); note 66 (D-66.10 to D-66.13, the
  one-engine-out deck family and windmill drag, #285, #334); note 74 (feather and speed
  sweep, D-74.1 to D-74.7, #405); note 86 (distributed inertia, #487); #333 (the low-end
  case).

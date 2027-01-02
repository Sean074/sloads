# Chapter 3 — Design Airspeeds and the V-n Envelope (STRSPEED / MACHLIM / FLTLOADS)

## Scope

The structural design airspeeds, the limit maneuver load factors, the cruise and dive
Mach numbers and the speed families derived from them (the Mach-limit lines and the
preliminary operating-limitation placards), and the flight envelope those speeds bound,
balanced at every corner. Three modules do it: `structural_speeds`
(`sloads/modules/structural_speeds.py`, ported from STRSPEED.BAS), `mach_limit`
(`sloads/modules/mach_limit.py`, ported from MACHLIM.BAS) and `flight_envelope`
(`sloads/modules/flight_envelope.py`, ported from FLTLOADS.BAS). The source is Reference 1
Ch 6 (speeds and Mach lines) and Ch 8 (the envelope); the oracle is Appendix A, the GA
six-place single.

**Regulations.** 14 CFR 23.335 (design airspeeds), 23.337 (limit maneuver load factors),
23.345(b) (the flap design speed floor), 23.333 and 23.341 (the flight envelope and its
gust lines), all at the suite's pre-Amdt-23-64 basis; 14 CFR 25.335(b) for the
Mach-margin dive-speed route (concept category only); 23.1505 and 23.1511 (Subpart G
airspeed limitations) for the advisory placards. The regulation texts are captured
verbatim in `reference/14CFR_25_335_design_airspeeds.md`,
`reference/14CFR_MC_MD_speed_margin.md` and `reference/14CFR_operating_limitations.md`.

**Units.** Every speed in this chapter and in the modules is knots equivalent airspeed
(KEAS) unless stated otherwise. Dynamic pressure is `q = ½ρ₀V²` of the equivalent
airspeed (`constants.dynamic_pressure_psf`), which folds the density ratio into the
airspeed; the listings write it `Q = V²/295`. Weights are lb, areas ft², altitudes ft.

**Consumers.** Downstream modules (AILERON, FLAPLOAD, TABLOADS, the V-n envelope, the
flight-limits diagram) read the resolved `DesignSpeeds` tuple. They never re-derive a
design speed ([`PROGRAM_SPEC.md`](../10_standard/PROGRAM_SPEC.md), the module contract).

**Chosen against minimum.** Every design speed has a FAR minimum computed from the
equations below. A chosen speed is checked against its minimum and raised to it when
short; a speed left unset takes the minimum. The reported `*_min` values are the floors
that governed. In concept mode (category `C`) the GA-calibrated minimums are out-of-band
advisories and the chosen speeds govern.

**Categories.** `N` normal (and commuter), `U` utility and `A` acrobatic are the FAR 23
set. `C`, concept, is the superset mode for configurations outside the FAR 23 caps
(above 12,500 lb, high subsonic). Category `C` reduces exactly to the FAR 23 path on GA
inputs; where it departs, this chapter says so.

### Cases analyzed: the inventory this chapter hands downstream

The envelope's balanced matrix, one row per condition × CG case × altitude, is the case
inventory: the maneuver corners (`MAN A` to `MAN D` and the stall-line points, the
positive and negative high- and low-angle-of-attack families PHAA, PLAA, NHAA and NLAA in
SELECT's naming), the ± gust points at VC and VD, and the level-flight balancing rows.
This chapter owns which conditions exist. It selects nothing: which of them govern a
component is each component chapter's business.

| Consumer | What it takes | Where described |
|---|---|---|
| SELECT | prunes the matrix to the critical wing (and fuselage) conditions | [chapter 4](ch04_wing_loads.md) |
| Balancing tail loads | one `LT` per envelope point, the h-tail balancing family | [chapter 5](ch05_empennage_loads.md) |
| WINGINER / NETLOADS | the selected conditions' wing loads for distribution | [chapter 4](ch04_wing_loads.md) |
| The empennage maneuver and gust conditions | design speeds and load factors only; their cases come from 23.421 to 23.445, not from this matrix | [chapter 5](ch05_empennage_loads.md) |
| Ground families | nothing: a ground case has no V-n point | [chapter 8](ch08_ground_loads.md) |

## Method

Code: `modules.structural_speeds.run`, `modules.mach_limit.run`, `modules.flight_envelope.run`

`structural_speeds` emits the limit maneuver load factors, the design speeds with their
minimums, the cruise and dive Mach numbers at the shoulder altitude, and the advisory
operating-limitation placards. `mach_limit` emits the never-exceed Mach number and the
Mach-limited airspeed at each altitude. `flight_envelope` balances the airplane at every
envelope corner and emits the balanced matrix with its balancing tail loads.

### Symbols

| Symbol | Meaning | Source |
|---|---|---|
| `W` | design weight (lb) | input `speeds.weight_lb`, else MTOW (`design_weight_lb`) |
| `S` | wing area (ft²) | geometry wing surface, else `speeds.wing_area_sqft` |
| `W/S` | wing loading (lb/ft²) | derived |
| `CLmax`, `CLmax_f` | max lift coefficient, clean / flaps down | `Project.aero_coeffs` (`clmax_clean` / `clmax_flap`) |
| `VS`, `VSF` | 1-g stall speed, clean / flaps down (KEAS) | derived |
| `n`, `n_neg` | limit positive / negative maneuver load factor | 23.337 |
| `VC`, `VD`, `VA`, `VF` | design cruise / dive / maneuver / flap speeds (KEAS) | 23.335, 23.345(b) |
| `VH` | maximum level-flight speed at sea level (KEAS) | input `speeds.vh_kt` |
| `VB` | design speed for maximum gust intensity (KEAS) | input `speeds.vb_kt` (Part 25 concepts; ordering check only) |
| `a`, `σ` | speed of sound (kt), density ratio at altitude | standard atmosphere |
| `MC`, `MD` | cruise / dive Mach at the shoulder altitude | derived |
| `MNE` | never-exceed Mach | MACHLIM |
| `VNE`, `VNO`, `VFE`, `VMO`, `MMO` | operating-limitation (placard) speeds | Subpart G |

### Data flow

```
CLmax (aero page) ──► VS, VSF ──► VA_min, VF_min
W, S ──► W/S ──► n (23.337) ──► VA_min
W/S ──► Kc, Kd schedules ──► VC_min ──► VD floors
shoulder altitude ──► a, σ ──► MC = VC/(a·√σ), MD = VD/(a·√σ)
MC, MD ──► MACHLIM lines (MNE, V(M) against altitude)
VC, VD, VF, MC, MD ──► placards VNE/VNO/VFE (recip) · VMO/MMO (turbine)  [advisory]
design speeds, n, n_neg ──► FLTLOADS balanced matrix
```

### Stall speeds VS and VSF

Code: `constants.dynamic_pressure_psf`

Lift equals weight at `CLmax`, at the design weight `W`, with `q = V²/D` where
`D = 1/(½ρ₀·k²) = 295.237` (`k` the kt-to-ft/s factor; the listings' 295 made exact,
approved correction *Truncated `.BAS` constants go exact*):

```
VS  = sqrt(D·(W/S)/CLmax_clean)          clean, 1-g          [KEAS]
VSF = sqrt(D·(W/S)/CLmax_flap)           flaps down, 1-g     [KEAS]
```

(`constants.stall_speed_kt`; User's Guide p7-5.) `CLmax` is entered once, on the
Aerodynamic Data page, and is the single stall source: there is no stall-speed scalar
input. It is distinct from the FLTLOADS balance clamp `AeroCoeffSet.stall_cl`.

### Limit maneuver load factors (FAR 23.337)

Code: `modules.structural_speeds.maneuver_load_factors`

```
n_min     = 2.1 + 24000/(W + 10000)     capped at 3.8      category N (and commuter)
n_min     = 4.4                                            category U
n_min     = 6.0                                            category A
n_neg,min = -0.4·n     (N, U)
n_neg,min = -0.5·n     (A)
```

A chosen `n` is raised to `n_min`; a chosen negative factor is accepted only if it is at
least as negative as `n_neg,min` (Reference 1 Ch 6).

**Concept (`C`):** the 23.337 formula and cap are GA-only calibration, so category `C`
bypasses them. `chosen_n` and `chosen_nneg` are required and used as entered, with no
FAR floor; the reported "minimum required" figures echo the chosen values.

### The design speeds (FAR 23.335, 23.345(b))

Code: `modules.structural_speeds.design_speed_values`

`design_speed_values` is the single producer of every quantity in the data flow above.
MC and MD are not MACHLIM inputs: `mach_limit.run` calls `design_speed_values` and passes
its MC and MD in, so the CLI and the GUI cannot disagree about one project's Mach lines.

#### Design cruise speed VC (FAR 23.335(a))

```
VC_min = Kc·(W/S)^0.5        but VC_min need not exceed 0.9·VH
VC     = max(chosen VC, VC_min)
```

`Kc` (`constants.cruise_speed_coefficient`, Reference 1 Ch 6) is constant at `K0` up to
`W/S = 20`, tapers linearly to 28.6 at `W/S = 100`, and is clamped at 28.6 above
`W/S = 100` (STRSPEED.BAS clamps there):

| Category | K0 (W/S ≤ 20) | at W/S = 100 |
|---|---|---|
| N, U | 33.0 | 28.6 |
| A | 36.0 | 28.6 |

**Out-of-band wing loadings (concept mode).** `W/S > 100` is outside 23.335's tabulated
schedule. The coefficients are held at their `W/S = 100` values (Kc 28.6, Kd 1.35) and
the resulting VC_min and VD_min are flagged OUT-OF-BAND: GA-extrapolated advisories. The
concept supplies `chosen_vc` and `chosen_vd`, which govern.

#### Design dive speed VD: two regulatory routes

25.335(b) offers the dive speed disjunctively: a speed-ratio floor or a minimum MC-to-MD
speed margin. The key identity (recorded in `reference/14CFR_25_335_design_airspeeds.md`):
`VC/MC ≤ 0.8·VD/MD` is `VD ≥ 1.25·VC`, so the ratio floor is Part 25's first route, not a
Part 23 peculiarity. `speeds.vd_basis` selects the route (`VdBasis.SPEED_RATIO`, the
default, or `VdBasis.MACH_MARGIN`).

**Speed-ratio route (default; FAR 23.335(b)(1) to (3)).**

```
VD_min = max(Kd·VC_min, 1.25·VC)
VD     = max(chosen VD, VD_min)
```

Both minimums apply. The `Kd` term multiplies the minimum cruise speed `VC_min`, not the
chosen VC (STRSPEED.BAS lines 380 and 390, `V2DMIN = K2·V1CMIN`). `Kd`
(`constants.dive_ratio_coefficient`) follows the same taper-and-clamp schedule as Kc:

| Category | K0 (W/S ≤ 20) | at W/S = 100 |
|---|---|---|
| N | 1.40 | 1.35 |
| U | 1.50 | 1.35 |
| A | 1.55 | 1.35 |

With no chosen speeds the `Kd·VC_min` term governs (Appendix A p158, category N); with the
chosen speeds of p159 the chosen VD already clears both floors. Concept (`C`) treats the
GA-calibrated `Kd` term as advisory only: the `1.25·VC` floor is the only hard one.

**Mach-margin route (25.335(b)(2), 23.335(b)(4)(iii)).**

```
MD ≥ MC + margin        i.e.  VD = max(chosen VD, (MC + margin)·a·√σ)
```

evaluated at the shoulder altitude, which must be non-zero: the margin is a statement
about MC and MD, which exist only where the Mach limit is established. A `chosen_vd` is
required (the route exists so a concept nominates its own VD and MD); it is raised to the
margin floor when short, like every other minimum. On this route the `1.25·VC` floor does
not also apply, because the two routes are the regulation's own disjunction, but what
`1.25·VC` would have been is always reported (`vd_ratio_floor`) so the difference between
the routes is auditable.

The margin policy has one owner, `resolve_mach_margin`; the design-speed resolution, the
placard ladder and `sloads.validation` all call it:

| `mach_margin_min` | basis given? | outcome |
|---|---|---|
| unset | — | 0.07 M, the rule default (Amdt. 25-91; AC 25.335-1A) |
| ≥ 0.07 | — | accepted as declared |
| 0.05 to 0.07 | required | accepted, flagged `reduced` (certification risk) |
| 0.05 to 0.07 | missing | `ValueError`: 25.335(b)(2) demands a rational analysis including automatic systems |
| < 0.05 | — | `ValueError`: the 0.05 M absolute floor is not an input |

The 0.05/0.07 split is FAR 23's own as well: 23.335(b)(4)(ii) gives 0.05 M for N, U and
A, and (b)(4)(iii) gives 0.07 M for commuter with the rational-analysis path back to
0.05 (`reference/14CFR_MC_MD_speed_margin.md` §1 to §2).

#### Design maneuver speed VA (FAR 23.335(c))

```
VA_min = VS·√n
VA     = max(chosen VA, VA_min)     but VA ≤ VC
```

VA is the corner of the V-n diagram: the lowest speed at which the limit positive load
factor is reached at CLmax. It need not exceed VC.

#### Design flap speed VF (FAR 23.345(b))

```
VF_min = max(1.4·VS, 1.8·VSF)
VF     = max(chosen VF, VF_min)
```

That is 1.4 × the clean stall speed or 1.8 × the flaps-down stall speed, whichever is
greater (Reference 1 Ch 6).

### Atmosphere and the cruise and dive Mach numbers

Code: `constants.standard_atmosphere`

The suite's standard atmosphere (Reference 1 Ch 6), below the tropopause
(`H ≤ 35,332 ft`):

```
T     = 59 − 0.003566·H                  [°F]
a     = 29.02436·(T + 459.4)^0.5         [kt]   (speed of sound)
σ     = (1 − 0.000006879·H)^4.258               (density ratio)
```

Above the tropopause `a` is constant and `σ` follows the isothermal exponential law. An
equivalent airspeed maps to Mach at altitude through

```
M = KEAS/(a·√σ)          KEAS = M·a·√σ
```

so at the shoulder altitude (the dividing line between the EAS-limited and Mach-limited
regimes, input `speeds.shoulder_altitude_ft`):

```
MC = VC/(a·√σ)           MD = VD/(a·√σ)
```

### The Part 25 cruise-speed margin and VB

25.335(a)(2) requires `VC ≥ VB + 1.32·U_ref`, with `U_ref` from 25.341(a)(5)(i), and
25.335(d) defines VB through the Pratt gust factor `Kg = 0.88μ/(5.3 + μ)` applied to the
reference gust. `U_ref` is not implemented in the suite, so `speeds.vb_kt` is an input,
checked for ordering only (`VB < VC ≤ VD`, warn-only in `sloads.validation`); the
`+ 1.32·U_ref` term is not evaluated. 25.335(d)(2)(ii) permits `VB ≤ VC` at Mach-limited
altitudes, which is why the ordering check warns rather than refuses.

### Mach-limit lines (MACHLIM; FAR 23.335(b))

Code: `modules.mach_limit.mach_limit_lines`

Above the shoulder altitude the cruise and dive limits are set by Mach number rather than
EAS. From MC and MD (produced by `design_speed_values`):

```
MNE = 0.9·MD             never-exceed Mach
V(M) = M·a·√σ            [KEAS]  at each altitude
```

`mach_limit_lines` tabulates `V(MC)`, `V(MNE)` and `V(MD)` from the shoulder altitude to
the maximum operating altitude in `increment_ft` steps (the last step lands exactly on
the maximum altitude), for the flight-limits diagram.

**Flutter clearance is not here.** MACHLIM.BAS also computes `MFC = 1.2·MD` and its
per-altitude `V(FC)`; sloads does not produce them. Flutter substantiation is 14 CFR
23.629, not a design load, and the symbol collides with 25.253's VFC/MFC, a different
quantity under a different definition. The withdrawal is registered in
[`02_approved_corrections.md`](02_approved_corrections.md) under *Withdrawn from scope*
(*MACHLIM flutter-clearance MFC / V(FC)*), as a scope reduction, not a correction:
Appendix A's printed 0.4836 is the right answer to the original program's equation. Every
`VF` in this chapter and in the code is the 23.345 design flap speed.

### Operating-limitation speeds against design speeds (Subpart G, advisory only)

These are two different kinds of speed, defined in different regulations. The design
speeds (VC, VD, VA, VF) live in Subpart C (23.335, 25.335): they are analysis speeds, the
envelope the structure is designed to, inputs to the loads calculation, never placarded.
The operating limitations (VNE, VNO, VFE, VMO/MMO) live in Subpart G (23.1505, 23.1511;
the Part 25 counterpart 25.1505 for VMO/MMO): the certificated, pilot-facing limits
placarded on the airspeed indicator and in the AFM.

The regulatory coupling runs one way: each operating limitation is capped by its design
speed, never the reverse.

| Operating limitation | Defining regulation | Cap from the design speeds |
|---|---|---|
| VNE (never-exceed, recip) | 23.1505(a) | ≤ 0.9·VD (and ≥ 0.9·VD_min) |
| VNO (max structural cruise, recip) | 23.1505(b) | ≤ min(VC, 0.89·VNE) |
| VFE (flap extended) | 23.1511 | ≤ VF |
| VMO/MMO (max operating, turbine/transport) | 25.1505 (Part 23: Reference 1 p47) | ≤ VC/MC |

So VC can sit above VMO: the design cruise speed may exceed the operating limit, and the
structure is then substantiated for speeds the pilot may never use. In practice the
applicant usually chooses VMO = VC (and MMO = MC), which is why the two are the same
number on most airplanes and why the preliminary ladder seeds `VMO = VC, MMO = MC`. A
target VMO below VC is always available operationally; a target VMO above VC is
infeasible without raising the design speed.

The ladder derives the preliminary placards those limits imply. It is display and
validation only: it never changes a design speed or a load (14 CFR 23.1505, 23.1511;
Reference 1 p47):

```
VNE = 0.9·VD                     never-exceed            (23.1505(a), recip)
VNO = min(VC, 0.89·VNE)          max structural cruise   (23.1505(b), recip)
MNE = 0.9·MD                     never-exceed Mach       (Ref 1 p47)
VFE = VF                         flap extended           (23.1511)
VMO = VC,  MMO = MC              turbine max operating   (Ref 1 p47)
```

Reciprocating, naturally aspirated airplanes carry the yellow arc VC to VNE; turbine (or
23.335(b)(4)) airplanes have no yellow arc, and VMO/MMO ≤ VC/MC govern
(`speeds.no_yellow_arc`). When the user supplies operational targets the ladder is
inverted into required design minima and infeasible targets are flagged:

```
target VNE ⇒ VD ≥ VNE/0.9          target VMO ⇒ VC ≥ VMO
target VNO ⇒ VC ≥ VNO and VD ≥ VNO/0.89/0.9
target MMO ⇒ MD ≥ MMO + margin     target VFE ⇒ VF ≥ VFE
```

where `margin` comes from `resolve_mach_margin`, so the ladder and the dive-speed
resolution cannot disagree about one project's margin. The implied margin `MD − MC` is
reported on both dive-speed routes; on the speed-ratio route it is the margin the
`1.25·VC` floor happened to produce, which a transport concept needs to see even though
nothing checked it.

### The V-n envelope and its balance (FLTLOADS; FAR 23.333, 23.341)

Code: `modules.flight_envelope.build_envelope`

![Representative V-n envelope](figures/vn_envelope.svg)

*(Illustrative shape and numbers: the schematic is drawn from the equations, not from
Appendix A.)*

The design speeds bound the flight envelope of 23.333: the maneuver diagram (the stall
line up to `n` at VA, the `n` ceiling across to VD, the negative boundary through `n_neg`
at VC) overlaid with the 23.341 gust lines from `n = 1` at V = 0. FLTLOADS (Reference 1
Ch 8) balances the airplane at every corner: at each point it finds the angle of attack
producing the required load factor and the horizontal-tail load that zeroes the pitching
moment about the CG. Wing forces relative to the wind, rotated into the airplane
reference:

```
L = CL·q·S,  D = CD·q·S,  M = CM·q·S·MAC
LZ = L·cos(α) + D·sin(α),  DX = D·cos(α) − L·sin(α)
```

and the balancing tail load takes moments about the CG (Ch 8 "Equations"):

```
LT = [MM + LZ·(Xcg − Xw) − DX·(Zcg − Zw)] / (XT − Xcg)
NZ = (LZ + LT) / W
```

where `Xw`, `Zw` are the station and waterline of 25 % wing MAC and `XT` the tail centre
of pressure. The angle of attack is iterated until `NZ` is within ±0.005 of the required
load factor (FLTLOADS.BAS line 4130; `constants.NZ_BALANCE_TOL`); for stall-line
conditions the dynamic pressure is then iterated until `CL` equals the Mach-adjusted
stall `CL`. The maneuver and gust corner set per category follows FLTLOADS.BAS lines 1000
to 1594 (cruise configuration). (Module description of
`sloads/modules/flight_envelope.py`; FLTLOADS.BAS, Appendix C p421 to p428.)

#### The airplane-less-tail coefficients

Code: `aero_curves.lift_cl`, `aero_curves.drag_cd`, `aero_curves.moment_cm`, `aero_curves.stall_limits`

The balance takes the airplane-less-tail coefficients as polynomials in the angle of
attack `α` (deg), entered as input (FLTLOADS.BAS subroutine 3900; Reference 1 Ch 7 and
Ch 8):

```
CL = C0 + (C1·α + C2·α² + C3·α³ + C4·α⁴) · G/Gmn
CD = D0 + D1·CL + D2·CL² + D3·CL³ + D4·CL⁴
CM = M0 + (M1·α + M2·α² + M3·α³ + M4·α⁴) · G/Gmn
```

with the Glauert factor `G = 1/sqrt(1 − M²)` at the point's local Mach and `Gmn` the same
at the reference Mach `Mn` at which the coefficients were obtained, so the as-entered
curve is the `G/Gmn = 1` curve. `sloads/aero_curves.py` is the single evaluator: the
balance imports these functions, so the plotted Aerodynamic Data curves and the balance
evaluate one polynomial. The stall `CL` the balance clamps to is the entered stall `CL`
scaled by `clmax_curve(M)/clmax_curve(Mn)`, a least-squares fit to the CLmax-against-Mach
curve of an AR-6 23016/23009 wing (Ch 8); `stall_limits` returns that pair (positive,
negative) for a point.

#### Gust load factors

Code: `constants.gust_alleviation_factor`, `constants.gust_ude_fps`, `modules.flight_envelope.gust_at_vf`

The gust load factor is 23.341's (FLTLOADS subroutine 4864):

```
μ  = 2(W/S) / (ρ·(MAC/12)·a·g),     Kg = 0.88·μ / (5.3 + μ)
NZ = 1 + NG·Kg·Ude·V·a / (498·W/S)
```

with `a` the wing lift-curve slope (C1, Glauert-corrected) and `NG = ±1`. The numbers
0.88, 5.3 and 498 are regulatory and have one owner in `sloads/constants.py`. The derived
gust velocity `Ude` (`gust_ude_fps`, 23.333(c)) is 50 fps at VC and 25 fps at VD, each
tapering linearly above 20,000 ft to half at 50,000 ft, and 25 fps at VF; it is floored
at zero above 80,000 ft. FLTLOADS, the V-n diagram's gust lines, SELECT's lateral gust and
the T-tail induced moment all read this one owner.

`gust_at_vf` is the flaps-extended gust load factor the envelope itself computes at its
`GUST VF` corner: the maximum positive one over the flaps-down configurations and the
flight CG cases, flaps at sea level only (FLTLOADS.BAS line 3000). FLAPLOAD's gust factor
derives from it when left blank, so the flap loads and the envelope use one number. It
returns `None` when the envelope cannot answer (no flaps-down coefficient set, no
sea-level altitude, or inputs the balance needs missing), and the flap module's blank
field then stays 0.

## Assumptions and limitations

- **The airplane is rigid** and balanced quasi-statically at discrete points. No dynamic
  pitch overshoot is modelled at the envelope stage; the checked maneuver conditions of
  23.423 add the prescribed increments ([chapter 5](ch05_empennage_loads.md)).
- **The aero input is the airplane-less-tail polynomial fit.** The balance is only as good
  as the entered coefficients, and the compressibility correction is Glauert's applied
  relative to the coefficients' reference Mach.
- **The stall-line CL varies with Mach** by a fit to an AR-6 23016/23009 wing's
  CLmax-against-Mach curve (Ch 8): a calibration inherited from the manual, adequate for
  GA sections and unexamined outside them.
- **The tail centre of pressure** is assumed at about 5 % tail MAC flaps up and 25 %
  flaps down (the Ch 8 "Assumption"). SELECT later refines the chordwise split
  rationally, and the balancing loads inherit whatever error remains.
- **Gust load factors use the 23.341 discrete-gust formula.** There is no Part 25 gust
  pack (no `U_ref` schedule, no continuous turbulence); the gap and its plan are
  [`../30_future/04_far25_gap_analysis.md`](../30_future/04_far25_gap_analysis.md).
- **The gust cases reuse the maneuver spanwise shape**, inside the Schrenk method's own
  uncertainty band by construction ([`00_theory_sources.md`](00_theory_sources.md)
  §Base-method uncertainty).
- **The atmosphere's constant.** MACHLIM.BAS and STRSPEED.BAS use `a = 29.02·√(T + 459.4)`;
  the shared atmosphere uses 29.02436, about 0.01 %, inside the ±0.1 % oracle tolerance.
- **The Mach-margin route is available in concept category `C` only**, so the
  Appendix A-locked FAR 23 path is untouched. 23.335(b)(4) would also permit it for N, U
  and A; sloads does not extend it there.
- **The Mach-margin route is not a sufficiency demonstration.** 25.335(b) requires the
  greater of the (b)(1) upset-criterion speed increase (7.5° / 20 s / 1.5 g) and the
  (b)(2) Mach margin. Only the Mach term is evaluated; the upset term is not implemented,
  and every margin-route output says so.
- **The Part 25 text of 25.1505 is not captured verbatim** in `reference/`; the Part 23
  ladder capture is `reference/14CFR_operating_limitations.md`.

### Part 25 implementation gaps

| Requirement | Status |
|---|---|
| 25.335(d) VB formula (Pratt `Kg` on `U_ref`) | Not implemented: the transport gust pack owns `U_ref`; `vb_kt` is an input |
| 25.335(a)(2) `VC ≥ VB + 1.32·U_ref` | Ordering check only; the `U_ref` term is not evaluated |
| 25.335(b)(1) upset-criterion speed increase | Not implemented; every margin-route output states it |
| Margin route for FAR 23 categories N/U/A (23.335(b)(4)) | Restricted to concept `C` |
| Full Part 25 catalog (gust loads, MZFW cases, …) | [`../30_future/04_far25_gap_analysis.md`](../30_future/04_far25_gap_analysis.md) |

### Approved corrections and scope

Two entries of [`02_approved_corrections.md`](02_approved_corrections.md) bear on this
chapter. *Truncated `.BAS` constants go exact*: dynamic pressure uses the exact divisor
295.237 in place of the listings' 295 (−0.08 % in q, uniformly), which is why VA and VF
read 121.34 and 105.53 against the printed 121.3 and 105.5. *MACHLIM flutter-clearance
MFC / V(FC)* (under *Withdrawn from scope*): the printed MFC is not produced.

## Worked example

Appendix A's six-place single, `ga6_normal`: category N, 3,400 lb design weight, wing
area 184.157 ft² (the planform's polygon area; the manual's hand figure is
`2·13257/144 = 184.125`), `VH` 190 kt, chosen VC 170 and VD 212.5 kt, shoulder altitude
12,000 ft, maximum operating altitude 18,000 ft in 1,000 ft steps.

**Load factors and design speeds.** `W/S = 18.46`, so `n = 2.1 + 24000/13400 = 3.891`,
capped at 3.8, and `n_neg = −0.4·3.8 = −1.52`. `Kc = 33` (W/S below 20), so
`VC_min = 33·√18.46 = 141.79` kt; the chosen 170 is above it and governs. The chosen
212.5 clears both dive floors. `VA = VS·√n = 121.34` and `VF = 105.53` (1.4·VS governs
over 1.8·VSF). Appendix A p159 prints VA 121.3, VC 170, VD 212.5, VF 105.5, n +3.8 and
−1.52: VA and VF differ by the exact dynamic-pressure divisor above, inside ±0.1 %. At
12,000 ft `a = 632.98` kt and `σ = 0.69291`, so MC = 0.3226 and MD = 0.4033; p159 prints
them to three places, 0.323 and 0.403.

**No chosen speeds (p158).** With the chosen speeds cleared, VC falls to its minimum and
`Kd·VC_min = 1.40·141.79 = 198.51` kt governs VD over `1.25·VC_min = 177.24`. This is the
invariant the case must satisfy: VD equals its own minimum, and that minimum is the `Kd`
term. Appendix A p158 prints 198.53; the gap is the wing area (184.157 against 184.125).

**Mach lines (p160).** `MNE = 0.9·MD = 0.3630`. At the shoulder altitude `V(MC)` is VC
itself, 170.0 kt, which is the closure the line must satisfy (MC was formed from VC at
that altitude); at 18,000 ft it is 150.62 kt. Appendix A p160 prints MNE 0.3627 and
`V(MC)` 170.16 falling to 150.77: MACHLIM runs from the printed, rounded MC 0.323 and
MD 0.403 (0.9 × 0.403 = 0.3627) with `a = 29.02`, while sloads carries the unrounded
values. The gaps are inside ±0.1 %.

**The balanced envelope (p180).** At CG1, sea level, cruise configuration, `MAN A` flies
at VA, 121.34 kt, and balances to `NZ = 3.797` at `α = 12.75°` with a balancing tail load
of 494 lb; `GUST +C` at VC balances to `NZ = 3.968`. Each `NZ` is within the balance's
±0.005 band of its target (3.8 for `MAN A`). Appendix A p180 prints V 121.3, NZ +3.80,
α 12.75 and LT +493 for `MAN A`, and NZ +3.96 for `GUST +C`: the tail-load gap is inside
the band's `0.005·W` (17 lb on this airplane), the gust factor's inside the band plus the
print's half digit. The flaps-extended gust factor the flap module inherits is 2.3007; the
envelope's own `GUST VF` point at CG4 balances to 2.3041, within the band of it.

```check
from sloads.modules.structural_speeds import design_speed_values
import dataclasses
p = example("ga6_normal")
ds = design_speed_values(p, p.speeds)
ds.n  ->  3.8
ds.nneg  ->  -1.52
ds.ws  ->  18.46
ds.vc_min  ->  141.79
ds.va  ->  121.34
ds.vc  ->  170
ds.vd  ->  212.5
ds.vf  ->  105.53
ds.speed_of_sound_kt  ->  632.98
ds.sigma  ->  0.69291
ds.mc  ->  0.3226
ds.md  ->  0.4033
free = design_speed_values(p, dataclasses.replace(p.speeds, chosen_vc=None, chosen_vd=None))
free.vd  ->  198.51
free.vd_min  ->  198.51
free.vd_ratio_floor  ->  177.24
shown("ga6_normal", "mach_limit", "never_exceed_mach_mne")  ->  0.3630
shown("ga6_normal", "mach_limit", "v_mc", condition="12000 ft")  ->  170.0
shown("ga6_normal", "mach_limit", "v_mc", condition="18000 ft")  ->  150.62
```

```check
from sloads.modules.flight_envelope import build_envelope, gust_at_vf
p = example("ga6_normal")
env = build_envelope(p)
pts = {(x.case, x.cg, x.altitude_ft): x for x in env.vn}
man_a = pts[(3, "CG1", 0.0)]
gust_c = pts[(10, "CG1", 0.0)]
man_a.v_eas_kt  ->  121.34
man_a.nz  ->  3.797
man_a.alpha_deg  ->  12.75
man_a.lt  ->  494
gust_c.nz  ->  3.968
gust_at_vf(p)  ->  2.3007
max(x.nz for x in env.vn if x.condition in ("GUST VF",))  ->  2.3041
```

## Validation

**STRSPEED and MACHLIM are oracle-locked** to Appendix A p158 to p160 at ±0.1 %: the load
factors, the design speeds with and without chosen speeds, MC and MD to the printed three
places, MNE and the Mach-limited lines at the shoulder and the maximum altitude. The tests
are `tests/test_structural_speeds.py` and `tests/test_mach_limit.py`; a guard there holds
that no flutter-clearance quantity is produced. The Mach-margin route and the placard
ladder have no oracle: they are held by stated invariants (the speed-ratio route
reproduces the FAR 23 speeds on every shipped example; the margin-route vectors on the
regional-jet fixture) and by the placard check on `ga6_normal`.

**FLTLOADS is oracle-locked** to Appendix A's printed "V-n Data" (p179 to p180): the
corner speeds, load factors, angles of attack and balancing tail loads, each at a
tolerance derived from the print resolution and the balance's own band, in
`tests/test_flight_envelope.py`. The coefficient curves carry a closure
(`sloads/aero_curves.py`): the CL recovered from each balanced point's dimensional output
equals the polynomial, and no point sits above its Mach-adjusted stall CL by more than the
solver band.

The per-module status is [`VALIDATION.md`](VALIDATION.md) and
[`../60_guide/SCORECARD.md`](../60_guide/SCORECARD.md); the module rows of
[`00_theory_sources.md`](00_theory_sources.md#oracle-status) hold the detail. What the
chapter said of its own history is in the
[record](../90_record/68_ch03_airspeeds_envelope_record.md).

## Sources

- Reference 1 ([MCMASTER-1996]) Ch 6 (speeds, Kc and Kd schedules, atmosphere) and Ch 8
  (the envelope balance, the CLmax-Mach fit, the tail-centre-of-pressure assumption);
  Ch 7 (the airplane-less-tail coefficients); p47 (the VMO/MMO ladder); Appendix A p158,
  p159, p160 (STRSPEED and MACHLIM oracles) and p179 to p180 ("V-n Data", the FLTLOADS
  oracle); Appendix C STRSPEED.BAS (lines 380, 390), MACHLIM.BAS (p393 to p394) and
  FLTLOADS.BAS (p421 to p428; subroutines 3900 and 4864; lines 1000 to 1594, 3000, 4130).
- User's Guide p7-5 (the CLmax-to-stall-speed path).
- 14 CFR 23.333, 23.333(c), 23.335(a), (b), (b)(4)(ii), (b)(4)(iii), (c), 23.337, 23.341,
  23.345(b), 23.423, 23.1505(a), (b), 23.1511, 23.629; 25.253, 25.335(a)(2), (b), (b)(1),
  (b)(2), (d), (d)(2)(ii), 25.341(a)(5)(i), 25.1505; Amdt. 25-91; AC 25.335-1A.
- Regulation captures: `reference/14CFR_25_335_design_airspeeds.md` (captured
  2026-08-08); `reference/14CFR_MC_MD_speed_margin.md` (23.335(b)(4) and 25.335(b)(2)
  margin text, the 0.05/0.07 history, AC 25.335-1A practice; captured 2026-07-20);
  `reference/14CFR_operating_limitations.md` (23.1505, 23.1511 and Reference 1 p47;
  captured 2026-07-20).
- [`02_approved_corrections.md`](02_approved_corrections.md): *Truncated `.BAS` constants
  go exact* (#26); *MACHLIM flutter-clearance MFC / V(FC)*, withdrawn from scope (#79).
- Decisions: the ±0.1 % oracle tolerance is Decision 3; CLmax as the single stall source
  is M1-1b; the Kc/Kd clamp at W/S = 100 is M1-6; the dive-speed routes, the margin
  policy and MC/MD from `design_speed_values` alone are F25-2 (F25-2-a restricts the
  margin route to category `C`, decision D-1 of the F25-2 plan); the placard ladder is
  M2-10; the gust cases' spanwise shape is D-31; the `VB`/`U_ref` work is F25-1; the
  single gust-velocity owner is #328; `gust_at_vf` is design note 36 OV-6 (C210-39).
  Resolved decisions: [`03_resolved_decisions.md`](../25_notes/03_resolved_decisions.md).
- Axes, signs, units and the LIMIT contract: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md).

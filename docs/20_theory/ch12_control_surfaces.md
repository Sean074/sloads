# Chapter 12 — Control-Surface Loads: Ailerons, Flaps and Tabs

## Scope

The loads on the wing's control surfaces and on every trim tab, each as its own delivered
case with a chordwise pressure profile: the deflected-aileron load of 14 CFR 23.455
(AILERON, Reference 1 Ch 16), the flaps-extended flap load of 23.345 with its slipstream
(23.457(b)) and head-on gust (23.345(c)(1)) cases (FLAPLOAD, Ch 17), and the tab load at
full deflection (23.409, TABLOADS, Ch 18). Each is a closed-form program at the design
speeds of [chapter 3](ch03_airspeeds_envelope.md); none passes through SELECT or reads the
V-n matrix.

The elevator and rudder loads are not here: they are SELECT's tail conditions, with the
control-effectiveness charts they share with the one-engine-out transient, in
[chapter 5](ch05_empennage_loads.md). The aileron's effect on the wing (the rolling
conditions of 23.349, the aileron torsion) is [chapter 4](ch04_wing_loads.md)'s.

Each case is a `ControlSurfaceLoadResult`: the load, the speed, the chordwise stations
(chord fraction, lb/in²) and its case identity in the surface's band (`W-` for the wing's
aileron and flap, the host surface's for a tab). All loads are LIMIT; the factor is stated
per case from the load type's row in the governing table and applied nowhere (chapter 2
§2.7).

## Method

Code: `modules.aileron.run`, `modules.flap.run`, `modules.tab.run`

Each module's `run` reports the condition or conditions its `build_*` function delivers,
from the same result records the export reads, so the reported and exported load and
factor are one number. Speeds come from STRSPEED (`Project.speeds`, the FAA User's Guide
Table 2.2 data flow); the geometry from each module's input slice, with areas derived from
the drawn surface where it is left blank (below). Dynamic pressure is `q = ½ρ₀V²` of the
equivalent airspeed, the listings' `V²/295` taken exact (approved correction for truncated
`.BAS` constants).

### The aileron load

Code: `modules.aileron.aileron_loads`

AILERON (AILERON.BAS lines 56–205, Appendix C p450; Reference 1 Ch 16 pp105–106). The
ailerons are sized for the *deflected* rolling conditions of 23.455(a)(2); the
symmetrical undeflected case is never critical (p105). The load uses the CAM 3.222(c)
simplified coefficient:

```
SA     = SAFWD + SAAFT                    aileron area, fwd + aft of the hinge line, sq ft
LAIL   = CL_ail · q · SA,   CL_ail = 0.04 · DEFL     (DEFL in degrees)
```

at the deflection schedule of 23.455(a)(2) and CAM 3.222(b)(3):

```
at VA:  DEFL
at VC:  (VA/VC) · DEFL
at VD:  ½ · (VA/VD) · DEFL
```

for the down throw and the up throw (applied as a negative deflection). The largest down
load and the largest (most negative) up load govern, each with the speed it occurs at. The
same schedule is what the 23.349(b) steady roll reads (chapter 4).

The chordwise pressure is constant from the leading edge to the hinge line and tapers to
zero at the trailing edge, so the forward pressure is

```
W   = LAIL / (SAFWD + ½ SAAFT)     lb/ft²;    psi = W / 144
```

on stations at chord fractions 0, `SAFWD/SA` (the hinge) and 1.

**Areas.** `SAFWD` and `SAAFT` are the typed values; a blank one derives from the drawn
`aileron` surface when it carries a hinge line, through the one control-area integrator the
elevator's hinge areas use. A typed value governs and is warned apart from the drawn one
past 1 %. With no hinge line a blank half stays zero, which `aileron_loads` refuses.

### The flap load

Code: `modules.flap.flap_loads`

FLAPLOAD (FLAPLOAD.BAS, Appendix C pp452–454; Reference 1 Ch 17 pp109–110). The flaps are
sized for the critical flaps-extended condition of 23.345(a) and 23.457(a). The flap section
lift is the wing-angle-of-attack part plus the deflection part, both from Abbott & von
Doenhoff Fig 98:

```
E    = flap chord / wing chord
D1   = −2.6 E + 2.6                 dCL_f/dδ, per radian
D2   =  0.59 E + 0.08               dCL_f/dCL_w
CL_f = D1 · δ_rad + D2 · CL_w,      CL_w = n · W / (q · S_W)
LF   = CL_f · q · S_F               S_F the flap area of one side
```

evaluated for four conditions, the largest taken (23.345(a)):

| Condition | V | n |
|---|---|---|
| 1 g stall | VSF | 1 |
| 2 g stall | √2 · VSF | 2 |
| 2 g at VF | VF | 2 |
| gust at VF | VF | NG |

The chordwise distribution tapers from the leading edge to half that pressure at the
trailing edge, so `LE psi = LF / 0.75 / S_F / 144` and `TE psi = LE/2`.

**Two amplifications, each a delivered case.**

- **Head-on gust** (23.345(c)(1)): the critical load raised by
  `((VF_fps + 25)/VF_fps)²`. The delivered case is the larger of the critical load and the
  gust-combined one.
- **Slipstream** (23.457(b)), when the airplane supplies a propeller power and diameter.
  FLAPLOAD.BAS subroutine 500 finds, by momentum theory, the fully developed slipstream
  velocity `U1` that absorbs 0.85 of the engine's power, stepping `U1` by 0.5 ft/s until

  ```
  A_prop · ρ · (U1 − V_F)(U1 + V_F)² / (4 · 550) ≥ 0.85 · MAXHP
  ```

  contracts the disc area to the flap, `A1 = A_prop · U/U1` with `U = (V_F + U1)/2`, adds
  the nacelle frontal area `AF`, and places the band at `BL_eng ± RTOT`,
  `RTOT = √(4(A1 + AF)/π)/2`. The factor is `(V_ss/VF)²`, a ratio of dynamic pressures at
  VF, so it scales only the VF conditions: the slipstream case is
  `factor × max(LF 2 g at VF, LF gust at VF)`. A search that reaches its bound without
  absorbing the power refuses, by name.

The gust and the slipstream are independent worst cases (a head-on gust; full take-off
power at VF), so they are delivered side by side and never multiplied. FLAPLOAD.BAS printed
both factors and left their application to the designer.

**Inputs.** VS, VSF, VF and the design weight come from STRSPEED, the wing area from the
wing geometry, the power from the first engine: **take-off power**, as 23.457(b) sizes the
slipstream on it (Reference 1 p109), the maximum continuous power only when take-off power
is unset. `NG` is the typed flaps-extended gust factor, else the flight envelope's own
`GUST VF` corner factor; where neither exists it is 0 and the gust condition is not
critical, which the result states and validation warns. `S_F` is typed, else the drawn
`flap` surface's one-side area; a typed value governs and is warned apart past 1 %. `E` is
entered.

### The tab load

Code: `modules.tab.tab_load`

TABLOADS (TABLOADS.BAS lines 250–330, Appendix C pp490–491; Reference 1 Ch 18 pp113–114).
A tab is designed for full deflection at VC, taken at the shoulder point (the highest
equivalent airspeed and Mach), with the tab lift slope from NACA TN 353 and Abbott & von
Doenhoff Fig 98:

```
E    = MACTAB / CAIRFOIL                   tab chord over the host aerofoil's chord
M    = 0.0446 · (1 − E)                    per degree
LTAB = M · δ_tab · q · STAB / 144          STAB in sq in, q at VC
```

The chordwise distribution is a trapezoid with the leading-edge loading twice the
trailing edge's (CAM 3.224-1(b)):

```
W = LTAB / 1.5 / STAB,      LE = 2W,      TE = W      (lb/in²)
```

Each tab is one `TabSpec` of the `tab_loads` slice on a named host surface (`wing`, `htail`
or `vtail`), which picks its case-ID band and component; a tab on an unknown surface is
refused by name. VC is STRSPEED's, so an entered VC below the minimum is raised to it as in
every other module; with no VC the module refuses.

## Assumptions and limitations

- **The aileron coefficient is CAM 3.222(c)'s simplified `0.04 · DEFL`**, not a section or
  planform analysis of the aileron; the deflection schedule is the regulation's.
- **The flap section lift is one chart** (Abbott & von Doenhoff Fig 98) in the flap chord
  ratio `E`, which is entered, not derived from the drawn flap: the drawn polylines do not
  carry the chord `E` is a fraction of.
- **The slipstream factor is applied over the whole flap**, not over the band alone: the
  control-surface case carries chord fractions and no spanwise dimension, so the band's
  butt lines are reported beside it. That is conservative for the flap and its
  attachments, and stated.
- **The slipstream is the first engine's**, one band at its butt line; an airplane with
  several propellers ahead of the flap has one band reported.
- **The tab load neglects the lift due to the host surface's lift coefficient**; the tab to
  aerofoil chord ratio is small (about 0.12, Reference 1 Ch 18).
- **Each chordwise profile integrates to its load** by construction; none is a pressure
  solution.

## Worked example

Appendix A's six-place single, `ga6_normal`.

**Aileron** (Appendix A p200): 15° down and 10° up, `SAFWD = 1.3`, `SAAFT = 5.188` sq ft.
Both throws govern at VC, 170 kt: with the deflection falling as `VA/V` and `q` rising as
`V²`, the load at VC is `VC/VA` times the load at VA, and at VD only `½ VD/VA` times it,
smaller whenever `VD < 2 VC`. The down load is 271.99 lb and the up −181.32 lb, with
forward-of-hinge pressures 0.4851 and −0.3234 lb/in². The page prints 271.44 and −180.96,
0.484 and −0.323: it was run with VA entered as 121 kt, where `ga6_normal` computes
121.34 kt (+0.28 %). On the page's own speeds (121/170/213) `aileron_loads` gives 271.22 and
−180.81, the page's less the 0.08 % by which the listing's `V²/295` overstates `q`. The
invariant: `W · (SAFWD + ½ SAAFT)` returns the load.

```check
from sloads.modules.aileron import aileron_loads, build_aileron
down, up = build_aileron(example("ga6_normal"))
down.v_kt  ->  170
down.load_lb  ->  271.99
up.load_lb  ->  -181.32
down.stations[0].psi  ->  0.4851
up.stations[0].psi  ->  -0.3234
down.stations[0].psi * 144 * (1.3 + 0.5 * 5.188)  ->  271.99
page = aileron_loads(121.0, 170.0, 213.0, 15.0, 10.0, 1.3, 5.188)
page.down_load_lb  ->  271.22
page.up_load_lb  ->  -180.81
```

**Flap** (Appendix A p201): 40° of flap at `E = 0.27`, 10.7 sq ft a side, `NG = 1.9`, at
the design weight of 3,400 lb. The four flap lift coefficients are 1.7045, 1.7045, 1.5593
and 1.5476, the page's 1.7046, 1.7046, 1.5593, 1.5476; the two stall conditions share a
coefficient because the wing's `CL` is the same at `√2·VSF` and 2 g, so the 2 g stall load
is exactly twice the 1 g's. The loads are 212.4, 424.7, 629.4 and 624.7 lb (printed 212,
424, 629, 624); 2 g at VF governs at 629.4 lb with a leading-edge pressure of 0.5446
lb/in² (printed 0.545). The head-on gust factor is 1.3004 (1.301), so the delivered
gust-combined case is 818.5 lb against the page's 819: each gap is the listing's `V²/295`
and its 1.15 mph knot.

```check
from sloads.modules.flap import _compute, build_flap
r = _compute(example("ga6_normal"))
r.clf[0]  ->  1.7045
r.clf[1]  ->  1.7045
r.clf[2]  ->  1.5593
r.clf[3]  ->  1.5476
r.lf[1] / r.lf[0]  ->  2.0000
r.critical_lf_lb  ->  629.4
r.le_pressure_psi  ->  0.5446
r.gust_factor  ->  1.3004
build_flap(example("ga6_normal"))[0].load_lb  ->  818.5
```

The slipstream needs the page's own propeller (250 hp, an 85 in disc at butt line 68 in,
8.2 sq ft of nacelle), which `ga6_normal`'s engine record does not carry. On those inputs
`flap_loads` gives a slipstream of 125.01 kt over butt lines 22.82 to 113.18 in and a
factor of 1.4047, where the page prints 125.1, 22.828 to 113.172 and 1.407 (the listing's
knot is 1.15 mph, 0.07 % short, squared). The delivered slipstream case is that factor on
the VF condition, 883.4 lb; Appendix A prints the factor and leaves the product to the
designer, so no printed number exists for it.

```check
from sloads.modules.flap import flap_loads
s = flap_loads(vs=62.2, vsf=58.6, vf=105.48, weight=3400.0, ng=1.9, sf=10.7, sw=184.125, delta_deg=40.0, e=0.27, maxhp=250.0, pdia_in=85.0, blprop=68.0, af_sqft=8.2)
s.slipstream_velocity_kt  ->  125.01
s.slipstream_bl_inboard  ->  22.82
s.slipstream_bl_outboard  ->  113.18
s.slipstream_factor  ->  1.4047
s.slipstream_load_lb  ->  883.4
```

**Tab** (Appendix A p202): the h-tail tab, 7.478 in of tab chord on a 42.166 in aerofoil,
226 sq in, 15° at VC = 170 kt. `E` is 0.17735, the page's; the load is 84.55 lb against the
printed 84.62, and the pressures 0.4988 and 0.2494 lb/in² against 0.4992 and 0.2496, the
0.08 % of `V²/295`. The invariant: the leading edge carries twice the trailing edge.

```check
from sloads.modules.tab import build_tabs, tab_load
t = build_tabs(example("ga6_normal"))[0]
t.v_kt  ->  170
t.load_lb  ->  84.55
t.stations[0].psi  ->  0.4988
t.stations[1].psi  ->  0.2494
tab_load(170.0, 7.478, 226.0, 42.166, 15.0).chord_ratio  ->  0.17735
```

## Validation

**All three are oracle-locked** to Appendix A at ±0.1 %: the aileron to p200
(`tests/test_aileron.py`), the flap to p201 (`tests/test_flap.py`), the tab to p202
(`tests/test_tab.py`), each on the page's own inputs. Where the page rounds a figure the
tolerance cannot hold, the test replays the listing with its own constants (`V²/295`, the
1.15 mph knot, `DELTA/57.3`), reproduces the printed digits, and states each gap by name.

**Closures beside the oracle.** Every module's chordwise profile integrates back to its
load (rel 1e-9). The flap's delivered slipstream case has no printed number, so it is gated
by the stated closure: it equals the factor times the VF condition exactly, and it is not
the product with the gust case. Each module's delivered records and its reported
conditions state the same load, case identity and factor.

The oracle, closure and consistency counts are in [SCORECARD](../60_guide/SCORECARD.md) and
[VALIDATION](VALIDATION.md).

## Sources

- Reference 1 ([MCMASTER-1996]) Ch 16 pp105–106 (AILERON), Ch 17 pp109–110 (FLAPLOAD),
  Ch 18 pp113–114 (TABLOADS); Appendix A p200, p201 and p202 (the oracles); Appendix C p450
  (AILERON.BAS), pp452–454 (FLAPLOAD.BAS), pp490–491 (TABLOADS.BAS).
- 14 CFR 23.345(a), (c)(1); 23.349(b); 23.409; 23.455(a)(2); 23.457(a), (b). CAM 3.222(b)(3),
  (c); CAM 3.224-1(b).
- Abbott & von Doenhoff, *Theory of Wing Sections*, Fig 98; NACA TN 353.
- FAA User's Guide, Table 2.2 (the data flow into each module).
- [`02_approved_corrections.md`](02_approved_corrections.md): truncated `.BAS` constants go
  exact (#26).
- Decisions: the slipstream and gust cases delivered side by side (#85); the slipstream
  search's refusal at its bound (#33); take-off power for 23.457(b); `NG` derived from the
  envelope (note 36 OV-6, #97) and its stated fallback (#361); the areas derived from the
  drawn surfaces (design note 69 D-69.6 to D-69.9, note 39 OV-1); one condition per aileron
  throw (#526); a tab's host surface refused by name (#98); the tab's VC from STRSPEED
  (#522); the reported and exported factor one number (defect M4-13).

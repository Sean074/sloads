# Chapter 4 — Wing Loads: Selection, Distribution, and the Roll Cases

## Scope

The wing's critical flight conditions and their spanwise distributed loads: the planform
geometry every surface is integrated from (WINGGEOM, Reference 1 Ch 5), the Schrenk span
load and its distribution along the quarter chord (AIRLOADS, Ch 7 and Ch 12; the swept and
high-Mach branch AIRLOAD4, Ch 12), the critical-condition search (SELECT, Ch 9), the
spanwise inertia (WINGINER, Ch 13) and the net shear, bending and torsion tables at the
loads reference axis (NETLOADS, Ch 14). Regulations: 14 CFR 23.301(b) (air and inertia in
equilibrium), 23.333 (flight envelope), 23.337 and 23.341 (the factors behind the
envelope, [chapter 3](ch03_airspeeds_envelope.md)), 23.345(a) (flaps extended) and 23.349
(rolling conditions). All loads are limit loads.

### The wing conditions: SELECT prunes before analysis

The wing (and the fuselage, [chapter 6](ch06_body_loads.md)) is the family that **prunes
before analysis**. SELECT reads the balanced V-n matrix of chapter 3 and searches it for the
governing condition of each criterion (SELECT.BAS subroutine 3000):

| Case | Criterion over the matrix | FAR basis |
|---|---|---|
| `PHAA` | largest resultant `√(LZW² + DX²)` among the positive stall-line / VA manoeuvre points | 23.333(b) |
| `PLAA` | largest resultant among the VD manoeuvre / VD gust points | 23.333(b) |
| `PMAA` | largest `LZW` among the VC manoeuvre / +VC gust points | 23.333(b)/(c) |
| `NMAA` | largest resultant among the negative VC manoeuvre / −VC gust points (narrowed from the `.BAS`'s five negative labels) | 23.333(b)/(c) |
| `ACRL` | largest `LZW` among the accelerated-roll points | 23.349(a) |
| `TORS` | steady-roll condition with the most negative aileron-induced torsion proxy, aileron deflection per CAM 3.222 | 23.349(b) |
| `NHAA` | largest resultant among the negative stall-line points (STALL −N, STALL −1G), above the `.BAS` | 23.333(b)/(c), 23.337(b) |
| `NLAA` | largest resultant among the negative VD manoeuvre / −VD gust points, above the `.BAS` | 23.333(b)/(c) |
| `PNZ` | the largest load factor over every positive-family point, tie-break largest resultant: the point that sizes the wing-mounted masses, whatever weight it occurs at | 23.337(a), 23.341 |
| `NNZ` | the most negative load factor over every negative-family point, tie-break largest resultant | 23.337(b), 23.341 |

A negative slot (`NHAA`/`NMAA`/`NLAA`/`NNZ`) admits a point only when the **wing's** lift
is negative (`LZW < 0`), and `PNZ` only when it is positive: the slot is a wing selector,
and a point with `nz < 0` but `LZW > 0` (the tail-heavy corner of a negative gust) loads the
wing upward and belongs to no down-load slot. A slot with no eligible point is **empty**,
and a `PNZ`/`NNZ` point another slot already delivers is not delivered twice: one physical
condition, one id. The four slots above the `.BAS` are the concept-mode superset rule; the
six Appendix A picks are the same points on the same figures.

Each slot is then assessed at every flight mass state and delivered at the one whose net
root bending is the extreme (§"Selecting the critical wing conditions" below). With the
flaps in the landing position, four more slots are the extremes of the flaps-down envelope
(23.345(a)).

The selected set is the wing's case list: the conditions AIRLOADS re-evaluates for
distributed airloads and WINGINER and NETLOADS combine with inertia. Every wing case id
traces to one of these criteria. The empennage and ground families instead run **all** their
conditions and envelope after analysis ([chapter 5](ch05_empennage_loads.md) and
[chapter 8](ch08_ground_loads.md) state the same contrast from their side).

### The rolling conditions (14 CFR 23.349)

The two rolling slots, `ACRL` and `TORS`, are the wing's only unsymmetrical flight
conditions, and both are **constructed from a symmetric manoeuvre** rather than analysed as
a roll. The regulation says so itself. 14 CFR 23.349, *Rolling conditions* (as amended
through Amdt 23-48, 61 FR 5144, 1996):

> (a) *Unsymmetrical wing loads appropriate to the category. Unless the
> following values result in unrealistic loads, the rolling accelerations may
> be obtained by modifying the symmetrical flight conditions in §23.333(d) as
> follows:* (1) *For the acrobatic category, in conditions A and F, assume
> that 100 percent of the semispan wing airload acts on one side of the plane
> of symmetry and 60 percent of this load acts on the other side.* (2) *For
> normal, utility, and commuter categories, in Condition A, assume that 100
> percent of the semispan wing airload acts on one side of the airplane and
> 75 percent of this load acts on the other side.*
>
> (b) *The loads resulting from the aileron deflections and speeds specified
> in §23.455, in combination with an airplane load factor of at least two
> thirds of the positive maneuvering load factor used for design. Unless the
> following values result in unrealistic loads, the effect of aileron
> displacement on wing torsion may be accounted for by adding the following
> increment to the basic airfoil moment coefficient over the aileron portion
> of the span in the critical condition determined in §23.333(d):*
> Δcₘ = −0.01 δ, *δ the down aileron deflection in degrees.*

## Method

Code: `modules.wing_geometry.run`, `modules.airloads.run`, `modules.select.run`, `modules.wing_inertia.run`, `modules.net_loads.run`

Five registered modules run in the order of the manual's programs. WINGGEOM integrates every
planform; AIRLOADS reports each lifting surface's Schrenk distribution at its entered
`target_cl`; SELECT searches the V-n matrix for the critical conditions (the wing's, and
those of the tails and the fuselage, which chapters 5 and 6 explain); WINGINER reports each
wing case's root inertia loads; NETLOADS reports each wing case's net root loads, with the
torsion stated about the 25 % chord and, where the surface's loads reference axis differs,
about that axis too. Each subsection below is one function.

### The planform geometry (WINGGEOM)

Code: `modules.wing_geometry.geometry_properties`

WINGGEOM computes area, mean aerodynamic (geometric) chord, the butt line and station of the
MAC leading edge, aspect ratio and span for every aerodynamic surface: wing, tails,
ailerons, flaps, elevators, rudders and tabs (Reference 1 Ch 5 p31-32; WINGGEOM.BAS lines
510-940, Appendix C pp. 387-389, its element properties lines 670-850 on p. 388;
AIRLOAD4.BAS's geometry subroutine, Appendix C pp. 409-410). The manual's sums over span strips
of width `dy`, chord `c = x_TE − x_LE` at mid-station `y`:

```
A      = Σ c·dy                       area on one side of the plane of symmetry
MAC    = Σ c²·dy / A                  mean aerodynamic (geometric) chord
YBAR   = Σ y·c·dy / A                 butt line of the MAC
XBAR   = Σ ((x_LE + x_TE)/2)·c·dy / A station of the mid-MAC
XLEMAC = XBAR − MAC/2                 station of the MAC leading edge
AR     = (2·Ytip)² / (2A)             symmetric surface, span 2·Ytip
       = (Ytip − Yroot)² / A          single-side surface, span Ytip − Yroot
```

The sums are evaluated **in closed form**, not strip by strip
([`02_approved_corrections.md`](02_approved_corrections.md) §WINGGEOM-strip-sum). Both edges are
piecewise linear, so the chord is linear between their breakpoints and each sum has an exact
value there: the strip sum's limit, without its discretisation error. The manual's strip
count is an input it never prints, so its figures carry each run's own discretisation. A
surface's `elements` does not enter this calculation; it is the spanwise **load-station**
count the distribution modules strip the span into. A control surface entered without its
own trailing edge integrates as the shape its parent's edge gives it. On a wing-mounted
engine layout the module also reports each engine's butt line and the local wing chord
there.

### The Schrenk span load (AIRLOADS)

Code: `modules.airloads.schrenk_distribution`

The spanwise lift is **Schrenk's** approximation (Reference 1 Ch 7 p46-47; accepted by the
CAA per CAM 04 App V): the mean of the planform-chord lift distribution and an elliptic
one, split after Peery into an **additive** part, the lift of the untwisted wing at a wing
`CL` of 1, and a **basic** part, the zero-net-lift redistribution the twist produces. Per
strip, mid-station `y`, chord `c`, width `dy`, over the surface's load stations:

```
S    = 2·Σ c·dy                          total wing area
B    = 2·Ytip                            span
Mo   = Σ mo·c·dy / (S/2)                 wing zero-twist lift-curve slope
(c·cl)_additive = ½·( mo·c/Mo + 4S/(π·B)·√(1 − (2y/B)²) )      at CL = 1
Awo  = Σ mo·c·ac·dy / Σ mo·c·dy          chord-weighted mean zero-lift angle
(c·cl)_basic    = (mo/2)·(ac − Awo)·c
c·cl = (c·cl)_additive·CL + (c·cl)_basic
```

`mo` is the section lift-curve slope per degree and `ac` the section zero-lift angle,
interpolated along the span from the twist table: the waterline-to-section-zero-lift angle,
nose-up positive in the sense of α, so washout enters negative at the tip. An empty twist
table is an untwisted wing with no basic lift. The wing lift-curve slope is
`M = mo/(1 + mo_rad/(π·AR)·(1 + τ))` (Peery eq 9.59), with the planform correction τ from
TAU.BAS (p407): quartic fits in taper ratio for the tip ratios 0, 0.1 and 0.2 (ANC(1)
*Spanwise Air Load Distribution*, 1938; TAU.BAS lines 7010-7110), interpolated linearly in
tip ratio, with τ = 0 for a fully rounded tip. An entered τ overrides the fit. A blank taper
or tip ratio is derived from the planform (the polyline tip-to-centreline chord ratio; the
tip-cap width over the semispan) before the fit runs.

**Flaps down** the method is the same, run on the wing's landing section data: a flap
moves `ac` over its own span, so its lift is in `Awo` and the basic distribution, and the
section `cm` and `CDO` are the deflected section's (Ch 7 p46-47, p49). A flaps-down V-n
point that lacks any of the landing tables is refused by name.

**The swept and high-Mach branch (AIRLOAD4).** Above 15° of quarter-chord sweep or a design
Mach of 0.4 (Reference 1 Ch 12 p91 and p93: "Mach >.4 or sweepback > 15 degrees") the
operating distribution is redistributed for sweepback after Pope and Haney (JAS Aug 1949
p505 Eq. 12.38; Pope, *Basic Wing and Airfoil Theory*, 1951), as AIRLOAD4.BAS applies it to
the **combined** operating load, twist included:

```
COL16 = c·kcl / (MAC·CL)
COL18 = (1 − 2y/b)·2·(1 − cos Λ)         Pope sweep term
COL19 = COL16 − COL18
COL20 = COL19 / CLCOL19                  renormalised to the operating CL
```

The port renormalises on the span-load integral `Σ c·cl·dy/(S/2)`, so the swept load
re-integrates to the operating `CL` exactly. At `CL = 0` the divide is 0/0, and the factor
is its limit, one over the `CL` of the swept unit load. The additive/basic split stays the
unswept decomposition. Compressibility is carried upstream by FLTLOADS' Glauert `CL`
(chapter 3), so high Mach alone leaves the span-load shape unchanged.

### The air-load distribution along the quarter chord

Code: `modules.airloads.air_load_distribution`

For one condition's wing `CL` and equivalent airspeed `V` (AIRLOADS.BAS subroutine 4500,
lines 4600-5060; Reference 1 Ch 12 p91), each strip carries:

```
kcl   = cl_basic + CL·cl_additive          operating section lift coefficient
α     = CL / M                             wing angle of attack, deg
an    = α − Awo                            ANRW2WL, wing reference to airplane datum
ai    = (α − Awo + ac) − kcl/mo            induced angle
cd    = kcl·ai/57.3 + CDO                  induced plus section profile drag
L     = kcl·c·dy·q/144,   D = cd·c·dy·q/144,   ML = cm·c²·dy·q/144
Fz    = L·cos an + D·sin an,   Fx = D·cos an − L·sin an
```

with `q` the dynamic pressure of `V`, `CDO` and `cm` interpolated from the section tables,
and the strip at the 25 % chord `x25 = x_LE + 0.25c` on the wing reference plane,
`z = WL_wrp + tan Γ·y`. On the AIRLOAD4 branch `kcl` is the swept, renormalised load at this
condition's own `CL`. Integrated tip to root, the station tables are:

```
Sz  = Σ Fz,   Mxx = Σ Sz·dy,   Tyy  = −Σ Sz·Δx25
Sx  = Σ Fx,   Mzz = Σ Sx·dy,   Tvyy =  Σ Sx·Δz
Trq = Σ ML,   Myy = Tyy + Tvyy + Trq
```

Each station also carries its strip's own pitching moment as the free moment of the applied
set: the strip's lift acts on the reference axis, so it is the only term a structural model
cannot regenerate from the geometry. The station-table conventions are those of
[chapter 2](ch02_conventions.md) §2.3.

`q` is sloads' one dynamic pressure, `½ρ₀V²`; the programs' `V²/295` is 0.08 % higher, which
is the whole of the gap between the delivered air loads and the printed ones
(§Worked example).

### Selecting the critical wing conditions (SELECT)

Code: `modules.select.select_wing`, `modules.wing_variants.wing_variant_table`

**The search.** The candidate pool is the entire balanced V-n matrix (one point per
condition, loading and altitude), filtered by condition label, and each slot of the table in
§Scope takes its extreme point (SELECT.BAS 2990-3540; Reference 1 Ch 9 p69). `LZW` is the
wing lift normal to the airplane reference, less tail, and `DX` the airplane drag, both read
off each V-n point. The resultant is `√(LZW² + DX²)`. Two ties are the balance's own
resolution: the FLTLOADS angle-of-attack iteration converges `nz` to 0.005, so two `nz`
within twice that are the same load factor (the `PNZ`/`NNZ` tie, broken on the resultant),
and two accelerated-roll points whose `LZW` differ by less than 0.5 % of the larger carry the
same lift, the tie broken on the net root `Mxx` the slot delivers at each. `TORS` ranks the
steady-roll points on the torsion proxy `(cm − 0.01·δ)·G·V²` (SELECT.BAS 3372-3465;
Reference 1 Ch 12 p93), `cm` the basic airfoil moment and δ the CAM 3.222 down-aileron
deflection of §"The rolling conditions" below; only a negative proxy is selected. These
whole-matrix results are the **air picks**, the conditions SELECT.BAS delivered.

**The variants.** The wing criteria are airload-side scalars, so they cannot see inertia
relief. Each slot is therefore assessed at **every** FLIGHT weight/CG case: the same
criterion applied within the points balanced at that case names the family's point there,
and that point is run at the case's own loading (its wing fuel and wing-mounted masses,
[chapter 10](ch10_mass_model.md)), air load by the subsections above and inertia by
WINGINER below. Every variant is an existing V-n point, so nothing is re-balanced. The slot
is delivered at the variant whose **signed** root `Mxx` is the extreme: largest for the
positive-lift slots (`PHAA`, `PLAA`, `PMAA`, `ACRL`, `TORS`, `PNZ`), most negative for the
negative ones. Root `Mxx` is the same about the 25 % chord and the loads reference axis, so
the comparison reads it directly. Three rules keep the delivered id honest:

- `TORS`, `PNZ` and `NNZ` keep their air pick whatever the mass state: their criterion is
  torsion or the load factor, and re-pointing them by bending would deliver a condition
  their id does not name. Their variants are still assessed and listed.
- A variant within 0.5 % of the air pick's root `Mxx` is a tie the air pick keeps: it is the
  balance's own noise, not a finding.
- The coincidence rule (a `PNZ`/`NNZ` point another slot delivers is not delivered twice)
  is applied once, to the set actually delivered, after the re-pointing.

A re-pointed condition says so in its note, naming both runs. On a wing-fuel airplane the
zero-fuel loading at the aft limit removes the relief and takes the up-bending slots from
the maximum-weight point (`baron_58`: seven of nine slots move to `mzfw aft`). On the
Appendix A airplane, whose fuel is in the fuselage, every slot's governing run is its air
pick. The cases a maximum zero-fuel weight seeds (`mzfw aft`, `mzfw fwd`, `full fuel aft`,
each with its loading) are what put the zero-fuel state in the matrix. The air picks stay
queryable (`select.air_picks`), and the report's §3.2 prints the full variant table with
the governing row marked. A project on which the wing analysis cannot run (no `wing_mass`,
wing geometry or aero surface) has an empty table with the reason stated, and SELECT then
delivers its air picks.

### The flaps-down wing conditions

Code: `modules.wing_variants.flaps_down_picks`

SELECT.BAS searches the wing flaps-up only. Where the matrix has flaps-down points and the
wing carries landing section data, four slots above the `.BAS` are each the extreme of their
own root load over every flaps-down point, each run at its own CG case's loading exactly as
a variant is (23.345(a)):

| Slot | Criterion |
|---|---|
| `FDUP` | largest net root `Mxx` |
| `FDDN` | smallest net root `Mxx` |
| `FDTN` | most nose-down net root torsion about the loads reference axis |
| `FDAF` | largest aft net root `Mzz` |

One point that wins two slots is one condition, under the first slot's id, and its note
names the later slot it also stands for. The slots are empty where the matrix has no
flaps-down point, the wing carries no landing section data, or the wing analysis cannot run.

### The rolling conditions

Code: `modules.rolling.complete_rolling_case`, `modules.rolling.steady_roll_deflection`, `modules.rolling.aileron_cm_increment`

**Paragraph (a), the accelerated roll (`ACRL`).** Condition A is the corner of the
23.333(d) envelope where the positive stall line meets the limit manoeuvre load factor n₁:
FLTLOADS's `STALL +N` point, *not* the point at VA (Reference 1 Ch 13 p96, footnote). The
rule keeps 100 % of that condition's semispan air load on one side and a fraction p on the
other: **75 %** for normal, utility and commuter; **60 %** for acrobatic, on conditions A
and F both. sloads refuses an acrobatic project by name, and a project with no category is
refused rather than given the normal rule. The airplane as a whole carries the average of
the two sides, a load factor of `(100 + p)/200 · n₁`, and that is the V-n point FLTLOADS
balances as `AC ROLL` at the condition A speed for every configuration, CG and altitude
(chapter 3). SELECT picks the `AC ROLL` point with the largest wing lift (SELECT.BAS line
3330; Ch 9 p69 says "largest resultant airload"). The rolling moment the airplane is *not*
meant to balance is the difference between the two sides' root bending,

> **UNB = −(1 − p/100) · M_root(condition A)**,

negative in WINGINER's sense, so that the inertia it drives relieves the 100 % side. The
manual (Ch 12 p91-92, Ch 13 p95-96) computes it by hand from the AIRLOADS run of condition A
and types it into WINGINER, which reacts it by roll acceleration alone, as nothing else in a
free-free airplane can: the unit-roll inertia set of §"Spanwise inertia" below, scaled by
`UNB/10⁵`, with `θ̈ = UNB·g/I_wxx` (WINGINER.BAS 1350-1620, 1760-1810). The governing side's
**air load is condition A's** distribution at the picked point's weight, altitude, CG and
configuration: AIRLOADS at condition A's `CL` and speed (Appendix A case 142 for case 160,
p208). The inertia is the `AC ROLL` point's own `n_z` and `n_x`, the acceleration the
airplane feels. Net = air − inertia, and the manual prints the 100 % side only (p225 "100
PERCENT SIDE"); the other side is the same rows scaled by p. No aileron enters paragraph
(a): the couple is the construction's, not the aileron's (§Assumptions and limitations).

`complete_rolling_case` fills an `ACRL` case from these owners: condition A's `CL` and
speed, and the derived `UNB`. An **entered** value always wins: a project may enter the
couple alone (`wing_mass.cases[].unbal_moment`), and a blank one is derived. Every reader of
the couple (the wing chain, the variant table SELECT ranks and publishes from, and the
balanced deck of [chapter 9](ch09_balanced_airplane.md)) resolves through it. A case with
no V-n point to derive from keeps what it has, and its blank couple is zero, stated in band.
The derivation is published on the delivered case: the other-side percentage, condition A's
`CL`, speed and root bending, the unbalanced rolling moment and the roll acceleration.

The manual's linear 70→75 % rule (Ch 12 p91: 70 % at 1000 lb rising to 75 % at
12,500 lb) is the pre-Amdt 23-48 wording. The amended flat 75 % is the rule of record
([`02_approved_corrections.md`](02_approved_corrections.md) §23.349(a)(2)). The full-span
deck of chapter 9 carries the same condition in its own representation: the averaged lift
balanced at the `AC ROLL` load factor, the couple `−UNB` at the wing aerodynamic centre, and
a roll-acceleration relief `−m·ṗ·y` whose spanwise shape on the wing is WINGINER's unit-roll
set (§Validation). The semispan station tables are the governing side.

**Paragraph (b), the steady roll (`TORS`).** The aileron deflection schedule of 23.455 is
CAM 3.222's (Reference 1 Ch 12 p92-93):

```
δ_A = δ_full             at VA
δ_C = (VA/VC)·δ_full     at VC
δ_D = 0.5·(VA/VD)·δ_full at VD       (CAM 3.222(b)(3): the .5 allows for system stretch and wing twist)
```

flown at two thirds of n₁: FLTLOADS's `ST ROL A/C/D` points. The speeds are each
altitude's steady-roll speeds, the last one scanned winning across the CG blocks, as
SELECT.BAS 3395-3405 overwrites them. `steady_roll_deflection` is the deflection at one
steady-roll point; SELECT's torsion proxy and the applied increment both read it, so the
selected and applied deflection are one number. The steady roll has no unbalanced moment:
the aileron couple is balanced by roll damping, so the case is symmetric in bending and
`TORS` exists for **torsion**.

The delivered distribution applies paragraph (b)'s increment when the aileron's butt lines
are entered (`aileron_loads.inboard_y_in`/`outboard_y_in`): `aileron_cm_increment` adds
`Δcm = −0.01·δ` to the section `cm` table over `[inboard, outboard]`, entered as the
manual's flap case enters its own step (p165-166, `−.45` at BL 0/109.279, `−.03` at
109.280/201): a **double station** 0.001 in wide at each aileron end, with the root and the
tip always stations of the result. Blank butt lines reduce to exactly the printed run: the
manual's own worked example entered a uniform `cm` (p216) and did not apply its Ch 12
instruction, which is why Appendix A passes without the increment. The increment is on the
wing chain only (WINGINER, NETLOADS and the variant table); the balanced deck's `TORS` is the
symmetric trim case, and the increment is antisymmetric between the down- and up-going
ailerons.

### Spanwise inertia (WINGINER)

Code: `modules.wing_inertia.wing_inertia_distribution`

WINGINER computes the spanwise inertia load, shear, bending and torsion along the quarter
chord (23.301(b); Reference 1 Ch 13 p95-96; WINGINER.BAS, Appendix C p455-458).

**The panel.** The outboard panel's mass is an area density tapering linearly from the
inboard rib to the tip at the entered tip-to-root ratio. Starting from a root density of
0.02 lb/in², the density steps by 10⁻⁵ until the integrated panel lies within ±1 % of the
panel weight, with the part of the first strip inboard of the rib removed (WINGINER.BAS
lines 690-880). The shape is iterated once at the project's panel weight, half the
`WING`-carried `PANEL` items of the weight database (an override is allowed); each case
scales it to its own panel weight and adds its own concentrated masses, the `POINT`-carriage
`WING` rows of **the case's own loading** ([chapter 10](ch10_mass_model.md)). A zero-fuel
case therefore carries no wing-fuel relief and a full-fuel case carries all of it, and
every result names the mass state it ran at.

**Three unit distributions**, tip to root, strip mass `W` at station `y`
(WINGINER.BAS 950-1110, 1150-1310, 1350-1610):

```
1 g vertical:   Fz = W,   Sz = Σ W,   Mxx = Σ Sz·dy,   Tyy  = −Σ Sz·Δx25 − Σ W·(x50 − x25)
1 g drag:       Fx = W,   Sx = Σ W,   Mzz = Σ Sx·dy,   Tvyy =  Σ Sx·Δz
unit roll:      Iwxx = 2·Σ W·y²,   Fz_r = W·y·10⁵/Iwxx,   integrated like the vertical case
```

`x50` is the panel's mass line: WINGINER's 50 % chord (WINGINER.BAS line 790,
`C50X = XF + .5·CE`). sloads moves the strips, as one, onto the entered `PANEL` rows' own
CG in station and waterline, where the balanced set has them; a mass state with no panel row
keeps the manual's line, and shear and bending do not move
([`02_approved_corrections.md`](02_approved_corrections.md) §"The wing panel mass acts where
the wing item is entered"). The waterline offset enters the drag case as the strip's own
free moment. `Iwxx` sums the panel strips and the concentrated masses alike.

**Concentrated masses** (gear, engine, fuel, stores) add spanwise steps to the shear,
bending and torsion of every station inboard of them (WINGINER.BAS 1180-1270, 1570-1610),
`W·(y_m − y)` in bending and `W·(x25 − x_m)` in torsion, and their own unit-roll force
`W·y_m·10⁵/Iwxx`. They are carried as point loads, not in the strip forces.

**The case.** For a condition `(Nz, Nx, UNB)` the units combine (WINGINER.BAS 1740-1820):

```
Fz  = Nz·W + UNB/10⁵·Fz_r,   Fx = Nx·W
Myy = Nz·Tyy + Nx·Tvyy + UNB/10⁵·Tuyy
```

and likewise for the shears and moments. The factors are entered so the inertia opposes the
air load: `Nz = −NZ` and `Nx = −DX/W` of the case's V-n point (Reference 1 Ch 13 p96:
"Nx = −Dx/W = inertia drag factor"), which is why a case title states both the airplane load
factor and the inertia factor. A project's case states none of them; they are read off its
V-n point. The same factors scale the point masses, so the published applied set sums to the
published station tables.

### Net loads and the loads reference axis (NETLOADS)

Code: `modules.net_loads.build_net_loads`, `modules.net_loads.to_loads_ref_axis`

The net wing load is the station-by-station algebraic sum of the air and inertia
distributions (23.301(b); Reference 1 Ch 14 p99; NETLOADS.BAS line 869, Appendix C p. 462,
`A(I,J) = A(I-14,J) + A(I-7,J)`), a direct sum because the inertia is entered opposing the
air load. For each wing case the air load is evaluated at that case's wing `CL` and speed,
read from the V-n point SELECT picked (for `ACRL`, condition A's; for `TORS` with the
aileron entered, the section `cm` with the increment), on the section data the point's
configuration selects. The inertia is evaluated at the point's factors and the case's own
mass state. One panel shape is built per run, and the wing chain, the net loads and the
variant table fold each case's state the same way, so a case's inertia is one number
everywhere. The concentrated masses pass to the net result as its point loads.

The calculation accumulates torsion about the local 25 % chord. The beam model the
deliverables apply to uses the surface's **loads reference axis** (`ref_axis_pct`, typically
the 40-50 % chord elastic axis), so the render and export boundary moves each station's
torsion to it:

```
Myy_lra(y) = Myy_25(y) + Sz(y)·(x_lra(y) − x_25(y))
```

A station's torsion is the sum over the outboard loads of `fz_j·(x_axis − x_j)`
(WINGINER's `−W·(x50 − x25)` sign), so moving the axis chordwise adds `Sz` times the shift.
Shears and the bending moments `Mxx`, `Mzz` are unchanged; the free moment moves on the
strip's own force; the point loads are forces at physical points and pass unchanged. At
`ref_axis_pct = 0.25` the results are returned as they are. The transfer has no `.BAS`
counterpart: the manual has no loads reference axis.

## Assumptions and limitations

- **Schrenk is the spanwise basis**: no lifting line, no aeroelastic redistribution. It is
  good to order 5-10 % on a distributed load; integrated totals close far tighter
  ([`00_theory_sources.md`](00_theory_sources.md) §Base-method uncertainty, the
  effect-vs-error-bar datum). §Validation measures the shape on one wing.
- **Gust cases reuse the manoeuvre spanwise shape.** It is inside the Schrenk band by
  construction, and re-opens only if the wing airload basis itself moves off Schrenk.
- **No fairing across a flap end.** Ref 1 p47 allows a cosine fairing of the basic
  distribution there. It is not applied: Appendix A's own landing run prints the unfaired
  one (p173), and the fairing would leave a net lift the wing does not have. The load step
  at a flap end is therefore sharper than a real wing's.
- **The aileron's own lift increment has no spanwise carrier** on the accelerated-roll
  case: the couple is lumped at the wing aerodynamic centre, which reduces exactly to the
  WINGINER model (inertia reaction only) but leaves the differential lift out of `ACRL` wing
  bending. It is stated in band wherever the case is rendered. This is faithful to
  23.349(a), which prescribes the percentage construction and no aileron term. The
  roll-case design of record (semispan side, `UNB` from condition A's root bending,
  condition A's lift on the delivered side, the amended 75 %) is
  [design note 52](../25_notes/52_wing_roll_cases_note.md).
- **The Mach threshold for the swept branch is Reference 1's 0.4** (the User's Guide §9.1
  and §10.1 say 0.5). No `.BAS` oracle pins it: choosing AIRLOAD4 was the operator's choice
  and the listing has no Mach comparison. Reference 1 is the higher authority and the
  conservative choice, and with compressibility carried upstream the threshold barely moves
  an output (`PROGRAM_SPEC.md`, airloads row).
- **The AIRLOAD4 renormalisation is the span-load integral.** The listing's `COL16` line is
  illegible in the scan; the reconstructed chord-weighted form closes to about 0.3 %, and the
  port renormalises on the physically correct integral, which closes exactly.
- **The wing criteria are airload-side.** SELECT's search cannot see inertia relief; the
  variant table assesses every mass state for the bending slots, but `TORS`, `PNZ` and `NNZ`
  are chosen on their own criteria whatever the relief.

## Worked example

The Appendix A six-place single, `ga6_normal`: wing planform LE (45, 0), (64.313, 46.5),
(72, 201) and TE (146, 0), (116, 201), twenty load stations, section slope 0.1075 per degree,
twist 5° at the root to 1.9° at the tip, τ entered as the manual's printed 0.05, panel 165 lb
a side with no wing point mass. Each number below is the code's on the shipped fixture;
the printed figure and its page stand beside it.

**Geometry (p141).** The wing integrates to 13,259.3 in² a side, MAC 69.276 in, MAC leading
edge at station 63.619 and aspect ratio 6.094, against the printed 13,257 / 69.246 /
63.641 / 6.095. The gaps, at most 0.044 %, are the manual's unprinted strip count; the
closed form is the strip sum's limit.

```check
shown("ga6_normal", "wing_geometry", "area_per_side", condition="geometry: wing")  ->  13259.3
shown("ga6_normal", "wing_geometry", "mac", condition="geometry: wing")  ->  69.276
shown("ga6_normal", "wing_geometry", "xle_mac_station_of_mac_le", condition="geometry: wing")  ->  63.619
shown("ga6_normal", "wing_geometry", "aspect_ratio", condition="geometry: wing")  ->  6.094
```

**The Schrenk tables (p161-162).** The additive span load at the root strip is 91.0559 in
(printed 91.05576), and the additive distribution integrates to `CL` 1.00061, the printed
closure. `Awo` is 3.98815° (3.988146) and the root basic load 5.0976 in (5.09762). The
untwisted part closes on `CL = 1`, the invariant of the additive load.

```check
from sloads.modules.airloads import schrenk_distribution
ga6 = example("ga6_normal")
t = schrenk_distribution(ga6.geometry.by_name("wing"), ga6.aero.by_name("wing"))
t.ccl_additive[0]  ->  91.0559
t.recovered_cl_additive  ->  1.00061
t.awo  ->  3.98815
t.ccl_basic[0]  ->  5.0976
```

**Case 22 air load (p207).** At the manual's `CL` 1.52 and 117.4 kt the root carries
`Sz` 6,465 lb, `Mxx` 516,539 lb-in, `Myy` −78,941 and `Mzz` −91,216 lb-in, against the
printed 6,470 / 516,955 / −79,003 / −91,283. Every row is 0.08 % low, which is the dynamic
pressure constant alone (§"The air-load distribution").

```check
from sloads.modules.airloads import air_load_distribution
from sloads.derived_geometry import wing_plane
ga6 = example("ga6_normal")
root = air_load_distribution(ga6.geometry.by_name("wing"), ga6.aero.by_name("wing"), 1.52, 117.4, *wing_plane(ga6, "wing")).stations[0]
root.sz  ->  6465
root.mxx  ->  516539
root.myy  ->  -78941
root.mzz  ->  -91216
```

**Wing inertia (p217-221).** The 165 lb panel iterates to a root density of 2.213 and a tip
density of 2.102 lb/ft², the printed pair. The 1 g vertical unit case bends the root by
−16,158 lb-in (p220), and case 138 at the manual's `Nz` −2.54, `Nx` −0.1318 gives
`Mxx` −41,041 and `Myy` +11,161 lb-in (p221): the printed figures.

```check
from sloads.modules.wing_inertia import inertia_units, wing_inertia_distribution
from sloads.derived_geometry import wing_plane
from sloads.mass_distribution import panel_weight
from sloads.models import WingLoadCase
ga6 = example("ga6_normal")
u = inertia_units(ga6.geometry.by_name("wing"), ga6.wing_mass, *wing_plane(ga6, "wing"), panel_weight_lb=panel_weight(ga6))
panel_weight(ga6)  ->  165
u.density_root  ->  2.213
u.density_tip  ->  2.102
wing_inertia_distribution(WingLoadCase("1001", nz=-1.0, nx=0.0), u).stations[0].mxx  ->  -16158
case138 = wing_inertia_distribution(WingLoadCase("138", nz=-2.54, nx=-0.1318), u).stations[0]
case138.mxx  ->  -41041
case138.myy  ->  11161
```

**The critical wing loads (p194).** `PHAA` is the `STALL +N` point at `CL` 1.5188 and
117.45 kt (printed +1.519 at 117.40), `PLAA` `MAN D` at 0.4718 and 212.5 kt (+0.472 at
212.40), `PMAA` `GUST +C` at 0.8109 (+0.810), `NMAA` `GUST −C` at −0.433 (−0.433), and
`TORS` `ST ROL C` at 0.4701 and 170 kt (+0.470 at 170.00). The `CL`s carry the balance's
±0.005 `nz` convergence, about 0.5 %. The `TORS` down-aileron deflection is 10.707°, the
full 15° scaled by VA/VC: Ch 12 p93 works 15 × 121.3/170 = 10.703 from a rounded VA. The V-n
case numbers differ from the printed ones because sloads numbers its matrix afresh. On this
airplane every slot's governing run is its air pick, so these are the delivered cases.

```check
shown("ga6_normal", "select", "cl", condition="wing load PHAA")  ->  1.5188
shown("ga6_normal", "select", "v_eas", condition="wing load PHAA")  ->  117.45
shown("ga6_normal", "select", "cl", condition="wing load PLAA")  ->  0.4718
shown("ga6_normal", "select", "cl", condition="wing load PMAA")  ->  0.8109
shown("ga6_normal", "select", "cl", condition="wing load NMAA")  ->  -0.433
shown("ga6_normal", "select", "cl", condition="wing load TORS")  ->  0.4701
shown("ga6_normal", "select", "aileron_down_deflection")  ->  10.707
```

**The accelerated roll.** The printed `ACRL` is case 160, `AC ROLL` at +1.328 and 116 kt,
CG2, 12,000 ft. As shipped the slot is V-n case 40, CG2 at **sea level**, `CL` 1.3261 at
117.45 kt: at the amended factor the CG2 roll points' `LZW` tie across altitude to 0.13 %,
inside the balance's own 0.5 %, and the tie-break on the net root bending takes sea level.
Its condition A is the case 22 air (`CL` 1.5188 at 117.45 kt), root bending 516,566 lb-in,
so `UNB = −0.25 × 516,566 = −129,142` lb-in (the invariant of paragraph (a)) and the roll
acceleration is −11.515 rad/s².

```check
shown("ga6_normal", "select", "cl", condition="wing load ACRL")  ->  1.3261
shown("ga6_normal", "select", "other_side_percent", condition="wing load ACRL")  ->  75
shown("ga6_normal", "select", "condition_a_root_mxx", condition="wing load ACRL")  ->  516566
shown("ga6_normal", "select", "unbalanced_rolling_moment", condition="wing load ACRL")  ->  -129142
shown("ga6_normal", "select", "roll_acceleration", condition="wing load ACRL")  ->  -11.515
```

The manual's case 160 itself, built from its printed inputs (condition A root bending
514,475 lb-in at p212, CG2, 12,000 ft), against the amended rule on the same inputs:

| | Manual (71.03 %, pre-1996 rule) | 23.349(a)(2) as amended (75 %) |
|---|---|---|
| condition A root bending, lb-in (p212) | 514,475 | 514,475 |
| UNB, lb-in | −149,043 (p96) | −128,619 |
| airplane load factor at `AC ROLL` | 3.25 | 3.325 |
| θ̈, rad/s² (p219, printed unlabelled) | −13.287 | −11.468 |
| WINGINER root `Mxx` at `n_z` −3.25, lb-in (p219) | −124,095 | −114,286 |
| net root `Mx`, 100 % side, lb-in (p225) | +390,380 | +400,817 (as shipped, below) |

On the printed inputs the code gives −13.289 rad/s² (the print used g = 386 in/s², sloads 386.09) and a WINGINER root `Mxx` of −124,096 lb-in, both inside ±0.1 % of the page.

```check
from sloads.modules.rolling import accel_roll_unbalanced_moment, roll_acceleration
from sloads.modules.wing_inertia import inertia_units, wing_inertia_distribution
from sloads.derived_geometry import wing_plane
from sloads.mass_distribution import panel_weight
from sloads.models import WingLoadCase
ga6 = example("ga6_normal")
u = inertia_units(ga6.geometry.by_name("wing"), ga6.wing_mass, *wing_plane(ga6, "wing"), panel_weight_lb=panel_weight(ga6))
accel_roll_unbalanced_moment(514475.0, 71.03)  ->  -149043
accel_roll_unbalanced_moment(514475.0, 75.0)  ->  -128619
roll_acceleration(-149043.0, u.iwxx)  ->  -13.289
roll_acceleration(accel_roll_unbalanced_moment(514475.0, 75.0), u.iwxx)  ->  -11.468
wing_inertia_distribution(WingLoadCase("160", nz=-3.25, nx=0.4009, unbal_moment=-149043.0), u).stations[0].mxx  ->  -124096
wing_inertia_distribution(WingLoadCase("160", nz=-3.25, nx=0.4009, unbal_moment=accel_roll_unbalanced_moment(514475.0, 75.0)), u).stations[0].mxx  ->  -114286
```

**Net loads (p222, p225, p226).** The delivered `PHAA` net root is the air's 516,566 plus
the inertia's −61,426, `Mxx` 455,140 lb-in, and `Sz` 5,832 lb, against the printed 455,555
and 5,837 (p222). The gap is the air's 0.08 % dynamic pressure, amplified by |air|/|net|,
and the inertia factors, which are the V-n point's (`nz` −3.8016, `nx` +0.6097) where the
manual's user typed −3.8 and +0.6065. The delivered root torsion, −61,435 lb-in against the
printed −60,940, also carries the panel's move from the 50 % chord onto the entered wing row
(−569.6 lb-in of it, `tests/test_net_loads.py`). The `ACRL` air is condition A's, the same
516,566 as `PHAA`'s, and its 100 % side nets +400,817 lb-in against the printed +390,380
(p225): +2.7 %, the amendment's +2 % and the air point's +0.4 % together. `TORS` nets
+282,295 against the printed +282,393 (p226).

```check
from sloads.modules.net_loads import build_net_loads
loads = build_net_loads(example("ga6_normal"))
air = {r.case: r.stations[0] for r in loads.wing_air}
inertia = {r.case: r.stations[0] for r in loads.wing_inertia}
air["PHAA"].mxx  ->  516566
inertia["PHAA"].mxx  ->  -61426
air["ACRL"].mxx  ->  516566
shown("ga6_normal", "net_loads", "root_bending_mxx", condition="PHAA")  ->  455140
shown("ga6_normal", "net_loads", "root_shear_sz", condition="PHAA")  ->  5832
shown("ga6_normal", "net_loads", "root_torsion_myy_25_pct_chord", condition="PHAA")  ->  -61435
shown("ga6_normal", "net_loads", "root_bending_mxx", condition="ACRL")  ->  400817
shown("ga6_normal", "net_loads", "root_bending_mxx", condition="TORS")  ->  282295
```

## Validation

**Oracle-locked at the totals and the stations.** Each module is held to the Appendix A page
it reproduces, at ±0.1 % unless a test states its band and the reason for it:

- WINGGEOM to the surface tables p141-157 (the wing p141), `tests/test_wing_geometry.py`;
  the derived tail and control scalars to the same pages, `tests/test_tail_geometry.py`.
- AIRLOADS to the additive and basic tables p161-163 and the landing-configuration run
  p173-178, `tests/test_airloads.py` and `tests/test_flaps_down_wing.py`; the case 22 air load to p207,
  `tests/test_net_loads.py`.
- SELECT's six wing picks to "Critical Wing Loads" p194, `tests/test_select.py`. The four
  slots above the `.BAS` have no printed figure; their invariants (the wing-lift sign, the
  ties, the coincidence rule) are gated in CI and the per-fixture picks are frozen by name in
  the same file.
- WINGINER to p217-221 (densities, unit cases, case 138), `tests/test_wing_inertia.py`.
- NETLOADS to p222 (case 22), and the rolling cases to p212, p219, p225 and p226,
  `tests/test_net_loads.py` and `tests/test_rolling_conditions.py`. These are scored on the
  oracle's own input: the panel on the 50 % chord line and the factors the manual's user
  typed. A second gate predicts the delivered torsion's departure as the panel's inertia
  through its shift and nothing else.

**Closures where there is no oracle.** The span load re-integrates to the wing `CL` and an
untwisted wing carries no basic lift; the AIRLOAD4 branch reduces exactly to the locked
unswept oracle at Λ = 0 and recovers the operating `CL` when swept; net = air + inertia
station by station; the LRA transfer is a per-station identity and a no-op at 25 %
(`tests/test_airloads.py`, `tests/test_net_loads.py`). The printed Appendix B swept
spanwise oracle is not yet used: no legible swept fixture exists. The one-mass-model and
variant gates (each case's wing parts distribute its own loading; every slot is delivered
at its governing run; the Appendix A airplane delivers its air picks) are
`tests/test_one_mass_model.py`; the flaps-down slots are `tests/test_flaps_down_cases.py`.

**The roll closure.** The balanced-case residual gate of chapter 9 is a *smallness* gate,
and an antisymmetric case cannot be gated that way: on an accelerated roll the airplane is
*supposed* not to balance the couple; it rolls. The gate is instead an identity against an
independent producer. The balanced deck's roll-acceleration relief, `−m_i·ṗ·y_i`, solved by
the balance layer from a residual it computed itself, has on every wing strip the shape of
WINGINER's oracle-locked unit-roll set `fz_r = w·y·10⁵/Iwxx`: the ratio is one constant on
every strip. The constant is the wing span's share of the airplane's roll inertia, pinned per
fixture, because the full rigid-body field also throws masses above the roll axis sideways
and counts each item's own inertia, which WINGINER's wing-only model does not
(`tests/test_balance.py::test_roll_closure_reproduces_winginer`). The pre-closure rolling
moment of a rolling case is exactly the applied `−UNB`, and of every other symmetric case
zero (`test_the_roll_moment_is_the_applied_couple`). WINGINER's unit-roll set produces a
rolling moment of exactly `+UNB` (`Σ y·fz_r = 10⁵` for a unit case), and NETLOADS enters
inertia opposing the air load, so the aero couple is `−UNB`; the strip identity is what
confirms that sign rather than leaving it self-consistent.

The per-module gate classes are in [`docs/60_guide/SCORECARD.md`](../60_guide/SCORECARD.md)
and [`VALIDATION.md`](VALIDATION.md). How the chapter's roll-closure gate was first stated is
in the [record](../90_record/68_ch04_wing_loads_record.md).

### The span-load benchmark: Schrenk against VSPAERO on the ATR 42 wing <a id="span-load-benchmark"></a>

**This is the one comparison of a sloads load with a solver sloads does not contain.**
Every other gate is verification: a printed figure repeated, or a load that closes on
`n·W`. Neither can see a span load that sums correctly and has the wrong shape, and the shape
sets the root bending moment the wing box is sized on. Here the Schrenk span load of
`airloads` is compared with OpenVSP's VSPAERO, a vortex-lattice solver, on the `atr42_300`
wing.

**The model.** The wing alone, taken from the fixture with nothing added.

| | |
|---|---|
| Planform | 101 in chord to station 161, tapering to 60 in at station 483.66; span 967.32 in, aspect ratio 11.1 |
| Leading-edge sweep, outer panel | 4.9° (the trailing edge sweeps forward) |
| Twist | +2° at the centreline to −1° at the tip, linear |
| Section | symmetric, so the entered twist is the zero-lift angle `airloads` reads |
| Flow | Mach 0, rigid, attached; angles of attack 0° and 5° |
| Solver | OpenVSP 3.46.0, VSPAERO 7.2.2, vortex lattice |

The solver is linear, so one model at two angles of attack gives both of Schrenk's parts:
the difference of the two loadings is the **additive** distribution, and their combination
at the fixture's lift coefficient of 1.1 is the **operating** distribution, twist included.

**The input file is recorded:**
[`tests/data/vspaero_atr42_300_wing.vspscript`](../../tests/data/vspaero_atr42_300_wing.vspscript),
an OpenVSP script that builds the wing and runs the solver. The span load it returned is
[`tests/data/vspaero_atr42_300_wing.json`](../../tests/data/vspaero_atr42_300_wing.json).
Both are written by [`scripts/vspaero_span_load.py`](../../scripts/vspaero_span_load.py),
which reads the planform and twist from the fixture. To reproduce:
`.venv/bin/python scripts/vspaero_span_load.py --openvsp <OpenVSP folder>`. CI has no
OpenVSP and reads the checked-in table; a test fails if the fixture's wing or the script's
output no longer matches the two files.

**Result.**

![Schrenk span load against VSPAERO on the ATR 42-300 wing](figures/span_load_benchmark.svg)

| Quantity | VSPAERO | sloads | Difference | Gate |
|---|---:|---:|---:|---:|
| Centre of lift, additive, `y/(b/2)` | 0.4423 | 0.4409 | −0.3 % | ±5 % |
| Centre of lift, operating | 0.4309 | 0.4294 | −0.4 % | ±5 % |
| Local loading inboard of 95 % semi-span, additive | | | +1.6 % to −3.1 % | ±10 % |
| Local loading inboard of 95 % semi-span, operating | | | +1.5 % to −2.7 % | ±10 % |
| Local loading at 97.5 % semi-span | | | +12 % to +15 % | not gated |

The centre of lift is the root bending moment per unit lift. sloads carries slightly more
load inboard of 45 % semi-span and slightly less outboard, so its root bending at a given
lift is about 0.4 % below VSPAERO's. The two gates are the ends of the base method's stated
accuracy on a distributed load, 5 to 10 %
([§Base-method uncertainty](00_theory_sources.md#base-method-uncertainty)), and were fixed
before the comparison was run. The measured differences are a third of that or less.

**How firm the reference is.** The comparison was repeated on four meshes.

![VSPAERO's centre of lift as the mesh refines](figures/span_load_mesh_study.svg)

| Mesh | Spanwise strips a side | Centre of lift, additive | Centre of lift, operating | Lift-curve slope, per degree |
|---|---:|---:|---:|---:|
| coarse | 24 | 0.4513 | 0.4390 | 0.0913 |
| middle | 48 | 0.4454 | 0.4336 | 0.0899 |
| fine (the checked-in reference) | 96 | 0.4423 | 0.4309 | 0.0880 |
| finest | 192 | 0.4406 | 0.4294 | 0.0862 |
| sloads | | 0.4409 | 0.4294 | 0.0907 |

- **The centre of lift converges,** each step about half the one before, toward a value
  within 0.5 % of sloads'. The reference's own mesh uncertainty is of the same size as the
  difference it measures, so the comparison shows agreement to about 1 %, not to 0.3 %.
- **The tip strip does not converge.** The outermost station moves from −27 % to +15 % with
  the mesh, so the local gate stops at 95 % semi-span. Schrenk's mean of the chord and an
  ellipse is known to carry more load at the tip than a lifting-surface solution; the strip
  holds under 2 % of the lift.
- **The lift-curve slope does not converge** over these meshes: it falls about 2 % at each
  refinement. It is recorded and not gated, and no conclusion is drawn from it.

**What this validates, and what it does not.**

- *Validated:* the spanwise shape of the wing airload, and so the root bending per unit
  lift, on a high-aspect-ratio, lightly tapered, nearly unswept wing. That is the planform
  Schrenk suits best.
- *Not validated:* a swept or low-aspect-ratio wing (the AIRLOAD4 branch stays
  closure-locked); compressibility; the body's carry-over; a flexible wing; the gust factor;
  the tail load. Each of these stays verification only.
- *Not measured data.* VSPAERO is another method, a higher-fidelity one, not a wind-tunnel or
  flight result.

Gate: `tests/test_airloads.py::test_the_span_load_matches_vspaero_on_the_atr_wing`.

## Sources

- Reference 1 ([MCMASTER-1996]) Ch 5 p31-32 (WINGGEOM); Ch 7 p46-47 and p49 (Schrenk,
  AIRLOADS); Ch 9 p67-69 (SELECT, the wing search); Ch 12 p91-93 (wing airloads, the rolling
  conditions, AIRLOAD4); Ch 13 p95-96 (WINGINER, the unbalanced moment, condition A); Ch 14
  p99 (NETLOADS). Appendix A p141 (geometry), p161-163 and p173-178 (AIRLOADS), p165-166
  (the flap `cm` step), p194 (Critical Wing Loads), p207-208 and p212 (airloads), p216 (the
  uniform `cm`), p217-221 (WINGINER), p222, p225 and p226 (NETLOADS). Appendix C p407
  (TAU.BAS), pp. 387-389 (WINGGEOM.BAS), pp. 409-410 (AIRLOAD4.BAS's geometry subroutine), p455-458 (WINGINER.BAS), p461-463
  (NETLOADS.BAS); AIRLOADS.BAS subroutine 4500, AIRLOAD4.BAS and SELECT.BAS as the line
  numbers above cite them. The per-module rows of
  [`00_theory_sources.md`](00_theory_sources.md) carry the same citations.
- Peery, *Aircraft Structures*, eq 9.59; ANC(1) *Spanwise Air Load Distribution* (1938);
  Pope and Haney, JAS Aug 1949 p505 Eq. 12.38; Pope, *Basic Wing and Airfoil Theory* (1951);
  CAM 04 App V (Schrenk).
- 14 CFR 23.301(b), 23.333, 23.337, 23.341, 23.345(a), 23.349 (as amended by Amdt 23-48,
  61 FR 5144, 1996-02-09: the 75 % other side), 23.455; CAM 3.222 (the aileron deflection
  schedule).
- [`02_approved_corrections.md`](02_approved_corrections.md): §WINGGEOM-strip-sum (closed-form
  integration), §23.349(a)(2) (the amended 75 %), §"The wing panel mass acts where the wing
  item is entered" (#508).
- Design notes: [52](../25_notes/52_wing_roll_cases_note.md) (the rolling conditions:
  D-52.1 and D-52.11 the percentage, D-52.2 the derived `UNB`, D-52.4 the published
  derivation, D-52.5 the `TORS` increment, D-52.7 and D-52.13 the category refusals, D-52.10
  condition A's air; #306); [62](../25_notes/62_negative_wing_slots_note.md) (the slots above
  the `.BAS`: D-62.1 the narrowed `NMAA`, D-62.2 the wing-lift sign, D-62.8 the load-factor
  pair and the coincidence rule; #288, #294);
  [63](../25_notes/63_one_mass_model_note.md) (one mass model per case, D-63.6; the
  variants and the net-governing run, D-63.7; the zero-fuel seeds, D-63.5; #289, #292);
  [89](../25_notes/89_flaps_down_airplane_cases_note.md) (flaps down: D-89.1 and D-89.2 the
  landing section data, D-89.4 no flap-end fairing, D-89.5 and D-89.6 the four slots; #491);
  [92](../25_notes/92_run_case_register_note.md) (a case's factors are its V-n point's,
  D-92.7; #527). The `ACRL` tie is #320; the gust shape is decision D-31; the Mach threshold
  is M1-8 and the AIRLOAD4 renormalisation M1-3; the LRA transfer is M4-18; the span-load
  benchmark is #443.

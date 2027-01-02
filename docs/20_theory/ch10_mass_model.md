# Chapter 10 — The Mass Model and Inertia Loads

## Scope

Where every pound in the analysis lives and how it accelerates: the statistical weight
estimate (WTESTIMA), the tagged weight database as the mass single source of truth, the
weight, CG and inertia of each loading (WTONECG), the weight and CG envelope (WTENV), the
loading behind each CG case, fuel in its tanks, the longitudinal mass distribution behind
the fuselage beam (chapter 6), the two design weights and consumable fuel
(14 CFR 23.473(b), (c)), the airplane inertia the empennage and engine-out cases use, and
the configuration summary read off the same inputs. The exported `CONM2` mass model and
the masses on the LRA beam's grids are checked here; the deck itself is chapter 12.

The rules of record for the two design weights are the hub's *The two design weights and
consumable fuel* ([`00_theory_sources.md`](00_theory_sources.md)).

## Method

Code: `modules.weight_onecg.run`

One mass model serves every analysis (`CONVENTIONS.md` §1):

- **`weight.items` is the mass single source.** Every item is tagged with the component
  that reacts it, wing shares are stated as a fraction of a row, the fuselage beam is
  *derived* from the tags, and every entered override is reported against the derived
  value rather than silently taken.
- **Each mass enters exactly one field**: spread by a distribution *or* accelerated as a
  point with its entered self-inertia, never both. Wing panel rows and tail rows are
  spread along their surface, each about its own CG, and each strip resists rotation as a
  uniform chordwise line of mass, `w·c²/12` in pitch and in yaw (owner
  `sloads/mass_points.py`).

WTONECG runs one condition per CG case with a loading of record, then the database
ceiling, every row aboard. A case that derives no loading is stated in the ceiling
condition's note (`weight_onecg.run` docstring).

### The statistical weight estimate

Code: `modules.weight_estimate.run`, `modules.weight_estimate.estimate`

WTESTIMA (Reference 1 Ch 2; Appendix C p374-376) estimates the take-off, empty and
component weights from the airplane's statistical correlations: the factor `K` and the
fuel, component and engine-weight correlations (User's Guide Tables 3.1 and 3.2). It
returns four groups (summary, structure, powerplant, systems), and every figure is
truncated with `int(...)` to match the original program's printout. The operating empty
weight is the empty weight plus the crew at 170 lb each. The max-continuous power the
estimate correlates against is resolved from the engine list. In concept mode the
estimate is flagged as a sanity-only figure; the core is unchanged
(`weight_estimate.run` docstring).

### The mass properties of a loading

Code: `modules.weight_onecg.case_mass_properties`

WTONECG (Reference 1 Ch 4; Appendix C p377-381) sums the items of a loading: the CG is
the first moment over the weight, `S2/S1`; the inertias are the parallel-axis sums
converted to slug-ft² by `÷ 144 g`; the principal axes follow by rotation.
`case_mass_properties` is the one owner of "the weight, CG and inertia of case X". Each
`weight.cg_cases[]` entry, FLIGHT and GROUND alike, is resolved to its loading of record
(entered on the case, or searched, below) and the sum is applied to *that loading's*
items. A case whose loading the database cannot produce gets no row and one stated reason
(`baron_58`'s `fwd regardless`); nothing is invented. The all-rows sum closes the list as
the labelled ceiling, never first. Every row is gear down: the database carries no
gear-up position.

### The weight and CG envelope

Code: `modules.weight_envelope.run`, `modules.weight_envelope.envelope`

WTENV (Reference 1 Ch 3; Appendix C p382-383) places the structural CG limits at
`X(limit) = XLEMAC + pct·MAC/100` and computes the ballast that brings a reference loading
to each limit point, `WB = WL − WA` and `XB = (WL·XL − WA·XA)/WB` (Ch 3 p21-22). It sorts
the discretionary items ascending and sweeps cumulatively from the minimum flight weight
(WTENV.BAS line 330, the forward edge), then re-sorts descending and sweeps again (line
500, the aft edge), one vertex per item. Each ballast reference is the heaviest
forward-loading vertex within the point's limit. A reference that does not exist, or a
ballast station outside the fuselage's fore-and-aft extent, prints a `(none — …)` marker
row rather than a dropped row or a nonphysical station. The four structural-limit points
FLTLOADS prompts for (Ch 3 p21: aft gross, forward gross, forward regardless, minimum
weight) seed the flight CG cases.

### The loading behind each CG case

Code: `mass_distribution.derive_case_loadings`, `mass_distribution.payload_corner`, `mass_distribution.fuel_vector`

**A loading is an input.** A CG case carries its loading (`CgCase.loading`), following the
same `MassItemKind` partition WTONECG's database uses (empty → minimum flight weight →
discretionary useful load, Reference 1 Ch 4), with fuel continuously burnable per
23.473(b), (c). An entered loading is assembled as entered: no search, no solved ballast,
no credibility gate.

A case without one is searched for (`derive_case_loadings` docstring): over the
**discretionary subsets** of the items, not WTENV's sorted prefix, because any combination
may be aboard (dropping aft passengers is how a real loading moves its CG forward), plus a
ballast row solved from the residual. Among the subsets that reproduce the case within the
fuselage extent the one needing the **least ballast** is taken; ties break toward the
larger payload. The ballast row's station and waterline are both solved, so the derived
loading matches the case in weight, station and waterline; its inertias are zero. A
loading carrying no ballast counts as the case only within the CG match tolerance on
station and waterline both. **A loading is laterally symmetric on the wing**: a candidate
whose off-centreline `WING` parts are not mirrored pairs is not a candidate, because
WINGINER and the balanced deck are half-span models of a symmetric wing. A case whose
loading the database cannot produce is skipped and recorded, never invented.

`payload_corner` places a payload corner: a weight and fuel with the CG on the named edge
limit at the weight the rows reach, else the rows' extreme nearest it, or none when that
extreme is outside the envelope. `fuel_vector` is the CG path from a case's zero-fuel
loading to the case: every usable-fuel row scaled together from none to its fraction in
the case, so the path ends on the case itself.

**The reduced landing weight is fuel burned off, not payload left behind** (chapter 8): a
`GROUND` loading burns its consumable rows before any discretionary item is dropped.

### The fuselage structure spread along the body

A fuselage row is spread only when it is tagged `PANEL`; people and equipment are points.
Its weight per inch is

    w(x) ∝ (width + height)(x) · e^(λx)

on 24 equal strips of the body outline, `width + height` standing for the perimeter, with
`λ` solved so the strips' CG is the row's own. The exponential is what lets a row be
denser fore or aft than its outline without a strip going negative. This is a **modelling
assumption, not a cited method**. Its check from outside is Appendix A's own entry: the
`ga6_normal` row enters a 67.3 in radius of gyration and the strips give 61.0 in (worked
example). The row's entered pitch and yaw inertia is dropped, because the spread is it;
its roll inertia is kept, because strips on one line have none. Owner
`sloads/fuselage_panel.py`.

### Fuel in its tank

Code: `fuel_tanks.tank_strips`

A fuel row names the tank it is in, and the tank gives the row its station and butt line;
the row keeps its waterline. Along a wing tank the fuel per inch of span is

    w(y) ∝ c(y)²    between the tank's ends

at the middle of its chord fractions, on 24 strips each at its own centroid. A tank section
of constant thickness ratio and constant chord fractions has an area proportional to `c²`:
that is geometry, and the constant ratio is an **assumption**. Along a body tank it is
uniform. Fuel burned scales the whole tank, so its CG does not move with quantity, and
dihedral is not taken. In the weight and CG the row turns as fuel lying along the tank
does, not as a point at its centroid. A row that names no tank is a point, and validation
says so: no extent is ever assumed. A tank whose ends or fractions are not on the member
that carries it is refused by name. Owner `sloads/fuel_tanks.py`.

### One inertia for the loads analysis

Code: `airplane_inertia.flight_inertias`

The checked manoeuvre (23.423(b)), the side gust (23.443(c)) and the engine-out march
(23.367) take the pitch or yaw inertia of the masses above, for the payload case each is
assessed at: the tensor the balanced case of that loading is closed with. The engine
failure is marched at every FLIGHT loading, because which governs is not evident: more
yaw inertia slows the yaw but delays its recovery, and on `atr42_300` the heaviest loading
governs at VC and VD and the lightest at VS. A case whose loading cannot be derived takes
the rod estimate and is named. `weight.inertia_basis` `rod_estimate` is the original
program's route, and the Appendix A airplane's; on it `flight_inertias` returns nothing.
The distributed basis with no weight items is refused: there is no mass to take an
inertia from. Owner `sloads/airplane_inertia.py`.

### A surface's inertia on its own normal axis

A surface's inertia is built on the acceleration along **its own normal axis**. The
h-tail's normal axis is the airplane's vertical, so `n_n = n_z` and there is no axial
term. The **fin spans in `z`**, so the same vertical acceleration runs *along* its beam: it
takes `n_n = n_y` for bending and `n_a = n_z` for an axial column that compresses the
surface and produces no bending at all (chapter 2 §2.9).

`n_y` has no producer in a single-condition view, since a lateral load factor is a
property of a balanced case, so it is derived from the only lateral aerodynamic load the
suite models, the fin's own:

    n_y = (LT25 + LT50) / W_case          W_case = the condition's V-n CG case weight

A condition naming no V-n point has no `W_case` and gets **no** lateral term, reported
rather than filled with a gross-weight stand-in. The assembled balanced case accounts for
the fin's mass in its closure field, so the applied aerodynamic set it reads from
`tail_span` is `fz − f_inertia`: each mass enters exactly one field.

### The configuration summary

Code: `modules.configuration.run`

A modern addition with no `.BAS`: the trapezoidal wing of Reference 1 Ch 5
(`b = √(AR·S)`, `c_root = 2S/(b(1+λ))`, `MAC = ⅔ c_root (1+λ+λ²)/(1+λ)`,
`Y_MAC = (b/6)(1+2λ)/(1+λ)`, with MAC and XLEMAC from WINGGEOM's planform integration);
the tail-volume neutral point of Ch 8 (`V_H = S_t l_t/(S_w MAC)`,
`h_n = h_acw + V_H (a_t/a_w)(1 − dε/dα)`, defaults `h_acw = 0.25`, `a_t/a_w = 1`,
`1 − dε/dα = 0.6`); and the landing-gear tip-back angle `atan((x_main − x_cg)/h_cg)` and
overturn angle `atan(h_cg/d)`, `d` the CG's plan-view distance to the nose-wheel to
main-wheel line (Roskam *Airplane Design* Pt IV Fig. 2.48a p76, Pt II Fig. 9.1a p219;
Torenbeek §10.3.2 pp352-353). The angles are read against design guidelines, not
requirements (`constants.GEAR_TIPBACK_MIN_DEG`, `GEAR_OVERTURN_MAX_DEG`): tip-back at
least 15° (Roskam Pt II p218; Raymer 4th ed. §11.2 p265), overturn at most 55° on a hard
surface (Roskam Pt IV p76; Torenbeek pp352-353). It reads the CG cases of the mass model,
one angle per case.

## Assumptions and limitations

- **The fuselage spread is a modelling assumption.** What each strip resists about its own
  centre in pitch and yaw is left out: a ring's is `w·r²/2`, at most 11 % of the spread's
  on `ga6_normal` and 3 % on `atr42_300`.
- **The wing tank's constant thickness ratio is an assumption**, and dihedral is not taken
  in the tank's strips.
- **The take-off weight is one scalar for the whole CG range** (the hub's *two design
  weights*).
- **A loading is laterally symmetric on the wing.** An asymmetric entered loading is not
  derivable.
- **A payload case is only exported when the weight database can produce it as a
  loading.**
- **The fin's inertia term relieves.** The fin's surface total comes out at exactly
  `(1 − W_vt/W_case)` of the air load: the unconservative direction, small only because a
  fin is light. With the wing-body sideslip term off (the shipped default) the real
  airplane's `n_y` is *larger* than this one (the missing side force adds to the fin's), so
  the relief is a lower bound on itself; with the term on, the balanced case carries the
  larger `n_y` and the relief follows it. Both limitations are stated in-band on every fin
  result.
- **The stress and flight-test ballast an engineer enters is data**, and is not bounded; the
  10 % credibility gate applies to **solved** ballast only, and the fraction is stated
  wherever the case appears.

## Worked example

Appendix A's six-place single, `ga6_normal`.

**WTESTIMA** gives a maximum take-off weight of 3,468 lb and an empty weight of 2,150 lb,
the 3468 and 2150 Appendix A p134 prints (the program truncates to the pound).

**WTONECG**'s ceiling row, every item aboard, weighs 3,400 lb at XBAR 84.9995 in and ZBAR
92.579 in, with `IXX`, `IYY`, `IZZ` 1,201.4, 2,058.0 and 3,022.4 slug-ft².
Appendix A p137 prints 3400, 84.99936, 92.579 and 1201.527, 2058.209, 3022.766: all inside
±0.02 %. The database sums to the aft-gross loading, so its ceiling is that case.

**WTENV** puts the minimum flight weight at 2,063 lb at 73.09 in and the ceiling at
3,322 lb at 84.56 in (Ch 3 p21-22). The aft-gross, forward-gross and forward-regardless
limits are 85.09, 77.47 and 72.62 in, against the printed 85.1, 77.49 and 72.64: the
formula `XLEMAC + pct·MAC/100` on the integrated planform (XLEMAC 63.619 in, MAC
69.276 in), where the manual uses 63.641 and 69.246. The ballast weights are 78, 418 and
158 lb, as printed.

**The fuel vector** of CG1 runs from the zero-fuel loading at 2,920 lb to the case itself,
3,400 lb at 85.1 in: the path ends on the case it is drawn for.

**The fuselage shell** (`Fuselage structure`, 250 lb) spreads over 24 strips that keep its
weight; their radius of gyration in pitch is 61.0 in against the 67.3 in the entered
inertia implies.

```check
ceiling = "every row aboard"
shown("ga6_normal", "weight_estimate", "max_take_off_weight")  ->  3468
shown("ga6_normal", "weight_estimate", "empty_weight")  ->  2150
shown("ga6_normal", "weight_onecg", "weight", condition=ceiling)  ->  3400
shown("ga6_normal", "weight_onecg", "xbar_fus_station", condition=ceiling)  ->  84.9995
shown("ga6_normal", "weight_onecg", "zbar_waterline", condition=ceiling)  ->  92.579
shown("ga6_normal", "weight_onecg", "ixx", condition=ceiling)  ->  1201.4
shown("ga6_normal", "weight_onecg", "iyy", condition=ceiling)  ->  2058.0
shown("ga6_normal", "weight_onecg", "izz", condition=ceiling)  ->  3022.4
shown("ga6_normal", "weight_envelope", "minimum_flight_weight")  ->  2063
shown("ga6_normal", "weight_envelope", "minimum_flight_weight_station")  ->  73.09
shown("ga6_normal", "weight_envelope", "maximum_loading_weight")  ->  3322
shown("ga6_normal", "weight_envelope", "maximum_loading_station")  ->  84.56
shown("ga6_normal", "weight_envelope", "aft_gross_station")  ->  85.09
shown("ga6_normal", "weight_envelope", "forward_gross_station")  ->  77.47
shown("ga6_normal", "weight_envelope", "forward_regardless_station")  ->  72.62
shown("ga6_normal", "configuration", "xle_mac_station_of_mac_le")  ->  63.619
shown("ga6_normal", "configuration", "mac")  ->  69.276
shown("ga6_normal", "weight_envelope", "aft_gross_ballast_weight")  ->  78
shown("ga6_normal", "weight_envelope", "forward_gross_ballast_weight")  ->  418
shown("ga6_normal", "weight_envelope", "forward_regardless_ballast_weight")  ->  158
from sloads.mass_distribution import fuel_vector
from sloads.cg_cases import flight_cases
ga6 = example("ga6_normal")
path = fuel_vector(ga6, flight_cases(ga6)[0])
path[0][0]  ->  2920
path[-1][0]  ->  3400
path[-1][1]  ->  85.1
from sloads.fuselage_panel import fuselage_strips
shell = next(it for it in ga6.weight.items if it.name == "Fuselage structure")
strips = fuselage_strips(shell, ga6)
len(strips)  ->  24
w = math.fsum(s[1] for s in strips); xc = math.fsum(s[0] * s[1] for s in strips) / w
w  ->  250
math.sqrt(shell.iyy / shell.weight_lb)  ->  67.3
math.sqrt(math.fsum(s[1] * (s[0] - xc) ** 2 for s in strips) / w)  ->  61.0
```

## Validation

**The three mass programs are oracle-locked** to Appendix A at ±0.1 %: WTESTIMA to p134,
WTONECG's ceiling to p137 (weight, CG, inertias and principal axes), WTENV to Ch 3 p21-22
(limit stations, minimum flight weight, ceiling, ballast weights) and both envelope edges
to all 16 printed rows of p139, on a test-local transcription of the Appendix A p138 data
base. The manual runs WTENV on two data bases, Ch 3's without baggage (the fixture) and
Appendix A's with it, so the fixture is not completed to match p139.

**The mass distribution is a closure gate.** The Ch 15 beam has no printed oracle, and
neither has its input, so the beam is gated on reconciliation identities
(`sloads/mass_distribution.py`):

| Identity | What it locks |
|---|---|
| `Σ(wing items) + Σ(beam stations) == Σ(all items) == W` | The partition is complete: no item lost between the two distributions, none counted twice |
| `Σ(WING parts of the case's loading) == 2 × (panel + Σ points)` per case | One mass model: the panel WINGINER integrates is half the `WING`-tagged `PANEL` items and its concentrated masses are the `POINT` rows of the case's own loading, so the itemized wing and the spanwise model are one reading, by construction on every case of every example. The panel override (`panel_weight_override_lb`) is reported the way the fuselage table below is |
| entered `fuselage_mass.stations` vs the derived table | Reported, never silently taken |

The free-free closure of the beam (`ΣFz = 0`, terminal `Myy = 0`, chapter 6) holds on a
light beam as on the correct one, which is why it cannot catch a missing mass and these
identities stand beside it.

**The entered loading is a checked echo.** There is no printed oracle for a loading:
Appendix A prints weights, CGs and inertias, never the item set behind a CG case. Two
gates stand in for it:

| Gate | What it locks |
|---|---|
| `Σw`, `Σwx/Σw`, `Σwz/Σw` of the entered loading vs the case's `weight_lb`/`xcg`/`zcg`, within `max(0.5 lb, 0.1 %)` and `0.5 in` | The stated loading really is the case it claims to be. The loading is authoritative, so a mismatch is *reported*, never absorbed by adjusting the loading |
| entering the loading the search finds reproduces the searched result item for item (`rel=1e-12`) | The entered route is a superset of the derived one, not a second answer |

**The `CONM2` mass model is checked from outside.** sbeam parses the shipped mass deck
independently and its grid-point-weight generator recovers each payload case's mass and
CG from the `CONM2` cards and grid positions, which sloads never tells it; the agreement
is bounded by the deck's seven-figure print precision
(`tests/test_sbeam_roundtrip.py::test_gpwg_recovers_each_payload_case_from_the_shipped_mass_deck`,
and the operating empty weight likewise).

**The distributed mass on the beam's grids** is held by two closures on sbeam's mass
matrix assembled from the exported text, for every flight case and in both unit systems:
the rigid-body weight, CG and inertia of each mass state equal the weight rows' sum and the
tensor the case's closure solved with; and the mass matrix times the case's rigid-body
acceleration, `−M·(n + ω̇ × r, ω̇)`, equals the inertia force and moment applied at
**every grid**, including the rotational field a `GRAV` card cannot make. A spread row's
inertia is what its spread makes, not its entered inertia.

**The fin's inertia closes exactly.** `n_y ∝ Fy` cancels the air load out of the ratio, so
the fin's lateral inertia satisfies `Σ inertia / Σ air ≡ −W_vt/W_case` on a rudder kick
and a side gust alike, and fails at once if the vertical factor is reached for where the
lateral one belongs. The axial column satisfies `Σ f_span = −n_z·W_vt` with the root
bending unchanged by it, which catches an axial load leaking into the bending channel.

**The spread and the tanks** are held to their closed forms: a constant-section body is a
uniform rod; on a constant-chord wing the tank strips reproduce a uniform band (with `W` a
side between butt lines `a` and `b`, root shear `W`, bending `W(a+b)/2`, roll inertia of
the pair `2W[((a+b)/2)² + (b−a)²/12]`); the `ga6_normal` shell's radius of gyration is
held to its entered value within the gate's band.

The tests are `tests/test_weight_estimate.py`, `tests/test_weight_onecg.py`,
`tests/test_weight_envelope.py`, `tests/test_mass_distribution.py`,
`tests/test_one_mass_model.py`, `tests/test_mass_points.py`, `tests/test_fuselage_spread.py`,
`tests/test_fuel_tanks.py`, `tests/test_airplane_inertia.py`, `tests/test_lra_mass.py`,
`tests/test_mass_cards.py`, `tests/test_sbeam_roundtrip.py` and
`tests/test_configuration.py`. Their standing is in
[`SCORECARD.md`](../60_guide/SCORECARD.md) and [`VALIDATION.md`](VALIDATION.md). How each
gate came to be is in the [record](../90_record/68_ch10_mass_model_record.md).

## Sources

- Reference 1 ([MCMASTER-1996]) Ch 2 (WTESTIMA), Ch 3 p21-22 (WTENV), Ch 4 (WTONECG and the
  weight data base), Ch 5 (the trapezoidal wing), Ch 8 (the tail-volume neutral point),
  Ch 15 (the fuselage mass table); Appendix A p134, p137, p138-139 (the oracles);
  Appendix C p374-376, p377-381, p382-383 (WTESTIMA.BAS, WTONECG.BAS, WTENV.BAS). FAA
  User's Guide Tables 3.1 and 3.2.
- 14 CFR 23.23, 23.367, 23.423(b), 23.443(c), 23.473(b), (c).
- Roskam, *Airplane Design* Pt II p218-219, Pt IV Fig. 2.48a p76; Torenbeek, *Synthesis of
  Subsonic Airplane Design* §10.3.2 pp352-353; Raymer 4th ed. §11.2 p265.
- `CONVENTIONS.md` §1: the mass-model conventions and their owners.
- [`00_theory_sources.md`](00_theory_sources.md): the `weight_estimate`, `weight_onecg`,
  `weight_envelope` and `configuration` rows, and *The two design weights and consumable
  fuel* (decisions G-4, G-14, G-5).
- Design notes: [25](../25_notes/25_d25_cgcase_loading_note.md) (the entered loading,
  D-25, D-25a, D-25d); [63](../25_notes/63_one_mass_model_note.md) (one mass model,
  `wing_state_tie`, G-63.1; the symmetric loading, §13, #301);
  [70](../25_notes/70_per_case_mass_properties_note.md) (per-case mass properties, D-70.1
  to D-70.3, G-70.1); [76](../25_notes/76_payload_corner_seed_note.md) (the payload corner
  and fuel vector, D-76.1, D-76.2, D-76.4);
  [86](../25_notes/86_distributed_mass_model_note.md) (the distributed mass: the strip
  inertia D-86.8 and #485, the fuselage spread D-86.7 and Q1, the tank shape D-86.16 and
  Q8, the distributed basis D-86.10, G-86.9). The mass distribution as a closure gate is
  step B1; the fin's lateral term supersedes plan 13 decision L-8 for the per-condition
  view; the sideslip term is decision L-7; the derived-loading search replaced plan 12
  C-1; the ballast reference is M1-7 and the station extent M1-11; both envelope edges
  are note 45 (#157).

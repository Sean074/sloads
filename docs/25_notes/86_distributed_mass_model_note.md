# One distributed mass model: the balanced cases, the LRA mass deck and the loads analysis inertias (design note 86)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: AGREED 2026-12-26 — steps 1 to 3 SHIPPED 2026-12-26 (#484, #483, #485), step 4 SHIPPED 2026-12-27 (#486); the owner
ruled on #485 that D-86.8's strip inertia acts in yaw as well as pitch, and on #486 (2026-12-27) that a spread
fuselage row keeps its entered roll inertia: strips on one line have none, so only pitch and yaw are dropped.
Step 5 SHIPPED 2026-12-27 (#111); the owner ruled that the Baron and ATR cases keep their weight and fore-and-aft CG
and the payload is re-placed, with the ATR's `full fuel fwd` corner added (each airplane's `examples/*.sources.md` gives the cases and loads that moved). A body tank's waterline is its
row's (Q6), and the owner ruled on 2026-12-27 that the C210 fixture (Q5, Q7) is left out:
its file is another project's, and the Baron, the ATR and a synthetic wing cover wing fuel.
Step 6 SHIPPED 2026-12-28 (#487); the owner ruled on 2026-12-27 that each analysis uses the inertia of the payload case it assesses, so
the engine-out march runs for every FLIGHT payload case, and that an entered `izz_slugft2` acts only on `rod_estimate`.** The owner ruled R-1 to R-7 (§3) and Q1 to Q9 (§6) in
session the same day it was PROPOSED.

**Origin.** ssize's request `docs/requests/sloads_distributed_mass.md` (ssize repository): its
SOL 103 and flutter work need the airplane's mass along the beam, and the mass deck sloads
exports puts each weight item at its own CG as one point, the wing included.

**Scope.** One set of placed masses per loading, read by the balanced cases, a new mass deck on
the LRA grids, and the inertia terms in SELECT and the engine-out march. Tail and fuselage
structure are spread along their members, as the wing panel already is, and fuel is spread over
tanks the project defines (takes over #111).

Out of scope:
- the item-CG deck (`_mass.bdf`, `.oew_mass.bdf`): unchanged, and note 56 rulings 4, 9 and 16
  stand for it;
- the order tanks are burned in (#425; the tank of D-86.14 is where that input would live);
- the refined tank model (Q6, Q7): fuel CG against fuel volume, the tank's real shape, thickness
  taper, dihedral, usable fuel, volume lost to ribs and structure. A later item of its own;
- the whole-airplane roll in the wing chain (#440, note 79);
- sizing, stiffness and modal analysis; the LRA model's grids and elements.

Conventions: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md) §1 (axes, signs), §2 (units,
the mass channel), §3 (loads LIMIT). A mass deck carries no load and no factor.

## 1. What exists, and which assumptions stop holding

| Today | After |
|---|---|
| The balanced cases are a hybrid: the wing `PANEL` rows spread by WINGINER's taper, every other row a point at its CG with its entered inertia | Tail and fuselage structure spread too (steps 3, 4) |
| `assembly_distributes_mass` is true for `WING` only, and is asked per component | Asked per row |
| Every non-wing mass, tail included, lands on the nearest **fuselage** node (`_member_key`); gear and engine grids take reactions, thrust and mount loads only | Tail mass lands on the tail members; the rest is unchanged |
| Fuel is weight rows only, each at one point; nothing says where a tank starts or ends (C210: 302 lb a side at butt line 117; ATR 42-300: 4,937 lb at 250) | A tank component, which fuel rows name (D-86.14) |
| `MassItem.carriage` defaults to `PANEL` on every row and is read on wing rows only | Optional; blank means by component (D-86.6) |
| SELECT 23.423(b) uses `Iyy = 0.44·W·LF²/12` ([MCMASTER-1996] p. 75); the comment citing #446 says the mass model is not read | Reads the distributed model by default (R-5) |
| Side gust 23.443(b): entered `izz_slugft2`, else two rods (SELECT.BAS 8884), one value for every weight | Entered value, else the case's own loading |
| Engine-out march: entered `izz_slugft2`, else WTONECG's item-sum IZZ | Entered value, else the distributed model |

## 2. Measured (prototypes, 2026-12-26; not in the tree)

**The set closes.** Wing strips plus body points give the loading's weight and CG exactly on
`ga6_normal`, `baron_58`, `concept_regional_jet` and ssize's `cessna_210`.

**The solver.** With offset `CONM2` on the LRA grids, sbeam's SOL 103 stops on all four ("B is
not positive definite"), at the sloads pin and at v0.6.0. An offset point mass with no rotary
inertia has a rank-3 mass block with non-zero rotation diagonals, which the massless-DOF test
does not see. With 1 in of radius of gyration added, all four give six modes at 0 Hz and then
elastic ones. SOL 103 also ignores `MASSSET` before sbeam `5773c20` (v0.6.0).

**Inertia, slug-ft², today's balanced-case tensor against the rod estimates:**

| Project, case | Weight, lb | Iyy case | Iyy rod | IZZ case | IZZ rod |
|---|---|---|---|---|---|
| ga6 CG1 | 3,400 | 2,039 | 2,726 | 2,992 | 4,173 |
| C210 aft gross | 4,354 | 3,561 | 3,938 | 7,839 | 6,495 |
| C210 min weight | 2,785 | 3,063 | 2,519 | 5,621 | 6,495 |
| Baron aft gross | 5,500 | 2,610 | 5,579 | 6,564 | 8,555 |
| Regional jet aft gross | 33,000 | 249,214 | 291,236 | 276,065 | 384,316 |
| Regional jet fwd regardless | 24,000 | 225,075 | 211,808 | 252,307 | 384,316 |
| ATR 42-300 aft gross | 36,817 | 101,343 | 232,253 | 298,290 | 335,527 |

The rod is **not** always the higher: it is 18 % low on Iyy for the C210 at minimum weight and
17 % low on IZZ at aft gross. The 23.423(b) increment is proportional to Iyy, so some cases rise.

**Shape checks against entered item inertia (independent of the rule):**

| Quantity | Rule | ga6 | C210 |
|---|---|---|---|
| Wing Iyy, lb-in² | strip x-spread + w·c²/12 | 120,628 / 133,485 (−9.6 %) | 158,364 / 160,274 (−1.2 %) |
| Fuselage structure radius of gyration, in | D-86.7 | 60.9 / 67.3 (−9.5 %) | 75.7 / 97.6 (−22 %) |

The C210's entered fuselage value is a uniform rod's, L²/12, so it is a weak check. A linear
tilt instead of D-86.7's gives negative weight on ga6 and the Baron.

## 3. Rulings (owner, 2026-12-26)

- **R-1** The distributed deck is a new deliverable beside the item-CG deck.
- **R-2** Tail mass goes on the tail members, in the loads as well as the deck.
- **R-3** Fuselage structure is spread too.
- **R-4** The singular mass matrix is fixed in sbeam; the deck carries no invented inertia.
- **R-5** The distributed model is the mass model throughout, the loads analysis inertias included.
- **R-6** It is the default. A stated project setting selects the rod estimate, and `ga6_normal`
  uses it, so Appendix A holds at ±0.1 %.
- **R-7** Fuel needs a component that defines the tank. It is never assumed to fill the wing.

## 4. Decisions

| ID | Decision | Why |
|---|---|---|
| D-86.1 | One owner, `sloads/mass_points.py`: a loading in, its placed masses out (position, weight, own inertia, source, side), and their weight, CG and tensor | Rule 3; a second distribution would drift |
| D-86.2 | It sits below the modules. WINGINER's panel shape moves out of `modules/wing_inertia.py` to a package-level file | `wing_inertia` and `tail_span` import `select`, so `select` reading them would be a cycle |
| D-86.3 | The deck writes `CONM2` on the LRA `GRID` ids, with offsets, routed by `_member_key` and `nearest_node`; no `RBE2`, no new grid | Each mass is tied where its inertia load is applied, by the same code |
| D-86.4 | The base mass is the operating empty weight (`oew_items`). Every other row is a `BEGIN MASSID` increment, one `MASSSET` per derivable case | A run with no `MASSSET` is the empty airplane. Note 81 owns the card form |
| D-86.5 | Tail rows spread by `tail_span`'s area fraction, wing rows by WINGINER's taper, each centred on the row's own CG | Decision B-2: the item owns where, the rule owns the shape |
| D-86.6 | `carriage` becomes optional. Blank: spread on wing and tail rows, point on fuselage rows. `PANEL` on a fuselage row spreads it. The migration blanks it on fuselage rows; fixtures' structure rows are tagged by hand | Today's unread default would spread crew and engines |
| D-86.7 | Fuselage weight per inch ∝ outline perimeter × e^(λx), λ solved for the row's CG. No outline, or a CG off the body, is an error naming the row. `derived_fuselage_stations` reads the same strips | Always positive. A **modelling assumption, not a cited method** (Q1) |
| D-86.8 | A wing or tail strip carries w·c²/12 about its span axis, in the closure tensor and the deck. A spread row's entered inertia is dropped | Uniform chordwise density agrees with WINGINER's 50 % chord CG; keeping both counts it twice |
| D-86.9 | New project field, the inertia basis: `distributed` (default) or `rod_estimate`. The migration sets the Appendix A project to `rod_estimate`. Every result states its basis | R-6 |
| D-86.10 | No weight items on the distributed basis is an error naming the field | Rule 9 |
| D-86.11 | The Ch 15 fuselage beam keeps the tail as a lump at its station | That is the tail's reaction on the body |
| D-86.12 | The order is: item rows, then the spread, then the loading. A loading is the spread empty airplane plus that case's payload and fuel, and every reader takes weight, CG and tensor from the result. The spread is computed, never written back to `weight.items` | One mass state per case for payload, loads and deck. Stored strips would be a second source, and would be stale when a row is edited |
| D-86.13 | The spread does not move a row's CG, so the CG cases, the envelope and the ballast search are unchanged (tanks: Q6). What improves is the inertia and where along each member the mass acts | The entered CG is better data than the shape's: perimeter alone puts ga6's fuselage structure at x 139.8, against 99.0 entered |
| D-86.14 | New component `FuelTank`: name; carrier (wing or fuselage); a wing tank's inboard and outboard butt lines and front and rear chord fractions, or a body tank's forward and aft stations and waterline; capacity (blank: not checked, and said so). One entry covers a left and right pair. A dry bay is a gap between two tanks | R-7. Tanks are geometry, so they are entered once and not on each fuel row |
| D-86.15 | A fuel row names its tank (`MassItem.tank`), so the trapped, reserve and mission rows of one tank share one extent. A fuel row that names none stays a point, and the results and `validation` say so | No extent is ever assumed |
| D-86.16 | Wing tank fuel per inch of span ∝ chord² between the tank ends, at the middle of the chord fractions; body tank fuel is uniform between its stations. Fuel aboard scales the whole tank, so its CG does not move with quantity. All of it sits at the row's waterline: no dihedral | Tank section area goes as chord² at constant thickness ratio and chord fractions: geometry, with the ratio's constancy an assumption. The first, simple model (Q6 to Q8) |
| D-86.17 | An error naming the tank: ends off the surface, inboard end not inside the outboard, rows heavier than the capacity | Rule 9 |

## 5. Steps and gates

Each step is its own issue and commit, so each load movement is measured alone.

| Step | Work | Gates |
|---|---|---|
| 1 | sbeam: condense a rank-deficient mass matrix; sloads: pin bump, `5773c20` included | **G-86.1** the prototype decks solve with six modes at 0 Hz; the round-trip gate passes on the new pin |
| 2 | `mass_points.py`; the deck `<name>.lra_mass.bdf`, CLI target `lra_mass`, Beam Model page. No load changes | **G-86.2** weight and CG equal the rows' per mass state (sbeam GPWG); inertia equals the case tensor. **G-86.3** sbeam's mass matrix × the case's rigid acceleration equals the inertia part of `transferred_case_loads`, node by node, every FLIGHT case. **G-86.4** SOL 103 free-free per `MASSSET`, same frequencies in both unit systems. **G-86.5** a dropped strip or a zeroed offset fails G-86.2 or G-86.3. **G-86.6** existing Imperial digests unchanged. **G-86.7** pyNastran reads the deck |
| 3 | Tail spread, strip inertia (D-86.5, D-86.8) | **G-86.8** weight and CG unchanged; wing Iyy within 10 % of the entered ga6 and C210 rows; residual gates hold; tail-root and aft-body changes tabulated per fixture |
| 4 | Fuselage spread, `carriage` (D-86.6, D-86.7); schema change | **G-86.9** row CG held to 1e-6 in; ga6 radius of gyration within 10 % of the entered row; no fuselage row spread unless tagged; shear and bending changes tabulated |
| 5 | Fuel tanks (D-86.14 to D-86.17), closing #111; schema change | **G-86.12** a uniform-chord tank gives the closed-form shear, bending and roll inertia of a uniform band; a tank narrowed to nothing gives today's point result; no fuel outside the tank ends; a project with no tank is unchanged; root shear and bending changes tabulated, with the CG cases that move (Q9) |
| 6 | Inertia basis (D-86.9); schema change | **G-86.10** every Appendix A SELECT oracle unchanged at ±0.1 % on `rod_estimate`. **G-86.11** SELECT, the engine-out march and the balanced case read the same tensor for the same loading; load changes tabulated |

`concept_heavy` has no side of body, so it has no LRA model: the deck is refused with that reason.

## 6. Questions, ruled by the owner 2026-12-26

- **Q1** D-86.7 has no source. **Ruled:** ship it as a stated assumption, checked by G-86.9.
- **Q2** `ga6_normal`'s fuel. **Ruled:** it stays in the fuselage as a point mass.
- **Q3** Side gust IZZ. **Ruled:** the V-n point's own loading, in place of one value for every
  weight.
- **Q4** A CG case whose loading cannot be derived (Baron `fwd regardless`). **Ruled:** it uses
  the rod estimate, and the result and `validation` name it.
- **Q5** ssize's C210. **Ruled:** added as a test fixture, for the wing-fuel path.
- **Q6** A tank fixes its fuel's CG and the row has one entered. **Ruled:** begin with a simple
  model. The tank gives x and y, the row keeps its waterline, and `validation` reports the
  difference on adoption; this is the one exception to D-86.13. Wing taper and dihedral are
  taken in later, in the refined model.
- **Q7** Tank extents. **Ruled:** a simple model today. The refined model is to consider a CG
  that changes with fuel volume, the shape of the tank, usable fuel, and volume lost to ribs and
  the like. **Extents ruled for the C210, Baron and ATR 42-300:** between the spars, from the side
  of body to 90 % of the semispan. They are typed into those projects and marked assumed in every
  result; they are not a default for any other project (R-7).
- **Q8** Constant thickness ratio along the tank. **Ruled:** agreed, simple tank model.
- **Q9** Whose fore-and-aft CG, the tank's or the row's? **Ruled:** the tank's, in x and in span;
  the row keeps its waterline. Measured on the ruled extents:

  | | Span CG, tank / entered | x, tank / entered | Airplane CG shift at gross |
  |---|---|---|---|
  | C210 | 115.3 / 117.3 | 104.5 / 104.4 | 0.0 in |
  | Baron | 96.6 / 95.0 | 92.9 / 82.0 | 1.4 in aft |
  | ATR 42-300 | 217.0 / 250.0 | 389.9 / 384.0 | 1.6 in aft |

  So the Baron's and ATR's loadings move against their entered CG cases. Step 5 re-runs the
  loading echo check and the ballast search on both, tabulates every CG case that moves or stops
  being derivable, and brings any case to be re-entered to the owner. No case is re-entered
  silently.

# sloads — Program Specification

Per-module specification for replicating the 22-program **FAR 23 LOADS** suite.
Read alongside [`PROJECT_GUIDE.md`](PROJECT_GUIDE.md), which defines the shared
architecture (hybrid package + multipage UI), the single-project-JSON / per-module
-CSV data model, the modernized-math fidelity decision, and the phased roadmap.

## Source documents

Two distinct manuals describe the suite — do not conflate them. **Both are in the
repo.**

- **Reference 1** — McMaster, *"FAR23 LOADS"* (Aero Science Software, Std v3.0 /
  Pro v1.0); file `FAR23Loads_Code.pdf` (371 pp). The **theoretical** development
  and the project's authoritative **equation + validation oracle**: 20 chapters,
  **Appendix A** (6-place GA loads report, p131), **Appendix B** (10-place twin
  loads report, p251), **Appendix C** `.BAS` source listings (p373). Chapter
  numbers cited below as "Ch N" refer to *this* manual (and are correct — Ch 2
  WTESTIMA … Ch 19 ENGLOADS … Ch 20 LANDLOAD). **Note — Appendix B is *absent* from
  the available copy**, so twin/turboprop-only cases are closure-locked, not
  oracle-locked; the canonical per-module validation status is
  [`docs/20_theory/00_theory_sources.md` § Oracle status](../20_theory/00_theory_sources.md#oracle-status).
- **User's Guide** — *DOT/FAA/AR-96/46* (UDRI / P. Miedlar, March 1997; file
  `FAR23Loads_UserGuide.pdf`). The **operational** guide for a later FAA repackaging. Its
  **Table 2.2** is the authoritative module input→output map (adopted by the
  dependency table below), it gives the **FAR regs per module** (through
  Amendment 42), and it defines the two sample airplanes. Sections cited as "UG §N".

**Two counts, both correct — know which artifact you mean.** Reference 1
**Appendix C ships 22 QBasic programs**; the FAA User's Guide exposes **20 of them
as menu modules**. The two not on the FAA menu are utilities, but they are real
and in Appendix C, so the build targets all 22:
- **`BALLOADS.BAS`** (Appendix C p497) — a **verification utility**, not a
  pipeline stage. It recomputes the rational balanced-tail-load centers of
  pressure to verify the approximate `XTC`/`XTF` that **FLTLOADS** uses, and to
  demonstrate that the elevator load is not always opposite the stabilizer load
  (Ch 8 "Assumption", Ch 9). Run after FLTLOADS. The *pipeline* balancing loads
  live in FLTLOADS (approximate CP) and are refined rationally in **SELECT**.
- **`TAU.BAS`** (Appendix C p407; `TAU.EXE` in UG Table 2.1) — lift-curve-slope
  correction helper; folded into `airloads.py` (the `_tau` helper). Not a menu module.

## Module → User's Guide section map

| Module | UG § | Module | UG § |
|--------|------|--------|------|
| WTESTIMA | §3 | WINGINER | §15 |
| WTONECG | §4 | NETLOADS | §16 |
| WTENV | §5 | ENGLOADS | §17 |
| WINGGEOM | §6 | LANDLOAD | §18 |
| STRSPEED | §7 | LGFACTOR | §19 |
| MACHLIM | §8 | TAILDIST | §20 |
| AIRLOADS | §9 | TABLOADS | §21 |
| AIRLOAD4 | §10 | ONENGOUT | §22 |
| FLTLOADS | §11 | TAU | Ref 1 Ch 7 / App C; no UG § |
| SELECT | §12 | BALLOADS | Ref 1 Ch 8–9 / App C; no UG § |
| AILERON | §13 | — | — |
| FLAPLOAD | §14 | — | — |

## How to read this document

Each module has a fixed template:

- **FAR §** — the regulation(s) it satisfies (Part 23 Subpart C unless noted).
  The User's Guide gives the regs per module (through Amendment 42).
- **Source** — reference 1 chapter ("Ch N") + the original `.BAS`; the chapter
  text and the Appendix C source listing are the authoritative equation reference.
  Exact field lists and equations are transcribed *from these* when the module is
  built — they are intentionally not re-typed (and possibly garbled) from the
  scanned PDF here. UG § (see map above) is the operational cross-reference.
- **Reads** — fields it consumes from `Project` (its upstream dependencies).
- **Writes** — the result quantities / load-case CSV it produces.
- **Validation** — the reference 1 Appendix A and/or B figure(s) the test asserts
  (within the ±0.1% tolerance set by Decision 3). The two sample airplanes are the
  User's Guide data sets: `M2002576`/`WTENV36`-series (Appendix A, 6-place GA
  single) and the `BB*` files (Appendix B, twin turboprop).
- **Notes** — modeling assumptions, sign conventions, gotchas.

`Project` is the single shared input model (`sloads/models.py`). "Reads … from
`Project`" means those fields were produced by an upstream module or entered
directly; a module never recomputes another module's owned quantity.

**Limit vs. ultimate (ALL output is LIMIT).** The calc emits **LIMIT** loads (the
oracle figures the manual prints) and **every surface reports them unchanged** —
the rendered tables, the text report, the load-case CSV, both reports and the
sbeam card. The per-case factor of safety (`ConditionResult.safety_factor`,
default **1.5 per 14 CFR 23.303**; the Part 25 equivalent is 25.303; see
`reference/14CFR_factor_of_safety.md`) is **stated and applied nowhere**; the
sizing analysis applies it. This inverts the rule as it stood until 2026-09-05 —
design note 49 **OR-116**, which overrules note 48's OR-87 and OR-93 — and it is
structural, not prose: **G-OR-71** scans `sloads/` for any surviving multiply.

Load quantities carry **plain units**. The `ULT` marker — force `lbs-ULT` (SI
`N-ULT`), moment `ft-lb-ULT` / `lb-in-ULT` (SI `Nm-ULT`), pressure `lb/in^2-ULT`
(`psi-ULT`) — survives only on a load the regulation prescribes **already
ultimate**: 23.367(a)(2) engine-failure unsymmetrical loads and 23.561(b) emergency-landing
inertia, which are **`ULT SF=1.0`** and ask for nothing further (**OR-118**). A
shared column header is marked only when *every* case in its table is one of
those (**OR-118a**). **Every load case states its SF** in an `SF` column or an
`SF=` marker, as the factor that was *not* applied; the factor is per-case so a
future 14 CFR 23.302/25.302 / Appendix K refinement can give a failure case a
probability-interpolated value (1.0–1.5). A condition that is not a load case
prescribes no factor at all and its `SF` reads `N/A`
(`safety_factors.prescribes_factor`, #154).

There is no basis switch. Note 48 built `report.LoadChannel` as one and defaulted
it to ULTIMATE so the frozen `oracle_app` needed no edit (OR-77); note 49 OR-116
inverted the default and removed the `ULTIMATE` member, and #29 (2026-10-18)
removed the type and every `channel=` parameter (G-OR-44 guards both). What the
default inversion left behind
was the *caption*: `oracle_app` went on telling the reader its load-case tables
were ULTIMATE over bytes that had been LIMIT since note 48, and G-OR-74's screen
sweep could not see it because that gate excluded the frozen tree. Closed at
**#239** (design note 60 §5) — the caption now states the same LIMIT sentence
`app/` already carried, and the GUI trees the sweep reads have one owner.

**M4-15 — a download carries its basis in-band:** filename `*_LIMIT.csv` plus a
`Basis` column (or LIMIT-marked column headers) — the canonical station-row
shapes (`net_loads.wing_load_rows`, `body_loads.body_load_rows`) append
`Basis = LIMIT` to every row. There is no ULTIMATE twin to pair it with any more;
`tests/test_ultimate_contract.py` scans the app's CSV downloads and enforces
this. One basis for the project does not make the statement redundant — it makes
it uniform, and since the numbers no longer carry the answer the statement is the
only thing that does. The **deck** carries the same obligation per subcase
(**OR-117**, `deck_format.basis_sentence`), gated by **G-OR-73**; every rendered
document carries it too, gated by **G-OR-74**. OR-81's retirement of the
per-artifact marker vocabulary stays in 0.8.3.

---

## Phase 1 — Mass properties

### WTESTIMA — Weight estimation
- **FAR §:** 23.23, 23.25 (weight limits); supports the loading basis for all of Subpart C.
- **Source:** Ch 2, `WTESTIMA.BAS`.
- **Reads:** primary geometry & mission inputs (gross weight target, useful-load items, fuel, `seats`/`crew`, baggage, component weight fractions). Pipeline head — mostly direct input. **Power single-source (Step M2-6):** the combined max-continuous power `max_continuous_hp` is derived from `sum(engines[].max_cont_hp)` (`resolve_max_continuous_hp`) unless `WeightEstimationInput.override_max_continuous_hp` is set (then the stored total is used; also the fallback when no engine carries a rating) — so the Weight & Mass "total power" field can no longer silently drift from the per-engine Engine Mount ratings, while the two rating concepts (per-engine vs combined-total, takeoff vs max-continuous) stay distinct.
- **Writes:** empty weight, max take-off weight, **operating empty weight (OEW = empty + crew×170)**, component weight breakdown & stations → `Project.weight`.
- **Validation:** Appendix A 6-place GA — empty weight / CG and component weights as printed (e.g. mid weight 2063 lb @ x=73.09; empty 1822 lb @ x=75.03).
- **Notes:** Empty/takeoff weight ratio `K = 0.62` with adjustments (UG Table 3.1: multiengine +0.01, liquid-cooled +0.01, super/turbocharged +0.01, turboprop −0.05, pressurized +0.02, one-seat −0.04); `W_TO = W_use/(1−K)`. Component weights as %-of-TO-weight (UG Table 3.2). 170 lb/seat. **The engine count is a collapsed override (#385, note 36 OV-1):** `engine_count` blank (`0`) derives `len(Project.engines)` (`weight_estimate.resolve_engine_count_for`; `effective_estimation` resolves it with the max-continuous power onto a local copy for `run`, the seed and the comparison), typed governs — `concept_heavy` types 2 against an empty engine list. **Crew & OEW (Step E1 follow-up):** the `crew` count (default 1, 170 lb each) is carried in a derived **operating empty weight** line `OEW = empty + crew×170`; this is reporting-only — `WTO`/`useful`/`empty` (the Appendix-A oracles) are untouched, the crew weight already sits inside `useful` (seats×170), so OEW is not re-summed with the useful load. `crew` also feeds the FAR 23 seat-limit check (`passenger seats = occupants − crew`). Engine types: 4-cycle recip, 2-cycle recip, turbocharged, turboprop, liquid-cooled. FAR 23.25(b) minimum-weight rule (crew @ 170 lb + ½ hr fuel at max-continuous; turbojets 5% fuel capacity). **Feeds WTONECG *and* WTENV — they are parallel siblings off WTESTIMA, sharing one weight database; neither feeds the other.** That is the *suite's* data flow (UG Table 2.2), and it runs **through the database, not directly**: here the database is authored by the user, so nothing reads WTESTIMA's figures unless the seed button below copies them into it. Absent that click the estimate is advisory — a sanity figure to compare against the item total, which is what the GUI now says (`weight_estimate.ADVISORY` / `compare_with_itemized`, C210-9). Stating only the sibling relationship read as though the estimate governed the two programs under it on the page. As a UI convenience, `estimate_to_mass_items(inp)` expands the estimate's structure/powerplant/systems components (plus options/miscellaneous) into empty-weight `MassItem` rows — skipping the group totals and the propeller already inside "Engine installed" — to seed that shared database. The GUI offers that seed through one owner, `weight_estimate.seed_plan(project)`, which builds the plan **before** the click and states it: the seed **merges** and never replaces (`SEED_CONTRACT`) — it matches on item name, adds only the components the database does not already name, and never overwrites or deletes an entered row, so seeding twice is a no-op (note 57 D-57.7, #269; the button previously replaced `Project.weight.items` wholesale and said so in a caption written after the fact, #78). WTESTIMA supplies component *weights* and nothing else, so a seeded row arrives at station 0, untagged, with zero inertias; `mass_distribution.unplaced_items` / `unplaced_warning` name exactly those rows and the GUI shows that warning until each is given an `x` station and a `component` tag — until then WTONECG takes its moment arm as zero and `infer_component` lumps it on the fuselage beam. The reference-fleet comparison (formerly overlaid on this page and Configuration & Layout) now lives on its own dedicated **Aircraft Comparison** page (`oracle_app/fleet.py`); it loads the bundled `sloads/data/reference_aircraft.csv` through `sloads.fleet.reference_fleet` — nominal published specs for visual sanity-checking only, never read by any calc. **Concept mode (Step C0):** the `K=0.62` regression is GA-calibrated and out of band above 12,500 lb, so in concept mode (`Project.is_concept`) WTESTIMA is flagged as a sanity-only estimate and the design weight comes from the **direct-weight path** `WeightInput.database_totals()` — database total/OEW/useful summed straight from the itemized `MassItem` database by kind. Its first element is the **ceiling** of `OEW ≤ MLW ≤ MTOW ≤ Σ items`, not the design take-off weight: a database can hold full fuel *and* full payload at once. MTOW has one owner, `cg_cases.max_takeoff_weight` off `weight.max_takeoff_weight_lb` (decision G-14).

### WTENV — Weight vs CG envelope
WTENV's structural-CG limits need `XLEMAC`/`MAC`, which `WINGGEOM` owns, so it
reads them from `Project.geometry`. Its Streamlit page renders the envelope as a
chart + tables.
- **FAR §:** 23.23 (load distribution), 23.25.
- **Source:** Ch 3, `WTENV.BAS`.
- **Reads:** `Project.weight` (component weights & stations), structural CG limits (fwd/aft gross, fwd-regardless), wing geometry (XLEMAC, MAC), fuselage station extent (optional `envelope.fuselage_nose_x`/`fuselage_tail_x` override, else the Step G1 fuselage outline).
- **Writes:** weight/CG envelope of all possible loadings — **both edges**, forward and aft, each vertex carrying weight, station and waterline (note 45, #157); structural-limit envelope; ballast weight & station to meet each limit → `Project.weight.envelope`.
- **Validation:** Appendix A — structural-limit stations (X_aft=85.1, X_fwd=77.49, X_fwd-regardless=72.64 from XLEMAC=63.641, MAC=69.246) and ballast (e.g. aft-gross ballast 78 lb @ x≈103.7); and **both envelope edges against Appendix A p139** — all 16 printed rows on all three printed columns (`XBAR`/`ZBAR`/weight) within ±0.1 %, on a test-local transcription of the p138 data base rather than `ga6_normal`, which is the *Chapter 3* data base the ballast lock above depends on (note 45 WE-5).
- **Notes:** `X(limit) = XLEMAC + (percent/100)·MAC` — the relation and the reference it is measured from are both `sloads/derived_geometry.py`'s (`mac_reference`, `pct_mac_to_station`; CONVENTIONS §7), so the typed `envelope.xlemac`/`mac` override and the planform fallback resolve once for every consumer: before #80 the report's `% MAC` column read the planform while the CG-limit lines beside it on the same chart honoured the override. Shares the WTONECG weight database; computes the minimum flight weight and the envelope of all discretionary loadings (UG §5). The summary's all-rows sum is labelled **Database ceiling weight / station (every row aboard)** since #385 (review A9): it is the ceiling of `OEW ≤ MLW ≤ MTOW ≤ Σ items` (G-14), a loading only when the data base sums to one; the keys `maximum_loading_weight` / `maximum_loading_station` are unchanged. Output (envelope of useful loads + CG) **feeds FLTLOADS only** (UG Table 2.2). Supports multi-category certification (e.g. normal n=3.8 @ 3400 lb ≡ acrobatic n=6 @ 2153 lb). Has a graphics output (envelope diagram) — render as a Streamlit chart. **Step D5:** the chart additionally overlays `Project.weight.cg_cases` (the shared named loading scenarios the Weight/CG Grid & Payload Cases page owns) as read-only markers — `weight_envelope.envelope()`'s own math is unchanged; `loading_envelope_points()` exposes the forward-boundary vertices the chart plots. **Both edges (note 45, #157, 2026-08-31):** `WTENV.BAS` sweeps its discretionary items cumulatively twice — ascending fuselage station for the forward edge (line 330), descending for the aft (line 500), one subroutine called twice — and the port emitted only the first until note 45. `loading_envelope(project, aft=...)` is now the single owner of both, returning `EnvelopeVertex(weight, station, waterline)`; `loading_envelope_points` is its station-only projection, so no existing caller moved. The aft edge is a fifth `ConditionResult` appended after the four that existed, keys `aft_`-prefixed. **The ballast reference selection still reads the forward edge alone**, as the Ch 3 hand calculation does (WE-7), so no delivered quantity changes. Items tying on station are swept in data-base order; the manual's printed tie order is a function of its declared array size and is deliberately not reproduced (WE-4). **Ballast reference selection (M1-7/M1-11):** each of the three ballast references is the heaviest forward-loading vertex still within that point's weight/station limit (aft-gross = heaviest loading ≤ gross; fwd-gross = heaviest at/forward of the fwd-gross station; fwd-regardless = heaviest ≤ the regardless weight). When no vertex qualifies, the reference already meets the target weight, the reference already sits at/aft of the aft-gross limit, or the moment-balance station falls **outside the fuselage extent** (e.g. forward of the nose datum on synthetic over-gross concept databases whose loadings all sit aft of the forward limit), the ballast row emits an explicit `"(none — <reason>)"` marker (0 lb) instead of vanishing or printing a nonphysical station. The marker's label carries no number. When the station falls outside the fuselage, the moment-balance station and the extent it misses are value rows of their own (`<point>_moment_balance_station`, `fuselage_nose_station`, `fuselage_tail_station`), so an SI table converts them (#338; a number in a label never converts).
- **Derive-by-default (note 36 OV-1/OV-2, #97):** a blank `envelope.gross_weight` falsy-derives from the MTOW SSOT (`cg_cases.max_takeoff_weight`; safe against the G-14 reverse fallback, which reads this field only when it is non-zero) — before this a 0 put the gross corners at 0 lb, silently. The already-derive pairs are now *registered*: `mac`/`xlemac` (the `mac_reference` override-else-planform chain) and `fuselage_nose_x`/`tail_x` (the outline extent) carry `derived_from` + an `EXTERNAL_VALUES` resolver, so the oracle GUI shows the governing value beside each collapsed field.
- **The summary table (#95, C210-8 — owner extension, Weight & Mass results):** WTENV's on-screen table and its module CSV render through `report.summary_rows` → `report.weight_station_rows` — one row per point (Condition / FAR / Point / Weight / Station, plus **Waterline** for a result set that has one — note 45), pairing by the machine `LoadValue.key` (stems reduce over `_weight`/`_station`/`_waterline`/`_point`; the waterline routes by key rather than by `quantity`, since a waterline and a station are both lengths with the same empty dimension hint), so the loading-envelope vertices, the CG-limit corners and the summary weights fold from stacked value rows into their natural two-column shape; an unpaired value (a ballast `"(none — …)"` marker) keeps its full label and dashes the missing cell. Deliverable-format change, digests re-frozen with #95.

### payload_cases — Weight/CG Grid & Payload Cases (Step D5; modern, no `.BAS`)
- **FAR §:** none (a shared-input page, not a FAR condition).
- **Source:** none — a GUI-only page (`module=None` in `sloads/workflow.py`, same treatment as `aero_coefficients`).
- **Reads:** `Project.weight.items` (must be non-empty).
- **Crew and the payload-case rule (design note 75, #337):** the required crew is a `MINIMUM` row tagged `MassItem.required_crew` (23.25(b)(2), 170 lb each), so the minimum flight weight and every zero-fuel loading carry it. `validation._check_minimum_crew` warns `minimum_crew_missing` when no row is both crew and `MINIMUM`, and `crew_not_minimum` on a crew row of any other kind. Payload cases hold gross weight at the forward and aft limits with full fuel and the least payload that reaches gross, and MZFW at both limits (payload MZFW − OEW, Lomax Eq 14.1 p234) with fuel then added as required. A corner the rows cannot reach sits at the rows' extreme, stated, never ballasted.
- **The seeder builds to that rule (design note 76, #422):** `mass_distribution.place_payload` is the one corner solver. It spreads the fuel over the consumable rows in proportion (G-5) and places the payload with at most two units part-filled (a mirrored pair is one unit) so the CG sits on a target station. Where none does, it takes the rows' extreme nearest the target, and a payload larger than the rows is cut to the rows' total; both are stated. It never solves ballast. `payload_corner` is the note 75 corner: with an MZFW entered, `seed_flight_cases` writes `mzfw aft` / `mzfw fwd` (MZFW, no fuel) and `full fuel aft` / `full fuel fwd` (MTOW, the tanks full or `MTOW − OEW`), on the limit or at the rows' extreme. A corner whose extreme lies outside the envelope is not written, nor is one coinciding with a case already seeded. The envelope limit points (the D-27 flight points but `min weight`, and the three roled GROUND cases) keep their weight and station; `limit_point_loading` gives each the first real loading that lands on it, the MZFW payload plus fuel and then full fuel plus the least payload, and leaves a point neither reaches to the D-27 search. `mass_distribution.fuel_vector` is each case's CG path from its zero-fuel loading to the case, the usable-fuel rows scaled together; `report/content.weight_cg_plot_data` draws one dotted vector per fuelled case on the Weight/CG figure that the GUI page and both reports share. Gates G-76.1 … G-76.7 (`tests/test_payload_corners.py`).
- **No structural-reserve credit (design note 75 §5, #424):** a zero-fuel weight carries no usable fuel (Lomax §14.1 p233), and the structural reserve fuel of 23.343(c) / 25.343(a) is never selected, so no reduced-factor zero-wing-fuel case is owed. The minimum flight weight is `EMPTY` + `MINIMUM`: empty + crew, plus a `MINIMUM` usable-fuel row only where one is entered (the Appendix A airplane's 71 lb half hour, which its oracle prints; 23.25(b) is a ceiling). `validation._check_minimum_fuel_in_zero_fuel_weight` warns `minimum_fuel_in_zero_fuel_weight` on a `MINIMUM` usable-fuel row under a stated MZFW. `cg_cases.max_zero_fuel_weight_estimate` / `max_landing_weight_estimate` leave every usable-fuel row out. `mass_distribution.fuel_basis` states the minimum-weight rule, the reserve not taken, and the zero-fuel cases run ("not run; assumed not critical" when none is); the methods statement carries it into every report, METHODS.txt and every CSV and deck stamp, and WTENV's caption shows it on the Weight & Mass page.
- **Writes:** `Project.weight.cg_cases` — named `CgCase` rows (weight, xcg, zcg, the `analyses` the case is run for, a landing `role` where it is one of LANDLOAD's three, and — since decision **D-25**, schema v50 — an optional `loading`) entered once. **The loading is the mass state of every inertia load (design note 63 D-63.1, #289):** WINGINER, NETLOADS, `body_loads` and the balanced deck read the case's loading (entered, else the `derive_case_loadings` search) through `mass_distribution.wing_mass_state`, so there is one mass model per case and the `wing_mass` slice holds no mass of its own. `weight.max_zero_fuel_weight_lb` (MZFW, D-63.5, #292) is the third design weight beside MTOW and MLW (`cg_cases.max_zero_fuel_weight`, `0` = not entered, the estimate `max_zero_fuel_weight_estimate` = OEW + max payload offered and never written) and, when entered, `seed_flight_cases` appends up to four FLIGHT cases **with their loadings** (`cg_cases.MZFW_CASE_NAMES`: `mzfw aft`, `mzfw fwd`, `full fuel aft`, `full fuel fwd`) built by `mass_distribution.payload_corner` (design note 76, below); a corner that coincides with a case already seeded (D-25a's weight band, the search's CG tolerance) is not written. **The loading is entered on the case (design note 63 D-63.9, #290):** the Payload Cases group of the Weight & Mass Properties page renders each case's `loading` inside the case's own row — the discretionary rows aboard as a multiselect over the `DISCRETIONARY` items, a fraction widget for every row that may be partial (a consumable row aboard, a named discretionary row; `1` is whole and is not written), an optional ballast row with its own station and waterline, and the D-25a echo beside them (the loading's own weight and CG against the case's, in the display units, from `entered_loading` and the two tolerance owners). A case with no loading offers **Add loading**, which enters the searched loading *as found* (`mass_distribution.loading_definition_of`, so no load moves and every later edit is the user's); **Remove loading** takes it off again — both named clicks, so visiting the page attaches nothing (`tests/test_gui_journey.py`). The same page carries the read-only **Mass cases** table (`mass_distribution.mass_case_summary`: id, name, role, analyses, the entered W/Xcg/%MAC/Zcg, the loading's own W/Xcg/Zcg and whether the echo agrees, fuel aboard by the item `consumable` flag, payload, ballast lb and %, the wing panel and points per side, and the source — entered / searched / database — with its reason), and the Wing Loads page shows the per-case WING parts read-only (`wing_parts_summary`). Concept-mode validation warns `case_loading_missing` on a FLIGHT case whose loading the search derives but nobody entered (D-63.1; the two concept fixtures enter theirs).
- **Notes:** exists to stop the CG-envelope chart (WTENV) and the flight-envelope balance (FLTLOADS) from carrying two independently-edited copies of the same loading scenarios (the Phase-D GUI assessment's finding #2, "no enforced single source of truth for shared inputs"). Decision **G-3** finished the job: `FlightLoadsInput.cg_cases` (a derived copy kept in step by a *page* rather than by the model) and `LandingInput.cg_cases` (the one list that never joined the SSOT) are **removed**, each case states the `analyses` it is run for, and every consumer reads `sloads.cg_cases` rather than filtering for itself. Pre-v19 files carried the scenarios only under `flight_loads.cg_cases`, and the v46 hop tagged those `FLIGHT` and folded `landing.cg_cases` in as `GROUND` with roles from the canonical names; both hops retired at #93 with the rest of the migration chain, after the shipped fixtures were re-stamped through them (verified output-neutral, flight and ground sets identical on all six). **Decision D-25 (2026-08-15, schema v50) gave the case an explicit loading definition.** A `CgCase` states a weight and a CG — the corner of the weight/CG envelope, which is the real engineering input on a reference airplane — but not *what loading produces it*, so the mass model behind each case was **searched for**: `mass_distribution.derive_case_loadings` tries the `2^n` discretionary subsets of `weight.items` plus a ballast row solved from the residual, accepted only under the 10 % credibility gate, which reaches 7 of 18 shipped cases. `CgCase.loading` (`LoadingDefinition`) states it instead: `aboard` (the discretionary rows carried — `EMPTY`/`MINIMUM` rows are aboard by definition and naming one is rejected), `fractions` (a `consumable` row — or, since #292, any discretionary row: a part-filled hold — scaled to a partial value in `(0, 1]`; station and inertias unchanged, so the tank layout is preserved as G-5's burn-down preserves it) and an optional `ballast` row carrying its own waterline. Four rules go with it: the entered loading is **authoritative** and the case's `weight_lb`/`xcg`/`zcg` are a **checked echo** of it within `max(0.5 lb, 0.1 %)` and `0.5 in` — reported by `case_loading_checks` and as the `cg_case_loading_echo` / `cg_case_loading_invalid` findings, never absorbed by bending the loading (**D-25a**). A *searched* loading that carries no ballast has nothing to move it either, so the search accepts one only within the same `0.5 in` on station **and** waterline, and `case_loading_checks` holds it to that band rather than to machine precision, on every case, ground as well as flight; the check is stated under the oracle report's 2.2 case table, naming any case whose loading is not the case (**#300** — the search once tested the station alone, and `baron_58`'s `aft gross` flew a loading 4.12 in below the waterline every module read, `concept_regional_jet`'s `fwd max landing` one 2.16 in above it). Both seeds (`cg_cases.seed_flight_cases`, `seed_landing_cases`) search with `match_waterline=False`, since the waterline is the search's answer (D-26a): the waterline is no match test there, and a solved ballast sits on the candidate loading's own waterline rather than being solved from the placeholder, so the loading chosen never depends on the placeholder and re-seeding a case returns the same `zcg` (**#314** — ATR's `aft max landing` once seeded 141.56 and flew a loading at 140.93 closed by 1,007 lb of ballast 22.5 in above it). The remaining rules: the weight database stays the mass SSOT (**D-25b**); the slice is **optional**, with the subset search as the fallback, so every pre-v50 file behaves bit-for-bit as it did (**D-25c**); and the ballast-credibility gate applies to a *solved* ballast only — an entered one is an engineering statement and exports with its fraction stated (**D-25d**). `CaseLoading.entered` carries the provenance into the report's payload-case table, the page and `mass_case_rows`. Design note: [`../25_notes/25_d25_cgcase_loading_note.md`](../25_notes/25_d25_cgcase_loading_note.md). **Decision D-26 (2026-08-15) amended D-25's "the corner points stand" for the fixtures**: where a case is not a loading its own weight database can produce — measured at 15–60 in in station and 4–31 in in waterline on five of six shipped fixtures, and unreachable *by construction* where the heaviest case weighs exactly the all-up weight — the **case data is corrected to the database**, not bridged with ballast. Three rules follow: `zcg` is a derived echo of the loading rather than an independent corner point, since WTENV's envelope is weight against *station* and the waterline never had one behind it (**D-26a**); lumped payload rows are **zoned** (fwd/aft cabin and hold) preserving each fixture's discretionary `Σw`/`Σwx`/`Σwz`, because a database of two or three point masses admits exactly one loading at gross weight and the fwd/aft corner pair collapses (**D-26b**); and a database whose rows sum to exactly MTOW carries no usable capacity, so no two loadings weigh the same (**D-26c**). One consequence in the calc: a `LoadingDefinition` states which items are aboard, **not what the airplane weighs**, so `balance._ground_target` drops it when 23.473(a) re-weights a ground case to MTOW and falls back to the subset search — the one route that solves for weight as well as station. Every case of every shipped fixture now states a loading, and none of them carries ballast. Design note: [`../25_notes/26_pri5_fixture_loadings_note.md`](../25_notes/26_pri5_fixture_loadings_note.md). **Decision D-27 (2026-08-17) turned the fixture question round: the load analysis evaluates the weight/CG limits the user defines.** A FLIGHT case is a WTENV structural-limit point *by construction* — `cg_cases.seed_flight_cases` writes the four FLTLOADS.BAS prompts (aft gross, fwd gross, fwd regardless, minimum weight) plus one mid-envelope gross-weight case (`mid gross`), `weight_lb`/`xcg` the limit's own and `zcg` the closing loading's waterline (D-26a kept); the loading is **derived** (`loading is None` → the subset search with solved ballast under D-25d's 10 % gate), so "the case is on the limit" and "the database can fly there" stay two statements checked against each other. On the Appendix A airplane the seed reproduces CG1..CG4 (85.1 / 77.49 / 72.64 / 73.09) — it *is* Ch 3 p21's definition. The four type fixtures were reconciled to it: their fuselage-carried item stations were on a datum ~20–65 in aft of the wing polyline's (hand-entered, 2026-07-15), so every D-26 case sat 15–25 in aft of the entered `%MAC` aft limit; the stations were shifted onto the wing datum (empty CG at a type-plausible 18–35 % MAC; wing- and tail-tied rows untouched; the RJ's cabin/holds re-spaced), and every fixture case now closes with 0–8.5 % ballast and sits inside its envelope. Guards: `tests/test_cg_cases.py` (the fixture cases *are* the seed; every case inside its envelope; the ga6 reproduction) and the new `mass_item_outside_body` warning (`validation._check_mass_items_in_body`: a `fuselage`-carried item ahead of the outline's nose or behind its tail — the three-view's claim made structural; fore/aft extent only). Only `concept_heavy` still enters a loading (one case, one loading). Register: D-27 in [`../25_notes/03_resolved_decisions.md`](../25_notes/03_resolved_decisions.md). **An envelope point no loading can produce makes the envelope not valid, and it is flagged (#309, owner ruling 2026-09-27).** `mass_distribution.envelope_point_reach` tests each entered structural limit (`weight_envelope.structural_limit_points`: aft gross, forward gross, forward regardless — the one owner WTENV's own limits table reads) and each weight/CG case against the loadings the database can hold: every `DISCRETIONARY` row at any fraction up to its own weight, `EMPTY`/`MINIMUM` rows whole, ballast only inside the fuselage extent and within the 10 % credibility gate. At one weight the reachable CGs are an interval whose ends are WTENV's two edges filled to that weight (`weight_envelope.sweep_order`, the one owner of the sort), matched within the search's 0.5 in; beyond it the least closing ballast is solved exactly, segment by segment; a case with an entered loading is reachable by definition (D-25). Credible ballast counts because the Appendix A airplane needs it — its 3,400 lb gross is above its heaviest loading, and CG1's 78 lb is WTENV's own — and past the gate it does not. An unreachable point warns `envelope_point_unreachable` (the point, why, and the loadings' CG span at its weight) and is named under the oracle report's 2.2 case table from the same owner; FLTLOADS still balances the case's entered weight and CG, and no assembled case carries it. A case with no entered loading that the whole-row search cannot produce but part-filled rows reach warns `case_loading_search_missed` with one such loading (mirrored pairs carried equally) to enter; the search itself is unchanged. On the shipped fixtures the one unreachable point is `baron_58`'s forward-regardless limit (4,200 lb at 74.0 in, 2.85 in forward of the most-forward 4,200 lb loading); its `fwd gross` is entered as a no-ballast loading with two part-filled rows, and its database carries the [A] baggage (nose 300 lb, rear 400 lb). Guard: `tests/test_envelope_reach.py`.

### WTONECG — Weight & inertia for one configuration
- **FAR §:** 23.23 (load-distribution limits) / 23.29 (empty weight & corresponding CG); provides masses & inertias for dynamic/gyroscopic conditions. (User's Guide §4.3 also ties the module to 23.25.)
- **Source:** Ch 4, `WTONECG.BAS`.
- **Reads:** `Project.weight` items (component weights + x,y,z locations, own inertias) and `Project.weight.cg_cases` — **one loading per CG case** (design note 70 D-70.1, #382): each case's loading of record, entered on the case or searched (`mass_distribution.derive_case_loadings`, note 63 D-25), FLIGHT and GROUND alike; plus the all-rows sum. The original program computed the four structural-limit loadings ×2 for gear up/down; the gear-up variant is **not** produced — the data base carries no gear-up position (D-70.3, `gear_down=True` on every row, a stated limitation).
- **Writes:** per loading, total weight, CG (x,y,z) and mass moments of inertia (Ixx, Iyy, Izz, Ixz) in **both slug-ft² and lb-in²**, principal inertias and θ → one `ConditionResult` per CG case titled `Mass properties -- <case>`, then `weight_onecg.CEILING_TITLE` ("Database ceiling (every row aboard)") **last**; the same rows persist as `Project.mass.cases` (`MassCase.ceiling` marks the sum, v78). A case whose loading does not derive gets no row and is named in the ceiling condition's note (`baron_58`'s `fwd regardless`). **One owner** of "the mass properties of case X": `weight_onecg.case_mass_properties` (D-70.2); `basis_row` is the one representative row (the heaviest FLIGHT case, aft-most on a tie — `weight_onecg.mass_basis`, #333 ruling 4) every single-CG reader takes.
- **Validation:** Appendix A/B — CG and inertia for the example loadings.
- **Inertia basis (#512):** on `weight.inertia_basis = distributed` each loading's row, in the module view, `weight_mass.csv`, the report table and the stored `Project.mass`, carries the tensor of that loading's placed masses (`mass_points.place_rows`), which is the one the balanced cases close with and the `lra_mass` deck's cards sum to (design note 86 R-5, D-86.12). On `rod_estimate` it is the original program's sum over the items as points. The ceiling row is that item sum on either basis: Appendix A p137 prints it, and `weights_and_inertia(items)` is the oracle-locked function. Each condition's note names its basis. The item `mass` deck (`mass_cards`) is one CONM2 per item and says its inertia is not the airplane's. Guard `tests/test_mass_table_inertia_basis.py`.
- **Notes:** **`Project.mass` is derived data** (`derived.py`, #62 PB-1): `weight_onecg.refresh_mass` is its one writer, called by the oracle GUI after every persist and by gate G5's reduction, and every bundled example carries the derived block (`tests/test_derived.py` holds them bit-identical). **Until design note 70 the slice was the all-rows sum alone** — on every fixture but the Appendix A airplane the database *ceiling* (G-14), 43,308 lb against an MTOW of 36,817 on the ATR fixture, with an Ixx of 160,600 slug-ft² (wing fuel aboard) where the cases without fuel have 34,600 — and the Geometry page drew its gear angles at that CG. **Who reads it now (D-70.4…D-70.7):** `configuration.cg_estimate` takes `basis_row` and labels the case (`"Weight DB, aft gross"`; the ceiling only when no case row exists, labelled `"Weight DB, database ceiling"`), and the gear condition emits tip-back and overturn **per case** with the governing case named (minimum tip-back, maximum overturn); `cg_cases.seed_landing_cases` seeds its waterline placeholder from the same basis row (D-26a, #300); the report §2.2 prints one row per case (`oracle_sections._mass_properties_table`); the SELECT inertia advisory quotes the basis row's Iyy/IZZ beside the rod estimates when they are in use. **No load module reads it**: SELECT and ONENGOUT take each loading's inertia from `airplane_inertia` (design note 86 D-86.9), and on the rod basis ONENGOUT reads its mass-basis row through `case_mass_properties` (G-70.3); LANDLOAD reads the three roled `GROUND` weight/CG cases (M2-8/G-3); FLTLOADS reads the CG cases. Per UG Table 2.2 / §4.5 the suite's split was weight & CG → FLTLOADS and inertia → SELECT. **Own-inertia share (#385):** every condition states, per axis, the percentage of IXX/IYY/IZZ the rows' *own* inertias supply (`ixx_own_inertia_share` …, a diagnostic, never a load); the GUI block caption (`oracle_app.results.weight_onecg_advisory`) names a data base with none as **transfer-only**, since Appendix A's IXX 1201.5 needs the ga6 rows' own terms. **Figures (#388):** the page and report §2.2 draw the weight data base on the airplane — the mass three-view (`oracle_sections.mass_view_figures`, pre-run: `mass_plan_view` / `mass_side_view` / `mass_front_view`), one bubble per row with its area the row's weight (`Series.sizes`, honoured by both renderers), the marker shape by loading kind, the airframe through the airplane three-view's owners, each loading of record's CG and the ceiling marked (design note 70), and the structural CG limits where the frame carries a station axis; it replaced the one-dimensional item-station figure. Component inertia = transfer (parallel-axis) of each item about the airplane CG. Conceptually the same machinery as the engine/rotor inertia in `engloads`, at airplane scale — but ENGLOADS does **not** read `Project.mass` (it is standalone, UG Table 2.2).
- **Implementation notes:** modules stay pure (`run → ModuleResult`); the persisted `Project.mass` slice (added at Step C6 with SELECT/LANDLOAD) holds the weight/CG/inertia results. `WTESTIMA`/`WTONECG` results are a **property table**, so they render via `report.results_to_rows` / `module_text_report` (not the engine-specific `load_cases_to_rows`). The UI offers an SI **output** toggle: a weight is pounds-*mass* and converts to kg, distinguished from a pounds-*force* load (→ N) by `LoadValue.quantity="mass"`; inertia (slug-ft²/lb-in²) → kg·m², CG positions in→mm, angle (deg) unchanged. Inputs are entered in Imperial. See `units.py`. **`Project.weight` merge-write rule (fixed Step D4.7; extended Step D5):** `WeightInput` bundles `estimation`/`items`/`envelope`/`cg_cases`; every writer that owns only one of the four (the Estimation group → `estimation`, the Items grid and its seed → `items`, the CG Cases group → `cg_cases`; the tab names this sentence carried until #386 were the retired front-end's) must reconstruct `WeightInput` with the *other three* read from the current `project.weight` and passed through unchanged, never omitted — an omitted field silently resets to its dataclass default (`None`/`[]`) on save. Only `weight_envelope.py` (the `envelope` owner) sets all four explicitly by design.

---

## Phase 2 — Geometry & speeds

### WINGGEOM — Aerodynamic & surface geometry
- **FAR §:** geometry basis for 23.301+ airloads.
- **Source:** Ch 5, `WINGGEOM.BAS`. Largest module — runs once per surface.
- **Reads:** planform inputs per surface (root/tip chord, span, sweep, dihedral, incidence, station offsets) for: wing, horizontal & vertical tail, aileron, flap, elevator, rudder, tabs (the original keeps a `*GEOM.INP/.OUT` per surface).
- **Writes:** derived geometry per surface — MAC, XLEMAC, area, aspect ratio, spanwise station table, control-surface hinge geometry → `Project.geometry.surfaces[<surface>]`.
- **Validation:** Appendix A/B — MAC=69.246, XLEMAC=63.641 (wing) and the per-surface area/MAC tables.
- **Notes:** Many downstream modules read `geometry.surfaces`. Model surfaces as a list keyed by surface name so one calc serves all. **Step G1:** WINGGEOM (the `wing_geometry` module) no longer has its own page — it is folded onto the single **Geometry** page (`configuration_layout.py`, `FOLDED_MODULES`), whose "Lifting-surface planforms" section is the surface polyline editor. Has graphics: the top-view planform outline per surface (`sloads.modules.wing_geometry.surface_top_outline`, a presentation-only helper — no new `ConditionResult`), reused by the Geometry page's three-view for the wing outline. **Boundary-line resolution (note 54 D-54.1, v65):** the integrator runs on `tail_geometry.resolved_surfaces` — a control surface (elevator/rudder/aileron/flap, `tail_geometry.CONTROL_PARENT`) entered without its own trailing edge derives it from the parent's over the control's span (the two are one physical line, #25), and an entered tail-group control TE off the parent's is refused; every other consumer of a control polyline (AIRLOADS' Schrenk pass, the report's planform figures) reads through the same resolver.

### STRSPEED — Design speeds & maneuver load factors
- **FAR §:** 23.335 (design airspeeds), 23.337 (limit maneuver load factors), 23.333.
- **Source:** Ch 6, `STRSPEED.BAS`.
- **Reads:** `Project.weight` (W, W/S), `Project.geometry` (wing area — the `speeds.wing_surface` planform integral, resolved by the single owner `derived_geometry.planform_area_sqft` (#70); `speeds.wing_area_sqft` is the fallback reached only when no such surface exists, and is display-only in the GUI while one does), **`Project.aero_coeffs.clmax_clean`/`clmax_flap`** (the maximum lift coefficients — the single stall-speed source; VS/VSF = `√(295·(W/S)/CLmax)` at the design weight, M1-1b, User's Guide p7-5, so STRSPEED `requires` aero_coeffs), category (normal/utility/acrobatic, or **concept `"C"`** — see Notes), chosen speeds, **`occupants`** (Step E1; total souls on board — not used by the load calc, drives the FAR 23 applicability check), and the **operational-limitation targets** (Step M2-10: `no_yellow_arc`, `target_vne`/`vno`/`vmo`/`mmo`/`vfe` — advisory only, see Notes).
- **Writes:** minimum-required & chosen V_A, V_C, V_D, V_S, gust speeds; limit maneuver load factors n1/n2 (pos/neg) → `Project.speeds`. **Advisory (no persisted result):** the preliminary Subpart-G operating-limitation placards (VNE/VNO/MNE + VMO/MMO + VFE) and any operational-target feasibility (Step M2-10) — a read-only advisory rendered on the Design Speeds page, never a load deliverable.
- **Validation:** Appendix A/B printed design-speed table and load factors (normal n=+3.8).
- **An entered value that is replaced is stated (#477):** a chosen speed or load factor below its regulatory minimum is raised to it, and a chosen VA above VC is held at VC. `structural_speeds.replaced_entries` names the field and both numbers, in the result's note and as the `chosen_value_replaced` consistency warning; a difference inside `ROUNDING` (the tolerance of a printed figure) is an entry typed rounded and is not named, and a blank or zero entry is no entry. Gate: `tests/test_structural_speeds.py::test_an_entered_design_value_that_is_replaced_is_stated` (`concept_regional_jet` enters VF 160 kt where 169.6 kt is the minimum).
- **Notes:** **The design weight `W` is a collapsed override of MTOW since v80** (design note 71 D-71.2, note 36 OV-1): `speeds.weight_lb` blank derives `cg_cases.max_takeoff_weight` through the one owner `structural_speeds.design_weight_lb`, which STRSPEED, the flap module's 23.345 cases and the V-n balance all read; a typed value governs and is warned (`mtow_representation_drift`); every fixture derives. Category drives the maneuver load-factor formula (23.337: n=2.1+24000/(W+10000), capped 3.8/utility 4.4/acrobatic 6.0; negative −0.4× positive for normal/utility, −0.5× for acrobatic — UG Table 7.1). **Dive speed VD (23.335(b), M1-1):** enforced as `VD ≥ max(K_d·VCmin, 1.25·VC)` — **both** minimums, with the K_d term applied to the *minimum* cruise VCmin (STRSPEED.BAS `V2DMIN=K2·V1CMIN`). On the no-chosen-speeds path K_d·VCmin governs (Appendix A p158, Cat N: 198.53 kt; `test_vd_floor_no_chosen_speeds`); the worked chosen-speeds case (p159, VD 212.5) clears both floors. Concept mode (Cat C) keeps only the absolute 1.25·VC floor and reports K_d·VCmin as advisory. **Dive-speed basis (F25-2):** 14 CFR 25.335(b) offers two routes *disjunctively* — the speed ratio `VC/MC ≤ 0.8·VD/MD` (= `VD ≥ 1.25·VC`) **or** a minimum Mach margin `MD ≥ MC + margin`; 23.335(b)(4) has the same structure. `speeds.vd_basis` (`VdBasis.SPEED_RATIO`, the default, or `MACH_MARGIN`) selects. The margin route is a Part 25 rule and is read on the **Part 25 basis** (`Project.is_part25`, design note 80 D-80.8; Part 25 requires category C) and requires a non-zero shoulder altitude and a `chosen_vd`; on it the 1.25·VC floor does not apply, and the value it would have imposed is reported so the two routes stay comparable. Margin policy has one owner, `resolve_mach_margin`: default 0.07 M, 0.05–0.07 M only with `speeds.mach_margin_basis` (a written rational analysis crediting automatic systems, 25.335(b)(2)) and flagged everywhere it appears, below 0.05 M refused. A chosen VD short of the margin is raised to meet it. Every margin-route output states that only the (b)(2) Mach term is evaluated — the (b)(1) upset criterion is not implemented, so the check is not a sufficiency demonstration. **`speeds.vb_kt`** (rough-air speed, 25.335(d)) is accepted and checked for 25.335(a) ordering against VC only; the full `VC ≥ VB + 1.32·U_ref` margin needs the 25.341 reference-gust schedule and is deferred to F25-1. Regulation text: `reference/14CFR_25_335_design_airspeeds.md`, `reference/14CFR_MC_MD_speed_margin.md`. **Concept mode (`category="C"`, Step C0)** bypasses the GA-only 23.337 formula and cap entirely: it requires explicit `chosen_n`/`chosen_nneg` and uses them verbatim (no FAR floor), so >12,500 lb concepts are not forced to a meaningless GA limit; the VC(min)/VD(min) coefficients become out-of-band advisories. `Project.is_concept` is the single concept read-point. **Certification basis (design note 80):** `Project.certification_basis` (`part23`, the default and never written, or `part25`), read only through `Project.is_part25`, is a separate axis from the category; Part 25 adds the rows of `sloads.basis.PART25_ROWS` and nothing else, and every deliverable states the basis in the methods statement. Part 25 with category N, U or A loads, is flagged, and every registered runner refuses it by `Project.basis_problem`. **FAR 23 applicability (Step E1):** the pure `sloads.far23_applicability(project)` helper (`sloads/applicability.py`) compares the design gross weight (the MTOW SSOT via `cg_cases.max_takeoff_weight` — decision **G-14**; the Weight DB *total* is not that weight — on the shipped fixtures it stands up to 1,800 lb above MTOW, so reading it on the `speeds.weight_lb`-unset branch applies the rule at an upper bound) and passenger-seat count (`occupants − crew`, where `occupants` seeds from the Weight Estimate seat count when unset and `crew` is the user-set `WeightEstimationInput.crew`, default 1) against the non-commuter FAR 23 tier (12,500 lb / 9 seats; limits in `constants.py`, commuter tier dormant) and returns structured `Exceedance`s — none on GA inputs. `app_shell.components.render_applicability_banner` surfaces them on the Dashboard + definition pages with a non-blocking "Switch to Concept" action that seeds `chosen_n`/`chosen_nneg` from the computed 23.337 factors. STRSPEED also computes Mach limits at altitude (`T = 59 − 0.003566·h`; `a = 29.02·(T+459.4)^0.5`), so it overlaps MACHLIM — keep the shared atmosphere/Mach helper in one place. Feeds MACHLIM, FLTLOADS, AILERON, FLAPLOAD (UG Table 2.2). **Operating-limitation implications (Step M2-10, advisory):** the design speeds bound the eventual Subpart-G operating limitations; `operational_implications`/`operational_placards` derive the preliminary placards — **both families** shown (recip yellow-arc: VNE=0.9·VD, VNO=min(VC, 0.89·VNE), MNE=0.9·MD; turbine/no-yellow-arc: VMO=VC, MMO=MC; common VFE=VF) per 14 CFR 23.1505/23.1511 and Ref 1 p47 (`reference/14CFR_operating_limitations.md`). Optional operational **targets** invert the ladder into required design minima (`operational_target_checks`: VNE⇒VD≥VNE/0.9; VNO⇒VC≥VNO and VD≥VNO/0.89/0.9; VMO⇒VC≥VMO; MMO⇒MD≥MMO+the resolved Mach margin (F25-2 — `resolve_mach_margin`, default 0.07; formerly a hardcoded 0.05); VFE⇒VF≥VFE) and **warn-only** on infeasibility — never mutating a design speed or load. Infeasible targets also surface on the dashboard via `validation._check_operational_targets` (`operational_target_infeasible`, page `structural_speeds`). Display/validation only; the FAR23 loads path is unchanged. **Read-through (Step D4.4):** the design weight is read from `Project.weight.max_takeoff_weight_lb` (the MTOW SSOT, never the Weight DB total — G-14) rather than asked for a second time; likewise wing area from `Project.geometry`'s wing surface, and WTENV's `gross` weight the same way. A page whose upstream slice is not populated says which page owns it rather than falling back to an Appendix-A-shaped literal default. (The read-through was built in the front-end that retired at #270; since #266 the field registry declares the ownership and one renderer honours it.)

### MACHLIM — Mach limit lines
- **FAR §:** 23.335(b) high-speed limit; compressibility.
- **Source:** Ch 6, `MACHLIM.BAS`.
- **Reads:** `Project.speeds` (the design speeds, from which MC/MD are derived — F25-2), altitude range.
- **Writes:** Mach-limited speed vs altitude (the V-M limit line) → `Project.speeds.mach_limit`. **Outputs are MNE and the V(MC)/V(MNE)/V(MD) lines only.** `MACHLIM.BAS` also computes `MFC = 1.2·MD` and its per-altitude `V(FC)` — Appendix A p160 prints MFC 0.4836 — and both are **withdrawn from scope** by owner directive (#79, C210-19): flutter substantiation is 23.629, not a design load, and the symbol is read as §25.253's VFC/MFC, a different quantity. Not a correction — the printed figure stands; registered in [`../20_theory/02_approved_corrections.md`](../20_theory/02_approved_corrections.md) §Withdrawn from scope, and guarded by `tests/test_mach_limit.py::test_no_shipped_module_computes_a_flutter_clearance_speed`.
- **Validation:** Appendix B (high-altitude twin) Mach-limit table.
- **Notes:** Only material for high-performance/high-altitude airplanes (Appendix B). Graphics: V vs altitude limit line. **Step E7 (Speed–Altitude Envelope consolidation):** the page is retitled **Speed–Altitude Envelope**. MC, MD and the shoulder altitude are now READ from `Project.speeds` (via `structural_speeds.design_speed_values`) instead of re-entered — only the max operating altitude and the increment remain as page inputs (removing the Step D5 duplicate MC/MD/shoulder entry). The chart becomes a transport-category-style speed–altitude flight-limits diagram: **altitude on y**, a **KEAS/KCAS/KTAS** selectable x-axis (via the new `constants.convert_airspeed`), a thin constant-Mach fan, and the design-speed boundary drawn EAS-limited (constant) below the shoulder and Mach-limited (V=M·a·√σ) above it, so VC/MC and VD/MD kink at the shoulder like a placard chart. All chart speeds are design *limit* speeds (a speed boundary, not a load deliverable — the ULT rule does not apply). Display-only + one new pure helper; no change to `mach_limit_lines`' calc. **F25-2 (schema v40): MC/MD are no longer stored.** `MachLimitInput` carries only the shoulder/max altitude and the increment; `mach_limit_lines(inp, mc, md)` takes MC/MD explicitly and `structural_speeds.design_speed_values` is their sole producer on every front-end. They used to be persisted here *and* recomputed by the Streamlit page (which ignored the stored pair) while the registry/CLI path honoured them, so one project reported two different MNE depending on how it was run. Migration hop `_v39_mach_limit_mc_md` drops the dead keys; `test_mc_md_come_from_strspeed_on_every_front_end` is the drift guard. **#52 (schema v55): the shoulder altitude is not stored here either.** `MachLimitInput` carries only the max operating altitude and the increment; `mach_limit_lines(inp, mc, md, shoulder_altitude_ft)` takes the altitude from `speeds.shoulder_altitude_ft`, its one home, the same way it takes MC/MD — the second persisted copy let the table's first row and the Mach numbers on it come from two different altitudes. Hop `_v54_one_shoulder_altitude_one_airplane_length` folds a legacy file's MACHLIM copy in (it governed every table ever produced, so it wins a disagreement, with a warning naming both values).

---

## Phase 3 — Aero coefficients & flight envelope

### TAU — Lift-curve-slope correction (built, folded into `airloads.py`)
- **FAR §:** supports 23.301 airload distribution.
- **Source:** Ch 7, `TAU.BAS` (curve-fit p407).
- **Reads:** wing aspect ratio (from the planform) + `AeroSurfaceInput.taper_ratio`/`tip_ratio`.
- **Writes:** τ correction factor for the wing lift-curve slope (the `_tau` helper in `airloads.py`; the per-surface value is also overridable via `AeroSurfaceInput.tau`).
- **Notes:** Not a separate module — implemented as the `_tau` quartic curve-fit (in taper ratio, interpolated by tip ratio per ANC(1) 1938) inside `airloads.py`, exactly as the original folds `TAU.EXE` into AIRLOADS.

### AIRLOADS — Spanwise lift distribution (built; AIRLOAD4 swept branch built in C7)
- **FAR §:** 23.301 (loads), 23.321+ (flight loads), 23.347+ asymmetric.
- **Source:** Ch 7, `AIRLOADS.BAS` (low speed); Ch 12, `AIRLOAD4.BAS` (sweepback, high Mach) — both in `modules/airloads.py`, the swept branch auto-selected by `use_airload4` when 25%-chord sweep > 15° or design Mach > 0.4. **Mach threshold (M1-8):** Ref 1 (Ch 12) says *"Mach >.4"*, the User's Guide §9.1/§10.1 says *"0.5"*; we keep Ref 1's conservative **0.4** (no `.BAS` oracle exists — selection was an operator choice). See `docs/20_theory/00_theory_sources.md` (AIRLOAD4 row).
- **Module:** `modules/airloads.py` (registers `"airloads"`).
- **Reads:** `Project.geometry` (wing planform polylines & strip count) + `Project.aero` (`AeroSurfaceInput`: section slope `mo`, taper/tip ratio for TAU, spanwise `twist` table, `target_cl`, the C7 `sweep_deg` / `design_mach` AIRLOAD4 triggers, and the optional `flaps_down` group: the same `twist`, `profile_drag` and `section_cm` tables in the landing configuration).
- **Writes:** the spanwise additive + basic + combined `c·cl` distribution (the `SpanwiseTable`) returned as a `ModuleResult`, carried on the persisted `Project.aero.spanwise` field.
- **Validation:** Appendix A spanwise tables (additive `CC(LA1)`/`C(LA1)`, basic `Awo`/`CC(lb)`/`Clb`, p161-163) within ±0.1%; concept closure (integrated `∫c·cl dy` recovers the target CL). AIRLOAD4: reduction invariant (sweep 0 / low Mach ≡ AIRLOADS exactly) + swept-CL closure `recovered_cl ≈ target_cl` for Λ≠0 (**M1-3**: the `COL20 = COL19/CLCOL19` renormalization applied to the *combined operating* distribution — sweeps twist too — so no lift is lost; deliverable path re-applies it per condition at that condition's CL) + a **listing-traceable** COL18/COL19/COL20 per-station reconstruction; at CL 0, where that divide is 0/0, the factor is its limit, one over the swept unit load's CL, so the curve is the basic load on its neighbours' scale; the printed Appendix B swept spanwise oracle is deferred to a mini-step (no legible swept fixture).
- **Notes:** Schrenk additional-lift method (average of planform-chord and elliptic distributions). Per UG Table 2.2 AIRLOADS↔SELECT is **iterative** (SELECT names the critical conditions, AIRLOADS computes airloads at them); the shared model lets a module both read and write the critical-load set (wired with SELECT). The basic-distribution cosine fairing across a flap/aileron discontinuity (p47) is not applied, as Appendix A's own landing run (p173) does not (design note 89 D-89.4).
- **Flaps down (design note 89):** the same method on the landing section data. `airloads.aero_at_point` is the one owner of which data a V-n point flies, and every wing air load at a V-n point asks it. A flaps-down point with no landing data, or with one of the three tables blank, is refused by name; a point in neither coefficient set's configuration is refused as a stale matrix. Oracle: the landing run, Appendix A pp. 173-178 (`tests/test_flaps_down_wing.py`). The warnings `landing_section_moment_mismatch` and `landing_section_drag_mismatch` compare the section data with the flaps-down coefficient set: the pitching moment within DATCOM's flap moment error, and the flap's drag within half the induced drag of the span load the flap adds, which a set built without that drag misses by all of it. SELECT's flaps-down wing conditions are its own paragraph.
- **Derive-by-default (note 36 OV-2/OV-4/OV-8, #97):** a blank `aero.surfaces[].taper_ratio` falsy-derives as the paired planform's tip/centreline chord ratio and a blank `tip_ratio` as the surface's `tip_cap_width_in`/semi-span (schema v56; the polylines end square by construction), resolved once in `airloads.resolved_tau` — the pre-fix blank hit the TAU fit's pointed-wing knot (τ = 0.206209) on any tapered planform, silently. An entered ratio or `tau` overrides. `airloads.resolve_aero_surfaces` additionally supplies a schema-default `AeroSurfaceInput` per **symmetric** geometry surface with no same-name aero row (the C210-29 seed half, per name; geometry values only), so an unpaired tail planform is analysed instead of skipped — this appended the htail/vtail spanwise views on the four fixtures that carry unpaired tails (`csv/airloads`/`txt/airloads` digests re-frozen; every other channel byte-identical). The wing aspect ratio has one owner, `derived_geometry.planform_aspect_ratio` (OV-5), called by both strip sweeps.

### FLTLOADS — Flight envelope (V-n) **+ balancing tail loads**
- **FAR §:** 23.333 (flight envelope), 23.337, 23.341 (gust), 23.345 (flaps), 23.421+ (balancing/horizontal tail loads), 23.423.
- **Source:** Ch 8, `FLTLOADS.BAS`. UG Table 2.1: *"Balancing calculations for flight envelope."*
- **Reads:** `Project.speeds` (STRSPEED — VA/VC/VD/VF, MC/MD and the limit load factors via the shared `maneuver_load_factors`); **`Project.flight_loads`** (`FlightLoadsInput`) for the balance geometry scalars `mac`/`wing_area_sqft`/`xw`/`zw`/`xtc`/`xtf`, the reference Mach `mn`, the altitude list and the four weight-CG cases (`CgCase`) — **`mac`/`wing_area_sqft`/`xw`/`zw` are derived from `Project.geometry` (Step M2-6), not stored**: MAC/S/XW from the WINGGEOM wing surface (`XW = XLEMAC + 0.25·MAC`), ZW from the parametric wing (`root_waterline_z + Y_MAC·tan(dihedral)`), resolved at the point of use by `sloads.derived_geometry.require_wing_reference` (design note 69 D-69.3), GUI read-only; `xtc`/`xtf`/`mn`/altitudes stay this page's own input; and **`Project.aero_coeffs`** (`AeroCoefficientsInput`, Step D4.1) for the airplane-*less-tail* aero-coefficient polynomials (`AeroCoeffSet`: CL(α), CD(CL), CM(α) + stall CLs) — `.cruise` (flaps up, balanced at every altitude) and, when present, `.flaps_down` (balanced at sea level only, FLTLOADS.BAS line 3000). `Project.aero_coeffs` is the single owner of these coefficient sets; the Airplane-section **Aerodynamic Data** page (workflow key `aero_coefficients`,
retitled in the Airplane-phase GUI usability pass — the per-surface spanwise
Schrenk aero, `Project.aero`, stays on the Wing Loads page next to the load
distribution it drives, cross-linked from both pages) writes it (`flight_envelope` only reads it) — before Step D4.1 they were carried inline as `FlightLoadsInput.configurations`, a list of `AeroCoeffSet` keyed by `flaps_down`; older project files migrate automatically (`io._legacy_aero_coeffs_from_flight_loads`). **As built (C2):** the aero polynomials come from the Ch 7 aero-coefficients program and are entered as input (AIRLOADS/C1 does not yet emit them); the CG cases are entered explicitly (seeding them from `Project.weight.envelope`/WTENV is a later refinement), so the original data-flow's `Project.mass` read is not needed for the balance. **Step D5:** the four weight-CG cases are no longer edited on this page — they are the shared `Project.weight.cg_cases` the **Weight/CG Grid & Payload Cases** page owns. **Decision G-3b** removed the derived copy that kept them in step: `FlightLoadsInput.cg_cases` is gone, and `build_envelope`/SELECT/WINGINER/NETLOADS/BALLOADS read the `FLIGHT`-tagged set through `sloads.cg_cases` — a plumbing change, pinned per fixture to reproduce the pre-hop list exactly. The altitude list, previously a single-altitude widget touching only `altitudes_ft[0]`, is now a fully-editable list on this page (multi-altitude V-n); the calc loop (`for alt in fl.altitudes_ft`) already supported more than one entry since Step C2. **Step G4:** when `aero_coeffs.fuselage_moment` is enabled, `build_envelope` adds its Munk `dCm/dα` increment (ΔM1) to each config's M1 on a local copy (stored coefficients untouched, Glauert factor applies automatically); off by default so the GA/twin oracles are bit-for-bit unchanged. `sloads.fuselage_moment.estimate` derives the increment from `Project.geometry.fuselage` + the wing S/MAC with Lamb's closed-form apparent-mass factor (TR-184 Table I and DATCOM Fig. 4.2.1.1-20a as its oracles since 2026-10-19); **no shipped page or CLI target calls it** — the one front-end since #270 takes `d_cm_dalpha` as an entered value, so a concept project hand-enters what the estimator could state (the Aero Coefficients page review's first item). **M4-5 (decision D-10):** the coefficient polynomials are now **evaluated in one place** — `sloads/aero_curves.py` (`lift_cl`/`drag_cd`/`moment_cm`/`clmax_curve`), which `_balance` calls, so the Aerodynamic Data page's plotted curve and the balance that produces the loads cannot drift apart (the Glauert factor is passed as `(g, gmn)` rather than a pre-divided ratio, keeping the FLTLOADS arithmetic order bit-for-bit). The same module builds the page's CL–α / drag-polar / CM–α curves with the balanced V-n points overlaid — recovered from each point's *dimensional* output (`L = LZW·cosα − DX·sinα`, `CL = L/(Q·S)`; likewise CD and CM from `M(W+F)`) rather than re-evaluated — plus two closure metrics: **recovered CL** (that recovery vs the polynomial; algebraically identical within a converged point, so a **drift guard** at 1e-9, not a numerical result) and the **stall-clamp margin** (no balanced point may sit above its Mach-adjusted stall CL by more than the balance's own 0.005 band — this one has content: it fails when the dynamic-pressure iteration never reaches the stall line, e.g. because the Mach cap binds first). The coefficient-*entry* checks (`aero_clmax_unreachable`, `aero_lift_slope_sign`, `aero_drag_negative`, `aero_drag_polar_shape`, `aero_clmax_neg_sign`) are `sloads.validation` warnings tagged `aero_coefficients`; there is deliberately **no moment-slope check** — a positive M1 is the normal airplane-less-tail state (the tail is what makes the airplane stable) and every shipped fixture including the Appendix A oracle carries one.
- **Writes:** the full balanced V-n matrix (one `VnPoint` per condition × CG × altitude: V, NZ, α, G, CL, M(W+F), LZW, **LT**, DX) and the balancing tail load per point → **`Project.envelope`** (`EnvelopeResult.vn` + `.tail_balance`), consumed by SELECT. The pure entry point is `flight_envelope.build_envelope(project) → EnvelopeResult`; `run(project)` returns the per-point `ModuleResult`. **`VnPoint.case_refs` is a list (schema v64, note 44 OR-200):** SELECT stamps each point with the `CaseRef` of *every* critical condition it was selected for, appended in emission order (wing, htail, vtail, fuselage). It was one slot until 2026-09-07 and a point is routinely selected more than once — on `ga6_normal` V-n case 14 is VT-01, VT-02 **and** VT-03, case 74 is HT-03 and HT-09, case 110 is W-03 and F-01 (case 30 until #164 put the fixture at three altitudes) — so the single slot kept only the last write. Nothing read the field outside serialisation, which is why it is a latent defect fixed at its first reader rather than a shipped one. `_stamp_case_refs` clears before appending, so stamping one envelope twice is the same as stamping it once.
- **Published (note 44 §23, OR-194 … OR-201):** the matrix is the oracle report's **Appendix A**, one row per balanced point, over two column groups — the flight state (CG, config, altitude, case, condition, V, NZ, α, G, CL) and the balancing loads with the case ids each point was selected as (M(W+F), LZW, LT, DX, NX, W/F/HT/VT). The split is by column group and never by row: nineteen columns do not fit A4 landscape at any size the renderer sets (measured 662.7pt against 424.9pt), and the file beside it, `<project>_vn_conditions.csv`, carries all nineteen in one flat row. It reproduces Ref 1 Appendix A p179-185 with three additions the owner asked for — the CG id, the altitude and the configuration as *columns* rather than as block headings — and one the analysis needs: **NX**, the inertia drag factor `−DX/W` the drag leaves the balance as (`aero_curves.inertia_drag_factor`, the one owner `select` and `wing_inertia` both read). **NX is `−(DX − T)/W`**, `T` the point's thrust (zero power-off), printed beside it. - **Power on (design note 21 §10, P-13…P-19, #226):** the one owner is `sloads/power.py`. `AeroCoefficientsInput.power_cases` is `"off"` (the default, the oracle's output: every point thrust-off, the airplane in longitudinal equilibrium by d'Alembert) or `"off_and_on"`. With both, each flaps-up V-n point gains a `-P` twin (`power.POWER_SUFFIX`) at the same `(n, V)`, re-balanced with every engine at its P-14 rating `T = η·P_MC/V_TAS`, capped per engine by the momentum-theory static thrust and not by the drag. The thrust acts along the entered thrust line (P-17; blank is the `x` axis), so its moment about the CG enters the pitch balance and its normal component the `nz` equation. `VnPoint` carries `power_state` and the thrust. SELECT runs each search again over the `-P` labels, so an OFF pick cannot see a `-P` point, and the balanced deck delivers both sets. Zero thrust and the rating are 25.321(b)'s two critical thrust values: `LT` is linear in `T` (note 21 §10.2a), so no intermediate case is owed. A project whose engines enter no `max_cont_hp` (a jet) is refused `"off_and_on"` with the reason and states zero thrust (P-19). The DATCOM power-effects estimator (slipstream, `N_p`, `Δε`, `q_h/q`) is not modelled (note 21 §8 step 1, parked). Gates G10-1…G10-8: `tests/test_power_on.py`.
- **Validation:** Appendix A "V-n Data" p179-180 — the cruise balanced matrix per CG case. The AoA balance converges NZ only to ±0.005 (FLTLOADS.BAS line 4130), so low-load-factor quantities carry ~0.5% noise; LT and the corner speeds/load factors match tightly. **The shipped `ga6_normal` fixture balances at Appendix A's own altitude set, 0 / 12,000 / 18,000 ft (#164, 2026-09-20)** — the manual picks five of its six critical wing conditions at 12,000 ft, and until #164 the fixture carried sea level alone, so every delivered case stated `0 ft` while the loads reproduced; the SELECT oracle (`tests/test_select.py`) reads the fixture as shipped and guards the list, so the oracle can never again pass on an altitude set the fixture does not deliver.
- **Convergence (#33, 2026-08-22):** each balance states how it ended. The angle-of-attack iteration has one acceptable end and **refuses** otherwise (`SolverFailure`, `sloads/convergence.py`) — before this it returned the angle it gave up at, so a CG the airplane cannot trim at produced a point labelled 1 g that was not (measured: NZ 0.658, on into SELECT and the decks). The dynamic-pressure iteration has a second acceptable end, **clamped**: the Mach cap pins the true airspeed, `q` reaches a fixed point off the stall line and no further trip can move it. That is stall-limited flight, which **23.333(b)** excludes from the manoeuvring envelope (decision **D-30**), so the point is reported with its state rather than refused; `EnvelopeResult.clamped_cases`/`is_clamped` carry it, derived and never persisted. On the shipped fixtures the clamped set is `baron_58`'s corner A and C at 20,000 ft at `fwd gross`, reached at its POH limit of 4.2 g (#331; SELECT governs on neither) — the ATR's Mach-capped 25,000 ft corners left with #260's redrawn wing; `tests/test_convergence.py` pins the shipped set and also exercises the state on that airplane balanced at 35,000 ft, and the Aerodynamic Data page's stall-clamp margin flags the same rows — pinned to agree, so #32's marker reads one owner. Bit-identical to the pre-#33 spin-out (all pins and the frozen digest unmoved) and 4.3× faster on that fixture.
- **Notes:** Graphics: the V-n diagram, plus (Step G5) a **Trim & Stability** tab — `flight_envelope.trim_sweep()` re-runs the balance at ~15 interpolated CG stations for the BAL A/C/D 1-g trim loads (balancing tail load vs CG), and a static-margin sweep (`SM = NP − CG`, %MAC) from the Configuration tail-volume neutral point. It adds no load equations (a swept station coinciding with a CG case reproduces `build_envelope`'s BAL load exactly), and its tail loads are shown **LIMIT**, like every other load in the suite (note 49 OR-116). Faithful port of FLTLOADS.BAS subroutine **3900** (iterate AoA to the required load factor, then dynamic pressure to the Mach-adjusted stall line; Glauert compressibility `G/Gmn`; CLmax-vs-Mach curve) and **4864** (gust load factor, FAR 23.341). Balancing tail load `LT = [M(W+F) + LZ·(Xcg−Xw) − DX·(Zcg−Zw)]/(XT−Xcg)` with *approximate* tail CP (`XTC`≈5% tail MAC flaps-up, `XTF`≈25% flaps-down; Ch 8 "Assumption"). Covers the **cruise** maneuver+gust corner set (20 conditions, lines 1000-1594) plus the flapped LANDING/ENROUTE corner set (subr 3000; added with SELECT, C6); both share the balance engine. In the flapped set the `BAL 1.4VSF` point balances at **1.4× the 1-g flaps-down stall (`STALL 1GL`) speed** — FLTLOADS.BAS p300–302 saves the STALL 1GL speed — reproducing Appendix A p181 LANDING CG5 case 89 (V 83.6 kt / LT −430 lb; M1-2). Earlier code balanced at 1.4× `STALL 2G`, ~2.2× too large a tail load (review T2). SELECT refines the CP rationally; `BALLOADS.BAS` independently verifies it. Produces the candidate conditions SELECT then prunes; feeds SELECT and WINGINER (UG Table 2.2). FLTLOADS.BAS carried its own speed-of-sound constants (518.688 °R / 575 kt vs the shared `standard_atmosphere`'s 518.4 / 574.94); measured 2026-08-17 to pin no printed oracle, so `_speed_of_sound` now reads the shared atmosphere (issue #26 C-7, `CONVENTIONS.md` §7).

- **Stall CL: one fill, two writers, and a refusal (#81, C210-23, 2026-08-24).**
  The M1-1b fill that keeps `clmax_clean`/`clmax_clean_neg`/`clmax_flap` and the
  per-config `stall_cl`/`neg_stall_cl` consistent (fill-if-missing, both
  directions, never overwriting an authored value) has one owner,
  `AeroCoefficientsInput.normalize`. It is called by `__post_init__` — which
  covers every slice built in one go: a file load, the main GUI's Apply, which
  rebuilds the whole slice — **and** through `sloads.derived.NORMALIZED_SLICES`
  by `refresh_derived`, which the oracle form already calls after every persist.
  That second caller is the fix: that GUI creates the coefficient sets blank and
  assigns the CLmax trio afterwards, one widget at a time, so the constructor
  never ran again and the live sets kept `stall_cl = 0.0` until the project was
  saved and reloaded. Independently, `balance_configs` — the choke point
  `build_envelope` and `trim_sweep` share — **refuses** a set whose stall CL is
  zero, naming the set and the page, because every stall speed is
  `√(n·W/(CL·S))` and a zero there is a division by zero, not a small number.
  The same choke point refuses a **flaps-up** set whose `neg_stall_cl` is zero
  (#330): its STALL −N and STALL −1G speeds divide by it, and `clmax_clean_neg`
  is the field that fills it.
  **`flaps_down.neg_stall_cl` is authored-only**: there is no `clmax_flap_neg`
  for it to fill from and the clean value is not it (Appendix A's landing set
  prints −0.41 against a clean −0.59), so a flaps-down set that leaves it 0
  clamps the negative side of the flap envelope at CL = 0 — the
  `aero_flap_neg_stall_unset` validation warning, not a guess.

- **A lift polynomial with no alpha lever is refused, not iterated (#144, tier M,
  2026-08-29).** The same choke point, `balance_configs`, refuses a coefficient
  set whose lift polynomial has no alpha term (`C1..C4` all zero). The inner
  balance moves alpha until NZ lands in its ±0.005 band; with no alpha term CL —
  and with it LZ, MM and the tail load — is the same number at every alpha, so
  no trip can answer differently and the loop exhausts as a 400-iteration
  `SolverFailure` naming no input (measured: "reached NZ=0 at alpha=41.3861 deg"
  on a GA6 project one gesture after the V-n page was working). A zero-slope set
  is not a poor fit but an unsolvable one, which is why it is refused here and
  not warned: a *negative* or implausible slope still balances, and stays the
  `aero_lift_slope_sign` `ConsistencyWarning`. **Only lift is guarded** — an
  all-zero drag or moment polynomial is a legitimate entry (a set may honestly
  carry no polar or no CM fit; `CD = 0` and `CM = 0` are values, not voids),
  while an all-zero lift polynomial says the set carries no airplane. Stated at
  the consumer for every writer, the way the stall-CL, weightless-CG and
  tail-CP-at-datum refusals above are.
- **Zero tail-CP station refusal (C210-21, #99):** `xtc`/`xtf` feed the tail
  arm `xt − xcg` directly, so the field's 0.0 default puts the tail CP at the
  datum — ahead of the CG on any real airplane — sign-flips the arm, and
  balances cleanly to a plausible-looking, silently wrong matrix.
  `build_envelope` **refuses by name** the station(s) a config in play would
  read (`xtc` for flaps-up; `xtf` only when a flaps-down set exists and a
  sea-level altitude admits it); `validation._check_tail_cp_stations`
  (`tail_cp_station_unset`, page `flight_envelope`) warns before anything runs
  — the `cg_case_without_weight` pattern.
- **Accelerated roll (design note 52, #306):** `AC ROLL`'s load factor is `(100 + p)/200 · n₁` with `p` = `constants.other_side_percent`; the `ACRL` paragraph of *Structured load-case IDs* below is the owner statement.

### SELECT — Critical load selection
`modules/select.py` (registers `"select"`). Oracle-locked against the Appendix A
loads report (±0.1% + FLTLOADS' ~0.5% V-n noise): (1) the **wing** search
(PHAA/PLAA/PMAA/NMAA + accelerated-roll + steady-roll TORS, and — above the
`.BAS`, design note 62 — the negative triad's NHAA/NLAA and the
load-factor-extreme pair PNZ/NNZ, ten slots in all; with landing section data
entered, also the flaps-down conditions `FDUP`/`FDDN`/`FDTN`/`FDAF` of 23.345(a),
`W-26` to `W-29`: the largest and smallest net root bending, the most nose-down
net root torsion about the loads reference axis and the largest aft root bending,
over every flaps-down point at every flight loading, one id where one point is two
of them, design note 89 D-89.5), (2) the
**horizontal-tail** loads — balancing (23.421), unchecked/checked maneuver
(23.423), gust (23.425(a)(1)/(2)) and unsymmetrical (23.427(a)), flaps retracted
**and extended** (the exact SELECT.BAS subr-10000 large-deflection factor
`EF(δ,Se/St)`), (3) the **vertical-tail** loads (23.441(a)(1)/(2)/(3), 23.443(c)),
and (4) the **fuselage** critical conditions (23.301/23.331). The fuselage *net
distribution* (Ch 15) lives in `modules/body_loads.py`. Inputs come from
`Project.tail_loads`/`vtail_loads`/`select_input`/`fuselage_mass`; the
**airplane length LF** (the slender-rod length of the 23.423(b) pitch inertia
and of the default IZZ) is one field, `geometry.fuselage.airplane_length_in`,
read through `derived_geometry.airplane_length_in` — a collapsed override of
the outline's own length since v77 (design note 69 D-69.4; one field since
schema v55, #52, on the empennage record until v77). **M2R-5:** the
`select_input` search fields — `full_down_aileron_deg` / `basic_airfoil_cm` (the
23.349(b) steady-roll wing-torsion drivers) and `wing_weight_lb` (the critical
fuselage's reacted wing weight `WW`, a collapsed override since #385: blank derives the data base's wing group empty weight — the `EMPTY` rows the wing reacts, both sides, `select.derived_wing_weight` — else the Ch 9 stand-in 0.09·MTOW when no row is wing-carried, `select.resolved_wing_weight`; `ga6_normal` types the stand-in, 306 lb, because Appendix A's fuselage conditions are computed with it) — are editable on the page their
quantity belongs to (placement owned by `sloads/field_registry.py`); the full-down
aileron renders with the aileron travel it overrides, never on the Aileron page,
whose pressures read `aileron_loads.down_deflection_deg` only (#374). **Known limits**
(see backlog): SELECT's four flaps-extended tail loads are held to Appendix A
pp. 195–197, and their printed TAILDIST chordwise tables are not yet (L-2); the
v-tail rudder `EFV≈1.0` is an input (illegible chart); SELECT's checked-maneuver
`Iyy` / v-tail `IZZ` use the Ch 9 approximations (which match the oracle) rather
than the persisted `Project.mass`. **Approved oracle deviation (M1-4, 2026-07-20):**
the 23.427(a) unsymmetrical search includes the **unchecked** maneuvers, per
`SELECT.BAS` lines 6070–6175 and 23.427(a)'s "23.421 **through** 23.425" scope; the
Appendix A sample-output value (−1111.8, gust-governed) is a stale printout from a
superseded revision that excluded them, so the GA6 unsymmetrical is −1204.7 (DN
unchecked governs). See `reference/23_427_unsymmetrical_candidate_set.md` and the
approved-corrections register [`../20_theory/02_approved_corrections.md`](../20_theory/02_approved_corrections.md).
**The split SELECT hands on (#506).** Every horizontal-tail condition carries `lt25`
and `lt50`, the loads at the tail's 25 % and 50 % chord, and TAILDIST, the elevator
load and the spanwise torsion are built from them. A checked manoeuvre's increment is
in `lt50` (Reference 1 Ch 9 p. 74), with the balanced 50 % chord share. The pipeline is
held to Appendix A p. 237 from the project file by `tests/test_tail_split_pipeline.py`;
its conditions 5 and 6 follow SELECT's own printout (p. 196), which that page does not.
- **FAR §:** 23.301 critical-load determination across the envelope.
- **Source:** Ch 9, `SELECT.BAS`.
- **Reads:** `Project.geometry` (WINGGEOM), `Project.envelope.vn` (FLTLOADS), the airplane's `Iyy` and `IZZ` at each point's own loading from `airplane_inertia.flight_inertias` (design note 86 D-86.9; on `weight.inertia_basis` `rod_estimate` the Ch 9 rod estimates or the typed `izz_slugft2`; never `Project.mass`); plus AIRLOADS/AIRLOAD4 spanwise airloads. Run once per component (wing, fuselage, htail, vtail).
- **Writes:** the governing (critical) flight-load set per surface → `Project.envelope.critical`. Per Ch 9 this is **much more than selection** — SELECT *computes* the rational critical loads: wing loads (PHAA/PMAA/PLAA/NMAA, accelerated & steady roll; NHAA/NLAA/PNZ/NNZ above the `.BAS`), rational + balancing + maneuvering + up/down-gust + unsymmetrical **horizontal** tail loads, **vertical** tail loads (23.441/23.443), and **fuselage** loads (23.301/23.331/23.351/23.471; Ch 9 + Ch 15 net fuselage). Every condition, on every surface, states the altitude of its V-n point as an `Altitude` value (key `altitude`), appended by `_stamp_case_refs` where the builder did not state one, so `select.csv` prints it for the fuselage and tail rows as for the wing's (#529).
- **Validation:** Appendix A/B — the selected critical points (`SELWGLDS/SELHTLDS/SELVTLDS/SELFSLDS`).
- **The wing search above `SELECT.BAS` (design note 62, #288, 2026-09-17).** The `.BAS` searches three positive angle-of-attack slots and **one** negative; the negative side now carries the same triad — **NHAA** (largest resultant among STALL −N / STALL −1G), **NMAA** narrowed to the VC pair (MAN −C / GUST −C; its Appendix A pick is unchanged), **NLAA** (MAN −D / GUST −D) — and a load-factor-extreme pair, **PNZ** (largest `nz` over every positive-family label, tie-break largest resultant) and **NNZ** (most negative `nz` over every negative-family label); two `nz` within the balance's own band (`select.NZ_TIE_BAND`, twice `constants.NZ_BALANCE_TOL`, the tolerance FLTLOADS iterates to) are one load factor and the resultant decides (#294). A negative slot admits a candidate only when the **wing's** lift is negative (`LZW < 0`) and PNZ only when it is positive — the sign tested is the wing's, not the airplane's load factor (D-62.2) — and a slot with no eligible point is **empty**, a gap in the W- band. A PNZ/NNZ point that is already another **delivered** slot's point is not delivered twice (D-62.8's coincidence rule, `case_ids` M4-2 decision 1) — a delivery rule, applied once in `select_wing` after the note 63 re-pointing, never to the air picks (#294: run on the air picks it emptied NNZ against NMAA's pick, NMAA then moved to a zero-fuel case, and the 23.337(b) extreme left the Baron's and the RJ's deck); `select.air_picks` therefore lists every slot the matrix can fill, and the loss side is gated — every eligible PNZ/NNZ extreme is carried by some delivered wing case (G-62.1). All four join `SYMMETRIC_WING_CONDITIONS`, so the LRA deck gains up to four symmetric subcases closing under G-OR-72; a slot whose CG case has no derivable loading is a `loading-not-derivable` skip like the six before it (`baron_58` W-07/W-08/W-09 at "fwd gross"/"fwd regardless", until #290). The six Appendix A picks reproduce unchanged (gate 1); the new slots are closure-gated on every fixture's frozen pick (`tests/test_select.py` G-62.1/G-62.2, `test_balance.py` G-62.3, `test_case_ids.py` G-62.4). Fixtures' hand-entered `wing_mass.cases` are untouched, so no new slot reaches WINGINER/NETLOADS until note 63 (#289).
- **Side gust mass ratio (#510, approved correction):** `select.lateral_mass_ratio` is 14 CFR 23.443(c)'s, `[2W/(ρ c g a S)]·(K/l)²`. Its `as_programmed` form is SELECT.BAS's, which divides, kept only to reproduce Appendix A p. 199's 604 lb in a test; nothing delivered uses it.
- **Publishes (L-7, 2026-08-17):** every vertical-tail condition carries its sideslip `beta_deg` in the SC-1 sense (`SUDDEN RUDDER` 0, `YAW TO SIDESLIP` +19.5, `YAW 15 NEUTRAL` +15, `SIDE GUST` the load's own `−Kgt·Ude/V`) and the fin's `cy_beta_fin` / `cn_beta_fin` per degree about `xw`, built from the same `AVT`, `S_v` and arm as the load (`select.vtail_sideslip_derivatives`, `_vt_side_gust_terms`) — the balance reads them and re-derives nothing (note 19 decisions L-7.6 / L-7.11). No load or oracle changes.
- **Publishes (note 44 §15 OR-111, 2026-09-05):** each of the four maneuver conditions carries `unbalanced_moment_about_cg` (lb-in), the pitching moment the tail-load increment leaves about the CG — the one field of the manual's **CRITICAL FUSELAGE LOADS** page (Appendix A p198, blocks 4 and 5) that had no owner in this project. The equation is recovered from `SELECT.BAS` 5210/5262 (unchecked, negated) and 5410/5560 (checked, not negated): the increment is measured from the balanced 50 %-chord load and the arm runs from the CG to the 50 % tail MAC. The original's checked pair carries the opposite sign to its unchecked pair; sloads states all four nose-up positive, the checked sign an approved correction (#529 item 23, 2027-01-01); cited in [`../20_theory/00_theory_sources.md`](../20_theory/00_theory_sources.md), and the page's printed `FS 50 PERCENT HORIZ TAIL = 0` is registered as an approved deviation (OR-112). Additive: no existing value moves.
- **The body's load on the wing (#519, approved correction).** `fuselage_load_on_wing` is `LZW − NZ·W_carried`, with `select.wing_carried_weights` giving, per FLIGHT loading, everything the wing carries (`wing_parts` of the loading's rows). It equals the body beam's `r_wing` for the same case, and MAX DOWN LOAD ON WING is searched on it. The two aft bending searches keep the manual's proxy `−(LZW − NZ·WW)·LT`, `WW` from `resolved_wing_weight`; the typed `select_input.wing_weight_lb` reaches only that proxy and a project with no weight items. A loading that is not derivable takes off the wing's EMPTY rows and carries `CARRIED_EMPTY_ONLY_NOTE`.
- **One quantity, one key (#222, 2026-09-20).** The fuselage set publishes the wing reaction as `fuselage_load_on_wing` and the tail load as `tail_load` on every block that states them, the sign carrying the sense (M4-9: the key is the machine identity, the label display text). Until #222 the two down blocks keyed the reaction `fuselage_down_load_on_wing` and the GREATEST NZ block keyed the tail load `balancing_tail_load`, so the report's §4.3 table carried two keys per column to fold them (note 44 OR-14, filed under the 0.8.2 freeze). The guard in `tests/test_select.py` sweeps every component of every shipped fixture for a label under two keys or a key under two labels, and pins the fuselage key vocabulary. No value moves; three label cells in the SELECT and BODY_LOADS CSV/text outputs do.
- **Publishes (note 44 §17 OR-132, 2026-09-06):** **every** critical tail condition states the load its control surface carries — `elevator_load` on all nine horizontal-tail conditions and `load_on_rudder` on all four vertical-tail ones. Both are pure functions of the rational 25 %/50 % split each condition already carries (`select.elevator_load`, `select.rudder_load_parts`), and both had been emitted on **two** conditions each, so the oracle report's critical-case tables would have carried a blank control-surface column on nine of thirteen rows. The horizontal half is published in `_htail_condition`, the one constructor every horizontal-tail condition passes through, rather than at nine call sites; the unsymmetrical 23.427(a) condition scales the governing case's elevator load by the same ratio its own total is scaled by, and the report prints it beside the RH/LH split and never apart from it (OR-135). Additive: every value is appended and no existing column moves. Second **OR-15 admission** over `sloads/modules/select.py`.
- **The fuselage beam's waterline has an owner (2026-09-07, schema v62).** `geometry.fuselage.beam_waterline_z` (`FuselageMassInput.ref_waterline` until v80 — design note 71 D-71.7 moved it to the outline it belongs to, since where the body beam sits is geometry, not mass) is the fuselage **loads reference axis** waterline and is read by `derived_geometry.fuselage_lra` — entered value, else the fuselage section-centre line, else a loud zero — which `export/lra_model` asks for the body chain and the oracle report asks for Appendix C's station positions. It had been read by nothing. Separately, `FuselageStation` gains `y`/`z`: **where the lumped mass acts**, blank-deriving from the item database's weight-weighted centroid. The two are different statements about one station and differ by up to 50 in on `ga6_normal`. Ch 15's symmetric-flight vertical solve reads neither — only the station enters its shear and bending — so both place geometry and neither moves a load.
- **Stale-envelope refusal (CR-B-4, 2026-08-22):** `default_envelope` checks a **persisted** `Project.envelope` against the CG cases the project still carries and **refuses** (`ValueError`) when the matrix names one that is gone — every V-n row was balanced at one weight and CG, so a name with nothing behind it means the matrix belongs to data the project no longer has. It used to be read as a case with no weight: the wing search wrote `nx = 0.0` into a WINGINER load case and the 23.421 h-tail search dropped the candidate with a `continue`, so renaming a CG case after running FLTLOADS quietly changed the loads. Both reads now go through `_cg_weight`/`_cg_case`, which refuse for a caller that threads its own envelope. The check is one-way: an **extra** flight case the matrix does not mention is an ordinary edit, not yet balanced.
- **Notes:** Central junction. Reads V-n data from FLTLOADS + geometry (WINGGEOM) + inertia (WTONECG). Per UG Table 2.2 it feeds **AIRLOADS, AIRLOAD4 (iterative — see AIRLOADS), WINGINER, TAILDIST**. NETLOADS/component modules consume `critical` indirectly via those. **Step D5:** `CriticalLoadSet.selected_case_ids` is an **opt-out GUI selection** — the Critical Loads page persists which computed conditions the engineer keeps for the deliverable (empty = no filter, every condition kept, the default and the whole behavior for older projects); `CriticalLoadSet.selected()` applies it. Only the **Results Review** page's display reads `.selected()` — every structural calc module (WINGINER/NETLOADS, `body_loads`, the sbeam export bridge) deliberately keeps reading `.conditions` unfiltered, so the selection can never silently drop load cases from a deliverable's structural sizing, only from the GUI summary. (D8.3 is expected to wire the export bundle to this same selection — not yet done.) **M2-4:** the governing-loads tables on **both** the **Results Review** headline and the Flight Envelope **Critical Loads** tab render through one shared `report.governing_loads_table(conditions, system, sf)` — load columns are LIMIT (plain units + the `SF` column stating the factor that was not applied), dimensionless/speed columns (n, CL, V) likewise unscaled and unmarked, absent cells `"—"`. **Review F-R1 (M4-8 Layer-1 report-side slice):** the factor is **per case** — each row scales by its own `CriticalCondition.safety_factor` (14 CFR 23.303 → 1.5 by default, 1.0 for a case already at ultimate) and its `SF` cell states that row's factor, matching the export side (`deck_format.case_sf`); the helper takes no caller-supplied `sf` override, so a report figure and its bulk-data card cannot state different factors for one case. **M4-8 / G-11 (2026-08-14):** that per-case factor is now itself a derived view — `sloads/safety_factors.py`'s governing table classifies each case by its FAR reference and writes the carrier at `registry.run_all_modules`, `report.content.component_loads` and `balanced_run`, so a project-level override reaches the report column and the bulk-data cards together or not at all.
- **The boundary-line model derives the seam (note 54 D-54.1 / #25, schema v65, 2026-09-10):** the planform-geometry scalars of `TailLoadsInput` (9 of 17) and `VTailLoadsInput` (10 of 15) — every area, span, MAC, MAC station and aspect ratio, marked `[D]` in the dataclasses and named in `models.inputs.HTAIL_BOUNDARY_DERIVED` / `VTAIL_BOUNDARY_DERIVED` (`{field: deriving surface}`, partition-guarded in `tests/test_empennage.py`) — **blank-derive from the entered boundary lines** through `tail_geometry.boundary_derived_scalars`, consumed by `effective_tail_inputs`/`effective_vtail_inputs` and by `resolve_tail_planform`'s scalar read (note 36 OV-1: typed overrides, blank derives). The lines are the tail group's five (D-54.1): tail LE, tail TE and control LE as the `geometry.surfaces` polylines; the control's **hinge line** (`SurfaceInput.hinge_line`, v65 — a blank SEFWDHL/SEAFTHL or SRFWDHL/SRAFTHL pair derives from its area split, `control_hinge_areas`); and the control's **TE is the parent's** — entered empty it derives (`derived_control_trailing_edge`, byte-identical to Appendix A's printed elevator/rudder tables on `ga6_normal`), entered typed it is held on the parent's line (`validate_control_trailing_edge`, hard on the tail groups; the wing controls are exempt from it, and since #216 reconciled the two estimated aileron polylines every shipped wing control passes it — the furthest is 0.04 in off, against the 9.4 in of 2026-09-10 — so extending the refusal to them is a one-line change awaiting the #260/D-54.6 wave that owns their geometry). A **typed** scalar stays authoritative — every Appendix A pin is untouched and the Imperial digests did not move — and the 1 % `validate_tail_planform` guard compares **entered** scalars only, retiring field-by-field exactly as they stop being typed. Appendix A's printed horizontal-tail/elevator/rudder figures are thereby **predictions** of the model (±0.1 %, `tests/test_tail_geometry.py::test_the_boundary_model_predicts_the_printed_appendix_a_figures`). The aero/control-setting/mass fields stay entered permanently; `LayoutInput.htail_dihedral_deg` (D-54.8) is **declared only** — no load reads it (guarded) until note 51's method spends it.
- **Derive-by-default (note 36 OV-1/OV-2/OV-5, #97):** `select.effective_tail_inputs` resolves a blank `aspect_ratio_wing` from the consolidated planform AR (`derived_geometry.wing_aspect_ratio`) and a blank `wing_lift_slope_per_rad` from the cruise set's C1 × 57.3 (`select.wing_lift_slope_per_rad`) onto a local copy — an ARW that resolves to 0 is refused by name rather than reaching the downwash divide (C210-36's bare `ZeroDivisionError`). `select.htail_balance` — the rational balance SELECT's three h-tail searches and BALLOADS all call — refuses by name (`MissingInputError`) an `aspect_ratio_htail`, `htail_area_sqft` or `elevator_effectiveness` still 0 after that resolution, because the balancing elevator deflection divides by the tail's lift per degree of elevator (#330: an h-tail record added in the GUI and not yet filled was a bare `ZeroDivisionError`). `select.resolved_full_down_aileron_deg` derives a blank SELECT DN from `aileron_loads.down_deflection_deg` (C210-38; a typed disagreement warns, `aileron_deflection_mismatch`). Typed values pass through verbatim, so every Appendix A pin is untouched. **Extended at #95 (C210-3/5):** a blank elevator area SE derives as SEFWDHL + SEAFTHL (`select.derived_elevator_area`) and a blank rudder area SR as SRFWDHL + SRAFTHL (`derived_rudder_area`) — one owner per control-surface area triple; a typed total that disagrees with its halves past 1 % (Appendix A's own manual rounding sits at 0.2–0.7 %) warns, `elevator_area_mismatch` / `rudder_area_mismatch`. A typed 50 %-MAC station (`xt50`, `xv50`) whose distance from the 25 % one is more than 1 % of the mean chord off the drawn quarter chord warns too, `htail_station_mismatch` / `vtail_station_mismatch` (#493). `select.effective_vtail_inputs` also derives a blank `wing_span_in` from the WINGGEOM planform's own span (`derived_geometry.wing_span_in`); ONENGOUT and `tail_span`'s control-load split read through the same effective inputs (rule 4). A blank `izz_slugft2` keeps its SELECT.BAS rod default, now **disclosed**: `select.default_side_gust_izz` is the registry resolver shown beside the field, and the oracle SELECT block captions both rod inertias against WTONECG's database values (`oracle_app.results.select_inertia_advisory`, C210-25 — the rod IZZ measured +49 % on the C210).
- **The net-governing run (design note 63 D-63.7, #292, 2026-09-18).** `select_wing` delivers each wing slot at the variant whose signed root `Mxx` is the extreme — `wing_variants.wing_variant_table` assesses every slot at every FLIGHT case (the family's own pick among the points balanced at that case, `wing_slot_picks`, run at that case's loading) and marks one governing row per slot, largest for the positive-lift slots and most negative for the negative ones (`select.SLOT_LIFT_SIGN`); the slot keeps its W id and the run key (D-63.11) names the point, the re-pointed condition says so in its `note`. SELECT.BAS 3000's per-family search over the whole matrix stays as `select.air_picks`, the intermediate the Appendix A and note 62 pick tests assert. Two in-code amendments: the torsion slot and the load-factor extremes (`select.AIR_PICK_SLOTS`: TORS, PNZ, NNZ) are delivered at their air pick, their criterion not being the bending — without exception since #294: the table assesses every air pick at its own CG case so the row always exists, and a governing pass that finds no air row for such a slot raises rather than re-points it on bending; and a variant within the FLTLOADS balance's own noise of the air pick (`wing_variants.GOVERNING_TIE_REL`, 0.5 %) is a tie the air pick keeps. A project the wing analysis cannot run on delivers the air picks unchanged. An entered `wing_mass.cases` list is a **filter** on the slots, never a second source of points (`wing_inertia.resolve_wing_cases`): a case naming a slot with no `case` of its own takes the slot's delivered point.
- **The summary table (#95, C210-26/27 — owner directive, "one line per case"):** SELECT's on-screen table and its module CSV render through `report.summary_rows` → `report.critical_rows` — one row per condition with ID / LOAD / Component / Condition / FAR / CG case / Run (the run key beside the id, #292) / the per-quantity column union (`"—"` where absent) / the per-case `SF`, sharing `governing_loads_table`'s one-line core (`_union_rows`) so the M2-4 tables and this one cannot diverge. The oracle page groups the same rows per component (`SUMMARY_GROUP_BY`); the CSV keeps them flat. This replaced the stacked one-row-per-quantity shape (~150 rows for 27 conditions, SF invisible on wing cases) — an accepted deliverable-format change, the `csv/*` digests re-frozen with it.
- **Accelerated roll (design note 52, #306, #315, #320):** the `ACRL` pick is the largest `LZW` among the `AC ROLL` points, and points within `select.LZW_TIE_REL` of it (the balance's `constants.NZ_BALANCE_TOL`, read as a fraction of the lift) are one lift: the tie goes to the point whose net root `Mxx` — the variant row the slot would deliver, `wing_variants.Assessor`, the table's own row builder — is the largest, the same rule within each CG case's variant row. A project the wing analysis cannot run on keeps the largest `LZW`, and the delivered `ACRL` note says which way a tie went. The slot is ranked from the `wing_variants` rows, each completed by `rolling.complete_rolling_case`, and publishes condition A's CL, speed and root bending, the unbalanced rolling moment (derived, or labelled *entered*) and the roll acceleration; the `ACRL` paragraph of *Structured load-case IDs* below is the owner statement.
- **Balance feasibility (design note 73, #404, schema v81).** Every critical
  condition is judged once, by `select.stamp_feasibility`, inside both
  `default_critical` and `build_critical`; the flags land on
  `CriticalCondition.feasibility` and in the condition's report note. The checks
  are owned by `sloads/feasibility.py`: elevator δ against
  `elevator_te_up_deg`/`_down_deg`, inclusive; tail α backed out of LT25, as a
  magnitude, against `tail_stall_alpha_deg`; `|C_L,h|` against `clh_max`, or
  by default Roskam Pt VII p44 for the `stabiliser` type. An adjustable
  stabiliser (`A`) takes the 1 g trim within its travel, and the residual δ is
  checked; an all-moving one (`M`) checks `IT + τδ` against the travel. Wing
  conditions are judged on `htail_balance` re-run at their V-n point (the case
  still carries FLTLOADS' trim tail load), fuselage conditions likewise;
  h-tail conditions on their own
  split; UNSYMMETRICAL carries its governing condition's flags, named. Fin
  conditions are judged only against an entered `vtail_stall_alpha_deg`; with
  none, each fin note says it was not checked. A 23.423(a) or 23.441 prescribed
  state is flagged and worded as the rule's (`feasibility.is_prescribed`). No
  flag moves a load; a flagged case is delivered and governs as computed.

### BALLOADS — Rational balanced-tail-load verification (utility) — Step C11
- **FAR §:** 23.421 (balancing loads); supports the 23.331 rational-balancing requirement.
- **Source:** Ch 8–9 (method), `BALLOADS.BAS` (Appendix C p497). **Not a FAA menu module.** Module `sloads/modules/balloads.py`, registered `"balloads"`.
- **Reads:** `Project.flight_loads` (FLTLOADS V-n / geometry, incl. the approximate `xtc`/`xtf`) and `Project.tail_loads` (h-tail geometry/aero); run after FLTLOADS/SELECT.
- **Writes:** a verification **report only** (no schema/pipeline output). Per flaps-retracted V-n condition: rational `LT25` (cp 25%), `LT50` (cp 50%), elevator deflection & elevator load, total `LT`, rational CP (% tail MAC) and its fuselage station `XT`, compared to FLTLOADS' approximate `XTC`. Worked hand-calc: 6-place case 202 → `LT = 519.845 lb`.
- **Validation:** Ch 9 case-202 hand-calc (`LT 519.845`, LT25 +907.62, LT50 −387.78, δ −5.39°, CP 6.35%); rational up/down loads equal SELECT's `BAL UP/DN RETRACTED` exactly (BALLOADS **reuses** `select.htail_balance`).
- **Notes:** Optional verification/teaching tool, off the main pipeline; demonstrates the elevator load is **not** always opposite the stabilizer load. Reuses SELECT's oracle-locked balance routine (no re-derivation) and adds the rational-vs-approximate CP cross-check.

---

## Phase 4 — Component loads

### AIRLOADS — air-load distribution (load option, Step C3 extension)
- **Source:** Ch 12, `AIRLOADS.BAS` subroutine 4500 (lines 4600-5060).
- **Reads:** the C1 Schrenk section-lift distribution (`schrenk_distribution`), the operating wing `CL` and speed for a condition, and the section **profile-drag** (`AeroSurfaceInput.profile_drag`, CDO) and **pitching-moment** (`section_cm`, CM) tables added in C3.
- **Writes:** the air-load shear/bending/torsion station table along the 25% chord (a `WingLoadResult`), consumed by NETLOADS. Exposed as `airloads.air_load_distribution(geom, aero, cl, v, wrp, dihedral)`.
- **Validation:** Appendix A "Airloads for Case 22 PHAA" p207 (CL 1.52, V 117.4: root SZ +6470, MXX +516955, MYY -79003, MZZ -91283) — matches to ±0.1% (the `tau=0.05` override reproduces the manual wing slope; drag is induced `cl·ai/57.3` + profile CDO).

### WINGINER — Wing inertia loads
- **FAR §:** 23.301(b)/(d) inertia relief.
- **Source:** Ch 13, `WINGINER.BAS`.
- **Reads:** the **`Project.wing_mass`** input slice (`WingMassInput`, its scalars entered on the Weight & Mass Properties page's Wing mass group since design note 71 D-71.8, its case list on Wing Loads; the Wing Loads page draws what the shape spreads, `wing_mass_span`, D-71.10): the panel *shape* — tip/root area-density ratio, inboard rib butt line, wing-reference-plane waterline + dihedral (**`wrp_waterline`/`dihedral_deg` are derived from the parametric wing on `Project.geometry`, Step M2-6 — not stored, GUI read-only**) — and the wing case names (`WingCaseEntry`, design note 92 D-92.7). **The mass is the item database, read per case (design note 63, #289, v67):** the panel weight is half the `WING`-tagged `PANEL` items (`mass_distribution.panel_weight`; `panel_weight_override_lb` is the OV-1 override, blank derives) and the concentrated masses are the `POINT`-carriage `WING` rows of **the case's own mass state** — the D-25 loading of the FLIGHT case `WingLoadCase.cg` names, else the referenced V-n point's CG case, else SELECT's condition of the same label; a case a caller states with none of these takes the whole database, stated in-band (`wing_inertia.resolve_mass_case`, `mass_distribution.wing_mass_state`). The per-case `Nz`/`Nx` come straight from the FLTLOADS `envelope.vn` point (`Nz = −NZ`, `Nx = −DX/W`; a project states neither, design note 92 D-92.7); plus `Project.geometry.<surface>`.
- **Writes:** the spanwise wing inertia distribution per case → **`Project.loads.wing_inertia`** (one `WingLoadResult` of `WingStationLoad` each, its `mass_state` naming the loading it was built from and its `case_ref.cg` that loading's case). Pure entry `wing_inertia.build_wing_inertia(project)`.
- **Validation:** Appendix A "Wing Inertia Loads" p217-221 — root/tip density 2.213/2.102 lb/ft²; unit vertical/drag/roll and the combined case 138 (Nz −2.54 Nx −0.1318: root Mxx −41041, Myy +11161).
- **Notes:** The panel mass is a linearly-tapered area density iterated to the entered panel weight (a density the ±1 % band is never reached with is a refusal, not a last step — #33, `sloads/convergence.py`); strips inboard of the rib carry no panel mass; concentrated weights add spanwise steps to the shears/moments. **The shape is built once per run at the project panel and each case folds its own state onto it** (`wing_inertia.panel_shape` / `fold_units`, D-63.6): the strips scale by the case's panel against the shape's target (exactly 1.0 when equal, which keeps Appendix A bit-for-bit) and the case's POINT rows fold in with their own unit-roll forces (fuel in a tank as one row per strip of the tank, `WingMassState.point_masses`, #111), so a zero-fuel case carries no wing-fuel relief and a full-fuel case all of it. Subtracted from the air load in NETLOADS. **A non-positive panel weight short-circuits to an empty panel** (review F-C5, 2026-08-10): the BASIC iteration's ±1% acceptance band is empty at zero, so it walked the density down *through* zero and returned negative strip masses — a sign-flipped wing, not a lighter one (−0.108 lb integrated on `ga6_normal` with the weight cleared).
- **Where the panel acts (#508, approved correction):** a project's run folds through `wing_inertia.state_units`, which moves the strips from WINGINER's 50 % chord line onto the mass state's `WING` `PANEL` rows' own CG (`mass_points.panel_mass_offset`, station and waterline), where the balanced set has them. `fold_units` alone is the manual's line and is what the Appendix A gates score. No module but `wing_inertia` calls `fold_units` (guard `tests/test_wing_panel_position.py`).
- **Accelerated roll (design note 52, #306):** an `ACRL` case's unbalanced rolling moment is derived as `−(1 − p/100)` of condition A's root bending unless entered, completed by `rolling.complete_rolling_case` through `resolve_wing_cases`; the `ACRL` paragraph of *Structured load-case IDs* below is the owner statement.

### NETLOADS — Net wing loads
- **FAR §:** 23.301(b) (net = air + inertia in equilibrium).
- **Source:** Ch 14, `NETLOADS.BAS`.
- **Reads:** `Project.wing_mass`, `Project.geometry.<surface>`, `Project.aero.<surface>` (and `Project.envelope.vn` for the per-case CL/V/Nz/Nx); the inertia half reads the case's mass state exactly as WINGINER does (design note 63 D-63.1/D-63.6 — one shape, one fold per case, so the two modules' inertia for one case list is one number). Combines the AIRLOADS air-load distribution and the WINGINER inertia distribution.
- **Writes:** the net spanwise shear, bending moment and torsion along the 25% chord → **`Project.loads.wing_net`** (+ the air/inertia distributions in `Project.loads`) + a one-row-per-station CSV (`net_loads.wing_load_rows`, with the in-band `MyyAxis` torsion-axis column and `Basis` LIMIT marker). Pure entry `net_loads.build_net_loads(project)`.
- **Validation:** Appendix A "Net Loads, Case 22 PHAA" p222 (root Sz +5837, Mxx +455555, Myy -60940, Mzz -81483) — exact algebraic sum of the air (p207) and inertia distributions.
- **Notes:** A primary structural deliverable (root shear/BM/torsion), wing only, full fidelity (all of Fx/Fz/Sx/Sz/Mxx/Myy/Mzz). SELECT selects the governing cases — since #292 each slot's net-governing run over the FLIGHT mass states (design note 63 D-63.7; the slot × case variant table is `wing_variants`, printed in the report's §3.2) — and NETLOADS runs the delivered set; an entered `wing_mass.cases` list filters which slots run and never re-points them, and the wing files and Appendix B say which selected conditions it leaves out (`input_statements.wing_case_filter_statement`, #529). Each case's title states the airplane load factor and WINGINER's inertia-sign factor, each named (`wing_inertia.factor_label`: `Nz=2.61, inertia factor -2.61, Nx=0.67`), so it reads against `select.csv`'s `2.609`.
- **Torsion reference axis (M4-18).** The calc accumulates torsion about the local **25% chord** (AIRLOADS/WINGINER convention, oracle-locked). The deliverables state it about the surface's **loads reference axis** (LRA, `SurfaceInput.ref_axis_pct` — the beam-model elastic axis, typically 40–50 % chord; default 0.25 = the original reporting): `net_loads.to_loads_ref_axis` applies the pure boundary transform `Myy_lra(y) = Myy_25(y) + Sz(y)·(x_lra(y) − x_25(y))` (shears/bending unchanged), stamps `WingLoadResult.torsion_axis`, and is invoked by the Loads-Plots page and the sbeam bridge (`loads_ref_axis_results`) — exactly the limit→ultimate boundary pattern. Every rendered/exported torsion **names its axis** (metric/plot labels, `net_loads.wing_load_rows`' `MyyAxis` column, the applied files' `TorsionAxis` column — renamed at #242, the fin's torsion being `Mz` — BDF `$` comments); the Wing Loads analysis page stays at the labelled 25 % chord for manual cross-checks, and `net_loads.run` reports the root torsion at both axes (labelled) when the LRA differs.

### AILERON — Aileron loads (built, Step C8)
- **FAR §:** 23.349 (rolling), 23.455 (aileron), CAM 3.222.
- **Source:** Ch 16, `AILERON.BAS`.
- **Reads:** `Project.speeds` (STRSPEED VA/VC/VD via `design_speed_values`, the only upstream input per UG Table 2.2), `Project.aileron_loads` (`AileronLoadsInput`: up/down deflection, area fwd/aft of hinge). **SAFWD/SAAFT are collapsed overrides (design note 69 D-69.7):** `aileron.aileron_hinge_areas` reads each typed half, and derives a blank one from the `aileron` surface's hinge split — only where the surface carries a `hinge_line`, through the one control-area integrator `tail_geometry.control_surface_areas` (D-69.6, the D-54.1 path SELECT's SEFWDHL/SEAFTHL take). A typed pair that disagrees with the drawn aileron past 1 % warns `aileron_area_mismatch`.
- **Writes:** critical up/down aileron loads + forward-of-hinge pressures → **one `ConditionResult` per throw** (W-50 `AILERON DOWN`, W-51 `AILERON UP`, each with its own load type's factor, #526); `ControlSurfaceLoadResult` (simplified chordwise profile) for `Project.loads.control_surface` + the sbeam control-surface bridge.
- **Validation:** Appendix A "Critical Aileron Loads" p200 (down 271.44 / up −180.96 lb @170 kt; psi +0.484 / −0.323) within ±0.1% — `tests/test_aileron.py`.
- **Notes:** Deflected (unsymmetrical) conditions only; symmetrical undeflected is never critical (Ref 1 Ch 16). The pure-function oracle uses the manual's entered VA=121; the pipeline's computed VA≈121.3 shifts the load ~0.3% (tested at 0.4%). **A slice with no aileron area stays an *invalid* input, not a missing one** (m2): the run fails rather than quietly shipping a deliverable one case short. Its CLI gate went with the `control` export target at note 56 D-56.2; the contract itself is unchanged and is held by `registry.run_all_modules_reporting`. What changed at #145 is only who has to die of it — `registry.run_all_modules_reporting` hands the failure back by name, so the Results Review and Export pages name the module instead of going down whole, which they had been doing on three of the seven bundled examples.

### FLAPLOAD — Flap loads (built, Step C8)
- **FAR §:** 23.345 (flaps), 23.457 (flap hinge / slipstream).
- **Source:** Ch 17, `FLAPLOAD.BAS`.
- **Reads:** `Project.speeds` (STRSPEED VS/VSF/VF + design weight), `Project.geometry` wing area, `Project.engines[0]` (MAXHP/prop diameter for the slipstream — MAXHP is **takeoff power** per FAR 23.457(b): `takeoff_hp`, falling back to `max_cont_hp` only when unset), `Project.flap_loads` (`FlapLoadsInput`: gust factor, flap area, deflection, chord ratio, nacelle frontal area, engine butt line). **SF is a collapsed override (design note 69 D-69.8):** `flap.flap_area_one_side_sqft` reads the typed value, else the `flap` surface's one-side area through `tail_geometry.control_surface_areas`; a typed SF that disagrees with the drawn flap past 1 % warns `flap_area_mismatch`. **E is not derived** (D-69.9): the drawn flap gives 0.245–0.252 on the Appendix A airplane against the printed 0.27, so it stays typed (`02_parked.md`).
- **Writes:** the four-condition flap-CL/load envelope, critical load, LE pressure, head-on-gust combined load → `ConditionResult`; and, when the airplane carries propeller power, a **second** `ConditionResult` for the FAR 23.457(b) slipstream (factor, velocity, BL band, and the flap load in the slipstream). `ControlSurfaceLoadResult` **one per reported condition** for the loads slice + sbeam bridge: the gust-combined envelope (`W-60`) and the slipstream case (`W-61`).
- **Validation:** Appendix A "Critical Flap Loads" p201 (CLf 1.7046/1.7046/1.5593/1.5476; critical 629 lb; LE 0.545 psi; slipstream ×1.407, BL 22.828…113.172; gust ×1.301; combined 819 lb) within ±0.1% — `tests/test_flap.py`. The **applied** slipstream load has no printed oracle (Appendix A prints the factor, never a load built from it), so it carries a stated closure gate instead (rule 2): the delivered load equals `factor × max(LF 2G-at-VF, LF gust-at-VF)` — 1.407 × 629 = 885 lb on the manual's airplane — it is not the two factors multiplied, and a project without propeller power exports byte-identically to before.
- **Notes:** **The slipstream is delivered, not just printed (#85, 2026-08-24).** FLAPLOAD.BAS prints the factor and the band and leaves the application to the designer — defensible for a printed report, not for a solver deck, which shipped `max(critical, gust-combined)` uniformly and understated the flap load by the whole factor (C210: 972.8 vs 1,156.6 lbs-ULT, 19 %). The delivered load is `factor × the VF-governed condition` (2G at VF / gust at VF): the factor is `(Vss/VF)²`, a ratio of dynamic pressures *at VF*, so it may not scale a load computed at VSF — on the manual's own airplane the critical condition *is* 2G at VF, so this reduces to `factor × critical` there. It is **enveloped with, never multiplied by**, the head-on gust (owner ruling 2026-08-24): a 25 fps head-on gust and full takeoff power at VF are independent worst cases, and the governing flap load is the larger of the two cases. The factor applies over the **whole** flap, not the band alone — `ControlSurfaceLoadResult` carries chord fractions and no spanwise dimension (the deck emits no `GRID` for exactly this reason), so a partial-span distribution has nowhere to live; the whole-surface application is conservative for the flap and its attachments and is stated on the case rather than implied. A true per-strip banded envelope needs a spanwise axis on the result type — an L-tier schema change, not taken here. Slipstream is the momentum-theory sub 500 (iterate `U1` to absorb 0.85·MAXHP); computed only when engine power is present, and a project without it exports exactly the single pre-#85 case. A disk that absorbs the power at no speed **refuses** (#33) — the search used to return its own guard value, a 100,000 ft/s slipstream, and amplify the flap load by its square. Knots→ft/s is the exact `constants.KT_TO_FPS` (1.68781; the suite's `1.15·88/60` was measured 2026-08-17 to be unnecessary for the p201 oracle — it survives only as `KT_TO_FPS_SUITE` for ENGLOADS' `VSF`, issue #26).
- **Derive-by-default (note 36 OV-6, #97, owner directive C210-39):** a blank `gust_load_factor` falsy-derives from the flight envelope's own GUST VF corner factor — `flap.resolved_ng` calls `flight_envelope.gust_at_vf`, the same `_gust_load_factor`/`_gust_ude` internals over the same flaps-down configs × FLIGHT CG cases under the flaps-at-sea-level rule, so the derived NG is exactly the envelope's own target factor (gate G-OV-2); the balanced GUST VF case lands within the ±0.005 NZ stop of it. A typed NG overrides; the result's note states when the derivation fired. When the envelope cannot derive it (no flaps-down set, no sea-level altitude, a refused design input), the blank stands at 0, which makes the gust at VF condition non-critical. That fallback is **stated, never silent** (#361): `flap.ng_fallback_reason` names why, the result's note states it in band, and `validation` warns `flap_ng_fallback` on the Flap Loads page. `atr42_300` is the shipped case: it has no flaps-down set, and its 2g condition at VF governs the critical flap load either way.

### TABLOADS — Tab loads (built, Step C8)
- **FAR §:** 23.409 / CAM 3.224 (control-surface tabs).
- **Source:** Ch 18, `TABLOADS.BAS`.
- **Reads:** the design VC (`structural_speeds.cruise_dive_stall`, #522: STRSPEED's value, so a blank chosen speed derives and a low one is raised; the entered speed stands only where STRSPEED lacks an input), `Project.tab_loads` (`TabLoadsInput.tabs`, each a `TabSpec`: host surface, tab MAC, area sq ft, station, host-airfoil chord at the tab MAC, deflection).
- **Writes:** per-tab chord ratio E, tab load, LE/TE pressures → one `ConditionResult` per tab; `ControlSurfaceLoadResult` (trapezoid LE = 2× TE) for the loads slice + sbeam bridge.
- **Validation:** Appendix A "Tab Loads" p202 (h-tail tab: E 0.17735, LTAB 84.62 lb, LE 0.4992 / TE 0.2496) within ±0.1% — `tests/test_tab.py`.
- **Notes:** Full deflection at VC (the shoulder point); host-surface CL lift on the tab neglected (chord ratio ~0.12). `TabSpec.area_sqft` is the tab area in **square feet** (canonical display unit since Phase G0, schema v24; older files with the legacy `area_sqin` key migrate `/144`). The calc restores the original program's square inches internally (`STAB = area_sqft × 144`) so `LTAB = M·δ·Q·STAB/144` is unchanged. **Host-surface routing (#98, C210-46):** `TabSpec.surface` is a `TAB_SURFACES` name (`wing`/`htail`/`vtail`, lowercased at construction) and picks the case-ID band, the exported component tag and the BL-vs-WL reading of `station_in`; an unknown surface is refused by name (`models.inputs.require_surface`), never silently filed under a default — and the oracle GUI renders the selector (it was filtered off the page, pinning every tab to the h-tail).

### TAILDIST — Chordwise tail load distribution (built, Step C7)
- **FAR §:** 23.421+ tail loads, chordwise distribution.
- **Source:** Ch 10, `TAILDIST.BAS` (subroutine 3000).
- **Module:** `modules/taildist.py` (registers `"taildist"`).
- **Reads:** `Project.envelope.critical` (SELECT — each h-tail/v-tail `CriticalCondition` now carries the rational `lt25`/`lt50` split), plus the chordwise geometry on `Project.tail_loads` (`htail_semispan_in` + the elevator areas) and `Project.vtail_loads` (`vtail_span_in` + the rudder areas).
- **Writes:** the five-station chordwise net pressure profile per critical h-tail / v-tail condition (`TailChordResult` on `Project.loads.tail_chordwise`) → text report + CSV (the sbeam FORCE export went with note 56 D-56.2) → **and the oracle report's sections 5.3/6.3** (note 44 §17 OR-128: the tail step is *split by surface*, so `taildist`'s conditions are partitioned on `component` into section 5, Horizontal Tail and Elevator Loads, and section 6, Vertical Tail and Rudder Loads; the chord stations and the AHT / AVT constants print once per section because they are geometry and are identical in every condition). **#100 (note 35):** each `TailChordResult` also carries the source condition's published aero state (`alpha_tail_deg`/`beta_deg`/`delta_deg`/`q_psf`, copied from the `CriticalCondition`, never re-derived).
- **Validation:** Appendix A "Chordwise Distribution of Tail Loads" — 13 horizontal (p237) + 4 vertical (p245) conditions' `PSI(X1..X5)` within ±0.1%. The four flaps-extended horizontal rows depend on the deferred flapped V-n landing aero (the pure-`chordwise_pressures` oracle test covers all 13 directly).
- **Notes:** Net chordwise load = additive (angle-of-attack, 4×avg at LE → avg at 25% chord → 0 at TE) + camber (trapezoid symmetric about 50% chord). Working in the suite's full both-sides areas folds the program's half-area / both-sides-load factors of two into the unified `LT/S` form. Replaces the arbitrary FAR Appendix B figures (pre-Amendment 42). Each distribution **carries the governing condition's citation** — `TailChordResult.far_reference` is copied verbatim from the source SELECT `CriticalCondition` (23.421 balancing, 23.423 maneuver, 23.425 gust, 23.427 unsymmetrical h-tail; 23.441/23.443 v-tail) rather than a single hardcoded `23.421`. **Each condition states the aero state that made it (#100, note 35 AS-2/AS-4):** the AT/fin AoA, elevator/rudder deflection, sideslip and q the source method actually used render ahead of the stations (`taildist.aero_state_values`; angles and q are never SF-scaled, CONVENTIONS §3), and a quantity the method never defines — the checked-maneuver δ (the 23.423(b) increment is an inertia term), the side-gust q (23.443(c) is linear in V), any htail β — states its fixed reason instead; a persisted set that predates the fields says “re-run SELECT” (G-AS-4). The AHT / AVT + EFFECTV intermediates print **once per component** (`taildist.component_constants`) by calling the same single-source owners inside the loads (`_vtail.lift_curve_slope`, `_vtail.rudder_effectiveness` — AS-5, the `surface_geom` precedent); the closure gates G-AS-1..G-AS-5 live in `tests/test_taildist_aero_state.py`.

### ENGLOADS — Engine mount loads ✅ DONE
- **FAR §:** 23.361(a)(1)/(a)(2)/(a)(3), 23.361(b)(1), 23.363, 23.371(b).
- **Source:** Ch 19, `ENGLOADS.BAS`. Implemented in `sloads/modules/engine.py` (the original `engloads/` port).
- **Reads:** `Project.engine` (engine/prop weight, CG, diameter, RPM, HP/torque, rotor list, optional measured polar inertia), `Project.weight` load factor.
- **Writes:** the 3 (recip) / 6 (turboprop) FAR conditions; load-case CSV (one row per case, gyro 23.371(b) expands to 4 sign-combination cases). A gyro sub-case's signs are the airplane's yaw and pitch **rates**; its couples are those rates times the engine's signed spin angular momentum (`angular_momentum`: the propeller's term signed by `prop_direction`, each rotor's by its signed `max_rpm`), so a counter-rotating engine's sub-case carries both couples reversed (note 53 D-53.6 as amended, #319).
- **Validation:** Appendix A (Continental IO-520-BB) and Appendix B (turboprop gyro), ±0.1% per Decision 3 — **except** the (a)(1) takeoff torque, see the approved correction below.
- **Approved correction — 23.361(a)(1) takeoff-torque factor (AC 23-19A):** the manual leaves the takeoff-case engine torque **unfactored** (Appendix A prints 554.39 ft-lb), encoding the **Amendment 23-26** drafting error. AC 23-19A states this is non-conservative and was corrected by **Amendment 23-45**: 23.361(c) applies the mean-torque factor to *all* of paragraph (a). `condition_361_a1` now applies `factor × mean takeoff torque` (IO-520-BB → **737.34 ft-lb**; turbopropeller → 1.25× mean, identical to 25.361(a)(1)(i)). User-approved, documented deviation from the oracle (register: `docs/20_theory/02_approved_corrections.md`; policy in CLAUDE.md); cited to `reference/AC_23-19A_engine_torque.md`. `test_361_a1` asserts the corrected value and keeps 554.39 as the mean-torque figure for traceability.
- **Approved correction — 23.361(a)(3) turboprop-malfunction mean-torque factor (AC 23-19A):** the manual / `ENGLOADS.BAS` (`TTP=1.6*ENGTORQ`) apply only the 1.6 propeller-control-malfunction factor, encoding the same **Amendment 23-26** omission. The (a)(3) base "limit engine torque corresponding to takeoff power and propeller speed" is the same quantity as (a)(1), so by the same authority 23.361(c)'s **1.25** turbopropeller mean-torque factor applies before the 1.6 factor. `condition_361_a3` now reports `1.6 × 1.25 × mean takeoff torque` (= **2.0× mean**). User-approved, documented deviation; cited to `reference/AC_23-19A_engine_torque.md`. No printed Appendix B engine-mount oracle exists in the available copy, so it is formula-checked in `test_361_a3_applies_mean_torque_factor`.
- **23.361(b)(1) sudden stoppage — closure gate + truncation basis (CR-B-3, #40).** Turboprop-only, and Appendix B's engine-mount output is not in the available copy, so the gate is the formula, not a printed figure (CONVENTIONS §6): `torque = I_prop·ω_prop/Δt + Σᵢ I_rotor(i)·ω_rotor(i)/Δt`, re-derived in `test_361_b1_closes_on_the_angular_momentum_formula` from the fixture's rotor list rather than from the module's own summation — and with a counter-rotating rotor (`max_rpm < 0`) in the fixture, so the **signed** sum is pinned, not its magnitude. The reported value is `INT(-torque)` exactly as ENGLOADS.BAS line 944 prints it, where BASIC `INT()` **floors**: the argument is negative by construction, so Python's `int()` reported 1 ft-lb *less* torque (non-conservative). Fixed via the one owner `sloads/basic.py` (CONVENTIONS §5/§7); the ATR-42 fixture moves −24472 → **−24473 ft-lb** limit, no Appendix A figure moves, and 25.361(a)(3)(i) inherits the same torque.
- **23.361(b)(1) sudden stoppage — one spin owner (#332).** The summed `torque` is the engine's signed spin momentum at take-off rpm over `stop_time_s` (`engine.spin_momentum`, the same owner the gyroscopic conditions read at max-continuous rpm): the propeller's term signed by `prop_direction`, each rotor's by its signed `max_rpm` — the rotor's only direction input. The published mount torque is the reaction: `INT(-|torque|)` with the sign of `−torque`, so the floor is taken on the magnitude and a mirrored engine (propeller and rotors) publishes the exact negative on 23.361(b)(1) and 25.361(a)(3)(i) alike, both read from one `_stoppage_torque`. Every clockwise engine — Appendix B's fixture, the ATR-42 — publishes what it did; the RJ's counter-rotating fan publishes **+50,577 ft-lb**, the mirror of its twin's −50,577.
- **Gyro thrust basis (#408).** 23.371(b) and 25.371 read one owner, `engine.gyro_thrust`. With `max_cont_hp` entered, the thrust is maximum-continuous power over `VSF`, capped at `engine.ideal_static_thrust`, the momentum-theory limit for the propeller disc. The label is "Max continuous thrust (MCP, ideal-disc bound)" and the note says which governed. With `max_cont_hp` blank, the thrust is ENGLOADS's `max_engine_torque·ω/VSF`, so the Appendix A oracle holds. Its label says so, and its note flags a value above the bound. A record with no propeller disc is not bounded. Gate: `test_gyro_thrust_never_exceeds_the_ideal_disc_bound`.
- **Entered magnitudes are positive (#343).** The engine powers, torques and stoppage time a condition needs (`takeoff_hp`, `max_cont_hp`, `max_engine_torque`, `cruise_torque`, `stop_time_s`, through `engine._required`) and the two entered overrides (`max_accel_torque`; `prop_inertia`, where 0 is a fan with no propeller) are refused by name unless positive (`engine._positive`): each is a magnitude the engine's convention signs, so a negative entry reversed a mount load without a trace.
- **Notes:** **Standalone** — no module inputs/outputs (UG Table 2.2); all data is direct input. Already supports measured-vs-approximated rotating inertia and SI/Imperial. Serves as the reference template for every other module's calc/units/report/CSV pattern. **The GUI is multi-engine:** the engine-mount page exposes the first-class multi-engine `Project` — the layout (`SINGLE_NOSE`/`TWIN_WING`/`QUAD_WING`) sets the engine count and each engine's inputs are entered against its own record. Results and exports cover every engine. A single engine reduces exactly to `run_all`. **An engine's location is Geometry-page data** (design note 69 D-69.13/D-69.14, #380): `engine_layout`, `mounted_on`, `engine_cg`, `prop_cg`, the thrust line and `prop_diameter_in` render in the Geometry page's Engines section, which owns the `engines[]` rows; this page renders every engine's powerplant data against the rows Geometry created and adds or deletes none (`field_registry.LIST_ROW_OWNER`). The paths are unchanged, so nothing the module reads moved. **Each engine's conditions are tagged with an identity that is unique in the installation** (`engine_tags`, #241): the designation alone where it already separates them — nothing renames on a mixed installation — and the designation plus the side, read off the engine's own butt line, where two engines share one, which is the Baron's case (two `CONTINENTAL IO-550-C`, six conditions, three titles). The tag is applied **before** the `CaseRef` is minted, so the load-case index and the applied CSV say which engine `EM-04` is instead of repeating `EM-01`'s description.
- **Optional supplemental FAR 25 cases (concept superset):** The Part 25 basis (`Project.is_part25`; Part 23, the default, leaves FAR 23 output byte-identical) appends the **non-duplicative 14 CFR 25.361/25.371** engine cases for **turbopropeller** engines, with case ids from `EM-50` so no Part 23 id moves (design note 87). Because the AC 23-19A correction now factors the FAR 23 takeoff case too, for a turbopropeller the FAR 25 torque cases 25.361(a)(1)(i)/(ii)/(iii) became **bit-for-bit duplicates** of the corrected 23.361(a)(1)/(a)(2)/(a)(3) and were **removed**. Only the three genuinely additive cases remain: (a)(3)(i) `stoppage torque @ 1g` (23.361(b)(1) reports the torque alone), (a)(3)(ii) `max-accel torque @ 1g` (no FAR 23 analog), and 25.371 gyroscopic on the **A2 limit load factor** (23.371(b) fixes the vertical at 2.5g). 25.371 uses the **fixed FAR 23.371(b) rates (2.5/1.0 rad/s)** as a conservative concept stand-in for the maneuver-derived rates (the tool does not solve 25.331/341/…). These stay on the Part 25 basis — *not* folded into the FAR 23 path — so the Appendix A/B oracle (locked to **6** turboprop conditions and a **2.5g** gyro vertical) is unchanged; making them unconditional would break oracle-lock. New optional input `EngineInput.max_accel_torque` (blank → `max_engine_torque`). Reciprocating/jet engines are out of scope (25.361(a)(2) defines no recip factor; the math is prop-centric) → no FAR 25 cases. Sourced from `reference/14CFR_Part25_engine_torque.md`; **formula-closure tested** (no McMaster Part-25 oracle). GUI: the certification basis on the Geometry page (design note 80 D-80.9).
- **25.371 gyro under-prediction guard (P1-5, D-2).** The fixed 2.5/1.0 rad/s stand-in is conservative only while the concept's real rates stay at or below it; the gyro moment is linear in body rate, so an agile concept would be under-predicted silently. Two optional advisory inputs, `EngineInput.design_yaw_rate_rad_s` / `design_pitch_rate_rad_s` (blank → no guard; **schema v22 → v23**, additive), let the engineer declare the concept's real 25.371 rates. When a declared rate **exceeds** its stand-in, `condition_25_371`'s note becomes an explicit `WARNING -- gyroscopic loads UNDER-PREDICTED …` (naming axis, rate and moment ratio) and the GUI renders it as `st.warning`. **Warn-only** by decision D-2: the declared rates are *advisory* — the reported Myy/Mzz stay at the fixed stand-in (no re-derivation; solving the real maneuver-rates is deferred). The GA/oracle path (no declared rates) is unchanged.
- **Derive-by-default (note 36 OV-7, #97):** `engine.effective_engine`/`resolved_engines` resolve each engine onto a local copy — a blank `limit_load_factor` derives from the FAR 23.337 limit (`design_speed_values(project).n`; a 0 LIMNZ silently zeroed every mount case, C210-41) — and because that derivation reads the wing planform, a half-entered one is **refused by name out of the resolver** rather than resolving to 0 (#122, the #71 contract): only an incomplete `speeds` slice lets the blank stand. With an `engine_mass_item`/`prop_mass_item` selector set (schema v56; **set on every engined fixture since #384**, which also warns `engine_mass_row_unlinked` when a selector is blank beside a row that names an engine or a propeller) the engine/prop weight and CG falsy-derive from the named `weight.items` row (D-25 mass SSOT; matched with `same_name`, refused by name when no row matches, `engine_mass_row_mismatch` warns on a typed disagreement). A typed LIMNZ that disagrees with the airplane's n₁ warns `engine_load_factor_mismatch` (#331): the engine-mount cases scale condition A to LIMNZ (note 66 D-66.4), so a disagreement loads the whole airplane at a factor its V-n does not fly. An airplane whose declared limit exceeds the 23.337 minimum enters it as `speeds.chosen_n`, not as LIMNZ alone; G-66.3 pins LIMNZ = n₁ on every engine fixture. Every engine consumer — the mount loads, the LRA beam model, WINGGEOM's engine stations, the nacelle sketch, OEI and hub thrust — reads through the one resolver.

### ONENGOUT — One-engine-out loads ✅ DONE (C9)
- **FAR §:** 23.367 (unsymmetrical loads due to engine failure), multi-engine.
- **Source:** Ch 11, `ONENGOUT.BAS`. Implemented in `sloads/modules/one_engine_out.py` (registers `"one_engine_out"`).
- **Speeds (#522):** VC, VD and the VS substitute come from `structural_speeds.cruise_dive_stall`, the design speeds; no module outside STRSPEED reads `chosen_vc` or `chosen_vd` (guard `tests/test_design_speeds_read.py`).
- **Reads:** `Project.one_engine_out` (`OneEngineOutInput` — the failure-transient timing: thrust-decay / windmill-drag / rudder-travel times, integration step, failed-engine index); the failed `Project.engines[i]` (HP, prop diameter, butt line, and the entered windmilling disc drag coefficient `windmill_drag_cd` — the march's windmill drag is `C_D·q·πD²/4` when it is entered, else the Glauert bound, through `one_engine_out.windmill_drag`, design note 66 D-66.12b); `Project.vtail_loads` (ARVT, areas, rudder deflection, `xv25`/`xv50`); **every FLIGHT loading** (`one_engine_out.march_states` — `IZZ` and CG from the distributed masses; see below); `Project.speeds` (VC/VD, VS when no VMC is entered, shoulder altitude). The 25%/50% MAC v-tail stations are the `xv25`/`xv50` of `VTailLoadsInput` (`xv50` added in C9).
- **Writes:** the maximum asymmetric **vertical-tail** load per speed (VC ultimate / VD limit / the low end, VMC or VS) — a `ModuleResult` with one `ConditionResult` each (engine thrust, windmill drag, max yaw rate, **max tail load**, 25%/50% MAC loads at peak, time to recovery). Non-recovery (below VMC) is flagged. The full time history is available on demand (`time_history`) for the Streamlit re-run; it is not persisted.
- **Safety factor is a case-definition attribute (M1-5, review T7).** The SF is owned by the **load-case definition**, not the speed: how the governing regulation *classifies* the load (LIMIT vs ULTIMATE) sets the factor, and the same case definition also fixes the **speed range** it is considered over (swept, below). Being a *failure* case does not by itself reduce the factor. 23.367(a) (turbopropeller; Ref 1 Ch 11 p87; VMC = minimum control speed, Method allows VS/VSF substituted for VMC) defines two cases: **(a)(1)** power failure from **fuel-flow interruption** — **LIMIT → SF 1.5**, considered VMC→VD (a failure case that keeps the full factor); **(a)(2)** **compressor-from-turbine disconnection / turbine-blade loss** — **ULTIMATE → SF 1.0**, considered VMC→VC (a "limit treated as ultimate" value; the previous default 1.5 double-factored it). The **VS** point (VS substituted for VMC, the shared floor) is reported as a **LIMIT** design point (**SF 1.5**, decided 2026-07-20). Each case declares its `load_class`/`safety_factor`, speed range and basis as a row in the `_load_cases` table (`_LoadCase`), carried onto the `ConditionResult` (`safety_factor` + `note`), so the deliverable renders `lbs-ULT` with the correct `SF`. (23.367(a) is turbopropeller-specific — the `is_turboprop` gate and the VSF alternative VMC substitute are backlog M4-3.)
- **Method:** a **time-marching yaw simulation** (ONENGOUT's scheme: rate += acceleration·DT, then angle += rate·DT + ½·acceleration·DT²), reusing the shared v-tail aero helpers (`sloads/modules/_vtail.py`: AVT lift slope, EFFECTV, the EF large-deflection chart) that SELECT also uses.
- **The drag schedule, the (a)(2) decay and the sweep (design note 74, #405).**
  - **Schedule.** The failed propeller's thrust ramps to zero over the decay time, then its windmill drag builds to the peak (the entered `windmill_drag_cd`, else the Glauert bound) by `windmill_drag_time_s` (Lomax §9.3.1 p151's linear variation). With `EngineInput.feather_travel_time_s` entered, the pilot starts the feather at `constants.CORRECTIVE_DELAY_S` (2 s, 23.367(b), an owner assumption stated on every such case as `one_engine_out.FEATHER_ASSUMPTION`). The drag then ramps linearly from its 2 s value to the feathered propeller's, Torenbeek App. G-8.2 Eq. G-83 p554 (`feathered_drag_cd`, 0.00125·B_p·D_p² of drag area). Blank: the drag holds at the peak. The ramp has one owner, `_feather_drag`, which both `_moment` and `engine_forces_at` read. No autofeather is modelled: it is armed only for take-off and activates later than the pilot's 2 s (D-74.4).
  - **23.367(a)(2).** The case decays its thrust over `OneEngineOutInput.mech_failure_decay_time_s` (default 0.02 s, Lomax p151's 0.02–0.10 s) at a step of at most half of it, and never takes the feather.
  - **Sweep.** Each failure case is marched at `OEI_SWEEP_POINTS` (11) speeds from the low end to VC or VD, at its altitude, and delivered at the recovered speed with the largest peak fin load, the top end winning a tie. The low end and an entered `speeds_kt` are not swept. A top end that does not recover is delivered as it is (OR-174). The case note states the sweep (`VtailCase.statements`).
  - **On a turboprop with no `windmill_drag_cd`**, the warning `windmill_drag_bound` states the bound's drag against the live engine's thrust and its drag power against the engine's rating (`one_engine_out.drag_power_ratio`), at the (a)(1) case.
- **Validation:** **sub-formula exactness** vs `ONENGOUT.BAS` (thrust, windmill drag, AVT, EFFECTV, EF, density ratio) + integration/physics closure (recovery, yaw-rate peak, time-step convergence) + refactor-parity with SELECT. The printed **Appendix B twin oracle is unavailable** — Appendix B is absent from the available copy, `reference/FAR23Loads_Code.pdf` (only the Appendix A GA single is present) and the FAA User's Guide Ch 22 gives partial inputs/no outputs; recorded as a deferred item. **Fixture coverage (2026-08-13):** the module was registered but **unrunnable on every shipped fixture** — the ATR fixture and `dhc8_dash8` entered the `one_engine_out` slice with no engine horsepower, the other four entered no slice, so the whole simulation path was exercised only on constructed inputs (same class as the `tail_mass` gap). The shipped turboprop enters **take-off and max-continuous shaft power** — PW120 2000/1700 shp, converted from the certificated kW in **EASA TCDS IM.E.041 issue 07 (20 Dec 2023) §5**; `dhc8_dash8` carried the PW121 pair (2150/1950 shp) until #264 retired it — and `tests/test_one_engine_out.py::test_the_shipped_turboprops_execute_onengout` is the standing gate. Both fields are entered deliberately rather than left to `_engine_power`'s one-sided fallback: `use_takeoff_power` is the user's choice of rating and a fallback would make it silently. Its **VS cases do not recover** (full asymmetric power at the clean stall speed is below VMC) and say so in band.
- **Limitation — propeller installations only.** Both terms of the yawing moment are propeller relations from `ONENGOUT.BAS`: thrust `= HP·550·0.85/V` and Glauert windmilling `∝ DIA²`. A turbofan/turbojet multi is **not covered** — the thrust term becomes a shaft-power surrogate and the windmill term collapses to zero with the propeller diameter, understating the asymmetry — which is why `concept_regional_jet` enters **no** `one_engine_out` slice rather than a plausible-looking one. Single-owner wording: `one_engine_out.PROPELLER_ONLY_NOTE`, carried as the `engine-failure-propeller-only` standing limitation in every methods-and-limitations stamp. **Enforced (M4-3(b), 2026-08-16):** `_case_inputs` raises `MissingInputError` when the failed engine's `prop_diameter_in` is zero, so `run`, `time_history` and the UI page all refuse; the gate is the propeller disc rather than `engine_type` because `EngineType` has no turbofan member (a fan is entered as `T` with a 0-in disc) and the schema is frozen. Reciprocating twins still run — the turboprop scope of 23.367(a) is a coverage-table statement (`report/coverage.py`), not a module gate. Guard: `tests/test_one_engine_out.py::test_no_propeller_disc_is_refused`.
- **Applicability — the condition must exist before it is simulated (#84, C210-43, 2026-08-24).** The yaw forcing is `thrust · BLENG` with `BLENG = |engine_cg[1]|`, so on a single-engine airplane, or on a multi whose *failed* engine sits on the centreline, it is **identically zero**. Nothing gated that: the march ran with no forcing in it and reported zero tail load, zero yaw rate and — because nothing ever moved back — `"NOT recovered within 60 s — the airplane is uncontrollable at this speed (likely below VMC)"`, a false uncontrollability verdict on a condition the airplane cannot have. It reached the owner on a centreline single in the C210 build review, where the thrust/windmill intermediates all verified to the digit. The predicate is now single-sourced as `applicability.engine_failure_not_applicable`, with **three readers**: `_case_inputs` refuses (so `run`, `time_history`, the CLI and the main GUI refuse identically), the oracle GUI's `render_step` states the reason and **withholds the input form** (the #66/PB-7 shape, one step earlier — there is no input to take, not merely nothing to show), and `report/coverage.py`'s 23.367 row reads it, so the report cannot call the condition analysable while the module declines it. Its old `len(engines) > 1` test missed the centreline twin; coverage keeps its own turbopropeller clause on top (the regulation's scope, where this is the model's — see the Limitation above). GUI pages are keyed by workflow step key in `applicability._STEP_NOT_APPLICABLE`, guarded against the #82 stale-tag defect by `tests/test_applicability.py::test_every_step_predicate_names_a_real_workflow_step`.
- **Every entered engine is failed, and every recovered case is a fin design
  condition (note 44 §21, OR-172/OR-173/OR-174, 2026-09-07).** One engine's
  failure loads the fin in one sense and a fin is sized for both, so each engine
  whose failure produces a yawing moment is marched in turn, with its own case ID
  (`_failed_engine_indices`; an engine on the centreline has no arm and is
  skipped). The published fin load **resists** the failed engine's yaw: an
  engine at `+y` gives a `+y` fin load, and β is the nose's, toward the failed
  engine (`one_engine_out._vtail_sense`; note 44 OR-173 as amended at #285,
  design note 66 §11). `vtail_conditions` publishes the recovered cases as
  `CriticalCondition`s and `select.default_critical` admits them to the vertical
  tail's critical set, from which Section 6, the chordwise and spanwise
  distributions, the applied-load appendix and the exported v-tail deck take them
  unchanged — the split the march already publishes (`LT25`/`LT50` at `xv25` and
  `xv50`) is the split `taildist` and `tail_span` distribute from. **Measured
  LIMIT against LIMIT, this is the governing fin load on every twin in the
  fixture set** — 1.6x `baron_58`'s largest SELECT case, 2.6x the ATR's
  (3.3x on the since-retired `dhc8_dash8`, #264) — and until this step the fin
  was sized without it. The
  chordwise split is read at the instant of **peak total load**, not at each
  quantity's own maximum, which would combine two instants the airplane never
  occupies. Two consequences are *stated* rather than worked around: a 23.367
  condition names no V-n point, so its **case weight is zero and the fin's own
  lateral inertia relief is switched off** (the relief is unconservative and
  worth 0.7-1.8 %). On a **T-tail** its horizontal-tail tip transfer is paired
  with the 1 g parent point the balanced deck assembles the case on
  (`engine_out_cases.oei_parent_point`, design note 51 D-51.1a), and carries the
  AC 23-9 induced rolling moment of the case (D-51.3b).
- **The low end is VMC when entered, else VS as the stated substitute, and it
  flies at the take-off altitude (#333 ruling 1).** `OneEngineOutInput.vmc_kt`
  (KEAS, cited to the AFM or TCDS; non-positive is refused by name) replaces VS
  as the shared low end of both speed ranges, labelled `VMC`. When it is blank,
  VS stands and the case's basis says it is the Method's substitute (Ref 1 Ch 11
  p87), which holds only where VS ≥ VMC. The low-end case runs at
  `takeoff_altitude_ft` (default 0) because VMC is a take-off condition and the
  live engine's thrust at one power is higher at sea level's lower true airspeed;
  VC and VD stay at `altitude_ft`, else the shoulder (Ref 1 p87). One owner,
  `one_engine_out.load_case_altitude_ft`. The march stamps each condition's
  altitude on `CaseRef.altitude_ft`, so the case index states it per subcase and
  `tail_span` (the T-tail Mach) and the deck's parent search read it there
  (`condition_altitude_ft`) rather than deriving it again. The deck assembles
  VMC, like VS, on `STALL 1G`.
- **The airplane state is every FLIGHT loading in turn (design note 86, #487).**
  `one_engine_out.march_states` lists them: each with its own CG and the yaw inertia of
  its distributed masses, and a loading that cannot be derived on the rod estimate at
  the case's CG. The largest recovered peak fin load is delivered; the condition names
  its loading (`CaseRef.cg`), the balanced deck assembles it on that CG case's 1 g
  point (when the weight items cannot produce that loading, the largest case over those
  they can stands in for it, `... SUBSTITUTE`, note 88 D-88.5), and a loading at which the yaw did not recover is named on the case, in the
  deck and in validation (`oei_case_not_recovered`). An entered `izz_slugft2` is not
  read and is named (`entered_inertia_ignored`); an entered `xcg_in` is the CG of all.
- **On `rod_estimate` it is the heaviest derivable FLIGHT loading, aft-most among
  ties (#333 ruling 4).** `weight_onecg.mass_basis` is the one owner. The march
  takes `IZZ` and CG from that loading through WTONECG's `weights_and_inertia`,
  and the balanced deck assembles the case on the same CG case's 1 g point
  (`engine_out_cases._heaviest_derivable` delegates to it), so the transient and
  the airplane it is applied to are one state. On the shipped twins that is
  `aft gross` at MTOW. A project with no derivable FLIGHT loading is refused by
  name, never sized on WTONECG's all-items loading (which sits 20 % above MTOW
  on `atr42_300`). `izz_slugft2`/`xcg_in` still override. The step requires
  `weight`, not `mass`. Measured against the all-items state when the rule was set: the ATR fixture VD
  +0.3 %, `baron_58` VD −1.6 % (the fin load is driven by `IZZ` and the tail
  arm, and the all-items loading's extra mass sits near the CG).
- **A case that does not recover is stated wherever it would have appeared
  (OR-174; #333 ruling 2).** The march bounds itself at 60 s; a load at that
  bound is where the integration stopped, not a design load, so
  `vtail_conditions` omits it and it reaches no envelope, distribution, appendix
  or deck. It is stated instead: `run` reports it in full with the
  uncontrollability statement; the balanced deck's record of conditions not
  assembled names it (`not-recovered`) with its speed, altitude and the fin
  incidence it reached (`SkippedCondition.detail`, from
  `engine_out_cases.unrecovered_detail` — KEAS, ft and deg only, because the
  record is written into the SI deck as it stands); and the validation warning
  `oei_case_not_recovered` carries the same numbers, the fin load at the bound
  and the fix (enter the cited VMC, or check the rudder power). `atr42_300`
  cites no VMC yet, and its VS case recovers on both engines. A recovered case
  is judged against an entered `vtail_stall_alpha_deg` (design note 73 D-73.6);
  with none entered, which is every shipped fixture, its note says the fin was
  not checked. The simplified method runs the linear fin to large sideslip.
- **The headline load is keyed `fy_side`.** It is the fin's side load and the
  case index maps loads by key; under `max_tail_load` every 23.367 row reached
  the published case file with an ID, a regulation, a speed, a factor and no load
  at all (OR-180). The report-facing `CriticalCondition` uses SELECT's own
  `total_tail_load` instead — two consumers' names for one number, each in the
  object its consumer reads.
- **23.367(a)(2) makes the vertical tail's files mixed-basis.** It is prescribed
  ULTIMATE at SF 1.0 while every case beside it is LIMIT at 1.5, so a v-tail
  chordwise or spanwise file now carries one ultimate row among limit ones. Per
  note 49 OR-118a such a file keeps **plain** load columns and states the basis
  per row in its `SF` cell; only an all-ultimate file carries `-ULT`. The owner
  of that rule is `safety_factors.shared_ultimate`, read by both the document
  and the export; it asks each case's load class, never its factor (#516).
- **Notes:** First module to exercise the first-class multi-engine `Project`. The large-deflection chart EF (subr 10000, a fit of Dommasch fig 12:3) is owned by `_vtail.large_deflection_factor`, whose caller names the surface: the march uses ONENGOUT.BAS's own rudder curves, SELECT's elevator uses SELECT.BAS's (the two listings differ; register entry in `02_approved_corrections.md`). SELECT's static v-tail loads do not read the chart: their `rudder_large_deflection_factor` is entered.

### LGFACTOR — Landing load factor ✅ (Step C10)
- **FAR §:** 23.473 (ground load conditions), 23.725 (drop test).
- **Source:** `LGFACTOR.BAS` (Appendix C p483). Module `modules/landing.py`.
- **Reads:** `Project.landing` (wing area / landing weight / strut stroke / tyre OD & hub / lift factor / strut type); wing area falls back to the `Project.geometry` wing.
- **Writes:** nothing to `Project` (M2R-4: `build_landing`/`run` are pure). The estimated **gear factor NLG** — the work-energy ratio, the peak gear force over the weight, the ground reaction factor of 14 CFR 23.473(e) — and the airplane inertia factor **`N = NLG + L`** are **returned** on `LoadFactorResult.gear_load_factor`/`.airplane_load_factor` (design note 72 D-72.1; `landing.drop_energy_ratio` is the balance's one owner). `LGFACTOR.BAS` prints the ratio as N and `N − L` as NLG, subtracting the wing lift twice — an approved deviation (`02_approved_corrections.md`, #401). The former write-back `Project.landing.n` field was removed (v32), since rendering the page must not mutate the project.
- **Validation:** Appendix A `LGFACTOR.OUT` p236 (V 9.0048; the printed N 3.0951 is locked as **NLG**, N = 3.7621; the printed NLG 2.4281 is the cell deviated from) within ±0.1% — gate G-72.2 — plus the energy-balance closure **G-72.1** (`tests/test_landing.py`): a single-mass drop with no energy equation, whose measured stroke and efficiency put into the ratio give the simulated peak gear force over the weight.
- **Notes:** Feeds LANDLOAD. `V = 4.4·(W/S)^0.25` clamped 7–10 fps; energy efficiencies 0.3 tyre / 0.5 spring / 0.75 oleo. The wing lift factor `L` is a **free input** (note 37, LF-4): 0.667 is FAR 23.473's default and 1.0 the FAR 25.473(a)(2) basis — both GUIs caption them as guidance (`app_shell.components.LANDING_L_FAR_CAPTION`, one string, gate G-LF-6), and the honest bound on the pair is the 23.473(g) floor policy below, not an input cap. **Unsprung mass (note 72 Q5):** the single-mass balance omits the unsprung mass's kinetic energy, so against a two-mass drop the ratio is 3–6 % below the gear factor — non-conservative, inside the base method's band (`theory_sources.md` §Base-method uncertainty), and not corrected: LGFACTOR is the design-stage estimate that 23.473(f) supersedes by test. **`ga6_normal` enters N = 3.167 below its own energy N of 3.764**, so the entered-below-computed caution (LF-7) fires on the oracle fixture by design (`examples/ga6_normal.sources.md`, note 72 D-72.4): p230 reproduces at NLG 2.5 and nowhere else.

### LANDLOAD — Landing loads ✅ (Step C10)
- **FAR §:** 23.473–23.499 (ground loads: level, tail-down, one-wheel, side, braked, supplementary nose wheel).
- **Source:** Ch 20, `LANDLOAD.BAS` (Appendix C p468). Module `modules/landing.py`.
- **Reads:** the **landing-gear geometry** (main/nose axle `(X, Z)` at 3 deflection states, rolling radii, tread, strut type) from the single-source **`Project.geometry.landing_gear`** (`LandingGearGeometry`, Step G6b) — `build_landing` resolves it onto a local **effective** input copy before the reaction solve (`_effective_gear_input`, M2R-4: no write-back to `Project.landing`), so the LANDLOAD math is unchanged; the **non-geometry** LANDLOAD inputs (strut stroke, tyre OD/hub, lift factor, tail-down angle, the optional governing `airplane_load_factor` — note 37) and the LGFACTOR result stay on `Project.landing` (**`wing_area_sqft` is derived from the geometry wing, Step M2-6, via `landing._wing_area` — not stored**); **both design weights from `Project.weight`** — `max_landing_weight_lb` (MLW, decision **G-4**) and `max_takeoff_weight_lb` (MTOW, decision **G-14**), read through `sloads.cg_cases` and passed to `landing_reactions` explicitly; and the per-CG weight & CG as the **three roled `GROUND` cases** of the one shared `weight.cg_cases` list (decision **G-3**) — **three explicit, distinct loadings are required** (aft max landing, fwd max landing, fwd light; UG fig 18.2), resolved by `cg_cases.landing_role_cases`. *(Before G6b the gear geometry was carried on `Project.landing` and duplicated by the coarse `LayoutInput` gear fields — now retired.)*
- **Refuses:** main and nose axles at the same station in either deflection state (`landing.ground_angles`, `MissingInputError` naming the state) — every ground angle divides by the stagger, and equal stations are a gear record added and not yet filled (both at the datum), never an airplane (#330; the gear report and section 16 read the same function).
- **Writes:** **42 `ConditionResult`s** (M4-17e; note 44 OR-185; 1 + 8 + 33) → `ModuleResult` / CSV: the LGFACTOR condition, the largest **main-gear** and **nose-gear** reaction of each FAR ground family (8 — two rows for the families that load both gears, one for those that lift a gear clear), and the **full 33-case matrix**, one condition per case. Each matrix row carries VMP/DMP/SMP/RMP + VNP/DNP/SNP/RESULT (`lb` → `lbs-ULT`), the unbalanced pitch/roll/yaw moments (`lb-in` → `lb-in-ULT`) and the **dimensionless** ground-line inertia factors NVP/NDP/NS (units `""` — load *factors*, so no `-ULT` marker, never scaled, blank `SF` column). Cases 25–33 (23.499 supplementary nose) are nose-only in that *primed* set. **The delivered load is a body-frame force with a stated point** (design note 38 GF-6, #134): every case also emits, for each of **three wheels — nose, left main, right main, all three always, an unloaded gear at zero rather than omitted** — the airplane-datum `Fx, Fy, Fz`, the **location `x, y, z`** it acts at and the gear reference node it is delivered to, with the strut state and Appendix A's own point-of-load column named in the condition note (`axle` on 1–12 and 25/26/28/29/31/32, `ground contact point` on 13–24 and 27/30/33 — design note 39). It is built *from* `gear_loads.applied_wheels`, so the statement a stress model reads and the load the deck applies cannot come to differ. Also emitted: the **fuselage-axis angle** (p231's column, units `deg`, an attitude and never a load) and the **airplane-datum load factors NR/NV/ND** and **unbalanced moments** of p232/p233, both under the #134 approved deviation. **The two frames are named on the value** (`LoadValue.frame`, schema v58, `sloads/frames.py`) and the render boundary reads it: **the CSV carries the body frame only and the primed set stays in the text report**, drift-guarded both ways so neither can leak into the other. **The application point is named on the value too** (`LoadValue.point`, schema v59, vocabulary `gear_loads.POINTS`) and the delivered CSV states both words in-band, in a `Frame` column and an `Applied at` column (#141): the point used to ride only in the condition note and the GUI captions — neither of which the CSV carries — so it reached a standalone consumer numerically only, as `x`/`y`/`z` per gear, and nothing said whether case 1 acts at the axle or at the patch a rolling radius away. The force row and the location row of one wheel name the point; the **reference-node** row names none, because the node is where the reaction is transferred *to*, not where it acts. Both are ordinary columns under the data-shaped floor, so the all-empty prune drops them from every module that names neither and no other module's CSV changes. Both GUIs caption their reactions tables from the one function that holds the manual's own words. Summary and matrix rows for the same case share a `CaseRef.case_id` — they are the same physical case. The airplane-datum reactions (`vm/dm/vn/dn`) are **surfaced from step 10 piece 3** (decision **G-12**): they are what the assembled ground cases apply at each gear reference point, and what the gear load report states as the airframe end of the leg. Each row also carries `weight_lb`, the design weight the case is computed at — **not** the named loading's own weight on cases 13–22, which 23.473(a) lets LANDLOAD scale to the take-off weight via `WR = GW/MLW`. **`WR` applies to the two max-landing loadings only** (`LANDLOAD.BAS` 860/870/880/890/900 and the 23.499 branch): the third (light) loading is already below the landing weight and is carried bare, so `WL(15)`, `WL(18)`, `WL(23)`, `WL(24)` and the supplementary-nose cases 31–33 are `WCG(3)` with no ratio. Applying `WR` to any of them overstates the case by up to 6.1 % on the shipped fixtures (#135); guard `tests/test_landing.py::test_the_light_loading_never_takes_the_gross_weight_ratio` pins the rule at all four sites at once, since three of them were already right. The loading a case is computed at is owned by `landing._loading_index`, which is *not* a plain 3-cycle: cases 19–24 are three loadings × **two drift directions** (23.485's inboard/outboard pair), which the `WL` table and both unbalanced-moment tables say and the per-case record repeats. Landing is a property-style table, so it routes through `report.results_to_rows`; `report._LOAD_CASE_LABELS` is deliberately **not** extended — `load_cases_to_rows`' single-point-load schema (one location, one vertical/side/thrust triple) cannot hold a *pair* of reactions at two stations plus three unbalanced moments without losing the nose reaction or fabricating locations.
- **Validation:** Appendix A `LANDLOAD.OUT` **fully oracle-locked** — p230's gear-geometry intermediates (K 0.324, GAMMA 17.978, ground angles, BETA, the AP/BP/DP/CP lever-arm table) and **every printed cell** of p231 (ground line), p232 (airplane datum) and p233 (limit unbalanced moments) for all 33 cases, at each page's own print resolution. The pages are OCR-garbled in the bundled PDF but not illegible: rendered at 200 dpi they read cleanly, and were transcribed 2026-08-29 (#138). Appendix A's construction figures **p234** (level) and **p235** (braked roll) are oracles too — p235's lever-arm row is the reference the `BETA(2)` correction is pinned to, in place of the p230 table it contradicts (approved deviation, `02_approved_corrections.md`; the deviated-from cells stay transcribed beside the corrected ones).
- **Notes:** **Tricycle gear only** (UG Table 2.1). **The governing load factor is `N`, entered; `NLG = N − L` is derived, never entered (note 37, #123, schema v57).** The manual's LANDLOAD runs at a rounded design load factor distinct from LGFACTOR's computed value (p230 reproduces only at NLG 2.5, an implied N = 3.167 its own LGFACTOR page never prints — `ga6_normal` makes that implicit choice an explicit input, LF-9); the old `gear_load_factor` NLG override stated that rounding on the wrong variable and made `L` **inert on the vertical reaction** (`VMP = ½·NLG·W·AP/DP` read NLG and nothing else, so changing the lift assumption moved no wheel load) while the page reported the energy-derived N the reactions were *not* computed from. `landing.governing_load_factors` is the one owner of the pair: entered `N` (else energy `N`), `NLG = N − L`, with `N ≤ L` refused by name (LF-5). The LGFACTOR condition reports both the energy rows (oracle-locked) and the governing rows the matrix ran at. **23.473(g) floor policy (note 37 LF-6, superseding the M2-8 concept-only warning):** `landing.far23_473g_floor_violations` (floors in `constants.py`) is the single owner; a governing pair below `N ≥ 2.67` / `NLG ≥ 2.0` is a **named refusal in a FAR 23 category** (`build_landing`) and a warn-only note in concept (`run`); drift-guarded in `tests/test_landing.py`. Both GUIs seed `N` from the computed energy value with a way back to computed (checkbox in `app/`, unfilled-Optional + "✕ clear" in the oracle GUI), render `NLG` as a derived output, and caution when the entered `N` sits below the energy value (`landing.below_energy_caution`; `cessna_210` trips it, gate G-LF-6). **`cg_cases` are required, not auto-derived (M2-8):** the earlier fallback took *both* max-landing corners from the single heaviest `Project.mass` case, so the fwd/aft pair was degenerate and the nose-gear/braked-roll lever arms (`AP/BP/CP` about `xcg`) — hence those reactions — were under-predicted; `landing._cg_cases` raises when no roled `GROUND` case exists (WTENV's structural fwd/aft CG limits, `validation.wtenv_cg_limits`, are the intended source). **M2R-5:** the three loadings gained a real editor, seeded from those WTENV limits (fwd/aft stations + gross/fwd-regardless weights) — previously project-JSON only. **Step 10 piece 2 (G-3) re-homed both:** the editor is the Weight & Mass Properties page's **Payload Cases** tab, which is now the sole editor of every weight/CG case and carries the `analyses` / `role` columns; the seed is the pure calc helper `cg_cases.seed_landing_cases`, offered as the CG Cases table's seed button on the Weight & Mass Properties page (`cg_cases.seed_plan`, the items-seed contract — adds, never deletes, the plan stated before the click; #387, which gave the two seeders their first caller since the front-end retired at #270) and never written by a render; and the Landing Loads page's CG table is a **read-only** view of the three roled cases. **M4-17c — seed hardening:** the seed never emits a zero cell. The waterline comes from `Project.mass.cases[0].cg_z` (WTONECG) and is left **blank** when no mass slice exists — the former `0.0` fallback put the CG on the ground line and produced nonphysical negative nose reactions (−233…−2887 lb on GA-6) and braked-roll main loads ~2.6× the p230 oracle, silently; the forward station now comes from the new **`validation.wtenv_fwd_cg_limit_at_weight(project, weight_lb)`**, the WTENV forward limit interpolated (clamped, never extrapolated) *at* each row's weight — Appendix A p230 reads 76.12 in at the 3230 lb landing weight, where the weight-agnostic `wtenv_cg_limits` hull gives 72.64 in; and the max-landing rows are blank rather than seeded at full MTOW when the max landing weight is unset. The page blocks the reaction compute until every row has a positive weight, station **and waterline**. **M4-17d — hierarchy & sanity validation:** `validation._check_landing_hierarchy` (input-side: `gross_ge_max_landing`, `landing_light_le_max`, `landing_light_not_lighter` — a `fwd_light` case at exactly the max landing weight claims the light corner while answering the heavy question (C210-14, #99) — `landing_cg_ordering`, `landing_cg_below_axle`, `landing_cg_names`) and `validation.landing_reaction_warnings` (post-compute: `landing_negative_vertical`, `landing_zero_nose`, kept out of `consistency_warnings` so no definition page pays for a gear solve). Warn-only, silent on the Appendix-A GA fixture. The three loadings are consumed **positionally**, and that order is now an explicit `CgCase.role` (**G-3a**) rather than a name match: `cg_cases.landing_role_cases` returns exactly one case per role, in role order, and **raises** rather than reordering or padding. `gross_ge_max_landing` and `landing_cg_names` left with the fields they policed — `GW` is no longer an overridable copy but the MTOW SSOT, and the canonical-name check was the workaround for the contract the role replaced; `landing_case_weight_is_mlw` took their place, since a roled max-landing case that disagrees with MLW is an error and not a preference (**G-4**). **M4-17e — critical-case ranking:** `critical_reaction` ranks on the full `√(V²+D²+S²)` rather than the printed two-component `RMP`/`RESULT`, which excluded the side load and made the 23.485 pick a tie-break accident; numerically inert on every bundled example. **Note 44 OR-185 (2026-09-07) made the rank per gear.** It had been `max(main-wheel resultant, nose-wheel resultant)` returning one case per family — which is not a tie-break between two candidates for one title but a comparison between two *different gears*, the loser's larger reaction on the other gear being discarded. On every shipped example the two-wheel level landing won 23.479(a) on main-wheel load, so the **three-wheel level landing appeared in no summary at all**, although its nose reaction is the largest of the family (1786.8 lb on `ga6_normal`, 4194.3 on `baron_58`, 8178.8 on `concept_regional_jet`) and it is the condition the fuselage section's advisory forward-references by name. `critical_reaction(cases, far, gear)` now takes the gear and returns `None` where the family puts no load on it, so a family yields one summary or two and never a row of zeros presented as a critical case. **No down-select is a selection (OR-184):** the oracle report's Section 12 and Appendix F carry all 33 conditions and say so — a ground case sizes a gear member through a load path this analysis does not model, so the summaries are a reading aid and are labelled one. *(The M2-8 concept-only 23.473(g) warning is superseded by the note 37 floor policy above; the computed energy `N`/`NLG` stay untouched either way, so the Appendix-A oracle — 3.0951 / 2.4281, both above the floors — is unaffected.)*

---

## Modern additions (no `.BAS` oracle)

These are registered calc modules with no original program and **no manual
regression oracle**; Appendix A/B geometry is used only as a *sanity* fixture.

### configuration — General configuration & layout (Step C5)
- **FAR §:** none (modern addition; geometric source of truth, not a FAR condition).
- **Source:** `sloads/modules/configuration.py`; method refs Reference 1 Ch 5
  (trapezoidal MAC) and Ch 8 (tail-volume neutral point).
- **Unified geometry slice (Step G1):** the parametric layout is `Project.geometry.parametric`
  (`LayoutInput`) — formerly the separate top-level `Project.configuration` slice, now
  folded onto `GeometryInput` alongside `.surfaces` (WINGGEOM planforms) and a new
  `.fuselage` outline (`FuselageOutline`: `FuselageSection` width/height vs. station,
  the station-area table for the three-view body profile and the Step G4 pitching-
  moment estimator). **The `.fuselage` outline is the sole shape source** and,
  since design note 69 (D-69.3/D-69.4), the only home of the body's scalars:
  `FuselageOutline.body_drag_waterline_z` (0 derives the wing plane, note 24
  D-1) and `FuselageOutline.airplane_length_in` (SELECT's LF, a collapsed
  override: blank derives the outline's length through
  `derived_geometry.airplane_length_in`, typed governs and is marked). The
  length/width/height summaries `LayoutInput` carried are gone — every reader
  calls `derived_geometry.fuselage_summary` on the outline — and so are the
  **five parametric wing scalars** (area, AR, taper, LE sweep, LE root station,
  D-69.2): `LayoutInput` holds only what a planform polyline cannot carry
  (`root_waterline_z`, `dihedral_deg`, `datum_x`, `tail_type`, `h_tail_z`,
  `htail_dihedral_deg`). One **Geometry** page owns and edits the whole slice,
  in the section order **Surfaces, Fuselage, Engines, Parametric, Empennage,
  aileron, flap, gear** (D-69.5/D-69.18; registry order is page order, guarded).
  The schema ledger is the comment above `SCHEMA_VERSION` (`PROJECT_GUIDE.md`);
  a file written by a released schema migrates on load (`sloads/migrations.py`).
  A key the reader does not know is dropped with a warning naming it, and the
  stored `mass` slice is rebuilt from the weight rows (design note 82).
- **The planform the page reports is the analysis's (D-69.2):** `_wing_geometry`
  integrates the stored `wing` surface through `wing_geometry.surface_properties`
  — the condition is titled **"Wing planform (WINGGEOM)"** and carries S, span,
  the polylines' root and tip chords, MAC, XLEMAC, YMAC and AR — and the
  stability estimate takes the same MAC frame. Until v77 the module regenerated
  a two-point trapezoid from the five scalars; on `ga6_normal` that put XLEMAC
  at 56.73 against the planform's 63.62. A project with no `wing` surface is not
  ready, by name.
- **Single-source landing gear (Step G6b):** the tricycle-gear geometry (main/nose
  axle `(X, Z)` at compressed/static/extended, rolling radius, strut type, tread)
  lives in `Project.geometry.landing_gear` (`LandingGearGeometry`); LANDLOAD reads it
  (synced onto `Project.landing`), and the retired coarse `LayoutInput`
  `main_gear_x`/`nose_gear_x`/`track`/`gear_height` are **derived** by
  `gear_stations(layout, landing_gear)` (ground = static axle `Z` − rolling radius) for
  the three-view and the tip-back/overturn/clearance estimate. `io` migrates a pre-v28
  file's top-level `landing` gear into `geometry.landing_gear`.
- **Single-source empennage (Step G6):** the horizontal-/vertical-tail + elevator/
  rudder geometry lives in `Project.geometry.empennage` (`EmpennageInput{htail, vtail}`,
  the analysis-native `TailLoadsInput`/`VTailLoadsInput`). `Project.tail_loads` /
  `.vtail_loads` are **properties** proxying to it (so SELECT/TAILDIST/BALLOADS/ONENGOUT
  read them unchanged), and the duplicated `LayoutInput` `h_tail_area`/`h_tail_arm`/
  `h_tail_span_in`/`v_tail_area`/`v_tail_arm`/`v_tail_span_in` fields are **retired** —
  the three-view and the tail-volume static margin read the analysis-native values
  (area/span; arm derived from `xt25`/`xv25` minus the 25% wing-MAC station). `io`
  migrates a pre-v27 file's top-level `tail_loads`/`vtail_loads` into `geometry.empennage`.
- **The oracle Geometry page (#95, C210-6; design note 69):** the wing-aero
  fields that live on the h-tail record for SELECT's convenience (ARW, AW, the
  three IW angles) and the `select_input` trio render on the pages their
  *quantities* belong to via `field_registry.DISPLAY_GROUPS` (C210-6/22) — the
  fields stay on their records; only the page and section title move. The
  **Fuselage** section is the outline record's two scalars and its `sections[]`
  table under one heading (two prefixes, one title; `_render_groups` merges
  adjacent groups sharing a title, owner ruling Q3). The **Engines** section
  (D-69.13, #380) holds `engine_layout` and, per engine, `mounted_on`,
  `engine_cg`, `prop_cg`, the thrust line and `prop_diameter_in`; **Geometry
  owns the `engines[]` rows** (`field_registry.LIST_ROW_OWNER`, D-69.14) and the
  Engine Mount page renders the rows it edits with no add or delete control.
  The record-seed button (`RECORD_SEEDS`, C210-1) retired with the scalars it
  seeded. A collapsed override may state its own disagreement band
  (`FieldEntry.band`, D-69.10): the control areas take 1 %, everything else the
  oracle's 0.1 %.
- **Reads:** `Project.geometry.surfaces` (the `wing` planform); `Project.geometry.parametric`
  (`LayoutInput`: wing placement and tail arrangement (`tail_type`, `h_tail_z`));
  `Project.geometry.fuselage` (the outline, for the component stations); `Project.geometry.empennage`
  (tail + elevator/rudder); `Project.geometry.landing_gear` (gear axles/tread);
  `Project.weight.envelope` (aft-gross %MAC for the static
  margin, optional); `Project.engine` (prop geometry for clearance, optional);
  `Project.mass` (WTONECG's per-case rows, optional — Step D4.5 / design note 70
  D-70.4, see `cg_estimate` below). The page (not the calc) also reads `Project.weight.items`
  and `Project.engines` to overlay markers on the three-view (Step D4.6, no calc
  input).
- **Tail sketch (Step G6):** `tail_planform(layout, empennage) -> Dict[str, Dict[str,
  List[(x, y)]]]` returns per-panel `top`/`side`/`front` outline polylines from the
  single-source `empennage` (h-tail area/span `2·htail_semispan_in`, v-tail area/span,
  the 25%-MAC stations `xt25`/`xv25`), a first-order rectangular sketch (constant chord
  = area / span; no taper/sweep data for the tail). It also draws the **elevator** and
  **rudder** as the aft `Saft/S` chord band (`_hinge_fraction(aft_hinge_area, area)`;
  the `elevator`/`rudder` panels). `LayoutInput.tail_type` (`CONVENTIONAL`/`T_TAIL`/
  `V_TAIL`/`CRUCIFORM`) and `h_tail_z` still drive placement: `T_TAIL`/`CRUCIFORM`
  default `h_tail_z` (when `0`) to the top/mid-height of the fin; `V_TAIL` derives two
  mirrored diagonal panels at a fixed 40° dihedral (`_V_TAIL_DIHEDRAL_DEG`). Returns
  `{}` (nothing drawn) when there is no empennage geometry.
- **Writes:** derived MAC / XLEMAC / Y_MAC / AR / span (obtained by running the
  generated wing polylines through WINGGEOM's planform integration — WINGGEOM stays
  the owner), horizontal tail volume, neutral-point %MAC + station, static margin,
  tip-back / overturn angles, prop ground clearance → `ConditionResult`s. The page
  also *seeds* `Project.geometry` with the generated wing `SurfaceInput`, and (Step
  D4.3) approximate component stations into the Weight DB (WTONECG) via
  `component_stations(layout) -> Dict[str, Vec3]` + `match_component_station` —
  pure functions, no new schema (no per-component station sub-model was added; see
  the D-5 decision in `docs/25_notes/05_phase_d_gui_workflow_plan.md`). Keys: `wing`
  (25% MAC), `fuselage` (length midpoint), `h_tail`/`v_tail` (wing 25% MAC + tail
  arm), `tail` (area-weighted h/v average, for WTESTIMA's single lumped "Tail"
  structure-group item), `main_gear`/`nose_gear` (gear station, strut mid-height)
  and `landing_gear` (weight-weighted ~3:1 main:nose average). The seed button
  (`configuration_layout.py`) matches each `MassItem.name` to a key by
  case-insensitive substring alias, most-specific first, and only fills an item
  still at `(0, 0, 0)` — a hand-entered station is never overwritten. The gear
  tip-back/overturn CG (Step D4.5, `cg_estimate(project, layout, geom) ->
  (x_cg, z_cg, source)`) is the true weight-averaged station of the
  **mass-basis FLIGHT loading's** row of `Project.mass` (`weight_onecg.basis_row`
  — the heaviest FLIGHT case, aft-most on a tie; design note 70 D-70.4) when
  present, else the 25%-MAC / wing-reference-waterline first cut; the `source`
  string ("Weight DB, <case>" / "Weight DB, database ceiling" / "25% MAC
  estimate") is surfaced as part of the `ConditionResult` label so the UI
  always states which loading is in play. The gear condition then draws
  tip-back and overturn **for every case row** (labels `… -- <case>`, keys
  `tip_back_angle_case_<n>` / `overturn_turnover_angle_case_<n>`) and names the
  governing case on the headline pair (`tip_back_angle` = the minimum,
  `overturn_turnover_angle` = the maximum).
  Prop ground clearance does not depend on the CG, so it is unaffected by
  which source is active. (Step D4.6) `configuration_layout.py`'s three-view
  overlays a marker per `Project.weight.items` `MassItem` in all three views —
  grouped by `MassItemKind` (color) and sized by `weight_lb` — and a diamond
  marker per `Project.engines[]` entry at its `engine_cg`; this is a
  page-only, calc-free overlay (no new `ConditionResult`s). The page also
  gains a per-engine numeric X/Y/Z override (not drag-and-drop), defaulted to
  the current `EngineInput.engine_cg`, with an Apply button that writes back
  into `Project.engines[i].engine_cg` and re-renders the marker.
- **Validation:** **no oracle.** `tests/test_configuration.py` — analytic-vs-strip
  MAC consistency ±0.1%; Appendix A trapezoid plausibility (MAC 69.246 / MAC butt
  line 87.854, ±10%, since the real wing has an inboard strake); `component_stations`/
  `match_component_station` are checked directly (arm/weighting arithmetic, alias
  precedence, and that ungiven components are omitted rather than defaulted to 0);
  `cg_estimate` is checked directly for both the mass-present and fallback paths,
  and that the gear `ConditionResult`'s CG-station label reflects the active source;
  `tail_planform` is checked for each `TailType` branch (h-tail height per type,
  V-tail's mirrored panels) and for the empty-when-unset backward-compat case.
- **Notes:** all stability/gear figures are first-order estimates (CG at 25% MAC
  when no mass slice is present, true weight-averaged CG once one exists — Step
  D4.5; tail-volume NP with `h_acw=0.25`, `a_t/a_w=1`, `1−dε/dα=0.6`). In concept
  mode the results are flagged unverified extrapolation.

### body_loads — Fuselage net-load distribution (Step C6)
- **FAR §:** none directly (modern addition); the fuselage design conditions it
  distributes are 23.301/23.331, selected by SELECT.
- **Source:** `sloads/modules/body_loads.py`; method refs Reference 1 Ch 15
  (fuselage net-load distribution along the body).
- **Reads:** SELECT's fuselage critical conditions via `select.select_fuselage(project)`
  (not a persisted `Project.envelope.critical` read — it calls SELECT's fuselage
  selection directly), the balancing tail load of each V-n point, on the station
  the trim solved it at (`flight_loads.xtc`/`xtf`) and entered at the tail's joint
  (`body_loads.tail_entry`, read from `joints`: the h-tail attachment, or the fin
  root on a T-tail; #509), `Project.fuselage_mass` (`FuselageMassInput` — the per-station
  lumped fuselage weight distribution, which should exclude wing mass per Ch 15;
  **since design note 63 D-63.8 (#289) the derived table is per condition**: each
  fuselage condition's V-n point names its CG case, that case's loading — entered
  or searched — is the mass state, and `mass_distribution.fuselage_beam_stations(project,
  loading)` lumps that loading's body parts, so a 2,063 lb airplane's beam carries
  1,733 lb of body mass and not the database's 3,070; the entered override table
  stays one per project and `fuselage_override_varies_by_case` says when that
  cannot follow the cases; a condition whose loading the search cannot produce
  is not delivered, because the whole database is heavier than its case:
  `body_loads.withheld_conditions` names it with its substitute of design note 88,
  which is delivered, and the applied-load file says so in its header, #507)
  and the wing carry-through resolved from `Project.geometry` by
  `derived_geometry.carry_through` (the entered fuselage stations `SurfaceInput`
  `front_spar_x_in`/`rear_spar_x_in`; blank derives from 20 %/60 % of the
  planform root chord and flags the result `assumed`; **M4-1**, note 50
  OR-121/OR-122).
- **Writes:** the body's net shear/bending distribution as **two cantilevers**
  (design note 64 D-64.2, 2026-09-21): the forward body integrated from the
  nose to the front spar and the aft body from the tail to the rear spar, each
  ending in a `source="root"` row at its spar that applies nothing and carries
  the whole of that body; a station at or between the spars is a `region="box"`
  row — an applied load the box reacts, published with **no running shear or
  moment** (`BodyLoadResult`, via `build_body_loads`; the CSV's `Sz`/`Myy` are
  blank there and a `Region` column says which). **Shear and bending are
  positive for an up load in either body** (D-64.4, owner
  `body_loads.cantilever_sign`, `CONVENTIONS.md` §7), so a positive load
  factor bends both bodies down. Per condition it also writes the closure
  fields: the wing reaction `r_wing` and its couple `m_wing` at the wing
  station `x_wing` (D-64.5 — the force and couple the wing post of the LRA
  model transmits; the couple rides on the reaction row as `couple` and reaches
  the applied set as that row's `My`), the p103 pass-1 `m_unbalanced`, and the
  front/rear spar **fitting loads** `r_front`/`r_rear` at `x_front`/`x_rear` —
  the static equivalent of the one reaction at the two spars, reported and
  applied nowhere — with the `spars_assumed` provenance flag.
  **`run()` publishes the p198 critical-fuselage summary** (note 44 §15 OR-108,
  2026-09-05): one `ConditionResult` per block 1/2/3/7 of Appendix A p198
  (`MAX DOWN LOAD ON WING`, `AFT DOWN BENDING`, `AFT UP BENDING`, `GREATEST NZ`),
  each carrying its FAR reference, its `CaseRef` and the V-n point in its title.
  `select_fuselage` had always computed them; until OR-108 `run()` returned
  `ModuleResult(conditions=[])` and discarded every one, so the oracle GUI's
  Fuselage Loads page printed "Body Loads produced no conditions." beside a full
  station table where the manual prints its summary. Two helpers publish what a
  consumer needs without a second call to SELECT:
  `critical_fuselage_conditions(project)` (case identity, including the V-n point
  no result type carries) and `case_list_source(project)` (`"envelope"` or
  `"selection"` — which of the two paths the case list came from, which the
  oracle report's 4.2 states). Blocks 4 and 5 are the pull-up maneuvers and
  belong to SELECT's h-tail conditions; block 6 is the manual's landing advisory.
- **Validation:** **no printed oracle** (a modern addition); closure-checked in
  **both** degrees of freedom (physics-closure, not a manual figure): the
  forward table's terminal shear and moment at the front spar are the forward
  set's resultant and moment, the aft table's at the rear spar likewise, and
  the two terminals, the box's applied rows and the wing reaction sum to zero
  force and zero moment about the wing station (`body_loads.closure_residuals`,
  note 64 gate 4). **The wing reacts the body at one station** (D-64.5): the
  free body is closed by `R = −ΣFz` and the couple that zeroes the moment of
  the whole set about the wing station — the side of body's own fuselage
  station, where the LRA model's wing post stands — which is exact at any mesh,
  so no node-count or `d → 0` gate exists. Ref 1 p103's two-point solve
  survives as the reported fitting pair. **M4-1's linear line load over
  `[x_f, x_r]` retired at note 64 (2026-08-03 → 2026-09-21)**: it smoothed the
  `±M/d` spike of two point reactions across a region that is not a beam and
  is integrated by nothing, so there was nothing left for it to smooth. **A
  project that cannot place the wing post — no wing planform, no
  carry-through, or a wing station outside its spars — is refused by name**
  (`MissingInputError` carrying the joint register's own reason, note 64 §8
  ruling 1); the whole-body `closure_artifact` correction that used to close
  such a beam had no physical source and is gone with its caveat. A planform
  with **no side of body** keeps its beam on a wing station **assumed** at
  the wing LRA's centreline point (`joints.WING_STATION_CENTRELINE`, note 64
  §7b amendment 2), the register's sentence carried on
  `BodyLoadResult.wing_station_note` and printed in 4.1.
  **The body carries its longitudinal inertia** (design note 21 P-16, #218):
  each station weight takes `fx = nx·w` at its own waterline on every case,
  power-off included, `nx` the condition's `aero_curves.inertia_drag_factor`;
  the axial column `sx` runs like `sz`, the couple `dz·fx` about the beam line
  joins `myy`, and the wing reaction closes both (its `fx` and couple).
  With `nx = 0` the beam is note 64's vertical beam row for row. The
  distributed non-wing drag stays off the beam (parked with its number, note
  21 P-16). Gate G10-5, `tests/test_power_on.py`.
  Still open and split out: the pitching load factor (**M4-21**; `θ̈ = 0` on the
  balanced trim cases, so it does not affect this closure) and the distributed
  body aero moment (**M4-19**).
- **Notes:** off the FLTLOADS→SELECT→component-module main span-load pipeline
  in the sense that it distributes a fuselage station-load rather than a wing
  spanwise one; still driven by SELECT's critical selection.

---

### tail_span — Spanwise empennage loads (plan 09 step T2)
- **FAR §:** none of its own — it distributes the tail conditions SELECT has
  already selected: 23.421 (balancing), 23.423 (checked/unchecked maneuver) and
  23.425 (gust) on the horizontal tail, 23.441/23.443 on the fin. The one
  condition with a hand is **23.427(a)**, the unsymmetrical horizontal tail,
  carried as the per-side scales `rh_scale`/`lh_scale`. **Each condition cites
  its own case**, copied from the source `CriticalCondition` through `case_ref`
  — the same rule TAILDIST states, reached here at #177: a hardcoded `23.421` said
  "control-surface load" for a fin distribution derived from the 23.367(a)(2)
  engine-failure case, which is already ULTIMATE. The factor itself is the
  case's load type's (design note 90), carried on the same `case_ref`. The 23.427(a)/23.421 pair
  survives as the fallback for a condition that names no case of its own.
- **Root values (#518):** `root_cut(result)` is the one owner of where a
  result's root shear, bending and torsion are read: the innermost strip station
  of one half, not the centreline. A case that loads the two halves differently
  (23.427(a), the T-tail's induced roll) states the half with the larger root
  shear and names it, in the module view's note and in the report's `Side`
  column; a symmetric case states `both sides`; the vertical tail has one half.
  The centreline bending is `htail_root_bending`. Guard `tests/test_tail_root_side.py`
  scores the table against the two side sums of `htail_applied_loads.csv`.
- **Source:** `sloads/modules/tail_span.py`; planform resolution and the
  half/full bookkeeping in `sloads/tail_geometry.py`. Design note:
  [`../25_notes/09_distributed_empennage_loads_plan.md`](../25_notes/09_distributed_empennage_loads_plan.md)
  (decisions T-2/T-3/T-4/T-6/T-8/T-9/T-10/T-13/T-15/T-16), with plan 13's L-1/L-7
  for the fin. **It computes no total of its own** — `LT25`/`LT50` and the v-tail
  side loads are read from SELECT, never recomputed (T-7), so no Appendix A
  figure moves. Frame and sign conventions:
  [`CONVENTIONS.md`](CONVENTIONS.md).
- **Reads:** SELECT's h-tail/v-tail critical conditions through their owner
  (`select.default_critical`: the `LT25`/`LT50` split, the per-side scales, the
  control-surface load) and the V-n points behind them (`select.vn_points`: the
  case load factor, and the case weight the fin's `n_y` is formed on);
  `Project.geometry.empennage` for the planform (entered polylines, else the
  authoritative area/span as a rectangle); the surface weight from the
  `htail`/`vtail`-tagged rows of `Project.weight.items` via
  `mass_distribution.tail_surface_weight` (an entered
  `TailMassInput.panel_weight_lb` survives as an explicit override — a row whose
  `surface` is not a `TAIL_SURFACES` name is **refused by name** there rather
  than left silently inert, #98); the h-tail's station waterline from its owner
  `tail_geometry.h_tail_waterline` (#236, completed by design note 54 D-54.4 /
  #261: fin tip on a T-tail — where an entered `h_tail_z` contradicts the fin
  tip past `PLANFORM_TOLERANCE` of the fin span, the fin tip wins and the note
  names the entered value **NOT USED**, the two-spellings rule — mid-fin on a
  defaulted cruciform, `root_waterline_z + h_tail_z` where entered, the h-tail
  **mass items' weight-weighted `z`** marked ASSUMED basis `mass-item`, and the
  wing-root plane marked ASSUMED as the last resort — it enters no load, only
  the station points and exported `GRID`s); and
  TAILDIST's aft-of-hinge pressure block in discrete mode.
- **The raked-root ruling (design note 54 D-54.3, #219, 2026-09-09).** Where a
  surface's two edge polylines do not cover the same span — the GA6 fin's
  trailing edge starts 5.5 in below its leading edge — the **chord** keeps the
  closed-polygon clamp (`wing_geometry.planform_boundary`; extrapolating
  over-read the GA6 fin area by 8 %), but a **chord-fraction line** — the LRA,
  the 25/50 % load points, the hinge — is evaluated on the edges' own slopes
  (`TailPlanform.x_at`), continuing straight through the closure region rather
  than being re-evaluated pointwise on the collapsing closure chord, which
  swung the GA6 fin's LRA 33.5 in aft onto the trailing-edge root point at the
  root station. Surfaces whose edges cover the same span are byte-unchanged.
  Gate: `tests/test_tail_geometry.py::test_the_ga6_fin_axis_runs_straight_through_the_raked_root`.
- **Writes:** one `TailSpanResult` per condition per surface — a station table
  of `WingStationLoad` (**LIMIT**) that is **full span, tip to tip** for the
  h-tail and root-supported for the fin, `attachment_y` (the attachment stations
  the beam is reacted at, defined here in the physics) with its provenance pair
  `attachment_assumed`/`attachment_basis` (**T-8a**, below),
  `control_loads` (`ControlPointLoad`: hinge reactions by tributary span plus
  the actuator couple) with `hinge_moment_lbin` — **the suite's first
  hinge-moment output** — in `"discrete"` mode, and `tip_transfer` on a T-tail
  fin. `ConditionResult`s report the air and inertia totals, root
  `Sz`/`Mxx`/`Myy` with its stated torsion axis, and the hinge/transfer values.
  Feeds the empennage decks and, through `balance`, the assembled airplane.
- **The T-tail fin (design note 51 §9, #328; §10, #334).** On a `T_TAIL` the fin is the
  horizontal tail's supporting structure (23.427(c)), and its tip carries three
  horizontal-tail sets:
  - **The balancing pairing (T-5).** The balancing tail load and the h-tail's
    inertia at each fin condition's own V-n point. A one-engine-out condition
    is paired at its deck parent (D-51.1a). `fz`/`myy` are unchanged.
  - **The induced rolling moment.** `induced_roll_moment` gives
    `M_r = 0.3 q S_H b_H β` (AC 23-9 ¶5a p3) at the fin tip, as `TipTransfer.mxx`
    with its `InducedRoll` record, in every fin condition, the one-engine-out
    ones included.
    - β is the fin's own side load as an angle on SELECT's slope; the side
      gust takes the AC's `1.2 U/V` instead.
    - Its sense is the fin's own root rolling moment's (¶5d).
    - `InducedRoll.stations` is where the horizontal tail carries it
      (`induced_roll_stations`, D-51.12): the 23.427(a) case's own
      chord-proportional shape at 25 % chord, antisymmetric, so `Σ fz = 0`,
      `Σ fz·y = M_r` and each root carries `±M_r/2`.
    - Mach is stated, with a warning above `AC23_9_MACH_WARN`. The entered
      stabilizer dihedral is stated and warned. `M_r` is scaled for neither
      (D-51.8).
  - **`HTAIL UNSYM` (VT-20, 23.427(c)).** The 23.427(a) case's own stations,
    summed about the fin tip, with no fin air load of its own. It is in the fin
    view only: the balanced deck's 23.427(a) case already carries that roll at
    the fin root (D-51.2a).

  Each fin result publishes `vtail_root_mxx_with_tip`, the root rolling moment
  including the tip set (D-51.10); the station columns stay the fin's own
  loads.
- **The T-tail horizontal tail carries `M_r` (design note 51 D-51.12, #334).**
  For each fin condition carrying an induced moment, the horizontal tail has
  its own condition `INDUCED ROLL — <fin condition>` (HT-20…HT-49,
  `case_ids.HTAIL_BAND_TTAIL`; 23.427(c)): the fin condition's T-5 trim load,
  read from its `TipTransfer` and split into `LT25`/`LT50` so its centre of
  pressure is the transfer's `x_air` exactly; the tail's inertia at the pair's
  load factor; and `InducedRoll.stations` on top. It takes the fin
  condition's safety factor (a 23.367(a)(2) case stays `ULT SF=1.0`) and
  reaches the h-tail table, the applied CSV, the case index and the report's
  h-tail section like any h-tail condition. It is the mirror of `HTAIL UNSYM`.
  T-5 is the only pairing policy (D-51.13, AC 23-9 ¶5d p5).
- **Validation:** **no printed oracle.** Chordwise placement is TAILDIST's
  unchanged (`LT25` at 25 %, `LT50` at 50 %), which makes every target
  closed-form, and those closed forms **are** the gate (P1 rule 2)
  — `tests/test_tail_span.py`: the strips sum to SELECT's total plus the
  inertia; root bending is the half load × the area centroid; the torsion is the
  area-weighted closed form and vanishes for the `LT25` term at a quarter-chord
  axis; the fin's lateral inertia relieves the surface total by exactly
  `W_vt/W_case`; the two control-load modes apply identical total force; the
  hinge moment is the aft-of-hinge chord's third; and the spanwise and chordwise
  views cover the same conditions.
- **Notes:** the inertia sign is **d'Alembert** (`−n·W_surf`), set by the case's
  load factor alone and never "opposing the air load" — the governing GA6 h-tail
  conditions are down-load cases, which a magnitude-opposing rule would relieve.
  The fin carries **two** inertia terms because its normal axis is lateral
  (`−n_y·W_vt` bending, `−n_z·W_vt` axial); its local→airplane mapping belongs to
  `export/coordinates.py` alone. `control_load_mode` defaults to `"smeared"` and
  is stated on the result and in the deck, because the two modes describe
  different load paths. `n_y` inherits plan 13 decision **L-7**'s fin-only
  over-statement caveat. A planform derived from area/span travels as
  `planform_assumed` into every rendering and deck header. **Entered planforms
  (fixture-data pass, 2026-08-17):** an `htail`/`vtail` entry in
  `geometry.surfaces` is validated against the **entered** scalars on
  three legs — area and span (±1 %, `PLANFORM_TOLERANCE`) **and the polyline's
  own 25 %-MAC station against `xt25`/`xv25`** (±1 % of the MAC), so the deck's
  strips and the balance's tail arm cannot state the load on two lever arms;
  since #25 step 2 (note 54 D-54.1) a **blank** scalar derives from the
  polylines instead (`tail_geometry.boundary_derived_scalars`), and the
  validator's comparison retires field-by-field exactly as the scalars stop
  being typed —
  and the strips are normalised by the quadrature's own area
  (`TailPlanform.strip_area`), not the scalar, so SELECT's total is conserved
  end-to-end on an entered polyline as exactly as on the derived rectangle (the
  scalar-normalised form put the polyline's ±1 % onto the deck total). The four
  type fixtures enter tapered, swept planforms estimated from their three-views;
  `ga6_normal` stays derived (Appendix A prints no tail chords).

---

### gear_loads — the landing gear as a free body (Step 10 piece 3)
- **FAR §:** none of its own — it re-presents 23.473–23.499 (LANDLOAD's own
  conditions). 23.485(d) is what puts the *side* reaction at the contact point;
  the point for every other family is Appendix A's own printed column (design
  note 39 AP-1).
- **Source:** `sloads/gear_loads.py`. Decision **G-12** of
  [`../25_notes/23_step10_ground_cases_plan.md`](../25_notes/23_step10_ground_cases_plan.md).
  **No physics of its own:** every reaction is `modules/landing.py`'s, unchanged
  and oracle-locked. What this module adds is *where* the load acts, *in which
  frame*, and *how it reaches the airframe*.
- **Reads:** `Project.geometry.landing_gear` (axle states, rolling radius, tread,
  and per leg the `carrier`/`attach`/`weight_lb` of G-2 and G-12a),
  `Project.landing` (the strut stroke and tail-down angle) and `build_landing`'s
  reaction table.
- **Writes:** `GearCaseLoads` / `GearLegLoad` — per case and per leg: the contact
  patch **and the point the reaction is applied at** (`point` / `point_name`, the
  two equal on the ground-contact families and a rolling radius apart on the
  rest), the ground-line and airplane-datum component triples, the strut state,
  ground angle and stroke, the reference point, the transfer couple, and the leg's
  own inertia. Plus `AppliedWheel` (`applied_wheels`), the per-wheel form an
  assembled ground case applies. The companion CSV channel
  (`report/tables.gear_report_csv`, the bundle's `gear_report`) meets the
  load-output contract (R6-C2, 2026-08-15): every dimensional column header
  states its unit from the resolved unit set — `-ULT` on load columns, the
  plain force unit on the two weights, which are inputs and never factored —
  `SF` is stated per row as the last column, and a `Wheel` column says which
  wheel the row describes (`starboard`, `port`, `centreline` — R6-C4). The rows
  are one per case per **loaded wheel**, the set `gear_loads.case_wheels` names
  and the applied file and deck apply (`applied_wheels` with the 23.483
  one-wheel rule and the 23.485 partner side load), so the port main wheel has
  its own row: it is not the starboard mirror on the side family (#529 item 13).
  `Applied at` and `Point X/Y/Z` state the point the reaction is applied at
  (CONVENTIONS AP-1); `Transfer M` is `(Point − Ref point) × Datum F` about it. The row dicts keep bare, system-independent keys; only
  the file header carries units. **That header states every limit and caveat the
  inertia column carries** (#273): the unsprung-mass limit unconditionally
  (`gear_loads.UNSPRUNG_NOTE` — the leg's own weight at the airplane factor is
  what closes the free body and is *not* a gear design load, so a real axle sees
  more), and an explanation for each blank inertia cell, of which there are two
  unrelated kinds, never merged — no leg weight stated, typed or by a `gear`-tagged
  row (#384), so the free body is
  shown open (`LEG_WEIGHT_UNSET_NOTE`, G-12a), and the 23.499 family's zero
  airplane load factor, which blanks the cell on a leg that *is* weighed
  (`NO_AIRPLANE_INERTIA_NOTE`). Each conditional note is printed only when the
  file contains the rows it explains.
- **The two frames are each artifact's own and neither is re-derived.** The
  ground-line set is what the manual prints and a gear engineer reads; the
  airplane-datum set (`vm`/`dm`/`vn`/`dn`, LANDLOAD's own `PHIM`/`PHIN`
  resolution) is what a beam model applies. `ground_rotation_deg` measures the
  angle between them **from the case's own two resolutions of one reaction**
  rather than from `GRA`, so it is independent of how `beta` is built. `beta`'s
  sign inconsistency in LANDLOAD.BAS (`gamma − GRA(1)` level but `+GRA(2)` /
  `+GRA(3)` on the other two) was **adjudicated a defect and corrected on
  2026-08-29** — design note 38 GF-1/GF-2′, approved deviation in
  `docs/20_theory/02_approved_corrections.md`, on the evidence of Appendix A's
  own braked-roll construction figure (p235), which prints lever arms the p230
  table contradicts. `ρ` is now `−GRA` in **every** attitude, gated absolutely
  against `ground_angles` (`test_rho_is_minus_the_ground_angle_in_every_attitude`)
  rather than only self-consistently. That rotation appears in the *checks* and
  in G-7a's lift axis; never in the load path. `SMP` passes through unrotated, being normal to the
  pitch rotation — asserted, not assumed.
- **The load is applied where Appendix A applies it** (design note 39 AP-1, #139,
  2026-08-29): the **axle** on cases 1–12 and 25/26, 28/29, 31/32, the **ground
  contact point** on 13–24 and 27, 30, 33 — the manual's own column, and a
  physical split (level-landing drag is a spin-up load reacted through the
  bearing; braking torque is internal to the wheel/leg free body). One owner,
  `application_point`, is read by the transfer, this report and the landing
  module's emitted location, guarded structurally. Applying every case at the
  patch instead invents up to 524,302 lb-in of pitching moment on the landing
  attitudes (measured, #139).
- **The transfer is exact, not approximate.** `transfer_couple` is
  `M = (point − node) × F`, so force-plus-couple at the reference point has the
  identical resultant about **every** reference as the force at the point. Gated
  at `rel_tol 1e-12` about a deliberately arbitrary point (about the CG a dropped
  couple could cancel), with a negative control that drops the couple. Exactness
  is not correctness: a transfer *from the wrong point* satisfies this gate
  exactly, so the point itself is adjudicated by an external witness —
  LANDLOAD's own printed `PITCHP` — and never by this one (#139).
- **Validation:** `tests/test_gear_report.py`. Reproduces the design note's own
  measurements: ga6's contact patches differ by 0.49 in in `x` and 3.71 in in `z`
  between the landing and handling attitudes; the main leg sits at 24 % of its
  7-in stroke in the landing families and 77 % in the handling ones; case 1 drag
  is 1,020 lb ground-line against 795 lb airplane-datum.
- **Notes:** `weight_lb` is **per leg** (consistent with `attach`, likewise one
  leg's node with its twin got by reflection). **Since #384 it is a collapsed
  override** (note 36 OV-1): `0.0` derives the leg's mass from the weight
  data base's rows tagged `gear` — `MAIN` rows are the pair, whether one
  centreline row, a left/right pair or parts, so a main leg is half their
  total; `NOSE` rows are the one leg (`gear_loads.derived_leg_weight`, one
  owner; `gear_loads.leg_weight` applies the typed-overrides rule) — and only
  with no row tagged does `0.0` mean *not stated*, which the report shows as
  an open free body rather than closing against a guess. A typed value that
  disagrees with the rows warns `gear_mass_row_mismatch`; a leg with no tagged
  row beside a row that names the gear warns `gear_mass_row_unlinked`. Every
  bundled fixture derives (the ATR typed 525 lb a leg beside a 1,250 lb row and
  the Baron typed both legs' 150 lb as one until #384). The
  inertia term is the leg at the **airplane** load factor: unsprung-mass
  amplification, which is what actually sizes an axle, is **not modelled** and
  `UNSPRUNG_NOTE` says so on every surface that renders it. **The module states a
  gear *interface* load definition and must not be read as a gear design load
  set** — sloads has no gear kinematic model, so no drag-brace, side-brace,
  trunnion or axle-bending load is claimed.

---

### balance — Balanced free-free airplane cases (plan 11 step B2)
- **FAR §:** none of its own — every case is an assembly of a condition another
  module already selected, and each row cites **that condition's** regulation:
  23.321 (the symmetric balancing conditions), 23.349 (`ACRL`'s unbalanced
  rolling moment), 23.421–23.425 and **23.427(a)** (the horizontal tail), the
  fuselage conditions' own, 23.441–
  23.443 (the four rational v-tail conditions), and 23.479–23.493 for the ground
  families, with 23.471 as the family's general-sentence fallback (R6-C1).
- **Source:** `sloads/modules/balance/` (the package of #191; its `__init__.py`
  carries the subsystem docstring). Theory of record:
  [`../20_theory/ch09_balanced_airplane.md`](../20_theory/ch09_balanced_airplane.md). Design
  notes: plan 11
  ([`../25_notes/11_balanced_airframe_cases_plan.md`](../25_notes/11_balanced_airframe_cases_plan.md),
  decisions B-1…B-8 — the method), plan 13
  ([`../25_notes/18_b8a_lateral_closure_plan.md`](../25_notes/18_b8a_lateral_closure_plan.md),
  L-1…L-8 — the lateral families), decision **D-R8** (23.427(a)), and plan 18
  ([`../25_notes/23_step10_ground_cases_plan.md`](../25_notes/23_step10_ground_cases_plan.md),
  G-1/G-6/G-7/G-7a/G-8 — the ground families). Axes, signs and case identity:
  [`CONVENTIONS.md`](CONVENTIONS.md).
- **Reads:** the whole upstream, recomputing nothing another module owns — the
  critical set and the V-n envelope through their owners
  (`select.default_critical` / `default_envelope`); the wing air distribution
  **recomputed at the V-n point's own** `cl`/`v`/`nz` through AIRLOADS'
  `air_load_distribution`, the same point the wing files are computed at
  (design note 92 D-92.7); WINGINER's spanwise shape for the wing inertia; the per-case
  loadings from the mass SSOT (`mass_distribution.derive_case_loadings`, decision
  B-2) and their CG cases (`cg_cases.flight_cases` / `ground_cases`);
  `tail_span`'s fin and h-tail distributions; and, for the ground families,
  `gear_loads.gear_case_loads` / `applied_wheels`, whose reactions are LANDLOAD's
  own, unchanged. From the hub thrust card (#10) it also reads
  `Project.engines[].thrust_lb` and each engine's hub station (`prop_cg`,
  falling back to `engine_cg`), each hub force carrying its engine as
  `carrier`. A condition that prescribes an engine's thrust itself applies
  that engine's thrust **in place of** the entered one, and says so in band —
  one thrust per hub (#313; `hub_thrust_set`'s `replaced`).
- **Writes:** one `BalancedCaseResult` per assembled condition — **two** where
  the condition has a hand, the port twin got by reflection rather than
  recomputation (B-6/B-7) — carrying the full-span applied set of
  `BalancedLoad` (**LIMIT**; each with its own node, force, **free** moment,
  `source` band and `side`), the six pre-closure residuals, the closure relief
  (`delta_n`/`delta_nx`/`delta_ny`, `p_dot`/`q_dot`/`r_dot` from one coupled 3×3
  solve, and the `closure_inertia` it was solved on), the applied aileron couple
  and the lumped fuselage `Cm`. The **last** `ConditionResult` is always the
  skipped-conditions record (review F-C7): every condition SELECT or LANDLOAD
  named and what became of it, so a consumer can always state what the assembled
  deliverable does *not* cover. This is the mission's primary deliverable — the
  full-span balanced free-free deck (aero + inertia, `CONM2` mass cards, handed
  pairs) that the sbeam bridge exports.
- **Validation:** **no printed oracle** — stated physics-closure gates in CI
  (P1 rule 2), in `tests/test_balance.py` and
  `tests/test_gear_report.py`. `RESIDUAL_GATE` = **1 %** of `n·W` / `n·W·MAC`,
  applied to the residual **before** closure (the physics, not the correction);
  the roll degree of freedom reproduces WINGINER's unit-roll distribution strip
  for strip (ratio 1.000000); the yaw degree of freedom reproduces ONENGOUT;
  23.427(a)'s applied set is SELECT's own `RH`/`LH` with the closed-form
  `(RH − LH)·ȳ` rolling moment; the ground families reproduce LANDLOAD's
  reactions and its unbalanced moments and close in all six DOF; and every
  exported deck balances from its own cards.
- **Where the gate does not apply, and why:** the lateral, h-tail and ground
  families have no residual of the symmetric kind to gate — nothing balances a
  rudder kick or an abrupt elevator input, and the pre-closure `Fy`/`Mz`,
  `Fz`/`My` **are** the applied load, by construction. Each is gated instead on
  the case's symmetric (or trim) half, with the defining set removed, still
  closing inside 1 %. On a T-tail the lateral and one-engine-out cases also
  carry the AC 23-9 induced rolling moment where the horizontal tail carries
  it: `InducedRoll.stations`, the induced strips alone, on the h-tail member
  (`source` `htail-induced-roll`, side R/L, design note 51 D-51.4b; the trim
  tail load is already in the case, lumped). `Σ fz = 0`, `Σ fz·y = M_r`,
  `Σ fz·x = 0`, so `ṗ`, `q̇`, `ṙ` and the fin root `Mx` are what a fin-tip
  couple gave; the port twin reflects them. It is part of the defining set,
  and the closure's `ṗ` reacts it; the case states it in band
  (`INDUCED_ROLL_NOTE`). The deck's 23.427(a) case carries the horizontal
  tail's unsymmetrical roll at the fin root exactly, as strips, and gets no
  lumped set on top (D-51.5a). Stated in full in
  [`../20_theory/ch09_balanced_airplane.md`](../20_theory/ch09_balanced_airplane.md) (§3, and §9
  for the ground families). A **powered** case (one carrying an entered engine
  thrust) joins them for the same reason and with a stronger gate of its own:
  the V-n point it is assembled at is thrust-free, so its pre-closure `Fx` and
  `My` are the applied thrust and its hub arm **exactly**, in closed form, and
  `tests/test_hub_thrust.py` G-3 asserts that identity rather than a bound.
- **Notes:** the **seam rule** (plan 11 §4): a load that a free-body cut
  introduces is never applied in the assembled model — the wing carry-through
  reaction is excluded and `carry_sources_absent` guards it. Only `ACRL` is
  antisymmetric, and that is measured from `UNB`, not assumed. The fuselage's
  Munk moment is applied as a **single labelled free moment** (a sign-changing
  slope term: −6.6 to +4.9 % of `n·W·MAC` on `ga6_normal`, −8.5 to +5.8 % on
  `concept_regional_jet`) until backlog item M4-19 distributes it, and the
  aileron's own spanwise lift increment is likewise lumped as a free couple at
  the wing aerodynamic centre — both stated wherever the case is rendered, since
  omitting them would leave a real aero load disguised as a closure correction.
  The airplane's **non-wing drag** — the airplane-less-tail polar's body-axis `x`
  force less what the wing strips carry — is applied as a `body-axial` load
  (`balance.body_axial_set`), spread over the body outline where there is one.
  Its waterline is the single owner `derived_geometry.body_drag_waterline`, and
  it is the *only* free parameter of that load: its magnitude is fixed by
  definition and its fuselage station contributes no pitching moment. Absent an
  entered `body_drag_waterline_z` it is the wing reference plane, marked
  `assumed`. The `ΔC_D` it represents is reported per case, because carrying the
  load makes the applied axial resultant equal the trim's `dx` by construction.
  **A forward (negative) non-wing force is a defect in one of the two drag
  models, not a load** (note 20 D-4 as revised 2026-08-17): the trim `α` is
  tested against the polar's one-sided trusted window
  `constants.POLAR_TRUSTED_ALPHA_DEG` (`balance.polar_alpha_trusted`, the single
  owner the G10 gate also reads). Outside it the force is **not applied** — no
  `body-axial` card, `body_axial = 0`, `body_axial_clamped` set, the raw value
  and the window in the case note; `ΔC_D` is still reported unclamped, and both
  pre-closure residuals re-open on that case by the un-applied force and its
  couple (stated, reacted by the closure, pinned per case in `test_balance.py`).
  Inside the window a forward value is applied as computed and fails the G10
  gate — the fixture's aero data is inconsistent where both models are trusted.
  **Engine thrust** (#10, carved out of design note 21) is the model's only
  forward force: one user-entered value per engine, applied as an axial `FORCE`
  at that engine's hub — `fx = −T`, at `prop_cg` and falling back to
  `engine_cg`, refusing when neither exists — on **flight cases only**. Nothing
  balances it, by design: `n_x = (D − ΣT)/W` and `q̇` carry it, which is the
  longitudinal carrier the assembled model has always lacked. A ground case
  states the entered value and does not take it (rating thrust per case family
  is note 21's parked power-policy table), and the thrust line is taken axial —
  the incidence/toe angles, the propeller normal force and every slipstream term
  stay parked with that note. Off unless entered, so every pre-#10 case is
  bit-for-bit unchanged. Single owner `balance.hub_thrust_set`;
  `CONVENTIONS.md` §7.
  **The engine-mount family** (design note 66, #286; `balance.engine_cases`)
  is the last one appended: ENGLOADS's 23.361(a)(1)/(a)(2)/(a)(3), 23.371(b)
  and (on a Part 25 project) 25.361(a)(3)(i)/(ii)/25.371 conditions,
  **per engine and never mirrored**, ids the mount module's own `EM-nn`. Each is
  an assembled flight case in SELECT's delivered PHAA block — PHAA's own point
  for condition A, `BAL C` for 1 g, `MAN A` for the gyroscopic cases — scaled by
  one constant to the load factor ENGLOADS states for the engine
  (`vertical ÷ PPWT`: 0.75 n₁, n₁, 1 g, 2.5 g, A2), plus the engine's own loads
  through `coordinates.engine_applied_load`: the torque and gyroscopic couples
  at the mount node, the thrust at the hub, each carrying `carrier="engine-<i>"`
  so the LRA router lands it on that engine's pair. **ENGLOADS's vertical is not
  re-applied** — the engine's mass is already in the parent's inertia at that
  `n`. The propeller torque is trimmed by an equal and opposite `aileron-trim`
  couple at the wing a.c. (note 21 P-9); the gyro couples and thrust are closed
  by the rigid-body relief. **A gyroscopic case applies every engine at one
  airplane state** (D-66.4a, #319): each engine's ENGLOADS thrust at its hub
  and couples at its mount, from that engine's condition of the same FAR
  reference and sub-case — a sub-case's signs are the airplane's rates on every
  engine, since ENGLOADS signs each engine's spin (`engine.angular_momentum`) —
  so a symmetric installation's thrusts yaw nothing, co-rotating couples add
  and counter-rotating ones cancel. Its parent is assembled without every
  engine's entered thrust, which the ENGLOADS thrusts replace; a torque case
  keeps all (#313). The case keeps its own engine's `EM` id and states the net
  axial force the `n_x` relief reacts and, on a co-rotating installation, that
  the other engine's case of the same rates (named by id) is the same airplane
  state and load set; that note (`SAME_STATE_PREFIX`) reaches the deck's case
  header beside the feasibility flags. Its `CaseRef` states the V-n point it is
  assembled at (CG, speed, altitude), which the case index prints. A case
  scaled by zero (no engine weight, or a zero-`n` parent) is recorded
  (`unscalable`), never shipped empty. 23.363 and 23.361(b)(1) are mount-local and
  recorded as not assembled. EM cases are exempt from the trim residual gate
  (the flight case they scale is gated as itself) and carry their own gates,
  `tests/test_engine_mount_cases.py` (G-66.1…G-66.7, G-66.12).
  **The one-engine-out family** (design note 66, #285;
  `balance.engine_out_cases`) follows it: each recovered ONENGOUT condition at
  its instant of peak total fin load (OR-175), assembled on a 1 g parent —
  `BAL C` / `BAL D` / `STALL 1G` for VC / VD / VMC or VS at the FLIGHT
  loading whose march governs (`CaseRef.cg`) and the V-n altitude nearest the case's
  own march altitude — with the fin
  distribution `tail_span` builds and the engine pair at that instant from
  `one_engine_out.engine_forces_at` (live thrust at the mirror of the failed
  hub; the failed engine's remaining thrust and windmill drag at its hub) —
  the case's whole thrust state, so no entered thrust is applied beside it
  (#313). **The windmill drag at the failed hub** (D-66.12a, #319) is the
  engine's own when `EngineInput.windmill_drag_cd` is entered —
  `C_D · q · πD²/4` on the march's ramp — and otherwise ONENGOUT's Glauert term,
  the method's upper bound (C_D,disc 0.50, manual Ch 11 p88), delivered as that
  bound and stated so per case. The march is forced by the same drag
  (`CaseInputs.windmill_cd`, `one_engine_out.windmill_drag`, design note 66
  D-66.12b, #334), so the hub drag, the fin load and the closure's yaw are one
  airplane state either way.
  The coefficient is read through `one_engine_out.entered_windmill_cd` alone
  (#343): one that is not positive is refused by name before any case is
  assembled (a negative one was a forward thrust at the failed hub), one above
  the bound (`GLAUERT_DISC_CD_BOUND`) is delivered as entered and warned
  `windmill_drag_cd_range` with both numbers.
  A hub off the engine's butt line (the march's arm) is recorded
  (`hub-off-arm`). One
  engine's failure is computed per speed and the mirrored engine's is its
  reflected twin under its own VT id when both engines enter the same windmill
  coefficient; no L-7 term, stated in band; unrecovered
  marches recorded (`not-recovered`). Exempt from the trim gate for the pair's
  couple, with the 1 g half gated inside 1 % and the closure yaw held to
  ONENGOUT's (`tests/test_engine_out_cases.py`).
  **Every balanced case states its own safety factor** (D-66.1): the governing
  table's answer for its `CaseRef`'s FAR reference, stamped in
  `build_balanced_cases` through `safety_factors.stamp`, and printed by the deck
  header's basis sentence; the factor itself is `sloads/safety_factors.py`'s
  row for the family, never a value stated here.
  A condition whose CG the weight database cannot produce is **recorded, not
  invented**. The ground families' own method — the `n_z = 0` solve, the applied
  gear/lift set and the LANDLOAD identity — is
  [`ch09_balanced_airplane.md`](../20_theory/ch09_balanced_airplane.md) §9; the gear free body
  itself is `gear_loads` above.

---

## Export bridges

These are **output renderers**, not registered calc modules: they read a results
slice and emit a file for an external tool. They live in `sloads/export/`,
return strings (with thin `write_*` file wrappers), and do no physics. They read
result fields as the typed attributes they are — no `getattr(..., default)`
anywhere in the package (CH-2; guard in `tests/test_applied.py`), so a
result that lacks what a deck needs is a stated error, never an empty column.
- **Feasibility flags (design note 73 D-73.9/D-73.10).** A case assembled from
  a SELECT or ONENGOUT condition appends that condition's `feasibility` flags
  to its `notes`. `deck_format.feasibility_notes` writes them under the case's
  header as `$ NOTE:` lines in the LRA deck and the import deck, twins included,
  and the report states them in the note of the wing selection table, each tail's
  state table and the critical fuselage table (`_feasibility_note`, #521; guard
  `tests/test_feasibility_delivered.py`, which reads the delivered files).
  `queries.FEASIBILITY_FAMILIES` classifies every family as checked (wing,
  lateral fin, unsymmetrical h-tail, engine out) or exempt with its reason:
  ground has no aero; an engine-mount case is a scaled V-n point, not a
  delivered tail state. `tests/test_feasibility.py` fails on a case no row claims.
  The validation warning `balance_infeasible` names each flagged condition,
  except one whose only flags are on a prescribed state.

### sbeam export bridge — net wing load → sbeam (Step C4)
- **Source:** `sloads/report/applied.py`; card style mirrors
  `sbeam/results/load_export.py`.
- **Reads:** `Project.loads.wing_net` (NETLOADS) — accepts a `Project`, a list of
  `WingLoadResult`, or one result. The `Project` path first transfers the wing
  results to the surface's **loads reference axis** (LRA,
  `net_loads.loads_ref_axis_results`, Step M4-18) so the exported torsion is
  about the beam-model axis; bare-result callers transfer beforehand.
- **Writes:** (1) a **span-load CSV** (one row per wing station per case: applied
  nodal `Fx/Fz/My` + the `Mx/Mz` offset couples + cumulative `Sx/Sz/Mxx/Myy/Mzz`
  + the in-band `MyyAxis`
  torsion-axis column + `SF`); (1b) an **applied-load CSV** (see below);
  (2) **FORCE/MOMENT**
  bulk-data cards, comma free-field unit-scale form (`FORCE, SID, GID, 0, 1.0,
  Fx, Fy, Fz`, components `%.6E`), one load set (SID) per case; (3) an optional
  minimal **CBAR stick-model BDF** (GRID + CBAR chain + PBAR/MAT1 placeholder +
  root SPC1 + the load cards + a SOL 101 subcase per case). The stick deck states
  its **centerline clamp** in-band beside the `SPC1` (plan 10 §1.1, shipped
  2026-08-10): the clamped node is BL 0, not the side of body, so its reaction is
  the **half-span total applied load**, not a wing root design load — the
  side-of-body quantity is an internal CBAR load.
- **Side-of-body reporting node (step 13, 2026-08-16).** Where the project
  states or implies a side of body (`derived_geometry.sob_station`, decision
  BM-1: entered `SurfaceInput.sob_y_in`, else half the fuselage width **marked
  assumed**, never `wing_mass.inboard_rib_y`), the stick deck **adds** a GRID at
  that butt line, interpolated onto the beam line and splitting one CBAR — no
  station is dropped and no card moves (plan 10 §1.1 constraint 1, so the
  Appendix A station-0 closure is untouched). The node carries the first
  `$ SLOADS-NODE lra-sob <side>` identity tag (decision BM-5; GID band
  `lra-sob`, 25001+ — the LRA's own run since note 56 D-56.3), and the wing
  root design load is stated **two ways and
  gated**: `report/applied.py::sob_internal_loads` (the closed-form sum of applied
  nodal loads outboard of the cut, stated as the report's "Wing side-of-body
  internal loads" table) against the solver's CBAR end force in the first
  element outboard (round-trip CI,
  `test_the_sob_internal_load_is_the_first_outboard_elements_end_force`).
  `sob_collapsed_load` was the other half — the inboard strip loads as one
  resultant-preserving equivalent at the SOB — and went with the wing stick
  deck at note 56 D-56.2; the LRA beam model does its own routing through the
  one transfer owner. The h-tail attachment reads the same
  `sob_y_in` quantity (`tail_span.htail_attachment`, basis `ATTACH_ENTERED`,
  the only non-T-tail branch not marked assumed).
- **The applied load set (2026-09-03, six components 2026-09-03).**
  `applied_load_rows` / `applied_load_csv` publish the **applied** wing loads —
  all six body-axis components `Fx`, `Fy`, `Fz`, `Mx`, `My`, `Mz` at each
  strip's own point, plus one row per concentrated wing mass at *its* own
  coordinates (`gid` blank: the deck has no grid there) — as the file a
  structures model is built from. It is the single owner of that row shape: the
  oracle report's Appendix B.1 table is a view of the same list
  (`report/oracle_sections._applied_table`), given the FAR 23
  reduction where the CSV is given the project as entered (design note 87).
  **Three components are structurally zero and are printed anyway** (note 46
  OR-65): `Fy` because the wing chain has no spanwise strip-load producer and no
  delivered wing condition is lateral, `Mx`/`Mz` because a strip applies forces
  and a section moment and nothing else — the whole of the cumulative
  `Mxx`/`Mzz` is those forces through spanwise arms. A consumer writing cards
  cannot otherwise tell a zero from an omission.
  **The map from the calc's moment convention to body axes has one owner,
  `applied_body_moments`** (OR-66), which routes through
  `coordinates.bending_moment_vector`; neither view carries sign logic.
  Read from the published `WingStationLoad.myy_free` /
  `WingLoadResult.point_loads` (#166), **never** by differencing a cumulative
  column: `Myy free` and ΔMyy are different quantities and differ in sign on the
  inboard `ga6_normal` PHAA strips, because ΔMyy carries the sweep/dihedral
  transfer of outboard shear that a model applying these forces at these
  coordinates regenerates for itself. The closure gate is that the applied set's
  six-component resultant reproduces `Sx`/`Sz`/`Mxx`/`Myy`/`−Mzz` at **every**
  station of every case of `ga6_normal` and of `baron_58` with its four
  concentrated masses
  (`test_the_applied_set_reproduces_the_whole_vmt_at_every_station`, G-OR-35).
  LIMIT with the factor stated per case, solver unit channel, offered on the
  Wing Loads page and in the Export bundle. The exported deck is built from this same set (see nodal loads
  below).
- **Every delivered row states which case it is (#241, 2026-09-13).** The file
  leads with `Case ID`, `Case` and `Loading`, in that order, on all six
  components. `Case ID` is the minted `CaseRef.case_id` and is the key into
  the package's `data/case_index.csv`, which states that case's condition, CG, speed,
  altitude and FAR paragraph; `Case` is the description and is **not** unique —
  LANDLOAD's 33 ground conditions share eight of them — and `Loading` is the
  named CG the case was computed at, blank where the case names none; a ground
  case run at another design weight than its loading's (23.473(a): cases 13-22
  at MTOW) names it, `aft max landing at 36,817 lb` (`cg_cases.design_weight_name`,
  the one spelling the deck, the case index and `gear_loads.csv` share, #529). Both are
  copied off the case's own `CaseRef` by the one owner,
  `applied.case_identity`, so no producer decides for itself what its rows say
  about their case. A delivered id that the index lists under a shorter name —
  a handed twin `W-05R`, or the 23.371(b) gyro condition's four sign
  combinations `EM-06a…d`, which one `ConditionResult` cannot carry four
  `CaseRef`s for — joins through `case_ids.index_case_id`, the one place that
  knows which suffixes are strippable. Guards:
  `tests/test_applied_case_identity.py` (round trip into the index on every
  bundled example, all six components).
- **Every delivered file states the frame its numbers are in (#242, 2026-09-13).**
  The methods stamp carries an **AXES** stanza beside its UNITS one, so it lands
  in band on every channel at once — the six applied CSVs, the case index, the
  gear report, the safety-factor table, the per-module CSVs, the V-n conditions
  file, `METHODS.txt` and the decks: `x` = fuselage station positive aft, `y` =
  butt line positive right, `z` = waterline positive up, the origin the
  project's own datum, moments right-handed about those axes, and the solver
  deck the same frame (basic `CID 0`) rather than a transformed one. The words
  are owned by `export/coordinates.AIRPLANE_AXES`/`AXES_NOTES` — beside the map
  they describe, which `CONVENTIONS.md` §1 already names the single edit-point
  for an axis flip — and rendered by `report/methods._axes_block` and by nothing
  else. Two files state an exception to it: the **gear report**, whose
  `Ground-line V/D/S` columns are the manual's ground-line frame at the contact
  patch and whose every other coordinate and load column is airplane axes, says
  so in its own header block; and the applied files' torsion-axis column, which
  is named **`TorsionAxis`** and no longer `MyyAxis`, because the fin's torsion
  is `Mz` and a column asserting `Myy` was, on one of the six files, an axis
  claim the data beside it did not honour. A control-surface row's force is the
  surface **normal** load resolved onto the airplane axis its own file names —
  `Fz` on the h-tail, `Fy` on the fin — and both tail files say so.
- **A file's structural zeros are measured, not asserted (#242, 2026-09-13).**
  OR-140's rule — a zero column is published, never dropped, and the reason it
  is zero is published beside it — was per-component prose, and note 56 D-56.9
  then re-aggregated the delivered set onto the LRA grids, where each load
  carries the lever-arm couple of its own offset. Moments appeared on three axes
  four of the six files declared zero "throughout", and the prose did not move
  with the numbers. The *claim* is now read off the rows being written
  (`applied.zero_columns`) and the prose supplies only the *reason*
  (`applied._APPLIED_ZERO_REASONS`); a column that is zero for this
  configuration rather than by the model is stated as such and not as a
  structural zero. A re-aggregated file also states that its rows are at grids
  and that its moment columns therefore carry arms as well as free moments —
  the sentence whose absence let the zeros go stale. Guards:
  `tests/test_delivered_frame_statement.py` (no file claims a zero its own rows
  fill; no reason outlives its column; every zero is accounted for; a file at
  grids says so and one that is not does not).
- **A delivered CSV has one line ending (#242, 2026-09-13).** Every stamped file
  was LF in its comment block and CRLF in its rows, because the prose was joined
  by hand and the data came from `csv`'s default. `sloads/csv_text.py` owns the
  terminator and the two writer constructions the package makes; no call site
  passes `lineterminator=`, because a writer added without it produces a file
  that looks right in every viewer and is mixed on disk.
- **The issue package's `data/` is the oracle GUI's only tabular channel (#245,
  2026-09-13).** Three channels carried the same numbers: a CSV and a McMaster
  print-format text twin on every results block (~20 blocks x 2), the sidebar's
  whole-project results zip, and the applied sets — which shipped from `app/`'s
  export page alone, so the surviving front end could not produce them at all
  and Appendix F named `landing_gear_applied_loads.csv` while no production path
  wrote it. They are consolidated into one: the per-module buttons and the zip
  retired with no replacement download built, and every package build now ships
  `data/` with the six applied sets, the V-n conditions, the case index, the
  governing safety-factor table, the gear report, one load-case file per module
  that produced a result, one file per appendix table no named file carries and
  one file per figure the document draws. All of it is built from the owners the
  document renders from. `OracleDocument` carries two projects: the load files are
  built on the project as entered, like the exported deck, and the figure and
  appendix files on the FAR 23 reduction, like the page (design note 87; gate
  `tests/test_package_matches_deck.py`). Every file states which, and its
  own units, basis, axes, producing step and build fingerprint, and the document
  lists them all in its front-matter **Files in this issue package** section (the
  bundle manifest, widened at #278 to the control files as well). Owner:
  `sloads/report/package_data.py`; rules `ORACLE_REPORT.md` §1a; gates G-OR-15,
  G-OR-17, G-OR-73 (widened from four hand-rebuilt CSVs to the shipped set) and
  `tests/test_package_data.py`, whose byte-for-byte comparison against
  `io.load_cases_csv` is the column inventory the retirement was conditioned on,
  made structural rather than done once.
- **The delivered set is stated at the beam's grids, and what that costs is
  published (note 56 D-56.9/D-56.10, 2026-09-12).** `applied_loads` returns one
  row per (case, LRA grid): every load station and every concentrated mass is
  summed onto the nearest node of its member with the exact lever-arm couple, so
  the appendix row and the `FORCE`/`MOMENT` card are one object at one point.
  The station-level set stays published as `station_applied_loads`. The
  transfer preserves the set's **resultant** exactly, per case and per
  component; what it moves is the **distribution**, and the oracle report's
  **Appendix G** states how much. Its owner is `sloads/report/lumping.py`: the
  internal load at a cut is the static resultant of everything outboard of it
  transferred to the cut — one rule for shear, bending and torsion on all four
  members — evaluated twice about the same cuts, once from each set. Both sides
  are computed and no solver is involved, so the figure is a discretization
  comparison and not an idealisation one. There is **no acceptance tolerance**
  and the appendix says so: the size of the difference is a function of the grid
  counts the project sets (`Project.lra_mesh`), so a fixed limit would fail a
  coarse mesh behaving exactly as specified. Each figure names its own case —
  the four components' condition registers are disjoint by construction, so
  there is no shared one — and the table beside them gives the widest gap per
  channel over **every** case. Cross-checked against `sob_internal_loads`, the
  single-cut owner it generalises, on four fixtures.
- **Deck `$` comment width.** Every generated `$` sentence in the wing, body,
  tail and control decks is emitted through `deck_format.comment`, which wraps
  at the **72-column free-field card width** (`$ ` + 70) — a property of the
  emitter, not of each hand-fitted sentence, because the same sentence is wider
  in SI. Swept in both unit systems by
  `test_deck_comments_fit_the_free_field_card_width`. A consumer parsing the
  header should read comment *runs*, not single lines; the unit statement
  (`$ Lengths in <unit>.`) is kept short enough to stand on its own line.
- **Nodal loads (rebuilt from the applied set, 2026-09-03, note 46 OR-67).**
  The applied nodal load at each station is that **strip's own** `fx`, `fz` and
  free torsion `myy_free`, at its own point — never a difference of a cumulative
  column. The cumulative `Myy` already contains the sweep and dihedral transfer
  of the shear carried outboard, so a `MOMENT` card cut from its increment and
  applied at a point by a solver, which generates the transfer itself, counted
  the transfer twice: the exported torsion was wrong by 151/190/120 % on
  `ga6_normal` (PHAA/TORS/ACRL) and 34/21 % on `baron_58` under the rigid-body
  accumulation a solver performs, while shear and both bending columns closed
  exactly. The rebuilt set reproduces all five published columns at **every**
  station to ~1e-15 relative. `FORCE` cards are unchanged by the rebuild —
  a strip's own `fx`/`fz` and the difference of the cumulative shear are the
  same number.
  **The deck's equilibrium claim strengthens accordingly** (OR-68): the wing
  asserts the full rigid-body `m.y`, not the bare card sum `m0.y`, in
  `test_wing_deck_resultants` and at every node in
  `test_wing_deck_reproduces_the_station_table_at_every_node` (G-OR-37).
- **Concentrated-mass offset couples (plan 14, 2026-08-09).** A concentrated wing
  mass does not sit on a station, so differencing alone picks it up whole at the
  node inboard of it and loses its lever arm (bending ran 0.4–1.9 % high;
  in-plane `Mzz` 0.3–1.1 % high; shear was never affected). The lost first moment
  is restored as an applied **couple on that node's MOMENT card**, the
  rigid-offset static equivalent `r × F` about the node. Since 2026-09-03
  (note 46 OR-67) the couple is taken from the mass's own coordinates rather
  than recovered as a defect of the cumulative column, and it carries **all
  three** members: `Mx` and `Mz` for the bending channels, in the calc's
  positive-magnitude convention, and a torsion member folded into the node's
  `My`, which was the one the differencing had been supplying wrong. The
  exported set therefore reproduces the cumulative shear, bending **and**
  torsion at **every** node, not just the root, and the `FORCE` cards are
  unchanged. The couples are exactly zero on a wing with no concentrated mass.
  **Consumers must apply the `MOMENT` set**: taking the `FORCE` cards alone
  restores the smeared (high) bending — stated in the deck `$` header. Sign map
  (`Mxx → +x`, `Mzz → −z`) is owned by `coordinates.bending_moment_vector`.
- **Balanced cases and the assembled deck (step B2–B7, 2026-08-08).**
  `modules/balance/` assembles one full-span free-free case per wing condition
  (`PHAA`/`PLAA`/`PMAA`/`NMAA`/`TORS`, plus `ACRL`) that has both a V-n point and
  a derivable payload loading: wing air + inertia **both sides** (recomputed at the
  V-n point's own condition), the balancing tail load, the fuselage/empennage
  inertia from the mass SSOT, and the fuselage's lumped share of the trim
  pitching moment. `export/balanced_deck.py` writes it — GID bands: right wing
  `6001+`, left wing `6201+`, centreline `6401+`; one determinate six-DOF
  support whose reaction *is* the residual; SUBCASE/SID minted per hand (`5101+`
  symmetric, `7101+` starboard, `8101+` port — see "Deck case identity" below).
  **No free-body cut reaction appears** (the seam rule). The residual before closure and the
  relief applied are stated on the result, in the UI and in the deck header.
  **Surfaces (note 56 D-56.8): none — the deck is an internal producer.** It
  had four (the Balanced Cases page's stamped download, `cli.py --export-target
  balanced`, the Export page's download row and its bundle `.zip`), all added
  by 0.5.0 row 1 / D-R2 against a review finding that the primary deliverable
  was page-only. What ships now is the **LRA beam model**, which carries the
  same assembled cases transferred onto the beam's own grids, so the assembled
  deck stopped being a file anyone is handed. It is still built, and still
  load-bearing: it is the un-aggregated load set at each load's true position,
  and its resultant is what the transfer is gated against
  (`test_lra_model::test_the_transferred_set_has_the_balanced_decks_resultant`).
  Report §6 and `balanced_case_rows` are unchanged — the *cases* are the
  deliverable's content and the report states them; only the file went.
  **The B-2 partition has an edge-case gate** (review F-C5, 2026-08-10): WING-tagged
  items are kept out of the fuselage inertia set precisely because the wing set
  spreads them, so a loading carrying WING item mass against a wing that
  integrates **no** panel raises rather than scaling the wing inertia to zero and
  letting the closure absorb the missing weight in silence. A loading with no WING
  item mass scales legitimately to zero and says so in its case notes.
  **Every condition that does not assemble is recorded** (review F-C7,
  2026-08-10). `build_balanced_cases(project, skipped)` extends the caller's list
  with one `SkippedCondition` (component, condition, V-n point, reason code and
  reader-facing reason) per dropped condition, and the record is stated on three
  surfaces: the `ModuleResult` (a final "Assembly record — conditions not
  assembled" condition carrying the count and the grouped reasons), the
  `$ CONDITIONS NOT ASSEMBLED` block in the header of **the LRA deck** — the
  one solver deck that ships (note 56 D-56.8; the internal assembled producer
  renders the same block from the same owner, `balance.skipped_block`, #284) —
  and report §4 (beside the assembled half of the same statement, report §6).
  Reason codes: `out-of-family` (a condition of no assembled family; none on a
  shipped example), `same-condition` (a fuselage condition at the V-n point of
  a case already in the deck, which is named with the tail load both carry),
  `substituted` (its loading does not derive; its substitute is named, with both
  loads, both loadings and the difference), `substitute-band-full` (its
  substitute would need an id past the band; no case covers it),
  `same-point` (a flaps-down wing slot whose point is another slot's too, named with
  that case),
  `flaps-extended` (an h-tail or fuselage condition at a flaps-down point, on a
  project with no landing section data to build its wing load from; its tail load is
  stated and no case covers it),
  `no-htail-loads`, `no-fin-loads`, `no-vn-point`, `no-cg-case`,
  `loading-not-derivable`. Each entry names the condition's release id where it
  has one. The delivered conditions that are not SELECT's and have no subcase
  join the deck's block from one owner, `skipped.not_balanced_conditions`
  (#529): `surface-only` (aileron, flap and tab loads, which size the surface)
  and `carried-inside` (a T-tail's `INDUCED ROLL — <fin condition>` h-tail load,
  carried in that fin condition's cases, and `HTAIL UNSYM`, carried in the
  23.427(a) h-tail case; each names its carriers). The case index header states
  the same record, less the substitutes it states above it, with the wing ids
  SELECT named that the project's wing case list does not distribute, and an
  accelerated-roll case's two speeds (`wing_inertia.rolling_speed_statements`:
  the wing rows' condition-A air point beside the V-n point's; also in the wing
  files' headers). The record is emitted whether or not anything was
  skipped: "every condition assembled" is the completeness statement, and a
  record that appears only on a lossy run cannot be told from one that was never
  produced. Gate: assembled ∪ recorded is exactly SELECT's condition set (a
  flaps-down slot that shares its point counted by its own name), and the two are
  disjoint, on every fixture
  (`test_every_condition_is_either_assembled_or_recorded`) — the property, in
  place of the shipped fixtures' pinned drop set that was the only guard before.
- **Antisymmetric (rolling) cases and handedness (step B7, 2026-08-08).** A wing
  condition carrying an unbalanced rolling moment (FAR 23.349 — `ACRL` only,
  derived from condition A unless entered, design note 52 D-52.2/D-52.3, and
  read from the same owner as WINGINER's, `balance.air.unbalanced_rolling_moment`;
  `TORS` has none because a steady roll has none) is assembled with that couple applied as a **lumped free moment**
  at the wing aerodynamic centre and reacted by a **fourth closure degree of
  freedom**, roll acceleration, distributed over every mass. That relief
  reproduces WINGINER's own unit-roll inertia distribution strip for strip, which
  is the step's closure gate. `residual_mx` on such a case is the *applied*
  couple, not an out-of-balance, and is reported rather than gated. Each rolling
  condition is emitted as a **handed pair** — the computed starboard case and its
  reflection — with `L`/`R` suffixed case ids; see `CONVENTIONS.md` §7.1 for the
  reflection convention and its owner. **Limitation:** the aileron's own spanwise
  lift increment is not distributed (no aileron butt lines in the schema), stated
  in the deck header, the case notes and the UI, and filed on the backlog.
- **Lateral (±β) balanced cases (step B8a-3/B8a-4, 2026-08-09).** The four
  vertical-tail conditions SELECT names — `SUDDEN RUDDER` (FAR 23.441(a)(1)),
  `YAW TO SIDESLIP` ((a)(2)), `YAW 15 NEUTRAL` ((a)(3)) and `SIDE GUST`
  (23.443(c)) — assemble as full-span free-free cases, each as a **handed pair**
  (`VT-01R`/`VT-01L` … `VT-04R`/`VT-04L`). The fin's load set is SELECT's,
  strip for strip, read through `tail_span` and mapped to airplane axes by
  `export/coordinates.py` alone: span → `z` from the fin root waterline, normal
  force → `fy`, torsion → `mz` **negated**. Fin **inertia** is not in this set —
  it rides in the closure field at the case's own `n_y`/`ω̇` through the
  `VTAIL`-tagged mass items (`CONVENTIONS.md` §1, decision L-8). Since 2026-08-10
  the per-condition fin deck carries inertia of its own, so the applied set is
  taken as `fz - f_inertia`: each mass enters exactly one field, and reading the
  net here would relieve the applied side load with a mass the closure field is
  also carrying. Reported per
  case in the result, the UI and the deck header: the applied fin side load, the
  lateral load factor `n_y = L_v/W`, and the yaw and roll accelerations it
  drives. `residual_fy`/`residual_mz` before closure **are** that load and are
  reported, never gated — the gated statement is that the case's symmetric half
  is unchanged (`CONVENTIONS.md` §1). Whether a case is handed is decided by
  `balance.is_handed` on the applied distribution, and whether it is lateral by
  `balance.is_lateral` (§7 owners). **The wing-body sideslip term (L-7, design
  note 19 rev. 3, 2026-08-17):** the wing-body side force and yawing moment in
  sideslip — `Cy_β`/`Cn_β` per degree from DATCOM 5.2.1.1 / 5.2.3.1 on the
  fuselage outline (`sloads.lateral_body_aero`, oracle-locked to Digital
  DATCOM's printed sample output) — are applied beside the fin's load as **one**
  `source="body-aero"` load (the side force at the body side-area centroid on
  the centreline plus the free couple that closes `Cn_β` about `xw`) when
  `aero_coeffs.lateral_body_aero.enabled`; **off by default** (L-7.3), because
  the term raises `|n_y|` (the side force adds to the fin's at `+β`) and lowers
  the yaw acceleration (the couple is destabilizing and opposes the fin's).
  `β`, `Cy_β,fin` and `Cn_β,fin` are read from SELECT's condition, never
  re-derived (L-7.6/L-7.11); the derivatives are computed **per case** (`K_Rl` is
  a Reynolds-number function, TAS + local viscosity, `sloads.atmosphere`) unless
  entered. Every lateral case states one of two sentences (L-7.16): the
  *estimated* side force / yawing moment it does not carry when the term is off,
  or the applied numbers when on — and, either way, the fin + body `Cn_β` about
  `xw` with its static-directional-stability verdict (`cn_beta_net`; flagged
  `NOT RESTORING`, never silently emitted). `SUDDEN RUDDER` (`β = 0`) takes
  exactly no body load. The distributed per-station body load stays with M4-19.
- **Unsymmetrical horizontal-tail balanced case (FAR 23.427(a), D-R8,
  2026-08-10).** The one h-tail condition with a hand assembles as a **handed
  pair** (`HT-09R`/`HT-09L`, SUBCASE `7209`/`8209`). SELECT's own RH/LH split is
  **distributed** over the full-span `tail_span` table (`balance.htail_sets`,
  `source="htail-air"`, air only — the surface mass rides the closure field with
  the rest) and **replaces** the trim tail load `vn.lt`, which would
  otherwise carry the balancing part twice. Because 23.427(a)'s load is a
  *maneuver* load on a V-n point at `n_z ≈ 1`, the airplane is genuinely out of
  trim: the pre-closure `Fz`/`My` are that mismatch in full (−49.8 % of `n·W`,
  144 % of `n·W·MAC` on `ga6_normal`) and the vertical and pitch closure is the
  motion it causes (Δn −0.496 g, q̇ +643 deg/s²). Reported, never gated — the
  gated statement is that the case's **trim half**, with the trim load
  restored, still closes inside 1 % (−0.015 % on the ga6). Two closed forms check
  the applied set: each half sums to SELECT's own RH/LH exactly, and the applied
  rolling moment is `(RH − LH)·ȳ` with `ȳ` the chord-weighted half-planform
  centroid. Handedness is decided by the **net applied rolling moment** in
  `balance.is_handed` (this case carries no side force and no free `mx`); the
  family is read off the `htail-air` tag by `balance.is_unsymmetrical_htail`.
  **Closure reference:** the relief field is solved about the
  mass set's own centroid rather than the entered CG — they differ by
  0.002–0.005 in on `ga6_normal`'s `CG4`, which at this case's ω̇ is 0.31 lb of
  unclosed `Fx`.
- **Symmetric tail and fuselage balanced cases (design note 88, #490).** Every
  h-tail condition of SELECT (balancing, unchecked, checked,
  gust; up and down; each power state) is a balanced case with no hand, emitted
  once: SELECT's total, spread by `tail_span`, **replaces** the trim load, and
  the closure is the motion the difference causes. A fuselage condition is the
  plain symmetric case at its V-n point, or is mapped to the symmetric wing case
  already there. A wing, h-tail or fuselage condition on a loading the weight
  items cannot produce gets a **substitute** in the critical set
  (`select.substitute_conditions`): the same search over derivable loadings,
  labelled `<condition> SUBSTITUTE`, with its own id band (a fixed id per tail
  and fuselage condition; the wing's five per power state in order for its flaps-up
  slots, and `W-76` to `W-79` fixed by slot for its flaps-down ones). A flaps-down
  point that holds two slots is looked up slot by slot (`select.slots_of`), so each
  slot has its own stand-in where the two differ; `select.substitute_of` is the one
  lookup of a condition's substitute. A family that search
  does not name has none and is recorded `loading-not-derivable`. The report's
  *Substitute conditions* tables and the case index's header state them too. A
  fin condition has no substitute, the one-engine-out cases excepted. All of these
  follow the other flight cases, so no earlier case moves. **Limit, stated in
  the deck of a project on the rod inertia basis:** a checked maneuver's load comes
  from SELECT's rod inertia and its closure from the case's own masses, so its pitch
  acceleration is the rule's times the ratio of the two. On the distributed basis they
  are one inertia (#487). Gates: `tests/test_tail_fuselage_cases.py`.
- **Flaps-down balanced cases (design note 89, #491).** With landing section data
  entered, the four flaps-down wing slots and SELECT's four flaps-extended tail
  conditions (`HT-10` to `HT-13` where the retracted set is whole: they are minted
  after the others, so entering the data moves no id) are balanced cases on the landing
  wing, after every other flight case. The rules are note 88's: the tail load replaces
  the trim load, a fuselage condition maps to the wing case at its point, and a
  condition on a loading the items cannot produce gets a substitute, `HT-16` to `HT-19`.
  `wing_variants.carries_landing_wing` is the one test of whether such a case can be
  flown. What the cases leave out is one sentence,
  `wing_variants.flaps_down_statement`, printed in the deck header and in the methods
  statement. Gates: `tests/test_flaps_down_cases.py`.
- **Spanwise empennage loads and decks (step T1–T5, 2026-08-08).**
  `sloads/modules/tail_span.py` distributes each critical h-tail/v-tail condition
  **along the span** in proportion to local chord (SELECT's `LT25`/`LT50` read,
  never recomputed), on the surface's load reference axis, with uniform-area-
  density surface inertia at `−n·W` (d'Alembert — the sign follows the load
  factor alone, so a down-load case is *increased*). The h-tail table is **full
  span**, tip to tip through the centreline, reacted at fuselage attachment
  stations; the v-tail is single-sided and root-supported. FAR 23.427(a) scales the
  two halves by SELECT's own RH/LH split. The planform comes from an optional
  `htail`/`vtail` entry in `geometry.surfaces` (validated against the
  oracle-authoritative area/span to 1 %) or is **derived as a rectangle and
  marked assumed** — `sloads/tail_geometry.py` owns both. Decks:
the applied load set (`applied_loads("htail"|"vtail", ...)`), GID bands `4001+`
  (h-tail) / `4501+` (v-tail) on the LRA at real airplane positions, strip loads
  stated **directly** (not differenced from a cumulative column). The spanwise
  *deck* that rendered these as cards was deleted by note 56 D-56.2 — it had no
  production consumer — so the loads reach a solver through the assembled
  airframe deck. Surfaces: the **Tail Span Loads** page and the Export page.
  The chordwise TAILDIST path and every Appendix A figure are unchanged.
- **Where the h-tail beam is reacted (decision T-8a, 2026-08-15).**
  `tail_span.htail_attachment` is the single owner, returning stations *and* their
  provenance (`HTailAttachment`, the `VtailRoot`/`BodyDragWaterline` shape).
  Resolution order: a **T-tail** layout gives **one** support, the fin-tip joint
  at `y = 0` — a T-tail horizontal surface is not fuselage-attached at all, so a
  fuselage-side pair would describe a load path the airplane does not have, and
  entered `tail_type` is the whole authority (not assumed); otherwise the
  **fuselage outline** interpolated at the h-tail *root LRA station* by
  `derived_geometry.fuselage_width_at`, giving `±w(x_lra)/2`; failing both, the
  innermost strip pair `±ds/2`. The outline's **maximum** width
  (`fuselage_summary`) is deliberately **not** used — on `atr42_300` it is 106 in against
  31 in of body at the h-tail, three times too far outboard. The outline branch is
  marked **assumed even for an entered outline**: no shipped outline resolves the
  tail cone, so the shape factor and not the published diameter sets the number,
  and the attachment half-span swings by half again on it. Consumers needing a
  station to build structure on gate on `attachment_basis`
  (`ATTACH_STRIP_PAIR` is not a fuselage dimension at all); the real fix is an
  entered attachment butt line, note 24 BM-1's `sob_y_in` sibling.
- **Empennage mass and the fin's two axes (2026-08-10).** The surface weight is
  **derived from `weight.items`** — the `htail`/`vtail`-tagged rows, through
  `mass_distribution.tail_surface_weight` — with `TailMassInput.panel_weight_lb`
  as an explicit override (`weight_is_override`) and the gap always reported
  (`tail_reconciliation`); a surface with no tagged item is named as a data gap,
  not reported as weightless. Until this step no fixture entered a `tail_mass` at
  all and *every h-tail deck was air-only*. Each surface's inertia is built on
  the acceleration along **its own normal axis**: `−n_z·W_ht` for the h-tail;
  for the fin, `−n_y·W_vt` bending with `n_y = (LT25+LT50)/W_case` **plus**
  `−n_z·W_vt` **axial** along the span (`f_span`/`s_span`, mapped by
  `coordinates.tail_axial_to_airplane`, emitted in the same `FORCE` cards). The
  lateral term relieves the surface total by exactly `W_vt/W_case` and inherits
  decision L-7's lateral-aero statement (with the wing-body term off — the
  shipped default — an **under**-statement on `n_y`,
  so the relief itself is under-stated) — both stated in-band. A condition naming
  no V-n point gets no lateral term. Load factors are resolved through
  `select.vn_points`, the single owner's tolerant read; reading
  `project.envelope` directly made every *exported* deck take the `n = 1.0`
  fallback (see the envelope-owner rule below).
  Mass is entered **only** on the Weights page's `component` column — the Tail
  Span Loads page shows the derived weight read-only and owns no mass input.
- **Discrete control surfaces and the first hinge moment (step T6, 2026-08-13).**
  `control_load_mode = "discrete"` on the control surface's own
  `geometry.surfaces[]` row (with its `hinges_span_in` + `actuator_span_in`;
  on `TailMassInput` until v80 — design note 71 D-71.9 moved the three to the
  elevator's and rudder's rows, since they define beam-model geometry; read
  through `tail_span.control_surface_row`) takes the control surface's own load
  **out** of the smeared strips — over the span its hinges hold, normalised so
  exactly that load leaves — and applies it at dedicated hinge `GRID`s on the LRA
  by chord-weighted tributary span, with the hinge-moment couple at the actuator
  node. GID bands `5001+` (elevator) / `5301+` (rudder). The control load is
  **SELECT's own** (`elevator_load` / `load_on_rudder`, oracle-locked, split into
  its camber and angle-of-attack parts so each leaves the distribution at the
  chord station TAILDIST put it at) where the condition publishes one, and is
  **derived from TAILDIST's aft-of-hinge pressure block and marked** where it
  does not. The **hinge moment** — the suite's first — is that load on a third of
  the aft-of-hinge chord, the centroid of a block that is always a triangle
  because the net trailing-edge pressure is identically zero; it is reported as a
  `LoadValue`, shown on the page and stated in the deck `$` header. Selecting the
  mode without attachment geometry raises. `"smeared"` remains the default and is
  unchanged to the byte.
- **T-tail transfer (step T7, 2026-08-13).** Gated on
  `layout.tail_type == T_TAIL` — the enum's first load-path consumer. Each
  v-tail case's deck carries the horizontal tail's concurrent set at the fin's
  **last** `GRID` (no new node): the balancing tail load at that case's own V-n
  point plus the h-tail's inertia there (`−n·W_ht`), as a vertical `FORCE` and
  the `MOMENT` its two lever arms make — the balancing load at the tail CP
  `envelope.tail_balance` publishes, the mass at the planform's own centroid.
  Roll and yaw transfer are zero (the pairing is a balancing condition, so the
  halves cancel). Mapped by `coordinates.ttail_transfer_to_airplane`, the one
  load in a fin deck that is not in the fin's local frame. Conventional layouts
  are bit-identical to the T4 deck. On a T-tail the h-tail's own stations sit
  at the fin tip (`fin_root + span`, the same owner as the fin deck and the
  three-view), not the wing root waterline (backlog Pri 1, 2026-08-16); the
  T-tail fixtures (`atr42_300`, `concept_regional_jet`) declare `t_tail` since
  that date.
- **CONM2 mass export (step C1–C5, 2026-08-08).** `sloads/export/mass_cards.py`
  writes the itemized mass model as `CONM2` cards with one MSC **mass
  combination** per *derivable* payload case (design note 81): the always-aboard
  items are the base, every other item is a mass increment in its own
  `BEGIN MASSID` section numbered by its `CONM2` EID, and the case's `MASSSET`
  lists what it adds. The sections close the file, so it is included last. It
  ships in **two** artifacts: the model entire
  (`conm2_fragment` — a `GRID` at each item's own CG, its `CONM2` with a **zero
  offset**, and one `MASSSET` per case) and the same with case control and
  `GRAV` around it (`mass_check_deck`, **no load cards**). GID band `13001+`
  (note 56 D-56.6). EID bands:
  baseline `9001+`, discretionary overlay `9101+`, per-case ballast `9201+`,
  per-case **part-full** consumable rows `9501+`, `MASSSET` SIDs `9301+`,
  `GRAV` SIDs `9401+` — disjoint from every GID band, and the CG grid band is
  disjoint from every EID band, which is why it sits at `13001` and not at the
  `11001` the note first proposed: `11001-11999` is the `lra-cbar` EID run. The part-full band exists
  because one card is one mass and the same tank at two fuel states is two
  masses: a row a case carries part-full (a D-25 `fractions` entry, or the G-5
  burn-down a GROUND target runs) is a scaled *copy* of the database row, so it
  cannot share that row's overlay card. Before it had one (2026-08-15, Pri 5) the
  scaled copy matched no card and left the deck entirely, and the exported mass
  model weighed less than the loading it declared — in a file that parsed and
  solved. A part-full **non**-discretionary row sits in the base mass, which a
  combination can only add to, and is refused loudly rather than mis-emitted.
  A payload case is exported only when the weight database can produce it as a
  loading within the ballast-credibility gate — or when the case **states** its
  loading (decision **D-25**), which is authoritative and not gated; the rest are
  reported with the number and the reason, and every case states which of the two
  routes produced it. Surfaces: `cli.py --export-conm2` /
  `--export-target mass`, the Weights page's **Mass Export** tab, and — since
  0.5.0 row 1 (**D-R2**) — the Export page's bundle `.zip` and its own download
  row, all three files stamped like every other deck.
  **`GRAV` magnitude (2026-08-10, review finding C1).** The acceleration a deck
  carries is one standard gravity **in that deck's own length unit** —
  386.0886 in/s² Imperial, 9806.65 mm/s² SI — owned by
  `units.DeliverableUnits.gravity` (`force.factor / mass.factor`) and by nothing
  else. It is *not* the mass channel's dimensional identity
  `force/(mass × length)`, which is 386.0886 in **both** systems by
  construction; using that as the card value shipped an SI deck 25.4× low.
  **Each mass is on its own grid at its own CG (note 56 D-56.6, ruling 9).**
  A card used to hang on the nearest fuselage beam station and carry
  `x1/x2/x3` back to the item's true position — exact in mass, CG and inertia,
  but it made the attachment a presentational choice and made *wing* items a
  standing limitation, since a wing mass on a fuselage station is not where the
  mass is. That limitation is retired, with the header sentence that stated it.
  The CG grids are **unconnected by design**: sloads ships no tie, so a
  stiffness solve over the model is singular, and the deck header says exactly
  that plus how to splice it (an `RBE2` per grid) rather than letting a reader
  discover it by running one — the defect class #173 was filed for. The
  placeholder massless beam and its `SPC1` are deleted; there is nothing left
  for them to support.
  **Checked by GPWG, not by a solve (note 56 D-56.7, ruling 16).**
  `inertia_only_cards` and `case_station_weights` are **retired**: they
  cross-checked sloads' reduction of a mass to a beam station against sbeam's
  recovery, and with each mass at its own CG there is no reduction left to
  check. The round-trip harness's mass family is now one leg —
  `sbeam.gpwg.compute_gpwg` against `mass_properties`, per payload case, in
  **both** unit systems, at `rel_tol=1e-6`. The tolerance is the deck's own
  print precision: GPWG reads the printed cards and `deck_format.fmt` writes
  seven significant figures, so agreement is bounded at ~1e-7 (worst measured
  1.3e-7). The gate reads the deck *as shipped*, and it is the one check on the bulk
  `MASSSET` fields, which pyNastran stores unread. What the retired solve legs added and no longer do: sbeam's
  own mass-matrix assembly and the `GRAV` acceleration path. The C1 defect class
  above is unaffected — it is caught by card text against an independently
  written constant, in both systems, at `rel=1e-12`.
- **Fuselage beam mass (step B1, 2026-08-08).** `body_loads` integrates the station
  table from `mass_distribution.fuselage_beam_stations`, **derived** from the
  component-tagged `weight.items` database — not `fuselage_mass.stations`, which is
  now an explicit override (`stations_are_override`). The beam carries every item
  not tagged `wing`, the empennage included; the wing enters as the carry-through
  reaction. A project therefore needs no hand-entered station table to have
  fuselage loads at all. **Since design note 29 (2026-08-17)** the beam reads the
  database's *reacted parts* (`mass_distribution.reacted_parts`): a row with
  `MassItem.wing_fraction > 0` — the wing-tank share of a fuel row — leaves that
  share to the wing and puts only the remainder on the beam, so the same pounds
  never ride both beams. **Since design note 63 (#289)** the wing's mass *is* the
  item database — WINGINER's panel is derived from the `PANEL` rows and its
  concentrated masses are the `POINT` rows of the case's loading, so there is
  no second list to tie against; what remains is the panel override against the
  derived value (`wing_panel_override_open`) and the per-case identity
  `mass_distribution.wing_state_tie` (G-63.1). See `CONVENTIONS.md` §1 and
  `docs/20_theory/00_theory_sources.md`.
- **`GRID` cards and the stated closure (step 1, 2026-08-08).** Every deck states
  the closure it satisfies in its `$` header and carries the geometry to verify
  it:

  | Deck | `GRID` cards | Stated closure, re-derivable from the deck's own text |
  |---|---|---|
  | Wing cards | no (geometry is in the stick deck beside it) | Σ`FORCE`.Fz/Fx = SF × root `Sz`/`Sx`; Σ`MOMENT`.My = SF × root `Myy` |
  | Wing stick | yes (root node + one per station) | the above, plus Σ`FORCE` moment **+ applied `MOMENT` Mx/Mz** about *any* station = SF × that station's `Mxx`/`Mzz` (the offset couples make this hold at every node, not only the root) |
  | Body | **yes** (one per station, `y = z = 0`) | Σ`FORCE`.Fz = 0 **and** its moment about the aft-most `GRID` = 0 (free-free, Ch 15 p103). The other four components are gated at zero too (2026-08-10, review F-G1's sweep) — zero *by construction* on a planar flight-only deck, so a non-zero one is a card in a DOF this deck does not carry; the ground cases will restate the claim |
  | Tail | **yes** (one per chord station, `y = z = 0`; **separate GID block per component**) | Σ`FORCE` = SF × (`LT25`+`LT50`) **on the surface's own normal axis** — `Fz` for the h-tail, `Fy` for the fin, via `coordinates.tail_force_to_airplane` as the spanwise family does (2026-08-10, review F-C3 / D-R4); the chordwise first moment (`My`/`Mz` respectively) matches the profile. Each case block names its axis in-band |
  | Control surface | **no, by design** | Σ`FORCE`.Fz = SF × the critical surface load. `ControlSurfaceStation.x` is a *fraction of chord* and the result carries no chord length, so the deck can carry no geometry; it says so in-band |

  **Id bands are owned by `sloads/export/bands.py`** (2026-08-10, review
  F-C1/F-G3) — the single registry of every GID, EID and SID run in the suite,
  with the whole map in its module docstring. Every allocator goes through
  `Band.allocate`, which raises on overflow rather than walking into the next
  family. The block map is `bands.py`'s own and is not
  copied here; the two structural facts about it are that the shipped LRA beam
  model takes **one contiguous run it owns** (note 56 D-56.3) rather than
  borrowing from artifacts that are not deliverables, and that the h-tail and
  v-tail chordwise split (step 1) is required because the two components have
  different average chords, so their chord stations are different points. Disjointness is
  proved over the **whole registry** by `tests/test_bands.py`, which also
  requires every id-base constant in `sloads/export` to be a registered band —
  a hand-enumerated guard cannot do this, and the one that preceded it was
  blind to the balanced deck colliding with step B5's spanwise tail bands.
- **The closure gate** is `sloads/export/equilibrium.py` — the single owner of
  "parse a deck, re-derive Σ`FORCE`/Σ`MOMENT` from its card text about a stated
  reference point, and compare at the export-boundary tolerance"
  (`parse_cards`, `card_totals`, `resultant`, `deck_resultants`, `closes`). Every
  deck-closure check in the suite goes through it; `tests/test_export_equilibrium.py`
  sweeps every example × {Imperial, SI} × every deck family.
- **Coordinates:** `sloads/export/coordinates.py` — SLOADS station-X /
  butt-Y / waterline-Z inches → sbeam global CID 0, **identity** (single
  edit-point for any future sign/axis/unit change).
- **The per-case factor, stated not applied (defect M4-7, then note 49 OR-116):**
  every exported force/moment/pressure is the calc's **LIMIT** value, unscaled.
  **That case's** `safety_factor` (default `constants.ULTIMATE_FACTOR` = 1.5 per
  14 CFR 23.303; `1.0` for a case already at ultimate) is resolved per result by
  `deck_format.case_sf()` — never a flat suite-wide constant — and is **stated**:
  every CSV carries it in the last column (`SF`), and every card block states it
  through `deck_format.basis_sentence`, the single owner of that wording, per
  subcase (**OR-117**, gated by **G-OR-73**). Because nothing is scaled, closure
  is exact rather than uniform-within-a-case: `sum(dFz) == root`. The same applies
  to the fuselage, tail-chordwise and control-surface exports below.
- **Factor mint sites (defect M4-13):** every distributed-load result carries a
  factor minted **once** by its producer: `taildist`/`body_loads` copy the
  governing `CriticalCondition.safety_factor`; `net_loads` (whose wing cases have
  no upstream `CriticalCondition` — their case ids are on a disjoint band) mints
  `ULTIMATE_FACTOR` once per case in `build_net_loads` and sets it on the air,
  inertia **and** net families; `aileron`/`flap`/`tab` mint once in their
  `build_*`. In all of them `run()`'s rendered `ConditionResult` copies the
  factor **from the built result** — never re-defaults it — so the report and
  the exported cards cannot disagree, even for a future non-1.5 case (M4-8 — since
  2026-08-14 the factor both sides read is written by the governing safety-factor
  table, `sloads/safety_factors.py`).
- **Read-side validation (defect M4-14):** the persisted `safety_factor` is
  hand-editable (Project JSON Editor / the file itself), so the five `io.py`
  readers coerce it through one helper (`io._safety_factor`): anything
  non-numeric (null, string, bool, NaN/inf) **or outside the legal
  `[1.0, ULTIMATE_FACTOR]` band** falls back to the conservative default
  `ULTIMATE_FACTOR` — a low value would state a factor too small to reach
  ultimate, so a sizing analysis trusting it under-designs, including on the
  headless CLI export path. The band is
  owned by the load-case definition (14 CFR 23.303; a case already at ultimate
  is 1.0, an agreed 23.302/25.302 failure-case factor lies between). The shared
  predicate is the public `validation.safety_factor_valid`; the advisory
  `safety_factor_out_of_range` consistency warning (Export page) covers
  in-session values, and the JSON editor warns on the raw dict at Apply
  (post-coercion the built project can no longer show what was typed).
- **Validation:** force/moment closure (cards re-summed = NETLOADS root totals);
  a self-contained free-field reader round-trips the cards in tests; and the
  deck is **solved in the real sbeam by a standing CI gate** (step 2,
  `tests/test_sbeam_roundtrip.py`, job `sbeam-roundtrip`) — no longer a manual
  verification step. The subject is the **LRA beam model**, the one deck that
  ships, over every fixture the CLI will export one for (`ga6_normal`,
  `baron_58`, `atr42_300`, `concept_regional_jet`) × {Imperial, SI}: its
  support's recovered reaction is minus the applied resultant and both are ~0
  (free-free), and its named-node internal loads are the cut-side sums. Three
  mutation legs calibrate it — a reversed fin load, a displaced `GRID` and a
  mis-routed subcase — because a zero-target gate is worth what its sensitivity
  is. **The test-only stick wrapper retired at note 56 D-56.8** with the last
  elementless deck: `roundtrip.py` supplied invented elements so a deck that was
  a load set on a node cloud could be solved at all, and the LRA model writes
  its own, so it is handed to the solver exactly as it ships. The solver enters
  as a pinned optional extra, `pip install -e ".[solver]"`.
- **Standard NASTRAN bulk data (design note 81).** Every deck follows the MSC
  Nastran Quick Reference Guide: `SUBCASE` ids ascend
  (`balanced_deck.in_subcase_order`), `CEND` is written, case control fits 72
  columns (`deck_format.case_text`) and no free-field line overruns its entry.
  `tests/test_nastran_conformance.py` holds the rules on every fixture in both
  unit systems, and pyNastran reads every deck back against the model it was
  written from (job `nastran-read`).
- **CLI — the whole deliverable menu is headless (0.5.0 row 1, review F-D1).**
  `python cli.py --export-sbeam <prefix> <project.json> --export-target <t>`,
  where `<t>` is one of `lra` (the LRA beam model, the mission's primary
  deliverable, optionally onto an imported model with `--lra-import`), `oew`
  (the operating empty weight's CONM2 set — no payload, no fuel, no `MASSSET`;
  note 67 D-67.9), `lra_mass` (the masses the balanced cases accelerate, as
  `CONM2` on the `lra` deck's own grids; note 86), `gear` (the landing gear interface load definition, a
  **document** since D-56.1 and this its only headless route) or `mass` (the
  CONM2/MASSSET model; the same owner and the same file names as
  `--export-conm2`, which is kept because it shipped first). There is no default
  target. **Ten targets became three, then five:** D-56.2 deleted the six that
  wrote per-component decks (`wing`, `body`, `tail`, `htail-span`, `vtail-span`,
  `control`), D-56.8 unshipped `balanced`, and notes 67 and 86 added `oew` and
  `lra_mass` so the Beam Model page writes nothing the CLI cannot. Every file name is
  `export/deliverables.SUFFIXES`', and the `lra`/`lra_mass`/`oew` texts are rendered and
  written by the same `deliverables.render_set`/`write_set` the page calls.
  `cli.EXPORT_TARGETS` is the single list, handed to argparse and pinned against
  the CLI docstring by
  `tests/test_cli.py::test_the_export_menu_is_the_deliverable_menu`.
- **Every exported wing load is stated about the loads reference axis**
  (decision **D-R5**, review F-C2; re-cut by note 56 D-56.1/D-56.2). The rule was
  written when the headless wing deck was its own writer and could have skipped
  the transfer: it said the CLI route must go through
  `net_loads.loads_ref_axis_results` exactly as the GUI and report routes do, and
  a per-route test pinned it. That deck is deleted and the transfer now has a
  single producer — `report/applied.py` calls `loads_ref_axis_results` once, and
  every consumer (the LRA deck's cards, the applied-load CSVs, the oracle
  report's appendices) is a view of what it returns — so the rule holds by
  construction rather than by a route-by-route check, and the guard that named
  the wing deck went with the deck. The axis still travels in-band, in the deck's
  `$` header. On every shipped fixture `ref_axis_pct` is 0.25, so the transfer is
  a no-op and exported bytes do not move.
- **Every headless CSV/BDF carries the Step G8.3 methods & limitations stamp**
  (L-8g / review F-D3), including `-o` module CSVs and the `--export-conm2`
  artifacts: one stamp per run, built from the resolved unit system and handed to
  every writer, so the files of one export cannot disagree about their basis or
  their units. Scope is always the full case set (the Critical Loads opt-out is
  GUI session state). No timestamp unless `--generated` supplies one, so two
  headless runs of one project are byte-identical and diffable.
- **One CLI error contract** (review m2): an absent or invalid input is
  `error: <message>` on stderr with exit status 1 — never a traceback, never a
  partial artifact set, on every route (module run, sbeam export, mass export).
  The single exception is the `control` target, where an **absent**
  control-surface slice (`MissingInputError`) skips that surface because the
  three are independent inputs, while an **invalid** one (plain `ValueError`)
  fails the run; a target where every surface is absent fails too. This is the
  `00_program_overview.md` error-handling contract applied at the CLI boundary.
- **Deck case identity — `SUBCASE`/`SID` numbering (M4-2).** Every deck's
  `SUBCASE` and its load-set `SID` are the **same integer**, and that integer is
  the case's own id through `case_ids.subcase_id`: a per-component block of 100
  plus the sequence number (`W-03` → 103, `HT-02` → 202, `VT-31` → 331,
  `F-04` → 404, `EM` → 5nn, `LG` → 6nn). Consequences, all of them the point:
  a filtered export cannot renumber the cases that survive; wing/tail/body/gear
  sets stay disjoint in an assembled multi-component deck (L-1); and
  `LOAD = 103` inside `SUBCASE 103` reads as one thing. Each deck opens with a
  `$` **subcase-map block** (`report/applied.py::subcase_map_block`) — one
  `$ SUBCASE 103 = W-03 -- PHAA -- FAR 23.333(b)` line per exported case — the
  assembled deck's own map block leads with the case id the same way — so a deck
  consumer can trace a solver result back to its governing condition from the
  deck alone. `sid_base + index` survives **only** as the fallback for a result
  carrying no `CaseRef` at all (a bare result list built in a test).
- **The linkage in the deliverables (design note 17, 2026-08-13).** The case id
  is also the deck's `LABEL`, so id, `LABEL` and `LOAD`/`SUBCASE` are one
  identity in three notations. Because there are two minters, a case can hold
  **two** deck numbers, and every document therefore states **both, qualified by
  deck family**: the case index (report table and CSV) carries
  `LOAD/SUBCASE (component)` and `LOAD/SUBCASE (assembled)`, each filled only
  where the case is actually in that deck — a handed id fills the assembled
  column alone, a symmetric case that also assembles fills both. The number's
  single owner is `case_ids.deck_load_id`, its display formatter (every GUI case
  label) `case_ids.case_label`; a case with no number in the family being quoted
  shows an em dash and **never** the positional fallback. Gates:
  `tests/test_case_ids.py::test_the_index_quotes_the_decks_own_numbers` (checked
  against the decks' own text), `::test_a_case_in_the_index_always_carries_at_least_one_deck_number`,
  `::test_a_handed_case_is_numbered_in_the_assembled_deck_only`,
  `::test_the_shipped_case_index_states_the_same_pairs_as_the_csv`.
  The **assembled full-span deck** (`export/balanced_deck.case_sids`) mints the
  same way, through `case_ids.balanced_subcase_id`: a per-**hand** block plus the
  case's own `subcase_id` — symmetric `5000`, starboard `7000`, port `8000`
  (`W-05R` → `7105`, `W-05L` → `8105`, `VT-01R` → `7301`). It is the only family
  carrying handed twins, and an integer `SUBCASE` has nowhere to put the `L`/`R`
  suffix; `6000` is skipped because that is this deck's own GID range. Positional
  numbering here was decision **D-R7**'s subject (review **m1**) and is retired
  except as the same no-`CaseRef` fallback, banded at `5001-5100` so it cannot
  land on a minted id. Two cases minting one id (the same `CaseRef` and hand
  assembled twice) is refused, not merged.

### LRA beam model — export + import (step 12, 2026-08-16)
- **Source:** `sloads/export/lra_model.py` (export) and
  `sloads/export/lra_import.py` (import). Design notes:
  `docs/25_notes/24_lra_beam_model_review_note.md` (target F1–F8, decisions
  BM-1…BM-5, agreed 2026-08-15) and
  `docs/25_notes/27_lra_model_implementation_note.md` (LM-1…LM-7).
- **The artifact statement (note 24 R-1, re-cut twice by note 56).** The
  per-component decks are **deleted** (D-56.2) and the assembled balanced deck
  stopped shipping (D-56.8). **One solver deck ships: the LRA beam model** — a
  structural idealization of the whole free-free airplane, whose value is the
  *internal* loads a solver recovers at its named nodes — beside the CONM2 mass
  model, which is a mass statement rather than a solve. Since D-56.3 the beam
  model allocates every grid it writes from its own contiguous run
  (`20001–30999`) rather than borrowing from artifacts that are not
  deliverables. The assembled deck survives **inside** the package as an
  internal producer: element-free by construction, nodes at each load's own
  position, it is the un-aggregated load set that D-56.9's re-aggregation is
  checked against (gate 13) and that Appendix G measures the lumping error
  from.
- **The mesh is decided from geometry, never from the load stations**
  (note 56 D-56.4). Each member's node set is its own two **ends**, the joint
  register's owned locations on it, and `n` grids laid at equal spacing
  *between* consecutive owned points — so no grid can land beside a joint and
  note 55's sliver class cannot arise. `n` is per component and settable
  (`Project.lra_mesh`, schema v66; entered on the Beam Model page since note 67
  D-67.3), defaulting to **wing 20 per side, fuselage 12 per cantilever, h-tail
  12 per side, fin 10**; blank means the default, and every bundled example is
  blank. A count runs 2–200 (`LRA_GRID_BOUNDS`); a file carrying one outside it
  is refused by name (`LraRefusal`, `lra_mesh.<member>_grids`). Before this the beam *was* the load mesh —
  the WINGGEOM strips outboard of the side of body and the spanwise tail
  stations — which made the spanwise half of the LM-1 transfer an identity on
  every CI fixture, so the arbitrary-grid path a user hits first was the least
  covered. The strips stay oracle-locked at 20 and simply stop being the beam.
  A member also runs to its own **tip**: the wing chain used to stop at the
  outermost strip midpoint, 5.0 in inboard of the tip on `ga6_normal` and
  12.1 in on `atr42_300` — the omission D-54.5 fixed for the fin, where only
  the T-tail tie forced the issue. Changing a grid count changes **no delivered
  resultant**, only how finely the same set is distributed
  (`test_the_lra_mesh_is_load_blind`).
- **Writes:** one solvable SOL 101 deck (`lra_model.bdf`): node lines on the
  entered load reference axes (`ref_axis_pct`, **required** — refused when
  unset, R-7c) and the fuselage section-centre line `(x, 0, z_centre)` (R-4);
  `CBAR` chains (band `lra-cbar`) with **one placeholder `PBAR`/`MAT1` pair
  per section family** (`wing` / `fuselage` / `htail` / `vtail`, `MID = PID`
  1–4, identical values, each tagged `$ SLOADS-SECTION <family>`; every
  `CBAR` carries its family's PID) so a sizing tool overwrites one card per
  family — sloads takes no section input (backlog Pri 7, step 14 descoped,
  2026-08-17);
  production `RBE2` ties (band `lra-rbe2`) for the **wing post** — the one
  rigid element between wing and body (design note 64 D-64.1, 2026-09-21: the
  fuselage grid at the wing station independent, the wing centre grid
  dependent; the rigid centre-box hub with its four ties and BM-2's
  elementless carry-through retired there), the fin root, the h-tail attachment pair (basis-gated,
  BM-3: refuse `ATTACH_STRIP_PAIR`) or the T-tail fin-tip joint (the fin
  deck's T7 lumped transfer is **never** applied here, plan 11 §4), the gear
  per `carrier` (G-2 = BM-4's gear half) and the engine hub + mount per
  `mounted_on` (R-9), the **hub** carrying the entered thrust `FORCE` (#10) and
  the **mount** still carrying nothing applied — ENGLOADS' torque and gyro
  `MOMENT`s wait for design note 21.
  Named nodes carry `$ SLOADS-NODE <family> <side>` identity tags (BM-5).
  **The joint (note 64 D-64.1/D-64.3).** The wing beam runs tip → side of
  body (R-3, the root of its integration) → **straight across** to the wing
  centre grid at the SOB's own fuselage station and waterline (`lra-centre C`);
  the fuselage beam runs nose → front-spar grid (`lra-post F`) → wing-station
  grid (`lra-post W`) → rear-spar grid (`lra-post A`) → tail, the box as its
  three owned grids with two elements and nothing between; the wing post is
  the vertical `RBE2` from `lra-post W` down to `lra-centre C`. One post keeps
  the model a tree, which is R-12's condition. The inboard wing segments and
  the box are load paths and report nothing: the wing is integrated to the
  SOB and the body to each spar (`LraModel.boxes` states the intervals; the
  oracle-locked AIRLOADS/WINGINER tables still run to the centreline, ruling
  7). The deck is free-free on one clamped fuselage node — the forward-chain
  node nearest the front spar in no `RBE2`, since note 64 the front-spar grid
  itself — whose recovered reaction is the case residual.
- **The skeleton is checked for solvability before it is returned** (design
  note 55): no `GRID` is rigidly tied on both sides (a chain of rigid elements,
  which sbeam refuses — D-55.1 keeps a body tie off a node that is already a
  dependent); no element is shorter than `_MIN_ELEMENT_FRACTION` (1:200) of its
  member's target element length — which since D-56.4 can only happen when two
  **owned** locations are genuinely that close in the entered geometry, so the
  refusal names the two points and asks for the geometry rather than for a bug
  report (note 55's D-55.2 merge band retires with the insertion it guarded);
  and the clamped support is in no `RBE2` at all
  (D-55.6). Anything that survives those is an `LraRefusal` naming the
  condition, on the LM-4 contract. The solve gate runs on **every
  CLI-exportable fixture** (D-55.4), not the subset that passed.
- **Every tie node is placed by the joint register** (`sloads/joints.py`, note
  54 D-54.5): the SOB pair and centre hub, the two spar posts, the fin root,
  the T-tail fin-tip↔h-tail-centreline pair and the conventional attachment
  pair are *copies* of the register's owned locations, and the exporter's
  refusals read the register's refusal reasons — so the two ends of a rigid tie
  cannot be two spellings of one formula. The **fin chain runs root → strips →
  tip**: the tip is a joint, therefore a node (`lra-fin-tip`), where the chain
  previously stopped at the outermost strip *midpoint* and hung the horizontal
  tail off it. `tail_span`/T7 is deliberately **not** rewired — its transfer is
  referenced to the node it is applied at and is statically exact as written.
- **Loads:** the assembled balanced cases' sets — same `SUBCASE`/`SID` minting,
  same LIMIT basis and per-subcase factor statement — each load transferred to the nearest node of
  the member its `source` names with the exact lever-arm couple `(p − n) × F`
  (**single owner `export/coordinates.transfer_couple`**, note 24 R-11 /
  LM-1). Wing strips inboard of the SOB land on the wing box's nearest grid —
  the SOB or the centre (note 64 D-64.7); the chordwise part of the couple is
  the 25 %-chord → LRA torsion transfer, so no separate axis transfer exists
  to drift. **The tail's mass is on the tail members** (note 86 step 3, #485):
  tail rows spread along their surface (`mass_points`), and the balancing tail
  load of a trimmed case is spread along the horizontal tail beside them
  (`balance.trim_tail_set`), so the member shows its air load and its inertia
  together. **A closure load routes by the member of the mass it relieves
  (#293, 2026-09-21):** every `closure-*` load records the `source` of the
  mass load it was spread over (`BalancedLoad.carrier`) and lands on that
  member — a body mass's relief on the fuselage beam, a wing mass's on its
  wing chain — where the mass itself landed. A mass's own-inertia
  relief (`closure-self`) takes its carrier and side from the
  producer, `balance.point_mass_self_inertia`, which names that mass's own
  load; it is not recovered by matching stations, so an item
  entered with an inertia and no weight lands on the fuselage beam too (#303).
  Until #293 a relief had no member
  and fell to the nearest grid in the whole skeleton: on a body mass low in the
  fuselage that was a main-gear attach grid, and on a centreline mass one grid
  of the mirrored pair by the tie rule, so the ATR fixture's level landing put
  19,566 lb on one leg and 27,142 on the other for two equal reactions. Gear
  grids carry gear reactions only and engine grids thrust and mount loads only;
  guarded by the mirrored-leg identity in `tests/test_lra_model.py`. Each
  case header also states what its closure field **is**: for a ground case the
  inertia set itself (the six-DOF accelerations the gear reactions and the
  23.473(a) lift produce on the mass distribution, no residual), for a flight
  case the pre-closure residual as a fraction of `n·W` beside the acceptance
  (`FORCE_RESIDUAL_ACCEPTANCE`) past which the deck is refused, and, where they
  differ, the case's stated Nz beside the one its inertia set with the closure
  field carries (`queries.inertia_nz` / `nz_statement`: `nz + delta_n`, the
  ground family's `delta_n`; on an h-tail condition the stated Nz is before the
  pitch acceleration, #529). The case map line states the same pair. Each
  `TITLE` is built by `deck_format.subcase_title` to fit 72 columns whole: the
  handed id (`case_ids.handed_case_id`), the condition name shortened to fit,
  then `(Nz=…, <mass/CG case>)`; every deck line goes through
  `deck_format.deck_ascii` (em dash `--`, `±` `+/-`; guard
  `tests/test_deck_text.py`, with no two titles of one deck alike unless their
  load sets are). Cases whose load sets are identical card for card
  (`queries.identical_load_sets`: a co-rotating installation's gyroscopic cases)
  are named in an `IDENTICAL LOAD SETS` block under the case map, in the case
  index header and in the engine applied file's header.
- **Gates (CI):** the plan-07 invariant — the LRA deck's per-case card
  resultant equals the balanced deck's, all six components
  (`tests/test_lra_model.py`); the solver reaction equals minus the applied
  resultant ≈ 0, and the internal loads at the SOB, both spar grids and the
  box element beside the post equal the cut-side card sums through the
  element frame — the two body cantilever sums and the wing reaction the post
  transmits (`tests/test_sbeam_roundtrip.py::test_the_lra_*`, note 64 gate 3). Known pinned limitation:
  sbeam's dense-path condition heuristic refuses two SI (mm) decks — the
  largest airframe's (`concept_regional_jet`) and the smallest's
  (`ga6_normal`, two untied fuselage nodes) — a units artifact (equilibrated
  cond ~1e9); both solve exactly in Imperial. The test xfails those two by
  name; a support node beside the carry-through is note 55 §8's deferred
  remedy.
- **Refuses** (raising `LraRefusal`, the datum named): unset `ref_axis_pct`,
  no resolvable SOB, no fuselage outline, no carry-through, a wing station
  outside its spars (note 64 D-64.3, the three stations in the sentence), a
  strip-pair h-tail attachment. Accepted-but-assumed geometry (section centres, spar
  fractions, SOB fallback, outline attachment, inferred gear/engine parents)
  is listed in the deck header. A gated case (`residual_gate_applies`) whose
  force residual exceeds `FORCE_RESIDUAL_ACCEPTANCE` is refused by name — its
  id, residual, mass/CG case and the acceptance, one sentence
  (`queries.over_residual_sentence`) — by the LRA deck, the import deck and the
  issue package (`refuse_over_residual`, #529; guard
  `tests/test_residual_refusal.py`). `concept_heavy` refuses by design (no
  resolvable SOB); every other shipped fixture builds a model, and the bundle
  manifest's LRA row is gated on that build, not on the project having balanced
  cases (CR-C-1).
- **Import:** `read_lra_model` parses an external `GRID`/`CBAR` subset plus
  `$ SLOADS-NODE` tags (or a sidecar map);
  `lra_loads_on_imported_model` transfers the same case sets onto the
  imported nodes **under the imported GIDs** — subcase map + FORCE/MOMENT
  only, ready to splice. Tagged nodes are validated against the
  geometry-derived positions at `LRA_IMPORT_TOL_IN` (2 in) and divergence
  raises; untagged families fall back to nearest-imported-node, marked
  assumed in the header. An imported beam line *is* the consumer's elastic
  axis, closing the torsion-reference question (R-7d).
- **CLI:** `--export-target lra` (`<prefix>.lra_model.bdf`); with
  `--lra-import MODEL.bdf` the loads land on the imported model instead
  (`<prefix>.lra_loads.bdf`).
- **The distributed mass deck** (`<prefix>.lra_mass.bdf`, note 86;
  `export/lra_mass.py`). `CONM2` cards on this model's grids, with offsets; it
  defines no `GRID` and no `RBE2`, and is included **last**, after the beam
  deck's bulk data. The base mass is the operating empty weight; every other row
  is a `BEGIN MASSID` section (EIDs `16001+`; the base's are `14001+`) and each
  derivable payload case one `MASSSET` (`9301+`). The masses are
  `mass_points.place_rows`', so the deck and the balanced cases carry one set.
  The header states what is spread, what is a point, and each state's mass and
  inertia for the reader's own check. A fuselage row tagged `PANEL` is spread
  along the body (`fuselage_panel.fuselage_strips`, D-86.7), and fuel along the tank its
  row names (`fuel_tanks.tank_strips`, D-86.16). Wing and tail strips are on their own members'
  grids, each with its chordwise inertia; points keep their entered inertia.
- **GUI: the Beam Model page** (note 67; a `NON_STEP_PAGES` row, not an
  analysis step). It shows each member's loads reference axis read-only
  (`lra_model.reference_axis_rows`, the same `LRA_SURFACES` the exporter
  refuses on), renders the `lra_mesh` counts (moved from Geometry, D-67.3;
  bounded 2–200, `LRA_GRID_BOUNDS`), draws the model in four views (the
  `lra_beam_model` figure family, which the oracle report also prints at the
  head of Appendix G), and writes `<stem>.lra_model.bdf`,
  `<stem>.lra_mass.bdf` and `<stem>.oew_mass.bdf` into a chosen folder, stamped by
  `report.bundle_stamps`, byte-identical to the CLI's for the same `generated`
  (gate 1). A refused model is stated verbatim and nothing is drawn or written.
  The report package does not carry the deck (owner, 2026-09-14): the page and
  the CLI are its two routes.
  `lra_loads.bdf` is a **CLI-only** artifact on the same basis: it never rides
  the bundle, so it is named here and not in the bundle manifest — a manifest
  row for a file the zip does not contain is the same conformance defect
  pointing outward (`SUMMARY_REPORT.md` §4.7).

### Assessment cases — `sloads assess` (design note 92 D-92.8 to D-92.11, #535)
- **Source:** `sloads/assessment.py` (pure calculation); the command line route is `cli.py::_assess`.
- **What it is:** a flight condition a user states, run through the released chain. A project
  names its wing cases and SELECT picks their points (D-92.7); a condition of the user's own is
  stated in a **case set**, a JSON list in a file of its own, never a slice of the project.
- **A case states** `name`, `manoeuvre`, `v_eas_kt`, `altitude_ft`, `nz`, `config`, `power`
  (`off`/`on`) and `mass_state` (a flight weight/CG case of the project). All eight are required
  and a field the case does not have is refused. A **matrix manoeuvre** (`STALL +N`, `MAN C`) is
  the V-n matrix's own point for that condition, configuration, mass state, altitude and power
  state; the stated speed, and the load factor when it is not `null`, must be that point's to the
  oracle tolerance, or the case is refused. **`STEADY`** is balanced at the stated load factor and
  speed by `flight_envelope.balance_point`, the balance every matrix point is built by.
- **Computes nothing of its own:** the wing loads are `build_net_loads` and the balanced case is
  `balance.air.assemble`, each handed the case's point and reference; the deck is
  `lra_model_bdf`.
- **Writes** `assessment_cases.csv` (the table an id is looked up in: the case as stated and as
  balanced), `assessment_wing_loads.csv` (air, inertia and net stations) and `assessment_lra.bdf`,
  each headed *assessment, not released*, LIMIT, with the factor stated per case.
- **Ids** are `ASM-01` on (`case_ids.assessment_case_id`), deck subcases 5901 on. No component
  mints into the prefix and no case index lists it.
- **Scope:** flight cases, symmetric. A rolling condition is refused by name; ground cases are
  not built (#536).
- **Refused, by `cases[i].field`, with nothing written:** a field that is missing, unknown,
  not finite, or a name with a line break or over `assessment.NAME_LENGTH`; an altitude below
  sea level; `power` `on` where the project analyses no power-on case; a `STEADY` point the
  balance would move (up the stall line, or down to the dive Mach cap); a mass state whose
  loading the weight items cannot produce, which the released deck does not assemble either;
  and any case whose free-free airplane is out of balance by more than
  `assessment.RESIDUAL_CEILING`.
- **Validation:** `tests/test_assessment.py`: a case restating the released PHAA gives its wing
  loads to 1e-9 and its deck cards (G-92.6); 1 g at the cruise speed closes, from the written
  files, inside 2.5 % of n·W on `ga6_normal` and `atr42_300` (G-92.7); refusals by field (G-92.8),
  the Baron's underivable `fwd regardless` among them.

### Export-scope filter (Step D8.3)
- **Source:** `sloads/report/tables.py::filter_by_selected_case_ids`.
- Filters any case-carrying result list to `envelope.critical.selected_case_ids`
  (the D5 Critical Loads page's opt-out selection); a result with no `case_ref`
  is kept, and `selected_ids is None` returns the input unchanged (no filter).
- **Used by** the Export page's "Export scope" toggle, and only for fuselage
  (`body_net`) and tail (`tail_chordwise`) results, whose `case_ref.case_id` is
  copied verbatim from `envelope.critical.conditions` (`body_loads.py`,
  `taildist.py`). Wing (`wing_net`) and control-surface (aileron/flap/tab)
  results mint independent case ids on disjoint bands that never overlap
  `envelope.critical`'s, so they always export the full set. Since M4-2 the
  filter cannot renumber what survives: a deck's `SUBCASE`/`SID` is derived from
  the case id, not from its position in the exported list (below).

### Workbook export bridge — RETIRED (Step D8.2; deleted at #270)
- Was `sloads/export/workbook.py::build_workbook`, with an `openpyxl`
  dependency: a pure re-shaping of the Export page's already-computed CSV rows
  into one multi-sheet `.xlsx` — `Project`, one sheet per module with results,
  `Case Index`, and the tabular sbeam artifacts.
- **Deleted at #270** (note 57 D-57.6 as amended 2026-09-11). The Export page
  was its only consumer, the GUI that survives excludes it by charter, no CLI
  target ever existed, and the owner ruled it unused. The issue package's
  `data/` (#245) is the single tabular channel and **no `data/`-derived
  workbook replacement is built**. Recorded here rather than deleted outright
  because a reader of this document should find out what happened to a bridge
  it used to specify.

### Summary report — RETIRED, its cross-cutting sections merged (Step G8, #278/#270)
- **The two documents became one (design note 60 D-60.7…D-60.11, 2026-09-13).**
  `app/views/export_report.py` was the front-end consumer of
  `content.build_report`, so note 57 D-57.1's deletion of `app/views/` retired
  this document. It was **not the only** consumer, as note 60 and #278's backlog
  row both said: `cli.py --report` rendered the same document headless and no
  test drove it, so the claim went unchallenged until #270 deleted the builder
  and nothing went red. That flag now renders the surviving document, and
  `tests/test_cli.py` holds it to the reachability rule the export menu has
  always been held to. Four cross-cutting assets merged into the oracle report ahead
  of that, as front matter after the introduction
  (`oracle_content.FRONT_SECTIONS`, so the section plan stays derived and
  G-OR-2 survived the re-cut on the OR-16 pattern): **axes and sign
  conventions** — the only statement of the frame either front end made —
  the **governing safety-factor table**, the **FAR 23 Subpart C coverage
  matrix**, and the **bundle manifest**. One builder served both documents
  while both existed (`sloads/report/front_sections.py`; practice 3), so the
  merge could not drift from what it merged.
- **Deleted at #270**, after the merge and never before it: `build_report` and
  its nine section builders, `latex.render_document`/`render_report` and the
  title page and running heads with them, `sloads/report/bundle.py` (the Export
  zip's member list, whose only consumer was the page), and the tests that
  drove them. What remains of `content.py` is the content model — `Section`,
  `Table`, `Figure`, `PlotData`, `Units`, `component_loads` — and the three
  plot-data producers the surviving document and the GUI both draw from.
- **Every section is accounted for.** Each key of the retired document's
  section list is declared merged or superseded, with its successor or its
  reason, in `front_sections.SUMMARY_DISPOSITION`, audited against
  `front_sections.RETIRED_SUMMARY_SECTIONS` by `tests/test_front_sections.py`
  (note 60 gates 11 and 12). Two required a decision rather than a
  presumption: the approved-corrections table (it describes the tool, and
  reaches a reader through the methods statement in every shipped file's
  header) and the balanced free-free cases (the surviving document's section
  set is derived from the oracle step set, which `balanced_cases` is not in;
  each case's pre-closure residual and closure are written in band on the deck
  that carries it, and Appendix G carries the lumping cost).
- **The successor** is the technical report:
  [`ORACLE_REPORT.md`](ORACLE_REPORT.md), built by
  `sloads/report/oracle_content.py` + `oracle_latex.py` over `content.py`'s
  model and `latex.py`'s emitters, written as an issue package by
  `sloads/export/report_package.py`, and compiled by `sloads/export/pdf.py`.
  Headless: `cli.py --report out.tex|out.pdf [--units …] [--generated …]`,
  which renders the document alone — the package is the Report page's.
- **Its content standard,** [`SUMMARY_REPORT.md`](SUMMARY_REPORT.md), is kept
  as the record of what the document required; `ORACLE_REPORT.md` is the
  normative one now and inherits §3.5's one-system rule under OR-5.


---

## Cross-module field ownership (the shared schema at a glance)

Derived from **User's Guide Table 2.2** (the authoritative input→output map):

| `Project` slice | Owned by | Read by |
|-----------------|----------|---------|
| `weight` (components, empty/MTOW) | WTESTIMA | WTONECG, WTENV |
| `weight.cg_cases` (named loading scenarios, each tagged with the `analyses` it is run for) | Weight & Mass Properties page, Payload Cases tab — the **sole** editor (Step G3; Step D5; decision **G-3**) | **everything, through `sloads.cg_cases`**: FLTLOADS/SELECT/WINGINER/NETLOADS/BALLOADS take the `FLIGHT` set, LANDLOAD the three roled `GROUND` cases, weight_envelope the chart overlay |
| `weight.max_landing_weight_lb` / `.max_takeoff_weight_lb` (MLW / MTOW) | Weight & Mass Properties page, Weight / CG Envelope tab (decisions **G-4** / **G-14**) | LGFACTOR + LANDLOAD (`WR = MTOW/MLW`, `K0` from MLW); `select` (fin design weight, fuselage wing weight); the FAR 23 applicability gate |
| `weight.envelope` (useful-load envelope) | WTENV | FLTLOADS |
| `mass` (weight/CG + inertias) | WTONECG `refresh_mass`, derived on every persist of the Weight & Mass Properties page (`derived.py`; the M4-17a **Apply weight items** handler this row named until #386 was the retired front-end's) | FLTLOADS (weight/CG); SELECT (inertia); `configuration.cg_estimate` ("Weight DB" branch); the Payload Cases tab's landing seed — waterline only (**LANDLOAD itself reads the roled `GROUND` cases, not `mass`**) |
| `geometry.surfaces[<surface>]` | WINGGEOM | STRSPEED, AIRLOADS, AIRLOAD4, FLTLOADS, SELECT, ONENGOUT |
| `geometry.parametric` (`LayoutInput`: fuselage/wing/tail/gear) + `geometry.fuselage` (`FuselageOutline` station-area table, Step G1) | configuration (modern; no `.BAS`) — the one **Geometry** page | seeds WINGGEOM (`geometry.surfaces[wing]`); reads `weight.envelope`, `engine`; `fuselage` → Step G4 estimator |
| `speeds` (V_A/C/D, n, mach) | STRSPEED, MACHLIM | FLTLOADS, AILERON, FLAPLOAD |
| `aero_coeffs` (airplane-less-tail CL/CD/CM, cruise + flaps-down; **`clmax_clean`/`clmax_clean_neg`/`clmax_flap`** stall-speed source, M1-1b; + `fuselage_moment` Munk ΔM1, Step G4) | Aerodynamic Data page (`aero_coefficients` key, Step D4.1; formerly `FlightLoadsInput.configurations`) | FLTLOADS (polynomials + per-config `stall_cl` clamp); **STRSPEED / FLAPLOAD / ONENGOUT (CLmax → VS/VSF)** |
| `aero` (tau, spanwise) | TAU, AIRLOADS/AIRLOAD4 | SELECT, NETLOADS (and AIRLOADS↔SELECT iterate) |
| `envelope.vn / tail_balance` | FLTLOADS | SELECT, WINGINER |
| `weight.cg_cases[].loading` (the case's mass state, D-25 / note 63 D-63.1) | the Payload Cases group of the Weight & Mass Properties page — the loading editor inside the case's row (#290, D-63.9: aboard, fractions, ballast, the D-25a echo; *Add loading* enters the searched one as found), else derived by `mass_distribution.derive_case_loadings` | WINGINER, NETLOADS (`wing_mass_state` per wing case), `body_loads` (per fuselage condition), `balance` (per assembled case), the CONM2 overlay cards |
| `weight.items[].carriage` (PANEL / POINT / blank, note 63 D-63.3 and note 86 D-86.6) | Weight & Mass Properties page | `mass_distribution.carriage_of` — blank is spread on the wing and tail and a point on the fuselage. Read by `wing_parts` (WINGINER's panel and point lists, the balanced deck's wing set), `derived_fuselage_stations` and `mass_points.place_rows` |
| `weight.items[].usable_fuel` (fuel the engines can draw, wherever it sits; unusable fuel and oil is not — note 67 D-67.10, schema v73) | Weight & Mass Properties page | `mass_distribution.oew_items` — the operating empty weight (`EMPTY` + `MINIMUM` less usable fuel), read by `mass_cards.oew_fragment`, the OEW mass set the Beam Model page and `--export-target oew` write; the zero-fuel estimates, `fuel_basis` and the `minimum_fuel_in_zero_fuel_weight` guard (note 75 §5). No load reads it; orthogonal to `consumable` (a `MINIMUM` half-hour row is usable and not consumable) |
| `weight.items[].tank` and `geometry.tanks[]` (which tank a fuel row is in, and where the tank is — note 86 D-86.14, schema v87) | Weight & Mass Properties page; Geometry page | `fuel_tanks.weight_rows` — the row's `x` and `y`, read by everything that reads a position; `fuel_tanks.tank_strips` — the fuel along the tank, read by `half_span`, `derived_fuselage_stations` and `mass_points.place_rows`. `validation` states a refused tank, assumed ends, a blank capacity, a row the tank moves, and usable fuel in no tank |
| `envelope.critical` | SELECT | AIRLOADS, AIRLOAD4, WINGINER, TAILDIST |
| `envelope.critical.selected_case_ids` (opt-out GUI selection, Step D5) | Flight Envelope (V-n) page, Critical Loads tab (Step G3) | Results Review page (display filter only); Export page (fuselage/tail sbeam artifacts + case index only, Step D8.3 — structural calc modules keep reading `envelope.critical.conditions` unfiltered) |
| `loads.wing_inertia` | WINGINER | NETLOADS |
| `wing_mass` (the panel *shape*: density ratio, inboard rib, surface, the case list, `panel_weight_override_lb`) | Weight & Mass Properties page (the shape and the override, design note 71 D-71.8) and Wing Loads (the case list) | WINGINER, NETLOADS, `balance` — the mass itself is `weight.items` since note 63 |
| `landing` (LGFACTOR strut/tyre scalars + the gear-load-factor override) | LGFACTOR (N returned on `LoadFactorResult`, not stored — M2R-4) | LANDLOAD; reads the roled `GROUND` cases and both design weights from `weight` (G-3/G-4/G-14), `geometry.landing_gear` (gear), `geometry.wing` (area) |
| `engine[]` | direct input | ENGLOADS, ONENGOUT |
| `loads.wing_net` (net wing load) | NETLOADS | report/CSV export; **sbeam export bridge** (FORCE/MOMENT + stick model) |
| `fuselage_mass` (per-station fuselage weight) | direct input | body_loads |
| `loads.*` (per-module results, incl. body_loads' net fuselage shear/BM) | each component module | report/CSV export only |
| *(verification only)* | BALLOADS | reads FLTLOADS data; no pipeline output |

This table is the build order in disguise: a module is ready to implement once
everything in its "Read by"/owner chain exists. Note the non-DAG / off-pipeline
edges: **AIRLOADS↔SELECT** iterate (aero ⇄ critical); **ENGLOADS / TABLOADS** are
standalone; **BALLOADS** is a post-FLTLOADS verification utility (no output that
other modules consume).

**GUI page consolidation (Step G3).** The calc modules and slices above are
unchanged, but the *Develop V-n diagram* nav section now hosts several of them on
merged, tabbed pages (the `.BAS`→module map and slice ownership hold; only the page
that edits a slice moved):

| Merged page (nav step) | Display groups (sections of the one generic renderer since #270 — `st.tabs` in the retired `app/` front-end) | Folded calc modules (still registered/tested) |
|---|---|---|
| **Weight & Mass Properties** (`weight_mass`) | Weight · Estimation · Items (with the totals, component and checks tables, #386) · Envelope · CG Cases (with the Mass cases table) · Wing weight · Tail Mass — one flat page | `weight_estimate`, `weight_envelope` folded; `weight_onecg` is the step's named module |
| **Structural Speeds** (`structural_speeds`) | Design Speeds · Speed–Altitude Envelope | `mach_limit` folded |
| **Flight Envelope (V-n)** (`flight_envelope`) | V-n diagram · Critical Loads (SELECT) | `select` folded |

Folded modules are listed in `workflow.FOLDED_MODULES` (the wing_inertia precedent),
so the nav-drift guard stays green without a dedicated step each. See
`docs/90_record/00_completed_development.md` → Phase G, Step G3.

---

## Structured load-case IDs (Step D1)

Every delivered load case carries a stable `CaseRef` (`sloads/models.py`):
`case_id` (`"<component>-<seq>"`), `component`, `condition`, `cg`, `speed_kt`,
`altitude_ft`, `far_reference`. It replaces `report.py`'s old render-time,
per-module, unstable `LC{idx}`. Full design in `docs/30_future/
00_backlog.md` Step D1 (moved to `90_record/00_completed_development.md` once
shipped); summary for anyone adding a new module:

- **Six component prefixes, no more.** `wing` → `W`, `htail` → `HT`,
  `vtail` → `VT`, `fuselage` → `F`, `engine_mount` → `EM`,
  `landing_gear` → `LG` (`sloads/case_ids.py::COMPONENT_PREFIX`).
  Control surfaces fold into their host structural component (aileron/flap/
  wing-tab → `W`; htail/vtail-tab → `HT`/`VT`); the surface identity lives in
  `CaseRef.condition`, not a separate prefix.
- **Assign once, in the minting module's own fixed emission order**, using a
  fresh `case_ids.CaseIdAllocator()` per build call — never a shared/global
  counter. Downstream modules that consume an already-identified result (e.g.
  TAILDIST/body_loads reading SELECT's `CriticalCondition`s) **copy** the
  `case_ref`, they never re-mint.
- **One ID per physical condition (M4-2).** Where two modules deliver the same
  case — SELECT names the governing wing point, WINGINER/NETLOADS distribute it
  spanwise — they carry the *same* `case_id`: `wing_inertia.wing_case_ref`
  returns SELECT's ref when the condition matches by name, and the case index's
  dedupe-by-`case_id` collapses the two deliverables to one row. **A project states no flight
  condition for a wing case** (design note 92 D-92.7, #534): an entry in
  `wing_mass.cases[]` is a name (`WingCaseEntry`), and
  `wing_inertia.resolve_wing_cases` builds the case at SELECT's V-n point, so
  the wing files, the balanced deck and SELECT compute one `case_id` at one
  condition. A name SELECT did not pick is refused. A caller that hands the
  wing builds a resolved case with a speed of its own (`cases=`; the Appendix A
  gates) gets that speed on the `CaseRef`, since it is what the loads were
  computed at (user decision 2026-08-13); `case_id`, CG, altitude and the FAR
  reference stay SELECT's. Guards: `tests/test_wing_case_derivation.py`. The wing `seq`
  is a property of the **condition**, from `case_ids.WING_SLOTS`
  (PHAA 1, PLAA 2, PMAA 3, NMAA 4, ACRL 5, TORS 6; NHAA 7, NLAA 8, PNZ 9,
  NNZ 10 since design note 62 D-62.3), not of its position in any
  list — so a missing pick, or an **empty** slot (note 62 D-62.2: no eligible
  point, or a load-factor-extreme point another slot already delivers), leaves
  a gap instead of renumbering its neighbours,
  and the strings that `selected_case_ids` and already-exported decks reference
  do not float.
- **Band disjoint allocators that share a prefix.** Two independent counters
  over the *same* numeric range collide outright (verified in a smoke run:
  `select_wing`'s own `W-02` and WINGINER's `W-02` briefly meant two different
  cases before this was caught). `case_ids.py` reserves: `W-01..19` the fixed
  `WING_SLOTS` conditions (SELECT **and** the WINGINER/NETLOADS results derived
  from them — the same case, the same id), `W-20..25` a hand-authored
  wing case outside `WING_SLOTS`, `W-26..29` the critical flaps-down wing conditions
  (`FLAPS_DOWN_SLOTS`), `W-30..39`, `HT-60..79` and `F-30..49` substitutes (the
  upper half of each power-on), `HT-16..19` the flaps-extended conditions' substitutes, `W-50..59` AILERON, `W-60..69` FLAPLOAD, `W-70..75` a
  wing-hosted tab, `W-76..79` the flaps-down wing conditions' substitutes (`W-80..99` are reserved by design note 85); `VT-30..49` ONENGOUT (23.367 — a different case from
  SELECT's v-tail picks, so its own band rather than SELECT's counter);
  `HT-50..59`/`VT-50..99` for TABLOADS' htail/vtail-hosted tabs. Each band's
  top edge is `case_ids.BAND_LAST`, and every id is minted through it (the
  allocator or `band_case_id`), so a band that fills is refused by name rather
  than spilling into the next band's ids (#366). A new module minting
  into an existing prefix must claim its own band here, and
  `tests/test_case_ids.py` is the drift guard.
- **`WingMassInput.cases` filters SELECT's wing conditions (M4-2, note 63 D-63.7, note 92 D-92.7).**
  `wing_inertia.resolve_wing_cases` builds one case per `envelope.critical`
  wing condition when the list is empty, and one per entered name when it is
  not, each at the condition's own V-n point; the power-on twin and the
  substitute of an entered slot follow it. An `ACRL` case
  is completed by `rolling.complete_rolling_case` (design
  note 52, #306): its air point is condition A at the pick's weight, altitude,
  CG and configuration (D-52.10) and its unbalanced rolling moment
  `−(1 − p/100)` of condition A's root bending (D-52.2); an entered couple wins.
  It is the one resolver for every reader of the couple (**#315**): the wing
  chain, the balanced deck (`balance/air.unbalanced_rolling_moment`) and the
  `wing_variants` table, whose rows SELECT ranks and publishes from — so the
  couple and air point SELECT, report §3.3 and the Wing Loads caption state
  are the ones flown. `rolling.entered_rolling_case` names the entered case; an
  entered couple is published labelled *entered*, with condition A's
  derivation beside it for comparison.
  `TORS`'s air load carries `Δcm = −0.01·δ` over the aileron when
  `aileron_loads.inboard_y_in`/`outboard_y_in` are entered (D-52.5), and is the
  printed run when they are blank. FLTLOADS's `AC ROLL` factor is
  `(100 + p)/200 · n₁` with `p` = `constants.other_side_percent` (75 %, Amdt
  23-48; acrobatic refused).
- **A `ConditionResult` carries at most one `CaseRef`.** Where a module packs
  several sub-cases into one result, each is split into its own result: since
  design note 66 the four 23.371(b) gyro sign combinations are four conditions
  with four consecutive `EM-` ids minted in calc (`engine.split_gyro`), and no
  id text is built at render time (the a/b/c/d suffix retired).
- **Not persisted for transient results.** `ConditionResult`/`GearReactionCase`
  are never written to `project.json` (they're recomputed every run), so their
  `case_ref` has no `io.py` round-trip; only the *persisted* result slices
  (`EnvelopeResult.vn`/`.critical`, `LoadsResult.*`) serialize it.

---

## Status summary

| Phase | Modules | Done | Remaining |
|-------|---------|------|-----------|
| 0 Restructure | engine → package | ✅ done (engloads → sloads, Project model, io/registry, app/) | 0 |
| 1 Mass | WTESTIMA, WTONECG, WTENV | 3 (WTESTIMA, WTONECG, WTENV) | 0 |
| 2 Geometry/Speeds | WINGGEOM, STRSPEED, MACHLIM | 3 (WINGGEOM, STRSPEED, MACHLIM) | 0 |
| 3 Aero/Envelope | TAU\*, AIRLOADS, AIRLOAD4, FLTLOADS, SELECT, BALLOADS† | 6 (all) | 0 |
| 4 Component loads | WINGINER, NETLOADS, AILERON, FLAPLOAD, TABLOADS, TAILDIST, ENGLOADS, ONENGOUT, LGFACTOR, LANDLOAD | 10 (all) | 0 |
| **Total** | **22** | **22** | **0** |

Counts reference 1's 22 Appendix-C programs only; the modern additions with no
`.BAS` — **configuration**, **body_loads**, **tail_span** and **balance**, each
sectioned above — are not counted here. The FAA
User's Guide exposes **20**
of these as menu modules — the two it omits are:
\* **TAU** (`TAU.EXE`/`TAU.BAS`), the lift-curve-slope helper folded into
`airloads.py`; and
† **BALLOADS** (`BALLOADS.BAS`), the post-FLTLOADS balanced-tail-load verification
utility (off-pipeline; ported in Step C11, reusing SELECT's balance routine). The
pipeline balancing calc lives in FLTLOADS and is refined rationally in SELECT.

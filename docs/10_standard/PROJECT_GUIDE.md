# sloads — Project Guide

A development plan to replicate the **FAR 23 LOADS** computer-aided engineering
suite (Aero Science Software, Standard v3.0 / Professional v1.0 — Hal C.
McMaster) as a modern **Streamlit** application, with a single **JSON project
file** for input and **per-module CSV** load-case output.

The suite is **22 GW/QBasic programs** (reference 1, Appendix C) that together
compute the FAR Part 23 Subpart C structural loads for an airplane under 12,500
lb. **All 22 are ported today** (through Phase-C Step C11) plus four modern
modules (`configuration`, `body_loads`, `tail_span`, `balance` — the last two
carrying the mission's distributed-empennage and assembled-airplane work); the
live backlog is deferred refinements and open
decisions, in [`../30_future/00_backlog.md`](../30_future/00_backlog.md). This
guide covers the architecture and the dependency order that grew the original
`engloads/` engine-mount port into the present suite. The project is being grown
beyond a faithful ≤12,500 lb replication into an **initial-concept
distributed-loads tool** (Phase C) — see
[`../30_future/01_concept_loads_plan.md`](../30_future/01_concept_loads_plan.md).

### Source documents (two — both in the repo, keep them distinct)

- **Reference 1** — McMaster, *"FAR23 LOADS"* (Aero Science Software, Std v3.0 /
  Pro v1.0); file `FAR23Loads_Code.pdf` (371 pp). The theoretical development and
  the equation + validation oracle: 20 chapters, **Appendix A** (6-place GA loads
  report, p131), **Appendix B** (10-place twin, p251), **Appendix C** `.BAS`
  source for all **22 programs** (p373). Its chapter numbering is what
  `PROGRAM_SPEC.md` cites as "Ch N".
- **User's Guide** — *DOT/FAA/AR-96/46* (UDRI / Miedlar, March 1997;
  `FAR23Loads_UserGuide.pdf`): the operational guide for a later FAA repackaging. Its
  **Table 2.2** is the authoritative module input→output map (the basis for the
  data flow in §3 and the ownership table in `PROGRAM_SPEC.md`), it lists the FAR
  regs per module, and it defines the two sample airplanes. Regs through
  Amendment 42.

> **Two counts, both correct.** Reference 1 Appendix C ships **22 programs**; the
> FAA User's Guide exposes **20** of them as menu modules. The two off-menu ones
> are real utilities: **`TAU.BAS`** (lift-curve-slope helper → folds into the
> airloads module) and **`BALLOADS.BAS`** (a post-FLTLOADS verification tool for
> the balanced-tail-load centers of pressure — *not* a pipeline stage). The
> pipeline balancing tail load is computed in **FLTLOADS** (approximate CP) and
> refined rationally in **SELECT**; **TAILDIST** does the chordwise distribution.

---

## 1. Decisions taken (the basis for this plan)

These were chosen up front; the rest of the document follows from them.

| # | Decision | Choice | Consequence |
|---|----------|--------|-------------|
| 1 | **App architecture** | **Hybrid** — one shared pure-calc package + a multi-page Streamlit UI, with every module *also* runnable standalone from JSON/CLI. | `engloads` is refactored into a package module (`sloads.engine`); the GUI becomes one page among many. |
| 2 | **Data model** | **One unified project JSON in, per-module CSV out.** A single reloadable `project.json` carries all inputs; each module emits its own load-case CSV. | One shared schema (`sloads.models.Project`); each module reads the slice it needs and appends results. |
| 3 | **Math fidelity** | **Modernize the math** (`math.pi`, accurate constants, clean equations). | The manual's printed figures become **tolerance-based** regression checks, *not* exact oracles. See §6 — this changes how `engloads` is validated today. |
| 4 | **Scope** | **Full-suite roadmap** — spec all 22 programs now, build in dependency order. | This guide + `PROGRAM_SPEC.md` cover every program; implementation is phased (§7). |

### Decision 3 — the escape hatch

The math is modernized (`math.pi`, clean equations), so the manual's Appendix A/B
figures are tolerance-based regression oracles (±0.1%), not exact. If exact manual
reproduction is ever required for certification traceability, it is a one-line
constant change per module plus tightening the tolerances — so constants stay
centralized in `constants.py` (§4) to preserve that escape hatch. (The Phase-0
relaxation that switched `PI = 3.1416` → `math.pi` is recorded in
[`../90_record/00_completed_development.md`](../90_record/00_completed_development.md).)

---

## 2. What the suite does (program inventory)

22 programs (20 FAA menu modules + the `TAU` and `BALLOADS` utilities), grouped by role. "Status" marks the porting phase; all 22 are now done.

### Mass properties
| Program | Purpose | Status |
|---------|---------|--------|
| `WTESTIMA` | Estimate empty, max take-off and component weights | **done** (Phase 1) |
| `WTENV` | Envelope of weight & CG over the full range of loadings | **done** (Phase 2) |
| `WTONECG` | CG and inertia for one particular loading | **done** (Phase 1; persisted `mass` slice C6) |

### Geometry & speeds
| Program | Purpose | Status |
|---------|---------|--------|
| `WINGGEOM` | Aerodynamic & control-surface geometry (wing, tails, ailerons, flaps, tabs, rudder, elevator) | **done** (Phase 2) |
| `STRSPEED` | FAR minimum design speeds + chosen design speeds & maneuver load factors | **done** (Phase 2) |
| `MACHLIM` | Mach limit lines | **done** (Phase 2) |

### Aerodynamic coefficients
| Program | Purpose | Status |
|---------|---------|--------|
| `AIRLOADS` | Spanwise aero coefficients (airplane-less-tail) & spanwise airloads | **done** (C1 spanwise; C3 load distribution) |
| `AIRLOAD4` | As AIRLOADS, for sweepback and high-Mach airloads | **done** (C7, swept branch in `airloads.py`) |
| `TAU` (helper) | Lift-curve-slope correction factor; `TAU.EXE`, folds into airloads | **done** (C1, in `airloads.py`) |

### Flight envelope & load selection
| Program | Purpose | Status |
|---------|---------|--------|
| `FLTLOADS` | V-n (flight envelope) diagram data **+ balancing tail loads** (approx CP) | **done** (C2 cruise; C6 flapped corner set) |
| `SELECT` | Search/compute critical flight loads — wing, rational horizontal & vertical tail, fuselage | **done** (C6) |
| `BALLOADS` (utility) | Verify rational balanced-tail-load CP; `BALLOADS.BAS`, off-pipeline | **done** (C11; reuses SELECT's balance routine) |

### Component loads
| Program | Purpose | Status |
|---------|---------|--------|
| `WINGINER` | Wing inertia loads | **done** (C3) |
| `NETLOADS` | Net wing loads (airload + inertia) | **done** (C3) |
| `ENGLOADS` | Engine mount loads | **done** ✅ (Phase 0) |
| `TAILDIST` | Chordwise load distribution (tail) | **done** (C7) |
| `AILERON` | Aileron loads | **done** (C8) |
| `FLAPLOAD` | Flap loads | **done** (C8) |
| `TABLOADS` | Tab loads | **done** (C8) |
| `ONENGOUT` | One-engine-out loads (multi-engine turboprop) | ✅ done (C9) |
| `LGFACTOR` | Estimate landing load factor | ✅ done (C10) |
| `LANDLOAD` | Landing loads | ✅ done (C10) |

> **Modern modules (no `.BAS`):** `configuration` (the unified **Geometry**
> page, Step G1) **done** (C5); `body_loads` (Ref 1 Ch 15 net fuselage
> distribution) **done** (C6); `tail_span` (spanwise empennage loads incl. the
> suite's first hinge moment, plan 09) **done** (steps 7–9); `balance` (balanced
> free-free airplane cases, flight and ground — the mission's primary
> deliverable, plans 11/13/18) **done** (steps B2–B8a, step 10 piece 3). None
> counts against the 22-program total; each has its own `PROGRAM_SPEC.md`
> section.

Per-module FAR references, inputs, outputs, dependencies and validation examples
are in [`PROGRAM_SPEC.md`](PROGRAM_SPEC.md).

---

## 3. Data flow (why this is a pipeline, not 22 islands)

The original passes data between programs as `.INP` (input) and `.OUT` (output)
files — e.g. `WTESTIMA.OUT` feeds downstream programs; `WINGGEOM` emits a `.OUT`
per surface that the load programs consume. That handoff graph is the backbone we
preserve, just with one JSON project file instead of dozens of `.INP/.OUT` pairs.

Redrawn from **User's Guide Table 2.2** (WTONECG and WTENV are parallel siblings
off WTESTIMA; AIRLOADS⇄SELECT iterate; FLTLOADS computes balancing tail loads with
approximate CP, SELECT refines them rationally; `BALLOADS` is an off-pipeline
verification side-tool):

```
   WTESTIMA ──┬──► WTONECG ──► (weight/CG) ──► FLTLOADS, LANDLOAD
              └──► WTENV ─────────────────────► FLTLOADS
                       WTONECG ── (inertia) ──► SELECT, ONENGOUT

   WINGGEOM ──► STRSPEED ──► MACHLIM
        │          └────────► AILERON, FLAPLOAD
        │
        ▼
   AIRLOADS ⇄ SELECT          FLTLOADS ──► SELECT, WINGINER ··► BALLOADS (verify)
   AIRLOAD4   │  ▲                │
        │     ▼  └── SELECT ──────┘
        └──► NETLOADS ◄── WINGINER

   SELECT ──► TAILDIST              LGFACTOR ──► LANDLOAD
   ENGLOADS ✅ (standalone)         TABLOADS (standalone)
```

Component-load deliverables: WINGINER ✅, NETLOADS ✅, AILERON ✅, FLAPLOAD ✅,
TABLOADS ✅, TAILDIST ✅, ENGLOADS ✅, ONENGOUT ✅, LGFACTOR ✅, LANDLOAD ✅.

Implication for the data model: upstream results (weights, CG, inertia, geometry,
design speeds, critical V-n points) are **shared fields** that many downstream
modules read. They belong in the project schema, written once and consumed many
times — not recomputed per module.

---

## 4. Repository structure (as built)

> **The authoritative package layout** (CLAUDE.md points here). Refreshed
> 2026-08-15 from the shipped tree — review finding **R6-D5**, which found it
> missing every single-source owner added since the restructure — and **guarded**:
> `tests/test_package_layout.py` asserts the `sloads/` half of this tree is
> exactly the package on disk, in both directions, so a new module cannot ship
> unlisted and a listed file cannot vanish. The `.BAS` → module-name map is in
> [`PROGRAM_SPEC.md`](PROGRAM_SPEC.md). This section used to hold the *proposed*
> restructure layout instead, under which some names landed differently
> (`geometry.py` → `wing_geometry.py`, `speeds.py` → `structural_speeds.py` +
> `mach_limit.py`); the restructure itself is recorded in
> [`../90_record/00_completed_development.md`](../90_record/00_completed_development.md).

```
FAR23LOADS/
├── sloads/                       # the shared, pure-calc package — no I/O in calc code
│   ├── constants.py              # ONE home for g, pi, unit factors, atmosphere (Decision 3)
│   ├── units.py                  # Imperial<->SI boundary conversion + deliverable_units (the unit-channel SSOT)
│   ├── basic.py                  # ONE home for GW-BASIC numeric semantics: `INT()` floors where Python's `int()` truncates (CR-B-3)
│   ├── convergence.py            # THE iterative-solver outcome vocabulary: converged / clamped / failed, and the refusal an exhausted loop raises (#33)
│   ├── models/                   # the Project schema, split from models.py at M3-1
│   │   ├── enums.py              # schema enumerations (categories, kinds, tail types)
│   │   ├── inputs.py             # per-module input dataclasses
│   │   ├── project.py            # the Project aggregate root + SCHEMA_VERSION
│   │   ├── report.py             # ReportSpec + REPORT_SCHEMA_VERSION: one report issue's metadata, not a Project slice (note 44, OR-17)
│   │   └── results.py            # result dataclasses (ConditionResult/LoadValue, per-module results)
│   ├── io.py                     # the only dataclass<->JSON mapping; project.json + load-case CSV
│   ├── migrations.py             # the schema gate: a file a release wrote is read through the hop chain, any other refused
│   ├── project_schema.py         # the project file's JSON Schema, generated from the model for outside tools (note 82)
│   ├── registry.py               # module registry: name -> run(project) -> ModuleResult; run_all_modules
│   ├── resolution.py             # one resolution of the V-n matrix and the critical set per build: resolution_scope / resolved; refuses a project edited inside a scope (#452)
│   ├── _version.py               # THE version literal: pyproject reads it via attr:, the report stamps it (guard: tests/test_version_owner.py)
│   ├── _urls.py                  # THE repository and book URLs: the GUI's User guide link and the book's site_url read them (guard: tests/test_book.py)
│   ├── spec_names.py             # registry name -> PROGRAM_SPEC heading (+ the non-module allowlist), guarded (R6-D6)
│   ├── field_registry.py         # THE input-field registry: path │ slice │ page │ origin │ quantity │ owner │ supplied │ zero (note 32, OG-14/G5; note 93: what a zero means, and `zero_refusals()` for the deliveries); tier_of() classifies every path suite/extension/JSON-only for the GUI (#266, note 57 D-57.2)
│   ├── input_statements.py       # what a project leaves out, stated once (#538): an optional section it lacks, a wing table with no point; the warnings, the deck header and the case index print its sentences; and the wing conditions an entered `wing_mass.cases` leaves out of the wing files (#529)
│   ├── workflow.py               # THE nav SSOT: ordered Start→Develop V-n→Flight loads→Other loads→Landing→Load-case plotting→Export step graph (GUI nav + dashboard; Step G2)
│   ├── load_keys.py              # canonical LoadValue.key constants for the load-case schema (M4-9)
│   ├── case_ids.py               # structured load-case / subcase / deck LOAD id allocation (D1, M4-2)
│   ├── assessment.py             # a stated flight case through the released chain: `sloads assess` (design note 92 D-92.8)
│   ├── csv_text.py               # THE delivered CSV's line terminator and its two writer constructions (#242)
│   ├── load_types.py             # THE load type register: every analysis case type sloads calculates, its regulation and its factor (note 90, #497)
│   ├── safety_factors.py         # THE governing safety-factor table: a view of the load type register, plus the project's overrides (note 90)
│   ├── power.py                  # THE power state of a flight case: `-P` labels, `power_cases`, the P-14 rated thrust along the thrust line (note 21 §10, #226)
│   ├── cross_check.py            # THE override cross-check: when a typed value and its owner disagree (`CROSS_CHECK_REL`), and printing an exact-equality drift apart (#243)
│   ├── picks.py                  # THE platform-stable keyed pick (`extreme`): ties go first-in-order, no built-in keyed max/min in the package (CONVENTIONS §7)
│   ├── cg_cases.py               # the one resolver for weight/CG cases and the two design weights (step 10 piece 2)
│   ├── mass_distribution.py      # MASS SSOT: weight.items -> per-component station inertia (B1/B-2)
│   ├── methods.py                # the methods by name: the list the generated method map (20_theory/METHODS.md) is collected from (note 91)
│   ├── mass_points.py            # where each mass is: weight rows -> the placed masses the balanced cases and the LRA mass deck both read (note 86)
│   ├── airplane_inertia.py       # THE pitch and yaw inertia of a payload case for SELECT and the engine-out march, or the rod basis (note 86 D-86.9, #487)
│   ├── wing_panel.py             # WINGINER's panel mass shape, below the modules so mass_points can read it (note 86 D-86.2)
│   ├── fuel_tanks.py             # where a fuel tank is and how fuel lies in it; `weight_rows`, the one read of a row's position (note 86 D-86.14)
│   ├── fuselage_panel.py         # a fuselage structure row as strips along the body outline (note 86 D-86.6)
│   ├── derived_geometry.py       # single-source geometry derivations (wing/fuselage/carry-through; M2-6)
│   ├── derived.py                # derived slices (`Project.mass` from `weight.items`) and their one refresher (#62)
│   ├── selectors.py              # selector names (surface / CG case / coefficient set): seeds, uniqueness, `keyed` lookups (#63)
│   ├── tail_geometry.py          # the empennage planform the spanwise strip integrator runs on (plan 09 T1)
│   ├── feasibility.py            # THE balance-feasibility check: elevator/stabiliser authority, tail and fin stall (note 73)
│   ├── joints.py                 # THE joint register: where two components meet -- owned location, stated arm, DOF set, basis (note 54 D-54.5)
│   ├── aero_curves.py            # airplane-less-tail aero-coefficient curves + their closure checks (M4-5)
│   ├── vn_diagram.py             # pure V-n diagram geometry: stall/manoeuvre/gust polylines (Phase E3)
│   ├── fuselage_moment.py        # pure Munk slender-body fuselage dCm/dα estimator (off-by-default; Step G4) + the Munk-couple single owner (L-7.7)
│   ├── lateral_body_aero.py      # DATCOM 5.2.1.1/5.2.3.1 wing-body Cy_β/Cn_β in sideslip, oracle-locked to Digital DATCOM (L-7)
│   ├── atmosphere.py             # air viscosity + Reynolds number on the suite's standard atmosphere (L-7.13)
│   ├── rigid_body.py             # the rigid-body d'Alembert relief field — single owner of the closure (L-2)
│   ├── gear_loads.py             # the landing gear as a free body: contact patch in, reference point out (step 10 piece 3)
│   ├── frames.py                 # the two frames a ground load is stated in, their words, and the rotation between them (note 38 GF-6/GF-7)
│   ├── applicability.py          # pure FAR 23 applicability detection (Exceedance list; Phase E1)
│   ├── basis.py                  # the Part 25 rows sloads builds and the basis statement every deliverable carries (design note 80)
│   ├── validation.py             # pure input-consistency predicates (ConsistencyWarning list; Phase E3)
│   ├── fleet.py                  # the fleet comparison's owner: the bundled reference fleet, the subject's priority chain, and the placement (FleetStats; Phase E4 + #268)
│   ├── data/reference_aircraft.csv  # 29 nominal published specs — reference only, never a FAR input (moved out of app/ at #268)
│   ├── report/                   # rendering + the controlled issue document (Step G8)
│   │   ├── render.py             # shared text/CSV tables + the limit→ultimate boundary (was report.py)
│   │   ├── methods.py            # the ONE methods & limitations statement (+ CSV `#` / BDF `$` wrappers)
│   │   ├── coverage.py           # FAR 23 Subpart C coverage matrix (covered / n-a / not analysed / out of scope)
│   │   ├── content.py            # THE content model: Section/Table/Figure/PlotData + the plot data the document and the GUI draw from — no LaTeX (the summary document it also built retired at #270)
│   │   ├── front_sections.py     # THE cross-cutting sections the report prints as front matter (axes, SF table, FAR coverage, bundle manifest) + the audit of what the retired one left (#278, note 60 D-60.8/D-60.10)
│   │   ├── fleet_figures.py      # the six fleet scatters as PlotData — beside the step catalogue, not in it (#268)
│   │   ├── tables.py            # the deliverable tables that are not decks: case index, governing SF table, gear report, export-scope filter (note 56 D-56.1, moved out of export/)
│   │   ├── applied.py            # THE applied load set (OR-141): one row shape for all six components, the station numbering, the side-of-body internal loads (note 56 D-56.1, moved out of export/sbeam_bridge.py, which ceased to exist)
│   │   ├── lumping.py            # what summing the applied set onto the beam's grids costs the distribution: the two internal-load curves and their gap (note 56 D-56.10)
│   │   ├── conventions_tex.py    # the report's "Axes and sign conventions" section, from CONVENTIONS.md's owners
│   │   ├── latex.py              # THE table/figure/section emitters + the shared preamble; oracle_latex.py assembles the document around them
│   │   ├── figures.py            # THE figure catalogue: one row per figure family — its page, its pre-run/post-run Stage, its producer (note 60, D-60.1/D-60.4)
│   │   ├── plots_tex.py          # the LaTeX renderer of a PlotData: pgfplots/TikZ. Peer of app_shell/plots.py over one producer set (note 60, D-60.1)
│   │   ├── planform_tex.py       # the oracle report's §2.1 planform figures: surface + control surfaces, TikZ on equal axes (note 44, OR-45)
│   │   ├── fingerprint.py        # the oracle report's provenance: anchors + the versioned fingerprint over the oracle-consumed projection (note 44, OR-21)
│   │   ├── oracle_content.py     # the oracle technical report's content model: the derived section set and its four states (note 44, OR-2/OR-32)
│   │   ├── oracle_latex.py       # the oracle report's furniture — title page, classification footer, DRAFT overlay — borrowing latex.py's emitters
│   │   ├── oracle_package.py     # THE issue package's member list + its SUMMARY_REPORT §4.7 manifest (note 44, OR-22/OR-35)
│   │   ├── package_data.py       # THE issue package's `data/`: which files it carries, from which owner, with the header that makes each self-describing (#245)
│   │   └── oracle_sections.py    # the oracle report's analysis sections: one builder per step key, reading ModuleResult values only (note 44, OR-8)
│   ├── export/                   # output bridges to external tools (renderers, NOT registered modules)
│   │   ├── bands.py              # THE GID/EID/SID band registry: one owner per id run, disjointness proved by test
│   │   ├── coordinates.py        # SLOADS axes -> sbeam CID 0 map + the reflection operator (single edit-point)
│   │   ├── deck_format.py        # THE deck-writing primitives: card number format, dust snapping, `$` comment wrapping, the `$`-block stamp, placeholder section properties (CH-4)
│   │   ├── mass_cards.py         # CONM2/MASSSET mass model, as MSC mass combinations (C1–C5, note 81): a GRID at each item's own CG, unconnected by design, read by GPWG not by a solve (note 56 D-56.6); and the OEW set alone, no payload and no fuel (note 67 D-67.9)
│   │   ├── balanced_deck.py      # the assembled full-span free-free set — an internal producer since note 56 D-56.8: the un-aggregated reference resultant the beam deck's transfer is gated against (B5)
│   │   ├── lra_model.py          # the LRA beam model — the third deliverable (step 12): skeleton + transferred balanced cases
│   │   ├── lra_mass.py           # the distributed mass as CONM2 on the LRA model's own grids: OEW base, one MASSSET per payload case (note 86)
│   │   ├── lra_import.py         # loads onto an imported GRID/CBAR beam model, mapped by the $ SLOADS-NODE contract
│   │   ├── deliverables.py       # THE delivered file names, one per artifact, for the CLI and the Beam Model page alike (note 67 D-67.8)
│   │   ├── equilibrium.py        # deck-derived force/moment resultants: the export-boundary closure gate
│   │   ├── roundtrip.py          # hand a deck to the real sbeam and read back what it says (step 2; test-only use). The stick-model wrapper retired with the last elementless deck (note 56 D-56.8)
│   │   ├── report_package.py     # ⚠ impure: writes the oracle report's issue package to disk and discovers existing ones (note 44, OR-22/OR-29)
│   │   ├── directory_dialog.py   # ⚠ impure: the OS folder chooser, by subprocess — where a report package is written (note 44, OR-29)
│   │   └── pdf.py                # ⚠ the ONE impure export helper: TeX engine discovery + subprocess compile (G8.6)
│   └── modules/                  # one file per suite program + the modern additions; each self-registers on import
│       ├── configuration.py      # Geometry (modern; no .BAS) -> Project.geometry.{parametric,empennage,landing_gear} (G1/G6/G6b)
│       ├── weight_estimate.py    # WTESTIMA
│       ├── weight_envelope.py    # WTENV
│       ├── weight_onecg.py       # WTONECG
│       ├── wing_geometry.py      # WINGGEOM
│       ├── structural_speeds.py  # STRSPEED
│       ├── mach_limit.py         # MACHLIM
│       ├── airloads.py           # AIRLOADS / AIRLOAD4 (+ the TAU helper, folded)
│       ├── flight_envelope.py    # FLTLOADS (V-n + balancing tail loads)
│       ├── select.py             # SELECT
│       ├── balloads.py           # BALLOADS (off-pipeline verification; reuses select)
│       ├── wing_inertia.py       # WINGINER
│       ├── net_loads.py          # NETLOADS
│       ├── wing_variants.py      # slot x mass-state variants, the net-governing run (note 63 D-63.7)
│       ├── rolling.py            # FAR 23.349 owners: condition A air, derived UNB, TORS Δcm (note 52)
│       ├── body_loads.py         # net fuselage loads — the body analogue of NETLOADS (modern; Ch 15)
│       ├── aileron.py            # AILERON
│       ├── flap.py               # FLAPLOAD
│       ├── tab.py                # TABLOADS
│       ├── taildist.py           # TAILDIST (chordwise)
│       ├── tail_span.py          # spanwise empennage loads incl. the hinge moment (modern; plan 09)
│       ├── _vtail.py             # shared vertical-tail aero helpers (rational v-tail loads)
│       ├── engine.py             # ENGLOADS
│       ├── one_engine_out.py     # ONENGOUT
│       ├── landing.py            # LGFACTOR + LANDLOAD
│       └── balance/              # balanced free-free airplane cases, flight + ground (modern; plans 11/13/18)
│           ├── constants.py      # which conditions assemble, the residual acceptances, the stated notes
│           ├── lateral.py        # the wing-body sideslip terms a lateral case carries (L-7); owner of `body-aero`
│           ├── skipped.py        # the F-C7 record: what the assembled deliverable does not cover
│           ├── engine_cases.py   # the engine-mount family: scaled flight case + the engine's own loads (note 66)
│           ├── engine_out_cases.py # the one-engine-out fin: ONENGOUT's peak on a 1 g parent + the engine pair (note 66)
│           ├── applied.py        # the applied sets — wing, body, axial, hub thrust, the two tail distributions
│           ├── queries.py        # what a case IS: handedness, the residual-gate family, lateral/ground/powered
│           ├── closure.py        # resultants, and the six-DOF closure that leaves the case free-free
│           ├── air.py            # assembly of one flight case, its handed twin, and the case set
│           └── ground.py         # the ground families (G-1, G-6, G-7/G-7a, G-8)
├── app_shell/                    # the app-layer shell — ONE owner, everything a GUI needs that is not a page (note 32, OG-B)
│   ├── components.py             # page scaffold, unit-input boundary, page links, applicability banner
│   ├── project_state.py          # the project in session state + the unsaved-changes / discard guard
│   ├── sidebar.py                # the global sidebar: units toggle, project Open/Save/upload, About
│   ├── project_editor.py         # the Project JSON Editor page body (note 57, D-57.3)
│   ├── nav.py                    # which page a step key is in the running GUI — links resolve to a page, not a path (OG-F)
│   ├── limit_csv.py              # the analysis pages' LIMIT station tables (pure, no Streamlit)
│   ├── folder_picker.py          # the folder a page writes into: OS dialog first, in-app browser as fallback, one state key per page (note 67 D-67.7)
│   ├── fleet_view.py             # the fleet comparison's readout, tabs and fleet table — one rendering (#268)
│   └── plots.py                  # the SCREEN renderer of a PlotData: Plotly. Decides how a line looks and nothing else — no project, no calc (note 60, D-60.1)
├── oracle_app/                   # THE GUI — the original suite's fields first, sloads' own marked (note 32 OG-D/OG-E, note 57 D-57.1/D-57.2)
│   ├── Oracle.py                 # entry point: the ONE set_page_config + nav from workflow.gui_pages()
│   ├── form.py                   # ONE generic input renderer for all 14 pages, built from sloads.field_registry
│   ├── results.py                # ONE generic results renderer: workflow.step_modules → the report/io owners (OG-E)
│   ├── figures.py                # ONE generic figure block: sloads.report.figures → app_shell.plots, pre-run under the form, post-run under the results (#267)
│   ├── fleet.py                  # ✦ Aircraft Comparison — a marked extension page, on the navigation only, never an oracle step (#268)
│   └── labels.py                 # the spelling table both renderers head their blocks with
├── cli.py                        # `python cli.py engine project.json -o out.csv`; `--export-sbeam --export-target <t>` (every deliverable, incl. `balanced`/`mass`); `--report out.tex|out.pdf`; `assess project.json set.json -o folder` (note 92)
├── oracle.py                     # `sloads-oracle` — launches oracle_app/Oracle.py under Streamlit (OG-11)
├── tests/                        # pytest; each file also has a zero-dependency __main__ self-runner
│   ├── test_<module>.py          # one per module — Appendix A/B oracles, else a stated closure gate
│   ├── imperial_baseline.py      # renders every deliverable channel of every example (M4-20)
│   └── fixtures_imperial/        #   ...digested and frozen: the D-21 "Imperial is unchanged" guard
├── examples/
│   ├── ga6_normal.project.json   # Appendix A — 6-place GA single (category N); the oracle fixture
│   ├── baron_58.project.json     # light twin (category N); the twin closure lock
│   ├── atr42_300.project.json    # ATR 42-300 turboprop twin, sized by sconfig (concept mode, category C, Part 25 supplement on)
│   ├── atr42_300.sources.md      # its data-sources register (published values cited, sized and estimated values tagged)
│   ├── concept_heavy.project.json     # 18,000 lb concept commuter twin (concept mode, category C)
│   └── concept_regional_jet.project.json  # concept regional jet — the T-tail / lateral fixture
│   # (cessna_210 and dhc8_dash8 retired to unmaintained parking at #264,
│   #  2026-09-11 — recoverable from history at the v0.8.2 tag)
│   # (a dedicated Appendix B twin_turboprop.project.json is still a backlog item;
│   #  the engine module's Appendix-B turboprop case is currently inline in
│   #  tests/test_engine.py)
├── schema/
│   └── project.schema.json       # generated from sloads/project_schema.py — never hand-edited
├── docs/                         # organised by type — see docs/00_INDEX.md
│   ├── 00_INDEX.md
│   ├── 10_standard/              # PROJECT_GUIDE.md (this file), PROGRAM_SPEC.md, process guides
│   ├── 20_theory/               # equation sources (the reference/ PDFs) + per-module citations
│   ├── 25_notes/                # every design note & plan, whatever its status
│   ├── 30_future/               # 00_backlog.md — open modules / decisions
│   ├── 50_reviews/              # dated code / process reviews
│   └── 90_record/               # the record: CHANGELOG.md, completed development, baselines
├── pyproject.toml                # build metadata, THE dependency source, ruff + pytest/coverage config
├── cspell.json                   # domain wordlist
└── README.md
```

> The `engloads` → `sloads` restructure (Phase 0) is complete; the migration
> record is in
> [`../90_record/00_completed_development.md`](../90_record/00_completed_development.md).

---

## 5. Conventions (the contract every module follows)

So that every module is copy-of-the-pattern, these are fixed once:

- **Pure calc, no I/O.** Each module exposes `run(project: Project) -> ModuleResult`. No Streamlit, no file access inside calc.
- **Read shared, write own.** A module reads upstream fields from `Project` and returns results; it must not silently recompute an upstream quantity that another module owns.
- **Results are keyed values.** Reuse the existing `LoadValue(label, value, units, quantity, key)` / `ConditionResult` types so `report.py`, the units layer and the CSV writer work unchanged for every module. A `ConditionResult` also carries `safety_factor` (default `constants.ULTIMATE_FACTOR = 1.5`, 14 CFR 25.303) — see below.
- **`LoadValue.key` is the identity; `label` is cosmetic (M4-9).** Every `LoadValue` SHALL carry a non-empty snake_case `key`, unique within its `ConditionResult`. **Downstream code matches on `key` only** — `report`, `report/applied.py`, the views and `tests/helpers.py`. `label` is display text and may be reworded, re-annotated or translated freely; nothing may branch on it. (Rendering it, as `report.results_to_rows` does in its `Quantity` column, is not branching on it.)
  Keys that cross a module boundary — the load-case schema's `loc_x`/`fz_vertical`/`fy_side`/`fx_thrust`/`mx_mount_torque` and the `gyro_case{n}_{myy,mzz}` sub-cases — are named once in **`sloads/load_keys.py`** and imported by both producer and consumer. Keys internal to one module are written inline at the producing site. Never derive a key from the label at runtime (`load_keys.key_from_label` exists for the one case where the "label" *is* data — `weight_estimate`'s rows, whose names are the keys of the `WT_*_FRACTIONS` tables).
  Why: before M4-9 the semantics rode on the label, so rewording a report column silently blanked it — the lookup returned `None`, the renderer wrote an empty cell, and no error was raised anywhere. `tests/test_report.py::test_relabelling_every_load_value_leaves_the_csv_intact` is the standing guard. `key` is **persisted** (the envelope slice), so adding or renaming one is a `SCHEMA_VERSION` bump, and a hop once a release has shipped a schema (`sloads/migrations.py`).
- **Calc is LIMIT; ALL output is LIMIT** (design note 49 **OR-116** — this rule was *"ALL output is ULTIMATE"* until 2026-09-05). Modules return **limit** loads (the oracle figures) and every surface reports them unchanged: no path in `sloads/` multiplies a load by a safety factor, and **G-OR-71** scans the tree for one. What leaves the calc carries the factor **stated** — **every case states its SF** (default 1.5 per 14 CFR 23.303; Part 25 equivalent 25.303) — and the sizing analysis applies it. Load quantities carry plain units; the `ULT` marker (force `lbs-ULT`/`N-ULT`, moment `ft-lb-ULT`/`lb-in-ULT`/`Nm-ULT`, pressure `lb/in^2-ULT`) survives only on a load the regulation prescribes **already ultimate** — 23.367(a)(2) engine-failure unsymmetrical loads and 23.561(b) emergency-landing inertia — which is **`ULT SF=1.0`**, apply nothing. The per-case field is also the hook for a future 14 CFR 23.302/25.302 / Appendix K probability-based factor (1.0–1.5). See `reference/14CFR_factor_of_safety.md`.
  The factor lives **on the result**, not in the renderer (defect M4-7): `safety_factor` is a field on `ConditionResult`, `CriticalCondition` and all four distributed-load results (`WingLoadResult`, `BodyLoadResult`, `TailChordResult`, `ControlSurfaceLoadResult`), minted by the module that owns the condition and copied unchanged by everything derived from it. `report.py` and `deck_format.case_sf()` each read it off the object they are rendering, so the report and the exported cards can never *state* different factors for one case. Every deliverable states the factor it did **not** apply — the `SF` column in `report.py`'s load-case rows and in the four sbeam span/chordwise CSVs (last column), and `deck_format.basis_sentence` on every card block, which is the single owner of that wording and is gated per subcase by **G-OR-73**.
- **One CSV shape per module = load cases.** Each row is one structural load case: `ID`, `FAR §`, `Case description`, an `SF` column (always populated), application point `Loc X/Y/Z`, then the applied **ultimate** loads/moments with `-ULT` units (`lbs-ULT`/`ft-lb-ULT`/…). This is exactly the `load_cases_to_rows` pattern engloads already established — generalize it, don't reinvent per module.
  **The sbeam deck uses the *solver* unit set, and `export/coordinates.py` is the one place anything is scaled (M4-20 step 4).** Every deck writer takes `*, system=` and resolves `deliverable_units(system, Channel.SOLVER)` — in SI **N / mm / N·mm / MPa**, where every derived unit is its base units combined. No arithmetic in a writer scales: card fields *and* CSV cells both go through `to_grid`/`to_force`/`to_moment`/`to_pressure`, so a span CSV cannot disagree with the deck beside it, and those four **raise** on a unit set that fails `DeliverableUnits.is_consistent` (the human set, which `deliverable_units(SI)` returns by default, is a plausible thing to pass and must never reach a deck).

  **Every deliverable carries the methods & units stamp (M4-20 step 5).** Every CSV writer and every BDF writer (`applied_load_csv`, `lra_model_bdf`, the CONM2 sets — and `balanced_deck`, which keeps the parameter although it no longer ships) takes `header_comment=`, which the Export page fills from `report.methods.csv_comment_block` / `bdf_comment_block`. `$` and `#` are inert to a bulk-data parser and to `strip_comment_lines`/`pandas(comment="#")` respectively, and an empty `header_comment` returns the payload byte-identical, so the stamp is free. The statement carries the bundle's `system=` and names both channels' unit sets — see `00_program_overview.md` §Units, *In-band statement*.
  **The writer owns the unit conversion, the renderer does not (M4-20 step 3).** `io.load_cases_csv(results, header_comment="", *, system=…)` calls `units.convert_results` **once** and hands the converted conditions to the unit-agnostic `load_cases_to_rows`/`results_to_rows`, which read each `LoadValue.units` string into the column header. So a new module needs no unit code to export correctly in either system — and callers pass **Imperial** results plus `system=`, never pre-converted results plus `system=` (that is a double conversion). `load_cases_csv` is the *only* `convert_results` call in `io.py`, and a test keeps it that way.
- **Units at the boundary only.** Calc stays in one internal system; `units.py` converts JSON-in and display/CSV-out. (Already implemented.) **Deliverables render in the user-selected system** — report, load-case CSV, span CSVs and the sbeam BDF, one system per bundle, each stating it in-band; the selection is the GUI toggle, persisted in the project's unit-system field and overridable headless by CLI `--units imperial|si` (default Imperial). See `00_program_overview.md`, *Deliverable units follow the user's selection*, and `SUMMARY_REPORT.md` §3.5. The GUI's Imperial/SI choice is a single sidebar control (`app_shell/sidebar.py`, shared by every front-end); it is not a per-page setting. Since **M4-20 step 2** it writes **`Project.unit_system`** (schema v38), so changing units is a project edit and shows as an unsaved change (decision D-22), and **`app_shell.components.active_system()` is the one function in the whole app layer that reads it** (D-16) — every view follows automatically through `unit_number_input`/`page`, and `st.session_state["unit_system"]` survives only as the fallback for a render that has no project yet. The field is a **preference**: it says nothing about the units of the values stored beside it. Parse it with `units.unit_system_from`, which degrades any unrecognised value to Imperial rather than raising — a junk preference must never block the load of an otherwise-valid project. Airspeed (KEAS) and altitude (ft) are aviation-standard and are never converted by this toggle. `project.json` on disk stays Imperial-only regardless of the toggle — `units.project_dict_to_display`/`project_dict_to_imperial` convert the whole project dict for the **Project JSON Editor** page only (hand-edit in your chosen units, Apply converts back to Imperial before it re-enters the session); no unit tag is ever written to the file.
- **A GUI is an entry point plus its pages, and the shell knows neither.** There
  is one front-end over the calc package (`oracle_app/`), built on
  `app_shell/` and nothing else; there were two until #270 (note 57, D-57.1),
  and the rules below are what kept them apart and now keep the shell from
  knowing the entry point at all. Both are guarded in
  `tests/test_app_shell.py`: **exactly one `st.set_page_config` per GUI entry
  point, and none anywhere else** — not in a view, not in the shell, which is
  imported by both (note 32, OG-10); and **a cross-page link names a step, never
  a path** — `components.workflow_page_link` resolves the key to the running
  GUI's own page object through `app_shell.nav`, so it cannot point at a page
  that GUI does not carry (OG-F). A third rule has no guard because it is a
  consequence of the first two: the shell contains no directory name of either
  front-end.
- **A render pass must not mutate the project** (M2-3; both GUIs since OG-F,
  `tests/test_dirty_flag.py`). Visiting a page must leave `project_to_dict`
  byte-identical, or the sidebar's unsaved-changes flag and its discard dialog
  fire on a user who typed nothing. `app/`'s views persist on an explicit
  **Apply**; the oracle GUI's generic renderer persists live but writes only
  what changed, and attaches a record it created only if the pass put something
  in it.
- **What an outside tool may rely on** (design note 82). Four surfaces are
  contract; everything else, the Python package included, is internal and moves
  without notice:
  - the **project file**, as `schema/project.schema.json` in the tagged tree
    states it: every field's type, stored unit, default and class. It is
    generated from the model (`sloads/project_schema.py`), refuses unknown keys
    and is fixed to one schema version. A writer targets one version; migrating
    older files is sloads' job;
  - the **command line**: `sloads --list`, and `sloads <module> <project.json>`;
  - the **sbeam deck**, as sstandards §6 states it;
  - **tagged releases**, the only supported points to consume any of them.

  The loader stays tolerant: it reads a file with a key it does not know, drops
  the key and warns by name (`project_schema.dropped_keys`). A stored `mass`
  slice is rebuilt from the weight rows on load, whatever the file says.
- **A project file is readable if a release wrote it, and refused otherwise**
  (`sloads/migrations.py`, #310). A file written by any release from 0.8.7 on
  stays readable by every later release; a schema version that existed only on
  a development branch between releases is never promised. `SUPPORTED_FLOOR` is
  the oldest released schema (`RELEASED_SCHEMAS`), and `migrations.migrate` runs
  the hop chain from it and raises `SchemaVersionError` — a `ValueError`, so it
  lands in the documented error contract — for anything older, newer or
  unversioned. The gate sits inside `io.project_from_dict`, the funnel every
  front-end loads through, so no GUI classifies versions for itself
  (guard: `tests/test_app_shell.py::test_no_gui_decides_whether_a_file_is_readable`).
  When you change a persisted dataclass, bump `SCHEMA_VERSION` — not optional
  even for a purely additive field, because the fields-hash tripwire fails on any
  persisted-shape change, which is what stops a field being added to the
  dataclass and forgotten in `io.py` — and **re-stamp the bundled examples**,
  which the guard in `tests/test_schema_guards.py` requires and which the
  Imperial digests then prove changed no delivered number. Once a release has
  shipped a schema, every bump also registers its hop in `MIGRATIONS` (a
  `{from_version: hop}` map applied in ascending order), identity or not: the
  reader drops a key it does not know, so a bump without a hop would misread a
  stale file rather than refuse it. A hop that changes an entered value says so
  through `migration_notes`, which `validation` states once. Never add legacy
  handling *inside* a reader: the readers read the current schema only, and the
  hop is where an old shape becomes the current one.
  At each release cut the schema it ships is recorded in `RELEASED_SCHEMAS` and
  one example is frozen at that version as
  `tests/fixtures_schema/release_<X.Y.Z>.json` (`RELEASE_PROCESS.md` §4);
  `tests/test_migrations.py` holds the rule structurally — every release the
  changelog names from 0.8.7 on has a row, every frozen file loads, and the chain
  runs without a gap from the floor to the current version. The schema ledger —
  which version added what — is the annotated `EXPECTED_FIELDS_HASH` block in
  `tests/test_schema_guards.py` plus the comment above `SCHEMA_VERSION` in
  `sloads/models/project.py`. The hops that ran v55–v69 were deleted at #310
  (no release from 0.8.7 on wrote those versions), as the v18–v55 chain was at
  #93 (`docs/90_record/11_completed_development_to_0.5.0.md`, M4-10).
- **Numbers in, numbers stored (the load boundary's typing contract, #76).** A
  field annotated as a container of numbers — `Vec3`/`XYPoint`, a list of
  numbers, a list of numeric tuples — is loaded as numbers. The shapes are
  derived from the dataclass annotations (`io._numeric_shape` /
  `_numeric_containers`), so a numeric container added to the model is covered
  without touching a list; `_filtered` coerces every splat, and the readers that
  name their fields explicitly (the WINGGEOM polylines, the engine vectors, the
  gear axle points) call the same coercer rather than repeating the rule. Text
  that parses is repaired with a `warnings.warn` naming the field — the load
  path's warning channel, shown as a toast by `app_shell.project_state.safe_load`
  — and text that does not parse raises `ValueError` naming the field and the
  member. This exists because a grid rendered from an object-typed column writes
  its cells back as text, so a project can be *saved* with string wing corners;
  the loader is the one boundary both GUIs and the CLI share. **Scalars are not
  *coerced*** — that class is grid-writable containers, and a blanket coercion
  would have to reason about `Optional`, enums and bools.
- **A `null` is refused where `None` is not a value (the scalar half of the same
  boundary, #121).** The one thing the loader can decide about a scalar without
  reasoning about coercion is whether the field's own annotation admits `None`.
  A JSON `null` on a non-`Optional` field raises `ValueError` naming the record
  and the key (`io._reject_nulls`, called by `_filtered` and by hand at the head
  of every reader that names its fields explicitly — one owner, one message);
  an `Optional` field keeps its `null`, because there "not entered" / "not
  stated" is the answer. The nullable set is read off the annotations
  (`io._nullable_fields`), so a field added to the model is covered the day it
  is added, and an unresolvable annotation stays permissive. It is **refused,
  never defaulted**: the author's intent — the default, or a value they meant to
  type — is not recoverable from the file, and reading it as the default is the
  silent zeroing the LIMNZ derive refuses for the same reason (#122). This app
  cannot write a file it would then refuse to read: every model field defaulting
  to `None` is annotated `Optional`, guarded rather than asserted
  (`tests/test_io_nulls.py`).
- **Deliverables state their own basis.** Anything that leaves the tool as a file
  (CSV, BDF, issue package, report) carries the methods & limitations statement
  in band — `report.csv_comment_block` (`#`) or `report.bdf_comment_block` (`$`),
  both built from the single source in `sloads/report/methods.py` (Step G8.3). An
  on-page caption does not travel with a downloaded file. A **new export channel
  is not complete until it is stamped**, and `tests/test_methods_stamp.py` is the
  guard. Any code that *reads* an exported CSV must skip the `#` block
  (`report.strip_comment_lines`, or `pandas.read_csv(..., comment="#")`).
- **The oracle report is the one document (#278/#270, note 60 D-60.7…D-60.11).**
  The summary report's four cross-cutting sections — axes and sign conventions,
  the governing safety-factor table, the FAR 23 Subpart C coverage matrix and
  the bundle manifest — are built by `sloads/report/front_sections.py` and
  printed as the oracle report's front matter. Both documents called those same
  builders between #278 and #270, so neither could drift from the other while
  both existed; #270 then deleted `content.build_report` and the document half
  of `latex.py` with the front-end that downloaded them. What the retired
  document left behind is declared section by section in
  `front_sections.SUMMARY_DISPOSITION`, audited against
  `front_sections.RETIRED_SUMMARY_SECTIONS` by a guard test.
- **The report is a render channel, not a calc (Step G8).**
  `sloads/report/oracle_content.py` turns a `Project` plus its module results
  into an `OracleDocument` of `content.py`'s `Section`s; `oracle_latex.py` turns
  that into `.tex` through `latex.py`'s emitters; `plots_tex.py` emits the
  figures as pgfplots source. All three are **pure** — no filesystem, no
  subprocess, no clock (the generation timestamp is a caller argument, or two
  renders of one project would not be byte-identical). The report **recomputes
  nothing**: its governing tables are `report.governing_loads_table`'s output and
  its distributions come from `report.content.component_loads()`, the one builder
  the Export page uses for the CSV/BDF channels too — so a bundle's document and
  its data files cannot describe different numbers. Content rules live in
  [`SUMMARY_REPORT.md`](SUMMARY_REPORT.md), not here.
- **⚠ `sloads/export/pdf.py` is the documented I/O exemption.** Compiling `.tex`
  needs a subprocess and a temp directory, which the "calc never does I/O" rule
  forbids. It is an *export-side* helper on the same footing as `io.py`: it holds
  no math, produces no engineering number, and **nothing in `sloads/report/`
  imports it** — the pure renderer never touches the filesystem. It also never
  raises: a missing engine or a failed compile returns a `CompileResult` carrying
  the log, because decision G8-1 makes the `.tex` the deliverable and the PDF
  best-effort. Engine order `tectonic` → `latexmk` → `pdflatex`, overridden by
  the `SLOADS_TEX_ENGINE` environment variable.
- **Constants centralized** in `sloads/constants.py` so Decision 3 (and any future "go back to exact") is a one-file change.
- **Read a geometry-derived quantity from its owner at the point of use** —
  `derived_geometry.wing_reference` / `wing_plane` / `fuselage_summary` /
  `airplane_length_in`, `tail_geometry.control_surface_areas`, and so on —
  never from a copy on a consuming slice. The `sync_geometry_derived(project)`
  pass that every `run()` used to open with (M4-12b) copied the fuselage
  summary onto `LayoutInput`; design note 69 D-69.3 deleted the copied fields
  and the pass with them, so a module is correct however it is reached because
  it asks the owner, not because something wrote to it first.
- **Public surface is explicit; the app layer never imports an underscored name
  from `sloads`** (M4-12b / D-14). A leading underscore means module-private, and
  cross-module use of one is a defect, not a shortcut — the fix is to promote the
  symbol (drop the underscore, or give it a clearer public name where a bare
  strip would read badly) and list it in that module's `__all__`. The four
  modules with a promoted surface carry an `__all__` block:
  `wing_geometry` (`interp_x`), `flight_envelope` (`design_inputs`,
  `density_ratio`), `structural_speeds` (`maneuver_load_factors`) and `select`
  (`default_envelope`, `default_critical`, `vn_points`, `vn_by_case`,
  `elevator_load`, `flaps_by_config_name`, `htail_balance`,
  `HtailBalance`). There is deliberately **no `sloads/api.py` facade** — per-module
  `__all__` is the contract.
- **Cross-module results are typed, not stringly-keyed.** A helper whose result
  crosses a module boundary returns a `NamedTuple` (or dataclass) with named
  fields, never a `Dict[str, float]` whose keys are the real API — a typo in a
  key is a runtime `KeyError` at best and a silent wrong branch at worst.
  `select.htail_balance` → `HtailBalance(lt25, lt50, at, delta, lt, cp)` is the
  worked example; attribute names are lowercase Python, with the manual's Ch 9
  symbols (LT25, AT, DELTA, CP…) recorded in the class docstring.
- **Do not add property proxies to `Project`.** `Project.tail_loads` /
  `.vtail_loads` proxy `geometry.empennage.htail/.vtail` and are the pattern *not*
  to copy: they are invisible to `dataclasses.fields`/`asdict`/`replace`, and
  their setters silently no-op when assigning `None` to a project with no
  geometry. The warning block sits beside them in `models/project.py`; their
  retirement is backlog **M4-10**. New slices are real dataclass fields.
- **Each module has a manual example test** (Appendix A and/or B) under `tests/`.
- **Structured load-case IDs (Step D1).** Every delivered case carries a
  `CaseRef` (`case_id`, `component`, `condition`, `cg`, `speed_kt`,
  `altitude_ft`, `far_reference`) — see `docs/10_standard/PROGRAM_SPEC.md`
  "Structured load-case IDs" for the full contract. In short, for a **new**
  module: mint with a fresh `sloads.case_ids.CaseIdAllocator()` inside your
  own build function, in whatever order you already emit results (no
  reshuffling to get a "canonical" order — the existing order *is* canonical
  once it's fixed); if your module is the first to name a physical case (not
  reading someone else's `CriticalCondition`/`WingLoadCase`), pick one of the
  six `component` keys in `case_ids.COMPONENT_PREFIX` — never invent a new
  prefix for a control surface, fold it into its host; if you mint into a
  prefix another module also mints into, claim a disjoint numeric sub-band in
  `case_ids.py` (two independent counters over the same range collide, not
  just diverge — see the wing-gap note in `PROGRAM_SPEC.md`) and `seed()` your
  allocator to it.

- **Imperial output is frozen (M4-20, decision D-21).** `tests/imperial_baseline.py` renders every deliverable channel — the load-case CSVs, the text reports, the four applied-load CSVs, the LRA beam deck, both CONM2 mass channels, the case index and the gear report — for every shipped example and digests each into `tests/fixtures_imperial/digests.json`, which is the only owner of what and how many. It renders one **non**-deliverable as well: the assembled deck, unshipped at note 56 D-56.8, whose resultant gate 13 checks the LRA's re-aggregated load set against — an anchor that can move unnoticed is not an anchor. The file states that at the channel. Any change to an Imperial byte fails `test_imperial_output_matches_the_frozen_baseline`, which names the drifted channel. Regenerate with `.venv/bin/python tests/imperial_baseline.py` **only** when the change to Imperial output is intended, and say so in `CHANGELOG.md`: a regeneration is a claim, not a cleanup.

---

## 6. Validation strategy (given "modernize the math")

**Reference 1** (McMaster's theory manual) prints full example loads reports for
two airplanes in its Appendix A/B:

- **Appendix A** — 6-place general-aviation single (the `engloads` reciprocating example lives here). Sample data set `M2002576` / `WTENV36`-series.
- **Appendix B** — 10-place twin turboprop (swept wing, altitudes to 50,000 ft, gyroscopic engine loads, one-engine-out — the `engloads` turboprop example lives here). Sample data set `BB*` (`BBFLTLDR`, `BBSELECT`, `PHAABB36`, `ACCELROL`, `TORBB36`).

> ✅ **Oracle is in hand.** Reference 1 is `FAR23Loads_Code.pdf` (371 pp) in the
> repo: Appendix A loads report starts p131, Appendix B p251, Appendix C `.BAS`
> source p373. Both the worked example numbers (regression oracle) and the exact
> equations (per-module transcription source) are therefore available — no
> reconstruction needed. Page-map the Appendix A/B quantities per module as the
> tests are written.

Strategy:
1. Encode both airplanes once as `examples/*.project.json`.
2. For each module, assert its `run(project)` matches the corresponding Appendix figures **within tolerance** (recommended ±0.1%; widen only where the manual visibly rounds an intermediate).
3. Keep the comparison values in the test as the manual's *printed* numbers, with a comment citing the page — so drift is loud and traceable.
4. CI/locally: `pytest tests/` runs every module against both airplanes.
5. **Test-suite architecture (M4-12a).** Shared test code lives in two support
   modules under `tests/`, and **a test module never imports another test
   module** — `test_engine.py` was a de-facto library for seven other files,
   which coupled unrelated suites to its import side effects.
   - `tests/helpers.py` — the **key** lookups `value_of` (float), `load_value`
     (`LoadValue`, for units/quantity assertions) and `values_by_key` (flatten
     all). Each accepts a `ModuleResult`, a `ConditionResult` or a nested list
     of either, and all three match `LoadValue.key`, never the display label
     (M4-9). **Do not re-roll a local `_value`** — consolidating these was what
     made re-pointing ~150 assertions one edit to three functions.
     Also home to `apply_button(at, form_key)` and `parse_cards`.
     Asserting on a *label* is correct in exactly one situation: when the label
     itself is the subject (`test_net_loads.py` checks that every reported root
     torsion names its axis; `test_weight_envelope.py` checks the ballast marker
     rows explain *why* there is no ballast).
   - `tests/fixtures.py` — shared input builders (`io520bb`, `turboprop`).
     Plain functions, not pytest fixtures, so the `__main__` self-runners can
     import them.
   - **AppTest button selection is by form key, never by position or label.**
     `at.button` flattens every form's submit button into one list, so an index
     silently rebinds when a view gains, loses or reorders a form and the test
     passes while asserting something else. Use `helpers.apply_button(at,
     "<form_key>")`, which asserts it found exactly one match. Every
     `st.form(...)` therefore carries a unique string key.
   - **The AppTest timeout has one owner**, `helpers.APPTEST_TIMEOUT_S`, passed
     as `default_timeout` at every `AppTest` construction (guard in
     `tests/test_ci_conformance.py`). It bounds one script run, not one test. A
     render that nears it under the parallel suite is repeated work to remove,
     not a limit to raise.
   - A view-driving self-runner must put the **repo root** on `sys.path` itself
     so the view's `app_shell` imports resolve; `conftest.py` only does that
     under pytest. (`app/` itself is not on the path: since note 32 step OG-B
     the shell is a real package, not bare modules on Streamlit's implicit
     entrypoint path.)
6. **Concept-mode identity guard.** The C-1 invariant ("concept mode reduces exactly to FAR23 on GA inputs") is asserted *through the concept branch itself* by `tests/test_concept.py::test_concept_reduces_to_far23_on_ga_inputs`: `ga6_normal` is run twice through `run_all_modules` — once as Normal, once flipped to `category="C"` with the FAR23-computed load factors — and every module's every `LoadValue` must match at `rel_tol=1e-3` (only the appended concept `note` may differ). Concept mode above the 12,500 lb oracle band has no printed figure, so it is instead validated by physics-closure checks (`test_concept_closure.py`).

---

## 7. Roadmap (dependency-ordered phases)

Each phase ends with: the module(s) merged, a `tests/test_<module>.py` passing
against Appendix A/B, a GUI page, and the project JSON schema extended.

> **Phases 0–2 are complete, and the original Phases 3–4 were re-sequenced by the
> Phase-C plan** (vertical-slice-first; concept-mode generalization) — see
> [`../30_future/01_concept_loads_plan.md`](../30_future/01_concept_loads_plan.md).
> All 22 suite programs (Steps C0–C11) are now ported; the live backlog is
> deferred refinements and open decisions. The phase descriptions below are the
> historical roadmap that produced the present suite.

**Phase 0 — Restructure** ✅ (no new physics)
`engloads` → `sloads` package + `app/` multipage + `cli.py` + `Project` model +
`io.py`/`registry.py`. Relax engine tests to tolerance, switch to `math.pi`. Green
build is the gate.

**Phase 1 — Mass properties** ✅ (`WTESTIMA` + `WTONECG`)
`WTESTIMA` → `WTONECG` (shared weight database, `Project.weight`). Establishes the
weight/CG/inertia fields the downstream pipeline reads. `WTENV` was **re-scoped to
Phase 2**: its structural-CG limits need `XLEMAC`/`MAC` from `WINGGEOM`, so it is
built there reading `Project.geometry` rather than via an interim direct input.

**Phase 2 — Geometry & speeds** ✅
`WINGGEOM` (largest single module — all surfaces), then `WTENV` (weight/CG
envelope, now that `XLEMAC`/`MAC` are available), then `STRSPEED` + `MACHLIM`.
These plus Phase 1 unlock most component-load modules.

**Phase 3 — Aero coefficients & flight envelope** (re-sequenced into Phase-C
Steps C1/C2/C6; complete)
`TAU` ✅ → `AIRLOADS` ✅ / `AIRLOAD4` ✅ (C7) → `FLTLOADS` ✅ (incl. balancing tail
loads) → `SELECT` ✅ (rational critical wing/tail/fuselage loads) → `BALLOADS` ✅
(C11, off-pipeline verification). The analytical heart; produces the critical-load
set everything downstream is sized to.

**Phase 4 — Component loads** (re-sequenced into Phase-C Steps C3/C7–C10)
`WINGINER` ✅, `NETLOADS` ✅, `ENGLOADS` ✅; `TAILDIST` (C7), `AILERON`/`FLAPLOAD`/
`TABLOADS` (C8), `ONENGOUT` (C9), `LGFACTOR`/`LANDLOAD` (C10).

The **vertical-slice** value path (`WTESTIMA → WINGGEOM → STRSPEED → FLTLOADS →
SELECT → NETLOADS` end-to-end, plus the sbeam export) is the path the Phase-C plan
actually took, and it is now complete.

---

## 8. Open user decisions (for later phases, not blocking Phase 0)

1. **Graphics.** The original has a separate graphics program (weight envelope, V-n diagram, spanwise plots). Replicate these as Streamlit charts (Altair/Matplotlib)? Default: yes, per module, deferred to that module's phase.
2. **Multi-engine / twin layout.** ✅ **RESOLVED (Phase 2): first-class now.** `Project.engines: List[EngineInput]` + `EngineLayout` (`SINGLE_NOSE`/`TWIN_WING`/`QUAD_WING`, symmetric). The engine module loops over every engine; full one-engine-out *loads* are still built at `ONENGOUT`. The engine-mount **GUI** now exposes this: a sidebar layout selector drives the engine count and an engine selector picks which engine is assessed, with per-engine inputs held canonically in `st.session_state["engine_inputs"]` (see PROGRAM_SPEC § ENGLOADS).
   - **Supplemental FAR 25 cases (concept).** The Part 25 basis (`Project.certification_basis` `part25`, read as `Project.is_part25`; optional `EngineInput.max_accel_torque`) appends only the **non-duplicative** 14 CFR 25.361/25.371 engine cases (turbopropeller only) on top of the oracle-locked FAR 23 set — additive by construction, FAR 23 output unchanged. The FAR 25 torque cases 25.361(a)(1)(i)/(ii)/(iii) were **removed** as exact duplicates of the corrected 23.361(a)(1)/(a)(2)/(a)(3) (post AC 23-19A); what remains is `(a)(3)(i)` stoppage @1g, `(a)(3)(ii)` max-accel torque (no FAR 23 analog), and 25.371 gyro on the A2 load factor. Kept to the Part 25 basis (not unconditional) to preserve the Appendix B oracle (6 conditions, 2.5g gyro). Sourced from `reference/14CFR_Part25_engine_torque.md`, formula-closure tested; 25.371 uses the fixed FAR 23.371(b) rates as a conservative concept stand-in. See PROGRAM_SPEC § ENGLOADS.
3. **Project JSON versioning.** Add a `schema_version` to `project.json` from day one so old saves migrate cleanly as the schema grows? Default: yes.
4. **Standalone vs project-only inputs.** Hybrid allows a module to run from a partial JSON (just its own slice). Confirm we want to maintain per-module example JSONs in addition to the two full-airplane projects. Default: full projects are canonical; per-module slices are derived for tests.
5. **CSV vs combined workbook.** ✅ **RESOLVED, then retired.** Phase D step D8.2 (2026-07-09) shipped both: a `.zip` of per-module CSVs and a multi-sheet `.xlsx` workbook as a sibling alternative. The workbook was deleted at **#270** with the Export page that was its only consumer — the owner having ruled it unused, and the issue package's `data/` (#245) being the single tabular channel. No `data/`-derived replacement is built.

---

## 9. Getting started

```bash
uv sync --locked --extra dev     # .venv from uv.lock: editable install + dev tools
source .venv/bin/activate        # or prefix each command below with .venv/bin/
streamlit run oracle_app/Oracle.py   # the GUI (or: sloads-oracle)
python cli.py engine examples/ga6_normal.project.json -o engine_loads.csv
pytest                           # the green-build gate
ruff check sloads/ cli.py oracle.py app_shell/ oracle_app/ scripts/  # lint
mypy                             # type check (sloads/)
```

See [`PROGRAM_SPEC.md`](PROGRAM_SPEC.md) for the per-module specification.

### The `solver` extra and the sbeam pin

The round-trip gate (step 2) solves the exported decks in the **real sbeam**, so
it needs that repository installed. It is a separate extra, and `dev` does not
pull it in — `pip install -e ".[dev]"` stays `scipy`-free and fast for everyone
not working at the export boundary:

```bash
uv sync --locked --extra dev --extra solver   # the pinned sbeam, for the round-trip gate
pytest -m roundtrip              # just that gate (skips if sbeam is absent)
```

Without sbeam those tests **skip**; with `SLOADS_REQUIRE_SBEAM=1` set (as the
`sbeam-roundtrip` CI job does) a missing sbeam is a **failure** instead, so a
broken install cannot report green.

**pyNastran is the second reader** (design note 81): `pytest -m nastran` parses
every exported deck and compares it with the model it was written from. It needs
numpy below 2, so it runs in an environment of its own, built from
`requirements-nastran.txt` (CI job `nastran-read`, where
`SLOADS_REQUIRE_PYNASTRAN=1` makes a missing install a failure).

**The pin is a claim, not a convenience.** `pyproject.toml` pins sbeam by commit
SHA. Bumping it asserts that the new sbeam still honours the deck contract — the
same posture `tests/imperial_baseline.py` takes about digest regeneration — so
the bump is a deliberate act with a recorded result:

1. run the weekly `sbeam drift` workflow on demand (`workflow_dispatch`) to see
   what `main` does with the current gate, or install the candidate SHA locally
   — a scheduled run that already found drift will have opened the pinned
   **drift issue** described below, with its failing run linked;
2. change the SHA in `pyproject.toml`, `uv lock`, then
   `uv sync --locked --extra dev --extra solver` (the lock carries the SHA too, and CI
   refuses a lock that disagrees with `pyproject.toml`);
3. `pytest -m roundtrip` must be green **before** the bump is committed;
4. record the bump in a `changes/` fragment with the sbeam commit subject.

A red drift run is a notification that the pin needs a look — never a merge
block, and it is delivered as an **issue** rather than as a square on the
Actions page nobody is required to open (#188, review R-18):
`.github/workflows/sbeam-drift.yml` opens one pinned drift issue on the first
red weekly run, comments on it on every red run after that, and
comments-then-closes it on the first run that is green again. An open drift
issue therefore means *drifting now*; a gate that did not run at all (setup
failed) leaves it untouched rather than reading as green. Guard:
`tests/test_sbeam_drift_notification.py`. Design note:
[`../25_notes/17_sbeam_roundtrip_ci_harness_plan.md`](../25_notes/17_sbeam_roundtrip_ci_harness_plan.md).

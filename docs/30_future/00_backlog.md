# Backlog — Open Work & Development Plan

The authoritative list of **open** items, mission-tagged, in one order — the
**priority table** below; item bodies follow it. Rules of the road (closure
tiers, definition of done, the removal rule, naming) are in
[`../../CLAUDE.md`](../../CLAUDE.md) and restated once above the table; they
are not repeated here. Off-mission items live in [`02_parked.md`](02_parked.md);
completed work in [`../90_record/00_completed_development.md`](../90_record/00_completed_development.md)
and [`90_record/CHANGELOG.md`](../90_record/CHANGELOG.md); the pre-2026-08-16 running
"current state" narrative is archived in
[`../90_record/10_backlog_state_narrative_to_2026-08-16.md`](../90_record/10_backlog_state_narrative_to_2026-08-16.md).
Narratives and plans: [`01_concept_loads_plan.md`](01_concept_loads_plan.md)
(concept mode), [`03_gui_rework_plan.md`](03_gui_rework_plan.md) (GUI),
design notes per step ([`../00_INDEX.md`](../00_INDEX.md) is the guarded index
of the live set — no list is kept here; every note, whatever its status,
lives in [`../25_notes/`](../00_INDEX.md) and keeps its number (note 61 CV-3;
the status-driven move at each cut is retired); the pre-2026-08-29 "where
things stand" narrative and superseded re-cut preambles are in
[`../90_record/44_backlog_state_narrative_to_2026-08-29.md`](../90_record/44_backlog_state_narrative_to_2026-08-29.md)); architecture
[`../10_standard/PROJECT_GUIDE.md §7`](../10_standard/PROJECT_GUIDE.md); per-module
spec [`PROGRAM_SPEC.md`](../10_standard/PROGRAM_SPEC.md).

> **Invariant:** no calc-math change to the FAR23 path — Appendix A oracles pass
> throughout; concept mode reduces exactly to FAR23 on GA inputs; ultimate-load
> output rules hold; `workflow.py` stays the single source of navigation truth.

## Mission

**Early structural loads for FAR 23 and FAR 25 airplanes, delivered to a stress
team as a documented report and a standard NASTRAN deck** (restated 2026-11-21,
#435; the 2026-08-05 sbeam-loop statement it replaces is in the issue). sloads
takes a project file whose origin it does not care about (sconfig, a user, a
seed) and delivers two things: a fully documented loads report — every case, its
basis, its safety factor **stated per case and applied nowhere** (note 49
OR-116; note 58 D-58.1: delivery stays LIMIT permanently), its validation
record — and the loads as **NASTRAN bulk data on the LRA beam model**: standard
cards only, read by pyNastran as the conformance gate, solvable in any
NASTRAN-format beam solver (sbeam is the one in CI, with verified global
equilibrium). The FAR 23 core stays oracle-locked to Appendix A (±0.1 %); the
FAR 25 basis is a superset selected per project. Long term: toward near-final
loads for FAR 23 airplanes (band D). The primary model is still the **full-span
balanced free-free airplane** (2026-08-08; plan 11 §2 B-1…B-8, plan 12 C-1…C-6,
note 24 BM-1…BM-5). Items are tagged **[E]** (essential to a delivery) or **[V]**
(valuable, not blocking). **Definition of done** for a calc step: module merged
and self-registered; `tests/test_<module>.py` passing (±0.1 % oracle where
printed, else a stated closure gate in CI, benchmark-first); a page in
`workflow.py`; the `Project` schema round-trips with `SCHEMA_VERSION` bumped and
older files loading; docs synced per the closure tier.

Reference-authority hierarchy: (1) `.BAS` listings + Appendix A printed output,
(2) User's Guide CFR quotes (Jan-1994), (3) Code-manual 1990 prose.

---

# Priority table (the single order of work)

**Ordering rules (cumulative):**

- *2026-08-09:* wrong cards outrank missing cards; [V] items are ranked, not
  opportunistic.
- *2026-08-16 — effect-vs-error-bar rule* — promoted to **`CLAUDE.md` rule 6**
  (the datum it measures against is
  [`../20_theory/00_theory_sources.md` §Base-method uncertainty](../20_theory/00_theory_sources.md#base-method-uncertainty)):
  a [V] item is ranked only if its stated effect exceeds that; below it, parked
  with the number. Defects with first-order effect on shipped content outrank
  every [V] item.
- *2026-08-16 — schema freeze through 0.6.0* (held: one hop, v53). *2026-08-17
  — 0.7.0:* lifted for exactly **one additive hop**, L-7's lateral inputs
  (off by default, note 19 L-7.3); any other field change in 0.7.0 rides that hop
  or waits for 0.8. v47 → v52 in nine days is the churn the rule answers.
  *2026-08-22 — 0.7.0 beta:* lifted for exactly **one hop**, #52's retirement
  of the two duplicate entries (v55) with a migration that takes the owner's
  value and warns on disagreement; anything else rides that hop or waits.


> **Removal rule (hard requirement, restating the lifecycle rule).** Once a
> step is complete it **SHALL be removed** from this table and this file in the
> same session, with its tiered closure trail. A closing change deletes **its
> own row and touches nothing else** — no renumbering (gaps in **Pri** are
> fine: it is the order at the last re-cut, not an ID; dense numbering returns
> only at a re-cut, which owns the whole table) — and rows never cite another
> row's ordinal (dependencies name the band or the `#N`), so two in-flight
> changes cannot conflict on this table (`DEVELOPMENT_PROCESS.md` §0).

**Frozen (review §3) — no further investment; tests and gates kept; touched
for defects only:** the FAR 23 core; the balanced assembler + handedness;
CONM2/MASSSET export; the sbeam round-trip harness; the ground/landing
families + gear report; the governing safety-factor table (Layer 2 parked);
distributed empennage loads, control surfaces, hinge moment, T-tail transfer;
the **LRA beam model at its determinate paths**; the summary report, PDF,
workbook, manifest and methods stamp; the GUI — `oracle_app/` + `app_shell/`, the one front-end since #270 —
pending the page-by-page GUI reviews (Geometry and Weight & Mass done 2026-10; the #29 umbrella re-scoped and closed 2026-10-18), whose findings decide what re-opens (the CLI is
the delivery path; the `app/views/`-only rows M4-11b and L-8b/c/e/f closed with
that tree on 2026-09-14; parked **L-8d**'s keyed data-loss half shipped 2026-08-21 as #51 —
`app_shell/widget_keys.py` — and its unkeyed half shipped 2026-08-22, closing
#51's reopen as one pass with #44's unit-boundary rollout: that pass consumed
**the one carve-out from this freeze** — `key=` plus the boundary helper at
exactly those call sites, no layout/behaviour rework — so the freeze is whole
again; L-8d's mutation case stays parked); F25-2.


**The table is a generated view of the open issues** (#359): one row per
issue, `| Pri | **title** (#N) | what ships | tag | tier / effort | depends |`,
regenerated by `scripts/backlog_issues.py render` (run by `close.sh` at
every close) and held to the issues by `backlog_issues.py check`. The body is the
issue; nothing lives below the table. A re-cut renumbers the table in its own
tier-S commit and states its reasoning in the milestone description.

| Pri | Item (detail below / in its plan) | What ships | Tag | Tier / effort | Depends on |
|---|---|---|---|---|---|
| **B14 — 0.13.0: the reviewed baseline (re-cut 2026-12-30, #500)** ||||||
| 9 | **Documentation on the ssize and sprelim pattern: a generated limitations register and method map, a scorecard, the departures guard, then the chapter and guide restructure (re-scoped 2026-12-30, #500; carries review D-4, D-7, D-9…D-13)** (#414) | A survey note agreed first; then `LIMITATIONS.md` and `METHODS.md` generated and guarded before the review, the scorecard and departures guard after it, and the chapters on one six-section form | V | M / L | #501 for the restructure |
| 9 | **Method map: rows with no citation, no chapter section or no test (design note 91 G-91.4)** (#503) | The three counts on `METHODS.md` reach zero and the gate of G-91.7 is on; the chapter sections come with step (d) of #414 | V | M / M | #502; #414 step (d) |
| 10 | **engine_applied_loads.csv gives zero gyroscopic My and Mz in three of the four sign cases** (#504) | The issue's failing test passes; a `[CRITICAL]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **engine_applied_loads.csv states Fx, Fz and Mx opposite to its own axes, the report and the deck** (#505) | The issue's failing test passes; a `[CRITICAL]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **Checked-manoeuvre tail increment (23.423(b)) is on the 25 % chord load; Reference 1 uses the 50 %** (#506) | The issue's failing test passes; a `[CRITICAL]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **baron_58 fuselage cases F-02, F-04, F-51 and F-53 are delivered with every weight row aboard, 69 % too heavy** (#507) | The issue's failing test passes; a `[CRITICAL]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **Wing torsion differs between wing_applied_loads.csv and the deck for one case id** (#508) | The issue's failing test passes; a `[CRITICAL]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **Fuselage beam puts the tail load off the trim station; concept_heavy aft bending 26 % low** (#509) | The issue's failing test passes; a `[CRITICAL]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **Side gust lateral mass ratio divides by (K/l)² where 14 CFR 23.443(c) multiplies; the departure is unrecorded** (#510) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **Part 25 paragraphs incomplete after #498: one_engine_out.csv and deck comments cite Part 23** (#511) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | S / S | review #501 |
| 10 | **Mass-properties table gives lumped-item inertias under a "distributed" header, 27 to 66 % low** (#512) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **Report appendices D and E say an applied-load row is the deck card; no row matches a card** (#513) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | S / S | review #501 |
| 10 | **A stored envelope slice in the project file is used as it stands after the inputs change** (#514) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **A blank physical input is read as zero or replaced, and a load is delivered from it with no message** (#515) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **LIMIT or ULTIMATE is decided from the factor's value 1.0, not from the load type's class** (#516) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **Fin root table leaves out the T-tail load while its wording says it is what the root carries** (#517) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | S / S | review #501 |
| 10 | **Horizontal tail root table prints the port side only and does not name it; handed cases read 19 to 71 % low** (#518) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **"Total fuselage load on wing" leaves wing fuel on the body; two report tables differ by 44 %** (#519) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **Report says "no usable fuel is entered" and lists zero-fuel cases as run, against its own case index** (#520) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **Infeasible-state flags (note 73 D-73.9) reach neither the report nor the deck** (#521) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | V | M / M | review #501 |
| 10 | **One-engine-out and tab read the entered VC and VD, not the design speeds; a blank VD drops the governing case** (#522) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **Whole case families vanish from the LRA deck with no statement when an input is missing** (#523) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | V | M / M | review #501 |
| 10 | **wing_applied_loads.csv holds the right wing only, with half the centre row, and does not say so** (#524) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | S / S | review #501 |
| 10 | **fuselage_applied_loads.csv carries the wing carry-through reaction as an unnamed ordinary row** (#525) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | S / S | review #501 |
| 10 | **aileron_loads.csv files the up-aileron load under W-50 with the down-aileron factor; the report says W-51** (#526) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **An entered wing case speed or CL moves the wing files and not the deck, under one case id** (#527) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **An edited safety factor does not reach the report's engine-out tables or its fixed prose** (#528) | The issue's failing test passes; a `[MAJOR]` of review #501, blocks the cut | E | M / M | review #501 |
| 10 | **Collector: the minor findings and nits of the whole-program review #501** (#529) | Each item fixed, or parked with its number | E | M / M | review #501 |
| 11 | **25.341 dynamic gust: rank the tuned and PSD omission by rule 6** (#432) | The tuned-gust-to-Pratt ratio measured or cited for an ATR-class wing and fin, then ranked or parked with its number; the gap analysis and the scope page cite it | V | M / M | #410 |
| **B15 — 0.14.0: the ATR on its Part 25 basis (moved from 0.13.0 by the re-cut of 2026-12-30, #500)** ||||||
| 12 | **F25-1: the transport gust and manoeuvre envelope: VB and the 66 fps line, the 25.337 n₁ check, VC ≥ VMO (review A-1)** (#410) | Design note at AGREED, then VB, the VB gust line, the n₁ and VC checks, and the ATR fixtures re-derived on the transport basis | E | L / L | design note |
| 13 | **F25-4: the Part 25 landing variant: L = 1.0, 6 fps at MTOW, the LDW/MTOW pairing (review A-1)** (#411) | The 25.473 case set beside the Part 23 one, selected by basis, with the pairing stated per case and a closure gate on the energy balance at each weight | E | M / M | #441 |
| 14 | **The remaining Part 25 gaps for an ATR-class airplane: per-wheel loads, 25.343(b), transport MFC, 25.351 overswing, 25.345 flaps-down (review §2)** (#412) | Each gap measured and ranked by rule 6, then split into its own step or parked with its number | V | M / M | F25-1 |
| 15 | **25.349(a) zero-g rolling condition, selected and released through SELECT to the wing cases** (#437) | Design note 77 (AGREED 2026-11-25), then the zero-g steady-roll points on the Part 25 basis, their own wing slot, and an end-to-end gate that every slot SELECT delivers reaches the released wing cases | E | L / M | #441 |
| 16 | **Steady roll, up-going aileron side: the nose-up wing torsion case** (#438) | Design note 78 (AGREED 2026-11-25), then an up-aileron steady-roll wing slot with the per-basis up deflection schedule and the note 77 pass-through guards | E | L / M | #437, #441 |
| 17 | **Accelerated roll 100/75 as two wing loads on the full airplane, reacted by the whole airplane's roll inertia** (#440) | The per-side wing air factor in the balanced case with the lumped couple retired, one whole-airplane roll acceleration for wing chain and deck, both hands, and the interface loads stated in the report | E | L / M | — |
| 18 | **25.349(b) unsymmetrical gust, 100/80: a released wing case and a full-airplane balanced case, both hands** (#439) | Design note 79 (AGREED 2026-11-26), then the positive and negative 100/80 gust as wing slots and as handed full-airplane cases with a per-side wing factor, stated in the report | E | L / L | #410, #437, #440 |
| 19 | **Flaps-down slipstream and head-on gust on the airplane, 25.345(b)** (#494) | Design note first, then the head-on gust and propeller slipstream as separate balanced flaps-down cases at load factors up to 1.0 on the Part 25 basis | V | L / L | #491 |
| 20 | **Ground-case fuselage station distribution** (#31) | Per-station shear/bending/torsion for the ground family on the fuselage beam, its own envelope beside the flight one and never merged with it, each station naming its ground case | V | L / M | a frame-sizing consumer; design note first |
| 21 | **The cabin differential is stated per subcase and applied nowhere (amends D-24; ruled on #445)** (#456) | A design note amending D-24; one entered differential; the statement in the deck and report naming the pressure cases the stress team adds | V | L / M | the D-24 amendment note at AGREED |
| **B16 — 0.15.0: control surface and control system loads for powered controls (moved from 0.14.0 by the re-cut of 2026-12-30, #500; notes 83, 84, 85)** ||||||
| 22 | **Aileron hinge moment: integrate the hinge moment for every wing load case and for the two AILERON pressure cases** (#375) | Note 83 step 1: one hinge-moment owner for aileron, elevator, rudder and spoiler in every case, with its closure gate | V | L / M | note 83 (PROPOSED); #441 |
| 23 | **Powered controls: actuator definition, capability curve, blowdown and operational sizing cases** (#457) | The actuator slice per surface, the hinge moment available, the blowdown angle and the operational sizing cases with the one that governs; the spoiler as a surface loaded from its actuators | E | L / M | #375, #441 |
| 24 | **Powered controls: control system loads and ground gust (25.395, 25.415)** (#458) | Per-actuator loads by direction of drive: maximum output, the 125 % rule, ground gust, stop loads and the per-flight confidence test | E | L / M | #457 |
| 25 | **Powered controls: the failure-state list and the 25.302 factor family in the safety-factor table** (#459) | A failure-state list per surface and a 25.302 family in the governing safety-factor table, Figure 1 and Figure 2, every case classified | E | L / M | #457 |
| 26 | **Powered controls: the aileron-on-hinges deck and the load conditions stress needs** (#460) | Each aileron case as a condition and a deck subcase on released hinge nodes with actuator springs; no deflection printed | V | L / M | #458, #459 |
| 27 | **The aileron's own lift increment is not distributed** (#14) | The aileron's lift on the wing in every wing case that deflects it, so the aileron release can deliver an envelope beside it (note 84 D-84.13) | V | L / M | #440 |
| 28 | **The aileron loads release: a separate document for stress; control-surface sections leave the airplane report** (#461) | `sloads release aileron`: sizing cases, system and surface cases with their own ids, wing cases cited by id, compliance summary; limit, factor and ultimate printed | E | L / L | #375, #457 to #460, #14 |
| 29 | **Wing cases for the aileron failure states: 1 g level flight, hardover, recovery and float, each at its 25.302 factor** (#462) | Level-flight slots `W-15`, `W-16` and failure wing cases in `W-80`…`W-99`, each stating its failure state's factor | E | L / M | #441, #437, #440, #14, #459 |
| 30 | **Elevator on powered controls: define the critical control system and control surface cases** (#463) | A design note with the elevator's case set at the aileron's depth, then the elevator loads release | E | L / L | design note first; #375, #457 to #459 |
| 31 | **Rudder on powered controls: define the critical cases (three actuators)** (#464) | A design note with the rudder's case set, including sizing at VA and VF and the one-actuator crosswind landing case, then the rudder loads release | E | L / L | design note first; #375, #457 to #459 |
| 32 | **Spoiler on powered controls: define the critical cases** (#465) | A design note with the spoiler's case set and a fixture, then the spoiler loads release | V | L / L | design note first; #457 |
| 33 | **Control surface jam, 25.671(c)(3): close the deferral** (#466) | The owner's choice among the three options the release states; jam cases with ids and factors if chosen | V | M / S | #461 |
| 34 | **Capture the control-system rule text in `reference/`; confirm three audit rows held from memory** (#467) | Verbatim captures of 25.391 to 25.415, 25.671, 25.672, 25.683 and 25.1309; three audit rows re-read against the text | V | S / S | none |
| **C — 1.0.0: early loads, FAR 23 and FAR 25, documented (re-described 2026-11-21, #435; gate: a colleague runs a GA6 and an ATR-class case from the README in an afternoon and finds the validation record for any number in a minute)** ||||||
| 35 | **sconfig R2: Accept a seed (partial) project and derive the rest on load** (#349) | The input contract completed for any writer: CG cases, derived fields and validation derived on load; design note first | V | L / M | #348 |
| 36 | **sconfig R3: Migrate every published schema version, seed projects included** (#350) | Every published schema version loads and migrates; seeds included; sconfig never migrates | V | M / M | #348 |
| 37 | **The printed report is built on the project as entered, so it shows Part 25 and power-on loads and matches the deck** (#489) | Design note first (it reverses OR-43 and G-OR-6), then every load the report prints for a case id equals the deck's, or the page says why; Part 25 rows printed; `ga6_normal` unchanged | V | L / L | #482; design note |
| 38 | **One Mach-correction owner for wing and tail, finite-wing form; the downwash constant 36 → 36.48 (review P-4)** (#415) | A single compressibility owner used by FLTLOADS and SELECT, with a guard that no module scales a slope on its own | V | M / M | — |
| 39 | **Control effectiveness outside the chart: the cubic at small area ratios, the elevator factor above 1 (found by #453)** (#454) | Each finding ranked by rule 6 on the shipped fixtures, then corrected with a register entry or parked with its number; a warning when an area ratio is outside the chart | V | M / S | — |
| 40 | **Directional stability and the body's share on the Aerodynamic Data page** (#390) | The page block, the flag primary, the OEI sensitivity term off by default; note 33's section | V | M / M | #226's number |
| 41 | **VSPAERO tools for sloads inputs: a model generator, an importer, and the T-tail rolling moment's two coefficients** (#455) | The generator and importer in `scripts/`, the stabiliser rolling moment measured for sideslip and rudder, and two optional fields that default to today's values | V | L / M | note 51 amendment at AGREED |
| 42 | **Appendix A printed results with no home in the report and no registered exclusion** (#246) | Each added or registered as an exclusion beside the others, walked with the owner | V | M / S | owner decisions |
| 43 | **The load-case index carries no loads for 344 of 347 rows** (#209) | A decision on what the file is, then the columns to match it — the candidate being that it becomes an index in name as well as in fact, with the per-element files carrying the loads. D-56.1 moved the case index into `report/tables.py`; its six load columns still come from `report/render.py`'s `load_cases_to_rows` and the file itself from `io.py`'s `load_cases_csv`, so the decision touches three owners | V | M / M | a decision on the file's purpose |
| 44 | **The oracle prints an aileron deflection schedule the module does not publish** (#305) | One `LoadValue` per deflection on `AileronResult`, the p200 figures as the oracle (±0.1 %), §7 printing them | V | M / S | — |
| 45 | **Split the four maintainability-index-0 modules** (#398) | `oracle_sections.py`, `io.py`, `mass_distribution.py`, `validation.py` split with every gate value unchanged | V | M / M | — |
| 46 | **Calc-side function size (CH-8)** (#17) | Split when touched; the view functions wait for the page-by-page GUI reviews. `_manifest_rows` 131, `landing_reactions` 276, `envelope` 195, `build_tail_span` 176 and the three `balance` assemblers stand | V | S / S | — |
| 47 | **mypy strictness ratchet** (#19) | `sloads.export.*`, `sloads.io`, then `sloads.modules.*` added to the `[[tool.mypy.overrides]]` list and narrowed to zero under ST-4; then `warn_return_any`/`disallow_any_generics` toward `--strict` | V | S / S per stage | — |
| 48 | **The calc-purity contract is prose plus scattered guards** (#357) | Verify no equivalent gate exists (close as no-op if one does); else an AST test over `sloads/`: no `streamlit`/`app_shell`/`oracle_app` import, no I/O outside `io.py`/`report/`/`export/`, new modules layer-assigned | V | S / S | — |
| 49 | **`PROGRAM_SPEC.md`'s per-module I/O tables are hand-written and can go stale with CI green** (#358) | The inputs/outputs tables generated from the code-owned field registry and result keys, with a regenerate-and-compare drift guard; prose stays hand-written | V | M / M | — |
| 50 | **`solo_close.sh` verifies fragment existence, not tier content** (#185) | The preflight enforcing the checkable closure obligations and validating the subject it writes | V | M / M | — |
| 51 | **130 test files carry a `sys.path.insert` shim** (#340) | Every shim deleted and a guard in `test_ci_conformance.py` refusing one | V | S / S | — |
| 52 | **The 0.8.8 structural gates have five probed blind spots** (#345) | Each gate widened to its blind spot, with the synthetic violation as its test | V | S / S | — |
| 53 | **Test-debt remainder from the 0.8.8 pre-release review** (#346) | The VC rows pinned, the decorator removed, the three patterns made exact | V | S / S | — |
| 54 | **Whole-pipeline-per-assertion tests, re-aimed at the coverage leg** (#92) | The repeated-pipeline shape gone from the coverage leg's `--durations`; the local command stays the clause's datum. **No `slow` marker** — `00_program_overview.md` §Testing states why | V | S / S–M | — |
| 55 | **The oracle form reaches into a `field_registry` private** (#130) | `field_registry` exposes the lookup publicly and `row_class` calls it; the private stays private | V | S / S | when `field_registry` is next touched |
| 56 | **Review 2026-08-10 unscheduled findings m3–m13, m15–m18 + NITs** (#18) | Swept opportunistically (practice 4) or promoted individually | V | S / S–M | — |
| 57 | **D-5 — Appendix B twin fixture (blocks parked L-9)** (#20) | The decision recorded; the fixture built or the exclusion registered | E | M / M | owner decision |
| 58 | **Mach-capped balanced points publish past-fit extrapolated coefficients with no marking** (#32) | The extrapolated points marked in every output that carries them | V | M / M | — |
| **D — 2.0.0: toward near-final FAR 23 loads (given a meaning 2026-11-21, #435; design note and a named consumer before any item starts)** ||||||
| 59 | **No inbound channel for an externally computed load distribution** (#279) | An agreed import contract, the channel, and the imported-against-computed overlay as its first consumer | V | L / M | a design note at AGREED first |
| 60 | **Sourced windmilling-propeller drag at the fine-pitch limit (ESDU, Torenbeek Ref. G-100) (review A-3 remainder)** (#421) | The sourced drag replacing the placeholder, ranked by rule 6 against the OEI yaw case | E | M / M | design note first |
| 61 | **Per-tank fuel burn order for the corner solver, fuel vector and G-5 burn-down (note 76 Q3)** (#425) | The burn order as a project field, the corner solver and G-5 honouring it | V | L / M | note 76 |

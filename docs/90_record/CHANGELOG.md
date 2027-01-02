  # Changelog

All notable changes to **sloads** (the FAR 23 LOADS replication and
initial-concept distributed-loads tool) are documented here.

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

**Live cycle only.** This file holds `[Unreleased]` plus the two newest release
blocks; older ones roll into frozen, do-not-edit archives at a cut (note 61
CV-5): 0.8.7 back to 0.8.4 are in
[`CHANGELOG_to_0.8.7.md`](CHANGELOG_to_0.8.7.md), 0.8.3 in
[`CHANGELOG_to_0.8.3.md`](CHANGELOG_to_0.8.3.md), 0.8.2 and everything before
it in [`CHANGELOG_to_0.8.2.md`](CHANGELOG_to_0.8.2.md).

---

## [Unreleased]

## [0.13.0] — 2027-01-02

### Breaking

- **Every analysis case type owns its safety factor (#497, tier L, 2026-12-30).**
  A load type table gives each case type its Part 23 and Part 25 paragraphs and
  factor. A case naming no load type is refused. A project edits a factor per load
  type (schema v90). The case index gains a `Load type` column.

### Added

- **Critical flaps-down wing and tail conditions are airplane cases in the LRA deck (#491, tier L, 2026-12-29).**
  Landing section data gives the wing its flaps-down span load. `ga6_normal` and the ATR carry it;
  the ATR's flap panel loads move with its 27 degree flap and 150 kt VF. Existing cases are unchanged.

- **A limitations register and a method map are generated (#502, tier M, 2026-12-31).** `LIMITATIONS.md` lists every open case sloads does not deliver, each an issue with its effect and what closes it. `METHODS.md` lists each method with its function, cited sources, chapter section and tests, after the theory introduction. Design note 91.

- **The airplane's mass is exported on the LRA beam's own grids (#483, tier L, 2026-12-26).** New `<name>.lra_mass.bdf` (CLI `lra_mass`, Beam Model page): the balanced cases' masses, one `MASSSET` per payload case (note 86). Loads change only where several wing panel rows sit at different stations: each spreads about its own CG. A case missing a base row is refused.

- **A generated scorecard and a guard on the approved corrections (#540, tier M, 2027-01-01).**
  `docs/60_guide/SCORECARD.md`, written by `scripts/scorecard.py`, states per example what runs to the solved deck, its cases, worst residual and validation layers; `tests/test_approved_corrections.py` holds the register to the code's `§<key>` citations both ways.

- **`sloads assess` runs a stated flight case (#535, tier L, 2026-12-31).** A case set, a JSON list, states each case's manoeuvre, speed, altitude, load factor, configuration, power and weight case. The command writes a case table, the wing loads and an LRA deck, ids `ASM-nn`, headed not released. Flight, symmetric cases only.

- **The LRA deck carries the critical tail and fuselage conditions (#490, tier L, 2026-12-27).**
  Balancing, manoeuvre and gust tail loads are balanced cases, up and down; a fuselage condition is
  one, or names the wing case it repeats. A condition on a loading the weight items cannot produce
  gets a stated substitute. Existing cases are unchanged.

- **The whole-program review of 0.13.0 is on record (#501, tier M, 2026-12-31).** Four slices, three independent reviewers each, on calculation, data flow and output. The LRA deck's load values were found right; six critical and nineteen major findings in the package files, the report and edited inputs are filed as #504 to #528.

- **Fuel lies in its tank: a fuel row names a `FuelTank`, which places it in the CG and spreads it along the wing or body (#111, tier L, 2026-12-27).**
  Loads, mass deck and CG share it. A row naming no tank stays a point and says so. Baron and ATR tanks are assumed; their payload is re-placed. Schema v87.

### Changed

- **Results-affecting changes in 0.13.0 (#414 D-11, tier S, 2027-01-02).** Deck: fuselage structure spread (#486) raises aft-body bending 9 to 26 % and shear 9 to 37 %; tail mass on the tail (#485) lowers `ga6_normal` tail-root bending 15 %; tanked fuel (#111) moves one `atr42_300` root torsion 23 % of its envelope; #487 fin +11 %, checked tail −18 and −23 %; #509 `concept_heavy` aft bending +26 %; #510 fin gust −3 to −5 %; #519 0.7 %; #508 torsion 0.9 %; #483 none. Package files: #506 `ga6_normal` elevator loads −87 to −147 lb and 18 to 129 lb; #493 jet HT-01 −12 %; #518 root shear 19 to 71 %; #514 11 to 12 %, stored slices only; #522 restores the `atr42_300` VD engine-out case. Case identity: #507 withholds four `baron_58` fuselage cases; new #490, #491, W-51 (#526), W-76 to W-79 (#495); Part 25 engine cases from EM-50 (#482).

- **The certification basis is one project field, stated in every deliverable (#441, tier L, 2026-12-21).** `certification_basis` (`part23` default, `part25`) replaces `include_far25`; schema v85 migrates it, and the Mach-margin dive speed moves to Part 25. Part 25 needs category C. The methods statement names the Part 25 rows applied, or a Part 23 airplane's exceeded limits (design note 80).

- **Checked-manoeuvre, side-gust and engine-out loads use the pitch and yaw inertia of each payload case's own masses (#487, tier L, 2026-12-28).**
  Engine failure is run at every FLIGHT case. On the ATR, VD fin load +11 %, checked tail loads -18 and -23 %. `rod_estimate` keeps the original method and Appendix A's loads. Schema v88; Imperial digests move.

- **sloads documents itself on the ssize and sprelim pattern (#414, tier M, 2027-01-01).** Design note 91's four steps shipped: the limitations register and method map (#502), the scorecard and the corrections guard (#540), and the chapters on one form with *When sloads stops* (#541). Review findings D-4, D-7 and D-9 to D-13 are closed.

- **The 25.341 dynamic gust is measured and ranks above the method's error bar (#432, tier M, 2027-01-01).** On `atr42_300` the rigid tuned gust is 7–17 % below the delivered Pratt load; the flexible response is unconservative at engine mounts and wingtips. Ruled out of scope for sloads: sbeam's analysis. The regulation is saved verbatim. No delivered load moves.

- **Design note 92 is shipped (#531, tier L, 2026-12-31).** Every case id is a key a delivered table answers (#533); a wing case a project enters is a name (#534); `sloads assess` runs a stated flight case (#535). The owner ruled at build that the V-n case number is the run id, so no new id series was added.

- **Every case id is looked up in a delivered table (#533, tier M, 2026-12-31).** The case index states the V-n case number of each case taken from a flight condition, the key of its row in `vn_conditions.csv`, which now names the mass case. No new id series; no load moves.

- **Fuselage structure is spread along the body in the fuselage loads, the balanced cases and the mass deck (#486, tier L, 2026-12-27).**
  Tag the row's carriage `PANEL`; older files spread nothing until tagged. Weight and CG are unchanged; fuselage shear and bending move, most on the ATR. Project schema v86: carriage may be blank.

- **The review process states how the independent review of P1 §8.2 is run (#478, tier S, 2026-12-30).**
  `CODE_REVIEW_PROCESS.md` §8: when the review runs, what the fresh reviewer is and is not
  given, what it returns, how findings are filed and where the review is recorded; a
  whole-program review uses three reviewers per slice.

- **The vendored conformance test and manifest are sstandards P1.1, and `close.sh` has a tests-only gate (#481, tier M, 2026-12-12).**
  A change set of test files only runs lint, types, the guard files, the changed tests and
  the tests that name them, not the suite. Its push still runs CI.

- **The development plan is re-cut (#500, tier S, 2026-12-30).** 0.13.0 takes no new
  capability and becomes a reviewed baseline: known defects, a critical review of the
  calculation, data flow and output (#501), and documentation on the ssize and sprelim
  pattern. The unbuilt Part 25 features move to 0.14.0; powered control loads move to a new 0.15.0.

- **The sbeam pin moves to `8033a18` (#484, tier M, 2026-12-26).** "SOL 103 reads
  massless directions on a scale round-off cannot reach". Normal modes now solve
  offset `CONM2` masses with no rotary inertia and honour `MASSSET`. The round-trip
  gate passes on it.

- **Tail mass and the balancing tail load sit along the tail in every balanced case and the mass deck (#485, tier L, 2026-12-26).**
  Wing and tail strips carry their chordwise inertia, and wing point masses keep their entered inertia. Totals are unchanged; tail root bending, angular accelerations and their loads move.

- **Every theory chapter is on one six-section form (#541, tier M, 2027-01-01).** Each method section names its code on a `Code:` line, and the gate now blocks. Worked examples are checks a test runs. Chapter 12 (control surfaces) is new; chapter 11 walks through the deck. Records moved to `90_record`. The troubleshooting page is *When sloads stops*.

- **Tidy-up before the 0.13.0 cut (#542, tier M, 2027-01-01).** Seven docstrings state the present; control surfaces is chapter 11 and export chapter 12; correction keys follow one rule; the ch06 record names its commits; the report introduction points to the deck's CERTIFICATION BASIS line; a blank flap gust factor is ruled; acrobatic is parked. No delivered load moves.

### Fixed

- **A number standing in for a missing value states why, or refuses (#477, tier M, 2027-01-01).** A deleted table or coordinate is named on load; a wrong-length coordinate and a zero slope, time step or landing weight are refused by field; a chosen design speed replaced by its minimum is stated. Each numeric fall-back carries `# default: <why>`, guarded.

- **An input field a project file lacks is named, never read as zero in silence (#515, tier M, 2026-12-31).** A deleted rudder travel delivered a 0 lb sudden-rudder load. Loading now warns with every absent field, a field with no default is refused, and a zero rpm with a propeller is refused.

- **The fuselage load on the wing is the body beam's reaction (#519, tier M, 2026-12-31).** Everything the wing carries in the case's loading comes off: structure, wing fuel, wing-mounted engines and gear. The printed value stood 44 % (`atr42_300`) and 89 % (`baron_58`) above the reaction, and F-01 was not the largest. An approved correction: `ga6_normal` moves 0.7 %.

- **A case states the paragraph of its load type for the project's basis (#498, tier M, 2026-12-30).**
  The case index, the load files and the report's case tables print the Part 25
  paragraph on a Part 25 project where the load type has one (`VT-30` on the ATR:
  `25.367(a)(2)`), else Part 23. No load value or safety factor moves.

- **The checked-manoeuvre tail increment acts at the 50 % chord (#506, tier M, 2026-12-31).** SELECT put the 23.423(b) increment on the 25 % chord load, so the chordwise pressures, elevator load and tail torsion of HT-05 and HT-06 were wrong. The split follows Reference 1 p. 74 and is tested from the project file against Appendix A p. 237.

- **The configuration page reads the resolved tail (#539, tier S, 2027-01-01).** Its stability estimate and mass-station seed read the typed tail area and 25 %-MAC station raw; blank, with the tail drawn, the five stability rows vanished unstated. They now take the drawn tail's value, as the loads do (one resolver, `_resolved_tails`).

- **The coverage table no longer lists six gaps no input can close (#469, tier M, 2026-12-21).**
  Five general paragraphs are covered through the rows their 14 CFR text names, printed in the
  reason column; 23.407 is out of scope (pilot-effort loads, 23.397). Text captured in
  `reference/14CFR_23_general_paragraphs.md`.

- **The deck names a case family an absent input empties (#523, tier M, 2026-12-31).** Without the landing gear, or the one-engine-out slice on a twin, every ground or engine-out case left the LRA deck with no word. The deck's record now names the family and the field, and the command line warns. `concept_regional_jet`'s deck states its missing engine-out cases.

- **Delivered files state the right paragraph and what their rows are (#511, tier S, 2026-12-31).** Part 25 engine-out rows and deck comments cite Part 25. Applied-load files say a row is not the deck card, the wing file is one wing, the fuselage wing reaction is named, and a T-tail fin root table omits the tip set.

- **An edited safety factor is the one every table and sentence states (#528, tier M, 2026-12-31).** The report's two engine-out tables printed the regulation's factor beside an edited one, and fixed sentences stated 1.5. ONENGOUT's cases take the governing table's factor, the notes read their rows, and the deck says an entered factor is entered.

- **The engine applied-load file states the deck's loads (#504, #505, tier M, 2026-12-31).** `engine_applied_loads.csv` gave zero gyroscopic moments on three of four sign combinations, and thrust, vertical load and torque with the sign opposite to its airplane axes. Every row is now resolved by the owner the deck uses. The deck was right.

- **One-engine-out and the tab fly the design speeds (#522, tier M, 2026-12-31).** Both read the entered VC and VD, so a blank VD dropped the engine failure's VD condition, the governing one on `atr42_300`, and an entered VC below the minimum was used unraised. They now read STRSPEED's speeds, as the aileron and flap do.

- **An entered wing case value the deck does not fly is stated (#527, tier M, 2026-12-31).** PHAA entered at 130 kt moved the wing files 26 % and left the deck at 117.5 kt, unsaid. The deck, the case index and a warning now state each entry. `ga6_normal` enters names only, as the other examples do.

- **Every method is cited, explained and tested (#503, tier M, 2027-01-01).** Each of the 90 methods' descriptions cites its source and printed page, or says it is derived by hand; each is named on a chapter's `Code:` line and by a test. The method map now blocks on all three. Three chapter 4 citations are corrected.

- **A trim that cannot be reached is flagged in the report and the deck (#521, tier M, 2026-12-31).** The flags of design note 73 were calculated and reached no delivered file. They are now in the notes of the wing, tail and fuselage condition tables, and under each deck case header as `$ NOTE:` lines. No load moves.

- **The four minor findings of the flaps-down review are fixed (#495, tier M, 2026-12-30).** Each flaps-down wing slot on a lost loading has its own substitute at a fixed id, `W-76` to `W-79`. The swept span load at CL 0 is the basic load, not zero. A new warning compares the flap's drag in the two landing data sets.

- **A fuselage case with no loading of its own is no longer delivered (#507, tier M, 2026-12-31).** On `baron_58`, F-02, F-04, F-51 and F-53 carried the fuselage masses of every weight row, 15,456 lb on a 4,200 lb point. They are now withheld; their substitutes are delivered and the applied-load file names each pair. The deck was right.

- **A tail's 50 % chord station is checked against the drawn tail (#493, tier M, 2026-12-28).**
  A typed `xt50` or `xv50` more than 1 % of the mean chord off the drawn quarter chord warns. The
  regional jet example's `xt50` was 11.5 in too far aft; correcting it moves that example's tail
  loads.

- **LIMIT or ULTIMATE is the load type's class (#516, tier M, 2026-12-31).** The deck's basis sentence, the `-ULT` marker and the report's banner asked whether the factor was 1.0, so PHAA edited to 1.0 was delivered as already ultimate. They read `safety_factors.is_ultimate`; a guard forbids a comparison with 1.0 in the exporters and renderers.

- **The five minor findings of the load type register review are settled (#499, tier S, 2026-12-30).**
  Four register entries and the report table's six columns are kept by ruling; the table
  is retitled; an unknown load type is no longer read as missing inputs; an engine-mount
  load with no factor is refused; three gates gain independent tests.

- **The mass-properties table states the inertia the mass deck carries (#512, tier M, 2026-12-31).** On the distributed basis each loading's row took the weight items as points, 27 to 66 % under the LRA mass deck on the ATR. Rows now carry the placed masses' tensor; the ceiling row keeps the printed oracle's sum.

- **The package's case index and load files match the deck (#482, tier L, 2026-12-26).**
  They are built on the project as entered, not the FAR 23 reduction. Part 25 engine cases are
  numbered from `EM-50`, so an id means one case on either basis; earlier Part 25 decks keep
  the old numbers. Each file states its project and basis.

- **Printed oracles typed into tests are scored from the project file (#530, tier M, 2027-01-01).** Fin, horizontal tail, balancing, flap, aileron, derived wing-case, landing-CG and lift-polynomial figures run end to end from `ga6_normal`; the fin page's disagreement with SELECT, the flap gust factor's source and the figures no project can reach are recorded in the tests.

- **Quick Reference Guide citations give the printed page (#479, tier S, 2027-01-01).** Every MSC Nastran 2024.1 QRG citation in the export code, its tests and the theory sources table now gives the printed page, each read from the copy (the offset is 32 to 34, not a constant 33). Deviation P-SL4 is withdrawn.

- **The report's fuel basis is the entered project's (#520, tier M, 2026-12-31).** It was built on the cut-down copy the report runs, so `ga6_normal`, with 480 lb of usable fuel entered, read "no usable fuel is entered" and listed zero-fuel cases as run. It now reads as the case index of the same package does.

- **Every case states one safety factor, and no text says it is applied (#496, tier M, 2026-12-30).**
  The case index gains an `SF` column. A T-tail load induced by the ultimate
  engine-failure case states 1.0 in every view. A printed note and the engine
  chapter no longer say loads are multiplied by the factor.

- **The side gust uses the regulation's lateral mass ratio (#510, tier M, 2026-12-31).** 14 CFR 23.443(c) multiplies by (K/l)²; SELECT.BAS divides, which held the alleviation factor at 0.88. The fin's side gust load falls 3 to 5 % (`ga6_normal` 604.2 to 585.7 lb). An approved correction; the printed 604 lb is still reproduced with the program's form.

- **A stored envelope or loads slice in a project file is not read (#514, tier M, 2026-12-31).** The loader took a stored V-n matrix as it stood, so inputs changed in the file left every flight load at the old values, 11 to 12 % off, with no message. Both slices are now derived from the inputs; loading warns.

- **The stored mass slice is the same on every platform (#532, tier S, 2026-12-31).** One yaw inertia of `concept_regional_jet` differed in its last bit between macOS and linux, so CI was red from #512. The slice is stored at twelve significant figures; no delivered load moves.

- **The fuselage beam takes the tail load where the tail joins the body (#509, tier M, 2026-12-31).** The load acts on the trim station and enters at the horizontal tail attachment, or the fin root on a T-tail, as a force and couple; with no tail geometry, at the trim station. `concept_heavy` aft bending was 26 % low.

- **The horizontal tail's root table states the heavier half of a handed case, named (#518, tier M, 2026-12-31).** The root pick was a tie that list order gave to the port side, so 23.427 and induced-roll cases read 19 to 71 % low in root shear. The table has a Side column and names its cut.

- **The up-aileron load is filed under its own case (#526, tier M, 2026-12-31).** `aileron_loads.csv` carried both throws under W-50 with the down throw's factor; the up load now states W-51 and the AILERON UP factor, and `case_index.csv` has its row. It is the larger aileron load on `atr42_300` and `baron_58`.

- **The validation status script runs on pytest 9.2 (#492, tier S, 2026-12-28).**
  `scripts/build_validation.py` imported a private pytest module that 9.2 moved; it now takes the
  comparison class from `pytest.approx` itself. A test installs, exercises and removes its
  recording wrappers.

- **What a project leaves out is stated (#538, tier M, 2027-01-01).** A project with no tail section, weight envelope, aileron, flap or tab input, no `geometry.parametric`, or an empty wing twist, drag or moment table delivered a changed package in silence. Each is now one sentence in the page warnings, the deck header and the case index.

- **What a zero means is stated per field (#537, tier L, 2027-01-01).** Every numeric input carries its ruling on the field registry (design note 93). A zero that is never a value (a tyre diameter, a tail area with no tail drawn) refuses the package, the deck, the printed report and `sloads assess` by field; its page warns.

- **The whole-program review's minor findings are fixed (#529, tier M, 2027-01-01).** A deck past the 2.5 % residual acceptance is refused by case. `gear_loads.csv` holds the port main wheel. The checked pull-up moment is nose-up positive, an approved correction. Deck titles carry the hand and are ASCII. No delivered load moves; the turbofan torque item is deferred.

- **The wing files and the deck carry one wing torsion (#508, tier M, 2026-12-31).** The wing chain centres the panel mass on the entered wing item, as the deck does, where it kept WINGINER's 50 % chord line. `atr42_300` W-01 root torsion differed by 81,706 lb-in, sign reversed. Approved correction: `ga6_normal` torsions leave Appendix A by 0.9 %.

### Removed

- **A wing case a project enters is a name (#534, tier L, 2026-12-31).** The typed load factors, CL, speed and V-n case number leave the project file, the GUI and the field list (schema 91); an older file opens and names each value dropped. Wing files and deck compute a case at one V-n point. No example's load moves.

## [0.12.1] — 2026-12-11

### Changed

- **Sources are cited by sstandards register key (#475, tier M, 2026-12-10).**
  `20_theory/00_sources.md` lists the keys sloads cites and its local names (*Reference 1* is `MCMASTER-1996`);
  the register is vendored beside it and both are in the book. Existing citations are unchanged.

- **The close script is `scripts/close.sh` and meets sstandards P1 §5 (#473, tier M, 2026-12-10).**
  Renamed from `solo_close.sh`; `--tier` is required and must agree with the fragment, the issue number is
  required, and the commit subject ends `(#N, tier X)`. `--suffix` and `--date` are gone.

- **The docs tree meets sstandards P1 §10.1 and the book holds only `60_guide` and `20_theory` (#474, tier M, 2026-12-10).**
  `generate_data_dict.py` moved to `scripts/`, `60_guide/img/` to `figures/`, and the GUI user guide and data
  dictionary to `60_guide/`; the project guide and conventions left the book.

- **The process standard is vendored and `DEVELOPMENT_PROCESS.md` points at it (#476, tier S, 2026-12-10).**
  sstandards P1 sits unedited at `docs/10_standard/00_process_standard_P1.md`. The development process keeps only
  what P1 leaves to sloads: the one-collaborator setup, the multi-developer flow and the handoff command list.

- **sloads follows sstandards process P1, handoff profile (#471, tier M, 2026-12-11).**
  `CLAUDE.md` is re-cut to the P1 contract and imports the vendored standard; its deviations register has four
  rows. The vendored conformance test passes, and a new guard holds the calc package free of front-end imports.

- **Results that move in this release, in one place (#414 D-11, tier S, 2026-12-11).**
  None. 0.12.1 adopts sstandards process P1: documents, scripts, the lock file and guards. No delivered load, mass or case identity changes.

- **The developer environment is built from a committed `uv.lock` (#472, tier M, 2026-12-10).**
  `uv sync --locked --extra dev` builds `.venv` (sstandards P1 §11); CI still installs unpinned (#129)
  and gains one `uv lock --check` step so the lock cannot drift from `pyproject.toml`.

### Fixed

- **The validation matrix's summary links reach their sections (tier S, 2026-12-08).** The generator wrote each anchor with hyphens where the heading keeps underscores, so the book's strict build failed on the 0.12.0 release pull request. Fixed in `scripts/build_validation.py`, with a guard that every in-page link of the matrix names a heading.

## [0.12.0] — 2026-12-08

### Added

- **The sidebar airspeed converter takes and gives a Mach number (#80, tier S, 2026-12-07).** "Mach" joins KCAS, KEAS and KTAS in the "is" selector, and the result table gains a Mach row. Both directions use `constants.eas_to_mach` and `mach_to_eas` on the suite's atmosphere, so the tool agrees with the Mach-limit page. Display only.

- **Design notes 83, 84 and 85 at PROPOSED, and band B15 opened for 0.14.0 (tier S, 2026-12-08).**
  Control surface and control system loads for powered controls: the method, the aileron loads release, and the wing cases its failure states need. Thirteen rows (#375, #14, #457 to #467); #468 joins B13; later rows renumber.

- **Design note 77 agreed: the 25.349(a) zero-g rolling condition gets its own wing slot (#437, tier S, 2026-11-25).**
  No code. The note sets the labels, slot `ZROL` (`W-11`), the Part 25 deflection at VD and three pass-through guards; the up-going aileron side is split out as #438 with its backlog row.

- **Design note 78 agreed: the up-going aileron side of the steady roll gets wing slot `TORU` (#438, tier S, 2026-11-25).**
  No code. Part 25 basis only, a nose-up increment of 0.01 per degree of up deflection, a lift tie-break, and note 77's pass-through guards.

- **Design note 79 agreed: unsymmetrical wing cases are two wing loads reacted by the whole airplane (#439, #440, tier S, 2026-11-26).**
  No code. The 25.349(b) 100/80 gust and the 100/75 accelerated roll get per-side air loads, a whole-airplane roll acceleration, a load factor solved for lift, both hands and stated interface loads.

- **Design note 80 agreed: the certification basis is one project field with one owner (#441, tier S, 2026-11-26).**
  No code. `Project.certification_basis` (Part 23 or Part 25) replaces `include_far25`, stays separate from the category, and is stated in every deliverable with the Part 25 rows built; #437, #438 and #411 now depend on it.

- **Design note 81 agreed: the exported decks become standard NASTRAN bulk data (#436, tier S, 2026-12-04).**
  No code. Payload cases become MSC mass combinations, `SUBCASE` ids ascend, `CONM2` inertias move to their continuation line, pyNastran reads every deck in CI, and the sbeam pin moves to v0.4.2.

- **Design note 82 agreed: the project file gets a generated JSON Schema (#351, tier S, 2026-12-04).**
  No code. #348 is cut to a generated schema, unit and class columns in the data dictionary, mass results rebuilt on load and a warning naming dropped keys. #351 folds into it.

- **The project file has a generated JSON Schema, `schema/project.schema.json` (#348, tier L, 2026-12-05).**
  It states every field's type, unit, default and class, and the data dictionary shows the same. Loading now names any key it drops and rebuilds stored mass results from the weight rows. No load changes.

- **Concept-mode loads have one independent benchmark (#443, tier M, 2026-12-07).** The Schrenk
  span load is held to OpenVSP's VSPAERO on the ATR 42 wing: centre of lift within 5 %, local
  loading within 10 %; measured 0.4 % and 3 %. Chapter 4 records the model, input file and
  plots, and the validation matrix separates verification from validation.

- **A generated validation matrix, measured at each release cut (#413, tier M, 2026-12-05).**
  `docs/20_theory/VALIDATION.md` lists every printed figure each oracle gate
  asserts: page, printed, computed, Δ, tolerance and its reason.
  `scripts/build_validation.py` writes it; a guard keeps it on the latest
  release, so the tagged tree is the release's verification baseline.

### Changed

- **An absolute test tolerance wider than print resolution needs a reason (#449, tier S, 2026-12-07).**
  The tolerance guard reads `abs_tol` and helper allowances as it reads `rel_tol`: half the
  last written digit or ±0.1 %, else `# band:`. 27 sites tightened; case 202's deflection,
  tail angle and centre of pressure state their causes.

- **Backlog gains the 25.349(a) zero-g rolling condition in band B14 (#437, tier S, 2026-11-25).**
  A new row at priority 12 for the zero-g steady roll on the Part 25 basis and its release through SELECT to the wing cases; later rows renumber by one.

- **Backlog gains the unsymmetrical wing cases in band B14 (#439, #440, tier S, 2026-11-26).**
  Rows for the 25.349(b) 100/80 gust and for the accelerated roll as two wing loads reacted by the whole airplane; design note 79 is proposed for both; later rows renumber.

- **Backlog gains the absolute-tolerance guard in band B13 (#449, tier S, 2026-12-06).**
  A new row at priority 7, after the open oracle misses (#447): #304's guard extended to `abs_tol` and helper allowances; later rows renumber by one.

- **Backlog gains the repeated-build cost of a report build in band B13 (#452, tier S, 2026-12-06).**
  A new row at priority 6, ahead of the open oracle misses (#447), because it sets the time of the gate every close runs; later rows renumber by one.

- **Backlog gains the control-effectiveness follow-ups to #453 in band B14 (#454, tier S, 2026-12-07).**
  A new row at priority 23, after the tropopause item (#450): the small-deflection cubic at small area ratios and the elevator factor above 1 await a rule 6 ranking; later rows renumber by one.

- **Backlog gains the VSPAERO tools in band B14 (#455, tier S, 2026-12-07).**
  A new row at priority 24, after #454: a model generator and an importer in `scripts/`, and two optional inputs for the T-tail induced rolling moment that default to design note 51's values; later rows renumber by one.

- **Backlog gains five rows from the 2026-11-26 status review (#441, #443–#446, tier S, 2026-11-26).**
  B13: an independent concept-loads benchmark, one ATR fixture, the review collector. B14: the certification-basis field ahead of #410 and the fuselage decision; later rows renumber. `backlog_issues.py render --dry-run` prints each dropped row's issue number in full.

- **Backlog gains the AppTest timeout margin and the tropopause altitude (#451, #450, tier S, 2026-12-06).**
  #451 enters B13 at priority 6, ahead of the open oracle misses, because it fails the local gate at each close; #450 enters B14 after the unsymmetrical gust (#439); later rows renumber.

- **Statements a reader meets during the hold are corrected (#450, tier M, 2026-12-07).**
  The report's constants line points at the register for figures outside 0.1 %. The 35,332 ft tropopause is parked with its measured effect, 0.2 % on dynamic pressure above 35,000 ft. The theory sources say how to check a citation without the local references.

- **One ATR 42 fixture, `atr42_300`, carries the corrected values (#444, tier M, 2026-12-07).**
  It is the sconfig-sized build: n 2.61, VC 250, VD 312.5, the 25.361 and 25.371 engine cases on. `atr42_100` and `atr42_300_seed` are deleted. The solver gate and the worked example run on it, and its ATR pins move.

- **A release runs the full suite once, on the milestone pull request (#434, tier S, 2026-12-07).**
  Coverage and its 80 % floor move onto the pull request. The push to `main` skips the suite when its tree is the one that run tested, and `--check-main-run` verifies the match before a tag.

- **A report build, a page and a run of every module resolve the V-n matrix and the critical set once (#452, tier M, 2026-12-06).**
  `sloads/resolution.py` scopes one answer per build and refuses a project edited inside. An ATR report build falls from 11 s to 2 s and the gate from 19 to 11 minutes; no delivered number changes.

- **Every printed oracle has an independent physics closure beside it (#406, tier M, 2026-12-06).**
  Ten closures added (mass properties, envelope vertices, the 1976 standard
  atmosphere, tail and control-surface profiles, wing statics, the tail
  moment balance); `module_gates.py` names one per oracle module, or why none
  exists, and a guard refuses a printed figure standing alone.

- **Every Appendix A figure outside ±0.1 % now has a shown cause (#447, tier M, 2026-12-06).**
  The programs' truncated constants, print rounding, the approved wing MAC and FLTLOADS' balance bands account for all but three fin loads, which match ONENGOUT's chart coefficients and move to #453. Two register entries are amended with the measured shares.

- **The report says who adds the pressurization cases (#445, tier S, 2026-12-07).** The pressurization limitation now states that the stress team adds the operating-differential and relief-valve cases and their combination with these loads. Owner's rulings on #445: the ground-case fuselage distribution (#31) moves to 0.13.0, and the cabin differential will be stated per subcase, applied nowhere.

- **Results that move in this release, in one place (#414 D-11, tier S, 2026-12-07).**
  The one-engine-out fin load rises 7 % on the ATR 42 and 2.6 % on the Baron (#453). The ATR fixture is replaced by `atr42_300`, so every ATR number differs (#444). Deck formatting changes; no load, mass or case id does (#436). Nothing else moves.

- **Exported decks are standard NASTRAN bulk data (#436, tier L, 2026-12-04).**
  `SUBCASE` ids ascend, `CONM2` inertias sit in their own fields, payload cases are MSC mass combinations, and pyNastran reads every deck in CI. The sbeam pin moves to v0.4.2. No load, mass or case id changes.

- **Nine status-review findings closed: stale statements and one dead helper (#446, tier S, 2026-12-07).**
  `report.envelope_extremes` is removed; `safety_factors.uniform_factor` stays the same-basis owner. SELECT's rod inertias are cited as oracle-locked. Every example fixture has a sources register, with a guard. The mission wording, note 54's status and five comments match the code.

- **No test tolerance is looser than ±0.1 % without a reason on its line (#304, tier M, 2026-12-05).**
  75 loose tolerances are back at the band and three moved to print-resolution
  `abs_tol`; each remaining one states an approved correction, a numerical
  criterion or its open issue (#447). A guard refuses a new one with no
  reason.

### Fixed

- **The ATR 42 pages no longer run near the AppTest timeout (#451, tier M, 2026-12-06).**
  A wing, fuselage or tail page rebuilt the flight envelope per fin condition, built its post-run figures twice and the beam model per component; each is now built once, with no number changed. The timeout has one owner, `helpers.APPTEST_TIMEOUT_S`, with a guard.

- **The coverage table no longer credits 23.393 to `taildist` (#468, tier S, 2026-12-08).** Loads parallel to the hinge line are out of scope, with that reason printed. A guard requires every in-suite row to be cited by a shipped fixture; six rows that none cites are held as a pending list (#469).

- **The one-engine-out fin load runs on ONENGOUT's own large-deflection chart (#453, tier M, 2026-12-07).**
  It used SELECT.BAS's coefficients, 15 % below Dommasch fig 12:3: the ATR 42 fin load rises 7 %, the Baron's 2.6 %. Theory chapter 5 gains a control-effectiveness section with four figures. Imperial digest wave: every example (methods statement), twins' engine-out channels.

## [0.11.0] — 2026-11-18

### Added

- **A User guide link in the GUI sidebar opens the published book (#429, tier S, 2026-11-16).**
  It sits beside About on every page. The book and repository URLs have one
  owner, `sloads/_urls.py`, which `scripts/build_book.py` reads for the book's
  `site_url`; guards pin the sidebar, the README and the Pages address to it.

- **The GUI names the program and its release (#430, tier S, 2026-11-16).**
  `sloads vX.Y.Z` heads the sidebar on every page and the browser tab, both
  from `sloads.__version__` through `app_shell.components.PROGRAM_LABEL`;
  guards fail if either drifts or a GUI string types the version.

- **One Scope and limits page says what sloads covers and which way each omission errs (#431, tier S, 2026-11-17).** `docs/20_theory/04_scope_and_applicability.md` names each limit's owner and is linked from the book's Home, README, CAPABILITIES and the GUI guide, whose two pointers to the frozen 0.2.0 baseline now go to the validation rationale.

- **The user documentation builds as a searchable book for GitHub Pages (#427, tier S, 2026-11-10).**
  `scripts/build_book.py` stages the guides, theory, input-file reference and a new
  validation rationale page and rewrites out-of-book links; `docs.yml` builds it
  with Zensical and deploys from `main`. Guard: `tests/test_book.py`.

- **The user book works two airplanes end to end and answers the typical questions (#428, tier S, 2026-11-17).** Appendix A now runs `ga6_normal` through to the report; the new Appendix E runs `atr42_100` to its balanced beam deck. Their figures are generated from the examples, and the printed ones are held to the manual.

### Fixed

- **GUI warnings follow the SI toggle like the page beside them (#339, tier M, 2026-11-18).** Input-consistency warnings now state lengths, weights, forces and areas in the page's unit system instead of lb and in. An equality check's numbers print apart in either system.

## [0.10.0] — 2026-11-03

### Added

- **Balanced cases are flagged past the elevator stop, the tail stall or an entered fin stall (#404, tier L, 2026-11-02).** Design note 73 (review A-2, absorbs #353): stated in the report, the deck and a warning, never solved with. Schema v81 adds the stabiliser type and limits. The ATR stabiliser incidence is −1.0°. Imperial digests regenerated.

- **Payload corners seeded to note 75's rule, with a fuel vector per case (#422, #423, tier L, 2026-11-03).** Note 76: one solver builds MZFW and full-fuel corners and each limit point's real loading, never ballast; landing cases stay on the limits (Baron nose gear +4.4 %). The Weight/CG figure draws each case's fuel path. Imperial digests regenerated.

- **Power-on flight cases: `power_cases = "off_and_on"` re-balances each flaps-up V-n point at maximum-continuous thrust along the entered thrust line as a `-P` twin; the body beam carries its longitudinal inertia on every case (#226, #217, #218, tier L, 2026-11-03).** Default `"off"` reproduces Appendix A; note 21 §10.

- **A tag push builds the wheel and the sdist and attaches them to the GitHub release (#396, tier M, 2026-11-01).** `release.yml` refuses a tag that is not `_version.py`'s version, smoke-installs the wheel into a fresh venv, and creates the release from the changelog section (`scripts/release_notes.py`) when none exists; `workflow_dispatch` does the same for a tag already out, v0.9.0 first.

### Changed

- **Band B11 is re-cut at the October audit's items: the four colleague-usable rows (#395, #394, #396, #397) and two filed defects (#399, #400) enter at the band's head, ahead of the physics, and #226 is re-tiered S → L now that its measurement is in (backlog amendment, tier S, 2026-10-27).** No colleague has yet installed sloads from the README alone, and #397 — one clean install on another machine — is the audit's acceptance test for the band, so nothing else in 0.10.0 ships until it passes once. The six issues gain `tier:S` and `band:B11` labels and 0.10.0 milestones where they lacked them; #226 carries `tier:L`. The band is numbered densely, Pri 1–26, and band C follows at 27–34. No delivered load moves.

- **Band B11 is trimmed to its charter: #390 and #406 move to B12 (0.11.0) and #400 leaves the table (backlog amendment, tier S, 2026-11-01).** The directional-stability page block moves no delivered load; the per-module closure gate is the validation record's work beside #413; the sbeam-drift notification closes itself; #226 stays, ranked by its measurement. No delivered load moves.

- **Band B11 is walked and re-cut in work order: #226's rule-6 measurement first, then the Baron's crew row, the directional-stability block, SI warnings and the sconfig schema group, with the process and test-hygiene rows after (backlog amendment, tier S, 2026-10-21).** The owner placed the ten issues that moved to 0.10.0 without a band. #217 and #218 ride #226. #337, #390, #339, #348, #351, #340, #345 and #346 gain rows, and the schema group (#348, #355, #351, #356–#359) stays in 0.10.0 with #348's design note first. The band is numbered densely at its start, Pri 1–20. Band C keeps its ordinals. No delivered load moves.

- **The backlog table is a generated view and the record stops growing (#359, tier M, 2026-11-01).** `solo_close.sh` drops the closing row via `backlog_issues.py render`; history fragments retire and `00_completed_development.md` freezes; one ≤ 60-word fragment per closure; subjects ≤ 100 chars; `00_INDEX.md` generated by `build_index.py`; the backlog's re-cut narratives deleted.

- **A clean install from the README alone is verified on Windows and macOS: the GUI and a CLI case both run with no break to file (#397, tier S, 2026-11-03).**

- **The `dev/**` advisory CI run is the local gate, the suite less its `slow` lane (#417, tier S, 2026-11-01).** Keyed on the ref like the coverage leg; a pull request and the push to `main` still run everything, and the conformance guard refuses a `slow` deselection anywhere else.

- **No structural-reserve credit: zero-fuel weights carry no usable fuel (#424, tier M, 2026-11-03).** Note 75 §5: reserve rows fold into the tanks (ATR, regional jet, heavy); only ga6 keeps its oracle half hour. Minimum weights fall 700/1,500 lb, raising gust n. Every artifact states the fuel basis; a minimum fuel row under an MZFW is warned. Imperial digests regenerated.

- **One engine out: a pilot feather from 2 s, a distinct 23.367(a)(2) and a speed sweep (#405, tier L, 2026-11-02).** Note 74 (review A-3, P-3): the drag falls to Torenbeek's feathered value over `feather_travel_time_s` (1.0 s [E] on the twins); (a)(2) decays in 0.02 s (Lomax). Schema v82; a turboprop on the Glauert bound is warned. Imperial digests regenerated.

- **The 2026-11-01 physics review is filed, design note 72 is agreed, and the backlog is re-cut: 0.10.0 is re-chartered as loads correctness on the Part 23 method for ATR-sized airplanes, and a new 0.11.0 (band B12) takes the ATR's Part 25 basis (backlog amendment, tier S, 2026-11-01).**
  - The review found that LGFACTOR subtracts the wing lift twice, so gear reactions are delivered up to 25 % low (P-1). That is filed as #401 and leads B11.
  - Design note 72 (the relabel, owner rulings Q1–Q6 as recommended) is AGREED, and its p236 deviation is registered in `02_approved_corrections.md` as *ships with design note 72*.
  - The review's other findings are filed as #402–#415.
  - #353 merges into #404, #355 into #348, #356 into #351, and #217/#218 into #226.
  - The process and test-hygiene rows move to 1.0.0.
  - The parked L-4 and F25-3's overswing activate into #410 and #412, and P-5 is parked with its number.
  - B11 is Pri 1–20, B12 is 21–31 and C is 32–50.
  - No delivered load moves.

- **The power-on balance is measured and ranked: thrust at the ATR's hubs, 19–30 in above its CG, moves the governing balancing tail load +10.7 % at the agreed rating and +16 % at the steady bound, above the base-method band, so the thrust-line re-trim is un-parked as a tier-L step; the Baron's hub runs through its CG and nothing moves past 2 % (backlog Pri 1, tier S, 2026-10-21).** A scratch copy of `flight_envelope._balance` gained one term — a thrust along `x` through each engine's hub, split per engine, with its pitching moment `Σ T_e·(zcg − z_e)` beside the drag's — run at the steady `T = D/cos α` and at note 21's P-2 rating `η·P_MC/V_TAS`, and the balanced deck was assembled from the re-trimmed envelope with the same thrust at the hubs. Note 21 §10 records the numbers: the wing's normal loads move ≤ 1 % governing; the chordwise root loads 2–9 % governing and up to 55 % on single cases as the drag reaction leaves the mass distribution for the hubs; the body beam's `Fx` (#218) is ≤ 3.5 % as bending but 8–12 klb of axial force the beam states as zero, 23–35 % of the ATR's peak shear; a 3° thrust-line incidence (#217) is ≤ 0.7 % of `lzw` and ≈ 2 % of the governing tail load. Proposed to the owner as P-13…P-17 with Q1–Q5: the thrust-line slice alone (the DATCOM estimator stays parked, no number claimed), P-2's rating as the design value, P-10/P-11/P-12's `-P` identity so the OFF matrix is byte-for-byte today's, the body beam's axial column, and the entered line's direction — or #217 parked with its number. `theory_sources.md`'s FLTLOADS row states the measurement; backlog Pri 1 becomes the implementation item. No delivered load moves.

- **Docs-only closures no longer start the advisory CI run (#416, tier M, 2026-11-01).** `solo_close.sh` puts `[skip ci]` in the commit body when every changed path is Markdown or under `docs/` or `changes/`; `--full-gate` still runs it, the next code push covers the tip, and the CI row of `DEVELOPMENT_PROCESS.md` §0 says so.

### Fixed

- **Appendix A citations name the page the figure is printed on (#371, tier S, 2026-11-02).** Checked against the page footers: weight statement p134, WTONECG p137, STRSPEED p158/p159, AIRLOADS p161-163, case 22 p207, ENGLOADS p229, V-n rows p180. IProp, the gyro thrust and MAN A NZ now cite p119, p120 and p180. No value changed.

- **Both ATR fixtures sit on the certified CG limits, 12 to 38 % MAC (#420, tier S, 2026-11-01).** The Handling Manual's lines replace a 15/35 placement on the baseline and sconfig's 6/33 loading range on the seed; every case re-seeded with its loading of record, pins and digests re-measured. VMCA stays blank until a -300 AFM page names it.

- **The ATR 42-300 sconfig seed ships as an example, corrected first (#403, tier S, 2026-11-01).** Its round-trip failures were a stale `mass` slice inherited from the baseline, not a GUI defect: the slice is rebuilt, the CG cases re-seeded with loadings of record, and VC, VD, n, forward limit, T-tail height, Part 25 flag corrected per its sources register.

- **`atr42_100` stores the published wheel track, 4.10 m = 161.4 in (#399, tier S, 2026-11-01).** The 150 in estimate had outlived its register row; the ground cases' roll and yaw arms, the overturn angle and the gear deck's wheel nodes follow, Imperial digests regenerated, and a guard pins every fixture's stored track to the one its register publishes.

- **The 23.423(b) checked-manoeuvre pitch acceleration is confirmed as ±39/V·n(n−1.5) in both directions (#407, tier S, 2026-11-02).** Ref 1 p73 and CAM 3.216(c) give it. The −26 nose-down is 25.331(c)(2) only, kept conservative on Part 25 projects (CHECKED MAN UP 17–31 % high, never governing). Now cited in the theory sources.

- **`DATA_DICTIONARY.md` is whole again: every input dataclass has a typed table (#409, tier S, 2026-11-01).** The generator and the field registry resolve annotations against each dataclass's own module, the swallowed exceptions are gone, and a guard fails on a missing table or a `?` type. No delivered load moves.

- **GUI guide §5 and CAPABILITIES §2 state the LIMIT contract (#402, tier S, 2026-11-01).** §5 taught the retired `-ULT`/"do not export" model (review D-1); CAPABILITIES advertised the workbook, dashboard and Export phase deleted at #270 (D-5). Both rewritten; `test_doc_currency.py` now reads the reader-side spellings and the retired outputs across every user-facing doc.

- **The 23.371(b) / 25.371 gyro thrust is maximum-continuous power, capped at the ideal-disc limit (#408, tier M, 2026-11-02).** The ATR's thrust falls from 10,865 to 8,203 lb per engine. Blank `max_cont_hp` keeps ENGLOADS's printed arithmetic (oracle 4484.7 lb), labelled as such and flagged above the limit.

- **LGFACTOR's energy ratio is the gear factor NLG, and N = NLG + L (#401, tier L, 2026-11-01).** 14 CFR 23.473(e); the manual subtracted the wing lift twice (approved deviation, design note 72). `baron_58` gear reactions rise up to 25 %; `atr42_100` and `concept_regional_jet` drop their entered 2.67; closure gate G-72.1; Imperial digests regenerated.

- **Crew is in the zero-fuel weight; the Baron's payload cases are MZFW and full fuel at both limits (#337, tier L, 2026-11-02).** Note 75: rows tag `required_crew` (schema v83), warned when missing or not minimum. The Baron's pilot is a minimum row (minimum weight 4,270 lb). `aft gross` Izz falls 11 %; VA lateral accelerations rise 12 %.

- **Python 3.12 is stated where a new clone sees it (#395, tier S, 2026-11-01).** The README's *Running* section and the getting-started guide open with it and create the venv with `python3.12`; `requires-python` gains the `<3.13` ceiling so `pip` refuses first, guarded; the suite's refusal names the command and the section.

- **The README quickstart says how the code gets onto the machine (#418, tier S, 2026-11-01).** A clone line opens the developer install, and a run-only install takes the wheel from the tag's release page into its own venv; the wheel ships no `examples/`, so that path feeds the CLI a saved or downloaded `project.json`. Found by #397's macOS run.

- **The README opens on the quickstart (#394, tier S, 2026-11-01).** Install, the GUI, one CLI case and a route to every user document are the first screen; the phase narrative, layout and gates follow. Review D-8 absorbed: the phantom CI badge is gone and the changelog is linked at its real path.

- **The README quickstart runs on Windows (#419, tier S, 2026-11-01).** A Windows block beside the macOS/Linux one: `py -3.12`, `.venv\Scripts\`, one command per line; the extras are spelled `".[dev]"`, the quoting every shell accepts, across README, CONTRIBUTING, the GUI guide and the standard docs. Predicted by #397; its Windows run confirms it.

- **Reference 1 is cited in full and Appendix B is stated as missing from the available copy (#373, tier S, 2026-11-02).** Report References 1 and 2 give McMaster (Wichita, 1996) and DOT/FAA/AR-96/46 (Grant 93-G-051); the method paragraph cites them, not local paths. The verification stamp says Appendix B (pp251-372) is not in the available copy, rather than "not bundled".

## [0.9.0] — 2026-10-20

### Added

- **The Weight & Mass Properties page shows its totals, its partition by component and every mass-model check, and the envelope figure states its limits in % MAC with the reachable band drawn (#386, tier S, 2026-10-18).** Three read-only tables under the Items grid (`oracle_app.form._mass_database_tables`, a `GROUP_TABLES` builder that may now return several): the data base summed by loading kind with each sum's CG and the design-weight chain's state (`weight_order_chain`); the partition by component the beams read (`mass_distribution.distribution`, which had no GUI caller since #270); and every reconciliation — wing panel tie, fuselage station table, each tail panel, the partition closure, each case loading, the tail surface tags, unplaced rows — with holds / differs and its detail, where the mass is edited rather than only on the Fuselage and Wing pages that read it. The empty Tail Mass table states each surface's derived weight (`derived_tail_surface_weight`). The weight/CG envelope gains a reference line per structural limit labelled in % MAC and the closed band of CG the data base can reach at each entered weight (`envelope_point_reach`), so an unreachable limit is seen, not only warned. GUI_design.md §3 and PROGRAM_SPEC's two rows and merge-write sentence stop describing the retired front-end's tabs and "Apply weight items" handler. The review's B7 — "engines (entered on Engine Mount Loads)" — stands as correct: the weight page's engine dependency is the power rating, which `entering_step` resolves to the later page that enters it, Engine Mount; the engine locations on Geometry are read through the mass rows' selectors, not this read. No load moves; no digest moves.

### Changed

- **Band B2 is re-ordered for the ATR-class objective: #368 and #362 enter at Pri 9 and 10, and the two rule-6 measurements on `atr42_100` run next (backlog amendment, tier S, 2026-10-19).** The owner set the remaining 0.9.0 order by one question — does the row change a load the analysis delivers for an ATR 42-class airplane? The Munk k2−k1 table defect (#368) leads as the one open item with a sourced first-order effect and no owner decision; the overturn-angle citation (#362) follows; then the power-on-balance and body-`Fx` measurement (#226 with #217/#218) and the fuel point-versus-band measurement (#111, whose physics stays in C) decide whether their tier-L steps are scheduled or parked with the number. #32 and #163 stay on 1.0.0. No renumber.

- **Band B2's surviving rows are re-chartered as band B11 for 0.10.0, and 0.9.0 is cut on its delivered-load work (backlog amendment, tier S, 2026-10-20).** 0.9.0 can produce loads for an ATR 42-class airplane and is cut on that work rather than on an empty band. B2's twelve open rows (#185, #92, #130, #209, #226, #304, #246, #355–#359) move under one header, band B11 on milestone 0.10.0, keeping their ordinals, with #226's rule-6 measurement worked first. The ten issues on 0.9.0 with no row (#390, #337, #339, #340, #345, #346, #217, #218, #348, #351) move to 0.10.0 unbanded and are walked at the band's start. No delivered load moves.

- **The CG-case editor is read against its summary and the CG cases can be seeded again (#387, tier M, 2026-10-18)**

- **Fixture mass data agrees with its own mass database, and the links that keep it so exist (#384, tier M, 2026-10-17)**

- **Step — One owner per geometry quantity on the Geometry page: the parametric wing scalars and fuselage summaries deleted, LF and the drag waterline moved to the outline, the control areas derived from the drawn surfaces, an Engines section and a pre-run airplane three-view (#378, design note 69, tier L, 2026-10-16; closes #377, #379, #380, #381)**

- **Step — One owner per mass quantity: the fin's typed design weight deleted, STRSPEED's weight a collapsed override of MTOW, the engine masses derived from their rows on every fixture, the yaw-inertia, wing-mass and fuselage-station overrides on the weight page, the beam waterline and the control-load geometry on the Geometry page, and a wing spanwise-mass figure (#383, design note 71, tier L, 2026-10-18)**

- **The mass three-view: the weight data base placed on the airplane, one bubble per row (#388, tier M, 2026-10-18)**

- **The Munk apparent-mass factor is Lamb's closed form, gated by TR-184 Table I and DATCOM Fig. 4.2.1.1-20a (#368, tier M, 2026-10-19)**

- **Step — WTONECG reports every CG case's loading of record and labels the all-items sum as the database ceiling: per-case mass properties on the page and in the report, the Geometry gear angles per case, one owner for the mass state (#382, design note 70, tier L, 2026-10-17)**

### Fixed

- **The aileron travel is entered in one place, and each deflection says what reads it (#374, tier S, 2026-10-15).** The Aileron Loads page's only deflection widget was SELECT's full-down DN, which feeds the 23.349(b) steady-roll torsion and never the aileron pressures — those read ADEG/AUPDEG on the Geometry page, so changing the widget beside the pressures moved nothing. `select_input.full_down_aileron_deg` now renders on Geometry directly under the aileron travel, each of the three in a titled section whose help names its consumer (ADEG/AUPDEG → AILERON 23.455 loads, ADEG also the roll-torsion default; DN → SELECT/ROLLING 23.349(b) only, blank follows ADEG). Display-only; no delivered load moves.

- **`atr42_100`'s tail surfaces are rebuilt from the airplane's: the fin 125.5 sq ft exposed above the fuselage top line with its root on the body, the stabiliser 125.0 sq ft on its measured 7.23 m span (#389, tier S, 2026-10-19).** Both were statistical entries: a 70 sq ft fin whose root floated 33 in above the fuselage outline, and an 85 sq ft stabiliser on a 220 in span. Two sources close on each other for each surface: the factsheet measurements sconfig's validation rows record (V1.4 fin 125.5 sq ft exposed, no dorsal fin, ±4 %; V1.3 stabiliser span 7.23 m, 125–129 sq ft; [A] p. 4) and the owner's chart planforms (fin AR 1.6 / taper 0.55 / LE sweep 37° referenced to the fuselage centreline, whose part above the fuselage top line integrates to the measured area — a published S_v is to the centreline, 167.1 sq ft here; stabiliser AR 4.5 / taper 0.65, which on the measured span gives 125.0 sq ft). The fin polyline is the exposed part (root 144.1 in, tip 87.2 in, height 156.3 in, sweep 37°, AR 1.35); the stabiliser keeps its root leading edge on the fin tip's so the T-tail root chord sits inside the fin tip chord. The typed tail scalars are re-typed to the polylines' values and both controls keep their chord fractions (SE 26.0 → 38.3, SR 22.0 → 39.6 sq ft). Every delivered ATR tail load moves: the fin cases by about +60 % (YAW 15 NEUTRAL −4,461 → −7,258 lb, SIDE GUST 4,140 → 6,721 lb), the engine-out peaks by +21 % (VD 16,040 → 19,368 lb), the VS engine-out case now recovers (23.6° peak yaw) and is delivered where it ran to the 60 s bound and was excluded (the non-recovery gates run on a constructed ATR with an 8° rudder throw, `tests/fixtures.unrecovered_turboprop`), and every balanced case re-trims on the larger stabiliser. The static directional margin is restoring at twice the body's share (fin −0.00368, body +0.00201, net −0.00167 /deg) where the old fin left 0.00055. The T-tail's induced rolling moments move with `S_H b_H` (the 23.441/23.443 rows about 1.9×, the engine-out rows 1.4×, the 23.427(a) roll −30,622 → −57,894 lb-in, so AC 23-9's 4–6× band still holds at 4.21× / 5.33×; the governing h-tail root bending 233,122 → 329,026 lb-in), the fin-root joint sits at waterline 159.9 where the register had 191.2, and the T-tail tip joint's x-arm closes from −25.6 to −4.5 in with the stabiliser root on the fin tip (notes 51 and 54 carry the re-pins). Imperial digests re-baselined for this fixture alone; the guard pins the fin to the measured area, the published height, the chart sweep and the body top. Found on the way and filed: the ATR's distributed wing lift closes about 2 % short of the balanced point at the stall angle of attack (0.979 at α 20.7°, every stall-parented case), which the newly delivered VS engine-out case exposes against the 1 % one-g closure gate; the exceedance is pinned there with its number.

- **`atr42_100`'s fuselage is the airplane's own: a nose, a cabin, an up-swept tail cone, and a beam on the body centre (#378 part 1, design note 69 D-69.11, tier S, 2026-10-16).** The example described its body with three sections, with full section from station 312 and a straight cone to the tail, and no centre waterline. Its entered fuselage beam waterline (`fuselage_mass.ref_waterline` 179.6) had been copied from the body-drag default, the wing plane, and its sources file called that "the body's own section-centre line". Corrected to the body it described, the two disagreed: the beam ran 16 in above the crown, the high wing's root sat mid-body, and the nose-gear attach hung 12 in below the underside. Changes:
  - **The outline:** 18 sections, sconfig's layout of the same airplane. Length 892.8 in and maximum section 106.3 in are unchanged ([A]); the nose, tail cone and a centre waterline of WL 110.2 rising to 131.1 at the tail are [E]. `fuselage_centreline` now reports an entered line, not an assumed one.
  - **The beam waterline** goes 179.6 → **110.2**, the cabin centreline.
  - **The nose-gear attach** goes WL 50 → **62**, the body's underside at station 95 (owner ruling).
  - **Not changed:** the body-drag line, which stays derived at the wing plane, so no flight-balance or module load moves. The balance spreads the same non-wing drag, at the same waterline, over the 18 body stations instead of 3; its note says so. The only module value that changes is the landing module's nose node z (50 → 62).
  - **What moves is the LRA deck:** 27 GRIDs (the 26 fuselage axis nodes down 69.4 in, plus the nose-gear node), and about 7,300 FORCE/MOMENT cards on the fuselage, redistributed over the new section areas and lever arms. The deck grows from 9,151 to 9,603 lines. Equilibrium closes as before (G-OR-72).
  - **Four tests that had encoded the old body** now state the corrected one. No other example changes. The Imperial digests are regenerated for `atr42_100` only, deliberately.

- **Four mass quantities the Weight & Mass Properties page derives or states instead of asking for (#385, tier M, 2026-10-18)**

- **The GUI review umbrella closes on its two residues: deleted surplus rows no longer return, and the one-basis `channel` parameter is gone (#29, tier S, 2026-10-19).** #29 was re-scoped from the GUI review — the pages are reviewed one at a time, Geometry and Weight & Mass are done — to the two items nothing else covered. The L-8d mutation-half audit read every widget passing both `key=` and `value=` against the four freshness mechanisms `GUI_design.md` §6 now lists and found one live instance: the surplus-delete button ran `del rows[count:]` in its `if` body, so counting back up found the grid's cached frame and editor state keyed to the old count and persisted the deleted rows back — on `ga6_normal`, *Fuel to gross wt* and *Ballast* returned. It is an `on_click` callback that retires the deleted rows' state (`form._delete_surplus`); guard `test_deleted_surplus_rows_do_not_return_when_the_count_goes_back_up`, both table shapes. The CLI-vs-UI check found every registered module on one page and on the CLI, with the intended asymmetries stated in `00_program_overview.md` §Entry points, whose export-target list named six retired targets. `report.LoadChannel` and every `channel=`/`csv_channel=` parameter are removed (note 49 OR-116 had left them one legal value); G-OR-44 now asserts no renderer takes a basis argument and no shipped source names one. No delivered byte moves: the Imperial digests are unchanged.

- **The ATR's 2 % high-α lift shortfall is measured and stated: the strips carry the point's lift, and the gap is the non-wing drag's normal component and the strip-vs-polar angle (#391, tier S, 2026-10-20).** At the #389 close the ATR's distributed wing load closed 2.1 % short of the balanced point's normal force at the stall α, crossing the 1 % one-g gate on its VS engine-out cases. Measured on the four fixtures' stall points: the strip lift recovered at its own angle matches `CL q S` to 0.07 %, so the strip integration, the carry-through and the tip strips are not the cause. The point's normal force `lzw = L cos α + D sin α` carries the **airplane** polar's drag, while the distributed set carries the wing's own drag and `body_axial_set` applies the non-wing drag along `x` only, so `D_nw sin α` reaches the closure (ATR 1.9 % of `lzw`); the strips also resolve at `CL/m − Awo` where the point resolves at the polar's α (ATR 0.4 %; `concept_regional_jet` −3.3 %, which turns its total into a 1.5 % excess). The closure spreads the difference as a uniform load factor, so every deck stays in equilibrium and only the wing/body split moves. Carrying the drag term on the body instead (scratch run, nothing in the tree) moves the governing wing-root bending by at most 0.24 % and the governing body bending by at most 0.62 % on the four fixtures, and one non-governing case by 9.7 % (the ATR's VS engine-out body bending): inside the base-method band, so the carrier is parked with that number (rule 6) and measured with the body-force question it belongs to, backlog Pri 15 (#226 with #218). `CONVENTIONS.md`'s residual bullets state the characteristic; G-66.16's pin keeps its number and now names its cause; a new guard (`tests/test_balance.py::test_the_high_alpha_lift_shortfall_is_the_two_resolution_terms`) holds the statement true — strips equal the point's lift to 0.1 %, and the point's normal and axial forces name one airplane drag larger than the wing's. No delivered load or digest moves.

- **The release tag gate judges CI's run of `main`'s tip, not the newest run of any workflow (#370, tier S, 2026-10-20).** `scripts/branch_protection_snapshot.py --check-main-run` is the §4 step-4 precondition that refuses a red or still-running run on `main` before the tag (#184). It read `actions/runs?branch=main&per_page=1`, the newest run of *any* workflow, and at the 0.8.9 tag answered "run (`sbeam drift`) completed green — clear to tag": the CI run of record happened to be green, but a red or unfinished CI would have passed the gate behind any later green run of the scheduled drift workflow. The fetch is now the CI workflow's own runs endpoint (`CI_WORKFLOW = "ci.yml"`), the branch tip is read beside it, and the verdict (`judge_main_run`, credential-free) clears only a completed, green run **of the tip** — a green CI run of an older commit, which a tag could otherwise sit on, is refused with the reason. Guards in `tests/test_ci_conformance.py`: six verdict cases, and a source check that the fetch names the CI workflow and the tip and no longer the all-workflows endpoint. The sweep found the close-time CI check (`ci_state.py`, `solo_close.sh`) already filtered to `ci.yml` and judged the pushed tip (#329). Rider: `ci.yml`'s "~7.3 min" advisory-gate comment is re-dated — branch runs measured 36–68 min in 2026-10. `RELEASE_PROCESS.md` §4 step 4 states what the check refuses. No calc or delivered output changes.

- **The landing-gear angles are read against cited design guidelines: overturn ≤ 55° on a hard surface, tip-back ≥ 15° (#362, tier S, 2026-10-20).** The configuration page's gear condition compared the overturn (lateral tip-over) angle with an uncited "~63 deg", which is Roskam Pt IV Fig. 2.48a's land-based US Navy entry, and its tip-back minimum with an uncited "~15 deg". Both numbers now have one owner in `constants` (`GEAR_TIPBACK_MIN_DEG`, `GEAR_OVERTURN_MAX_DEG`, `GEAR_OVERTURN_NEVER_DEG`), the note states them with their sources (Roskam Pt II p. 218 and Fig. 9.1a p. 219, Pt IV Fig. 2.48a p. 76; Torenbeek §10.3.2 pp. 352–353, 55–57° a maximum safe limit and never over 60°; Raymer 4th ed. §11.2 p. 265) and says they are guidelines, not requirements, whose exceedance raises operational risk rather than failing the design. A hand check of the overturn geometry (ψ = atan(h_cg / (l_n sin θ)), 60.11° on a stated gear) gates the formula with the page cited. No load moves; the guideline sentence enters the configuration text report, so the Imperial baseline's `txt/configuration` digest is re-pinned on the four gear-carrying examples (D-21, intended). Read against the new guideline the fixtures stand at: `atr42_100` 64.1° (above even the old 63°; the real airplane's 4.10 m track against the fixture's deserves a look with the #226/#111 measurements), `ga6_normal` 52.9°, `baron_58` 50.5°, the RJ 46.3°.

- **The 0.9.0 pre-release review's findings are closed: the wing spanwise-mass figure names each curve only by the cases that carry its point masses, #385 is recorded as the tier-M change it is, and nine residues are swept (#392, tier S, 2026-10-20).** The figure grouped FLIGHT cases on the panel weight alone, so on `atr42_100` (eight cases, one panel, two point-mass sets) and `baron_58` one case's wing fuel was drawn under the zero-fuel and minimum-weight cases' names; it now groups on the panel weight plus the point-mass set, and `test_the_wing_mass_span_figure_names_each_curve_only_by_cases_that_carry_it` holds it, refusing to pass vacuously. #385 moved the ATR's peak fuselage load on the wing −9.4 % and was closed at tier S; its fragment is now the tier-M history paragraph. The residues: the Tail Mass note states the derived surface weights in the page's own units; list-row ownership (D-69.14) is kept in the session's state, not shared module state; the Ch 9 wing-weight stand-in is one constant in `constants.py`, read by SELECT's fuselage conditions and its rod-estimate IZZ alike; a duplicate projection helper is gone; PROGRAM_SPEC, the fin-root docstrings and four comments are corrected after the v77–v80 moves, and PROGRAM_SPEC states the sbeam SI xfail as it is (two decks, by name). Fragment lead phrases use the `(#N` form, with two dates corrected. No delivered load moves.

- **The parametric-wing seed button keeps the values it shows (#376, tier S, 2026-10-16).** "Seed from the wing planform" named the planform's area, AR, taper, LE sweep and LE root station and then left every field at 0: it wrote them in the button's `if` body, the block's number widgets — drawn on the pass before the click — kept their retained `0.0`, which outvotes `value=`, and the render persisted that over the seed in the same rerun. The write is now an `on_click` callback that also drops each seeded field's widget state (`form._seed_record`, the `_seed_rows` remedy of the 0.8.4 closure review, the same class), so the fields re-seed from the record. The class sweep found no other live instance: every other button that writes in its `if` body either replaces the project (a generation bump), reruns before any of its fields render, or — "Switch to Concept" — is never offered by the oracle GUI. Guard: `test_the_record_seed_keeps_the_values_it_offers` clicks the seed on a drawn block in both unit systems and fails on the old code with `0.0`. No delivered load moves. The button itself retired later in this release with the parametric wing scalars it seeded (#378, design note 69).

## [0.8.9] — 2026-10-04

### Changed

- **The Baron's POH limit load factor of 4.2 is entered as its chosen n, so condition A flies at the factor its engine-mount cases scale to, and a typed LIMNZ that disagrees with the airplane's n₁ now warns (#331, tier M, 2026-10-03)**

- **CI runs on a pinned `ubuntu-24.04` image and on the Node 24 action majors (`actions/checkout@v5`, `actions/setup-python@v6`) in both workflows, and a guard refuses a floating runner or a Node 20 action (#363, tier S, 2026-10-04).**
  `ubuntu-latest` moves to Ubuntu 26 on 2026-10-19 with no commit in this
  repository to point at, so a red after that date could not be told from a
  code regression, and the first run on the new image would have been the
  0.8.9 release cut's push to `main`. The Node 20 runtime of `checkout@v4` and
  `setup-python@v5` is deprecated, and every run since the 0.8.8 cut carried
  the annotation. Moving the image is now a deliberate edit.
  `tests/test_ci_conformance.py` checks every workflow: every `runs-on` must
  be a pinned `ubuntu-NN.04`, and every action must be at or above its floor in
  a total per-action table, so an action added later has to be decided there.
  No calc or delivered output changes.

- **The one-engine-out low end takes an entered VMC and flies at the take-off altitude, an unrecovered case is stated wherever it would have appeared, and every 23.367 case is sized at the heaviest FLIGHT loading instead of the all-items one (#333, tier M, 2026-10-03)**

- **A rotor's spin sense is its signed rpm alone, and the sudden-stoppage torque reads the same signed spin momentum the gyroscopic cases do, so a mirrored engine publishes the exact negative (#332, tier M, 2026-10-03)**

- **Step — sloads complies with sstandards Rev B: a conformance test checks sloads' own owners against the vendored vectors, `CONVENTIONS.md` states compliance with the deviations D-SL1 and D-SL2, and the standard's §8 row cites #354 (#354, design note 68 D-68.1…D-68.10, tier L, 2026-10-04)**

- **Step — A T-tail's horizontal tail carries the AC 23-9 induced rolling moment: each fin condition carrying it gets its own horizontal-tail condition, the deck applies the moment on the horizontal tail rather than as a fin-tip couple, and the one-engine-out march reads an entered windmill drag coefficient (#334 with #335 riding, design note 51 D-51.12/D-51.4b/D-51.7a/D-51.13 and design note 66 D-66.12b, tier L, 2026-10-04)**

### Fixed

- **The ATR's tailplane dihedral is 0°, owner-supplied, and the unsourced claim that the real ATR 42 shows visible dihedral is withdrawn (#336, design note 51 D-51.9, tier S, 2026-10-04).**
  No published value was found. The owner supplied 0°, cross-checked against
  ATR's 42-300/-320 brochure front elevation, which draws none (the tailplane
  centreline rises one pixel over its semispan). Recorded in
  `atr42_100.sources.md`. D-51.9 closes, and the dihedral warning stays gated
  on G-51.10's constructed project. No load or fixture value moves.

- **Every case-id band has a stated top edge, and a band that fills is refused by name instead of minting the next band's ids (#366, tier S, 2026-10-04).**
  `tail_span` minted `HT-{20+k}` per T-tail induced-roll carrier (#334) with
  `k` unbounded, so a 31st carrier would have minted `HT-50`, the tab band's
  first id, and corrupted the case index and the deck's subcase numbering
  without a word. The same shape was in `wing_inertia`'s hand-authored extra
  band, and every allocator band was open at the top. `case_ids.BAND_LAST` is
  now the one owner of each band's edge: a band ends where the next starts,
  and the last ends at the 100-wide subcase block. Both the allocator and the
  new `band_case_id` read it. A drift guard refuses an id formatted by hand
  from `COMPONENT_PREFIX` outside `case_ids`. The fullest band in any shipped
  example reaches 33 of its 99. No shipped fixture or delivered load moves.

- **Every engine rpm, weight and diameter is refused by name unless zero or positive, and a hub heavier than its propeller is refused (#364, tier S, 2026-10-04).**
  The #343 sweep stopped one field short. A negative `takeoff_rpm` or
  `max_cont_rpm` reversed the stoppage torque and the gyroscopic couples, a
  second spin-sign owner beside `prop_direction` (the #332 class). A zero rpm
  divided by zero in the reciprocating torque from horsepower, where it is now
  refused unless positive. A negative propeller, hub, engine or rotor weight,
  diameter or measured rotor inertia reversed an inertia load. A hub weight
  above the propeller weight gave the blades a negative inertia. All of these
  now go through the same `_positive` refusal as the #343 fields. Zero stays
  admissible wherever it means *none*: the regional jet's fans enter no
  propeller. No shipped fixture or delivered load moves.

- **Five nits from the 0.8.9 pre-release review: warnings number engines from 1, the silent-refusal guard sees a multi-statement body, the validation march states its cost, an entered VMC is tested through the deck, and a doubled word is gone (#367, tier S, 2026-10-04).**
  The windmill-coefficient warning and refusal named an engine `engines[0]`
  while the #331 warning said `engine 1`. Every warning and refusal now names
  it through one owner, `engine.engine_name`: one-based, with the
  designation, as the engine-loads section and the case labels number it
  (#231). The #344 AST guard scanned only one-statement handler bodies, so
  `x = []` then `continue` would have landed unflagged. It now scans a body
  of any length, and a probe test keeps that edge closed; no unstated catch
  surfaced. `_check_oei_not_recovered` re-runs the ONENGOUT march because
  `Project` publishes no result to read. The cost is stated where the check
  lives: 5 ms on the ATR and 9 ms on the Baron, against 0.27 s and 0.14 s for
  the whole validation pass. A deck-level test enters the Baron's published
  VMC (84 KIAS) and asserts that the pair reaches the deck on the same 1 g
  stall point as VS, not on VC's. No shipped fixture or delivered load moves.

- **A refused input is now stated as a refusal: a broken wing is no longer reported as a missing one, the flap gust factor's fallback to NG = 0 is warned and stated, and the report says when entered inputs were refused (#361, tier S, 2026-10-04).**
  The #344 sweep found four places where a refusal was reported as a different
  fact. `derived_geometry.require_wing_reference` now re-raises an
  unintegrable planform's own `ValueError`, so the user sees "needs >= 2 LE and
  TE points", not "add the surface". It raises `MissingInputError` only for a
  wing that is not there. A blank flap `gust_load_factor` that the flight
  envelope cannot derive still stands at 0. That makes the 23.345 gust at VF
  condition non-critical, and it is now stated: `flap.ng_fallback_reason`
  names why (from `flight_envelope.gust_at_vf_absence`, the same walk as the
  derivation), the flap result's note says so, and `validation` warns
  `flap_ng_fallback`. Only `atr42_100` falls back, and only its flap note text
  changes. Its 2g condition at VF governs the critical flap load at NG = 0 and
  at the 1.64 estimated from its flaps-up slope alike, so no delivered load
  moves (owner ruling (a): state the fallback, change no data). Three groups of
  report sections now quote a refusal in the #316 `REFUSED_REASON` shape, in
  place of a false "not entered": the tail chordwise, spanwise and station
  appendix; the aileron, flap and tab sections; and Appendix A. Appendix A
  also says whether the flight envelope refused or only the critical-condition
  selection did. The 2.2 case-loading and envelope-reach statements state a
  refusal instead of vanishing. Gate: `tests/test_refusals_stated.py`. The
  Imperial baseline moves on one channel, `atr42_100` `txt/flap`.

- **A refused input no longer goes silent: the T-tail checks say they could not run, a refused engine or one-engine-out family is recorded in the deck, and the dihedral warning reads the entered field (#344, tier S, 2026-10-04).**
  The T-tail induced-roll check returned no warnings at all when the spanwise
  tail build refused its input, and its dihedral warning fired only when a fin
  condition resolved. The engine-mount and one-engine-out deck families were
  emptied, unrecorded, when ENGLOADS or ONENGOUT refused. Each now states the
  refusal — `ttail_induced_roll_unchecked` on the tail page, a `family-refused`
  entry in the record of conditions not assembled — and the dihedral is read
  through one typed reader, `tail_geometry.htail_dihedral_deg`. The sweep
  found three more of the class, now refused by name: ONENGOUT read a refused
  STRSPEED input as "no VS" and dropped the 23.367 low-end case (and flew a
  refused engine on the right-hand fin sense), and a tail outline entered but
  not integrable read as "no planform entered" or an elevator of area 0. Every other
  silent `ValueError` catch in `sloads/` states its reason
  (`# refusal:`), held by a new AST guard. No shipped fixture or delivered
  load moves.

- **The speed derivation is proved to refuse only by name, so the one-engine-out family cannot crash on a zero wing area (#365, tier S, 2026-10-04).**
  The 0.8.9 pre-release review asked whether the #344 narrowing of ONENGOUT's
  VS read to `MissingInputError` let a `ZeroDivisionError` escape to the deck
  build. It cannot: `design_speed_values` refuses a non-positive weight, the
  WINGGEOM integral refuses a degenerate or zero-area planform before it
  divides, `stall_speed_kt` refuses a negative typed area, and the atmosphere
  is positive at every altitude. The contract is stated on the function, the
  three dead `ZeroDivisionError` catches around it in `validation.py` are
  removed, and a guard test drives each degenerate area to its named refusal.
  No shipped fixture or delivered load moves.

- **An entered windmill drag coefficient must be positive, and one above the Glauert bound is warned with both numbers; every entered engine magnitude is refused by name unless positive (#343, tier S, 2026-10-04).**
  A negative `windmill_drag_cd` delivered a forward thrust at the failed
  engine's hub in the balanced one-engine-out cases, and zero delivered no
  drag; either closed as cleanly as a right value. Both are now refused by
  name before any case is assembled, and warned on the engine page
  (`windmill_drag_cd_range`); a value above the bound the manual says the drag
  cannot exceed (0.502) is delivered as entered and warned. The same class
  swept through ENGLOADS: `takeoff_hp`, `max_cont_hp`, `max_engine_torque`,
  `cruise_torque`, `stop_time_s` and an entered `max_accel_torque` are refused
  unless positive (a zero stoppage time divided by zero), and an entered
  `prop_inertia` unless zero or positive. No shipped fixture or delivered load
  moves.

## [0.8.8] — 2026-10-03

### Breaking

- **sloads requires Python 3.12, and the developer's gate, every pull request and the push to `main` run that one interpreter (#327, tier M, 2026-09-28)**

### Added

- **Step — The beam model reaches the GUI: a Beam Model page shows its axes, owns its mesh, draws it and writes the deck with the operating empty weight's mass set beside it, every drawing is drawn to scale, and a stray keystroke can no longer commit 4,501 rows (#283 with #244 riding, design note 67 D-67.1–D-67.12, tier L, 2026-10-01)**

- **`solo_close.sh` reads CI on the branch's pushed tip before its gate and refuses a close while it is red (#329, tier S, 2026-09-28).**
  The 0.8.7 milestone was red on `dev/v0.8.7` from #286 to the release cut
  (#324, a byte every local gate passed) because nothing read the branch's CI
  between closes. #327 made the developer's interpreter CI's; this closes the
  rest of the gap. In preflight, before the gate, the script lists the
  branch's `ci.yml` runs and `scripts/ci_state.py` judges the one for
  `origin/<branch>`. Only that run counts, because `ci.yml` cancels a
  superseded commit's run. A `failure`, `timed_out` or `startup_failure`
  refuses unless `--ci-red-ok "<reason>"` is given, and the reason goes into
  the commit body; that is how the close that fixes the red goes in. A run
  still going, no run yet, `cancelled`, or an unreadable answer warns and
  carries on. The check runs whenever `gh` is authenticated, with or without
  an issue number, and says "CI unread" when `gh` is not. Riders from the #327
  review in `tests/test_ci_conformance.py`:
  - every interpreter `ci.yml` names, the `typecheck` job's scalar
    `python-version` included, is one the `test` job runs;
  - no current-truth doc names another, except an allowlisted mention with its
    reason: the retired 3.10/3.11 legs and branch coverage's CPython 3.14 in
    §0.

  `CONVENTIONS.md` §7's `math.fsum` rationale no longer lists interpreters.
  The verdicts are tested from JSON alone in `tests/test_solo_scripts.py`,
  with no credentials.

- **Step — A T-tail's fin carries the horizontal tail's asymmetry: the AC 23-9 induced rolling moment in every fin condition, one-engine-out included, and the 23.427(a) case through the fin, with the horizontal-tail assumption checked (#328, design note 51 D-51.1a–D-51.11, tier L, 2026-09-29)**

### Changed

- **The calc package writes no digit count of its own: every number in a result note, a validation warning or a condition title prints at its unit's row, and note 65's gate scans all of `sloads/` (#312, tier M, 2026-10-01)**

- **Step — The engine axial loads of both deck families: the one-engine-out hub carries the propeller's own windmill drag when entered and the stated Glauert bound otherwise, and every gyroscopic case applies every engine at one airplane state (#319, design note 66 D-66.12a/D-66.4a, tier L, 2026-09-29)**

- **An envelope point no loading can produce is flagged: every entered CG limit and weight/CG case is tested against the loadings the database can hold, `baron_58`'s forward-regardless limit is the one that fails, and its `fwd gross` reaches the deck as an entered loading (#309, tier M, 2026-09-29)**

### Fixed

- **SELECT's accelerated-roll pick is no longer decided inside the balance's tolerance: roll points whose wing lift ties to 0.5 % go to the larger net root bending (#320, tier S, 2026-09-29).**
  SELECT took the `AC ROLL` point with the largest `LZW`, and the points it
  chose between differ by less than FLTLOADS balances to (0.04–0.41 % on the
  fixtures against 0.5 %), so any change to the iteration could move the slot
  and every digest that reads it. Points within `select.LZW_TIE_REL` (the
  balance's `NZ_BALANCE_TOL`, as a fraction of the lift) of the largest are now
  one lift, and the tie goes to the point whose net root `Mxx` — the variant row
  the slot would deliver, through the new `wing_variants.Assessor`, the one row
  builder the table also uses — is the largest; a project without a wing model
  keeps the largest `LZW` and its `ACRL` note says so. `ga6_normal`,
  `atr42_100` and `concept_heavy` deliver the same case (the GA6's Appendix A
  pick stays at sea level, 400,817 against 400,315 lb-in). `concept_regional_jet`
  moves from V-n case 180 (20,000 ft) to 40 (sea level), root `Mxx`
  5,486,079 → 5,527,521 lb-in (+0.76 %); `baron_58`'s mzfw aft row moves from
  case 80 (sea level) to 180 (10,000 ft), +32 lb-in (+0.006 %). Imperial digest:
  12 regional-jet channels and 7 Baron channels. From #321: `Δcm = −0.01·δ` is
  `constants.AILERON_DCM_PER_DEG`, the CAM 3.222 schedule is one function
  (`aileron.cam_3222_deflection`) that AILERON and the steady roll call with
  their own speeds, and a project with no category or a wing with `Iwxx = 0`
  is refused by name, no longer given the normal rule or a zero roll
  acceleration.

- **The mass tolerances are read through their owners, the FAR 23 exceedance line states its unit, §2.2 groups its checks by a field, and the one-engine-out yaw figure is signed like the fin load beside it (#321, tier S, 2026-10-01).**
  The remainder of the 0.8.7 review's calc-side minors; the engine items rode
  #319 and the rolling/select items #320. `validation` rebuilt the entered-loading
  weight band from `mass_distribution`'s two private halves and read its private
  `_CG_MATCH_TOL`, the owner did the same inside `case_loading_checks`, and the
  oracle report imported `_ECHO_WEIGHT_REL` to print "0.1 %": all now call
  `echo_weight_tolerance()`, `cg_match_tolerance()` and the new
  `echo_weight_rel()`, and `tests/test_mass_distribution.py` refuses any module
  outside the owner that reads one of the private names. The mirror-pair test
  has its own `_MIRROR_POSITION_TOL` (0.5 in, the hand-entry resolution, owner
  2026-10-01) instead of borrowing the CG search's band. `Exceedance` carries
  its `dim`, and `report.methods.exceedance_statement` is the one wording the
  methods block and the GUI banner print: an SI file's comment block said
  `20,000 exceeds the limit of 12,500` with no unit and now says
  `9071.8 kg exceeds the limit of 5669.9 kg`; both note 65 exemptions are gone.
  That unit exposed a defect it had been hiding: `package_data.data_header`
  built each `data/` file's methods block without the document's system, so
  every file of an SI issue package stated `UNITS: Imperial (lb, in, lb-in,
  lb/in^2) throughout` above its SI numbers. It now passes `doc.system`, and
  `tests/test_si_artifacts.py` checks each file's `UNITS:` line in both systems
  (the leak scan reads numbers with a unit after them and could not see it).
  `MassCheck.case` names the case a per-case check is about, so §2.2 no longer
  `rsplit`-parses the display string. The OEI yaw figure drew the march's
  magnitudes beside a fin load signed by the failed engine's side; yaw angle and
  rate now read nose to port positive (SELECT's β) and the rudder in the sense
  that loads the fin `+y`, stated in the caption (owner option (a)). BALANCE
  passes its resolved envelope to `default_critical`. No delivered load moves.

- **A non-finite number cannot reach a delivered deck: the card formatter refuses a NaN or an infinity by name, as every other delivered channel already does (#341, tier S, 2026-10-03).**
  `%E` of a NaN is the string `NAN`, and `deck_format.fmt` had no finite
  guard, so the solver channel — the primary deliverable — was the one
  channel that would print an upstream defect into a shipped `.bdf` while
  the Beam Model page showed the success toast (`units.format_value` has
  guarded every human/CSV cell since #303/#316). `fmt` now raises
  `NonFiniteValue`, and because every `.bdf` writer formats its card values
  through `fmt`/`fmt3`, the single raise covers the package. `fmt3` refuses
  before its dust snap, where the guard found a second path worse than the
  first: an infinite component is also the card's own scale, so `snap_zero`
  floored every component against it and the card printed all zeros —
  silently. Found by the 0.8.8 pre-release review.

- **The capability summary and the report standard state the delivered basis the code ships: LIMIT, with the factor stated and applied nowhere (#342, tier S, 2026-10-03).**
  Three current-truth documents still carried the contract note 49 OR-116
  reversed — `CAPABILITIES.md` ("Everything deliverable is ULTIMATE … the
  safety factor is applied once at the render/export boundary", plus the five
  per-component decks note 56 deleted and the `ULTIMATE twin` OR-81 retired),
  `SUMMARY_REPORT.md` §5's exclusion row ("The deliverable is ultimate
  throughout") with its §4.6 and SI-marker siblings, and
  `ch09_balanced_airplane.md`'s units line ("applied once at the export
  boundary") — so the first document a new reader opens told an analyst not
  to apply the factor the deck did not apply. All three now state the shipped
  contract, and the class is structural (rule 3):
  `tests/test_doc_currency.py` scans every current-truth doc,
  `CAPABILITIES.md` included, for the retired-contract phrase class — which
  found the `ch09` instance the hand sweep had missed, on its first run.
  `90_record/` stays out of scope, where the sentences state what was true on
  a date. Found by the 0.8.8 pre-release review.

- **The engine-installation views name each thrust line by its engine's number, state each designation once, keep the legend inside the text, and mark coincident application points once (#256, tier S, 2026-10-02).**
  Found building the ATR-42 issue package (2026-09-09 review §3 A3). Each
  thrust line's legend entry carried the engine designation -- "PRATT &
  WHITNEY CANADA PW120 (LH) thrust line (ASSUMED)" -- and two of them side by
  side were a 167 pt overfull box on all three views; on the Baron and the
  regional jet, whose engines share a designation, the two rows were
  identical and named neither arrow. `derived_geometry.engine_thrust_segments`
  now labels each "Engine N thrust line", matching its numbered marker, and
  the caption states "Engine N is the <designation>" once per engine. Both
  engines sit at one (x, z) in side view, so marker "2" printed over "1":
  `PlotData.marked_points` merges points within `COINCIDENT_REL` of the
  figure's span into one marker labelled "1 / 2", and both renderers --
  `plots_tex.plot_tex` and `app_shell.plots.plot` -- draw it, so the screen
  and the page agree. The weight/CG envelope's own copy of the merge
  ("CG3 / fwd light") is retired into it, keeping its separator. Sweeping the class, `plot_tex` drops any legend to one
  column when its longest entry cannot share a row
  (`_LEGEND_TWO_COLUMN_CHARS`). No delivered load moves.

- **The note 66 and note 52 gates compare against figures that do not share the code's derivation, and G-66.5 is the gate the note agreed (#318, tier S, 2026-09-28).**
  The 0.8.7 review found gates that re-derived what they checked (P-2). G-66.5
  now assembles each engine-mount case's parent itself, scales it by hand, and
  finds it load for load at the head of the case with only the engine increment
  and its relief after it. Before, it checked a closure true by construction
  and skipped every gyroscopic and inclined-torque case. G-66.3 pins each case's
  load factor from the rule and the engine's entered `limit_load_factor`, not
  from ENGLOADS's vertical ÷ PPWT. G-66.1 pins 1.0 on 23.367(a)(2) and 1.5
  elsewhere, not the safety-factor table the stamp itself asks. G-66.10 compares
  the reflected twin, load for load at rel 1e-9, with the mirrored engine's case
  built directly from its own march (6e-15 on both twins), and its engine pair
  with `engine_forces_at`. The report's OEI butt-line checks compare against
  the entered `engine_cg` rather than the side owner under test; the printed
  butt line itself is unchanged (−66/+66 in on the Baron, −161/+161 on the ATR,
  the entered positions — #285 reversed the fin-load sign, not this). Note 52's
  delivered condition A root and aileron deflection are asserted against the
  print (+516,955 lb-in p. 206, 10.703° p. 93, ±0.1 %), the literal-arithmetic
  knit test is removed, and note 52 states that G-52.4/G-52.11 are
  characterization pins under the amended 75 % rule. From #322:
  `test_rolling_conditions.py` gains its `__main__` runner, loses its
  `sys.path` shim and states UNB with its sign, and the ENGLOADS test name is
  spelled right. No delivered load moves. Found on the way and filed for the
  owner: `baron_58`'s engines enter `limit_load_factor` 4.2 against the
  airplane's 23.337 n₁ of 3.648, so its 23.361(a)(1)/(a)(2) cases fly the
  airplane at 3.15 / 4.2 g.

- **An override cross-check warns only on a difference it can show: one owner judges the disagreement at the ±0.1 % band and the printed digits, and an exact-equality check prints its drift apart (#243, tier S, 2026-10-02).**
  The 2026-09-08 GUI review (G6) found the form's override warnings firing on
  any difference above `1e-9` and printing both numbers at four significant
  figures -- "This is 0.4356 but the paired planform's tip/centreline chord
  says 0.4356" -- and a 0.02 % aspect-ratio rounding flagged with the weight
  of a real data error. The new `sloads/cross_check.py` owns the comparison:
  `cross_check_disagrees` warns only past `CROSS_CHECK_REL` (0.1 %, the
  oracle band) **and** when the warning's own formatter prints the two
  differently. Both `oracle_app/form.py` warnings call it, and so, sweeping
  the class, do `validation`'s `aileron_deflection_mismatch` and
  `engine_mass_row_mismatch`, which compared at `1e-6` and printed at the
  unit's row. The two exact-equality checks, `landing_case_weight_is_mlw`
  (G-4) and `mtow_representation_drift` (G-14), still warn on any
  difference, but print through `shown_apart`, so a 0.4 lb drift reads
  `5000.0 lb ... 4999.6 lb` rather than `5000 lb ... 5000 lb`. The wing-area
  (5 %) and hinge-halves (1 %) checks keep their stated bands.
  `tests/test_cross_check.py` pins the review's pairs and walks both files'
  ASTs, refusing a near-zero `abs(a - b) >` test unless its function prints
  through `shown_apart`; `CONVENTIONS.md` §7 gains the owner's row. No
  delivered load moves.

- **A half-entered h-tail, landing gear or negative stall CL is refused by name instead of stopping the report with a bare ZeroDivisionError, and no handler in `sloads/` swallows a calc defect (#330, tier M, 2026-09-28)**

- **A NaN or a calc defect no longer ships as an absent section or a missing package file, and a section the analysis refused says why instead of "not present" (#316, tier S, 2026-09-28).**
  Twenty-one handlers in `sloads/report/` caught `Exception` — `package_data.add()`
  and its two siblings, fourteen section helpers in `oracle_sections.py`,
  `run_sections` and the GUI's `figures.results_for_step` among them — and
  `NonFiniteValue` was a `ValueError`, so the ~30 handlers #303 had narrowed to
  `ValueError` could catch it too. A NaN bound for a delivered cell dropped its
  file from `data/` without a word, a calc defect printed as an absent section,
  and a section whose inputs were present but refused (a curve half entered, an
  area typed as zero) told its reader the inputs "are not present in the
  project". Now `report.render.REFUSALS` — `MissingInputError` and a plain
  `ValueError`, the two halves of the error contract — is the one owner of what
  a report or package path may read as an absence, and every one of the
  twenty-one catches it and nothing wider; a report built mid-entry keeps
  building (#71). A section absent by a `ValueError` states the module's own
  message after `oracle_content.REFUSED_REASON` (on `ga6_normal` with a
  one-point wing leading edge, sections 6.3, 7, 11, 12 and 16 now say so).
  `NonFiniteValue` derives from `Exception`, so no refusal handler can catch
  it, and the package build re-raises it naming the file; any other exception
  stops the build by name. The six "no … loads to export" raises in
  `report/applied.py` are `MissingInputError`, which is what they are, and
  `applied.py`'s guard around the total `fuselage_lra` is removed. Guard:
  `tests/test_report_absence.py` (no report or export handler can catch
  `NonFiniteValue`; a NaN stops the package naming the file; a refused input is
  stated; a `KeyError`, `ZeroDivisionError` or `NonFiniteValue` from a module is
  neither an absent file nor an absent section). No delivered byte moves on the
  shipped examples. The contract is stated in `00_program_overview.md` §Error
  handling.

- **The 2026-09-08 review's report-polish rollup is closed: one moment unit, a side-load row that names its wheel, labels that do not stack, captions that describe what is drawn, a true airspeed tagged as one, the pitch inertia's basis stated, a references list, and appendices that promise no row they do not print (#240, tier S, 2026-10-02).**
  Each of R13-R23 read against the 0.8.8 report. **R13:** the engine-mount
  moment and torque columns were the document's one ft-lb channel; they are
  stated in lb-in like every other moment, and the torque note says the oracle
  prints them in ft-lb. **R14:** the per-wheel table's note says each 23.485
  row is one main wheel -- the odd case the 0.5 W inboard wheel, the even the
  0.33 W outboard -- and that the other wheel's is its partner's. **R16:**
  `plots_tex`'s label placer scores a label against the labels already placed,
  scales its footprint to a drawing's own aspect, and steps a crowded label out
  onto a leader line; the ground attitudes' three landing-CG labels no longer
  stack. **R18:** the engine views' caption said every arrow ran from the
  mount node to the hub, which an ASSUMED arrow does not, and told the reader
  to enter the propeller CG to replace one; it describes both kinds of arrow
  and names the thrust line's two points. **R19:** the tail appendices said
  their rows were strips followed by control and T-tail transfer nodes, rows
  note 56 D-56.9 folded into the grids; the sentence says so, and names the
  transfer only on a T-tail. Appendix B states that W-50 and up are the
  aileron's, flap's and tabs' ids, from `case_ids`' bands. **R20:** the speed
  of sound is tagged `kt(TAS)`, a new unconverted row beside `kt(EAS)`, not
  "633 kt(EAS)"; the frozen Imperial baseline is regenerated for it, and the
  only channels that move are each example's `csv/` and `txt/`
  `structural_speeds`, by that unit tag alone. **R21:** a comment said SELECT reads the h-tail pitch inertia
  from the weight database "in every case" and suppressed its basis; it is
  always the rod estimate x 0.44, and the state table says so beside the
  v-tail's yaw-inertia statement. **R22:** "Reference 1" is defined in a
  References subsection owned by `report.methods.REFERENCES`. **R23:** the
  fuselage Sz/Myy captions say "every curve", and Appendix A states that its
  nineteen columns are printed as two tables. R15's empty continuation page,
  R16's mass labels and R23's lowercase lead no longer reproduce.
  `tests/test_oracle_report_polish.py` pins each. No delivered load moves.

- **An SI artifact states every number in SI, its prose included: provenance notes carry their quantities live and render in the channel written to, a persisted record keeps its numbers in values, and case names stay identifiers (#338, tier M, 2026-09-30)**

- **A test file's self-runner starts, every test file has one, CI cannot drop the slow lane in silence, a misspelt marker is an error, and a released file's values survive the read (#322, tier S, 2026-10-02).**
  The remainder of the 0.8.7 review's test-infrastructure minors; the
  ENGLOADS spelling and `test_rolling_conditions.py`'s items rode #318. The
  three memoised builders in `tests/test_deck_basis.py` handed out a shallow
  copy whose `ModuleResult`s every test in the worker shared; they now return
  `copy.deepcopy`, and a test edits one and reads the next caller's.
  `addopts` gains `--strict-markers`, and `tests/test_ci_conformance.py`
  refuses a `ci.yml` pytest step that deselects `slow` or selects any marker
  but the solver job's `roundtrip`. The shadowed first copy of
  `test_every_example_round_trips_unchanged` is deleted, so the file's section
  headers match its docstring. Five test files gained the `__main__` runner
  CLAUDE.md requires, and sweeping that class found the runners that existed
  broken: 26 passed `-p no:xdist`, which unloads the plugin that owns
  `addopts`' `-n auto`, so each failed at startup with "unrecognized
  arguments: -n". They pass `-n 0`, as `pyproject.toml` and
  `00_program_overview.md` now advise, and a guard requires a runner in
  every `tests/test_*.py` and refuses `no:xdist` in one. The frozen
  `release_<X.Y.Z>.json` test checked only that the file loads, which a hop
  missing a later rename passes because the reader drops unknown keys; a new
  test requires every scalar of the migrated file back at its path with its
  value. No delivered load moves.

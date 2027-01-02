# The oracle technical report — content standard

The rules the **oracle technical report** conforms to, section by section, as
each is agreed. Created under design note 44 OR-9 and grown with each OR-8
iteration: chat is not a register, so every agreement lands here with the test
that guards it.

**Scope.** The report generated from the GUI (`oracle_app`), covering the
analysis the original McMaster FAR 23 LOADS suite performs and nothing this
replication added. It is not the user guide. It was one of two documents until
**#270**, when the retired front-end's summary report was deleted and this
became the one: `SUMMARY_REPORT.md` is kept as the record of that document's
rules, which this one inherits under OR-5.

**Inherited rules, by citation.** `SUMMARY_REPORT.md` §2 (document identity,
self-containment, the *Data reference* clause, determinism) and §3 (content
rules: ULT marking, absence, filtered exports, one unit system per bundle) apply
to this report **verbatim and are not restated here** (OR-5). Where this document
adds a rule, it is one those sections do not already carry.

Axes, signs, units channels and the ULT/SF contract are
[`CONVENTIONS.md`](CONVENTIONS.md)'s throughout.

---

## 1. The issue package

A report issue is a **package**, not a file: the document, the data behind every
table and plot, the definition it was built from, and a manifest — in one
directory that can be archived, signed, and reopened years later.

- The package directory **SHALL** be named from the report number and revision,
  never from the clock. A rebuild must land on the same directory, which a
  timestamped name makes impossible.
- The **working spec lives inside the package** as `report.json` (OR-28). One
  issue, one directory. Opening a package is resuming work, not reading history.
- `report.json` **SHALL NOT** be written by a build (OR-30). It records what a
  person typed. The as-built stamp — fingerprint, build timestamp, generator —
  belongs in `build.json`, which the builder owns.
- Rebuilding an issue **overwrites in place, silently**; bumping the revision
  **SHALL** produce a new directory beside the old, so an issued revision is
  never destroyed by continued work.
- A build **SHALL NOT** delete a file it did not write. `report.pdf` from a local
  compile lives in the package and is not the builder's to remove.
- **Compile PDF** (`report_package.compile_package`, #544) compiles `report.tex`
  on a **copy** of the package, so `data/` resolves, and writes back `report.pdf`
  and nothing else: no `.aux`, `.log` or engine cache enters the package
  (OR-26). A missing engine or a failed compile is reported with the engine's
  log and leaves the package as it was. It **SHALL**
  clear `data/` first, so a file left over from a build whose section has since
  been excluded cannot survive as a stray.
- Every member path **SHALL** be relative and stay inside the package root.

## 1a. What `data/` carries — the only tabular channel

*(#245, 2026-09-13. OR-23's `data/` externalisation, deferred by OR-42 and
delivered here; the consolidation ruling is design note 57 §1.3 and note 60
D-60.12. Owner: `sloads/report/package_data.py`. Gates: G-OR-15, G-OR-17,
G-OR-73, `tests/test_package_data.py`.)*

The issue package's `data/` **SHALL** be the only channel through which the
oracle GUI hands a user a table. The per-module CSV and text download buttons
and the sidebar's whole-project results zip retired into it; no per-module
replacement download is built, and a `download_button` anywhere in `oracle_app/`
or `app_shell/` other than the project file is a gate failure.

The package holds two kinds of file, and each file's header says which it is
(design note 87):

- **Load files** — the per-module files and the named sets below — are built on
  the project **as entered**, like the exported deck, so a case id names the same
  case in both. They cover every step whatever sections the
  issue prints, except that a deselected step has no `load_cases/` file. They
  state the certification basis of the project as entered and carry its
  fingerprint beside the report's.
- **Page files** — figures and appendix tables — are the printed page's own
  numbers, built on the FAR 23 reduction (§3.3.1).

An appendix whose load set is also a named file **SHALL** say, in one fixed
sentence, that the file can hold more cases and different loads and is the one to
use with the deck. A load file the project as entered could not produce **SHALL**
be listed in the package-files section with the reason.

The package **SHALL** carry, all built from the owners the document itself renders
from:

- `load_cases/<module>.csv` — one per module that produced a result, through
  `io.load_cases_csv`, which is the call the retired button made and the call
  `cli.py` makes. A module that ran and has no file here is a gate failure.
- the **named** sets the report's own prose cites — the six
  `*_applied_loads.csv`, `vn_conditions.csv`, `case_index.csv`,
  `safety_factors.csv`, `gear_loads.csv`. A name a printed sentence uses
  **SHALL NOT** be generated: Appendix F named
  `landing_gear_applied_loads.csv` for a fortnight while no production path
  wrote it, which is what #245 was filed for.
- one file per **appendix table** no named file carries. A table a named file
  *does* carry declares it in `Table.data_file` and **SHALL NOT** be written
  again under a generated name.
- one file per **figure** the document draws, long form, one row per plotted
  point. A curve has no printed table, so its numbers exist nowhere else; the
  one-engine-inoperative yaw march is the case the #245 column inventory found
  and the emitter is generic so the next one needs no second finding.

The body's own tables are **not** re-emitted one per table: they are printed in
the document the package carries.

Every file **SHALL** be self-describing to `SUMMARY_REPORT.md` §3.1 read as a
detached file (**G-OR-15**): its units, the factor it states and does not apply
with the `-ULT` marker, which way its axes point, the step that produced it and
the fingerprint of the build. The first four are the methods statement, one
owner; the last two are the file's own header. And **G-OR-17** holds both
directions against the document — every file is named in the `.tex`, through the
front matter's *Files in this issue package* section (§3.2a), and every name the
`.tex` cites is a file the package carries.

## 2. The manifest

`MANIFEST.txt` **SHALL** be a full `SUMMARY_REPORT.md` §4.7 manifest, not a list
of hashes (OR-35): per file, its contents, units, sign and axis conventions, and
the section that summarises it, under an opening statement of the package's unit
system, with section references built from the numbering owner and never written
as a literal section mark.

It **SHALL** be exhaustive in both directions — it lists every file the package
carries, including itself, and names nothing the package does not carry. Its own
hash cannot be inside it, so that row states as much rather than being omitted.

**One exception: `report.pdf`** (#544). It is compiled after the build from the
listed `report.tex`, and its bytes are not deterministic, so no hash in the
manifest could hold. It is tied to its build instead by the stamp it prints
(§5), and the manifest **SHALL NOT** list it.

Both rules exist because of real defects: an artifact shipped inside a bundle
with no row at all (review CR-C-1), and a basis cell that called a LIMIT artifact
ULTIMATE through two reviews because the conformance test read row names and
stopped (review CR-C-3).

## 3. Sections

The **analysis** section set is **derived, never listed**: the owner is
`sloads.workflow.oracle_steps()`, and a step is an analysis section **iff it
produces a result** (it has a `module`). An input-only step has nothing to report
and belongs to the input sections. Adding a module-backed step to the workflow
adds a section with no edit to the report code.

Front matter is the declared exception and its table is
`oracle_content.FRONT_SECTIONS` (§3.2a): a section that belongs to no step has no
step to be derived from, and declaring it in a data table rather than in a branch
of `section_plan` is what keeps the guard tests reading the same table the
builder does. The body stays derived around it, and the numbering owner
renumbers the body when front matter is added — which is why numbering is a
function (note 32 OG-2 / **G-OR-2**, amended by note 60 D-60.9 on the OR-16
pattern).

Numbering has one owner, `oracle_content.section_number`, derived from position.
Section references **SHALL** be built from it. A reference that does not move
when a section is inserted above it is a reference to the wrong section.

### 3.1 The section states

A section that is **deselected is not printed at all** — no heading, no reason,
and the sections after it renumber to close the gap. Numbering is by position
among the sections that *render*: numbering by workflow position would leave a
hole in the printed sequence and every reference after it would name the wrong
section.

> **Documented deviation (2026-08-30, owner's decision).** This reverses OR-19
> and departs from `SUMMARY_REPORT.md` §3.4, which this document otherwise
> inherits verbatim under OR-5, and whose stated purpose is that an analyst
> never receives a reduced document without being told. It is recorded here
> rather than by amending `SUMMARY_REPORT.md`, which governs a different
> document and is unchanged. The reasoning is that deselection is the reader's
> own act in this tool, so there is no second party to inform.

Of the sections that **do** print, the state says why it carries no analysis —
three states, kept apart because each names a different cause (OR-32):

| State | Means | Bold lead | Sentence |
|---|---|---|---|
| **Included** | the section carries its analysis | — | the analysis |
| **Not yet implemented** | the generator cannot build it yet | *Not yet implemented.* | This revision of the report generator does not yet produce this section. Nothing about this project or this issue is missing. |
| **Absent** | the inputs it needs are missing | *Not analysed.* | The inputs this section needs are not present in the project. |

No state's wording **SHALL** be produced by another's cause. Collapsing the two
would tell a reader their own data was incomplete when it was the generator that
was.

**The lead is part of the rule, not presentation.** It is printed in bold ahead
of the sentence and is what a reader skimming the document takes in, so two
states sharing one lead say the same thing twice however carefully the sentences
differ. The first build of this document gave each state a distinct sentence and
then printed all of them under a hard-coded *"Not analysed"* — absence's wording
— telling readers their inputs were missing when the generator was incomplete.
The guard therefore asserts the **rendered** lead, not the model's strings. The
sentences are capitalised: they follow the lead and a full stop.

**Precedence.** Deselection is decided first, because it is the state that stops
the section printing and there is then no reader to owe a reason to. Among the
states that print, *not yet implemented* outranks *absent*. When every section
is implemented that ordering stops mattering and *absent* is the only one left.

Selection is limited to analysis-body sections. Front matter, the
governing-loads summary and methods & limitations are never selectable: they
carry the load basis and the traceability statements. (The input echo was
selectable while it existed; OR-194 retired it, and Appendix A — the V-n
register, which follows no section — is not offered.)

The cover carries identity and the approval record and nothing that has to be
read through. With the analysis basis and a thirteen-item list of unbuilt
sections on it, the signature block was pushed onto a second sheet, leaving the
approval record on a page carrying none of the document's identity — the one
page that must never travel alone.

## 3.2 Section 1: introduction, analysis basis, limitations

Section 1 carries the introduction prose, then two unnumbered subsections:
**Analysis basis** (§5) and **Limitations and scope**. Both appear in the
contents.

- The introduction prose and the limitations text are **the author's**. The GUI
  pre-fills each with the generator's default; from then on the spec carries what
  was typed, and a later change to a default **SHALL NOT** reword a report that
  has already been written. Each is a snapshot, deliberately: a signed issue must
  keep saying what it said when it was signed.
- The limitations default **SHALL** come from
  `sloads.report.methods.methods_statement` — the single owner of that statement
  across every export channel — so the report opens saying what the CSVs and the
  decks say. Its own banner is stripped; the subsection already carries the title.
  It is the statement of the oracle reduction the report is built on, **except
  the fuel basis**, which is stated for the project as entered and so reads as
  the case index of the same package does (#520): the reduction drops the
  usable-fuel tags the statement is made from.
- The introduction default is one text on either basis: it names the method's
  part, Part 23 Subpart C, and points at the basis row; it never states the
  project's basis, which it may not read (G-OR-6).
- The certification basis is **not** in the limitations text: it is a generated
  row of the document-control table, which the author cannot edit (design note 80
  Q9). The report is built on the oracle reduction, which the basis is not part
  of, so the row is one statement, `sloads.basis.oracle_report_basis`: the Part 23
  method on either basis, and that Part 25 rows are delivered in the deck and the
  package's load files. A project over the
  Part 23 applicability limits has them stated in the same row.
- An empty field means *not yet edited*, not *empty section*: the renderer falls
  back to the same default, so a spec written before these fields existed still
  produces a complete document.

## 3.2a The front matter after the introduction (#278)

Agreed 2026-09-13 (design note 60, D-60.7 … D-60.11). The summary report's
front-end consumer was the page note 57 deleted, so the document went with it at
**#270**; four cross-cutting assets moved here first, at #278, as numbered
sections between the introduction and the analysis body:

| Front key | Section | Why it is here and not in the body |
|---|---|---|
| `conventions` | Axes and sign conventions | The only statement of the frame either front end made: prose, the sign-conventions table and three static diagrams, all read from `conventions_tex.py`. |
| `factors` | Governing safety factors | The load type table (design note 90): every analysis case type, its Part 23 and Part 25 paragraphs and its factor. The authority every per-case SF is a view of; delivery is LIMIT and the statement replaces the multiply (note 49 OR-116). |
| `coverage` | Conditions analysed and FAR coverage | What the run did **not** cover, classified — the gap list, from `coverage.py`. |
| `package_files` | Files in this issue package | The bundle manifest, read by a reader rather than an archivist: every file the package carries, what it contains and where it is summarised. |

- **Front matter, not appendices.** An appendix is appended and never inserted
  (OR-50), and a section stating the frame every later number is in belongs
  **before** what it governs.
- **One builder.** `sloads/report/front_sections.py` builds these and takes its
  heading as an argument: the merge **SHALL NOT** be implemented as a copy,
  which is the drift the convergence exists to end (practice 3). It built them
  for *both* documents between #278 and #270, which is what made the copy
  impossible rather than merely discouraged; the second document is gone and the
  heading stays a parameter, because numbering is the document's and not the
  builder's (F-R2).
- **The file list is the document's, not the packager's.** `OracleDocument.data`
  is computed by `build_oracle_document`, so the section is an ordinary built
  section: a list that appeared only when a package was assembled would make a
  section INCLUDED in the plan and absent in the render.
- **Nothing leaves unaccounted.** Every other section key of the retired
  document **SHALL** be declared in `front_sections.SUMMARY_DISPOSITION` with
  its successor, the front section it merged into, or the reason it retired; a
  key with none fails the suite (`tests/test_front_sections.py`, note 60 gates
  11 and 12). The key list moved from `content.SECTIONS` to
  `front_sections.RETIRED_SUMMARY_SECTIONS` at #270 with the document's
  deletion: an accounting whose subject has been deleted accounts for nothing,
  and gate 12 would have stopped being enforced at the commit that made it
  matter.

## 3.3 The Loads Configuration group

Agreed 2026-08-30 (OR-8 iteration 2). Section 2 collects four analysis steps as
subsections of one numbered section: 2.1 Geometry, 2.2 Weight and Mass
Properties, 2.3 Structural Design Speeds, 2.4 Flight Envelope.

- **Grouping is declarative.** `oracle_content.SECTION_GROUPS` names the members;
  `section_plan` numbers the group at the top level and its members as `N.1`,
  `N.2`, ... Every step **SHALL** still have exactly one home, so G-OR-2 is
  unchanged. A group's members **SHALL** be contiguous in workflow order.
- **The document names its own sections.** `oracle_content.DOCUMENT_TITLES`
  maps step key to printed heading, and a heading **SHALL NOT** be taken from
  `WorkflowStep.title`: that is the oracle GUI's navigation label, written for a
  different audience, and renaming a nav item must not retitle a signed report.
- **2.1 states every lifting and control surface, one table each** (owner,
  2026-08-30): wing planform, horizontal tail and elevator, vertical tail and
  rudder, aileron, flap, and one table per trim tab. Each carries the surface's
  area, its planform figures, its tail arm stations where it has them, and its
  control deflections.
- **These are the first values read from the project rather than from a
  `ModuleResult`.** No module returns a control-surface area or a throw, so the
  only source is the definition the analysis was given. Echoing an input is not
  recomputation — OR-6 forbids re-deriving a value, not reporting one — but the
  section **SHALL** state that they are the configuration *as entered* and not
  analysis output, **once**, in its prose. The rows are declared as data
  (`oracle_sections._HTAIL_ROWS` and its siblings) so a renamed or dropped input
  field fails the suite rather than silently emptying a row.
- **A surface key SHALL NOT reach a heading.** `TabInput.surface` carries the
  analysis's own `"htail"`; the document says "horizontal tail", for the same
  reason `DOCUMENT_TITLES` exists one level up.
- **2.2 states the weight and CG cases analysed**, one row each: case name,
  role, weight, Xcg, Zcg and analysis. A note under it **SHALL** explain what
  role and analysis govern — which load families the case is carried into, and
  which of the landing analysis's three positional loadings a ground case
  supplies. A flight case has no role and prints a dash, never a blank cell.
  The analysis tags **SHALL** be printed in a declared order: `CgCase.analyses`
  is a set, and set iteration order is not a document property the determinism
  gates can rest on.
- **The CG-case table's note SHALL state whether each case's loading is that
  case** (#300), ground cases included. The table prints the case as entered; the analysis flies
  a loading — entered, or searched from the weight data base — and
  `mass_distribution.case_loading_checks` compares the two. The note states the
  bands the check holds (a solved ballast row exactly, a loading with no
  ballast within the search's match tolerance on Xcg and Zcg, an entered one
  within the D-25a echo band), how many checked cases hold, and names each one
  that does not with its loading's figures against the table's. It is read
  from the check's owner, never recomputed, and `_UNSTATED_CHECKS` in
  `tests/test_mass_distribution.py` stays empty.
- **The CG-case table SHALL state Xcg in percent of MAC beside the station**,
  and **SHALL** state the relation it used. The entered CG limits are given in
  %MAC and the cases in stations, so a table that prints only the station makes
  every reader convert by hand against whichever XLEMAC and MAC they can find.
  Three rules:
  - The column **SHALL** come from `derived_geometry.mac_reference` and
    `station_to_pct_mac` — the one resolver and one relation the limit lines
    and the summary report's `% MAC` column already use (C210-13). This is a
    change of reference, not a derivation, and is the third and last source
    G-OR-3 admits in section 2.
  - The note **SHALL** print the relation both ways —
    `%MAC = 100 (X - XLEMAC) / MAC` and `X = XLEMAC + (%MAC / 100) MAC` — with
    the XLEMAC and MAC in use and whether they came from the typed override or
    the wing planform of 2.1. A percentage of MAC is not checkable without the
    pair behind it.
  - Where no reference resolves, the column **SHALL** print a dash and the note
    **SHALL** say why. `station_to_pct_mac` answers `0.0` on a degenerate MAC by
    contract, and a column of zeroes reads as a centre of gravity at the leading
    edge (OR-32).
- **2.2 carries the weight and centre-of-gravity envelope figure** (design note
  45 WE-8, built 2026-08-31 — the oracle's own p140, *"USEFUL LOAD ENVELOPE AND
  STRUCTURAL LIMITS"*). Five rules govern it:
  - It **SHALL** draw **both** loading edges — the discretionary items added
    most-forward first and most-aft first. Drawing one is not a partial figure
    but a misleading one: on the GA6 the forward edge never approaches a limit
    while the aft edge passes 2.2 in beyond the aft-gross station, so a reader
    takes containment from a figure that has not shown it. Both edges come from
    `weight_envelope.loading_envelope`, whose aft half `WTENV.BAS` computes and
    the port did not carry until note 45.
  - The structural limits **SHALL** be drawn as one **closed** envelope, and
    **SHALL** be omitted entirely when any corner is unentered rather than drawn
    with a side missing — a limit boundary with a gap in it reads as permission.
  - Every entered CG case **SHALL** be marked. Cases sharing a weight and
    station **SHALL** share one marker and state both names; the GA6's `CG3` and
    `fwd light` are the same loading, and two labels on one point are a smudge
    rather than information.
  - The plotted vertices **SHALL** be tabulated beside the figure, from WTENV's
    own `ModuleResult` (G-OR-3) rather than swept by the report. The table
    **SHALL NOT** name the item added at each vertex: the analysis does not
    carry it, and the note under the table says so instead of the report
    inferring it.
  - The figure **SHALL** have one owner shared with the summary report
    (`report.content.weight_cg_plot_data`, OR-7). The oracle report **SHALL NOT**
    grow a second builder for a figure the other document already draws.
- **Section 2 states no load in force or moment units.** Its load factors *are*
  loads — n is a limit load factor — but they are dimensionless and LIMIT, so no
  value in section 2 **SHALL** be scaled to ultimate or carry the `-ULT` marker,
  and no table **SHALL** state a safety factor. Values still pass through the
  shared render owners rather than being formatted by hand, so the section never
  decides what a load is. (`to_ultimate` was one of those owners and was deleted
  by OR-116; `ultimate_units` survives for the two already-ultimate families.)
- **No table note SHALL claim that load factors are not loads** (owner,
  2026-08-30). An earlier draft carried exactly that under every table; it is
  wrong, and it was removed rather than reworded. Where a load factor is
  reported it **SHALL** be identified as LIMIT — the V-n figure captions and the
  corner table do this at point of use.
- **2.3 pairs each value with its regulation's floor.** A design speed or limit
  load factor **SHALL** be printed beside the FAR 23 minimum the module computed
  for it. No compliance verdict is printed: whether a value complies is the
  reviewer's finding, not the generator's. A paired table **SHALL NOT** print a
  `Units` column no row fills: a limit load factor is dimensionless, and a blank
  cell reads as a unit that went missing rather than one that does not exist.
  "g" is not that unit -- it names an acceleration the table does not state.
- **2.4 plots produced design points only.** The envelope boundary is the
  polyline through the cases FLTLOADS returned, one figure per loading and
  altitude block. `vn_diagram.build_vn_diagram` **SHALL NOT** be used: it is
  documented as an approximate Structural-Speeds sanity plot with a
  constant-CLmax stall boundary, which on the reference GA wing predicts n = 3.51
  where the analysis computes 3.80 — an 8% disagreement that would put the
  report's own design points off their own boundary. The subsection **SHALL**
  say that the boundary is curved between the plotted points. Gust cases are
  drawn as marked points, never as boundary vertices.
- **A V-n figure carries no caption of its own.** What a caption would say is
  the same for all of them — they differ only in loading — so the construction
  statement, and the LIMIT identification of the load factors with it, is made
  **once** in the subsection body above the figures, and the caption line
  carries the block name alone. Captions **SHALL** stay empty rather than the
  rule softening to "a caption states it if it has one" (owner, 2026-08-31).
- **2.4 opens with the speed and altitude envelope** (built 2026-08-31). The
  V-n diagrams are slices of that envelope at a stated altitude, so the
  envelope is drawn before its cuts. Four rules:
  - It **SHALL** run from **sea level** to the maximum operating altitude, not
    from the shoulder altitude. Each boundary is constant in equivalent
    airspeed below the shoulder and Mach-limited above it, and the kink at the
    shoulder is what the figure is for; MACHLIM tabulates only the Mach-limited
    half, and a figure starting where the table starts shows a boundary with no
    beginning.
  - The sub-shoulder segment **SHALL** be the shoulder row's own speed held
    constant, never a second evaluation of it — every speed plotted is a value
    MACHLIM returned (G-OR-3 through a figure).
  - **Vh SHALL be marked at sea level, not drawn as a line.** `speeds.vh_kt` is
    the maximum level-flight speed at sea level and the analysis carries no
    altitude variation of it; a full-height line would assert a boundary
    nothing computed. It is not a limit speed, and the caption says so.
  - The Mach-limited half **SHALL** be tabulated beside the figure from
    MACHLIM's own `ModuleResult`, with a note stating that the boundaries are
    constant in EAS below the first row's altitude.
- **The speed/altitude figure has one builder**,
  `report.content.speed_altitude_plot_data`, shared with the summary report
  (OR-7) — which is why the summary report's own speed/altitude figure now
  begins at sea level and marks Vh.
- **The case list belongs to the load-case section**, not here; 2.4 cross-refers
  to it through the numbering owner and renders "a section this issue does not
  carry" until it exists.
- **2.1 draws one planform figure per main surface** — wing, horizontal tail,
  vertical tail (OR-45's "its planform figures", built 2026-08-31). Each
  **SHALL** show the surface's entered leading- and trailing-edge polylines as a
  closed outline, with the control surfaces that live on it filled on top, and
  **SHALL** be drawn on equal axes: a swept tapered surface on independent axes
  is a different shape from the one the loads were computed for, which is the one
  thing the figure exists to show. Regions **SHALL** be distinguished by fill
  density, never by colour (`SUMMARY_REPORT.md` §4.3). The figures and the
  surfaces they are drawn for are declared together
  (`oracle_sections._PLANFORM_FIGURES`), both directions.
- **A planform figure SHALL be TikZ source, never an image file.**
  `SUMMARY_REPORT.md` §2 *Self-containment* forbids the report referencing an
  external image, and the 2026-08-30 *Data reference* amendment reaffirms the
  prohibition verbatim while opening only the plain-text data channel. A
  planform is a closed polygon, so the properties the rule protects —
  deterministic, diffable, unit-testable as text, vector in the document's own
  fonts — cost nothing to keep here.
- **A planform figure draws a control's hinge line where one is entered, and
  only there** (design note 69 D-69.16). `SurfaceInput.hinge_line` is the
  aerodynamic hinge axis as an entered polyline (note 54 D-54.1), the line
  `control_hinge_areas` splits the fwd/aft areas at, so what is drawn is what
  the areas derive from. A control without one gets no line — a station placed
  from the area split would be an inference printed with the standing of entered
  geometry — and the caption **SHALL** say, per control, whether its hinge line
  is drawn or not entered. No caption may say the analysis carries no hinge
  geometry (`tests/test_oracle_report.py`, G-69.12).
- **2.1 closes with the airplane three-view** — plan, side and front, after the
  planforms (design note 69 D-69.15; families `airplane_plan_view`,
  `airplane_side_view`, `airplane_front_view`, pre-run, on the Geometry page).
  Every element is read through an owner Section 2 or Section 10 already uses
  and is left out and named in the caption where it is not entered: the
  fuselage outline and, in side view, its centre line where every section
  enters `z_centre`; the wing and the two tails from their **entered**
  polylines (the configuration module's rectangular tail sketch is **not** a
  source); the control surfaces shaded in the frame their parent is a shape
  in, with the hinge line where entered; each engine's thrust line as Section
  10 draws it (ASSUMED marker kept) and a propeller disc of `prop_diameter_in`
  about the resolved `prop_cg`, face-on in front view and a line of the
  diameter elsewhere; and each landing-gear leg whose static axle is entered,
  a strut from `attach` to the axle with the wheel of its rolling radius, the
  main wheels at `±tread_in/2` in front and plan view and the nose wheel at its
  attach butt line (owner ruling, note 69 Q7). Drawn to scale on equal axes;
  the frames are `_PLANFORM_AXES`' own. Nothing in it is a load and the
  caption says so.
- **A region's area is the value tabulated beside it**, read from the same owner
  — the "printed once" rule below, extended to the figures. A region whose total
  area no table states (the aileron: `AileronInput` carries its areas forward and
  aft of the hinge and no total) **SHALL** be drawn and named without an area,
  never with one summed here.
- **The vertical tail is drawn in the fuselage-station/waterline plane and SHALL
  NOT be mirrored.** Its polylines' second coordinate is a waterline, not a butt
  line. The frame decides this, never `SurfaceInput.symmetric`, which
  `examples/baron_58.project.json` sets `true` on its fin — mirroring on the flag
  would draw a second fin below the airplane.
- **A number is printed once.** Wing area is produced by the speeds module and
  printed under 2.1 Geometry, where a reader looks for it; 2.3 omits it.
- **A `far_reference` that is not a regulation is not cited as one.** The
  configuration module sets it to `"configuration"`; a reference **SHALL** be
  printed only when it begins with a part number.
- **Excluded from 2.1**: the configuration module's *Longitudinal stability
  (estimate)* and *Landing-gear geometry (estimate)* conditions, both of which
  note themselves first-order with no oracle. A first-order estimate printed
  beside oracle-locked geometry reads as carrying the same standing.
- **A planform provenance word follows the supplied-flag through one wording
  owner.** Whether a surface's polylines were supplied is
  `resolve_tail_planform`'s to answer, and every "entered"/"DERIVED" a caption,
  table row or prose sentence prints **SHALL** be built from the one word map
  (`oracle_sections._PROVENANCE_WORD`), never typed in place: the reviewed
  Baron report derived both tails and said "entered" throughout, because each
  wording was a fixed string that only coincided with the flag while every
  fixture happened to enter its polylines (#235).
- **2.1's wing planform table prints the integration of the planform the
  analyses use** — the stored surface polylines, resolved through the same
  chain as the %MAC reference — never the configuration module's parametric
  cross-check, whose regenerated trapezoid disagrees with a cranked wing by
  inches of XLEMAC (#234). The parametric condition is the fallback only when
  no stored wing integrates, the case where 2.2 has no planform pair either.

### 3.3.1 The document is a function of the oracle projection

`build_oracle_document` reduces its project through
`field_registry.reduce_to_oracle_inputs` before running anything — the same
reducer the fingerprint hashes through (OR-21, G-OR-13). A field the oracle GUI
cannot set therefore moves neither the hash nor the document, as one guarantee
with one owner. The one exception is the package-files section, which lists what
the package holds. The package's load files are not part of the document: they are
built on the project as entered (design note 87, §2).

The projection keeps two kinds of sloads field besides the original suite's own:
the `supplied` fields a delivered number depends on, and `KEPT_BY_REDUCTION` —
the fields that set the mass state each case runs at (the `consumable` flag and
an entered `loading`). The document therefore names the loading the analysis
and the deck actually carried, and editing a loading moves the fingerprint.

This is load-bearing, not belt-and-braces: section 2 quotes each module's own
certification basis, and on a concept project the speeds module takes the Part 25
Mach-margin route and says so in its note — so a concept-only field reached the
printed page, and G-OR-6 caught it. Suppressing that one field would have left
every future section free to find another.

## 3.4 Section 3: Wing Loads

Design note 44 §11 (OR-48 … OR-58) and §12 (OR-59 … OR-63). Four subsections
and one appendix, built from the `wing_loads` step
(`AIRLOADS+WINGINER+NETLOADS`).

- **3.1 states the wing data the cases were run from**, not the planform: the
  planform is 2.1's and **SHALL** be cross-referred rather than repeated.
- **3.1 defines the loads reference axis.** Every distributed load in the section
  is stated about it, and the **torsion is the only quantity the choice moves**.
  The replicated programs accumulate about the local 25 % chord, so for the
  oracle the LRA *is* the quarter chord; in this suite the axis is entered per
  surface and the torsion is transferred at the delivery boundary. 3.1 **SHALL**
  carry the axis point (X, Y, Z) at each load station and a planform figure with
  the axis drawn on it. The axis **SHALL** be drawn as an open path: closing it
  would cut a chord from tip back to root that no part of the airplane follows
  (`content.Series.closed`).
- **The axis a torsion is stated about SHALL be named wherever it is printed**,
  in the column header, the figure title or the table note. The oracle
  projection (§3.3.1) resets the entered axis to the quarter chord, which is why
  an oracle report cannot print a 40 %-chord torsion for a project that enters
  one — the document is a function of that projection, not of the file.
- **3.1's span loading is `c*cl`, not running load**, drawn at three wing lift
  coefficients: `CL = 0` (the basic distribution alone), `CL = 1.0`, and
  `CL = CLmax`. `CLmax` **SHALL** be the aero set's own `stall_cl`, never a
  constant chosen here. Each curve **SHALL** be AIRLOADS' own distribution
  evaluated at that target `CL` — the report calls the owner once per
  coefficient and **SHALL NOT** combine the additive and basic parts itself.
- **The flaps-down span load is drawn from the wing's landing section data, at the
  same three coefficients, `CLmax` being the flaps-down set's own `stall_cl`.** Where
  a project enters none it **SHALL** be stated absent, never filled with the clean
  set. 3.2 then also carries a table of the critical flaps-down wing conditions, each
  with the root load it is the extreme of (design note 89).
- **3.1's coefficient curves are the airplane *less its tail*** — the tail-off
  data the balance solves against — with the balanced conditions marked on
  them. There is **no tail-on lift coefficient in this suite**: the balance
  carries the tail load as a separate force rather than inside the coefficient,
  so a marked point sits on the curve and the section **SHALL** say that rather
  than implying a second curve exists.
- **3.2 is the run register**: one row per selected case with its case ID,
  condition, 14 CFR paragraph, CG case and weight, speed, altitude and
  `Nz`/`Nx`. This discharges OR-41. It also states the axes and sign convention,
  and **SHALL** compose its own cross-references through the numbering owner —
  a subsection reference typed as "3.1" is the F-R2 defect one level down
  (`oracle_content.subsection_ref`).
- **3.2 states the sign convention of its load factors and whether the set is
  enveloping.** `Nz` in a wing case is the *inertia* load factor, the negative of
  the airplane's flight load factor, so a +3.8 g manoeuvre prints as −3.8. Every
  load factor in the table is negative whichever kind of condition it is, so 3.2
  **SHALL** state the convention and **SHALL** state — from the analysed set, not
  by assertion — whether it holds a negative-load-factor case. A set of
  positive-g cases alone does not envelop the wing.
- **3.2 states where its case list came from.** Two paths reach a wing case set:
  the critical-load selection's search, and a case list entered on the project,
  which wins when present. 3.2 **SHALL** name which, **SHALL** state what the
  V-n matrix enumerates — every combination of configuration, weight/CG case,
  altitude and condition, since a V-n diagram itself states none of those — and,
  where the list is entered, **SHALL** tabulate every condition the selection
  names against whether it was run.
- **SELECT's subset is the critical set.** 3.3 tabulates its root values and
  3.4 plots every one of it; no second criticality rule is invented for the
  report. 3.4 carries one figure per quantity — `Sz`, `Mxx`, `Myy`, `Sx`,
  `Mzz` — showing the **net** loads only, and **SHALL** state that they are
  summed from the tip inboard.
- **The cases 3.2, 3.3, 3.4 and the appendix state SHALL be one set**, in one
  order: four projections of the same analysis.
- **Every load in section 3 and its appendix is LIMIT, with the safety factor
  stated per case and applied nowhere** (OR-89, then OR-116 for the whole
  project). It is not marked `-ULT`: under OR-118 that marker is reserved for the
  two families the regulation prescribes already ultimate. This is what makes the
  section readable against Appendix A at all — the printed oracle is a *limit*
  oracle, and while §3 rendered ultimate it printed 1.5× the manual's figures
  with nothing to catch it, because the oracle tests compare at calc level and
  never cross the render boundary.
- **3.2 owns the notation and the derivation.** It **SHALL** carry a symbol
  table giving, for every symbol section 3 or its appendix prints, the quantity,
  its units, and **whether it is an applied increment or a cumulative load** —
  and it **SHALL** write out the recurrences that build `Sz`, `Sx`, `Mxx` and
  `Myy` from the applied set, naming which terms are position transfers a
  structural model generates for itself. A column heading anywhere in section 3
  **SHALL** name a symbol from that table and nothing else.
- **Appendix B is a structures deck, and is split in two.** B.1 is the
  **applied** set: per row, the point the load acts at (`X`, `Y`, `Z`) and the
  load applied there (`Fz`, `Fx`, `Myy` free). B.2 is what the structure
  **carries**: `Sz`, `Sx`, `Mxx`, `Myy`, `Mzz` against station. No load column is
  shared between them. B.1 **SHALL** carry its own coordinates — a force
  without its point is half a load definition, and a deck that sends the reader
  to another section for the other half is not one.
- **The applied moment SHALL be the free moment**, never a difference of the
  cumulative column. `Myy` accumulates a section moment *and* two position
  transfers of the outboard shear across the bay's sweep and dihedral; only the
  first is applied, and the two are not close — on `ga6_normal` PHAA's outboard
  strip they are opposite in sign. By the same argument `Mx` and `Mz` have no
  applied increment and **SHALL NOT** be given one.
- **B.1 SHALL state all six body-axis components, printing the structural zeros
  (OR-65).** `Fy` is zero for every row of this load set — the wing chain has no
  spanwise strip-load producer, no delivered wing condition is lateral, and no
  couple can create a force. `Mx` and `Mz` are zero **at the load station**, a
  strip applying forces and a section moment and nothing else. **Since note 56
  D-56.9 that is not the same as zero in B.1**, and the note SHALL say so: the
  set is summed onto the beam's grids, and moving a force across an offset makes
  a couple about the axes transverse to it — up to 839 lb-in of `Mx` on
  `baron_58`'s h-tail rows, against an identically zero station set. Each zero,
  and each column that is zero only at the station, **SHALL** be printed with
  that reason stated in the table's note. A
  reader building `FORCE`/`MOMENT` cards from a partial vector cannot tell a
  zero from an omission, and the earlier rule (omit `Fy` lest a zero read as a
  measured zero) traded one misreading for a worse one.
- **The map from the calc's moment convention to body axes SHALL have one owner
  (OR-66).** The calc stores `Mxx`/`Mzz` as positive-magnitude beam integrals,
  so against a right-handed `r × F` the second is negated; B.1 and the exported
  CSV both take their moments through `report.applied.applied_body_moments`
  and neither restates the sign.
- **B.1 SHALL be a view of the exported applied set, not a second assembler
  of it (OR-64).** The rows come from `report.applied.applied_loads`,
  the same owner behind the `wing_applied_loads.csv` download on the Wing Loads
  page and in the Export bundle, so for one project the appendix and the
  file hold the same rows; the package builds the file on the project as entered
  and the appendix on the FAR 23 reduction (design note 87). The
  report converts and marks at its own boundary, as it does for every other
  export-owned row shape.
- **Every concentrated wing mass SHALL reach B.1's load set.** `WINGINER` steps
  the cumulative shear at each mass and leaves the per-strip loads panel-only,
  so a deck built from the strip table alone loses the whole of the point-mass
  inertia relief — on `baron_58` PHAA, 4,821.5 lb of a 5,004.1 lb root shear. A
  point mass produces no free moment: every moment it makes is its force through
  an arm its own coordinates state.
  **It is no longer a row of its own** (note 56 D-56.9), and the change is
  stated rather than left for a reader to notice: the mass is summed into the
  row of the grid nearest it, with the couple that moves it there, so its
  *name* is no longer an appendix caption. The item's identity, position and
  weight are in the weights input tables, which is where a reader looks for an
  item; B.1 promises the load a model is given, and a grid row is exactly that.
  The requirement the caption served — that the relief is not silently missing —
  is unchanged and is where the number above is checked.
- **The applied set SHALL close onto the cumulative one.** Summed tip inboard,
  with each point mass entering through its own arms, the six applied components
  reproduce the published `Sz`, `Sx`, `Mxx`, `Myy` and `Mzz` at every station of
  every case. This is the gate under the whole appendix: a model is given the
  applied loads and returns the internal ones, and if the two disagree here they
  disagree there, invisibly.
  **The closure is on the resultant, and the distribution is stated** (note 56
  D-56.9/D-56.10). Lumping onto the grids preserves each load's resultant about
  every reference exactly, so the totals still close; what it moves is where the
  set says the load is carried, and a load that crosses a cut on its way to its
  grid takes its share of the internal V/M/T at that cut with it. The report
  SHALL state the size of that with a VMT comparison rather than absorb it.
- **B.2 SHALL state chord bending `Mzz` (OR-71, superseding OR-70).** It is
  computed for every case, oracle-locked at the root (Appendix A p222), printed
  by `wing_span_loads.csv`, printed at the root by 3.3, and named by the
  closure gate above — and at the root it exceeds the torsion beside it on four
  of the five example cases. The earlier omission was recorded as "not
  delivered by this analysis", which was never true of the number, and OR-70's
  own reason (a beam `Mzz` beside a body-axis `Mz` mixes conventions) does not
  hold: B.2 already prints `Mxx` beside B.1's `Mx`, and 3.2 already defines the
  difference. 3.2 **SHALL** print `Mzz`'s recurrence with the other four.
- **3.4 SHALL plot every quantity B.2 tabulates (OR-72, superseding OR-55's
  `Mzz` omission).** The figure set and the appendix's cumulative column set are
  the same set, so a column cannot arrive unplotted by omission rather than by
  decision.
- **B.2's note SHALL restate the sign, not only cross-reference it (OR-73).**
  Its `Mzz` and B.1's `Mz` are opposite in sense and B.1's `Mz` is identically
  zero, so nothing else on the page would warn a reader who looks a number up
  rather than reading the section through. 3.2's notation table remains the
  definition and the note **SHALL** name it.
- **A notation symbol SHALL be data on the value, never a substring of its
  label (OR-74).** `LoadValue.symbol` carries it and `net_loads` populates it;
  parsing was never available, since `"Root torsion Myy (25% chord)"` does not
  end in its symbol and two labels carry the same one. This is what makes the
  "names a symbol from that table" SHALL checkable where the heading is prose.
- **The notation guard SHALL walk section 3's own tables, not only the
  appendix's (OR-75).** The rule says "anywhere in section 3"; a guard that
  covered two of its tables let 3.3 ship the heading "Root chord bending Mzz"
  against a notation table that did not define `Mzz`.
- **Every appendix SHALL start a fresh page**, and Appendix B **SHALL** be
  landscape throughout — one orientation per appendix, so it survives a column
  being added rather than being re-decided per table.
- **Wing Loads is Appendix B, behind Appendix A.** Slot A was reserved ahead of
  it (OR-50) so the lettering could not move under a signed issue, and is now
  filled by the V-n condition register — §3.13 owns that appendix, the retired
  input echo included (OR-194).

## 3.5 Section 4: Fuselage Loads

Design note 44 §13 (OR-94 … OR-102), §14/design note 50 (the carry-through) and
§15 (OR-108 … OR-113). **Five** subsections and one appendix, built from the
`fuselage_loads` step (`NETLOADS`, Reference 1 Chapter 15 p103, primary module
`body_loads`).

- **Five rather than section 3's four.** §15 gave the section a summary an
  analyst turns to first, and folding the manual's own summary into a subsection
  about closure machinery would make it a footnote to the machinery. The
  per-station numbers go to **Appendix C**, not into the body.
- **Section 4 projects the published `ModuleResult`; the builder is read for the
  station table only.** The cases, the critical values and the register come from
  `body_loads`' own `ConditionResult`s, identical in mechanism to section 3's, so
  the section and the GUI provably show one case set. The station table and
  Appendix C read `build_body_loads`, because that is where stations live and no
  result type carries them.
- **4.1 states the beam, and states where the beam's mass came from.** The
  station table is the mass SSOT's **derived** table unless the project marks its
  entered stations an explicit override, and 4.1 **SHALL** say which of the two
  it is, tabulate station and weight, and print the beam's total against the
  airplane's own weight so a reader can see the beam is whole. It **SHALL** ask
  rather than assert: in this document the answer is always "derived", because
  the override switch is `Origin.SLOADS` and the oracle projection strips it, but
  a section that asserted a derivation the analysis had not made would be
  OR-57's defect in a second place.
- **Every mass reconciliation the analysis computes is stated on the page that
  ships** *(#257)*. `mass_distribution` compares the suite's two mass models at
  four points — the partition, the wing tie, the entered-against-derived
  fuselage stations, and an empennage surface weight — and a check whose answer
  reaches only the Weight & Mass screen is a check the reader of a
  certification document cannot see. So: 4.1 **SHALL** state how far the
  entered station table is from the beam actually integrated, as a weight and a
  share of the beam, and **SHALL** name any modelled empennage surface no
  weight item is tagged to, whose mass therefore rides that beam. 3.2 **SHALL**
  state whether the itemized wing rows and the mass WINGINER distributes are
  one wing. 5.4/6.4 **SHALL** state the surface weight applied against the air
  load and whether it was derived or entered as an override — and **SHALL**
  state an air-only distribution as an absent inertia relief, never as a
  weightless surface, which is the defect step B1 was made to end. A subsection
  that renders no distribution states no weight, because none was applied.
  Gated by name (every `MassCheck` producer is read by `report/`, or carries a
  written exemption) and by effect (the rendered document carries the numbers),
  `tests/test_mass_distribution.py`.
- **4.1 and 4.4 state the carry-through, and state whether its spar stations
  were entered.** The wing-attach fitting loads are sizing loads, and on every
  example this report ships they are computed against stations nobody entered.
  `CarryThrough.assumed` is the provenance flag, and 4.4 **SHALL** state it
  **beside the fitting-load table itself**, in the same visual field as the
  numbers, and **SHALL** state it as a fact about this airplane rather than about
  the tool. The spar pair is an oracle input (note 50 OR-121…OR-127), so the
  entered branch is reachable through the GUI and through the projection.
- **4.2 is the run register**: one row per fuselage condition with its case ID,
  condition, 14 CFR paragraph, V-n point, CG case, weight and safety factor. Two
  paths reach a fuselage case list — the persisted `envelope.critical` filtered
  to the fuselage, or a fresh selection — and 4.2 **SHALL** name which. It
  **SHALL** ask the module that makes the choice rather than deciding for itself.
- **4.2 states the sign convention of its load factors, and states that it is
  not section 3's.** Section 3 prints the *inertia* load factor and section 4 the
  airplane's own flight load factor, so a reader carrying one section's rule into
  the other reads every condition backwards. Each section **SHALL** state its own
  in its own words, and 4.2 **SHALL** state — from the analysed set, not by
  assertion — whether it holds a negative-load-factor condition. The condition
  names carry the sense in words (`AFT UP BENDING`), which is exactly why a name
  is not allowed to stand for the number.
- **The quantities section 4 delivers are `Fz`, `Sz` and `Myy`, and the absences
  are written into the derivation rather than printed as zero columns.** Chapter
  15's beam is a symmetric-flight vertical solve; the lateral body case is a
  different analysis with a different producer. A column of zeros reads as a
  measured zero, so 4.2's notation **SHALL** name the three symbols it uses and
  the prose **SHALL** state what is absent and why.
- **4.3 is the manual's own critical-fuselage summary** (Appendix A p198), all
  seven blocks. Blocks 1, 2, 3 and 7 are published by `body_loads` — until note
  44 OR-108 `run()` computed and discarded them. Blocks 4 and 5 are the pull-up
  maneuvers, whose quantities belong to the tail analysis: they **SHALL** be read
  from SELECT's own h-tail conditions and never reassembled, and **SHALL** carry
  a stated reference to the Tail Loads section, which is the manual's own device
  ("SEE HORIZONTAL TAIL LOADS FOR FURTHER DATA"). Block 6 is the landing
  advisory and refers to Landing Gear Loads.
- **Weight and CG are case identity and are stated by lookup.** `CaseRef.cg`
  names the case and the entered CG case resolves it to a weight and a station;
  4.3 **SHALL NOT** recompute either. `CG4 → 73.09 in` and `CG3 → 72.64 in`
  reproduce p198's printed `XCG` to the digit for that reason.
- **The unbalanced pitching moment is published from SELECT with its equation
  cited.** It is the one field of p198 with no owner this project could state,
  and it is not reconstructible from the printed page by inspection. Recovered
  from `SELECT.BAS` 5210/5262/5410/5560 and cited in `00_theory_sources.md`; the
  sign asymmetry between the unchecked and checked forms is the original's and is
  ported as found.
- **`FS 50 PERCENT HORIZ TAIL` SHALL print the entered station, never the
  manual's zero.** The manual prints `0` while its own tail-loads echo states
  270.357, and the moment printed below it closes only with the real station.
  Registered in `02_approved_corrections.md`.
- **An advisory is carried only where it names something true.** Block 7's
  pitching-acceleration warning states a limitation this analysis still has — the
  linear half of p103's "linear and pitching load factors" is modelled and the
  pitching half is not — and **SHALL** name the open item behind it (**M4-21**).
- **A closure-artifact result SHALL be stated and SHALL NOT be printed as a
  distribution.** With no carry-through resolvable, the beam is closed by a
  self-equilibrated whole-body correction that has no physical source: it
  relieves the wing region and loads the tail cone. 4.5 renders it through the
  OR-32 gap-state machinery rather than a fourth way of saying the same thing.
- **Every load in section 4 and Appendix C is LIMIT, with the safety factor
  stated per case and applied nowhere**, and none is marked `-ULT`. p198's own
  figures are limit loads, so an ultimate section 4 would have invited a reader
  to compare 1.5× against 1× — the defect note 49 E-c found in section 3.
- **No load in this document carries a 14 CFR Part 23 Subpart D special factor.**
  The casting, bearing, fitting and control-surface-hinge factors of 23.619,
  23.621, 23.623 and 23.625 qualify a material allowable or a fitting's strength
  at the stress analysis, not the external load a loads analysis delivers. 4.4
  states the consequence where the fitting loads are printed and cites the
  decision (note 44 §16).
- **4.1 draws the body in side view (owner, 2026-09-07).** A station table
  answers *how much, where along the body*; it cannot answer *does this look
  like the airplane*. The figure is in the X-Z plane, which is the plane
  Chapter 15 solves in, and carries the three things a reader checks the beam
  against: each station's mass at the waterline it acts at, the beam those
  masses are carried on, and the stations the load enters and leaves at — the
  wing carry-through's two spars and the horizontal tail's balancing load.
- **The beam table states where the mass is, and the beam says where it runs
  (owner, 2026-09-07; schema v62).** `FuselageStation` gains `y`/`z`, the
  weight-weighted centroid of the items lumped at that station, and 4.1 **SHALL**
  state them alongside the beam's own waterline and **SHALL** say that
  Chapter 15's vertical solve reads neither — only `x` enters its shear and its
  bending. On `ga6_normal` the body mass spans waterline 52 to 105 about a beam
  at 87.7, and a reader who took the spread for something the loads used would
  be reading a fact about the airplane as a fact about the analysis.
- **The case reference is the identity in every table (owner, 2026-09-07).** The
  pull-up and wing-attach tables drop their condition-name columns: `F-01` is
  the machine identity (M4-9) and the name is stated once, in the register.
- **Appendix C places its stations (owner, 2026-09-07).** `X`, `Y` and `Z` on
  every row: the body beam runs down the centre plane on the fuselage loads
  reference axis, so `Y` is zero by construction and `Z` is that axis's
  waterline — the position of the structure, not of the mass it carries.
- **Appendix C is a view of the export owner, not a second assembler.** Its rows
  are the ones `report.applied.applied_loads("fuselage", ...)` produces, in the
  same order with the same grid identifiers, converted at this document's own
  boundary rather than the solver deck's. (It read `body_span_load_csv` until
  note 56 D-56.2 deleted that deck companion; the underlying row set is the
  same one, which is why the appendix did not change with it.) It **SHALL** start a fresh page and be landscape, on
  Appendix B's rule.


## 3.6 Section 5: Horizontal Tail and Elevator Loads

Design note 44 §17 (OR-128 … OR-138). **Five** subsections and one appendix
(OR-130 agreed four; the input-data subsection was added by the owner's review
of 2026-09-07), built from the `tail_loads` step (`TAILDIST`, Reference 1 Chapter 10, primary
module `taildist`), which is **split by surface**: the horizontal tail is section
5 and the vertical tail is section 6.

- **The tail is two sections, not one (OR-128).** An analyst reads by surface —
  the horizontal tail's totals, its chordwise profile and its span loads are one
  story, and the vertical tail's are another. The alternative, one grouped
  section with the two printed as subsections, forces method-major numbering
  (chordwise, then spanwise) and splits each surface across two headings.
  Everything below the tail renumbers, which is free: `section_number` derives
  from position and no cross-reference is ever written as a literal.
- **G-OR-2 is amended: one step, one declared *partition* (OR-129).** The
  original rule was one step one section, asserted as list equality against
  `oracle_steps()`. `tail_loads` publishes conditions for both surfaces, so the
  rule becomes coverage: every result-producing step is covered by exactly one
  partition of sections, with `component` the partition key. The replacement
  gate is stronger than the counting one — **every published condition SHALL
  land in exactly one section**, so a condition that lands in none, or in two,
  fails. Sections are selected and deselected by *section* key, so an analyst
  may drop one surface and keep the other.
- **The spanwise loads are appendix content read from a non-step producer
  (OR-130a).** `tail_span_loads` carries no `.BAS`, produces no slice a `.BAS`
  step requires, and is therefore outside `oracle_steps()` and outside the
  oracle GUI's page set — so 5.4 cannot be a section derived from it, and does
  not need to be. The wing already has this shape: §3.2 owns the notation while
  the station-by-station numbers live in Appendix B, which OR-59 ruled is a
  deliverable format and OR-64 made a view of the export owner. 5.4 **SHALL**
  own the notation, the beam and the closure that stands in for the absent
  oracle, and **SHALL** put the per-station table in Appendix D.
- **Each section states its selection method in its own terms (OR-131).** The
  candidate pool is the same for both surfaces — the entire balanced envelope,
  filtered by flight condition, one governing case per requirement — but the
  categories differ, nine for the horizontal tail against four for the vertical,
  and a reader carrying one section's list into the other reads a different
  airplane. Neither section **SHALL** cross-reference the other for it.
- **Every condition states the load its control surface carries (OR-132).**
  Published on **every** condition, not on the two that happened to carry one:
  the elevator load is a pure function of the 25 %/50 % split every condition
  already holds, and a critical-case table with a blank control-surface column
  on seven of nine rows states nothing the analysis could not supply. Second
  **OR-15 admission** over `sloads/modules/select.py`; the horizontal half is
  published in `_htail_condition`, the one constructor every condition passes
  through, rather than at nine call sites.
- **A quantity whose provenance changes the number is stated beside it
  (OR-135).** The unsymmetrical row **SHALL** state its RH/LH split **in the
  same row** as its elevator load — adjacency is the whole of the ruling, since
  alone an elevator load on an unsymmetrical case reads as one surface's load
  when the case's whole content is that the two sides differ — and the checked
  pair **SHALL** state the pitch inertia it was computed with.
- **The registered 23.427(a) deviation is stated where the case is introduced
  (OR-137).** The reference's printed sample output omits the unchecked
  manoeuvres from its own 23.427(a) candidate set; the program listing it prints
  includes them, and the regulation spans 23.421 through 23.425. The listing and
  the regulation govern, and 5.1 states it in words so an analyst comparing
  against the page finds it explained rather than discovering it.
- **Non-conventional tail arrangements are stated, and the vertical tail's
  spanwise loads are withheld for them (OR-133/OR-134).** The statement is made
  in full in section 6, where the loads are withheld, and section 5 **SHALL**
  carry a pointer to it and **SHALL** say that its own loads are unaffected.
  The withholding is the **report's only**: the calc, the decks, the CLI and the
  GUI are untouched, because the spanwise vertical-tail results are what the
  balanced deck's lateral cases close ΣFy = 0 against. A `V_TAIL` or a
  `CRUCIFORM` triggers it, which makes that field load-bearing and its
  docstring **SHALL** say so. **A `T_TAIL` does not** (design note 51 D-51.11,
  #328): its fin carries the h-tail's load path (below).
- **The surface is the vertical tail; "fin" is retired (OR-138).** "v-tail"
  where space requires, `vtail` as the code token.
- **The section opens with the surface it was run on (owner, 2026-09-07).** A
  fifth subsection ahead of the rest, on section 3.1's shape: the planform with
  its control surface, the loads reference axis drawn through the very stations
  the distributed loads are stated at, and the axis station by station. The
  aerodynamic constants move here from the chordwise subsection, because they
  are derived from the surface's geometry rather than from the pressures they
  scale. §2.1 keeps its own planform figure: that one answers *what shape is
  it*, this one answers *where are the loads*.
- **Every tail table keys on the case reference (owner, 2026-09-07).** `HT-01`,
  not the condition name — the case reference is the machine identity every
  other deliverable uses (M4-9), and the condition name and its regulation are
  stated once, in the register, rather than repeated in four tables. The
  register gains the safety factor, so the factor is stated wherever the case is
  named. The aerodynamic-state table prints **ahead of** the loads table: a
  reader checks what the airplane was doing before reading what that did to the
  surface.
- **5.5 states why there is no hinge moment (owner, 2026-09-07).** The hinge
  line is known — it is the chordwise station the pressure distribution is built
  on — so a missing hinge moment is a modelling choice and not a missing
  calculation, and the subsection **SHALL** say so and name the two inputs that
  would change it (the hinges' and the actuator's span stations, which select
  the discrete load path). A column of dashes is not a statement, so the control
  columns go rather than print empty.
- **Appendix D is an applied-load deck and nothing else (owner, 2026-09-07).**
  Appendix B splits applied from carried because the wing section is where a
  reader checks a beam model's own answer; the empennage appendix is a deck to
  load a model *with*, so what the structure carries is stated at the root in
  the section instead. Its column set, frame and structural-zero rules are
  **§3.8's** (note 44 §18, agreed later the same day and amending this
  section): the thirteen-column applied spine, with the zeros printed and
  named. The `Fz`-only, no-`Fx` set this section first specified is superseded
  — §3.8's *"an absence must be true"* finding is why, and one standard states
  one column set.
- **The h-tail station waterline is asked of its owner and its provenance is
  stated beside it (#236).** The waterline §5.1's station table and Appendix D
  print is `tail_geometry.h_tail_waterline`'s — the same resolution
  `tail_span` places the stations and the exported `GRID`s with — and both
  tables **SHALL** carry the provenance sentence built from that owner: entered
  geometry where `h_tail_z` is entered, the fin tip on a T-tail, and where
  nothing places the surface, the sentence **SHALL** say the printed value is
  the wing-root reference plane ASSUMED, not the surface's true waterline, and
  that no delivered load depends on it. The 2026-09-08 review (R12) filed the
  silent form: the GA-6 printed WL 78.5 for a surface at WL 111 under a note
  calling it airplane axes, and an analyst importing the points placed the tail
  32.5 in low.
- **The Appendix A tail oracles are not reproducible from the shipped
  fixture, and the document is not pinned to them.** They are selected from a
  three-altitude envelope while every case `ga6_normal` delivers is at sea
  level, so the search governs on different points — backlog **#164**, an open
  item this section did not create. The oracle comparison stays in
  `test_select.py` and `test_taildist.py`, where the right fixture is; the
  document's gates assert that it prints the module's own values and that every
  condition the oracle names is present under the name the oracle uses.

## 3.7 Section 6: Vertical Tail and Rudder Loads

Design note 44 §17, the vertical half of the same partition. **Five** subsections
and Appendix E, mirroring §3.6 exactly (OR-130): input data, design conditions,
critical loads, chordwise distribution, spanwise loads. One builder produces
both sections with the component as a parameter, which is what makes them
provably the same analysis read twice — and what carried the 2026-09-07 review's
five rulings into section 6 without a second implementation of any of them.

Everything in §3.6 applies here with the surface changed, and is not restated.
What follows is what is true of the vertical tail and of nothing else.

- **Four conditions, not nine, and stated in their own terms (OR-131).** The
  sudden full rudder deflection of 23.441(a)(1), the yaw to a 19.5° sideslip
  with the rudder held of 23.441(a)(2), the 15° yaw with the rudder neutral of
  23.441(a)(3), and the lateral gust at V_C of 23.443(c). Section 6 **SHALL NOT**
  state the flaps-extended gust absence of 23.425(a)(2): that is a *horizontal*
  tail requirement with no counterpart in 23.441 or 23.443, and printing it here
  would have section 6 borrowing section 5's method to describe an absence that
  is not its own. (Found by the OR-131 gate on the first build of the mirror —
  the shared boilerplate had carried it across.)
- **The inertia states where it came from (OR-135; design note 86 D-86.9).** The
  checked-manoeuvre and lateral gust loads vary with it, so 5.2 and 6.2 **SHALL**
  state the basis in the same table as the value: the distributed mass model at the
  condition's payload case, naming any case that took the rod estimate, or on
  `rod_estimate` the original program's estimate or the entered value. The
  one-engine-out section **SHALL** state each case's governing loading, CG and `IZZ`.
- **Non-conventional arrangements: the withholding, in full (OR-133/OR-134).**
  Stated here because this is where the loads are withheld; section 5 carries a
  pointer and says its own loads are unaffected. On a `V_TAIL` or a
  `CRUCIFORM` (a `T_TAIL` publishes, below):
  - 6.5 and Appendix E **SHALL** render the OR-32 stated state under the lead
    **"Not supported"** and no table. Not *"not produced"*: `build_tail_span`
    returns the results and the withholding is a statement about the airplane's
    arrangement, so the state is decided ahead of the results test and cannot
    become a claim that the analysis failed.
  - 6.5 **SHALL** state both paths and how they differ — the horizontal tail's
    23.427(a) unsymmetrical case never reacted through the fin (an **omitted**
    condition, not an understated one) and the symmetric h-tail set carried in
    precisely the cases that load it asymmetrically — and **SHALL** state
    positively what is unaffected.
  - **What it says about the second path SHALL be what the calc did** *(#254,
    G-OR-87 re-cut)*: no part of the path is carried on these arrangements,
    and `build_tail_span` puts no tip set on their fin, which the gate asks
    (`tests/test_oracle_report_vtail.py::test_a_v_tail_and_a_cruciform_withhold_the_span_loads_and_a_t_tail_does_not`).
  - **The withholding rests on the omitted case and the asymmetry.** 23.427(a)'s
    case is absent and the asymmetry inside the analysed cases is worth 27–73 %
    of the governing case's own root bending. It is a stated policy, and 6.5
    says so.
- **A T-tail publishes its fin, and states what rides its tip (design note 51
  D-51.11, #328).** The fin carries both loads the withholding rested on: the
  23.427(a) case as the fin condition `HTAIL UNSYM` (23.427(c)), and the AC
  23-9 induced rolling moment in every fin condition. 6.5 and Appendix E
  **SHALL** therefore render on a `T_TAIL`, and 6.5 **SHALL** state the three
  tip sets (the balancing pairing, `HTAIL UNSYM`, the induced moment), and for
  each fin condition its induced moment, its root rolling moment with the tip
  set, and `M_r/2` against the horizontal tail's governing root bending, all
  read from the results' own records. It **SHALL** also state the AC's limits:
  static strength only, no compressibility (the conditions above Mach 0.6
  named), and no dihedral (the entered value stated). Section 5's pointer
  **SHALL** say that the horizontal tail's loads do not include the induced
  moment. The case-keyed tables of section 6 name one set, with `VT-20` in the
  spanwise pair alone, since it has no SELECT total, aero state or chordwise
  profile
  (`tests/test_oracle_report_vtail.py::test_the_shipped_t_tails_publish_the_fin_and_state_its_tip_sets`).
  - **6.1's loads-reference-axis stations SHALL still print** *(owner,
    2026-09-07, question (a))*. They are entered geometry resolved through a
    planform, the same numbers §2.1's three-view is drawn from, and withholding
    verifiable geometry to document a *load* limitation costs the reader
    something and documents nothing. The table's own note **SHALL** carry the
    reason, so a station list above a withheld subsection cannot read as loads
    that merely failed to compute.
  - **6.2's register and 6.3's summary SHALL say the set is short a condition,
    and SHALL name it** *(OR-133a, owner, 2026-09-07)*. OR-133's scope was 6.5
    and Appendix E; a four-row table that looks complete reads as a measured
    completeness, which is OR-61's argument one deliverable over — and the
    summary is the table an analyst stops at. Named rather than hedged: a named
    case is one a reader can check and one note 51's D-51.1 can delete.
  - The withholding **SHALL NOT** reach section 5, 6.3's totals, 6.4, or
    Appendix D. Gated by diffing a `CONVENTIONAL` build against a `CRUCIFORM`
    one — **not** against `T_TAIL`, which really does move the horizontal tail
    onto the fin, so a T-tail diff would fail on genuine geometry and prove
    nothing about the switch.
- **`TailType` stops being a layout sketch, in the field registry as well as in
  its docstring (OR-134a, 2026-09-07).** OR-134 required the docstring and the
  `CONVENTIONS.md` §7 row. That was not sufficient. The document is a function of
  `reduce_to_oracle_inputs` (OR-43), and `tail_type` sat outside the oracle input
  set — so it was reset to `CONVENTIONAL` before the report ever read it, and
  **every airplane printed the vertical-tail loads OR-133 withholds**, three
  shipped T-tails among them. A field a delivered number depends on is
  `supplied` under `SUPPLIED_RULE`, therefore rendered by the registry-driven
  oracle form. No frozen file was touched: the form builds from the registry.

  The same defect was found one field over and is fixed in the same change:
  `geometry.surfaces[].ref_axis_pct` — the loads reference axis — was also reset.
  All seven examples enter 40 % of chord; the document stated **25 %**, moving
  `ga6_normal`'s horizontal-tail root torsion **60.8 → 34.5 lb-in** and every
  Appendix D/E applied-load X **3–6 in** off the deck card the appendix says it
  is the same load as. This contradicted **OR-51**, which had already ruled that
  `ga6_normal`'s torsion is delivered about the LRA 40 % chord and that *"the
  report must not print one and call it the other"* — the gate written with
  section 3 had asserted `25% chord` and explained the defect as a decision. The
  gate is corrected and reads the axis from the project.

  The class now has a drift guard rather than a rule: for every shipped example
  and both surfaces, the beam the document states its loads about **SHALL** be
  the beam the analysis ran (`CONVENTIONS.md` §7).
- **6.1's loads reference axis is resolved through the export owner, not read off
  the station (owner, 2026-09-07).** `WingStationLoad` documents its coordinates as
  airplane axes and for the wing and the horizontal tail they are; on the fin `y` is
  the span coordinate in the surface's own plane and `z` the root waterline it is
  measured from. Read at face value the axis drew flat along the root. The figure and
  the station table **SHALL** take their points from
  `export.coordinates.tail_station_to_airplane`, the owner the deck and Appendices D
  and E already use, so a station has one point in the figure, the table and the
  emitted card. The station table's columns are `Station X | Butt line Y | Waterline Z`
  for both surfaces, in airplane axes.
- **Appendix E is the vertical tail's applied-load deck**, `Case | GID | X | Y |
  Z | Fy | SF` — `Fy`, because the fin spans in Z and loads in Y. Two appendices
  rather than one (OR-136): an appendix serving both surfaces would have no
  section to inherit its state from, and could express the withholding only by
  going half empty.

### 3.7.1 Typesetting rules that carry content

Formatting is not usually a §3 concern. These are, because each was found producing a
page that stated something false.

- **A table column is never narrower than its longest unbreakable token.** A `p` column
  wraps between words and never inside one, so a narrower column does not wrap — it
  prints over its neighbour. Table 25 rendered `23.423(a)(1)G4`, in which the CG case
  of a design condition could not be read. The floor is absolute.
- **A table that cannot be set upright is turned, not shrunk further** (owner,
  2026-09-07). One more size step buys about 12 % and fails on the next wide table;
  turning the page buys 53 %, and 8pt type in a signed engineering document is the
  worse trade. Turning is the mechanism the appendices already use.
- **Column widths are measured against the page the table is set on.** Landscape
  `\linewidth` is 652.85pt, measured — not the 719.9pt the paper size implies, because
  `includeheadfoot` takes the running head and footer out of the block. A section's
  orientation is inherited by its subsections, which is where the appendix tables are.
- **A figure's marker legend is named by the figure.** Three loads-reference-axis
  figures legended their load stations "Design CG cases", the V-n figure's default.

## 3.8 The applied appendices: one deck in one frame

*Agreed 2026-09-07 (note 44 §18, OR-139 … OR-146). Amends §3.4's Appendix B
rules and extends them to the other three components.*

Every appendix that gives an **applied** load gives the same thing in the same
frame: the case, the point it acts at, all six body-axis components, and the
factor. B.1 (wing), C.1 (fuselage), D (horizontal tail) and E (vertical tail),
one column set in one order:

`Case | Station | GID | X | Y | Z | Fx | Fy | Fz | Mx | My | Mz | SF`

- **`Station` and `GID` are both printed, and are not one identity.** A
  concentrated wing mass has a name and no grid — the exported stick model nodes
  the load stations only — so a table keyed on `GID` alone prints a nameless
  blank row for every mass, and one keyed on `Station` alone cannot be matched
  to the deck, which is the claim these appendices make.
- **The structural zeros are printed, and the note names the producer each
  lacks.** This supersedes the earlier rule that omitted them. The reasoning
  behind that rule stands everywhere else — a column of zeros in a *results*
  table reads as a measured zero — but an appendix that is a deck is read by
  someone writing FORCE/MOMENT cards, who cannot tell an omitted column from a
  zero one. The export channel had already ruled this way for the same data.
- **An absence must be true.** Appendix E stated that the two components beside
  its normal load were "absent by construction". One of them was the fin's
  span-axis axial — 23.1 lb on `ga6_normal`, 638.5 lb on the regional jet — on a
  card the deck had been writing all along.
- **Each component's set is also a file**: `wing_applied_loads.csv`,
  `fuselage_applied_loads.csv`, `htail_applied_loads.csv`,
  `vtail_applied_loads.csv`. One per surface, not one airframe file with a
  component column: a consumer loads the surface they are sizing.
- **Each file says what its rows are** (`applied.APPLIED_VERSUS_DECK`,
  `WING_ONE_SIDE`, `BODY_FREE_BODY`; the appendices print the same sentences). A
  row is the component's own applied load and is not the deck's card, which adds
  the closure field, body-axial drag and thrust. The wing file is the starboard
  wing, with the starboard half of the centre-line load. The fuselage file is a
  closed free body whose wing reaction is a row of its own, Station
  `wing carry-through reaction`. On a T-tail the fin root table is the fin's own
  loads, without the tip set, and says so. Guard:
  `tests/test_applied_file_statements.py`.
- **The appendix, the file and the deck have one producer.** `applied_loads` is the
  single entry point, with one producer per component. The file and the deck give
  it the project as entered and the appendix the FAR 23 reduction (design note 87); **G-OR-90** holds the
  appendix's rows to the file's for one project, grid by grid and case by case.
- **A torsion symbol follows its surface's span axis.** §5.5 prints `Myy`, §6.5
  prints `Mzz`, and each notation table names the airplane axis rather than
  leaving the letter to carry it. §3.2 maps the beam symbols onto body axes two
  chapters before section 6, so the fin inheriting the wing's letter put 4,561
  lb-in of `ga6_normal` root torsion under the name of a component whose true
  value is zero.

Appendix B.2 and the new C.2 stay, and say what they are for: the **carried**
set is what a model built from the applied set should return, which is why its
frame is the beam's own and not the airplane's.

## 3.9 Sections 7, 8 and 9: the control-surface pressures

*Agreed 2026-09-07 (note 44 §19, OR-147 … OR-157). The aileron, the flap and the
tab.*

**These three sections deliver a pressure and nothing else.** They add no
appendix, no station table and no CSV. The A–E pattern exists because a wing, a
body and a tail deliver a **distributed** load a structures model integrates
station by station; a control surface delivers a pressure over a surface Section
2 already draws, and the reader applies it. §5.3 and §6.3 — the elevator's and
the rudder's chordwise distributions — are the precedent these are written to.

- **The geometry is Section 2's and is referenced, never restated.** §2.1 prints
  each surface's input table and draws the aileron and the flap on the wing and
  the elevator on the horizontal tail. A section that reprinted a deflection
  limit or an area would be the same number in two places.
- **A tab is drawn on its control surface, not on the fixed one** — the
  elevator, the rudder or the aileron — because that is what it is cut into.
- **One sign convention, in the same words in all three.** Pressure is positive
  acting normal to the surface's own plane, in the sense a trailing-edge-down
  deflection produces; a positive pressure gives a nose-down moment about the
  hinge line and a negative pressure, which a trailing-edge-up throw produces,
  gives a trailing-edge-down moment about it. The airplane axis that normal is
  belongs to the host: `z` for a wing- or horizontal-tail-borne surface, `y` for
  a rudder.
- **The spanwise distribution is stated, because the oracle leaves it
  ambiguous.** The pressure is uniform along the span and the chordwise profile
  is in fractions of the *local* surface chord. That is not an assumption added
  here: every one of the three equations divides a load by an **area**, so the
  pressure is uniform over that area by construction, and the printed profile
  integrates back to the printed load over the entered area — which is a gate,
  not a claim.
- **The pressure has one owner, and a drawn outline is never a divisor.** The
  entered analysis area and the entered planform outline are two different
  numbers, and they disagreed on three of the four examples then shipped, by
  44 % on one — until #216 reconciled each pair from its own airplane's data.
  The printed pressure is the module's either way; where the two areas differ
  by more than 2 % the section **states the disagreement** rather than
  resolving it silently in either direction, and on the shipped examples it
  now has nothing to state.
- **A tab's locator rectangle is labelled as drawn.** No tab planform is entered
  anywhere in the schema, so the rectangle is the entered area at the entered
  station — chord `MACTAB`, span `STAB/MACTAB` — and the caption says so, because
  a shape a reader could mistake for entered geometry is what this document must
  not draw silently.
- **No hinge moment is stated.** No module produces one; the *sense* is the sign
  convention and the magnitude is not derived. The same absence §5.5 states.

## 3.10 Section 10: Engine Mount Loads

*Agreed 2026-09-07 (note 44 §20, OR-158 … OR-170). Two subsections, 10.1 Input
Data and 10.2 Critical Cases.*

**All six components, at one point, in the airplane's own axes.** The oracle
prints a vertical load factor, a vertical or side load, an application point and
a single torque; this section prints `Fx Fy Fz Mx My Mz` for every case of every
engine, and the two scalars they were resolved from beside them.

- **The application point is the oracle's** — the combined engine and propeller
  CG, the point Appendix A prints as `APPLIED AT X,Y,Z`. Three stations are
  printed and the loads are quoted about exactly one of them: the mount node
  (the engine CG) and the hub node (the propeller CG) are the beam model's own
  and are geometry, printed because a reader transferring the set to a mount
  plane needs the offsets.
- **The published set is what the engine applies to the airframe**, and the
  section says so. The oracle's `ENG MOUNT TORQUE`, and the Engine Mount page's
  load-case CSV, print the same load as a single negative number about a
  forward-pointing thrust line; both stay as they are, and the guard holds the
  two to opposite signs so a third convention cannot appear between them.
- **The thrust axis is an input, resolved and owned once** (design note 53,
  superseding the derived axis this section shipped with). It is the engine's
  entered thrust line — two points, the forward one stated by name so a pusher
  needs no special case — and an engine that states none is resolved about the
  airplane's forward axis and marked ASSUMED. It is never taken from the mount
  and hub nodes: that is a line between two *mass* stations and would carry any
  error in either straight into the axis the loads are quoted about. The printed
  direction cosines make the resolution checkable on the page, and the owner is
  `export/coordinates.py`, which `CONVENTIONS.md` §1 already names the single
  edit point for every axis resolution in the suite.
- **The propeller's rotation is an input, per engine, and it sets the sense of
  the engine's spin.** Clockwise from the pilot's seat by default, so nothing
  shipped moves; a counter-clockwise engine reverses every torque it delivers to
  the airframe, in every deliverable that carries one, and both gyroscopic
  couples of each sign combination — whose signs are the airplane's rates, the
  same four either way (note 53 D-53.6 as amended at #319). The section says
  so.
- **The torque's sense is derived, not asserted.** "Clockwise from the pilot's
  view is positive" is the right-hand sense about the thrust line, because the
  pilot looks along it. A conventional propeller delivers a counter-clockwise
  torque to the airframe about that line, which about the aft-positive `x` axis
  is a positive `Mx` — the left roll a clockwise propeller produces. The two
  readings agree, which is what makes the sign derived.
- **Thrust is a component of the gyroscopic case and of no other.** The zeros in
  the 23.361 and 23.363 rows are results, not omissions, and are not filled from
  the engine's entered design thrust — a flight input applied at the hub in the
  assembled balanced cases.
- **Every gyroscopic sign combination is its own case**, with its own
  consecutive `EM-` id (design note 66); the case list and the engine applied
  file name the runs from the rows (`report.applied.gyro_sentence`, #529). **Every engine gets its own rows** at its
  own butt line; no critical engine is selected and no mirror is asserted.
- **Three views — side, front and plan — each drawing whatever airframe the
  project enters**: the fuselage from its section table, the wing and the
  empennage through the owners Section 2 and the three-view already use. Each
  marks every engine's mount and hub node, its application point and its thrust
  line. A project that enters no outline still gets the figures; the engines are
  the subject and the airframe is context.
- **The section adds no appendix.** A mount takes a point load, not a
  distribution, so there is nothing for a station table to carry.

## 3.11 Section 11: One Engine Inoperative

*Agreed 2026-09-07 (note 44 §21, OR-171 … OR-182). Three subsections: 11.1
Input Data, 11.2 Critical Cases and 11.3 Yaw Transient — the third exists
because this analysis is a time march, and a peak stated without the event that
produced it is a number without a result.*

**The 23.367 cases are the governing fin loads, and the whole v-tail chain
carries them.** On every shipped twin the one-engine-out case exceeds SELECT's
largest fin case, by up to 3.3× — the measurement that reorganised this
iteration under rule 6.

- **The 23.367 conditions SHALL join the fin's critical set** (OR-172), and
  every admitted case SHALL reach the chordwise distribution, the spanwise
  distribution, Appendix E and the exported v-tail deck. A document that prints
  a governing load in Section 11 while Section 6 calls a smaller one critical
  has published a contradiction.
- **Every section reads the critical set through its one owner** *(#272)*.
  `select.default_critical` is the route; `build_critical` is the search that
  runs underneath it, and OR-172's admission lives between the two, so a section
  that calls the search has enumerated the set without the governing case. Two
  sections did — §3.2's wing selection register and `report/content`'s
  `component_loads` — and both were latent only because the admitted conditions
  are `component="vtail"` and neither read the fin. Gated twice, by name and by
  effect: `tests/test_envelope_owner.py::test_no_calc_code_calls_build_critical_outside_the_owner`
  parses `sloads/` for the bypass, and
  `tests/test_oracle_report_vtail.py::test_every_case_keyed_table_in_the_section_names_the_same_conditions`
  asks the finished document whether its case-keyed tables agree, which catches
  a second enumeration however it is spelled.
- **One case per entered engine, and no mirror asserted** (OR-173). A mirrored
  case is the report minting a case the analysis did not run (OR-6); OR-166 is
  the precedent one section back.
- **An uncontrollable case is printed in full and excluded from the envelope**
  (OR-174): its load at the simulation bound, the uncontrollability statement,
  and the referral to the stability-and-control discipline. It reaches no
  critical set, no distribution, no appendix and no deck — printing it and
  excluding it are both required.
- **The chordwise split is taken at the instant of peak total load** (OR-175),
  never as each quantity's own maximum, and the condition publishes that
  instant's sideslip and rudder angle as its aero state.
- **The ULTIMATE-classified case is marked wherever it appears** (OR-176):
  23.367(a)(2) carries SF 1.0 beside neighbours at 1.5, so every table row
  *and every plotted series* naming it states its factor in band, and no load
  in the section is marked `-ULT`.
- **Six figures per engine's speed set** (OR-177) — attitude and load histories
  — each marking the 23.367(b) two-second delay, the onset of corrective action
  and the peak.
- **A single-engine airplane renders `NOT_APPLICABLE`, not `ABSENT`** (OR-178):
  it is not missing inputs, it has no one-engine-inoperative condition, and the
  reason string is `applicability.step_not_applicable`'s own, naming the
  regulation.
- **The fin's inertia relief is absent on these cases and the section says so**
  (OR-179): a 23.367 condition names no V-n point, so `n_y = 0` by design and
  its absence is conservative.
- **The case-index rows carry their side load** (OR-180), keyed as the column
  `load_cases_to_rows` maps; the sparse index at large is filed, not gated
  (G-OR-118's narrowing).
- **`baron_58` carries the section** (OR-182); `ga6_normal` is single-engine,
  the concept jet's fan installation is refused on `PROPELLER_ONLY_NOTE`
  grounds, and `atr42_300` joins the shipped set when note 51's T-tail lands.

## 3.12 Section 12: Landing Gear Loads

*Agreed 2026-09-07 (note 44 §22, OR-183 … OR-193). Three subsections: 12.1
Input Data and Gear Geometry, 12.2 Landing Load Factor and 12.3 Ground Load
Conditions. The last analysis-body section: with it, `IMPLEMENTED` covers every
entry of `analysis_steps()`.*

**Every case is delivered; no down-select survives** (OR-184). A ground case
sizes a gear leg through load paths this analysis cannot see, so ranking 33
conditions on one scalar removes the case a reader needs. The summaries are a
reading aid and are labelled as one.

- **A family critical is named twice — nose and main** (OR-185), each ranked on
  its own gear's full three-component magnitude. The single-scalar rank hid the
  three-wheel level landing that sizes the nose gear on every shipped example.
  Fixed in the module, so the CSV, Results Review, the GUI and the document are
  corrected together.
- **Each structural element gets its own applied-load CSV** (OR-186), on the
  common spine — case, application point, six global components, SF — and the
  case index stays a register of identities, stated as such rather than left to
  read as empty loads. It states each case's safety factor in an `SF` column
  (#496), the one place every case's factor is found without opening its load
  file.
- **12.2 prints the governing load factor beside LGFACTOR's energy estimate**
  (OR-187), names which governed, and prints `below_energy_caution`'s sentence
  where it fires. An entered number presented as a computed one describes an
  analysis nobody ran (OR-57).
- **Appendix F is the gear's applied set, all 33 cases** (OR-188), each row at
  the point `gear_loads.application_point_of` names for its case; a wheel
  reaction is a pure force, so the moment zeros are printed rather than blanked
  (OR-140); cases 25–33 are carried and flagged as carrying no airplane
  equilibrium.
- **Three attitude figures, drawn from the manual's own** (OR-189), each naming
  its axle state, ground angle and the cases that use it — the mapping read
  from `landing.attitude_of`, with the case lists partitioning 1–33 exactly.
- **A cross-reference is a promise the target keeps** (OR-191): every condition
  another section forward-references by name SHALL appear in the section
  referenced, gated against `_body_advisories`.
- **All three shipped reports carry the section** (OR-192); the concept
  airplane's category-C extrapolation note travels with its conditions, and a
  project with no `landing` slice renders `ABSENT` — it is missing an input,
  not exempt from a regulation, so `NOT_APPLICABLE` is not used here.
- **OR-193** (recorded in §23's register for the fix shipped here): a condition
  stating no point of application took the point of the condition it follows —
  the same engine's — never the first in the set. Superseded by #210: every
  engine condition now states its own point (`engine._applied_at`, the combined
  engine-plus-propeller CG), the boundary is the identity, and a pure couple or
  a three-point gyroscopic condition says in its note what its single stated
  point means.

## 3.13 Appendix A: the V-n condition register

*Agreed 2026-09-07 (note 44 §23, OR-193 … OR-203). The first appendix that is
not a projection of a section: it is the matrix every section selected from,
and a selection whose candidate set is not published is a claim, not a
result.*

- **Appendix A is the balanced V-n condition register** (OR-194): every point
  the flight envelope produces — the candidate set sections 3 through 6 select
  their design conditions **from**, with the survivors marked within it by the
  component columns. It holds slot A because OR-50 **reserved** that slot:
  lettering is derived from position, so B through F did not move when A
  landed, which is the reservation vindicated. The rule stands for any future
  slot: a reserved appendix is lettered and **SHALL NOT** be referable, and
  prose points at a built appendix only.
- **The input echo is retired, not relettered** (OR-194). The inputs SHALL NOT
  be echoed into a table: `project.json` is an exact, machine-readable echo of
  them, and a transcription is a second copy that can disagree with the first.
  The document names the file instead, and `INPUT_ECHO` and the `{input_echo}`
  substitution are gone with it.
- **The appendix repeats nothing another section carries — except the mass
  cases** (OR-195), which are the key its own CG column resolves against: id,
  name, WT, XCG, ZCG, and nothing §2 already prints beyond that key.
- **One flat table, landscape, ordered CG then configuration then altitude then
  case** (OR-196) — the manual's blocks flattened in place, so a reader holding
  p180 against the appendix reads the same sequence, with the block headings
  become columns.
- **Four component columns — W, F, HT, VT — and no engine or gear column**
  (OR-197). Neither module reads the V-n matrix, so their ids can never appear
  in a row, and a permanently blank column reads as a data gap; the section
  states the absence in a sentence instead (OR-140).
- **NX is printed beside DX and the thrust assumption is stated** (OR-198):
  thrust is off by construction — the balance solves Z-force and pitch only,
  and the whole of DX is reacted as the longitudinal inertia factor
  `NX = -DX/W`, the number WINGINER actually consumes. Power in the balance is
  filed, not done.
- **A CG case carries a derived positional id; its name remains its identity**
  (OR-199). `CG1..CGn` is `flight_cases` entry order indexed — display-only,
  persisted nowhere — and §2.2 gains the id column so the appendix and Section
  2 index the same cases by the same id.
- **A V-n point carries every case it was selected for** (OR-200):
  `case_ref` became `case_refs`, because a multiply-selected point that keeps
  one id has dropped the others silently.
- **The appendix ships `<project>_vn_conditions.csv`** (OR-201) — same rows,
  same order, same columns as the table, gated against it. It is not an
  applied-load file: a V-n point is a balanced flight state, not a load at a
  point.
- **Every `OR-n` cited anywhere in the tree has a row in a design-note
  register** (OR-202) — a citation is a promise the register keeps, gated the
  same way OR-191 gates cross-section references.

## 3.14 Appendix G: what the beam grids cost the distribution

*Agreed 2026-09-12 (design note 56 D-56.10, ruling 14). The counterpart to
D-56.9: the applied appendices state the delivered set at the beam's grids, and
this states what stating it there moved.*

- **The appendix exists because the mesh is load-blind on purpose.** The beam's
  grids are decided from geometry alone (D-56.4), so several load stations and
  several concentrated masses sum onto one grid. Each load moves with the exact
  lever-arm couple, so the set's **resultant** is unchanged — per case, per
  component, to the last bit, asserted in the suite and not a matter of
  tolerance. What moves is the **distribution**, and a reader must not have to
  discover that for themselves.
- **One table, four figures.** The table gives the widest gap in each channel of
  each member over **every** case, with the cut it occurs at, the peak the
  member carries in that channel, and the gap as a share of it. The figures are
  one per component — wing, fuselage, horizontal tail, fin — and plot the gap
  along the span for that member's **critical** case.
- **Both sides are computed; no solver is in the loop.** The internal load at a
  cut is the static resultant of everything outboard of it transferred to the
  cut — one rule, the same LM-1 transfer the aggregation uses — evaluated twice
  about the same cuts, once from the load stations and once from the delivered
  set. Comparing against a *solved* model would put that model's idealisation in
  the same picture as the lumping with no way to tell them apart.
- **Each figure names its own case, because there is no shared one.** The four
  components' condition registers are disjoint by construction — `W-nn`, `F-nn`,
  `HT-nn`, `VT-nn`, each surface's own FAR conditions — so no case is run by
  more than one of them. The case drawn is the one that bends that member
  hardest; the case where the *lumping* is worst is a different question and the
  table answers it, per channel, over all cases.
- **The figures plot the deviation, not the two curves.** Three channels in two
  versions is six colourless lines carrying three different dimensions, which
  no single y-axis can hold honestly and no greyscale reader can separate
  (§4.3). Both sets are already printed in full — the station set in B.2 and
  C.2, the delivered set in B.1, C.1, D and E — so the difference is the one
  thing the report did not yet carry, and it is what the figure is. The y-axis
  is the gap as a percentage of that channel's own peak along the member, so
  the three share an axis honestly and a near-zero tip value cannot report a
  large fraction of nothing.
- **There is no acceptance criterion, and the appendix says so.** The size of
  the difference is a function of the grid counts the project sets
  (`Project.lra_mesh`): refine and it falls, coarsen and it rises, and both are
  the tool doing what it was asked. A fixed tolerance would fail a coarse mesh
  that is behaving exactly as specified. The identity beside it — the resultant
  — stays exact and gated.
- **A channel with no producer is omitted, not drawn flat.** The fuselage
  carries no torsion in this analysis; a legend entry for it would send a reader
  looking for a line hidden under the axis.

## 4. Identity, signatures and DRAFT

The title block carries report number, revision, issue date, issuing
organisation, customer/programme, classification marking, distribution statement
and three signature rows — prepared, checked, approved. It carries **only**
those: the analysis basis and the not-carried list belong to the introduction
(§3), so the signature block stays on the same sheet as the identity it signs
for.

- **Any empty signature name makes the document a DRAFT**: a watermark and a
  footer sentence. All three present clears it. The build **SHALL NOT** be
  blocked by an unsigned spec — a signed and an unsigned report are built by the
  same control, and the document says which it is. There is no user toggle for
  the draft state; it is a fact about the signatures.
- An unsigned signature row **SHALL** still be rendered, with a ruled blank. The
  reader must see *that* a signature is missing.
- An unsigned row **SHALL NOT** print a date. A date beside a ruled name blank
  reads as an approval that happened on that day and was signed illegibly — the
  document asserting an event that did not occur, on the page a reader trusts
  most. The value is kept in the spec (a planned date is legitimate); it is the
  printing of it against an absent name that is refused. The role is not
  suppressed: naming who is due to sign claims nothing about whether they have.
- Dates **SHALL** be entered through a picker and stored as ISO `YYYY-MM-DD`, so
  one document cannot carry `30/8/26` and `Aug 30 2026` in the same block. The
  picker **SHALL** open empty rather than at today: a control that defaults to
  the current date puts an issue date and three signature dates into the
  document that nobody stated. A stored value that is not a date is preserved
  and reported, never silently replaced — the spec is a file a person edits.
- The classification marking **SHALL** appear on every page, not only the cover.
  A marking that appears once is one photocopied page away from being absent.
- The DRAFT mark **SHALL NOT** be the sole carrier of its meaning: the footer
  states it in words, so the document stays legible in greyscale and to a screen
  reader.
- The watermark **SHALL NOT** add a LaTeX package. The preamble is shared with
  the summary report, and `SUMMARY_REPORT.md` §2 limits the document to a
  standard distribution; the machinery needed is already loaded.
  *Note: the overlay needs two LaTeX passes to position itself. `tectonic` and
  `latexmk` do this; a single bare `pdflatex` run does not.*

## 5. Provenance

The spec records what airplane definition the report was authored against, and
the document prints it. Two questions, two answers, and the document carries
both:

Both are printed in the **introduction**, under *Analysis basis* — not on the
cover, per §4.

- **Anchors** — project name, FAR 23 category (spelled out from
  `models.inputs.CATEGORIES` rather than left as a letter to look up), the
  sloads version that wrote the document and the schema version of the project
  definition it read — answer *is this the same airplane, produced by what* for
  a reader holding a drawing. The tool version is **handed to** the anchors, not
  looked up by them: the build resolves it once for `build.json`, and resolving
  it twice is how a document and its own stamp come to disagree. Where no
  version is supplied the row is omitted rather than invented. They
  **SHALL** be computed at build time, never stored: stored text goes stale
  exactly when it matters, and would be frozen in whichever unit system was
  selected when it was written.
- **The fingerprint** answers *has anything moved*. It **SHALL** be taken over a
  canonical projection of the inputs the oracle report consumes — never over the
  project file, which would fire on a concept-mode field, an sloads-only field or
  a re-save with different key ordering. Free-text document control is excluded
  for the same reason: renaming the engineer cannot move a load.
- A load file of the package **SHALL** also state a fingerprint of the project as
  entered (`fingerprint.project_fingerprint`), because it can move on a field the
  report's fingerprint does not see (design note 87 D-87.9).
- The document **SHALL** print the package's build stamp, `build.json`'s
  `built`, to the second, beside the fingerprint (#544). The fingerprint ignores
  the report spec by design, so a PDF compiled before a spec edit and a rebuild
  shows the same fingerprint as the new build; the stamp is the line on which it
  differs. The standalone document (`sloads --report`) has no build and prints
  none.
- The fingerprint **SHALL** carry its own version, so a later milestone widening
  the projection makes existing reports say *"cannot compare"* rather than
  *"does not match"*. Those are different statements.
- On a mismatch the page **SHALL** warn and build anyway. A project is
  legitimately revised under the same report number; refusing would obstruct the
  normal case to police the rare one.
- The fingerprint is **not a signature** — there is no key, so it detects
  accident, not tampering — and it is not the record of what was analysed. The
  packaged `project.json` is that (OR-194).
- **The anchors were reduced from six rows to two** on 2026-08-30 (design
  weight, wing area, VC and VD removed as analysis outputs a reader meets in the
  body). The consequence is stated rather than glossed: name and category are a
  weak answer to *is this the same airplane*, so the fingerprint is now the only
  thing printed in the document that detects a changed input.

## 6. Units and determinism

The document's unit system is a property of the **spec**, so a report plus a
project is a complete, reproducible recipe. The build path **SHALL NOT** read the
GUI's unit toggle: that governs what the analysis pages display, which is a
different question with a different owner.

Two builds of the same project and the same spec **SHALL** produce byte-identical
packages, file for file.

**The qualifier is real and is stated rather than hidden:** `build.json` carries
the build timestamp, which the caller supplies. Determinism is over the recipe,
not over the wall clock. A builder that read the clock itself would make this
rule impossible to assert, and it would quietly mean nothing.

## 7. Section register

One row per agreed section, with the guard that holds it (G-OR-8: an agreement
without a guard is prose, not a gate).

| Section | Agreed | Guarded by |
|---|---|---|
| Dates and signatures | 2026-08-30 | `test_oracle_report.py::test_an_unsigned_row_prints_no_date`, `::test_the_report_page_never_defaults_a_date_to_today`, `::test_a_date_is_stored_as_an_iso_string_and_a_non_date_survives` |
| Cover / title block | 2026-08-30 | `test_oracle_report.py::test_the_draft_mark_follows_the_signatures`, `::test_the_classification_marking_is_on_every_page` |
| Abstract | 2026-08-30 | `test_oracle_report.py::test_it_builds_for_both_example_airplanes` |
| Contents, figures, tables | 2026-08-30 | `test_oracle_report.py::test_it_builds_for_both_example_airplanes` |
| 1. Introduction | 2026-08-30 | `test_oracle_report.py::test_section_numbers_come_from_the_owner_not_from_literals` |
| 1. Introduction prose and limitations | 2026-08-30 | `test_oracle_report.py::test_the_default_introduction_claims_nothing_about_omitted_sections`, `::test_the_report_page_renders_every_block` |
| Deselection is silent | 2026-08-30 | `test_oracle_report.py::test_a_deselected_section_is_omitted_entirely_and_numbering_closes_up` |
| Analysis-body placeholders | 2026-08-30 | `test_oracle_report.py::test_every_result_producing_oracle_step_is_covered_exactly_once`, `::test_the_gap_states_have_distinct_wording`, `::test_each_gap_state_renders_under_its_own_lead` |
| 2. Loads Configuration (grouping, titles) | 2026-08-30 | `test_oracle_report.py::test_every_analysis_step_has_a_document_title_of_its_own`, `::test_every_group_member_is_a_step_and_the_members_are_contiguous` |
| 2.1 Geometry and control surfaces | 2026-08-30 | `test_oracle_report.py::test_a_wing_area_is_stated_once_in_the_whole_section`, `::test_a_far_reference_that_is_not_a_regulation_is_not_printed_as_one`, `::test_every_control_surface_the_project_defines_gets_a_table`, `::test_the_echoed_surface_inputs_are_the_fields_the_project_still_has`, `::test_the_as_entered_statement_is_made_once` |
| 2.2 Weight and Mass Properties | 2026-08-30 | `test_oracle_report.py::test_section_two_invents_no_number`, `::test_the_cg_case_table_states_every_case_and_its_role_and_analysis`, `::test_the_analysis_column_is_ordered_not_set_ordered` |
| 2.2 Weight/CG envelope figure (note 45 WE-8) | 2026-08-31 | `test_oracle_report.py::test_the_weight_cg_figure_draws_both_loading_edges`, `::test_the_weight_cg_figure_reaches_its_own_emitter_and_closes_its_limits`, `::test_the_weight_cg_figure_marks_every_entered_case_once`, `::test_the_envelope_vertex_table_is_wtenv_s_own_result`, `::test_the_weight_cg_figure_states_no_load_and_no_safety_factor`, `::test_a_project_with_no_weight_database_says_why_instead_of_drawing`, `::test_the_limit_envelope_is_omitted_rather_than_half_drawn` |
| 2.2 CG-case %MAC column | 2026-08-31 | `test_oracle_report.py::test_the_cg_case_table_states_xcg_in_percent_mac_from_the_one_reference`, `::test_the_cg_case_table_prints_the_percent_mac_relation_and_its_reference`, `::test_a_case_table_with_no_mac_reference_says_so_instead_of_printing_zero` |
| 2.3 Structural Design Speeds | 2026-08-30 | `test_oracle_report.py::test_the_paired_tables_pair_keys_the_modules_actually_produce` , `::test_a_paired_table_drops_a_units_column_no_row_fills` |
| 2.4 Speed/altitude envelope | 2026-08-31 | `test_oracle_report.py::test_the_speed_altitude_envelope_opens_2_4_and_reaches_sea_level`, `::test_the_speed_altitude_envelope_plots_only_machlim_s_own_speeds`, `::test_vh_is_marked_at_sea_level_and_is_not_drawn_as_a_boundary`, `::test_the_speed_altitude_envelope_has_one_builder_for_both_reports`, `::test_an_airplane_with_no_mach_inputs_says_so_instead_of_drawing` |
| 2.4 Flight Envelope | 2026-08-30 | `test_oracle_report.py::test_the_envelope_boundary_order_is_the_analysis_order`, `::test_the_envelope_figures_plot_only_produced_design_points`, `::test_one_envelope_figure_per_loading_and_altitude` |
| 3. Wing Loads (subsections, appendix lettering) | 2026-09-01 | `test_oracle_report.py::test_the_wing_section_renders_its_five_subsections_numbered_by_the_owner`, `::test_wing_loads_is_appendix_b_and_the_reservation_held_its_place`, `::test_the_input_echo_is_gone_and_nothing_points_at_it` |
| 3.1 Loads reference axis and wing inputs | 2026-09-01 | `test_oracle_report.py::test_every_wing_torsion_names_the_axis_it_is_stated_about`, `::test_the_reference_axis_is_drawn_open_on_a_closed_planform`, `::test_the_span_load_is_drawn_at_zero_unit_and_the_airplanes_own_clmax`, `::test_the_span_load_curves_are_airloads_own_distribution`, `::test_a_project_with_no_landing_section_data_says_so_and_draws_nothing`, `::test_the_flaps_down_span_load_is_the_landing_wings_own`, `::test_the_flaps_down_conditions_are_tabled_with_what_they_are_the_extreme_of` |
| 3.2 Load-factor sign and envelope coverage (OR-58) | 2026-09-03 | `test_oracle_report.py::test_the_register_states_what_the_sign_of_a_load_factor_means`, `::test_a_case_set_with_no_negative_load_factor_says_it_does_not_envelop` |
| 3.2 Case-list provenance (OR-57) | 2026-09-03 | `test_oracle_report.py::test_the_register_states_the_matrix_the_selection_actually_searched`, `::test_an_entered_wing_case_list_is_not_reported_as_the_selections_result`, `::test_a_project_that_enters_no_wing_cases_reports_the_selections_own_result` |
| 3.2-3.4 Cases, root loads and distributions | 2026-09-01 | `test_oracle_report.py::test_the_wing_cases_are_one_set_seen_four_ways`, `::test_the_wing_root_loads_are_the_limit_result_with_the_factor_stated`, `::test_a_project_with_no_wing_loads_states_the_absence_and_still_builds` |
| Section 3 delivers LIMIT with the factor stated (OR-89/OR-116; was ULTIMATE) | 2026-09-05 | `test_oracle_report.py::test_no_load_the_wing_section_prints_is_marked_ultimate` |
| 3.2 Notation and the cumulative-load derivation (OR-62) | 2026-09-03 | `test_oracle_report.py::test_section_three_defines_every_symbol_its_tables_use`, `::test_section_three_states_how_the_cumulative_loads_are_built`, `::test_the_point_mass_rule_is_stated_only_where_there_is_one` |
| Appendix B: applied set and carried set (OR-59, OR-60) | 2026-09-03 | `test_oracle_report.py::test_the_appendix_separates_the_applied_loads_from_the_carried_ones`, `::test_the_applied_table_carries_the_point_every_load_acts_at`, `::test_the_appendix_subsections_are_lettered_from_their_parent` |
| Appendix B: concentrated masses and closure (OR-59, G-OR-29) | 2026-09-03 | `test_oracle_report.py::test_every_concentrated_wing_mass_reaches_the_applied_set` (renamed with note 56 D-56.9: a mass is summed into its grid's row rather than captioned as its own, so the gate is that its force reaches the delivered set), `test_net_loads.py::test_the_applied_strip_set_reproduces_the_cumulative_loads`, `::test_a_concentrated_wing_mass_is_published_as_its_own_applied_load`, `::test_the_axis_transfer_moves_the_free_moment_on_its_own_force` |
| B.1 and the exported CSV are one load set (OR-64) | 2026-09-03 | `test_oracle_report.py::test_the_appendix_table_and_the_exported_csv_are_one_load_set`, `test_applied.py::test_the_applied_moment_is_the_free_moment_not_the_increment` |
| B.1 states all six components and prints its structural zeros (OR-65, OR-66) | 2026-09-03 | `test_applied.py::test_the_applied_set_states_all_six_components`, `::test_the_applied_set_reproduces_the_whole_vmt_at_every_station`; note 46 G-OR-35/36 |
| Appendix page breaks and landscape (OR-63) | 2026-09-03 | `test_oracle_report.py::test_the_appendix_is_landscape_and_starts_a_fresh_page` |
| Carry-through entered as a station (note 50 OR-121…OR-127) | 2026-09-05 | `test_oracle_inputs.py::test_an_entered_spar_station_reaches_the_fuselage_fitting_loads`, `::test_the_spar_station_survives_the_oracle_projection`, `test_derived_geometry.py::test_carry_through_from_entered_spar_stations`, `::test_the_estimator_has_one_owner` (the v60 hop's test went with the hop at #310) |
| 4. Fuselage Loads (subsections, appendix lettering) | 2026-09-06 | `test_oracle_report_fuselage.py::test_the_fuselage_section_renders_its_five_subsections_numbered_by_the_owner`, `::test_fuselage_loads_is_appendix_c_behind_the_vn_register_and_the_wing` |
| 4.1 The beam and its provenance (OR-96) | 2026-09-06 | `test_oracle_report_fuselage.py::test_the_beam_states_its_provenance_and_prints_its_total`, `::test_a_project_with_no_beam_states_the_absence_and_still_builds` |
| Every mass reconciliation reaches the document (#257) | 2026-09-16 | `test_mass_distribution.py::test_every_mass_reconciliation_is_read_by_the_issued_document`, `::test_the_unstated_check_exemptions_are_not_stale`, `::test_the_issued_document_states_every_mass_gap_it_ships_with`, `test_oracle_report_fuselage.py::test_the_beam_states_how_far_the_entered_table_is_from_it`, `::test_a_surface_no_weight_item_claims_is_stated_on_the_beam_that_carries_it` |
| 4.1/4.4 Assumed against entered spar stations (OR-97) | 2026-09-06 | `test_oracle_report_fuselage.py::test_the_fitting_loads_state_whether_their_spar_stations_were_assumed` |
| 4.2 Case-list provenance, load-factor sign, envelope coverage (OR-99) | 2026-09-06 | `test_oracle_report_fuselage.py::test_the_register_states_which_path_its_case_list_came_from`, `::test_the_register_states_what_the_sign_of_its_load_factors_means`, `::test_the_register_names_its_negative_load_factor_condition` |
| 4.2 Notation and the stated absences (OR-100) | 2026-09-06 | `test_oracle_report_fuselage.py::test_the_notation_states_its_symbols_and_tabulates_no_zeros` |
| 4.3 The p198 blocks are published, not discarded (OR-108) | 2026-09-06 | `test_oracle_report_fuselage.py::test_body_loads_publishes_one_condition_per_printed_block`, `::test_the_fuselage_page_never_says_it_produced_no_conditions` |
| 4.3 Blocks 4 and 5 read from SELECT (OR-109, OR-110) | 2026-09-06 | `test_oracle_report_fuselage.py::test_the_pull_up_blocks_read_their_values_from_the_tail_analysis`, `::test_the_pull_up_blocks_state_weight_and_cg_by_lookup` |
| 4.3 The unbalanced moment and the 50 % tail station (OR-111, OR-112) | 2026-09-06 | `test_oracle_report_fuselage.py::test_the_unbalanced_moment_reproduces_the_printed_page`, `::test_the_fifty_percent_tail_station_is_the_entered_one_and_never_zero` |
| 4.3 Advisories name what stands behind them (OR-113) | 2026-09-06 | `test_oracle_report_fuselage.py::test_every_repeated_quantity_and_advisory_names_what_stands_behind_it` |
| 4.5 An unplaceable wing post refuses by name and the section states its absence (OR-98 as re-cut by design note 64 §8 ruling 1, 2026-09-21) | 2026-09-06 | `test_oracle_report_fuselage.py::test_an_unplaceable_wing_post_refuses_and_the_section_states_its_absence` |
| Section 4 delivers LIMIT with the factor stated (OR-94a) | 2026-09-06 | `test_oracle_report_fuselage.py::test_no_load_the_fuselage_section_prints_is_marked_ultimate`, `::test_every_fuselage_load_table_states_the_factor_it_does_not_apply`, `::test_the_critical_summary_prints_the_analysis_own_unscaled_values` |
| Appendix C and the exported CSV are one load set (OR-101) | 2026-09-06 | `test_oracle_report_fuselage.py::test_the_appendix_table_and_the_exported_csv_are_one_load_set` |
| Section 2 marks nothing ultimate; load factors identified as LIMIT | 2026-08-30 | `test_oracle_report.py::test_section_two_marks_nothing_ultimate_and_states_no_safety_factor`, `::test_no_table_claims_a_load_factor_is_not_a_load`, `::test_reported_load_factors_are_identified_as_limit` |
| 5. Horizontal Tail (split, numbering, appendices) | 2026-09-06 | `test_oracle_report_tail.py::test_the_tail_is_two_sections_and_five_renders_five_subsections`, `::test_the_tail_appendices_are_d_and_e_behind_the_first_three`, `::test_the_sections_below_the_tail_take_the_numbers_position_gives_them` |
| 5. The OR-129 partition | 2026-09-06 | `test_oracle_report_tail.py::test_every_tail_condition_lands_in_exactly_one_section`, `::test_each_tail_section_names_the_step_and_component_it_is_built_from`, `test_oracle_report.py::test_every_result_producing_oracle_step_is_covered_exactly_once` |
| 5.1 Design conditions | 2026-09-06 | `test_oracle_report_tail.py::test_the_23_427_deviation_is_stated_where_the_case_is_introduced`, `::test_section_five_points_at_the_non_conventional_tail_limitation`, `::test_every_appendix_a_condition_is_present_and_named_as_the_oracle_names_it` |
| 5.2 Critical loads and control-surface loads | 2026-09-06 | `test_oracle_report_tail.py::test_every_condition_states_its_elevator_load`, `::test_the_unsymmetrical_row_states_its_split_beside_its_elevator_load`, `::test_the_checked_pair_states_the_pitch_inertia_it_was_computed_with`, `::test_every_condition_states_its_aero_state_or_the_reason_there_is_none`, `::test_the_printed_totals_are_the_modules_own_unscaled_values` |
| 5.3 Chordwise distribution | 2026-09-06 | `test_oracle_report_tail.py::test_the_printed_pressures_are_taildists_own`, `::test_the_chord_stations_print_once_and_the_constants_are_reference_data`, `::test_the_chordwise_figure_plots_every_condition_once` |
| 5.4 Spanwise loads and Appendix D | 2026-09-06 | `test_oracle_report_tail.py::test_appendix_d_and_the_applied_load_csv_are_one_load_set`, `::test_the_spanwise_notation_defines_every_symbol_a_column_uses`, `::test_the_spanwise_subsection_states_it_has_no_printed_oracle` |
| 5. The basis and absence | 2026-09-06 | `test_oracle_report_tail.py::test_no_load_the_tail_section_prints_is_marked_ultimate`, `::test_every_tail_load_table_states_the_factor_it_does_not_apply`, `::test_a_project_with_no_tail_states_its_absence_and_still_builds` |
| 5.1 Input data, axis and constants | 2026-09-07 | `test_oracle_report_tail.py::test_the_input_data_subsection_draws_the_surface_with_its_axis`, `::test_the_input_data_subsection_states_the_axis_station_by_station` |
| 5.5 The hinge-moment absence | 2026-09-07 | `test_oracle_report_tail.py::test_the_spanwise_subsection_says_why_there_is_no_hinge_moment` |
| Appendix D as an applied deck | 2026-09-07 | `test_oracle_report_tail.py::test_appendix_d_places_every_load_on_the_airplane`, `::test_appendix_d_and_the_applied_load_csv_are_one_load_set` |
| 7-9. Control surfaces deliver a pressure and no appendix (OR-147) | 2026-09-07 | `test_oracle_report_control.py::test_the_control_sections_add_no_appendix_and_no_manifest_row`, `::test_the_three_sections_are_built_rather_than_placeholders` |
| 7-9. The geometry is Section 2's (OR-148) | 2026-09-07 | `test_oracle_report_control.py::test_no_control_section_reprints_a_geometry_input`, `::test_every_control_section_points_at_the_geometry_section` |
| 7-9. One sign convention (OR-150) | 2026-09-07 | `test_oracle_report_control.py::test_every_control_section_states_the_sign_convention_in_the_same_words`, `::test_the_aileron_prints_both_throws_with_opposite_signs` |
| 7-9. The spanwise rule and its closure (OR-151) | 2026-09-07 | `test_oracle_report_control.py::test_every_control_section_states_the_spanwise_rule`, `::test_the_printed_profile_integrates_back_to_the_printed_load` |
| 7-9. The printed values are the modules' own (OR-152, G-OR-96) | 2026-09-07 | `test_oracle_report_control.py::test_the_printed_loads_and_pressures_are_the_modules_own`, `::test_no_pressure_is_computed_from_a_drawn_outline` |
| 7-9. The area disagreement is stated (OR-152) | 2026-09-07 | `test_oracle_report_control.py::test_a_disagreeing_pair_of_entered_areas_is_stated`, `::test_an_agreeing_pair_is_not_stated` |
| 7-9. Figures: application and locator (OR-153, OR-155) | 2026-09-07 | `test_oracle_report_control.py::test_the_chordwise_figure_is_built_wherever_the_module_runs`, `::test_the_locator_states_its_absence_rather_than_drawing_nothing`, `::test_the_tab_rectangle_is_labelled_as_drawn` |
| 8. The flap prints the set its pick came from (OR-156) | 2026-09-07 | `test_oracle_report_control.py::test_the_flap_prints_four_candidates_and_names_the_critical_one`, `::test_a_flap_with_no_engine_record_states_the_slipstream_absence` |
| 9. One row per tab, naming its station (OR-157) | 2026-09-07 | `test_oracle_report_control.py::test_the_tab_table_has_a_row_per_tab_and_names_its_station` |
| 7-9. The hinge-moment absence (OR-154) | 2026-09-07 | `test_oracle_report_control.py::test_every_control_section_says_why_there_is_no_hinge_moment` |
| 10.1 The thrust line and the rotation as inputs (note 53 D-53.1…D-53.7) | 2026-09-07 | `test_engine_thrust_line.py::test_an_entered_line_is_the_axis`, `::test_an_unentered_line_is_the_airplanes_forward_axis_and_says_so`, `::test_the_axis_is_not_derived_from_the_mount_and_hub_stations`, `::test_half_a_thrust_line_is_refused_by_name`, `::test_a_pusher_resolves_to_the_same_torque_sign_as_a_tractor`, `::test_a_counter_clockwise_engine_reverses_every_torque`, `::test_a_counter_clockwise_propeller_reverses_its_gyroscopic_couples`, `::test_the_field_states_the_sign_convention_where_it_is_entered` |
| 10.1 Inputs, stations and the thrust axis (OR-159, OR-161 superseded) | 2026-09-07 | `test_oracle_report_engine.py::test_the_application_point_is_the_combined_cg_and_no_other_station`, `::test_an_assumed_thrust_axis_is_marked_and_an_entered_one_is_not`, `::test_an_entered_thrust_line_is_the_axis_the_loads_resolve_about`, `::test_an_unentered_engine_input_is_not_printed_as_a_zero` |
| 10.2 Six components resolved from two scalars (OR-162, OR-163) | 2026-09-07 | `test_oracle_report_engine.py::test_the_printed_components_are_the_resolution_of_the_printed_scalars`, `::test_the_document_and_the_csv_carry_opposite_torque_signs` |
| 10.2 The applied sense, stated (OR-160) | 2026-09-07 | `test_oracle_report_engine.py::test_the_section_states_that_it_publishes_the_applied_load` |
| 10.2 One case per sign combination, one row per engine (OR-165, OR-166) | 2026-09-07 | `test_oracle_report_engine.py::test_each_gyroscopic_sign_combination_is_its_own_case`, `::test_a_far_25_gyroscopic_condition_fans_out_as_well`, `::test_every_engine_gets_its_own_rows_at_its_own_butt_line` |
| 10. The Appendix A engine, and the basis (OR-159, OR-170) | 2026-09-07 | `test_oracle_report_engine.py::test_the_appendix_a_engine_reaches_the_document`, `::test_no_load_the_engine_section_prints_is_marked_ultimate`, `::test_section_10_adds_no_appendix` |
| 10.1 Three views, and the body outline's owner (OR-168, OR-169) | 2026-09-07 | `test_oracle_report_engine.py::test_the_three_views_are_built_and_name_what_they_drew`, `::test_a_project_with_no_outline_still_draws_its_engines`, `::test_a_project_with_no_engine_states_the_section_absent`, `::test_the_body_outline_has_one_owner_and_three_views` |
| 4.1 Side view, and mass against beam | 2026-09-07 | `test_oracle_report_fuselage.py::test_the_side_view_draws_the_mass_the_beam_and_the_load_paths`, `::test_the_beam_table_states_where_the_mass_is_and_where_the_beam_runs` |
| 6. Vertical Tail (mirror, withholding, Appendix E) | 2026-09-06 | `test_oracle_report_vtail.py::test_section_six_renders_five_subsections_mirroring_section_five`, `::test_every_appendix_a_vertical_tail_condition_is_present_and_named`, `::test_a_v_tail_and_a_cruciform_withhold_the_span_loads_and_a_t_tail_does_not`, `::test_appendix_e_places_every_load_where_the_deck_places_it`, `::test_no_load_appendix_e_prints_is_marked_ultimate` |
| Applied appendices: one deck in one frame (OR-139…OR-146, G-OR-90) | 2026-09-07 | `test_oracle_report_applied.py::test_every_applied_appendix_prints_the_same_columns`, `::test_the_tail_appendices_carry_the_torsion_the_deck_emits`, `::test_every_applied_appendix_says_why_its_zero_columns_are_zero`, `::test_no_applied_appendix_calls_a_live_component_absent` |
| 11. One Engine Inoperative (OR-171…OR-182, G-OR-113…G-OR-122) | 2026-09-07 | `test_oracle_report_oei.py::test_the_engine_failure_cases_are_in_the_fins_critical_set`, `::test_every_admitted_case_reaches_the_distributions_the_appendix_and_the_deck`, `::test_a_case_that_does_not_recover_is_printed_and_reaches_no_envelope`, `::test_the_ultimate_case_states_its_factor_and_the_section_marks_no_load_ultimate`, `::test_a_single_engine_airplane_is_told_the_condition_does_not_apply` |
| 12. Landing Gear Loads (OR-183…OR-193, G-OR-123…G-OR-130) | 2026-09-07 | `test_oracle_report_landing.py::test_every_landload_case_reaches_the_section_and_the_appendix`, `::test_each_family_is_ranked_once_per_gear_it_loads`, `::test_the_governing_load_factor_is_printed_beside_the_energy_estimate`, `::test_three_attitude_figures_partition_every_case`, `::test_the_conditions_the_fuselage_section_points_here_for_are_here`, `::test_the_analysis_body_is_complete` |
| Appendix A: the V-n condition register (OR-193…OR-203, G-OR-131…G-OR-138) | 2026-09-07 | `test_oracle_report_vn.py::test_appendix_a_carries_every_balanced_point_and_no_others`, `::test_the_input_echo_is_retired_and_leaves_no_dangling_reference`, `::test_every_selected_case_id_appears_against_its_own_point`, `::test_every_printed_nx_is_the_inertia_drag_factor_of_its_own_row`, `::test_the_csv_carries_exactly_the_rows_the_appendix_prints`, `::test_every_or_id_cited_anywhere_is_defined_in_a_design_note` |
| Appendix G: what the beam grids cost the distribution (note 56 D-56.10) | 2026-09-12 | `test_lumping.py::test_the_internal_load_at_a_cut_is_the_outboard_resultant_transferred`, `::test_a_chordwise_offset_becomes_torsion_and_not_bending`, `::test_the_station_curve_at_the_root_is_the_side_of_body_owner`, `::test_every_surface_states_what_its_lumping_cost`, `::test_the_worst_deviation_is_over_every_case_and_not_the_plotted_one`, `::test_the_four_components_share_no_case_which_is_why_each_names_its_own`, `::test_the_appendix_builds_and_states_that_it_has_no_pass_mark`, `::test_a_channel_with_no_producer_is_left_out_rather_than_drawn_flat`, `::test_the_applied_appendices_point_at_an_appendix_that_exists`, `::test_the_new_slot_did_not_move_a_letter` |
| The 2026-09-08 review's polish (R13–R23, #240): one moment unit, the side-load wheel, labels that do not stack, captions that describe what is drawn, the speed of sound as a true airspeed, the pitch-inertia basis, the references list, and appendices that promise no row they do not print | 2026-10-02 | `test_oracle_report_polish.py::test_the_document_states_every_moment_in_one_unit`, `::test_the_per_wheel_table_says_which_main_a_side_load_row_is`, `::test_close_markers_do_not_stack_their_labels`, `::test_the_engine_caption_describes_an_assumed_arrow_as_drawn`, `::test_the_tail_appendix_promises_no_row_it_does_not_print`, `::test_appendix_b_says_where_a_control_surface_wing_id_is`, `::test_the_speed_of_sound_is_a_true_airspeed`, `::test_the_horizontal_tail_pitch_inertia_states_its_basis`, `::test_every_numbered_reference_the_document_cites_is_listed`, `::test_the_fuselage_curves_are_not_called_both`, `::test_appendix_a_states_its_split_and_the_split_is_nineteen_columns` |

## 8. Conformance

- [x] Sections 7, 8 and 9 deliver a pressure and add no appendix, no manifest
      row and no CSV; the appendix set stays A–E (OR-147) —
      `test_oracle_report_control.py`
- [x] The pressure is uniform along the span and the profile is in fractions of
      the local surface chord; the printed profile integrates back to the
      printed load over the entered area (OR-151) —
      `test_oracle_report_control.py`
- [x] No pressure is computed from a drawn outline, and a pair of entered areas
      that disagree by more than 2 % is stated in both directions (OR-152) —
      `test_oracle_report_control.py`
- [x] One sign convention in one wording across all three sections, naming the
      airplane axis its host's normal is (OR-150) —
      `test_oracle_report_control.py`
- [x] The tab locator's rectangle is captioned as drawn, not entered (OR-155);
      the flap prints the four candidates its pick came from and states the
      slipstream absence where there is no engine record (OR-156) —
      `test_oracle_report_control.py`
- [x] Section 10 prints all six airplane-axis components at the combined engine
      and propeller CG, and they are the resolution of the torque and thrust
      printed about the engine's thrust line (OR-159, OR-163) —
      `test_oracle_report_engine.py`
- [x] The published set is the load the engine applies to the airframe, stated
      as such, and carries the opposite sign to the load-case file's reaction
      column (OR-160) — `test_oracle_report_engine.py`
- [x] The thrust axis is the engine's **entered** thrust line through
      `export/coordinates.py`, an engine that states none is marked ASSUMED, and
      half a line is refused by name (note 53 D-53.1…D-53.3, superseding
      OR-161) — `test_engine_thrust_line.py`, `test_oracle_report_engine.py`
- [x] The propeller's rotation is an input per engine and reverses every torque
      it delivers, in every deliverable that carries one; the gyroscopic
      condition is exempt and says so (note 53 D-53.4…D-53.6) —
      `test_engine_thrust_line.py`
- [x] Every 23.371(b) sign combination is its own case with its own id, and
      every engine gets its own rows at its own butt line (OR-165, OR-166) —
      `test_oracle_report_engine.py`
- [x] Three views, each drawing whatever airframe outline the project enters and
      naming it; a project with none still draws its engines (OR-168, OR-169) —
      `test_oracle_report_engine.py`
- [x] The 23.367 conditions are in the fin's critical set and reach both
      distributions, Appendix E and the exported v-tail deck; Sections 6 and 11
      name the same critical fin case (OR-172, G-OR-113/G-OR-114) —
      `test_oracle_report_oei.py`
- [x] Every case-keyed table in Sections 5 and 6 and their appendices names the
      same condition set, and the 23.367 rows are in all of them on both twins
      (#272) — `test_oracle_report_vtail.py`, with the structural half in
      `test_envelope_owner.py`
- [x] Every entered engine is failed as its own case, an uncontrollable case is
      printed with its referral and reaches no envelope, and the SF-1.0 case
      states its factor wherever tabulated or plotted, with no `-ULT` in the
      section (OR-173, OR-174, OR-176) — `test_oracle_report_oei.py`
- [x] A single-engine airplane renders `NOT_APPLICABLE` with the
      regulation-citing reason read from `applicability.step_not_applicable`,
      never `ABSENT` (OR-178, G-OR-120) — `test_oracle_report_oei.py`
- [x] Section 12 and Appendix F carry all 33 LANDLOAD cases with no down-select;
      each FAR ground family is ranked once per gear it loads (OR-184, OR-185,
      G-OR-123/G-OR-124) — `test_oracle_report_landing.py`
- [x] The governing landing load factor is printed beside the energy estimate
      with the caution where it fires; every Appendix F row acts at the point
      `application_point_of` names, with cases 25–33 flagged and the moment
      zeros printed (OR-187, OR-188) — `test_oracle_report_landing.py`
- [x] Three attitude figures partition cases 1–33 against `landing.attitude_of`,
      every forward-referenced condition is present in the section referenced,
      and the analysis body is complete (OR-189, OR-191, G-OR-130) —
      `test_oracle_report_landing.py`
- [x] Appendix A carries one row per balanced V-n point in the agreed columns
      and the manual's row order, repeats no other section's table except the
      mass-case key, and the retired input echo leaves no dangling reference
      (OR-194…OR-196, G-OR-131/G-OR-132) — `test_oracle_report_vn.py`
- [x] Every selected case id appears against its own point — a multiply-selected
      point shows all of its ids — no `EM-` or `LG-` id reaches the register,
      and every `NX` is the inertia-drag owner's own value with the thrust
      statement present (OR-197, OR-198, OR-200, G-OR-133/G-OR-134) —
      `test_oracle_report_vn.py`
- [x] The CG ids are a bijection over `flight_cases` entry order, shared with
      §2.2's table; the V-n CSV carries exactly the appendix's rows; and every
      `OR-n`/`G-OR-n` cited anywhere in the tree is defined in a design note
      (OR-199, OR-201, OR-202, G-OR-135…G-OR-137) — `test_oracle_report_vn.py`
- [x] Appendix B is two subsections — the applied loads and the loads carried —
      sharing no load column, with B.1 carrying the point each load acts at —
      `test_oracle_report.py`
- [x] The applied moment is the free moment; `Mx` and `Mz` are given no applied
      increment — `test_oracle_report.py`, `test_net_loads.py`
- [x] B.1 states all six body-axis components and prints `Fy`, `Mx`, `Mz` as
      zero with the reason stated (OR-65) — `test_applied.py`,
      `test_oracle_report.py`
- [x] Both views take their moments through `applied_body_moments`, the one
      owner of the body-axis sign map (OR-66) — `test_applied.py`
- [x] Every concentrated wing mass is a row of B.1 at its own coordinates,
      carrying zero free moment — `test_oracle_report.py`
- [x] The applied set summed tip inboard reproduces the published cumulative
      loads at every station of every case, on both example airplanes —
      `test_net_loads.py`
- [x] The published free moment and `balance`'s own recovery agree where both
      are valid — `test_net_loads.py`
- [x] B.1's rows and the `wing_applied_loads.csv` download come from one owner
      and agree row for row — `test_oracle_report.py`, `test_applied.py`
- [x] Every symbol a section 3 or Appendix B heading uses is defined in 3.2's
      notation table with its sense — including 3.3's prose headings, checked
      through `LoadValue.symbol` rather than parsed out of the text, and
      including that the label prints the symbol it declares (OR-74/OR-75,
      G-OR-42) — `test_oracle_report.py`
- [x] 3.2 writes out the cumulative-load recurrences — one for every column B.2
      carries, `Mzz` included — and names which terms are position transfers
      (G-OR-43) — `test_oracle_report.py`
- [x] B.2 states chord bending `Mzz`, every value the module's own station value
      × that case's SF (OR-71, G-OR-39) — `test_oracle_report.py`
- [x] B.2's note states that its moments are the beam's own and that `Mzz` is
      the negation of a body-axis `Mz` (OR-73, G-OR-40) —
      `test_oracle_report.py`
- [x] The quantities 3.4 plots are exactly the quantities B.2 tabulates
      (OR-72, G-OR-41) — `test_oracle_report.py`
- [x] Every appendix starts a fresh page; Appendix B is landscape and the
      environment opens and closes once — `test_oracle_report.py`
- [x] 2.2's weight/CG figure draws both loading edges, closes its limit
      envelope, and omits the limits rather than half-drawing them —
      `test_oracle_report.py`
- [x] Every entered CG case is marked once, coincident cases sharing a marker
      and both names — `test_oracle_report.py`
- [x] The plotted vertices are reproduced from WTENV's own `ModuleResult`, not
      re-swept by the report — `test_oracle_report.py`
- [x] The weight/CG figure has one builder, shared with the summary report; its
      limit corners read the same MAC reference the `% MAC` column does —
      `test_derived_geometry.py`
- [x] The CG-case table states Xcg in %MAC from `mac_reference`, prints the
      relation both ways with the pair it used, and dashes rather than zeroes
      when no reference resolves — `test_oracle_report.py`
- [x] 2.4 opens with the speed/altitude envelope, drawn from sea level, plotting
      only MACHLIM's own speeds, with Vh marked and not drawn as a boundary —
      `test_oracle_report.py`
- [x] The V-n figures carry no caption and the LIMIT identification is made once
      in the subsection body — `test_oracle_report.py`

- [x] Section 3 renders four subsections numbered by the numbering owner, and
      Wing Loads is Appendix B behind Appendix A — the slot reserved
      unreferable until the V-n register filled it (OR-50, OR-194) —
      `test_oracle_report.py`
- [x] No load section 3 or Appendix B prints is marked ultimate: every value is
      the module's own LIMIT result with that case's factor stated in band and
      applied nowhere (OR-89/OR-116, superseding the `-ULT` marking this
      standard first specified) — `test_oracle_report.py`
- [x] Every wing torsion names the axis it is stated about, and the reference
      axis is drawn as an open path on a closed planform —
      `test_oracle_report.py`
- [x] The span load is AIRLOADS' own distribution at `CL = 0`, `1.0` and the
      aero set's `stall_cl`, and the flaps-down set is drawn on the landing section
      data or stated absent, never filled with the clean one — `test_oracle_report.py`
- [x] 3.2, 3.3, 3.4 and Appendix B state one set of cases in one order —
      `test_oracle_report.py`
- [x] 3.2 says whether its cases are the selection's result or the project's
      entered list, counts the matrix searched, and marks each named condition
      run or not — `test_oracle_report.py`
- [x] 3.2 states that Nz is the inertia load factor and says when the analysed
      set holds no negative-load-factor case — `test_oracle_report.py`
- [x] Appendix B.2 — the carried set, beside B.1's applied one (OR-59) —
      carries the station increment and the cumulative total, and the station
      coordinates are printed once — `test_oracle_report.py`

- [x] The section set is `oracle_steps()`'s result-producing steps, both
      directions — `test_oracle_report.py`
- [x] The printing section states are distinct in wording, in rendered lead, and
      in precedence — `test_oracle_report.py`
- [x] A deselected section is omitted and the numbering closes up behind it —
      `test_oracle_report.py`
- [x] The document numbers its pages continuously and marks every page —
      verified at each iteration's local compile
- [x] No report metadata reaches a `ModuleResult` or a table cell —
      `test_oracle_report.py`
- [x] The build reads the spec's unit system and never the GUI toggle —
      `test_oracle_report.py`
- [x] The package is exactly its manifest, hashes included —
      `test_oracle_report_package.py`
- [x] The manifest meets `SUMMARY_REPORT.md` §4.7 —
      `test_oracle_report_package.py`
- [x] Every analysis step has a document title distinct from its workflow label —
      `test_oracle_report.py`
- [x] A section group's members are contiguous in workflow order and each has
      exactly one home — `test_oracle_report.py`
- [x] Every number section 2 prints comes from a `ModuleResult` or from the
      project as entered; none is invented — `test_oracle_report.py`
- [x] Section 2 marks nothing ultimate and states no safety factor —
      `test_oracle_report.py`
- [x] Every control surface the project defines has a table, and no surface key
      reaches a heading — `test_oracle_report.py`
- [x] The CG-case table explains role and analysis, and prints the analysis tags
      in a declared order — `test_oracle_report.py`
- [x] The envelope figures plot produced design points only, one figure per
      block, in the analysis's own traversal order — `test_oracle_report.py`
- [x] Every main surface has a planform figure and every planform figure has a
      declared surface; each key reaches its own emitter and is drawn on equal
      axes — `test_oracle_report.py::test_every_main_surface_has_a_planform_figure`,
      `::test_a_planform_key_reaches_its_own_emitter`
- [x] A planform plots only entered vertices and labels a region only with the
      area its table prints —
      `test_oracle_report.py::test_a_planform_plots_only_entered_vertices`,
      `::test_a_planform_labels_a_region_with_the_area_its_table_prints`
- [x] A surface with no entered polylines states why instead of rendering an
      empty axis —
      `test_oracle_report.py::test_a_surface_without_polylines_states_why_instead_of_drawing`
- [x] The vertical tail is drawn in its own frame and is never mirrored, whatever
      `SurfaceInput.symmetric` says —
      `test_oracle_report.py::test_the_vertical_tail_is_drawn_in_its_own_frame_and_never_mirrored`
- [x] No planform figure marks a load, a safety factor or a force/moment unit —
      `test_oracle_report.py::test_a_planform_states_no_load_and_no_safety_factor`
- [x] A half-entered planform is refused by the precondition owner and stated,
      not drawn, and the other surfaces still build —
      `test_oracle_report.py::test_a_half_entered_planform_is_refused_rather_than_drawn`
- [x] The document is built from the oracle projection, so no concept-mode field
      reaches it — `test_oracle_report.py::test_concept_fields_cannot_reach_the_document`
- [x] The List of Figures carries titles, not whole captions —
      `test_oracle_report.py`
- [x] Two builds of one recipe are byte-identical —
      `test_oracle_report_package.py`
- [x] The build never rewrites the user's spec —
      `test_oracle_report_package.py`
- [x] The spec round-trips; a missing file opens a blank draft —
      `test_report_spec_io.py`
- [x] The fingerprint moves on an oracle input and not on document control —
      `test_oracle_report.py`, `test_report_spec_io.py`
- [ ] Every shipped data file states units, SF and basis, step key and
      fingerprint — `test_oracle_report_package.py`, **vacuous until the first
      analysis section ships data**
- [ ] No orphan data files in either direction — `test_oracle_report_package.py`,
      **vacuous for the same reason**
- [ ] Every load value equals its `ModuleResult` value × its case's SF — lands
      with the first analysis section
- [x] The `.tex` compiles to PDF from inside the package —
      `test_pdf_compile.py::test_a_built_package_compiles_and_gains_only_the_pdf`
      (#544)

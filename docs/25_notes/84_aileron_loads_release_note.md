# The aileron loads release: a separate document for stress, citing wing cases by the airplane release's identifiers (design note 84; #461)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: PROPOSED 2026-12-07 — no code. Q1 to Q8 ruled by the owner in session the same day; nothing open.** Drafted in session from the owner's
request of the same day. It builds on note 83, which owns the physics;
this note owns the document, the case identity and the split from the airplane report. The
worked example (Sample C, attached to this note's issue) is the source of §1's numbers.

**Scope.** sloads issues one document, the oracle technical report, whose Section 7 gives the
aileron as two pressures (`ORACLE_REPORT.md` §3.9). Stress needs more for a powered aileron:
the loads in each actuator, the surface cases with their failure conditions, the wing case
each is combined with, and a statement of compliance. This note adds a second document, the
**aileron loads release**, built from the same project in the same build. It removes the
aileron loads from the airplane (wing, body, tail) release, and it ties every aileron case to
a wing case **by the airplane release's own identifier**, so no wing load is stated twice.

Out of scope:
- the method (note 83: hinge-moment owner, actuator slice, blowdown, failure register, factors);
- induced loads and deflections themselves: sbeam computes them from the deck this release's cases go into (note 83 D-83.14);
- the content of the elevator, rudder, flap and tab releases beyond what the airplane report prints today (Q1 moves that content out unchanged; their own method is a later note each);
- any change to a project that does not specify a powered control system: it is reversible, FAR 23 treatment, limitation stated (G-84.1).

Conventions: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md) §3 (every load LIMIT, the
factor stated and applied nowhere; G-OR-71, G-OR-73), §4 (case identity: one id per physical
condition, fixed slots, bands), §7 (a cross-cutting rule gets one owner and a drift guard).
`ORACLE_REPORT.md` §1 (issue package), §2 (manifest), §4 (identity, DRAFT), §5 (provenance),
§6 (units) are inherited by citation and not restated.

**Sources** (in `theory_sources.md` at closure): note 83's; 14 CFR 25.349(a) verbatim
(`reference/14CFR_25_349_rolling_conditions.md`); 25.302 verbatim with both figures
(`reference/14CFR_25_302_interaction_systems_structures.md`); 25.683 (owner, 2026-12-07; to
be captured, G-84.0).

## 1. Measured (prototype, 2026-12-07; `atr42_300`, aileron assumed irreversible)

LIMIT, lb-in about the hinge line, per aileron. Hinge moment per degree: 181.5 (VA), 422.1
(VC), 659.6 (VD). Travel 15° down, 20° up, 1° tolerance.

| Quantity | Value |
|---|---|
| Demand, down / up: VA | 2,903 at 16° / 3,811 at 21° |
| Demand, down / up: VC | 4,574 at 10.83° / **5,957 at 14.11°** (governs) |
| Demand, down / up: VD, at one-third of the VA roll rate | 2,389 at 3.62° / 2,966 at 4.50° (the Part 23 half gave 4,119 up) |
| Sizing: full up at VA, one actuator out (governs) | 3,811 at 21° on one actuator |
| Curve peak, both actuators / each | 8,164 / 4,082 |
| Hardover at VC, 1 g: down / up | 6,754 on the stop at 16° / 7,748 at 18.36° |
| Load into the stop, VA: down / up | 4,944 / 3,811; with no air load 7,848 / 7,622 |
| One actuator at VC | 9.5°, 4,025 |
| Confidence test, each actuator | 2,857 |
| Ground gust 65 kt, K = 0.75 | 1,845 |

Wing cases the release cites, read from the same build: `W-06` TORS (250 kt, nz 1.74), `W-05`
ACRL (153.5 kt, nz 2.28), `W-09` PNZ (250 kt, nz 3.51), `W-10` NNZ (250 kt, nz −1.51), with
`W-01` to `W-04`, `W-07`, `W-08` and the power-on twins. **Three states have no released wing
case**: roll at VD, roll at nz = 0, and 1 g level flight (the start of every failure case).

## 2. Decisions

| # | Decision | Rationale |
|---|---|---|
| **D-84.1** | **A second document kind, the component loads release, one per control surface; the aileron is the first built to note 83's depth.** The flap, tab, elevator and rudder releases carry exactly what the airplane report prints for them today (Q1) until each has its own method. It is an issue package under `ORACLE_REPORT.md` §1 with its own number and revision, and its own content standard, `docs/10_standard/AILERON_RELEASE.md`. | Stress reads the aileron as one item. The package rules already exist and are not written twice. |
| **D-84.2** | **Built only where the project specifies a powered control system** (note 83 D-83.1; not specified means reversible and the FAR 23 treatment). Then **every control-surface section leaves the airplane report** (Q1): Sections 7, 8 and 9 and the elevator and rudder subsections 5.3 and 6.3 each print one sentence naming that surface's release by number and revision, and no pressure or load. Otherwise the report is today's, untouched. | The owner's request. A Part 23 project stays oracle-locked (Appendix A p. 200). An aileron number in two documents is two owners. |
| **D-84.3** | **Aileron cases take their own prefix, `AIL`, with a three-digit sequence in fixed bands**: 101–199 surface, system operative; 201–299 surface, failure; 301–399 control system; 401–499 operation tests. **Every control-surface case has its own id** (owner, 2026-12-07): one condition, one aileron position (trailing edge down and up are two cases), and at most one wing case. Slots are fixed by that triple, not by position; the hand is a suffix (`L`, `R`), as on the wing. The component register in `case_ids.py` gains its seventh prefix. | The `W-50`…`W-59` band holds ten ids and this release needs about seventy (28 + 21 surface, 10 system, 8 operation tests on `atr42_300`). Fixed slots are M4-2 decision 4. `W-50` and `W-51` stay (Q2): they remain in the wing case index and deck as the load the wing receives, each row naming its `AIL` case. Confirmed by the owner: the wing needs cases with aileron deflection, and those stay with the wing loads. |
| **D-84.4** | **A surface case may carry one `wing_case_id`**: the `CaseRef` id of the wing case whose deflection it takes through the hinges and actuators (owner, 2026-12-07). It is optional (a ground case has none) and single: a condition met by four wing cases is four aileron cases. One owner, `aileron_release.wing_cases_for(purpose)`, maps each purpose to wing slots by name (roll at VC → `TORS`; maximum up bending → one case each for `PNZ`, `PHAA`, `PLAA`, `PMAA`; …). The release prints each id with its label, speed and load factor by lookup. It prints no wing load. | The owner's request: the same identifier as the wing, body, tail release. A lookup cannot drift from the wing chain; a copy can. |
| **D-84.5** | **A purpose with no released wing case cites the nearest released one as a marked substitute** (Q4): same manoeuvre first, then nearest speed, then nearest load factor. The row names the difference ("substitute: nz 1.74, not 1.0") and the wing-case section lists every substitute. Nothing is substituted silently. Continuation-of-flight cases cite only wing cases at VC or below. | Three such states exist today (§1). 25.302(c)(2)(i) limits continuation to VC. |
| **D-84.6** | **The two documents are tied by build.** The aileron release states the airplane release's number, revision and build fingerprint; it is DRAFT if that release is DRAFT or was built from another fingerprint. | An identifier is only the same identifier inside one build. |
| **D-84.7** | **Sections**: 1 basis; 2 wing cases cited; 3 operational capability (required capability, **the operational sizing cases with the one that governs**, capability curve, angle available); 4 control system loads, per actuator, by direction of drive (trailing edge down, trailing edge up; which is extension is a configuration decision and is not stated); 5 control surface loads, trailing edge down and up, operative then failure; 6 operation tests; 7 failure states and the requirements placed on the system; 8 compliance summary; 9 open items. | Sample C. |
| **D-84.8** | **Limit and ultimate are both printed, with the factor stated per case** (Q3). Ultimate = limit × factor, computed by one owner, `release_ultimate()`, and printed only in component releases and their `data/`. The airplane report, the case index, the CSVs it exports and the deck stay LIMIT. Failure cases state their probability, the figure and the factor from note 83's one owner. | Owner ruling. An approved exception to note 49 (OR-116), entered in `CONVENTIONS.md` §3 with its guard: G-OR-71 admits exactly this one multiply. |
| **D-84.9** | **On the Part 25 basis the VD roll angle is one-third of the VA roll rate.** AILERON's Part 23 schedule (half) is unchanged on the Part 23 basis. | 25.349(a)(4), verbatim held. Found in the 2026-12-07 audit. |
| **D-84.10** | **The compliance summary is generated, not typed.** A registry of the Part 25 rules that bear on an aileron, one row each: rule, status (covered, partly, gap, not applicable, outside loads), the cases that cite it, and for anything short of covered a stated reason. A case's `far_reference` is what puts it in a row. | `report/coverage.py` is this pattern for Part 23 Subpart C. Note 80 Q5 left the Part 25 table open (#412). |
| **D-84.11** | **`data/` carries every table**: demand, capability curve, system cases, surface cases, wing-case links, operation tests, compliance. **The surface cases are also subcases of the exported deck**, on the aileron beam, hinges and actuator springs of note 83 D-83.14, under their `AIL` ids. | `ORACLE_REPORT.md` §1a: the only tabular channel. Owner ruling 2026-12-07 (table and deck). |
| **D-84.13** | **The wing cases own the aileron's load on the wing; the aileron release owns the hinge and actuator loads, and delivers them as an envelope** (Q5). Section 5 ends with the largest and smallest load at each hinge and actuator attachment over every `AIL` case, limit and ultimate, each naming the case that sets it. Stress overlaps that envelope with the wing's own maximum and minimum for the fixed trailing edge; the two are not paired case by case, and the release says so. | Owner ruling: the overlap is the usual practice and is conservative. It also means a `wing_case_id` is needed only for the induced deflection (D-84.4). **Dependency:** the wing chain does not yet distribute the aileron's own lift increment on the roll cases (#14), so that item is what makes the ruling's premise true. |
| **D-84.14** | **The compliance summary reports against two sources** (Q8): the Part 25 registry of D-84.10, which is code, and the **programme criteria, which are project data**: a requirements table the project supplies (id, statement, category), each row mapped to cases by the user or by the FAR paragraph it cites. A criterion met by a different factor or rule under an owner ruling is reported with that ruling named and with the owner's status: "covered, meets intent" or "differs". Any condition the ruling depends on is printed with it. | Owner ruling. Programme criteria change per programme, so they cannot be constants. On `atr42_300` three rows use the 25.302 factors in place of the criterion's; the owner ruled all three to meet intent (2026-12-07), the hardover one only while a hardover is ≤ 10⁻⁷ per flight hour, else 1.5. |
| **D-84.15** | **A requirement the release does not yet meet is carried as a deferral note in the document itself**: the requirement, why it is deferred, and the options for closing it, with the one in force named. The jam condition is the first (note 83 Q11). The compliance rows for it point at the note. | Owner ruling 2026-12-07: the control-surface document contains the note and the options. A gap with no stated way out is not a decision. |
| **D-84.16** | **The wing chain gains the cases the aileron failure states need** (owner, 2026-12-07), as its own item and design note: 1 g level flight at VC and at VA; hardover of one aileron at VC from 1 g, trailing edge down and up, the other aileron neutral; hardover recovery, both ailerons deflected in the same sense, down and up; one aileron floating with the other trimming the roll. That note is 85: level cases `W-15`, `W-16`; failure cases in `W-80`…`W-99`. **Each states the factor of the failure state it belongs to**, from note 83's one owner and never the default 1.5: hardover at occurrence and its recovery 1.375, or 1.5 if a hardover is not shown ≤ 10⁻⁷ per flight hour (pilot corrective action is part of the time of occurrence, 25.302(c)(1)); floating at occurrence 1.375 and in continuation 1.0; the 1 g level cases 1.5 as system-operative states, with a failure case that cites one applying its own factor. The governing safety-factor table gains a 25.302 family so these are classified, not defaulted. When they exist, the substitutes of D-84.5 are replaced by them. One actuator lost, disconnect, force fight and the hardover onto the stop at VA need no new wing case. | Hardover down at VC puts 1,868 lb on the outboard wing against 1,265 lb on the down-going side of `W-06`: about 35 % more at ultimate (2,569 against 1,898 lb), at 1 g. Every existing roll case is antisymmetric, so none represents the recovery. 25.302(c)(2) asks for the floating state. |
| **D-84.12** | **Entry points**: `sloads release aileron <project> -o <dir>` and one page in the GUI's report group. Both read the same builder. | CLI is the delivery path; one builder, two shells. |

## 3. Gates

| Gate | Statement | Expected numbers |
|---|---|---|
| **G-84.0** | `reference/` holds 25.683 verbatim. | Owner-supplied text of 2026-12-07. |
| **G-84.1** | **Nothing moves unless powered is specified.** Every project that does not specify a powered control system, on either basis: airplane report, case index, CSVs and deck identical to the parent. Appendix A green. | Byte-identical; `W-50`, `W-51` present. |
| **G-84.2** | **One owner of every control-surface number.** With the releases built, Sections 7, 8, 9, 5.3 and 6.3 of the airplane report hold their pointer sentences and no number. `W-50` and `W-51` remain in the wing case index and deck, each naming its `AIL` case; their values equal the release's. | Text scan over both packages; `W-50` ↔ `AIL-101`, `W-51` ↔ `AIL-102`. |
| **G-84.3** | **Wing links.** Every `wing_case_id` an `AIL` case cites is in the airplane release's case index of the same fingerprint, with the label, speed and load factor the release prints. | `AIL-101`, `AIL-102` → `W-06` (250.0 kt, 1.74); `AIL-111` → `W-09` (3.51); `AIL-115` → `W-10` (−1.51). No case cites two wing ids. |
| **G-84.4** | **Marked substitutes.** Each purpose with no wing case cites the nearest released case by D-84.5's order, names the difference in its row, and is listed. No substitute is unmarked. | Roll at VD and at nz = 0 → `W-06`; 1 g at VC → `W-06` (nz 1.74); 1 g at VA → `W-05` (nz 2.28). |
| **G-84.5** | **Numbers.** `atr42_300` with the sample slice reproduces §1 (±0.1 %). | 8,164; 4,082; 5,957 at 14.11°; 2,966 at 4.50°; 7,748 at 18.36°; 4,944 / 3,811; 2,857; 1,845. |
| **G-84.6** | **Continuation speed.** No continuation case cites a wing case above VC. | `W-02`, `W-08` (312.5 kt) absent from `AIL-212` to `AIL-221`. |
| **G-84.7** | **One multiply.** Every printed ultimate equals its limit times its stated factor (±0.5 lb-in), comes from `release_ultimate()`, and appears in no airplane-release artifact or deck; every case states its factor. | `AIL-301`: 3,071 → 4,607 at 1.5. `AIL-201`: 5,957 → 8,191 at 1.375. G-OR-71 green with the one exemption. |
| **G-84.8** | **Compliance registry (class).** No rule is "covered" without a case that cites it; no status short of covered lacks a reason; every `far_reference` in the package is a row. | Sample C section 8: 29 FAR rows and 25 programme rows, 3 of them "differs" (3.3.2.7.4.a(2), a(5), d(2)). |
| **G-84.9** | **Tied by build.** Changing one project input and rebuilding only the airplane release leaves the aileron release DRAFT with the mismatch named. | One DRAFT mark, one sentence. |
| **G-84.11** | **Envelope.** Each envelope entry equals the extreme of that quantity over the case tables, names the case that sets it, and is recomputed, not typed. Until hinge stations exist the envelope is of hinge moment, air load, actuator load and stop load. | `atr42_300`, ultimate: hinge moment ±9,214 (`AIL-121` to `AIL-124`); air load 2,511 / −2,511 lb (`AIL-123`, `AIL-124`); actuator 4,607 (`AIL-301`); stop 8,119 down, 7,885 up (`AIL-310`). |
| **G-84.12** | **Document identity.** The release's number and revision are the user's entries, in the airplane report's form; a number shared with the cited airplane release or another component release is refused by name. | One refusal; the package directory carries the entered number and revision. |
| **G-84.10** | **Ids.** Every surface case id is unique and names one condition, one position and at most one wing case; slots are fixed, and a case with no result leaves a gap. The prefix register and its guard list seven prefixes. | `atr42_300`: 28 operative and 21 failure surface cases; `tests/test_case_ids.py`. |

## 4. Questions

| # | Question | Recommendation |
|---|---|---|
| **Q1** — ruled **every control surface** (2026-12-07) | Do the flap and tab sections (8, 9) and the elevator and rudder chordwise subsections (5.3, 6.3) leave the airplane report now? | Ruled: all of them leave now (D-84.2). The recommendation was aileron only. The four other releases are issued carrying today's content. |
| **Q2** — ruled **keep both** (2026-12-07) | `W-50` and `W-51` (down and up aileron) are in persisted selections and exported decks. Retire them when the release is built, or keep them as the wing's view of `AIL-101` and `AIL-102`? | Ruled: keep both. `W-50` and `W-51` stay as the wing's received load and name their `AIL` case (D-84.3, G-84.2). No migration. |
| **Q3** — ruled **print both** (2026-12-07) | Stress asked for a factor on every case. Is a stated factor enough, or is an ultimate column wanted in this document? | Ruled: limit, factor and ultimate are all printed (D-84.8). The recommendation was the stated factor only. |
| **Q4** — ruled **nearest existing case** (2026-12-07) | Three states have no wing case. Add wing slots for roll at VD and for 1 g level flight at VA and VC, beside note 77's zero-g roll? | Ruled: cite the nearest released case as a marked substitute (D-84.5), **until the wing cases of D-84.16 exist**, which the owner then ruled are to be added. Each substitute carries more wing bending than the state it replaces, so it is conservative for the induced load. |
| **Q5** — ruled **wing cases include the aileron load; hinge loads are overlapped** (2026-12-07) | Which document owns the aileron's hinge and actuator reactions on the wing? | Ruled: the wing load cases already carry the aileron load. Stress analyses the fixed trailing edge by overlapping the wing's maximum and minimum with the hinge loads from the aileron release, which is conservative (D-84.13). |
| **Q6** — ruled **stated assumption** (2026-12-07) | Wing torsional flexibility raises the VC and VD angles; no reversal speed or effectiveness ratio exists. | Ruled: the release states that aeroelastic effects are neglected and that additional analysis is required to include them. No effectiveness input is added. Once the actuator capability is fixed, the surface and system loads are capped by it, so flexibility cannot raise them; what it can raise is the capability *required* for the VC roll rate, which is a performance question for the flight-control and aeroelastic work. The release's compliance row for 25.349(a) reads "assumption stated", not "covered". |
| **Q7** — ruled **same form, a number of its own, user-entered** (2026-12-07) | Document number and title block. | Ruled: the aileron release uses the airplane report's title block and number form, and the user enters its number and revision (`report.json`, never written by a build). **The number is unique to the aileron release**: a build refuses a number equal to that of the airplane release it cites, or of another component release of the same project. The package directory is named from the number and revision; a new revision makes a new directory. |
| **Q8** — ruled **both** (2026-12-07) | Does section 8 report against FAR only, or also the programme criteria (`structures_regs.csv`)? | Ruled: both. Section 8 has two tables, 14 CFR Part 25 and the programme criteria. The recommendation was FAR only. |

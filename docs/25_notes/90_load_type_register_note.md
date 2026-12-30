# The load type register: every analysis case type owns its safety factor (design note 90; #497)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: AGREED 2026-12-30** by the owner, in chat: the two tables (D-90.1, D-90.2), the editable
factor, the factor of each present load type (§3), Part 23 as the baseline with Part 25 a column
(D-90.8), a 25.302 failure case as a row of its own (D-90.10), and Q1 to Q7 (§7). Ruled at build,
2026-12-30: three load types beyond §3's 69 (ENTERED WING CASE; ENGINE FAILURE ENTERED SPEED and its
induced roll), and ENGINE FAILURE LOW SPEED as the name of §3's ENGINE FAILURE VS. **The register is
every case type sloads calculates; the delivered set is a selection from it.** Corrected at the
independent review, 2026-12-30: the wing search is printed p. 69 of [MCMASTER-1996], not p. 68 (§2).

**Scope.** One register lists every analysis case type sloads calculates, with the regulation it
addresses and the safety factor it requires. It is a project input: the factor of a load type can
be edited. Every calculated load condition names one load type and reads its factor from it.

Out of scope: any change to a load (every delivered load stays LIMIT, SL-1); the 25.302 failure
cases themselves (#459 adds them as load types, D-90.10); new case types;
Part 25 paragraphs beyond those §7 Q4 rules in.

Conventions: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md) §3 (loads LIMIT, the factor stated
and applied nowhere), §7 (case identity). This note replaces §3's classifier rules.

## 1. Assumptions that stop holding

| Today (`sloads/safety_factors.py`) | After |
|---|---|
| A case's factor is found from the section number in its free-text `far_reference` | From the load type the case names |
| One range table serves Parts 23 and 25, on the assumption that they number Subpart C alike | Each load type holds its Part 23 and its Part 25 paragraph; the project's basis picks |
| Sub-paragraph rules are exact text matches (`23.367(a)(2)`); a carried load is a text rule (`23.427(c)`, #496) | Neither exists: an ultimate condition and a derived condition are load types of their own |
| References naming two sections must agree, or the case is flagged `defaulted` at 1.5 | A case without a registered load type is refused by name (P1 rule 9); nothing defaults |
| The table has eight rows, one per regulation section group (`FAMILIES`) | One row per load type; the groups remain only as a column for reading |
| A project overrides a whole family (`safety_factors.overrides[].family`) | It overrides one load type |
| A condition with no case id still states a factor (V-n points, balancing tables) | It names a flight point load type (Q1) |

## 2. Sources

| What | Source |
|---|---|
| Factor of safety 1.5 on limit load unless otherwise specified | [14CFR-23] 23.303; [14CFR-25] 25.303, as captured in `reference/14CFR_factor_of_safety.md` |
| Engine failure between VMC and VD: mechanical failure loads "are considered to be ultimate loads" | [14CFR-23] 23.367(a)(2), as quoted in [DOT-FAA-AR-96-46] §22.2.1 (`reference/ug.txt`; printed page recorded at build, G-90.8) |
| Wing search: PHAA, PMAA, PLAA under 23.333(b)(1) with the VC gust of 23.333(c)(1)(i) inside PMAA; NMAA under 23.333(b)(2); steady roll under 23.349(b) | [MCMASTER-1996] Ch. 9 p. 68 |
| Tail conditions with their paragraphs (23.421, 23.423(a)(1), (a)(2), (b), 23.425(a)(1), (a)(2), 23.427(a), 23.441(a)(1) to (3), 23.443(b)); flap 23.345 | [MCMASTER-1996] Appendix A, the SELECT and FLAPLOAD listings (printed pages recorded per row at build, G-90.8) |
| Part 25 engine mount: "limit engine torque loads" | [14CFR-25] 25.361(a)(3), 25.371, Amdt. 25-141, `reference/14CFR_Part25_engine_torque.md` |
| Failure conditions: a factor from the probability of the failure | [14CFR-25] 25.302, `reference/14CFR_25_302_interaction_systems_structures.md` (not built here) |
| T-tail: the fin's load carried by the horizontal tail | [AC-23-9] ¶5a; design note 51 D-51.12 |

No equation is introduced. The accelerated roll's paragraph is not named on [MCMASTER-1996]
p. 68; `23.349(a)(2)` is design note 52's citation and is kept.

## 3. Table 1 as it starts: load type, regulation, safety factor (owner rulings 2026-12-30)

| Component | Load types | Part 23 | Part 25 | SF |
|---|---|---|---|---|
| Wing | PHAA, PLAA | 23.333(b)(1) | — | 1.5 |
| Wing | PMAA; NMAA, NLAA (manoeuvre or gust at VC; table 2 says which won) | 23.333(b), (c)(1)(i) | — | 1.5 |
| Wing | NHAA | 23.333(b) / 23.337(b) | — | 1.5 |
| Wing | PNZ; NNZ | 23.337(a) / 23.341; 23.337(b) / 23.341 | — | 1.5 |
| Wing | ACRL; TORS | 23.349(a)(2); 23.349(b) | — | 1.5 |
| Wing | FDUP, FDDN, FDTN, FDAF | 23.345(a) | — | 1.5 |
| Wing | AILERON DOWN, AILERON UP | 23.455 | — | 1.5 |
| Wing | FLAP CRITICAL; FLAP GUST; FLAP SLIPSTREAM | 23.345(a); 23.345; 23.457(b) | — | 1.5 |
| Fuselage | MAX DOWN LOAD ON WING, GREATEST NZ | 23.301 | — | 1.5 |
| Fuselage | AFT DOWN BENDING, AFT UP BENDING | 23.331 | — | 1.5 |
| H-tail | BAL UP, BAL DN, each RETRACTED and EXTENDED | 23.421 | — | 1.5 |
| H-tail | UNCHECKED MAN DN; UNCHECKED MAN UP | 23.423(a)(1); 23.423(a)(2) | — | 1.5 |
| H-tail | CHECKED MAN DN, CHECKED MAN UP | 23.423(b) | — | 1.5 |
| H-tail | GUST UP, GUST DN RETRACTED; GUST UP, GUST DN EXTENDED | 23.425(a)(1); 23.425(a)(2) | — | 1.5 |
| H-tail | UNSYMMETRICAL | 23.427(a) | — | 1.5 |
| H-tail | INDUCED ROLL from SUDDEN RUDDER, YAW TO SIDESLIP, YAW 15 NEUTRAL, SIDE GUST, ENGINE FAILURE VD, ENGINE FAILURE VS | 23.427(c) | — | 1.5 |
| H-tail | INDUCED ROLL from ENGINE FAILURE VC | 23.427(c) | — | **1.0** |
| H-tail | TAB | 23.409 | — | 1.5 |
| V-tail | SUDDEN RUDDER; YAW TO SIDESLIP; YAW 15 NEUTRAL | 23.441(a)(1); (a)(2); (a)(3) | — | 1.5 |
| V-tail | SIDE GUST; HTAIL UNSYM | 23.443(b); 23.427(c) | — | 1.5 |
| V-tail | ENGINE FAILURE VS; ENGINE FAILURE VD | 23.367; 23.367(a)(1) | — | 1.5 |
| V-tail | ENGINE FAILURE VC | 23.367(a)(2) | — | **1.0, ultimate as prescribed** |
| Engine mount | TAKEOFF TORQUE; MAX CONTINUOUS TORQUE; PROPELLER MALFUNCTION; SUDDEN STOPPAGE | 23.361(a)(1); (a)(2); (a)(3); (b)(1) | — | 1.5 |
| Engine mount | SIDE LOAD; GYROSCOPIC | 23.363; 23.371(b) | — | 1.5 |
| Engine mount | SUDDEN DECELERATION; MAXIMUM ACCELERATION; GYROSCOPIC 25 | N/A | 25.361(a)(3)(i); (ii); 25.371 | 1.5 |
| Landing gear | LEVEL 3-WHEEL, LEVEL 2-WHEEL | 23.479(a) | — | 1.5 |
| Landing gear | TAIL-DOWN; ONE-WHEEL; SIDE LOAD | 23.481; 23.483; 23.485 | — | 1.5 |
| Landing gear | BRAKED ROLL NOSE DOWN, BRAKED ROLL NOSE CLEAR; NOSE WHEEL | 23.493; 23.499 | — | 1.5 |
| Flight points | The V-n matrix's 29 labels. Cruise: STALL +N, STALL -N, STALL 1G, STALL -1G; MAN A, MAN C, MAN D, MAN -C, MAN -D; GUST +C, GUST -C, GUST +D, GUST -D; AC ROLL; ST ROL A, C, D; BAL A, C, D. Landing: STALL 1GL, STALL 2G, STAL 2/3G; MAN 2G VF, MAN 0G VF; GUST VF, GUST -VF; BAL VF, BAL 1.4VSF | per label, from 23.333, 23.337, 23.341, 23.345, 23.349, 23.421; recorded at build (G-90.8) | — | 1.5 |
| Not computed | EMERGENCY LANDING; WATER | 23.561(b); 23.521 | — | 1.0; 1.5 |

Part 23 is the baseline analysis. A dash under Part 25 means no Part 25 paragraph is assigned yet:
on a Part 25 project the type still runs and cites its Part 23 paragraph as the cover it is. N/A
under Part 23 is a load type that exists only for Part 25 and runs only on that basis.

98 computed load types (69 of delivered cases, 29 flight points) and 2 not computed. Every one but ENGINE FAILURE VC and its induced roll is
a limit condition. Measured on `22a3cda6`: the five examples produce 6,358 conditions and every one
resolves to the factor above today.

## 4. Decisions

| # | Decision | Rejected |
|---|---|---|
| D-90.1 | **Table 1, the load type table, is the input.** Load type, Part 23 paragraph, Part 25 paragraph where applicable, safety factor; with the component, the load class (limit or ultimate) and the basis beside them. One owner, `sloads/load_types.py`. The list is fixed by the program: a project cannot add or remove a row | A list a project can extend (a type no module produces has no meaning) |
| D-90.2 | **Table 2, the load condition table, is the output.** Condition id, load type, safety factor, and where D-90.6 or D-90.7 applies the point it was taken at. It is the case index with those columns. Ids do not change | A second file beside the case index |
| D-90.3 | **Every case names its load type.** `CaseRef` gains `load_type`, set where the case is minted. A case with no load type, or one not in the register, is refused by name. `classify`, the section ranges, `_EXACT`, `_CARRIERS` and the agreement rule are removed. A condition that is not a load case states no factor, as today (`prescribes_factor`) | Keeping the text classifier as a fallback (the fallback is the defect) |
| D-90.4 | **The factor is edited per load type, in the project.** `safety_factors.overrides[]` holds `load_type`, `factor`, `basis`. A basis is required and the edit is flagged wherever the condition is stated. Any positive factor is accepted (Q3): one below the regulation's warns, one below 1.0 warns that the stated factor is under limit load, and zero, a negative or a non-number is refused by name. Nothing is reset on load. A project with no overrides gets §3. Schema v90; a v89 family override becomes one override per load type of that family, same basis | Editing table 2 (two conditions of one type could then disagree with nothing saying why) |
| D-90.5 | **A power-on twin is its parent's load type** (`W-41` is PLAA) | A `-P` type per parent |
| D-90.6 | **A derived condition is a load type of its own, one per parent type**, so no factor is inherited at run time. The induced roll has seven. Its regulation reads `23.427(c)` again, as design note 51 gave it; table 2 names the fin condition it came from | Inheriting the parent's factor when the case is built (#496's interim rule) |
| D-90.7 | **A pick names the point it was taken at.** A fuselage pick, PMAA, NMAA and NLAA state in table 2 the V-n point's manoeuvre label and whether it is a manoeuvre or a gust | Splitting PMAA into two load types (ruled out 2026-12-30) |
| D-90.8 | **Part 23 is the baseline; Part 25 is a column, filled where applicable** (owner, 2026-12-30). Table 1 reads load type, Part 23, Part 25, safety factor. A load type may have either paragraph or both. One with no Part 23 paragraph is a Part 25 case and runs only on that basis; one with no Part 25 paragraph still runs on a Part 25 project, citing Part 23 as its cover. A load type has one factor: where the two parts would prescribe different factors, they are two load types. A Part 25 paragraph is entered only from text captured in `reference/` (Q4) | Deriving Part 25 numbers from the Part 23 ones; a factor per part in one row |
| D-90.9 | **The two not-computed rows stay**, marked, and a guard ties the mark to what the fixtures produce (#496) | Removing them |
| D-90.10 | **A 25.302 failure case is a load type of its own** (owner, 2026-12-30), added by #459 as a row like any other: for example wing, OVERSPEED PROTECTION FAILED, Part 23 N/A, Part 25 25.302, safety factor 1.23. Its factor is the one 25.302 gives for that failure's probability and its basis states the probability. Table 1 therefore holds every factor and table 2 only reads them. Nothing is built here: this note's shape must take such a row without change, and G-90.11 shows that it does | A factor carried per condition in table 2 (this note's first draft); a formula in the register |
| D-90.11 | **Shown in three places from the one owner:** the report (replacing "Governing safety factors of record"), the package, as `safety_factors.csv` (Q2), and a GUI page of its own that edits table 1 and shows table 2 (Q5). The regulation groups stay as a column for reading and for the coverage table, and decide nothing (Q6) | A hand-kept copy in the guide (it is generated) |

## 5. Gates

| Gate | What is asserted | Expected | Tolerance |
|---|---|---|---|
| G-90.1 | Every case the five examples produce names a registered load type | 0 unregistered | exact |
| G-90.2 | No factor moves: each condition's factor against `22a3cda6` | 0 of 6,358 changed | exact |
| G-90.3 | The register's length, and each row's factor against §3 typed into the test by hand | 98 computed (69 case types, 29 flight points), 2 not computed | exact |
| G-90.4 | Scored outside the resolver: on `atr42_300` the conditions at 1.0, by id | `VT-30`, `VT-33`, `HT-24`, `HT-27`; 159 others at 1.5 | exact |
| G-90.5 | An override of PLAA to 1.25 with a basis moves `W-02` and `W-41` in the case index, the report and the deck marker, and nothing else; every load byte is unchanged | 2 conditions on `atr42_300` | exact |
| G-90.6 | An override with no basis, naming no load type, or with a factor of zero or less is refused by name. 1.23 on a 1.5 type warns once; 0.9 warns twice; 1.75 is accepted silently but flagged as an edit | — | — |
| G-90.7 | A v89 file with a `flight` family override loads as one override per flight load type | same factor on every such condition | exact |
| G-90.8 | Every register row cites its source with a printed page, or the captured file | 0 rows without | exact |
| G-90.9 | No factor is decided by matching text in a regulation reference (source guard on `safety_factors.py`) | 0 patterns | exact |
| G-90.11 | A test-only load type with no Part 23 paragraph, Part 25 `25.302` and factor 1.23 is accepted by the register's own validation, and a condition naming it states 1.23 | 1.23 | exact |
| G-90.10 | The Imperial baseline: the case index moves on all five examples, the tail load listing on the two T-tails (D-90.6's reference), nothing else | 7 channels | exact |

## 6. Steps

1. The register, `load_type` on every case, G-90.1 and G-90.3. The classifier still decides; a guard asserts the two agree on every condition.
2. The resolver reads the register; the classifier is removed; schema v90 and its hop; G-90.2, G-90.4 to G-90.7, G-90.9.
3. Table 2's columns, the report section, the package file, the GUI page, the standard documents; G-90.8, G-90.10.

## 7. Questions, ruled by the owner 2026-12-30

| # | Question | Ruling |
|---|---|---|
| Q1 | Are the V-n matrix's flight point kinds load types too? | **Yes**, a "flight points" group (§3) |
| Q2 | Keep the package file name `safety_factors.csv`, or rename it? | **Keep the name** |
| Q3 | What may an edited factor be? | **Any positive value.** The recommendation, to refuse below 1.0, was not taken: below 1.0 warns (D-90.4) |
| Q4 | Which Part 25 paragraphs are captured under this issue? | **25.367 only**, beside 25.303, 25.361 and 25.371 already captured. Every other load type keeps a dash until its own Part 25 step |
| Q5 | Where does the GUI show and edit table 1? | **Its own page**, not a workflow step; the report page links to it |
| Q6 | Do the regulation groups stay? | **Yes, as a column for reading**; they decide nothing |
| Q7 | Are 25.302 failure rows fixed in the program or entered per project? | **Left to #459's note.** This note guarantees only the row's shape (G-90.11) |

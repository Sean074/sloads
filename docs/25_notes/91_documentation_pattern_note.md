# Documentation on the ssize and sprelim pattern (design note 91; #414)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: AGREED 2026-12-31** by the owner, in chat: the decisions of §3 and Q1 to Q5 (§6), with
the method map placed at the front of the theory manual (Q2, D-91.5).

**Scope.** How sloads states what it does not cover, which source each method rests on, what its
evidence shows and where it departs from its source. Four steps: (a) this note; (b) a generated
limitations register and a generated method map, before the review of #501, which uses both;
(c) a generated scorecard and a guard on the approved corrections; (d) the theory chapters and the
guide on one shape. **Out:** any change to a calculated or delivered number; merging the standard
documents into one specification; the P1 clauses that wait on sstandards (P-SL2, P-SL3).

## 1. What was read

Read 2026-12-31 at the commit given. ssize and sprelim are the newest and are the basis (owner).

| Project | Commit | What its documentation does that sloads does not |
|---|---|---|
| ssize | `c72d1ee` | `LIMITATIONS.md` written from `30_future/limitations.yaml`: each entry is an open issue with its effect, *closed when* and *stated in*. `METHODS.md` written from the code: function, what its description cites, the chapter section that explains it, the tests that call it. Every chapter has six sections. Worked examples are `check` blocks a test runs. `SCORECARD.md` is generated |
| sprelim | `dc1db6f` | The same, and `DEPARTURES.md`: every place the tool is not its source, held to the code by a test both ways. A guide page *When the tool stops*. A scorecard that grades each row by how independent its reference is |
| sbeam | `2c79f18` | A deviation register against its reference programs under one rule: a known difference that is not in the register is a defect |
| sconfig | `d47582d` | A generated input guide and a scan of where each deck field is read |
| sgear | `a510528` | A generated validation report and a verification record archived per tag |
| smodal | `a505ba6` | Flat `docs/`, written before P1. Nothing to adopt |

## 2. The pattern, and sloads against it

| Pattern | Where it is from | sloads today |
|---|---|---|
| Limits are one register; each is an issue; the page is generated | ssize `scripts/limitations.py`, `check_issues.py` | Spread over `20_theory/04_scope_and_applicability.md`, chapter sections, the Part 25 gap analysis and the report's methods statement. No test ties them to the issues |
| The method map is collected from the code | ssize `ssize/methods.py`; sprelim the same | `20_theory/00_theory_sources.md` is written by hand. No chapter names the function it explains |
| A chapter is Scope, Method, Assumptions and limitations, Worked example, Validation, Sources | ssize and sprelim, every chapter | Mixed. Chapter 9 has eleven numbered sections and a moved gate record |
| A worked example in a chapter is run by a test | ssize `check` blocks | Worked examples are prose; P1 rule 7 asks that quoted output be checked |
| A short generated scorecard: what runs, per airplane, per validation layer | ssize, sprelim `scripts/scorecard.py` | `VALIDATION.md` is generated, per module, and long. Nothing says in one page what runs end to end |
| Departures from the source are a register a test holds to the code | sprelim `DEPARTURES.md`; sbeam's register rule | `02_approved_corrections.md` is by hand; no test checks that the code and the file name the same corrections |
| A guide page on every way the tool refuses | sprelim `07_when_it_stops.md` | `C_troubleshooting.md`, written before the rule 9 sweep of #477 |

## 3. Decisions

| # | Decision | Reason |
|---|---|---|
| D-91.1 | **One limitations register**, `docs/30_future/limitations.yaml`. An entry has a key, an issue number, a kind, a title, the effect on a delivered result, *closed when*, and the pages that state it. It leaves the file in the commit that closes its issue | ssize's shape. P1 rule 5: a limit that is not an issue is not tracked |
| D-91.2 | **`docs/60_guide/LIMITATIONS.md` is generated from it** by `scripts/limitations.py`. A guard fails when the page is stale, when an entry has no issue, or when a page named by an entry does not carry that issue's number | A reader of the package finds every limit in one place; the review of #501 checks outputs against it |
| D-91.3 | **A limitation is a case, effect or check sloads does not deliver, that a user of the loads must know.** An assumption of a method is not one: it stays in its chapter. Kinds: regulation coverage; method; validation; tool and documentation | ssize's split. It keeps the register short enough to be read |
| D-91.4 | **The open and parked issues are the first entries.** Each open `band:B15` and `band:B16` issue that is a missing case, and each parked item of `02_parked.md` with an effect on a delivered load, becomes an entry. `backlog_issues.py check` is extended to hold the register to the issue states | The issues already exist. No new id series (rule 5) |
| D-91.5 | **`docs/20_theory/METHODS.md` is generated** by `scripts/methods.py`: one row per method with its function, the citations in its own description, the chapter section that names it on a `Code:` line, and the number of tests that call it. In the book it is the page after the introduction, which points to it | ssize's shape. The table is easy to read and belongs at the front of the theory manual (owner, Q2). It is the checklist of the technical slice of #501 and a structural guard for rule 8 |
| D-91.6 | **A method is each registered module's calculation entry and each function a list in `sloads/methods.py` names.** The list starts from the functions `PROGRAM_SPEC.md` names as owners | sloads has far more public functions than ssize; collecting all of them would bury the methods |
| D-91.7 | **The method gate reports before it blocks.** Step (b) lands the map and a test that fails on a stale file. Rows with no citation, no `Code:` line or no test are listed in the map and filed as one collector issue. The gate that requires all three lands with step (d) | Today no chapter has a `Code:` line, so a blocking gate could only pass by being empty |
| D-91.8 | **`docs/60_guide/SCORECARD.md` is generated** by `scripts/scorecard.py`: for each example, what runs from the project file to the solved deck, the number of delivered cases, the deck's equilibrium residual and the oracle counts. Each validation layer is named by P1 rule 2's own terms: independent source, physics closure, consistency only | ssize and sprelim. sprelim's grading shows the reader how far a row is a test |
| D-91.9 | **A guard holds `02_approved_corrections.md` to the code both ways**: every correction the file registers is cited where the code departs, and every departure the code cites is registered. The file's text stays as it is | sprelim's test and sbeam's rule. SL-3 already requires the entry; nothing checks it |
| D-91.10 | **Every theory chapter takes the six sections**, and each method section opens with its `Code:` line. Gate records and history leave the chapters for `90_record` (P1 §3.3). Worked examples become blocks a test runs | ssize and sprelim. Done after the review's fixes, so each chapter is rewritten once |
| D-91.11 | **`C_troubleshooting.md` becomes *When sloads stops***, organised by what the user does next, after #477's sweep | sprelim. The sweep decides which refusals exist |
| D-91.12 | **Not adopted:** one `SPECIFICATION.md`; an `explain` command; sprelim's headline and tunnel records; sconfig's field-usage scan | The first is a separate question, not part of #414. The others have no named consumer in sloads (rule 10) |

## 4. Order and tier

| Step | Holds | Tier | When |
|---|---|---|---|
| (a) | This note | — | Now |
| (b) | D-91.1 to D-91.7 | M | Before #501 |
| (c) | D-91.8, D-91.9 | M | After the review's fixes |
| (d) | D-91.10, D-91.11 | M | After (c); #479's page conversion with it |

Each step closes as its own issue under #414, which stays open as the parent until (d).

## 5. Gates

| Gate | Check | Expected |
|---|---|---|
| G-91.1 | `LIMITATIONS.md` is current; every entry's issue is open; every page an entry names carries its issue number | Guard test green; `backlog_issues.py check` exit 0 |
| G-91.2 | Every open issue labelled as a missing case has an entry, and no entry's issue is closed | Exit 0 |
| G-91.3 | `METHODS.md` is current and lists every registered module | 23 modules, the count `cli.py --list` prints today |
| G-91.4 | The collector issue lists every method row without a citation, a `Code:` line or a test | Filed in the session that lands step (b) |
| G-91.5 | `SCORECARD.md` is current and has a row for each of the five examples | Guard test green |
| G-91.6 | The corrections guard fails when an entry is removed from the file or a citation from the code | Shown by a test that does each |
| G-91.7 | Every chapter has the six sections in order and every method of the map has a `Code:` line | Guard test green after step (d) |
| G-91.8 | No calculated or delivered number changes in any step | The frozen baselines and digests are unchanged |

## 6. Questions

Ruled by the owner, 2026-12-31.

| # | Question | Ruling |
|---|---|---|
| Q1 | Does the printed report carry the limitations register too, or only the guide page? | Guide page in step (b). The report keeps its methods statement; the review's output slice says whether a delivered file leaves a limit unstated, and a fix follows that finding |
| Q2 | What becomes of `00_theory_sources.md` once the method map exists? | Its per-module citation table is replaced by the map, which sits at the front of the theory manual, after the introduction (D-91.5). Its base-method uncertainty section stays, by hand |
| Q3 | Is D-91.3's line right: a missing case is a limitation, a method's assumption is not? | Yes |
| Q4 | Does `VALIDATION.md` stay as the long generated record under the scorecard? | Yes. The scorecard is the page a reader starts from |
| Q5 | Are steps (b), (c) and (d) separate issues under #414, or one issue closed at (d)? | Separate, so each closes in its own session (P1 §3.1) |

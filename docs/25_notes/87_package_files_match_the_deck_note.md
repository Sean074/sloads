# The package's case index and load files match the deck (design note 87; #482)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: SHIPPED 2026-12-26** (#482, reviewed independently against §4; G-87.5 has one
exception, `ga6_normal`'s `gear_loads.csv`, recorded on the issue). AGREED 2026-12-26. The owner ruled R-1 to R-3 (§2) and Q1 to Q3 (§5) in session the
same day it was PROPOSED.

**Scope.** The deck is built on the project as entered. The report package, its data files
included, is built on the oracle reduction (`field_registry.reduce_to_oracle_inputs`, note 44
OR-43), which resets every field the FAR 23 programs did not read. So one case id can name two
different cases, some deck cases are in no index, and some cases carry two sets of loads. This
note gives engine cases ids that do not depend on the basis, and builds the package's load and
index files on the project as entered.

Out of scope:
- the printed report, its figures and its appendix tables: still the reduction (R-3, its own issue);
- any new load case, and any change to a load the deck delivers;
- the regulation coverage matrix (#412).

Conventions: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md) §3 (every load LIMIT, factor
stated and not applied), §4 (one id per physical condition, banded minters). No equation is
added, so there is no source to cite.

## 1. What was measured (2026-12-26, at `e349894f`)

Assembled deck subcases against the package's case index, and applied-load rows against the
same rows built on the project as entered:

| Fixture | Basis | Deck subcases | Not in the index | Index names another case | Same id and case, different loads |
|---|---|---|---|---|---|
| `atr42_300` | Part 25 | 93 | 26 | 6 | 20 cases |
| `concept_regional_jet` | Part 25 | 74 | 13 | 6 | 7 cases |
| `baron_58` | Part 23 | 63 | 9 | 0 | 4 cases |
| `concept_heavy` | Part 23 | 8 | 0 | 0 | 0 |
| `ga6_normal` | Part 23 | 50 | 0 | 0 | 0 |

Over all minted ids, not only the assembled deck's, nine ids (`EM-10` to `EM-18`) name a
different case on each of the two Part 25 fixtures.

Each load difference has one cause, found by restoring the dropped fields one group at a time:

| Field the reduction resets | Cases it moves | Largest change, as a fraction of the case's peak |
|---|---|---|
| `engines[].feather_travel_time_s` | ATR and Baron `VT-31`, `-32`, `-34`, `-35` (one engine out); ATR `HT-25`, `-26`, `-28`, `-29` | Mz 32 % on the ATR, 13 % on the Baron |
| `engines[].rotors` | `EM-05`, `EM-06`, both Part 25 fixtures | 15 % on the ATR, 100 % on the jet |
| `geometry.surfaces[].sob_y_in` | ATR `W-01` to `W-10` | 2.5 % |
| `speeds.vd_basis` | jet `W-06`, `F-02`, `F-03`, `HT-02`, `HT-05` | 92 % (`F-02` Fx) |

`HT-25` to `HT-29` are attributed to the `engines[]` record as a whole, not to the one field.
The missing cases come from `aero_coeffs.power_cases` (the power-on twins) and the basis.

**Assumptions that stop holding:** "the document and its data files are one projection"
(OR-43, `package_data`'s "one generation path"); "a named file is the same set as the appendix
that cites it" (`Table.data_file`, G-OR-136); "engine cases are numbered engine by engine".

**Prototype.** With the index built on the project as entered, every deck subcase on all five
fixtures is in it and names the deck's condition: 0 missing, 0 different.

## 2. Rulings

| # | Ruling (owner, 2026-12-26) |
|---|---|
| **R-1** | An engine case id means the same case on either basis. |
| **R-2** | The case index and applied-load files are built on the project as entered, like the deck. |
| **R-3** | The printed report stays on the FAR 23 inputs for now. Building it on the project as entered is a separate issue. |

## 3. Decisions

| # | Decision | Rationale |
|---|---|---|
| **D-87.1** | **Part 25 engine cases mint from their own band, `EM-50` to `EM-99`.** The Part 23 set mints `EM-01` to `EM-49`, engine by engine, as it does on the Part 23 basis today. `BAND_LAST` gains the row, so a full band is refused by name. | The power-on twins are banded the same way (`HT-80`, `F-50`). Four turboprops need 36 and 24 ids, so both bands hold them. |
| **D-87.2** | **Only the id moves.** The order of the engine conditions, and the per-engine slices that rely on it, stay as they are. | `balance/engine_cases.py` and `oracle_sections.py` count conditions per engine. |
| **D-87.3** | **Deck numbers follow the id.** On the two Part 25 fixtures the second engine's Part 23 cases become `EM-10` to `EM-18` and the Part 25 cases `EM-50` to `EM-61`, so subcases move with them (`EM-50` is 550 and 5550). Loads do not move. | `subcase_id` is a function of the id (M4-2). An already exported Part 25 deck keeps its old numbers: the fragment says so. |
| **D-87.4** | **The document carries two projects, the reduction and the project as entered.** Pages read the first; the files of D-87.5 read the second. | One owner for the choice, in `package_data`, not a second reducer. |
| **D-87.5** | **On the project as entered:** `case_index.csv`, the six `*_applied_loads.csv`, `vn_conditions.csv`, `gear_loads.csv`, `safety_factors.csv` and `load_cases/<module>.csv` (Q1). **On the reduction:** the figure files and appendix-table files, which are the printed page's own numbers. | Each file in the first group carries case ids or loads a reader joins to the deck. |
| **D-87.6** | **Every data file states which project it was built on**, and the certification basis of that project. The advice to set Part 25 is printed only when it is not set. | The issue's second acceptance item. A stray file must explain itself (G-OR-15). |
| **D-87.7** | **Appendices A to F say, in one fixed sentence, that the named file is built on the project as entered, may hold more cases and different loads, and is the one to use with the deck.** No second file of the appendix's rows is written. | Two files with the same ids and different loads would repeat the defect. The sentence is fixed because the report may not read a field outside the reduction (G-OR-6). |
| **D-87.8** | **The control table's basis row (note 80 Q9) is reworded:** the Part 25 rows are in the exported deck and the package's data files, not in the printed report. | The third acceptance item; today it says "or its data files". |
| **D-87.9** | **Files of the first group carry a second fingerprint, over the project as entered** (Q2). | Two projects with the same report fingerprint can now have different load files. |
| **D-87.10** | **No schema change.** `selected_case_ids` holds SELECT ids only, so no stored engine id is reassigned. | `io.py:968-999`. |

This note amends OR-43 and G-OR-136 of note 44 (data files only) and D-80.7 and Q9 of note 80
(where the Part 25 rows are). Those notes are frozen; this one is the authority for the change.

## 4. Gates

| Gate | Statement | Expected |
|---|---|---|
| **G-87.1** | **Deck to index, row by row.** On every shipped fixture, each subcase read from the written deck text is in the packaged `case_index.csv` with the same id, condition and FAR paragraph. | 93, 74, 63, 8 and 50 subcases; 0 missing, 0 different. Before: §1's table. |
| **G-87.2** | **Applied files to index and deck.** Every applied-load row's id is in the index, and each file equals the one built directly on the project as entered. | 0 differences. Before: 20, 7 and 4 cases differ. |
| **G-87.3** | **Basis independence (class).** Each fixture with engines is run on both bases in memory: every engine id present in both names the same condition, engine and paragraph. | 0 different. Before: 9 on each Part 25 fixture. |
| **G-87.4** | **Loads unmoved.** For each engine case, matched by condition and engine, the deck's loads equal the parent commit's; only the ids and subcase numbers differ. | Exact. Every other family's cards are byte-identical. |
| **G-87.5** | **GA unchanged.** `ga6_normal` and `concept_heavy`: package data identical to the parent commit but for the header lines of D-87.6 and D-87.9. Every Appendix A oracle is green. | 0 data rows differ. |
| **G-87.6** | **The report is unmoved by fields it cannot see (G-OR-6)**, but for the list of files in the package, which states what the package holds. | Pages identical. |
| **G-87.7** | **Headers.** Each data file names its project and basis; on `atr42_300` none says "No Part 25 rule is applied" in the first group, and none advises setting Part 25. | Text gate over every file of all five packages. |
| **G-87.8** | **Sensitivity.** Pointing the index back at the reduction, or minting engine ids in one sequence, fails G-87.1 or G-87.3. | Both fail. |

G-87.1 reads the deck text rather than the objects it was written from, so the index is scored
against the delivered file.

## 5. Questions

| # | Question | Recommendation |
|---|---|---|
| **Q1** — ruled **yes, all** | **Do the V-n, gear, safety-factor and per-module files move too?** #482 names only the index and the applied files. | **Yes, all of D-87.5's first group.** They carry the same ids. Leaving `load_cases/engine.csv` behind would keep the defect in the next file along. |
| **Q2** — ruled **yes** | **A second fingerprint in those files?** | **Yes (D-87.9).** The report's own fingerprint is unchanged, so no stored report reads as stale. |
| **Q3** — ruled **`EM-50`** | **`EM-50` upward for Part 25, or straight after the last Part 23 case (`EM-19` on a twin)?** | **`EM-50`.** With numbers straight after, the same Part 25 case would have a different id on a twin and on a four-engine airplane, and a Part 23 case added later would move every one of them. |

## 6. Work order

One tier L step on `dev/v0.13.0`: ids first, then the package files, the header and report
wording, `CONVENTIONS.md` §4 and `ORACLE_REPORT.md`, with an independent review against §4
before it closes.

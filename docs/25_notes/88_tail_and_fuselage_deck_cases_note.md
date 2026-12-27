# The critical tail and fuselage conditions reach the LRA deck (design note 88; #490)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: SHIPPED 2026-12-27** (#490); AGREED 2026-12-27. The owner ruled Q1 to Q3 (§7) in session the same day it was
PROPOSED.

**Origin.** ssize's request `docs/requests/sloads_tail_fuselage_conditions.md` (ssize `176620a`):
it sizes on the deck's cases and nothing else, and the deck holds no symmetric horizontal-tail
manoeuvre or gust case.

**Scope.** The balanced case set gains SELECT's symmetric horizontal-tail conditions and its
fuselage conditions, so every reader of that set (balanced deck, LRA deck, case index, applied
files) gains them together. A critical condition whose loading the weight items cannot produce
gets a stated substitute. CONDITIONS NOT ASSEMBLED is made true.

Out of scope: SELECT's search and its loads; flaps-down wing loads (#163); per-station ground
loads on the body (#31); the inertia in 23.423(b) (#487); 23.499, engine-mount and reflected
side-load items of the list, whose reasons stand.

Conventions: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md) §1 (axes, signs), §3 (loads LIMIT).

## 1. Assumptions that stop holding

| Today | After |
|---|---|
| "The symmetric h-tail conditions are already in every balanced case, as the trim tail load" (`BALANCED_HTAIL_CONDITIONS`, `SKIP_REASONS["htail-symmetric"]`, the package docstring) | False for manoeuvre and gust: their load is trim **plus** an increment no wing case carries. All three texts go |
| A fuselage condition is "not one of the balanced families" | It is a V-n point, so it is the plain symmetric case at that point |
| Only a handed tail condition is a case, so every `HT` case has an L and an R | A symmetric `HT` case has no hand and is emitted once |
| A condition on an underivable loading is dropped | It is replaced by the worst derivable one, under its own id |

## 2. Theory

No new equation. The tail load is SELECT's (23.421, 23.423, 23.425), spread by `tail_span`. It
**replaces** the trim tail load and the rigid-body closure reacts the difference, as 23.427(a)
already does (decision D-R8). A manoeuvre or gust case is not in trim, so its pre-closure `Fz` and
`My` are the motion and not an error; the 1 % residual acceptance does not apply to it.

## 3. Measured (prototype at `aacde8e2`; not in the tree)

Every symmetric tail condition on a derivable loading assembles with today's code and carries
SELECT's total tail load. Limit loads:

**Aft-body bending**, at 0.75 MAC behind the CG, 1,000 lb-in (up-load bending / down-load bending):

| Project | Deck today | New cases | Governing new case, up / down |
|---|---|---|---|
| `ga6_normal` | 31 / −125 | **96** / **−142** | unchecked up / unchecked down |
| `baron_58` | 10 / −339 (landing) | **172** / −239 | unchecked up / gust down |
| `cessna_210` | 7 / −205 | **136** / **−234** | unchecked up / unchecked down |
| `atr42_300` | 478 / −4,996 (landing) | **951** / −2,810 | gust up / balancing down |
| `concept_regional_jet` | 1,541 / −6,954 (landing) | 543 / −5,479 | already covered |

**Pitching moment, unchecked manoeuvre.** Closure `My` against SELECT's own "Unbalanced moment
about CG": 0.973 to 1.009 over the five projects (ten conditions, power off).

**Fuselage conditions against today's cases** (same V-n point, flight cases only):

| | ga6 | Baron | C210 | ATR | Jet |
|---|---|---|---|---|---|
| MAX DOWN LOAD ON WING | `PMAA` | none | `PMAA` | none | `PMAA` |
| AFT DOWN BENDING | none | not derivable | none | none | `PMAA` |
| AFT UP BENDING | none | none | none | none | none |
| GREATEST NZ | `PNZ` | not derivable | `PNZ` | `PNZ` | `PNZ` |

**`baron_58`.** Its `fwd regardless` loading cannot be built from the weight items. Searching the
derivable loadings only, SELECT's own search gives (lb, or Nz):

| Condition | Critical, not derivable | Worst derivable | Short by |
|---|---|---|---|
| UNCHECKED MAN DN | −4,579 | −4,464 (`mzfw aft`) | 2.5 % |
| GUST DN RETRACTED | −2,309 | −2,302 (`fwd gross`) | 0.3 % |
| BAL DN RETRACTED | −800 | −612 (`mzfw aft`) | 24 %, and far below the two above |
| wing PNZ | Nz 4.343 | 4.204 | 3.2 % |
| wing NNZ | Nz −2.345 | none: SELECT names no separate NNZ on the derivable loadings | — |
| fuselage GREATEST NZ | Nz 4.343 | 4.205 | 3.2 % |

## 4. Decisions

| ID | Decision | Why |
|---|---|---|
| D-88.1 | Every flaps-retracted symmetric h-tail condition of SELECT is a balanced case: balancing, unchecked, checked and gust, up and down, with the power-on twins. SELECT's load replaces the trim load | §2. The means exist and are gated |
| D-88.2 | A symmetric tail case has no hand and is emitted once | Handedness is measured (decision L-6) |
| D-88.3 | A fuselage condition is the plain symmetric case at its V-n point, trim tail load included | That is how Ch 9 selects it |
| D-88.4 | If an assembled symmetric **wing** case sits at the same V-n point, the fuselage condition is not assembled again: the deck names that case and gives both tail loads. V-n case numbers are compared with flight cases only; LANDLOAD numbers are a different table | Same case twice adds nothing. The prototype matched an ATR landing by number alone |
| D-88.5 | A wing, tail or fuselage condition on an underivable loading gets a substitute: SELECT's own search over the derivable loadings. The deck, the index and the report state both loads, both loadings and the difference | A real loading, and it is close (§3) |
| D-88.6 | A substitute has its own id band, never the critical condition's id: `HT-60` to `HT-79`, `F-30` to `F-49` and `W-30` to `W-39`, power-on twins in the upper half. The tab band becomes `HT-50` to `HT-59`, the hand-authored wing band `W-20` to `W-29` | An id names one case (note 87 R-1) |
| D-88.7 | Flaps-extended tail conditions are not assembled. Their reason is stated: there is no flaps-down wing load to put with them (#163), with each one's tail load | A clean-wing load on a flaps-down case is a guess (rule 9). On the C210, the one project with them, the retracted cases exceed each: gust −1,820 against −982 lb down, +1,535 against +207 up |
| D-88.8 | New cases follow the existing flight cases, so no existing case's id, loads or subcase number moves | Decks already delivered stay comparable |

## 5. Gates

| Gate | Expected |
|---|---|
| **G-88.1** the applied tail load of each new `HT` case, summed from the deck's cards | SELECT's total tail load, ±0.1 %; every fixture that exports the deck, and the C210 |
| **G-88.2** closure `My` against SELECT's unbalanced moment, unchecked conditions | Ratio 0.97 to 1.01. Independent: SELECT finds it from the elevator increment and arm, the closure from the assembled loads |
| **G-88.3** every new case in sbeam SOL 101 | Free-free equilibrium to the deck's existing tolerance |
| **G-88.4** every SELECT tail and fuselage condition | A deck case, a named covering case, a substitute, or an item of the list with a reason that is true; none silent |
| **G-88.5** existing cases | Imperial digests: every existing case byte-identical |
| **G-88.6** a mapped fuselage condition | Assembled anyway in the test, its loads equal the covering case's |
| **G-88.7** `baron_58` | Substitutes as §3; a project whose loadings are all derivable has none |
| **G-88.8** ssize's checks 1 to 3 | Net tail load reaches each SELECT load less the tail's inertia at that case's load factor |
| **G-88.9** note 87's gates | Every new subcase is in the packaged index and load files as the same case |
| **G-88.10** sensitivity | Applying the trim load in place of SELECT's fails G-88.1 and G-88.2 |

## 6. Known limits, to be stated in the deck

- The checked manoeuvre's load uses the rod inertia ([MCMASTER-1996] p. 75), the closure the case's
  own. The pitch acceleration in the case therefore differs from the rule's `39 n (n−1.5)/V` by the
  ratio of the two (about 2 on the ATR). #487 closes it.
- A balancing condition's SELECT load differs from the V-n point's trim load at the same point
  (ga6 −613 against −682 lb, ATR −3,406 against −3,919). The case carries SELECT's; the closure takes
  the difference, at most 1.8 % of `n·W` and 2.7 % of `n·W·MAC` on the five projects.

## 7. Questions, ruled by the owner 2026-12-27

- **Q1** The Baron: a substitute (D-88.5), or a deck that says it has no such tail case?
  **Ruled:** the substitute, 2.5 % short and stated.
- **Q2** The same drop takes the Baron's wing PNZ and NNZ. Extend D-88.5 to the wing?
  **Ruled:** yes, one rule for one cause (P1 rule 4). PNZ gets a substitute, NNZ an item in the
  list; ids `W-30` to `W-39`, from the hand-authored band.
- **Q3** Fuselage conditions mapped where identical (D-88.4), or always their own case?
  **Ruled:** mapped.

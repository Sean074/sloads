# The run-case register: a run id for every case, a release id for the selected ones, and the assessment tool (design note 92; #531)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: AGREED 2026-12-31** by the owner, in chat: the requirements, the rulings on Q1 to Q10
(§7), the removal of the typed V-n position with the four entered values (D-92.7), an older file
updated on opening with each dropped value named (D-92.7), the four steps (§5), and the field
lists of the families other than flight verified at step (b) (§4). **Ruled at build, 2026-12-31,
by the owner: no new run id.** `data/vn_conditions.csv` already lists every balanced flight
condition with the release ids that picked it, which this note had missed. The id is a key in a
data base: it must be unique, and a delivered CSV must answer it with what defines the case. So
the existing V-n case number is the run id, the case index states it for each case taken from a
flight condition, and the V-n file names the mass case. D-92.1 to D-92.6, §4, step (b) and gates
G-92.1, G-92.2 and G-92.4 are superseded by `CONVENTIONS.md` §4; D-92.7 to D-92.12, steps (c) and
(d) and the other gates stand, with assessment ids in the `ASM` band: `ASM-01` on by position in the set, the form every case id has, with the user's name as the case's label (D-92.10's `ASM_<name>` form, settled at build). **SHIPPED 2026-12-31:** step (a) #533, step (c) #534, step (d) #535.

**Scope.** Every case sloads runs has a unique, readable run id, and every run case is listed in a
delivered file. A case SELECT picks also carries its release id, which names exactly one run. The
values a user could type onto a wing case are removed. A command-line tool runs cases a user
defines, for assessment, outside the released set.

Out of scope: any change to SELECT's criteria or to which cases are released; a down-select on
shear and bending; a down-select for the landing gear (its criteria differ; a later item); control
surface and flap cases beyond giving them run ids; ground assessment cases (flight first, Q8);
named payload cases and fuel states (Q2); fuel density and volume, which the distributed mass needs
to place part-full fuel correctly and which stay with #488 (Q4); a GUI page for the tool (Q6); the
fatigue case set itself (the tool's input format is its only provision).

Conventions: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md) §4 (case identity), §3 (loads LIMIT,
SL-1). This note amends §4. No equation is added: §2.

## 1. Assumptions that stop holding

| Today | After |
|---|---|
| An id is minted only for a released condition; a flight point is known by its position in the V-n matrix (`VnPoint.case`), which moves when the envelope, the CG cases or the altitudes change | Every run has a run id built from what defines it; the matrix position stays internal |
| The points SELECT searched and rejected are listed in no delivered file | `run_cases.csv` lists every run, with the release ids that picked it |
| One release id may be computed at two conditions: a wing case's entered `nz`, `nx`, `cl`, `v_eas_kt` move the wing files and not the deck (#527) | The four fields do not exist. A release id names one run id, and every file and the deck compute it there |
| A project with no flight-loads inputs can run the wing on typed `nz` and `nx` | It cannot (Q9). A wing case is a name and needs a V-n point |
| A condition of the user's own is run by overriding a released wing case | It is an assessment case, with its own id band and its own output |
| `WingLoadCase.case`, an entered V-n matrix position, selects a point by number | Removed with the other four: a position is not an input |

What holds: release ids, deck subcase numbers, SELECT's searches, the mass states (`weight.cg_cases`
and their loadings), and every delivered load of the five examples.

## 2. Sources

No physics is added. The assessment tool balances a point with the function the envelope uses
(`flight_envelope._balance`, FLTLOADS.BAS subroutine 3900, [MCMASTER-1996] Appendix C) and
distributes it with the chain the released cases use. SELECT's searches are unchanged
([MCMASTER-1996] Ch 9).

## 3. Decisions

| No. | Decision |
|---|---|
| D-92.1 | **A run is a condition of the airplane, not of a component.** One balanced flight point loads the wing, the tails and the fuselage, so they share its run id. The release id stays per component. |
| D-92.2 | **A run id is built from the run's own fields** (§4), never from a counter, so adding or removing other cases does not change it. It is upper case, fields joined by `_`, in a fixed order per family. |
| D-92.3 | **One owner** mints run ids (`sloads/case_ids.py`) and one table maps each field code to its meaning. A field value with no code is refused by name (P1 rule 9). |
| D-92.4 | **`CaseRef` gains `run_id`.** Every released case states the run it was computed at. The case index gains a `Run id` column. |
| D-92.5 | **`data/run_cases.csv`** is a delivered file: one row per run, with its id, its fields, speed, load factor, and the release ids that picked it (blank for most). The GUI shows the same table on the Flight Envelope page. |
| D-92.6 | **The decoder is in the report** and in the package manifest: one table per field, code against meaning; for a mass state, its weight, CG and loading. |
| D-92.7 | **`nz`, `nx`, `cl`, `v_eas_kt` and `case` leave `wing_mass.cases[]`**, in the schema, the GUI and the field registry. A migration hop drops them from an older file and names each dropped value in a migration note (D-82.8), so the file still opens and says what it lost. `unbal_moment`, `cg` and `name` stay. #527's statement machinery is removed with them: nothing can differ. |
| D-92.8 | **The assessment tool** is `sloads assess <project> <case-set> -o <folder>`. It reads a case-set file, runs each case through the balance and the component load chain, and writes the balanced summary, the component load files and an LRA deck headed *assessment, not released*. |
| D-92.9 | **An assessment case states:** `name`; `manoeuvre`, either a flight condition of the register or `STEADY`; `v_eas_kt`; `altitude_ft`; `nz` (required for `STEADY`); `config`; `power`; `mass_state`, the name of one of the project's weight/CG cases. Nothing is defaulted. |
| D-92.10 | **Assessment ids are `ASM_<name>`**, a band no release id and no SELECT search can reach. An assessment case never enters the released deck, the case index or `run_cases.csv`. |
| D-92.11 | **The case set is a file of its own** (JSON, a list of cases), not a slice of the project, so a fatigue spectrum is later one more case-set file. |
| D-92.12 | **SELECT's criteria do not change** (Q6). What changes is that its input set and its picks are both delivered. The down-select is shown for the wing first, then the tails and fuselage SELECT already searches; gear later; never control surfaces or flaps (Q5). |

## 4. The run id

| Family | Fields, in order | Example |
|---|---|---|
| Flight | `FLT`, manoeuvre, power, configuration, mass state, altitude | `FLT_MAN-A_OFF_CRUISE_AFTGROSS_12000` |
| Tail manoeuvre | `TAIL`, load type, then the flight fields of the point it starts from | `TAIL_UNCHK-DN_MAN-A_OFF_CRUISE_AFTGROSS_12000` |
| Engine mount | `ENG`, engine, load type, sign case | `ENG_1_TO-TORQUE_P` |
| Engine out | `OEI`, failed engine, load type, mass state, altitude | `OEI_1_VC_AFTGROSS_12000` |
| Ground | `GND`, load type, mass state, then the condition's own parameter | `GND_LEVEL3_FWDMAXLDG_S10` |
| Control surface, flap | the host family's form, with the surface's load type | `FLT_FLAP-2G_OFF_LANDING_AFTGROSS_0` |
| Assessment | `ASM`, the user's name | `ASM_CRUISE-1G` |

- **Manoeuvre** is the flight condition (`MAN A`, `GUST +C`; 49 on `atr42_300`), coded by replacing
  each space and symbol by rule. **Power** is `OFF` or `ON` (today a `-P` suffix). **Mass state**
  is the weight/CG case name with spaces removed. **Altitude** is feet, as an integer.
- **Load type** is the key of the load type register (design note 90), coded the same way. A ground
  condition's own parameter is what tells two instances of one load type apart (sink speed, wheel).
- The flight form is verified: its five fields are unique for every V-n point of all five examples
  (20 to 1,032 points). The field lists of the other families are verified against their modules
  at step (b), and the table above is amended in place if a family needs another field.

## 5. Steps

| Step | Ships | Moves a delivered load? |
|---|---|---|
| (a) | Flight run ids; `CaseRef.run_id`; `run_cases.csv`; the `Run id` column; the decoder tables | No |
| (b) | Run ids for the tail manoeuvre, engine, engine-out, ground, control surface and flap families | No |
| (c) | D-92.7: the entered wing case values removed, schema bump and migration hop | No (no shipped example enters one since #527) |
| (d) | The assessment tool, flight cases | No (separate output) |

Each step closes on its own. Step (a) is tier L with this note; the independent review of P1 §8.2
is taken after step (d), against §6.

## 6. Gates

| Gate | Expected |
|---|---|
| G-92.1 | Every run of the five examples has a run id; none is duplicated; each id parses back to its fields |
| G-92.2 | Adding a CG case or an altitude to `ga6_normal` leaves the run id of every existing point unchanged |
| G-92.3 | Release ids, deck subcase numbers and the frozen Imperial baseline's load channels are unchanged by steps (a) to (c); the channels that gain a column or a header line are named in the step |
| G-92.4 | Every released case's `run_id` is in `run_cases.csv`, and that row lists the release id back |
| G-92.5 | A file written before step (c) with an entered wing case value opens, and a migration note names the value dropped; a shipped example raises none |
| G-92.6 | **The tool runs the released chain.** An assessment case that restates a released wing case's run (same manoeuvre, speed, altitude, load factor, configuration, mass state) gives that case's wing root shear, bending and torsion and its deck cards to 1e-9 relative |
| G-92.7 | **Independent closure at a real condition.** `STEADY`, `nz` = 1, at cruise speed on `ga6_normal` and `atr42_300`: wing lift plus tail load equals the weight within the deck's residual ceiling (2.5 % of n·W), scored from the delivered files and not from the tool's own summary |
| G-92.8 | An assessment case that names an unknown mass state, manoeuvre or configuration, or omits a field, is refused by the field's name |

## 7. Questions, ruled in place (owner, 2026-12-31)

| Q | Ruling |
|---|---|
| Q1 | Run ids are readable; the decoder is added to the report |
| Q2 | Run ids are needed for every case, all families. Mass states stay as they are: no payload case, no fuel state, no mass id of the tool's own; an assessment case names an existing mass state |
| Q3 | Fuel aboard is what a mass state's loading already states (a fraction of each tank row); nothing new |
| Q4 | Density and volume would be needed to get the distributed mass correct; for the future (#488) |
| Q5 | The down-select starts with the wing and extends to the other components, not to control surfaces and flaps. The criteria differ for the landing gear |
| Q6 | SELECT's criteria are unchanged in this item |
| Q7 | An assessment case states a manoeuvre type: an existing flight condition, or a steady load factor |
| Q8 | Flight assessment cases first; ground in the future |
| Q9 | A project with no flight-loads inputs no longer runs the wing on typed factors (option A) |
| Q10 | The tool writes an LRA deck of its own, and is command line only for now |

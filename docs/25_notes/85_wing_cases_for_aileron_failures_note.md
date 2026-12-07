# Wing cases for the aileron failure states: 1 g level flight, hardover, recovery and float, each at its 25.302 factor (design note 85; #462)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: PROPOSED 2026-12-07 — no code. Q1 to Q6 ruled by the owner in session, 2026-12-07 and 2026-12-08.** Drafted in session from the owner's ruling of the
same day (note 84 D-84.16): the wing chain gains the cases the aileron failure states need,
"and need the right SF". Built after notes 83 and 84, #14 and #440.

**Scope.** The aileron loads release (note 84) pairs every aileron case with a wing case. For
four states the airplane release has none, and Sample C cites a rolling case as a marked
substitute. Two of the aileron failure states also load the wing in a way no released case
does: a hardover of one aileron, and the recovery from it. This note adds those wing cases on
the Part 25 basis for a powered control system, and gives each the factor of safety of the
failure state it belongs to, in place of the default 1.5.

Out of scope:
- the aileron's own loads, the blowdown angle, the failure register and the factors' owner
  (note 83); the release document and the `AIL` ids (note 84);
- any time history: each case is a static state (D-85.5, Q4);
- the same cases for elevator, rudder and spoiler failures (their own reviews);
- one actuator lost, disconnect, force fight and the hardover onto the stop at VA: they need
  no new wing case (note 84 D-84.16);
- any project that does not specify a powered control system (G-85.1).

Conventions: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md) §1 (axes; a rolling
residual the airplane is not meant to balance is reported, never gated), §3 (LIMIT, the factor
stated per case; the governing safety-factor table is the authority for every factor), §4
(fixed slots, bands), §7.1 (the opposite hand is a suffix `L`/`R`, derived by reflection).

**Sources** (in `theory_sources.md` at closure): 14 CFR 25.302(c)(1), (c)(2) and both figures
(`reference/14CFR_25_302_interaction_systems_structures.md`); 25.349(a)
(`reference/14CFR_25_349_rolling_conditions.md`); 25.301(b) (`reference/14CFR_25_301_loads.md`);
note 79 D-79.6, D-79.7 (a left/right difference carried as two air loads, the roll reacted by
every mass); note 77 D-77.2 (points appended, never renumbered); note 83 D-83.5 (blowdown).

## 1. Measured (prototype, 2026-12-07; `atr42_300`, aileron assumed powered)

Aileron values are note 84 Sample C's. The wing loads of the new cases are **not** prototyped;
the gates state identities, and their exact values are stated in the tests.

| Quantity | Value |
|---|---|
| Hardover angle at VC, both actuators (capability 4,082 lb-in per actuator): down / up | 16° (stop) / 18.36° (blowdown) |
| Aileron air load at that angle, one aileron: down / up | 1,868 / 2,143 lb (`AIL-201`, `AIL-202`) |
| Down-going aileron in the released VC roll, `W-06` | 1,265 lb at 10.83° |
| Down side at ultimate: hardover × 1.375 / roll × 1.5 | 2,569 / 1,898 lb (hardover +35 %) |
| Section moment increment at the hardover angle, `Δcm = ∓0.01·δ` | −0.160 down / +0.184 up, over the aileron span |
| Rolling moment of one aileron about the centreline (air load × BL 410.5) | ≈ 767,000 down / 880,000 up, lb-in |
| Recovery, both ailerons at the hardover angle in the same sense: lift increment, down / up | 3,736 / −4,286 lb; 0.101 / 0.116 of the 36,817 lb airplane |

- **Local load, not overall bending, is what the hardover adds**: 35 % more aileron load on
  one outboard wing at ultimate than the roll case's down side, at 1 g against 1.74.
- **The recovery state is symmetric**, and every released roll case is antisymmetric.

## 2. Decisions

| # | Decision | Rationale |
|---|---|---|
| **D-85.1** | **Powered control system on the Part 25 basis only.** Otherwise no label, point, slot or id is added. | Note 83 D-83.1. A reversible system has no actuator to run away. |
| **D-85.2** | **Two level-flight points per configuration: `LVL C` and `LVL A`**, balanced at `n = 1` at VC and VA, appended after the existing points of each CG and altitude block. Two wing slots, **`LVLC` (`W-15`) and `LVLA` (`W-16`)**, each delivered at its net-governing run. | The start of every failure case is 1 g level flight (25.302(c)(1)). Appending keeps existing case numbers (D-77.2). `W-11` to `W-14` are notes 77, 78 and 79's. |
| **D-85.3** | **Hardover at occurrence: `AHOD` and `AHOU`.** The `LVLC` state with one aileron at the blowdown angle note 83's owner gives at VC, trailing edge down and up, and the other aileron neutral. That wing carries the aileron's lift increment and `Δcm = ∓0.01·δ` over the aileron span; the other wing carries neither. | 25.302(c)(1). The per-side form is note 79 D-79.7's; the aileron's own lift on the wing is #14's. |
| **D-85.4** | **Hardover recovery: `AHRD` and `AHRU`.** Both ailerons at the blowdown angle in the same sense: the failed one, and the other at the angle that cancels its rolling moment, limited by its own travel and capability. | The other aileron is the pilot's and the control laws' means of stopping the roll. No released case is symmetric in aileron. The angle of attack is held at its 1 g value and the load factor reached is stated (Q2). |
| **D-85.5** | **Static states.** Zero roll velocity in `AHOD`/`AHOU`; the unbalanced rolling moment is reacted by the roll inertia of every mass item, and the residual is reported, not gated. The 3 s before pilot action is stated in every deliverable, not modelled. | 25.349(a)(1) allows zero roll velocity for the acceleration condition; note 79 D-79.6, D-79.8. sloads has no time history. |
| **D-85.6** | **Floating aileron: `AFLO`, `AFLP`, `AFLN`.** One aileron at its float angle, the other trimming the roll: at 1 g at VC (occurrence), and at the maximum positive and negative load-factor points up to VC (continuation). **The slots are empty, and say so, when no hinge-moment coefficients are entered.** | 25.302(c)(1) and (c)(2)(i). The float angle is where the deflection and angle-of-attack hinge moments cancel (note 83 Q7). An invented float angle would be a number with no source. |
| **D-85.7** | **A band of their own for failure wing cases: `W-80`…`W-99`**, taken from the top of the wing tab band (which keeps `W-70`…`W-79`). `AHOD` 80, `AHOU` 81, `AHRD` 82, `AHRU` 83, `AFLO` 84, `AFLP` 85, `AFLN` 86. No power-on twins: each pool holds both power states and the pick states which it took. | `W-15` to `W-19` cannot hold them, and the twin band is full (note 77 Q1; D-79.11). Ruled, Q1. |
| **D-85.8** | **Each case states the factor of its failure state**, read from note 83's one owner: hardover at occurrence and recovery 1.375; float at occurrence 1.375, in continuation 1.0; `LVLC` and `LVLA` 1.5 as system-operative states. **The governing safety-factor table gains a 25.302 family** whose factor is per case from the failure register, so `classify()` routes these by family and none takes the default. | Owner: "need the right SF". Pilot corrective action is part of the time of occurrence (25.302(c)(1)), so recovery takes Figure 1 (Q3). This is parked M4-8 Layer 2, activated. |
| **D-85.9** | **Both hands are released** for `AHOD`, `AHOU`, `AFLO`, `AFLP` and `AFLN`: the failed aileron on the starboard wing is the `R` case, reflected to `L`. `AHRD` and `AHRU` are symmetric and have no hand. | CONVENTIONS §7.1; note 79 D-79.9. |
| **D-85.10** | **The aileron release cites these ids in place of its substitutes**: 1 g cases → `W-15`, `W-16`; hardover → `W-80`, `W-81`; float → `W-84` to `W-86`; roll at `nz` = 0 → `W-11` when note 77 is built. A substitute remains only where the slot is empty, still marked. | Note 84 D-84.5, D-84.16. |
| **D-85.11** | **Deliverables as every wing slot**: case index, both reports, wing CSVs and the balanced deck, each naming its failure state, probability, figure and factor. | Note 79 D-79.10. |

## 3. Gates

| Gate | Statement | Expected numbers |
|---|---|---|
| **G-85.1** | **Nothing moves unless powered is specified.** Every other project: V-n matrix, picks, ids and digests identical to the parent. Appendix A green. | Byte-identical. |
| **G-85.2** | **Level points.** Each `LVL` point balances at `n = 1` (±1e-6) at its speed; `W-15` and `W-16` are in `select_wing`, `wing_net` and the case index. | VC 250.0 kt; VA from the block's own weight. |
| **G-85.3** | **Hardover, one side only.** In `W-80` and `W-81` the failed wing's strips carry the aileron increment and the other wing's carry none; the increment's resultant equals the aileron release's air load for the same state (±0.1 %). | 1,868 lb and −2,143 lb (`AIL-201`, `AIL-202`). |
| **G-85.4** | **Recovery cancels the roll.** In `W-82` and `W-83` the two ailerons' rolling moments sum to zero (±0.1 %), and the stated load factor follows Q2's ruling. | Lift increment 3,736 lb down, −4,286 lb up; `nz` ≈ 1.10 and 0.88 if the angle of attack is held. |
| **G-85.5** | **Float.** With coefficients entered, the floating aileron's hinge moment is zero (±1e-6 of the powered case's) and the assembled case meets the existing 1 % residual gate. With none, `W-84` to `W-86` are absent and the absence is stated once by name. | `atr42_300` as shipped: absent. |
| **G-85.6** | **Factors (class).** Every wing case in the 25.302 family states the factor the failure register gives its state; none equals 1.5 by default; `LVLC`, `LVLA` state 1.5 as operative. | `W-80` to `W-83`: 1.375. `W-84`: 1.375. `W-85`, `W-86`: 1.0. |
| **G-85.7** | **Links.** On `atr42_300` the aileron release cites no substitute for 1 g or hardover states; the only substitutes left are the empty float slots and `nz` = 0 until note 77 ships. | Note 84 G-84.4 re-stated with the new ids. |
| **G-85.8** | **Ids and bands.** The slots are fixed by condition; the wing tab band ends at `W-79` and its guard says so; no existing id moves. | `tests/test_case_ids.py`. |
| **G-85.9** | **Both hands.** Each handed case has exactly one `R` and one `L`, the `L` the reflection of the `R` load for load. | Five handed slots; two symmetric. |

## 4. Questions

| # | Question | Recommendation |
|---|---|---|
| **Q1** — ruled **`W-80`…`W-99`** (2026-12-08) | Where do the failure wing cases take their ids? | Ruled: `W-80`…`W-99`, taken from the top of the wing tab band, which keeps `W-70`…`W-79`. The band is for failure wing cases of every control surface. |
| **Q2** — ruled **angle of attack held** (2026-12-07) | In the recovery state both ailerons add (or shed) lift. Angle of attack held, or re-trimmed to 1 g? | Ruled: angle of attack held at the 1 g value. The load factor reached (about 1.10 both down, 0.88 both up on `atr42_300`) is stated with the case. |
| **Q3** — ruled **Figure 1** (2026-12-07) | Recovery comes at least 3 s after the failure. Figure 1 (time of occurrence) or Figure 2 (continuation)? | Ruled: Figure 1, 1.375. The time of occurrence includes any recovery action by the pilot (25.302(c)(1)). As for the hardover itself, 1.375 holds only while a hardover is ≤ 10⁻⁷ per flight hour; otherwise 1.5 (note 83). |
| **Q4** — ruled **no variant** (2026-12-08) | Add a steady-roll variant of the hardover with one aileron? | Ruled: not now. The zero-roll-velocity case carries the full aileron load on the outboard wing. A steady-roll variant (damping load without inertia relief, possibly worse for root bending) is a later item if stress asks; the release states that it is not covered. |
| **Q5** — ruled **net-governing run** (2026-12-08) | Which loading and altitude does each new slot take? | Ruled: every block is searched and the net-governing run is delivered, as for every wing slot (note 63 D-63.7). The down and up cases of a pair may come from different mass states; each states its own. |
| **Q6** — ruled **balanced case only** (2026-12-08) | Do the hardover cases also go to the fuselage and tail chains? | Ruled: through the balanced full-airplane case, as the accelerated roll does today. No separate fuselage or tail slot. A named tail case (roll acceleration on a T-tail) is a later item if needed. |

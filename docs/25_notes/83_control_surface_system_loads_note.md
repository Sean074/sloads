# Control-surface and control-system loads for a powered, irreversible flight-control system, with its failure conditions (design note 83; #375)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: PROPOSED 2026-12-07 — no code. Q1 to Q15 ruled by the owner in session the same day**, Q1 included. Drafted in session from the owner's
scope statement of the same day. The numbers in §1 are a prototype run outside the tree.

**Five steps, each closable alone.** **Step 1 (#375):** one hinge-moment owner, every surface,
every case. **Step 2 (#457):** the actuator slice, the hinge moment available, blowdown, and the
spoiler. **Step 3 (#458):** control-system loads and ground gust. **Step 4 (#459):** the failure-state
register and the 25.302 factors. **Step 5 (#460):** the load conditions stress needs for its deflection
analysis. Elevator #463, rudder #464, spoiler #465, jam #466; milestone 0.15.0 (moved from 0.14.0 by the re-cut of 2026-12-30, #500).

**Scope.** sloads delivers control-surface air loads from full deflection and marks the
control-system rules as outside the suite (`report/coverage.py`). This note adds, on the
**Part 25 basis only**, the loads of a fly-by-wire, irreversible system: aileron, elevator,
rudder and spoiler, each driven by two hydro-electro-mechanical actuators with their own
reservoirs (three on the rudder). It covers (a) the hinge moment per case; (b) the deflection
and surface load limited by what the actuators can produce; (c) the system loads of
25.395–25.415; (d) the loads and stated factors in each system failure condition (25.302,
25.671, 25.672, 25.1309); (e) the load conditions from which stress determines the deflection of the control surface and
its main surface, and the loads they induce.

Out of scope:
- aeroelastic stability in any state (25.629), buzz and free play (JSSG-2006 3.7.1, 3.7.4);
- oscillatory failures (25.302(c)(1)(iv)) and any time-history response: sloads is static, so
  a time-of-occurrence case is a stated static surrogate (D-83.13);
- the safety assessment itself: failure rates are **inputs** (parked M4-8 Layer 2's rule);
- manual (reversible) flight-control systems: **not supported**. The FAR 23 LOADS examples are assumed manual and state that limitation (Q14);
- loads parallel to the hinge line. **Finding:** `coverage.py:136` credits 23.393 to
  `taildist`, and no module computes `K·W`. To be filed (rule 5).

Conventions: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md) §3 (every load LIMIT, the
factor stated and applied nowhere), §4 (case ids), §7 SSOT rows "How a control-surface load
enters its parent surface" and "The sign of a control-surface pressure" (a positive pressure
gives a nose-down moment about the surface's own hinge line; the actuator reacts `−HM`).

**Sources** (in `theory_sources.md` at closure; pages are printed page numbers):
- Lomax, *Structural Loads Analysis for Commercial Transport Aircraft* (AIAA, 1996), Ch 12
  pp. 207–216: Eqs 12.1–12.3 (hinge-moment balance), 12.4–12.5 and Fig 12.2 (surface angle
  available), 12.6–12.10 (air load from a hinge moment), 12.14–12.16 (spoilers), Sec 12.6
  (hinge-line deformation); Ch 4 pp. 37–38 (rudder limited by the power unit or the stops).
- JSSG-2006 (1998), guidance only, cited as rationale: A.3.2.18 p. 152 (control devices in
  operative, inoperative and transient modes); A.3.4.2.10 pp. 286–287 (ground wind, 70 kt
  including a 25 % gust, on control surfaces); Table XXI p. 447.
- 14 CFR 25.302, 25.391–25.415, 25.671, 25.672, 25.1309 (current; 25.302, 25.671 and 25.1309
  as amended by Amdt 25-152, 89 FR 68706). 25.302 is held verbatim (owner, 2026-12-07); the
  rest were read through Cornell LII in paraphrase, **not verbatim**: G-83.0.
- Reference 1 Ch 1 p. 13 and Ch 18 p. 112: the suite's surface loads "are not limited by
  pilot effort", which is the gap D-83.5 closes for a powered system.

## 1. Measured (prototype, 2026-12-07; not in the tree)

`atr42_300` (36,817 lb; VA 164, VC 250, VD 312.5 kt), control surfaces assumed irreversible
(Q9). LIMIT, lb-in about the hinge line, whole surface. Aileron: aft block only (Q10), 1°
position tolerance, VD at one-third of the VA roll rate (25.349(a)(4)).

| | Elevator (both sides) | Rudder | Aileron (each) |
|---|---|---|---|
| Area aft of hinge, sq ft / mean chord aft `c_e`, in | 34.40 / 17.19 | 35.04 / 30.05 | 11.72 / 14.68 |
| Governing flight case | `BAL DN RETRACTED-P` | `ONE ENGINE OUT — VD` | roll at VC, trailing edge up |
| Control load `L_cs`, lb | −2,725 | ±3,989 | −1,648 |
| Governing hinge moment (tail: `L_cs·c_e/3`) | −15,614 (up: 8,394, `UNCHECKED MAN UP`) | ±39,960 (`SUDDEN RUDDER`: 17,678) | −5,957 at 14.11° (down: 4,574 at 10.83°) |
| 1.25 × flight hinge moment (25.395(a)) | 19,517 | 49,950 | 7,447 |
| Ground gust 25.415, K = 0.75 (q = 14.30 psf at 65 kt) | 6,344 | 11,297 | 1,845 (K = 0.50: 1,230) |
| Ground gust × 1.25 (25.415(d)) | 7,929 | 14,122 | 2,306 |
| Same hinge moment as an air load, cp at 0.25c (Eq 12.6), lb | 3,633 | 5,319 | — |
| **Required capability: hinge moment at full deflection, VA, 1 g** | 11,434 (`UNCHECKED MAN DN`) | 17,678 (`SUDDEN RUDDER`) | 3,811 up, 2,903 down |

- **Ground gust does not govern** any surface: 0.28 to 0.41 of the flight hinge moment.
- **The triangular shape is the suite's own.** Eq 12.9 with a case's hinge moment returns
  TAILDIST's aft-of-hinge triangle exactly (`p_hl = 6·HM/(S·c)`, resultant `L_cs`). Eq 12.6's
  quarter-chord shape carries 4/3 of that load for the same hinge moment.
- **With all actuators working the sizing rule governs no surface** (elevator 1.37 × the
  rule, rudder 2.26 ×, aileron 1.56 ×). **With one actuator inoperative (D-83.16) it sets
  the aileron and elevator actuators**: one of two must carry the whole VA demand. The
  rudder (two of three left) stays with one engine out at VD unless the VFE case exceeds it.
- **Aileron capability** on the assumed cosine curve: peak 4,082 each, 8,164 for the pair
  (full up at VA, one actuator out); the full aileron case set is note 84's Sample C.

**25.302 factors for the owner's rates.** Figure 1 (time of occurrence, on `Pj` per flight
hour) and Figure 2 (continuation of flight, on `Qj = Tj·Pj`, `Tj` = 1 h by the per-flight
confidence test). **Both are read from the rule's own images** (owner, 2026-12-07;
`reference/14CFR_25_302_figure1.png`, `_figure2.png`). Figure 1: 1.25 at 10⁻⁹, log-linear to
1.5 at 10⁻⁵, 1.5 above. Figure 2: 1.0 from 10⁻⁹ to 10⁻⁵, then log-linear to 1.5 at `Qj` = 1.
Rates are **per actuator** (Q1); the table is for a two-actuator surface.

| Failure condition | Rate per actuator /fh | For the surface /fh | Single failure | Figure 1 | Figure 2 |
|---|---|---|---|---|---|
| One actuator lost (hydraulic or electrical; goes to damped bypass, Q2) | 10⁻⁵ + 10⁻⁵ | 4 × 10⁻⁵ | yes | 1.5 | 1.06 |
| One actuator disconnected, structural (also a 25.571 fail-safe case, Q6) | 10⁻⁷ | 2 × 10⁻⁷ | yes | 1.394 | 1.0 |
| One actuator runaway against its partner (force fight, Q4) | 10⁻⁷ | 2 × 10⁻⁷ | no | 1.394 | 1.0 |
| Both actuators lost, any mix of hydraulic and electrical causes (surface floats, Q2; owner 2026-12-07) | pair | 10⁻⁷ | no | 1.375 | 1.0 |
| Hardover of a surface, both actuators driving (Q3). **1.375 holds only while the system requirement of ≤ 10⁻⁷ is met; otherwise 1.5** (owner, 2026-12-07) | pair | 10⁻⁷ | no | 1.375 | 1.0 |

25.302(d)(2) requires a flight-crew indication for any failure condition whose factor falls
below 1.25. **Every state above does in continuation of flight**, so each must be indicated.

## 2. Decisions

| # | Decision | Rationale |
|---|---|---|
| **D-83.1** | **The control system is powered only where the project says so; otherwise it is reversible and gets the FAR 23 treatment** (owner, 2026-12-07). One project setting, read at one point. *Powered:* this note's method on the Part 25 basis, each rule a row of `sloads/basis.py`. *Not specified:* reversible (manual), today's FAR 23 LOADS surface loads, with the limitation stated in every deliverable (Q14). Powered on a Part 23 basis is flagged as unsupported and no control-surface release is built (owner ruling 2026-12-07). | The control type is its own axis: the real ATR 42 is Part 25 with manual controls. Note 80 D-80.5, D-80.6 for the read point and registry. |
| **D-83.2** | **One hinge-moment owner**, `control_hinge_moment(project, surface, case)`, for aileron, elevator, rudder and spoiler, in every control-load mode. Elevator and rudder keep `L_cs·c_e/3`. The aileron takes the moment of AILERON's own aft-of-hinge block, with no relief from the forward block: `HM = W·S_aft·c_a/6` (Q10). | #375. Today the value exists only in `"discrete"` mode and only on the tail. See Q10 for the two rules' difference. |
| **D-83.3** | **An actuator slice per control surface**: for each actuator its span station, horn arm, **capability curve** (maximum output force against surface deflection, extending and retracting, with its tolerance), stiffness, and its behaviour when failed (damped, free or locked). Per surface: active-active or active-standby. | Lomax p. 207: on a powered surface the maximum hinge moment is the power unit's output. None of this is in the schema. |
| **D-83.4** | **Hinge moment available at a deflection** = Σ over the operative, engaged actuators of the curve's force × arm at that deflection. One function, taking the angle and the failure state. The curve is the actuator's maximum output; nothing exceeds it. | Lomax Eq 12.2 with the pilot term zero; Fig 12.1 p. 209 is such a curve against rudder position. Owner, 2026-12-07. |
| **D-83.16** | **Required capability: full deflection at VA at 1 g with one actuator inoperative** (owner ruling 2026-12-07): aileron and elevator at VA; rudder full throw at VA and at the design flap speed VF, read from `structural_speeds` (145.9 kt on `atr42_300`, below VA, so 79 % of the VA demand: about 14,000 against 17,678 lb-in). The VF case uses the flaps-up hinge moment; **flaps-extended effects on the rudder are to be considered when a flaps-extended airplane analysis exists** (stated in the release as an open item). **Rudder with two actuators lost (owner, 2026-12-07): the last one must land the airplane in a 10 kt crosswind, taken as 15° of rudder at 1.3 × the landing-flap stall speed, 1 g** (105 kt on `atr42_300`; about 4,900 lb-in peak, not sizing). Rudder states: one lost 6 × 10⁻⁵ (1.5); disconnect or force fight 3 × 10⁻⁷ (1.405); two lost 10⁻⁷ (1.375); all three lost extremely improbable, so no floating-rudder case; hardover 10⁻⁷ (1.375, else 1.5). Other flight conditions with all operative. The release lists these as its operational sizing cases, each with the peak it requires, and names the one that governs. Each surface's demand is checked against D-83.4 at full deflection, and every delivered case is plotted as a (deflection, hinge moment) point against the curve. A point above the curve blows down (D-83.5); the report names it. | Owner's current assumption, 2026-12-07. Until a curve is supplied: constant actuator force with the horn arm at its peak at zero deflection, so capability = peak × cos(deflection). Position tolerance 1°: every commanded angle, and the stop, is taken 1° further. The confidence test is run at neutral, and is assumed to load each actuator in both directions: one full reversal per flight, stated as an assumption in the release. |
| **D-83.5** | **Blowdown.** In each deflection-driven case the surface angle is the least of the stop, the command and the angle at which the aerodynamic hinge moment meets D-83.4's curve. The case's hinge moment is split into the part its deflection makes (linear in angle) and the part its angle of attack or sideslip makes (held). Applied to the sudden rudder, the unchecked elevator, the aileron roll and the tab. | Lomax Sec 12.2, Eqs 12.4–12.5, Fig 12.2; p. 210 (angle of attack and sideslip count). 25.397(b): the surface load need not exceed what the system can apply. |
| **D-83.6** | **The surface, its hinges and its horn also take an actuator-capability case**: the curve's maximum over the travel with every actuator at its limit, as an air load in two shapes, cp at 0.25c (Eqs 12.6–12.8) and triangular (Eqs 12.9–12.10). | Lomax Sec 12.3: the first gives the largest load, the second loads the trailing edge. |
| **D-83.7** | **Spoiler: a new surface kind, loaded from its actuators only.** Extended, two shapes at the extension (blowdown) hinge moment (Eqs 12.14–12.15); retracted, the hold-down shape (Eq 12.16). | Lomax Sec 12.5, Fig 12.8, Table 12.1. sloads has no spoiler. |
| **D-83.8** | **Control-system limit load at each actuator attachment = the maximum of that actuator's capability curve**, stated beside 1.25 × the governing flight hinge moment ÷ arm and the ground-gust load. The larger is named. | 25.395(a) and (b): 125 % of the computed hinge moment, not above what the power devices can produce. |
| **D-83.9** | **Ground gust**: `H = K·½ρ₀V²·c·S` at 65 kt, the six-row K table, × 1.25 for the system, and × 1.6 where the owner flags a flexible system. Reacted at the actuators. One owner of K and V. | 25.415(b) to (f). Not governing here (§1), so it is stated, with no deck case. |
| **D-83.10** | **Cockpit controls: the 25.397(c) table is stated for the inceptor assemblies only** (stick 100 / 250 lb, wheel 80·D in-lb / 300 lb, rudder 300 lb; minima 40, 100, 130), with 25.399's 0.75. No surface or actuator load is derived from it. | With no mechanical path to the surface, pilot force stops at the inceptor. |
| **D-83.11** | **A failure-state register**, a project slice: per state its name, surface, the actuators lost or disconnected, the resulting behaviour, `Pj`, `Tj` and whether it is a single failure. It activates parked M4-8 Layer 2. | 25.302(c). JSSG A.3.2.18: loads in the operative, inoperative and transient modes. |
| **D-83.12** | **One owner of the two factors**, `systems_factor(pj)` and `systems_factor_continuation(qj)`, with 1.5 forced in continuation above `Pj` = 10⁻³. Every failure case states its factor and its figure; nothing multiplies. A factor below 1.25 is flagged as needing indication. | 25.302(c)(1)(i), (c)(2)(ii), (d)(2). Note 49. |
| **D-83.13** | **Loads per state.** *Partial loss or disconnect:* D-83.5 and D-83.6 re-run at the reduced D-83.4, and the whole hinge moment enters at the surviving actuator's station. *Total loss on a surface:* the surface floats at zero hinge moment; the airplane is re-balanced with it there. *Hardover (10⁻⁷; the owner expects it critical at VC):* the surface at its blowdown angle from 1 g, at speeds to VC, so its hinge moment is the capability curve's own value there, with tolerance. Time of occurrence is this static state from 1 g; continuation is 25.302(c)(2)(i)'s list at speeds to VC. | 25.302(c)(1) and (c)(2). sloads has no transient, so the surrogate is stated in every deliverable. |
| **D-83.14** | **sloads provides the load conditions and the model; sbeam determines the deflections** (Q8). The release tabulates each control-surface case (load, hinge moment, position, wing case id), and the exported deck carries the surface as its own `CBAR` beam on hinge nodes tied to the main surface with rotation about the hinge line released, each actuator as a `CBUSH` between horn and main surface, and each case as a subcase. Stiffness is placeholder, one property per family, for stress to overwrite. sbeam returns the hinge-line deformation, the induced loads and the blowback. sloads computes and prints none of them. | Owner rulings 2026-12-07. Lomax Sec 12.6 pp. 215–216: current practice models both surfaces. sbeam v0.4.2 supports `CBAR` pin releases, `CBUSH`, `RBE2`/`RBE3`/`RBAR` (its `02_card_reference.md` is the authority). Needs hinge and actuator span stations as inputs. |
| **D-83.15** | **Released and stated.** New cases take ids from a control band, appear in the case index, both reports and the CSVs; a failure case names its state, `Pj`, figure and factor. | Note 79 D-79.10. |

## 3. Gates

| Gate | Statement | Expected numbers |
|---|---|---|
| **G-83.0** | `reference/` holds 25.302 **with both figures**, 25.391–25.415, 25.671, 25.672 and 25.1309 verbatim from eCFR, and the two attached sources. | Held 2026-12-07: 25.302's text and both figures (`reference/14CFR_25_302_interaction_systems_structures.md`). Open: the other sections. |
| **G-83.1** | **Nothing moves without the slice.** Every fixture, both bases: results, ids and digests identical to the parent. Appendix A green. | Byte-identical. |
| **G-83.2** | **Hinge moments (step 1).** `atr42_300`: the owner returns §1's values (±0.1 %); tail values equal `tail_span`'s in `"discrete"` mode. | −15,614; ±39,960; −5,957 / 4,574 lb-in. |
| **G-83.3** | **Lomax identity.** For every tail case, Eq 12.9 with the owner's hinge moment gives a triangle whose resultant is `L_cs` (±1e-9); Eq 12.6 gives 4/3 of it. | Elevator 2,725 and 3,633 lb. |
| **G-83.4** | **Blowdown and sizing.** A curve on or above every demand point: angles and loads unchanged. A flat curve at half a case's deflection part: that part halves and the held part does not move. Never past the stop. The sizing check returns §1's row. | 11,434; 17,678; 3,811 lb-in. Aileron VC point: 5,957 at 14.11° of 21°. |
| **G-83.5** | **Capability case.** Both shapes of D-83.6 integrate to the available hinge moment about the hinge line (±1e-9); spoiler shapes likewise for Eqs 12.14–12.16. | Lomax Table 12.1 reproduced (p. 215) as the page oracle. |
| **G-83.6** | **Ground gust.** K, V and ρ₀ have one owner; the six rows return §1's values. | 6,344; 11,297; 1,845; 1,230 lb-in; × 1.25 as §1. |
| **G-83.7** | **Factors.** `systems_factor` at 10⁻³, 10⁻⁵, 10⁻⁷, 10⁻⁹ and the continuation factor at the same `Qj`; above 10⁻³ returns 1.5; no failure-case load equals its limit load times its factor anywhere in the tree (G-OR-71 extended). | Figure 1: 1.5, 1.5, 1.375, 1.25. Figure 2: 1.2, 1.0, 1.0, 1.0, and 1.5 at `Qj` = 1. |
| **G-83.8** | **Failure states.** Each state's available hinge moment is the sum over its surviving actuators; total loss gives a hinge moment of zero (±1e-6 of the normal case's) and a re-balanced airplane within the existing 1 % residual gate. | Rudder, one of three lost: 2/3. |
| **G-83.9** | **Conditions and deck for stress.** Every control-surface case states its position and at most one wing case id that exists in the same build; each is a subcase of the deck. The deck reads in pyNastran and solves in sbeam; with the surface loaded and the main surface held, Σ hinge reactions equals the surface load and the actuator `CBUSH` forces × arm equal the hinge moment (±0.1 %). No induced load or deflection is printed by sloads. | Note 84 G-84.3, G-84.10; the sbeam round-trip harness extended to the control-surface subcases. |
| **G-83.10** | **Stated.** Every deliverable of D-83.15 carries the state, `Pj`, figure and factor, and the static-surrogate sentence. | Text gate. |

## 4. Questions

| # | Question | Recommendation |
|---|---|---|
| **Q1** — ruled **per actuator** (2026-12-07) | Are the rates per actuator, per surface or per airplane? Is hydraulic-plus-electrical on one surface a 10⁻⁷ case? What is the rudder's triple loss? | Ruled: per actuator. A state either actuator of a pair can cause takes twice the rate, and hydraulic and electrical loss of one actuator add: one actuator lost is 4 × 10⁻⁵ per surface (1.5; continuation 1.06), disconnect and force fight 2 × 10⁻⁷ (1.394). Dual loss and hardover are pair events at 10⁻⁷. Mixed dual loss and the rudder's third actuator are still open. |
| **Q2** — ruled **damped bypass; float** (2026-12-07) | What does a failed actuator do (damped bypass, free, locked), and what does a surface do with all its actuators lost? | Ruled: a failed actuator goes into damped bypass; a surface with both actuators failed floats. No locked state, so a failed actuator never fights its partner. Still needed: the bypass damping rate (the failed unit's attachment load is damping × surface rate, up to 30°/s) and hinge-moment coefficients for the float angle (Q7). |
| **Q3** — ruled **loss only; hardover is 10⁻⁷** (2026-12-07) | Can a single electrical command failure drive a surface hard over or oscillate it, or only lose it? | Ruled: a single electrical command failure is a loss. A hardover is a separate state at 10⁻⁷ per flight hour, of one aileron with both its actuators driving: Figure 1 gives 1.375, the programme criteria 1.5 (Q15). |
| **Q4** — ruled **active-active** (2026-12-07) | Active-active or active-standby? Is actuator force fight a design load? | Ruled: active-active, so D-83.4 sums both curves. **Force fight is a critical case for the surface** (owner): one actuator running away against the healthy one puts one actuator's capability into the surface as torsion between the two stations; the system only reaches its capability. It is 10⁻⁷ per flight hour and **cannot result from a single failure** (owner, 2026-12-07): a requirement levied on the system. Loaded surface rate is 30°/s (owner), so a hardover reaches its blowdown angle in under 0.5 s, well inside the 3 s before pilot action. |
| **Q5** — ruled **1 h** (2026-12-07) | `Tj` for each state. | Ruled: an actuator confidence test runs once per flight (average flight 1 h) and loads each actuator attachment to 70 % of capability, so no actuator failure is latent beyond one flight. `Tj` = 1 h. The test is itself a once-per-flight load on the surface, hinges and horn: a limit case at 0.7 of one actuator's capability and a fatigue cycle. |
| **Q6** — ruled **yes, a 25.302 condition** (2026-12-07) | Is the structural disconnect a 25.302 condition? | Ruled: yes. It is listed in the failure-state register and factored by Figure 1 (2 × 10⁻⁷ per surface: 1.394 at occurrence, 1.0 continuation), because 25.302(c) covers any condition that results from a single failure. **It is also reported as a structural fail-safe case under 25.571** (owner: the FAA is likely to ask for it under both systems, 25.1309, and structures, 25.571): with one actuator attachment failed, the remaining load path carries the limit loads of the 25.571 conditions to VC, treated as ultimate (programme spec 3.3.2.7.1.a). The per-flight confidence test is the detection. |
| **Q7** — ruled **optional coefficients, simplified load as fallback** (2026-12-07) | Hinge-moment data: entered coefficients, or the suite's simplified shapes? | Ruled: optional entered `Ch_δ` and `Ch_α` per surface. When entered they replace the simplified hinge moment, and they give the float angle and the hinge moment from angle of attack in the manoeuvre and gust cases. When blank the suite's simplified load is used and every deliverable says so. |
| **Q8** — ruled **both, computed by stress** (2026-12-07) | Does "deflection" mean hinge-line deformation (D-83.14), elastic blowback of the surface, or both? Does sbeam take a spring and a translation-only tie? | Ruled: both hinge-line deformation and blowback matter, and stress determines them from the load conditions sloads provides (D-83.14). **sbeam can model the deflection** (owner; checked against sbeam v0.4.2: `CBUSH`, `CROD`, `CBAR` pin releases, `RBE2`/`RBE3`/`RBAR`), so stress's model can be the sbeam deck. Ruled the same day: **table and deck** (D-83.14). The exported deck carries the aileron as a beam on released hinge nodes with each actuator a `CBUSH`, at placeholder stiffness like the wing's, and the `AIL` cases as subcases; sbeam returns the deflections and induced loads. sloads still prints none. |
| **Q9** — ruled **`atr42_300`** (2026-12-07) | Which fixture? `concept_regional_jet` has no spoiler, flap or actuator. | Ruled: the ATR 42 fixture, control surfaces assumed irreversible. §1 is re-run on it. It still needs an actuator definition, hinge and actuator stations and a spoiler panel added. |
| **Q10** — ruled **no netting** (2026-12-07) | Elevator and rudder put the whole control load at `c_e/3`, forward block included; the aileron rule nets it. Align them? | Ruled: the area forward of the hinge gives no relief. Aileron 5,354 lb-in; elevator and rudder keep today's rule. |
| **Q11** — ruled **deferred, options stated** (2026-12-07) | Jams (25.671(c)(3)). | Ruled: deferred to a later note. The release carries a jam note with the three options: (1) add jam cases, the surface fixed at a normally encountered angle with the continuation conditions to VC, plus the runaway-then-jam of the programme spec; (2) defer, reported as a named gap; (3) show it does not apply, as a stated assumption and a requirement on the system that an actuator cannot jam or a jam can be overpowered or released. Option 2 is in force. |
| **Q12** — ruled **area ÷ span** (2026-12-07) | 25.415's chord is the mean aerodynamic chord aft of the hinge; §1 uses area ÷ span. | Ruled: area aft of the hinge ÷ span, TAILDIST's own chord, one definition for every surface, stated in the release. The difference from the mean aerodynamic chord is taper only, about 1 % on the ATR aileron, on a case that does not govern. |
| **Q13** — ruled **not reported** (2026-12-07) | Is JSSG's 70 kt ground wind reported beside 25.415's 65 kt? | Ruled: no. The release uses 65 kt only. JSSG-2006 A.3.4.2.10 (70 kt including a 25 % gust, 16 % more dynamic pressure) was considered and not adopted: it is guidance for military aircraft, and ground gust is 0.28 to 0.41 of the governing flight hinge moment on every surface. |
| **Q14** — ruled **not supported; limitation stated** (2026-12-07) | The Part 23 pilot-effort path (23.395–23.415; AC 23-19A Figure 6) the owner first selected. | Ruled: a manual (reversible) flight-control system is not supported in sloads. The FAR 23 LOADS examples are assumed manual, and every deliverable on that basis states the limitation: control-system loads are not computed and surface loads are not limited by pilot effort (Reference 1 Ch 1 p. 13 says the same of the original suite). Supporting it would need the control gearing, which no fixture carries. **Reversible is the default**: a project that does not specify a powered system is treated this way (D-83.1). |
| **Q15** — ruled **25.302 governs** (2026-12-07) | The program's own criteria (`DesignGuide/data/raw/structures_regs.csv`, 3.3.2.7.4) differ from 25.302: hardover and oscillatory loads at 1.5 whatever the rate; continuation at 1.0 with a further 1.15; a 10⁻⁹ threshold for 1.0 against 1.5; pilot action no sooner than 3 s at 1 g and 1 s in a manoeuvre. 3.3.2.5.q takes spoiler loads from test data. Which governs? | Ruled: 25.302's factors govern. The register carries the 3 s and 1 s delays. D-83.7's Lomax shapes stand until spoiler test data exists, and are marked as such. |

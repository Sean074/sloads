# Approved corrections to the source (oracle deviations) — register of record

This is the **authoritative register** of deliberate deviations from McMaster's
manual / `.BAS` source. `CLAUDE.md` states the policy and links here; this file
holds the individual entries.

## Policy

The FAR23 replication core is oracle-locked to McMaster's manual, **but the manual
and its `.BAS` source may themselves contain errors** (e.g. encoding a regulation
that was later found defective). A deliberate deviation from the oracle is allowed
**only when it is (1) approved by the user and (2) documented** — in the calc
docstring + a `note` on the affected `ConditionResult`, in the test (assert the
corrected value, keep the manual's original figure in a comment for traceability),
in `PROGRAM_SPEC.md` / [`00_theory_sources.md`](00_theory_sources.md), in
`CHANGELOG.md`, and cited to an authoritative reference in `reference/`. Until both
conditions are met, replicate the manual exactly (warts and all). Record each
correction below.

An entry may be approved ahead of the step that implements it (a design note
agreed at AGREED, its implementation issue still open). Such an entry carries
**`ships with <note/issue>`** in its heading suffix: it is a promise, not a
deviation the delivered numbers carry, and the methods statement
(`report/methods.APPROVED_CORRECTIONS`) must **not** declare it until the
implementing step lands and drops the marker in the same change. The guard
`tests/test_methods_stamp.py::test_statement_lists_every_approved_correction`
reads the marker: a pending entry is neither required nor permitted in the
statement.

## Register

**Delivered effect of each entry** (review finding D-12, #414). Each row condenses what
the entry below states of its effect on a delivered number, in the entry's own figures; no
number here is computed for the table. "Not stated" means the entry gives no magnitude.
The entry is the record; where a row and its entry differ, the entry holds.

| Entry | Delivered effect, as the entry states it |
|---|---|
| 23.361(a)(1) take-off torque factor | IO-520-BB take-off torque 554.39 ft-lb printed, 737.34 ft-lb delivered; a turbopropeller 1.25 × the mean torque |
| 23.361(a)(3) turboprop-malfunction torque factor | 1.6 × 1.25 × the mean take-off torque in place of 1.6 ×; no airplane's figure stated |
| 23.427(a) unsymmetrical-tail candidate set | GA6 unsymmetrical h-tail total −1,111.8 to −1,204.7 lb (RH −700.4, LH −504.3) |
| Truncated `.BAS` constants go exact | Dynamic pressure −0.08 %; flap and aileron loads −0.14 to −0.17 %; net root loads −0.10 to −0.13 % (390,380 to 389,966 lb-in) |
| LANDLOAD's `BETA` sign, attitudes 2 and 3 (#133) | p231 cases 13–15 main vertical +7.7 to +9.1 %, nose vertical −10.0 to −12.6 %; cases 25–33 nose vertical −21.4 to −39.5 %; side-case drag +186 lb aft becomes −186 lb forward |
| LANDLOAD's airplane-datum lift term and moment transform (#134) | Cases 16–24 NV/ND 1.238/1.170 to 1.413/0.951; case 1 NR/ND 3.287/0.679 to 3.269/0.585; p233 moments move, magnitude not stated |
| WINGGEOM's strip sum goes closed-form | Wing MAC +0.042 %; CHECKED MAN UP 787.8 to 791.84 lb (+0.51 %); case 202 519.845 to 521.62 (+0.34 %) |
| `FS 50 PERCENT HORIZ TAIL` prints the real station | None: a printed cell, 0 to 270.357; nothing computed moves |
| 23.349(a)(2) other-side percentage, 75 % flat | GA6 UNB 149,043 to 128,619 lb-in; AC ROLL n_z 3.25 to 3.325; net root MX +400,817 against the printed +390,380 lb-in (+2.7 %) |
| LGFACTOR's energy ratio is the gear factor (#401) | `ga6_normal` unchanged (entered N governs); `baron_58` +24.7 % vertical, +16.8 % main drag; the ATR-class fixtures +18.6 % |
| Subroutine 10000, one fit per surface (#453) | ATR VD fin load 19,079 to 20,413 lb (+7.0 %); `baron_58` 2,109 to 2,164 lb (+2.6 %); GA6 elevator unchanged |
| The airplane's inertia from its distributed masses (#487) | `ga6_normal` every Appendix A figure unchanged at ±0.1 %; on other airplanes the direction only, magnitude not stated |
| The wing panel mass acts where the item is entered (#508) | GA6 case 22 net root torsion −60,940 to −61,446 lb-in (0.9 %; −61,435 since #527); shear and bending unchanged |
| The side gust's lateral mass ratio, 23.443(c) (#510) | Fin side gust falls: `ga6_normal` 604.2 to 585.7 lb, `baron_58` 1,015.8 to 971.1, `atr42_300` 7,612.2 to 7,327.6, `concept_regional_jet` 7,086.9 to 6,889.7 |
| The body's load on the wing takes off all the wing carries (#519) | GA6 fuselage load 13,347.6 printed, 13,254.6 delivered (0.7 %) |
| The checked pull-up's moment is nose-up positive (#529) | The checked pair's sign flips, magnitude kept (ga6 +43,205 against the printed −43,170.23 lb-in); no load reads it |

### 23.361(a)(1) takeoff-torque factor *(approved 2026-06-22)*

The manual leaves the takeoff-case engine torque **unfactored** (Appendix A prints
554.39 ft-lb for the IO-520-BB), encoding the **Amendment 23-26** drafting error.
**AC 23-19A** states that error was non-conservative (lower loads) and corrected by
**Amendment 23-45**: 23.361(c) applies the mean-torque factor to *all* of paragraph
(a), takeoff case included. `condition_361_a1` now applies `factor x mean takeoff
torque` (IO-520-BB → 737.34 ft-lb; turbopropeller → 1.25× mean, identical to
25.361(a)(1)(i)). Sources: `reference/AC_23-19A_engine_torque.md`; corroborated by
the FAA User's Guide **§17.2.1** (which prints the post-1994 CFR text of 23.361(c)).

### 23.361(a)(3) turboprop-malfunction mean-torque factor *(approved 2026-06-23)*

The manual / `ENGLOADS.BAS` (`TTP=1.6*ENGTORQ`) apply only the 1.6 propeller-
control-malfunction factor, encoding the same **Amdt 23-26** omission. The (a)(3)
base "limit engine torque corresponding to takeoff power and propeller speed" is the
same quantity as (a)(1), so by the same **AC 23-19A** / 23.361(c) / **Amdt 23-45**
authority the 1.25 turbopropeller mean-torque factor applies before the 1.6 factor.
`condition_361_a3` now reports `1.6 x 1.25 x mean takeoff torque` (= 2.0× mean). No
printed Appendix B engine-mount oracle exists in the available copy of Reference 1, so it is
formula-checked (`test_361_a3_applies_mean_torque_factor`). Sources:
`reference/AC_23-19A_engine_torque.md`; FAA User's Guide **§17.2.1** (post-1994 CFR
text).

### 23.427(a) unsymmetrical-tail candidate set *(approved 2026-07-20)*

The Appendix A **sample output** prints the unsymmetrical h-tail load governed by the
down gust (total −1111.8), i.e. it **excludes** the unchecked maneuvers. That
printout is inconsistent with its own **Appendix C listing**: `SELECT.BAS` lines
6070–6175 load the unchecked maneuvers into the 23.427 candidate array
(`L(5)=U1CK`, `L(6)=U2CK`) and take the max over all 12 conditions. 23.427(a)
applies the unsymmetrical distribution to "the loads prescribed in 23.421
**through** 23.425" — spanning the 23.423 unchecked case. The stale sample output
was produced by a superseded `SELECT.BAS` revision; the listing + the CFR are
authoritative. `select_htail_unsymmetrical` now searches the full candidate set
(an earlier revision excluded the unchecked cases citing "CAM 3.216"); on the GA6
the DN unchecked maneuver governs and the unsymmetrical total moves to −1204.7
(RH −700.4, LH −504.3, 72%). Regression-tested in
`test_htail_gust_and_unsymmetrical_match_appendix_a` (manual's −1111.8 kept in a
comment). Source: `reference/23_427_unsymmetrical_candidate_set.md`.

### Truncated `.BAS` constants go exact; the surviving `*_SUITE` twin *(approved 2026-08-17, issue #26)*

The programs wrote several shared constants truncated — `57.3` (and `114.6`) for
deg/rad, `32.2` beside `32.174` for g, `V²/295` for dynamic pressure, `1.15·88/60`
for kt→ft/s, and FLTLOADS' private `518.688 °R` / `575 kt` speed of sound. Per the
2026-08-17 constants-and-conversions review (`docs/50_reviews/`), every one now
reads its exact owner in `sloads/constants.py`: `DEG_PER_RAD = 180/π`, `G = 32.174`,
`DYNAMIC_PRESSURE_DIVISOR = 1/(½·ρ₀·KT_TO_FPS²) = 295.237` (−0.08 % in q,
uniformly), `KT_TO_FPS = 1852 m/0.3048/3600 = 1.68781`, and the shared
`standard_atmosphere` for `a`. **Each move was measured against the whole suite
before it was made, singly and all together:** no page-cited oracle test
failed (e.g. `ga6_normal` VA 121.35 vs printed 121.3, VF 105.54 vs 105.5), and
the figures the constants do carry outside ±0.1 % are listed in the amendment
below; what was re-pinned were self-pins only — the frozen Imperial digest
(`tests/fixtures_imperial/digests.json`), the SELECT unsymmetrical split
(`test_balance._UNSYMMETRICAL_SPLIT`, ≤ 0.08 % per value: GA6 RH −700.42 vs
−700.38), two `_DELTA_CD_BAND` lower edges by 0.0001, and the F25-2 VA/VF
"today's numbers" pin — all re-pinned with this entry cited. **One survivor:**
`KT_TO_FPS_SUITE = 1.68667` for `VSF` only, because the ENGLOADS gyro-thrust
oracle prints `THRUST = T·ω/101.2` (`test_gyro_thrust_matches_manual`, `abs_tol`
1 lb, which the exact factor exceeds by 3 lb); FLAPLOAD and ONENGOUT were
switched to exact. The FAR 23.341(c) numbers (498, 0.88,
5.3) are regulatory and were **not** changed — only given one owner. Rule of
record: `CONVENTIONS.md` §7 (owners + demarcation + guards).

**Amendment (approved 2026-12-06, issue #447): the figures this entry moves
beyond ±0.1 %.** The entry first said Appendix A holds at ±0.1 % throughout.
It does not: the tests it was measured against already allowed more on these
figures, so none failed. Exact dynamic pressure is 0.080 % below `V²/295`, and
that reaches a printed figure three ways.

| Figure (Appendix A) | Printed | sloads | Gap | Beyond the 0.08 % |
|---|---:|---:|---:|---|
| Flap LE pressure, p201 | 0.545 | 0.5442 | −0.15 % | the page rounds 0.5445 up; the flap load takes 0.06 % (its `CLW` term does not scale with `q`) |
| Flap combined with gust, p201 | 819 | 817.9 | −0.14 % | the program's 818.5 printed as 819 |
| Flap slipstream factor, p201 | 1.407 | 1.4047 | −0.17 % | `1.15·88/60` is 0.068 % short of the exact knot and enters squared; 1.4066 printed as 1.407 |
| Up-aileron pressure, p200 | −0.323 | −0.3225 | −0.17 % | −0.3227 printed as −0.323 |
| Net wing root torsion, case 22 PHAA, p222 | −60,940 | −60,878 | −0.10 % | net = air + inertia: amplified by air/net, 1.30 |
| Net root `Sz`, `My`, case 138 TORS, p226 | 3,823; −46,283 | 3,819; −46,237 | −0.10 % | air/net 1.11 and 1.24 |
| Net root `Mx`, `My`, case 160 | 390,380; −48,306 | 389,966; −48,244 | −0.11 %, −0.13 % | air/net 1.32 and 1.63 |

Each is gated two ways in its own test: the widened band carries this entry's
cause in its `# band:` reason, and a second assertion holds the figure to the
band once the constant is accounted for. `test_flap.py` and `test_aileron.py`
replay FLAPLOAD.BAS and AILERON.BAS (Appendix C p450–454) with the programs'
constants and reproduce the page exactly; `test_net_loads.py` and
`test_rolling_conditions.py` put the air back on `V²/295` and close on the
printed net at ±0.1 %. The SELECT fuselage figure AFT UP BENDING (−6,390.3,
+0.20 %) closes to 0.00 % the same way.

---

### LANDLOAD's `BETA` carries the wrong sign on attitudes 2 and 3 *(approved 2026-08-29, issue #133)*

**Supersedes the "Considered and declined" decision of 2026-08-15** on the same
question (moved below, kept verbatim). That decision named legible printed output
as the condition on which it would resume; Appendix A supplies it — not in a
table, but in the manual's own **construction figures**.

`LANDLOAD.BAS` defines `BETA` as the resultant-to-FS angle, and Appendix A
**p234** ("3 WHEEL LEVEL LANDING") states the rule in the drawing:

```
GAMMA = ARCTAN K = 17.978
BETA  = GAMMA - GRD ANGLE = 17.978 - 4.057 = 13.921
```

with the lever arms drawn **axle to axle, normal to the RESULTANT**. The BASIC
writes `BETA = (GAMMA-GRA(1), +GRA(2), +GRA(3))`, applying that rule to the level
attitude only. Attitudes 2 and 3 take `+GRA` where the rule gives `−GRA` (their
reaction is normal to the ground, so `GAMMA = 0` there — the braked drag rides
the separate `.8·CP` term). Attitude 3 negates it back at **both** its use sites
(`BP` written longhand, `PHIM(7–9) = −BETA(3)`) and so comes out right; attitude 2
negates it at neither, so its lever arms *and* its `PHIM`/`PHIN` both carry it.

**The manual contradicts itself, and that is what makes this an adjudicable
deviation rather than a judgement against a printed oracle.** Appendix A **p235**
("BRAKED ROLL", CG 6) prints the ground-roll lever arms:

| | p230 table (program output) | **p235 figure** | corrected code |
|---|---|---|---|
| AP | 78.836 / 69.886 / 66.501 | **77.052** (CG 6) | 86.002 / 77.052 / 73.502 |
| BP | 14.311 / 23.260 / 26.646 | **17.760** | 8.810 / 17.759 / 21.310 |
| DP | 93.147 | **94.811** | 94.811 |
| CP | 42.981 | 42.981 | 42.981 — unchanged |

Flipping the one sign reproduces all three figure values exactly. `CP` is
untouched (it enters through `cos`, and is even), which is itself a check that
only the sign moved. The figure's `4522 lb` is `1.33 × 3400`, confirming the
weight the braked family runs at.

**Deviated-from values and corrected expectations.** The printed cells stay
transcribed in `tests/test_landing.py` (`_P231`/`_P232`/`_P233`); the corrected
ones sit beside them in `_CORRECTED`, each derived from Appendix A's own printed
formulas with the single substitution `BETA(2) = −GRA(2)` — never from the module
under test. Surface:

- **p230** — the ground-roll `AP`/`BP`/`DP` row (above). `CP` unchanged.
- **p231** — cases 13–15 (`VMP` +7.7/+8.8/+9.1 %, `VNP` −12.6/−10.7/−10.0 %) and
  25–33 (`VNP` −39.5/−25.0/−21.4 %). Cases 1–12 and 16–24 unchanged: their
  reactions are arm-independent.
- **p232** — cases 13–33, most of the table. The braked families rotate +14.2 %
  vertical / −18.7 % drag; the side families keep their vertical magnitude and
  their body drag **flips sign**, aft → forward.
- **p233** — cases 16–24 `PITCHP`, and 19–24 `YAWP`. `ROLLP` unchanged (`CP`).
- **p236** LGFACTOR and the level and tail-down families are untouched throughout.

**The independent witness.** The correction is confirmed by a quantity it does
not touch: the pre-closure residual pitching moment of the assembled ground case,
measured against LANDLOAD's *own* printed unbalanced moments. On `ga6_normal`
case 13 it falls from **−757.1 to −0.7 lb-in**, and `q̈` from −8.0e-5 to −7.4e-8.
A correct lever arm closes the case; the wrong-signed one was what the residual
had been reading. (`ch09_balanced_airplane.md` §9.5.)

**Physical claim, stated so it can be checked by eye.** In the 23.485 side
family the ground-line load is purely normal, so the entire body-frame drag
component *is* the rotation: it read **+186 lb aft** and now reads **−186 lb
forward**, which is what nose-up geometry demands. Positive `GRD ANGLE` is
**nose up** — the reading that reproduces both figures, and the one the entered
tail-down `+15` states plainly.

**Pins moved, none deleted.** `test_the_ground_roll_attitude_is_resolved_against_the_other_sign`
is **flipped** and renamed `test_rho_is_minus_the_ground_angle_in_every_attitude`
— `ρ == −GRA` in every attitude, exact, against `ground_angles` directly rather
than recovered from the case (the recovered form is self-consistent by
construction and structurally cannot see a sign error). The p230 arm oracle
re-pins to the p235 figure; the p231/p232/p233 page locks re-pin cell by cell via
`_CORRECTED`; `ch09_balanced_airplane.md` §9.5's worked example and the frozen Imperial
digest are re-generated with this entry cited. Assumption recorded on the gate:
the nose-up sense of `GRA` is derived on **tricycle** geometry, the only
arrangement the suite models.

Design note: [38](../25_notes/42_ground_frame_note.md) §1.15 (AGREED
2026-08-29), GF-1 / GF-2′ / GF-3″ / GF-4.

### LANDLOAD's airplane-datum lift term and moment transform carry the same wrong sign *(approved 2026-08-29, issue #134)*

**The same error, in the two places the #133 entry could not reach**, because
neither quantity was in sloads until GF-6 built it. Both are the *airplane-datum*
half of the printout, and both write the ground angle out longhand where the
physics wants a rotation:

```basic
FOR L=1 TO 6:   ND(L) = LF*SIN(GRA(1)/57.3) + (DN(L)+2*DM(L))/WL(L)
FOR L=10 TO 12: ND(L) = LF*SIN(GRA(1)/57.3) + DM(L)/WL(L)
RMOM = RMOMP*COS(GA) + YMOMP*SIN(GA)
YMOM = YMOMP*COS(GA) - RMOMP*SIN(GA)
```

**What is wrong.** The wing lift in a landing attitude is perpendicular to the
flight path: it is a **ground-line vertical**, and it enters the airplane's own
axes tilted by the same `ρ` every gear reaction is tilted by. With `ρ = −GRA`
(the #133 entry above, approved the same day) its body drag component points
**forward**, as sloads' own assembled deck has always applied it
(`balance/ground.py`, G-7a). `+LF·SIN(GRA)` puts it aft. The `RMOM`/`YMOM` transform is
the same statement about a moment vector: a clean rotation of **+GRA**, on every
attitude, where the force rows rotate by −GRA. A moment vector and a force vector
rotate identically under one change of frame, so the two cannot both be right.

**What sloads does instead.** Neither quantity restates a sign. `NV`/`ND` take
the lift as `frames.to_airplane_datum(LF, 0, ρ)` and the datum moments as
`frames.to_airplane_datum(YAWP, ROLLP, ρ)` — the rotation applied through the
case's own measured `ρ` (`frames.rotation_deg`, taken from the case's two
resolutions of one reaction). The corrected value is what a rotation gives; there
is no second place where a `+` could be typed for a `−`.

**Why it is believed, beyond the #133 argument it inherits.** Three checks the
correction did not aim at, and passes:

* **The tail-down family is unaffected — and the `.BAS` already agrees there.**
  Its line reads `−LF*SIN(GRA(3))`, which is exactly what the rotation gives, so
  cases 7–9 reproduce **all three printed cells exactly** (3.167 / 3.059 /
  −0.820). The manual is internally inconsistent, and one of its attitudes is
  right.
* **`NV` does not move on cases 1–12.** The vertical term is a cosine, which is
  even: a sign correction in the drag term cannot touch it, and it does not
  (printed 3.216, sloads 3.216).
* **`NR` is frame-invariant on the wheels-only families and stays printed.**
  Cases 16–18 keep 1.703 and 19–24 keep 1.330 to the printed digit while `NV`/`ND`
  move (1.238/1.170 → 1.413/0.951) — a rotation preserves a resultant, so a
  correction that broke this would be the wrong correction. The datum moments
  carry the same invariance: `|(ROLL, YAW)|` is preserved and `PITCH` does not
  move at all, which is the manual's own `PMOM = PMOMP`.

**Cells deviated from.** p232's NR/ND on cases 1–6 and 10–12 (the lift term
alone: 3.287/0.679 → 3.269/0.585 on case 1) and NR/NV/ND on 13–24 (those follow
their own force cells, already deviated under #133). p233's `RMOM`/`YMOM` on
every case with a rolling or yawing moment — 10–12 and 19–24. **No printed cell
is unlocked and the count does not fall**: the 72 factor cells join the page
locks in `test_landing.py` (`_P232_FACTORS`, deviations in
`_CORRECTED["p232_factors"]`, each derived from *this page's own force cells* by
the printed loops with the one substitution, never from the module under test).

Gates: `tests/test_landing.py::test_landload_p232_airplane_datum_load_factors`;
`tests/test_landing_deliverable.py` —
`test_the_datum_load_factors_are_the_printed_formula_on_the_printed_page`,
`test_case_1_and_case_16_lock_at_the_ruled_numbers`,
`test_the_datum_moments_are_a_rotation_of_the_printed_ground_line_ones`.

Design note: [38](../25_notes/42_ground_frame_note.md) §1.6 (OQ-1) and §1.13,
GF-6; the disposition §5.4 recommended — registered with the item that built it.

---

### WINGGEOM's strip sum goes closed-form *(approved 2026-08-30, in session)*

WINGGEOM divides a surface's span into `H` strips and sums `A = Σ C·DY`,
`MAC = Σ C²·DY / A` and the two first moments at strip mid-stations. `H` is an
input the manual **never prints**, so the printed figures carry whichever
discretisation each run used. Both edges are piecewise linear, so every one of
those integrals has an exact closed form on each interval between the edges'
breakpoints; `sloads.modules.wing_geometry.surface_properties` now evaluates
those instead of sampling.

**Why it was needed.** The GA6's Appendix A empennage went into the fixture on the
same day (h-tail p151, elevator p153, rudder p149, flap p145, tab p157, each with
its printed LE/TE coordinate table). At the fixture's `elements = 20` those
planforms read **0.2–1.0 %** off their own printed AREA/SIDE and MAC — the tail's
trailing edge has ten points with kinks 0.001 in apart, invisible to 3.66 in
strips. Closed-form integration puts **every** Appendix A surface within
**0.084 %**: wing 0.051, aileron 0.037, h-tail 0.044, stabilizer 0.014, elevator
0.084, elevator-aft 0.090, tab 0.015, rudder 0.067, flap 0.034. `elements` reverts
to what plan 09 T-1 calls it — the spanwise **load-station** count — and no longer
drives this calculation.

**What it costs, and it is not nothing.** For the *wing* the manual used `H = 20`,
and the 20-strip sum reproduces its printed figures far more closely than the
exact integral does: MAC 69.2464 against a printed 69.246 (0.0006 %) versus
69.2756 (0.042 %); area 13256.72 against 13257 (0.002 %) versus 13259.29
(0.017 %). We are therefore **further from the printed wing** and **closer to the
planform the manual drew**. The owner's ruling (in session, 2026-08-30) is that
the entered leading- and trailing-edge polylines are the input, and the printed
derived values are WINGGEOM's own output carrying its own error.

**Appendix A figures that moved.** The wing MAC's 0.042 % reaches the balance, and
five printed figures move with it. All are within the base method's own
uncertainty; the two stated in pounds are near-zero balancing loads where a
percentage misleads.

| Printed figure | Page | Printed | Now | Moved by |
|---|---|---|---|---|
| SELECT h-tail CHECKED MAN UP, total tail load | Critical H-tail Loads | 787.8 lb | 791.84 | +0.51 % |
| Case 202 rational balancing tail load | Ch 9 hand calc | 519.845 lb | 521.62 | +0.34 % |
| Case 202 centre of pressure | Ch 9 hand calc | 6.35 %MAC | 6.50 | +0.15 points |
| CG1 case 5 (MAN D) angle of attack | p180 | 1.56° | 1.5493 | **0.011°** |
| CG2 case 21 (STALL 1G) balancing tail load | p180 | −16 lb | −15.294 | **0.71 lb** |
| CG2 case 23 (MAN A) balancing tail load | p180 | −59 lb | −57.34 | **1.66 lb** |

**Amendment (approved 2026-12-06, issue #447): this entry's share of the first
two rows.** "Moved by" above is each figure's whole gap from the page, and the
wing MAC is only part of it. Re-running with the manual's 20-strip wing
properties in place of the closed form (measured for #304) leaves CHECKED MAN UP
at +0.37 % and case 202 at +0.13 %, so this entry accounts for **0.14** and
**0.22** points. The rest is not the planform: it is the V-n point the balance
is taken at. FLTLOADS accepts a balance with NZ within ±0.005 of its target and
a stall-line point with CL within 0.005 of stall, so the program and sloads stop
at different iterates inside those bands, and the exact constants (entry above)
move the Mach-limited speeds. The balance itself closes on the page: with Ch 9's
own inputs it returns 519.80 against 519.845
(`test_select.test_case_202_closes_on_the_manuals_own_inputs`). The same shift
of the 25 % MAC station, 0.016 in, is the whole of WTENV's forward-regardless
ballast station moving 70.97 → 70.751 (`test_weight_envelope.test_ballast_stations`).

The three p180 entries are gated in their own units rather than by percentage:
0.71 lb on a printed −16 reads as 4.4 % while being 0.02 % of the 3400 lb
airplane. `test_flight_envelope._PLANFORM_LT_ALLOW_LB` (1.8 lb) and
`_PLANFORM_ALPHA_ALLOW_DEG` (0.005°) carry them, each naming this entry.

**Self-pins re-pinned with this entry cited**, none page-cited: the frozen Imperial
digests (`tests/fixtures_imperial/digests.json`, all six examples — every channel
moves, since every deck carries a wing); `test_balance._UNSYMMETRICAL_SPLIT`
(≤ 0.019 %; the ATR42 and RJ do not move at all); `test_balance._LATERAL_CASE_NUMBERS`
(fin loads ≤ 0.012 %, but ga6 `p_dot` −26 % — that one is the *entered fin planform*,
not the integral: its load centroid sits 2.11 in below the derived rectangle's
half-span, so the roll arm fell 14.00 → 11.89 in); the closure `Izz` and roll
fraction for the RJ; ga6 VA 121.352521 → 121.340758 and VF 105.544396 → 105.534165;
the WTENV ballast stations and the aft-gross corner 85.11 → 85.09; the gear
report's §9.4 lift moment −2.383 → −2.3819; and `test_tail_geometry._FIN_ROOT` for
the three "fuselage-top" fixtures (≤ 0.0015 %).

**Authority:** `sloads/modules/wing_geometry.py` is hash-frozen for milestone
0.8.2 by design note 44 OR-13. The owner admitted this change under **OR-15** in
session on 2026-08-30, and the manifest hash in `tests/test_frozen_set.py` is
updated in the same commit.

### `FS 50 PERCENT HORIZ TAIL` prints the real station, not zero *(approved 2026-09-05, in session)*

The manual's **CRITICAL FUSELAGE LOADS** page (Appendix A p198) prints, in both
its pull-up maneuver blocks,

    FS 50 PERCENT HORIZ TAIL = 0

while its own tail-loads input echo, three pages earlier, states `FUS STA OF 50
PERCENT MAC OF HORIZ TAIL = 270.357` — the value `TailLoadsInput.xt50` carries
and every other consumer of `XT50` uses. sloads prints **270.357** in this
block, and this entry is the difference an analyst comparing against the page
will find.

**Why it is the original's print and not its arithmetic.** The unbalanced moment
printed immediately below it settles the question independently. `SELECT.BAS`
5210 computes

    PITCHMOMH5CASE = -(LT50UPTEUNCK - LT50) * (XT50 - XXCG(H5CASE))

and, with the page's own printed inputs — `LT50UPTEUNCK = -1346.496`, balanced
`LT50 = -113.6319`, `XCG = 73.09` — that expression returns **+243,203.9**
against a printed `243203.5` only when `XT50 = 270.357`. With `XT50 = 0` it
returns `-93,097`, which is not the printed number and is not close to it. The
checked block agrees: `-218.3436 × (270.357 - 72.64) = -43,169.9` against a
printed `-43170.23`. The original therefore computed with the real station and
printed a zero, which is a defect in its print statement rather than a modelling
choice — nothing downstream of the page depends on the printed cell.

**What moves.** Nothing computed. The value was never read from this cell by any
sloads code; the deviation is in what the oracle report's section 4.3 *prints*,
where the manual's zero would otherwise have to be reproduced verbatim beside a
moment that could not have come from it. Gated by
`tests/test_oracle_report_fuselage.py::test_the_fifty_percent_tail_station_is_the_entered_one_and_never_zero`,
which asserts both halves: the entered station is printed, and it is not zero.

**Authority:** owner's ruling in session, 2026-09-05, design note 44 §15 OR-112.

---

### 23.349(a)(2) other-side percentage — 75 % flat, not the manual's 70→75 % *(approved 2026-09-22, in session; shipped with design note 52, #306, 2026-09-25)*

The manual constructs the accelerated-roll condition (Ch 12 pp. 91–92, Ch 13
pp. 95–96) with the other wing at **70 % rising linearly with design weight to
75 % at 12,500 lb** — 71.03 % on the Appendix A airplane at 3400 lb — and
derives the unbalanced rolling moment as `(1 − p)` times condition A's root
bending: **149,043 lb-in** (p. 96, the case 160 input on p. 219). That is the
pre-1996 wording of the rule. **14 CFR 23.349(a)(2) as amended by Amdt 23-48
(61 FR 5144, 1996-02-09)** reads "assume that 100 percent of the semispan wing
airload acts on one side of the airplane and **75 percent** of this load acts
on the other side" for normal, utility and commuter, at every weight; the
acrobatic 60 % on conditions A and F is unchanged. The 1996 manual still
carried the older text.

**Correction.** The other-side percentage owner (note 52 D-52.1/D-52.11)
returns 75 % for normal, utility and commuter; the FLTLOADS `AC ROLL` load
factor becomes `0.875·n₁` at every weight (the `w ≤ 1000` branch retires with
the rule); the derived UNB on the Appendix A airplane is **128,619 lb-in**
(0.25 × 514,475). The 100 % side's air load — condition A's — is unchanged.
Moved figures, as implemented (#306; each stated in
`tests/test_rolling_conditions.py` beside the printed one): `AC ROLL` n_z
3.25 → 3.325 (case 20 LZW 10,637 → 10,882); at the printed condition A,
UNB 149,043 → 128,619, θ̈ −13.287 → −11.468 rad/s², WINGINER root Mxx
−124,095 → −114,286 at the printed factors. **SELECT's `ACRL` pick moves
altitude:** at the amended factor the CG2 `AC ROLL` points' LZW tie across
altitude to 0.13 % — inside the balance's own 0.5 % — and sea level (V-n case
40, CL 1.326 at 117.45 kt) takes the slot from the printed 12,000 ft point
(CL 1.328 → 1.361 there). Condition A at sea level is the case 22 air (CL
1.519, root 516,566), so the GA6 delivers UNB −129,142 and a governing-side
net root MX of **+400,817** against the printed +390,380 (+2.7 %: the
amendment's +2 % and the air point's +0.4 %). θ̈ is rad/s² — WINGINER prints
`THETADOT` unlabelled (p. 214/219) and `UNB·g/I_wxx` is 1/s²; the "deg/s²"
this entry carried at the amendment was a labelling slip. **The printed rows are not lost:** a test-built case 160 with
the manual's entered 149,043 holds WINGINER's and NETLOADS's Appendix A output
bit-for-bit (note 52 G-52.12), so the `.BAS` math stays oracle-locked under
either rule; the shipped `ga6_normal` fixture follows the amended rule
(D-52.12), and its Imperial digests moved once, at #306. Tests:
`tests/test_rolling_conditions.py` (`test_the_printed_case_160_is_held_by_a_test_built_case`,
`test_the_derived_unb_is_the_amended_quarter_of_the_root`,
`test_the_delivered_acrl_pick_and_its_numbers`); FLTLOADS case 20 at the
printed factor, `tests/test_flight_envelope.py::test_ac_roll_printed_row_holds_at_the_manuals_percentage`.

**Trail (note 52 §7):** the owner's docstring cites this entry and the
amendment; the affected `ConditionResult`s carry a `note`; `PROGRAM_SPEC.md`'s
FLTLOADS/SELECT/WINGINER rows and
[`00_theory_sources.md`](00_theory_sources.md)'s rolling-conditions row cite
it; the fragment states the digest wave. Sources: the regulation text
as amended (`reference/` copy to be added with the implementation);
`reference/FAR23Loads_Code.pdf` Ch 12 p. 91, Ch 13 p. 96, Appendix A pp. 219,
225.

**Authority:** owner's ruling in session, 2026-09-22 ("the oracle can be
updated to the later amendment"), recorded in design note 52 D-52.11.

---

### LGFACTOR's energy ratio is the gear factor, not the airplane load factor *(approved 2026-11-01, issue #401; design note 72)*

`LGFACTOR.BAS` (Ref 1 p483) computes

```basic
N = (W*V^2/(2*G) + W*(1-L)*(SSTRUT+STIRE)/12) / (W*(ETIRE*STIRE+ESTRUT*SSTRUT)/12)
PRINT "AIRPLANE LOAD FACTOR = "; N
PRINT "LANDING GEAR FACTOR = "; N-L
```

**What is wrong.** The denominator is the work done by the **gear force** over
the stroke. The numerator already credits the wing lift through `(1−L)`. So the
ratio is the peak gear force over the weight: the **ground reaction factor**
`n_j`. Printing it as the airplane factor and then subtracting `L` counts the
lift twice. **14 CFR 23.473(e)**, as Ref 1 prints it on p125, fixes the
relation: *"The ground reaction load factor may be equal to the inertia load
factor minus the ratio of the above assumed wing lift to the airplane weight"*,
which gives `N = n_j + L`. McMaster's own `LANDLOAD.BAS` line 100,
`NAP=NLG+LF` (Ref 1 p467), states the same relation, so the manual is
internally inconsistent.

**What sloads does instead.** `landing_load_factor` returns
`gear_load_factor = ratio` and `airplane_load_factor = ratio + L`. The ratio's
arithmetic is unchanged.

**Why it is believed.** Three checks that do not use the equation all find the
ratio equal to the gear factor:
- **A closed-form single-mass drop**, an oleo-like gear integrated to first
  maximum compression: ratio 4.9999 against `F/W` 5.000 at L = 0.667.
- **sgear's ATR trailing-link main gear**: the ratio is within 3–6 % of `n_j` at
  L = 0, 0.667 and 1.0, and the simulated `N − n_j` is 0.90–0.95 × L.
- **sgear's Daniels A-6 rig**: −5.9 % at L = 1.0.

Design note 72 §1.2 carries the numbers. **Lomax** (*Structural Loads Analysis
for Commercial Transport Aircraft*, AIAA 1996, read 2026-11-01) states the
relation with the gear reaction as the measured quantity: `nz = 1 + 2·VMG/MLW`
(Eq. 6.20, p83) and `VMGr + VMGl + VNG = nz·W − L = W(nz − 1)` with `L = W`
under 25.473(a)(2) (Eqs. 6.25–6.26, p86) — `N = n_j + L` at `L = 1`. He does
not carry the efficiency balance itself.

**Cells deviated from.** p236 only. The printed `N 3.0951` is now asserted
against the corrected **`NLG`**. The printed `NLG 2.4281` is kept as a comment.
The corrected `N` is 3.7621. **p230 to p233 do not move**: `ga6_normal` runs
LANDLOAD at its entered `N = 3.167` (note 40 LF-9), and the entered value
governs.

**Delivered effect.** On fixtures where the energy value governs, the gear
reactions rise by the factor `ratio / (ratio − L)`:
- `baron_58`: +24.7 % vertical and +16.8 % main drag;
- the three ATR-class fixtures, cleared to the energy value by the owner's
  ruling (note 72 Q3): +18.6 % against their former entered 2.67.

Gates: design note 72 G-72.1 (energy-balance closure) and G-72.2 (p236 with the
printed column kept).

**Authority:** owner's ruling in session, 2026-11-01, recorded in design note 72
§5 Q1.

---

---

### Subroutine 10000: two fits of one figure, one per surface *(approved 2026-12-06, issue #453)*

The large-deflection effectiveness factor `EF` is a polynomial fit of Dommasch,
Sherby & Connolly, *Airplane Aerodynamics*, fig 12:3 (p384). SELECT.BAS and
ONENGOUT.BAS both list it as subroutine 10000, with the **same** 0.20 and 0.40
area-ratio curves and **different** 0.15 and 0.30 curves. Against the figure
(digitised; `test_one_engine_out._FIG_12_3`) ONENGOUT's curves fit within
about 1 % in `EF` on the 0.30 curve; SELECT's 0.30 curve is about 15 % low and
loses a quarter of the effectiveness by 10°, where the book has the curves
near linear to 15°.

**Ruling.** `sloads.modules._vtail.EF_CURVES` holds both, and the caller names
the surface:

- **The one-engine-out march uses ONENGOUT's own curves.** This is the listing
  and the figure; it is not a deviation. Before #453 the march ran on SELECT's
  curves, which understated the governing fin load: the ATR fixture then shipped, VD (limit)
  19,079 → 20,413 lb (+7.0 %), `baron_58` 2,109 → 2,164 lb (+2.6 %).
- **SELECT's elevator keeps SELECT's own curves**, although they follow the
  figure less well. The printed Appendix A unchecked-manoeuvre loads were
  computed with them, and the GA6's elevator area ratio (0.444) is past the
  chart's last curve, where `EF` is a linear extrapolation neither fit has data
  for and SELECT's gives the larger load. Moving the elevator to ONENGOUT's
  curves would lower those loads 7–8.5 %.

- **SELECT's static rudder conditions read neither.** Their factor stays the
  entered `rudder_large_deflection_factor`, 1.0. SELECT.BAS as listed calls the
  subroutine for the rudder without setting the deflection, and the printed
  p199 fin loads (591 total, 167 on the rudder) correspond to a factor of
  1.009; at 1.0 sloads is 0.91 % below them and conservative against the
  chart, which gives 0.58 at the GA6's 30° and area ratio 0.353.

The method, with figures, is theory chapter 5 §Control-surface effectiveness.

**Guards.** `test_the_rudder_chart_is_onengouts_own_listing`,
`test_the_rudder_chart_closes_on_dommasch_fig_12_3`,
`test_selects_elevator_curves_are_the_listed_ones_and_sit_below_the_figure`
(all `tests/test_one_engine_out.py`).

### The airplane's inertia comes from its distributed masses *(approved 2026-12-26, design note 86, #487)*

Three tail loads need the airplane's pitch or yaw inertia. The manual estimates it:
SELECT takes `Iyy = 0.44·W·LF²/12g` (Reference 1 p. 75) "rather than the precise Iyy
calculated by the program WTONECG.BAS", and two slender rods for `IZZ` (`SELECT.BAS`
8884), one value for every weight; ONENGOUT takes one entered `IZZ`.

`weight.inertia_basis` `distributed`, the default, takes instead the tensor of the masses
the balanced case of the same loading carries, for the loading each condition is assessed
at, and marches the engine failure at every FLIGHT loading. The manual's route is
`rod_estimate`. `ga6_normal` is on it, so every Appendix A figure is unchanged at ±0.1 %.

The rod is not conservative everywhere: its `Iyy` is 0.76 of the distributed one for a light
loading of `concept_regional_jet`. Nor does more yaw inertia move the engine-out fin load
one way: on `atr42_300` it raises VC and VD and lowers VS.

**Authority.** The prescribed quantity of 23.423(b) is a pitch *acceleration*; on the
distributed basis the assembled airplane has it, and on the manual's it has 28 to 38 %
more on `ga6_normal`. **Guards.** `tests/test_airplane_inertia.py`; the yaw half is
`tests/test_engine_out_cases.py::test_the_closure_yaw_is_onengouts`.

### The wing panel mass acts where the wing item is entered *(approved 2026-12-31, issue #508)*

WINGINER puts the wing panel's mass on the 50 % chord line (`WINGINER.BAS` line 790,
`C50X(L)=XF(L)+.5*CE(L)`, Reference 1 Appendix C), wherever the weight data base says the wing is. The balanced set and the
LRA deck centre the same strips on the entered wing row's own CG, because the item owns
where the mass is (design note 86 D-86.5, D-86.13). One case id then carried two wing
torsions: the wing files on the manual's line, the deck's cards on the item.

The wing chain now takes the entered position too: the strips keep WINGINER's spanwise
shape and move, as one, onto the mass state's `WING` `PANEL` rows' CG, in station and in
waterline (`mass_points.panel_mass_offset`, applied by `wing_inertia.state_units`). A
state with no panel row keeps the manual's line. Shear and bending do not move.

`ga6_normal` enters its wing row 0.66 in forward of and 1.49 in below the 50 % chord
line's centre, so its wing torsions leave Appendix A: the case 22 net root torsion
(p. 222, −60,940 lb-in) was delivered as −61,446 when this was approved, 0.9 % more
nose-down; since #527 put each wing case on its V-n point's factors it is −61,435
(chapter 4, *Worked example*). On `atr42_300`
the row is 17.8 in forward of that line, and the file's W-01 root torsion differed from
the deck's by 81,706 lb-in with the opposite sign.

**Authority.** The owner's ruling of 2026-12-31 on the whole-program review's finding;
note 86 R-5, "the distributed model is the mass model throughout". **Guards, two.** The
departure comes from the input and from nothing else: (1) with the wing row entered on
the 50 % chord line the printed torsions are reproduced, `tests/test_net_loads.py::
test_net_loads_case22_matches_appendix_a` and the rolling cases of
`tests/test_rolling_conditions.py`, with `tests/test_wing_inertia.py` on WINGINER's own
entry; (2) the delivered difference is the panel's inertia through the two shifts,
predicted outside the fold, `tests/test_net_loads.py::
test_the_delivered_case22_torsion_departs_by_the_panel_weight_times_its_shift`. The file
against the deck: `tests/test_wing_panel_position.py`.

### The side gust's lateral mass ratio follows 23.443(c) *(approved 2026-12-31, issue #510)*

14 CFR 23.443(c) (1-1-16 edition, Amdt 23-48, p. 228) prints the lateral mass ratio as
`μgt = [2W / (ρ c̄t g avt Svt)] · (K/lvt)²`: the airplane's effective mass at the fin is
`Izz/l² = m(K/l)²`. `SELECT.BAS` (Reference 1 Appendix C p. 447, near line 8910)
**divides** by `(K/l)²`, with the remark "REGULATIONS INCORRECT SINCE 1978", and the
printed side gust (Appendix A p. 199, 604 lb) follows the program.

sloads delivers the regulation's form (`select.lateral_mass_ratio`). The program's gives a
ratio of several thousand, which pins the alleviation factor at its 0.88 limit whatever
the yaw inertia; the regulation's is of order 100, so the inertia counts. The fin's side
gust load falls: `ga6_normal` 604.2 to 585.7 lb, `baron_58` 1015.8 to 971.1,
`atr42_300` 7612.2 to 7327.6, `concept_regional_jet` 7086.9 to 6889.7. The condition is
cited as 23.443(c), the paragraph that prints the formula; Appendix A's lettering, (b),
is an earlier amendment's.

**Authority.** The regulation's own text, read at the page cited; the owner's ruling of
2026-12-31. **Guards, two.** `tests/test_select.py::
test_the_programmed_side_gust_reproduces_appendix_a` reproduces the printed 604 lb with
the program's form, so the page is explained and the departure is the form alone;
`test_the_delivered_side_gust_is_23_443_c_by_hand` scores the delivered load against a
hand evaluation of the regulation.

### The body's load on the wing takes off everything the wing carries *(approved 2026-12-31, issue #519)*

SELECT's fuselage load on the wing is `LZW − NZ·WW`, `WW` the wing's own weight
(Reference 1 Ch 9 p. 198). On the manual's airplane the wing carries nothing but itself
and the expression is the body's load. With fuel in the wing or engines on it, it leaves
their weight on the body, which the body beam does not carry: the printed value stood
44 % (`atr42_300`) and 89 % (`baron_58`) above the wing reaction of the same case, and
the point it picked as MAX DOWN LOAD ON WING was not the one where the body puts most
on the wing.

sloads takes off everything the wing carries in the point's own loading: its structure,
the fuel in it, and the engines and gear mounted on it (`select.wing_carried_weights`).
The published value is then the body beam's reaction, and MAX DOWN LOAD ON WING is
searched on it. A point whose loading cannot be derived takes off the wing's empty rows
only and says so. The two aft bending searches keep the manual's proxy.

`ga6_normal`'s data base holds a 330 lb wing group, "Wing, outboard", where the page's
`WW` is the stand-in 0.09 × 3400 = 306 lb, so its three fuselage loads leave Appendix A
p. 198 by 24 lb times the load factor: 13,347.6 printed, 13,254.6 delivered (0.7 %).

**Authority.** The owner's ruling of 2026-12-31; the body beam of Reference 1 Ch 15
p. 103, which excludes the wing's masses. **Guards, two.** `tests/test_select.py::
test_critical_fuselage_conditions_match_appendix_a` scores the manual's expression, at
the picked points, against the page; `test_the_delivered_fuselage_load_leaves_the_page_
by_the_wing_group_alone` holds the delivered difference to those 24 lb.
`tests/test_fuselage_load_on_wing.py` holds the value to the body beam's reaction on
every example.

### The checked pull-up's unbalanced moment is nose-up positive *(approved 2027-01-01, issue #529 item 23)*

SELECT publishes the pitching moment each manoeuvre tail load leaves unbalanced about the
CG (Reference 1 Appendix C, `SELECT.BAS` 5210, 5262, 5410, 5560; Appendix A p. 198,
blocks 4 and 5). The unchecked pair negates the increment, `-(LT50UPTEUNCK - LT50) ·
(XT50 - XCG)`; the checked pair does not, `L5T · (XT50 - XCG)`. For a down increment
aft of the CG the two therefore carry opposite signs: the printed unchecked pull-up is
+243,203.5 lb-in and the checked one -43,170.23, under one heading.

sloads states the moment in the sstandards sense, **+My nose up** (sstandards
`CONVENTIONS.md`), as `-ΔF · (XT50 - XCG)` for every case, `ΔF` the unbalanced tail
force, up positive. The unchecked values do not move. The checked pair changes sign and
keeps its magnitude: `ga6_normal`'s checked pull-up is delivered +43,205 lb-in against
the printed -43,170.23 (the 0.08 % is the exact-constants entry above), `atr42_300`'s
HT-05 +1,163,613 against -1,163,613 before. The moment is a reported value: no load set,
deck card or applied file reads it. In the same change the report's pull-up table prints
the unbalanced increment as total less balanced, so its force columns add.

**Authority.** The owner's ruling of 2027-01-01, in session, with the sign taken from
sstandards. **Guards, two.** `tests/test_tail_split_pipeline.py::
test_select_s_unbalanced_moment_is_the_printed_one` asserts the corrected value, the
printed figure kept beside it; `::test_a_down_tail_load_pitches_the_nose_up_in_every_case`
holds the sign on all four manoeuvre cases. `tests/test_oracle_report_fuselage.py::
test_the_unbalanced_moment_reproduces_the_printed_page` still reproduces the printed page
with the program's expression, so the departure is the sign alone.

## Withdrawn from scope

**A third category, and not a deviation.** The entries above say *the manual's
number is wrong and here is the right one*. These say *the manual's number is
right and this tool does not produce it* — the replication's scope is narrowed,
deliberately and on the owner's directive, and the printed figure stands
uncontradicted. They are registered here because the effect on a reader is the
same: an Appendix A output that no test reproduces, which without a record looks
like a regression or an oversight. Each entry names the printed value it is
declining to compute, so that number can never be mistaken for one this project
found fault with.

### MACHLIM flutter-clearance MFC / V(FC) *(withdrawn 2026-08-26, issue #79)*

`MACHLIM.BAS` computes `MFC = 1.2·MD` and its per-altitude `V(FC) = MFC·a·√σ`,
and this port reproduced both — Appendix A p160 prints **MFC 0.4836** for the
worked example, which the oracle test asserted to ±0.1 % until this date.
**Both are removed from the tool.**

Flutter substantiation is **14 CFR 23.629**, not a design load: nothing in this
suite sizes structure to MFC, and a flutter clearance speed presented among
design speeds invites the reading that it is one. The symbol makes that worse
rather than better — a Part 25 audience reads `VFC`/`MFC` as **§25.253's**
maximum-speed-for-stability-characteristics pair, a different quantity under a
different definition, so the same three letters name two things and the tool
printed the one it was not about. Removed on the owner's directive (C210-19,
escalated to full removal at the 2026-08-23 Cessna 210 build review) from the
calc, the report series and workbook column, the Speed–Altitude chart and the
theory document.

**Unaffected and still oracle-locked:** MNE = 0.9·MD (never-exceed, printed
0.3627) and the V(MC)/V(MNE)/V(MD) lines. **Not a VF finding:** every `VF` in
the code and docs is the 23.345 design flap speed — audited alongside this
removal and found free of flutter conflation, which is the other half of #79 and
closes verified-correct.

---

## Considered and declined

An oracle question raised, examined and **answered "replicate as printed"** is
recorded here too. The register exists so a deviation is never accidental; a
decision *not* to deviate is worth the same protection, or the same question
gets re-litigated by whoever next reads the source and thinks it is a bug.

### LANDLOAD's ground-roll attitude resolves at `+BETA(2)` *(declined 2026-08-15 — replicate as printed)*

> **SUPERSEDED 2026-08-29 by the approved deviation above** (issue #133). Kept
> verbatim: the decision was correct on the evidence it had, and its own stated
> reopening condition is what reopened it. What it could not know is that the
> legible output would be a *construction figure* contradicting the program's own
> table, not another table.
>
> **What met the reopening condition**, per [design note
> 38](../25_notes/42_ground_frame_note.md): the p231–233 tables read legibly
> when rendered at 200 dpi, bypassing the OCR layer; the Appendix C `.BAS` lines
> are confirmed verbatim; and a second instance of the same sign error was found
> in the datum load-factor lift term. The deviation that replaced this decision,
> and the pin at `ρ = −GRA` on every attitude, are stated in the approved entry
> above. **Everything below this banner is the 2026-08-15 text unchanged** and
> describes the code and the pin test as they stood under that decision.

`LANDLOAD.BAS` resolves each case's wheel resultant into airplane axes through
`PHIM`, and the three attitudes do not carry the ground angle with the same sign:

```
L=1 TO 6, 10 TO 12: PHIM(L) = BETA(1)                  ' BETA(1) = GAMMA - GRA(1)
L=7 TO 9:           PHIM(L) = -BETA(3)                 ' BETA(3) = GRA(3)
L=13 TO 18:         PHIM(L) = ATN(.8)*57.3 + BETA(2)   ' BETA(2) = +GRA(2)
L=19 TO 24:         PHIM(L) = BETA(2)
```

so the ground-line→airplane-datum rotation comes out `ρ = −GRA` in the level and
tail-down attitudes and `ρ = +GRA` in the ground-roll one. The contact patch is
the rolling radius below the axle **along the ground normal**, so the geometry
implies `−GRA` throughout; where the manual differs, its own statements about one
case differ with it. The 23.485 side family's `ROLLP = ±0.83·W·CP` is built on a
**contact-line** arm and its `YAWP = ±0.83·W·BP` on an **axle** arm resolved
through `BETA(2)`: on `ga6_normal` those are 2·GRA(2) = 9.45° apart and no single
rigid rotation of the assembled case reproduces both. The braked-roll family's
pitch carries the same difference (0.6–3.2 % of `PITCHP`).

**Decision (user, 2026-08-15): keep the manual's convention — this is a faithful
replication.** No deviation is taken, `modules/landing.py`'s `phim` block stands
as ported, and the assembled ground cases 13–24 continue to apply their reactions
in the frame LANDLOAD resolved them into. The reasons the bar is not met here:
the airplane-datum `VM`/`DM` have **no legible printed oracle** in the bundled
PDF (the p231–233 wheel-load table is OCR-garbled), so the case rests on a
geometry argument rather than on a figure or an authoritative external reference
of the kind AC 23-19A supplied above; the affected quantity is an intermediate,
not a regulation being encoded wrongly; and the exposure is narrow — `GRA(2)` is
zero on `concept_regional_jet`, the ATR fixture and `dhc8_dash8`, leaving
`ga6_normal` and `cessna_210` as the only fixtures where the question exists.

**What held the decision in place** (while it stood — this entry is superseded,
and the pin below went with it). The state was pinned, not assumed: the test then
named `test_the_ground_roll_attitude_is_resolved_against_the_other_sign` — since
flipped and renamed
`tests/test_gear_report.py::test_rho_is_minus_the_ground_angle_in_every_attitude`
— asserted `ρ = −GRA` per attitude on all five gear fixtures **and `+GRA` on the
ground-roll one**, so a silent change to either went red and landed on this entry.
G-6's rotational gate compares each moment line in the frame LANDLOAD's own arm
is built in and says which; the braked family's pitch line is bounded at 5 % with
this as the named cause. Should a legible Appendix A/B or a `LANDLOAD.OUT`
surface, this entry is where the question resumes.

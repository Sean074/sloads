# Chapter 7 — Engine-Mount Loads (ENGLOADS)

## Scope

The structural design loads an engine mount must sustain under 14 CFR Part 23 Subpart C:
23.361 (engine torque and the vertical load beside it), 23.363 (side load) and 23.371
(gyroscopic loads). The `engine` module (`sloads/modules/engine.py`) is ported from
ENGLOADS.BAS (Reference 1, the engine-mount chapter). The regression oracle is Appendix A,
the GA single's Continental IO-520-BB installation; Appendix B (the twin turboprop) is not
in the available copy.

The engine-mount family derives entirely from its own FAR conditions, evaluated at
prescribed powers and factors, with no V-n down-select for the mount loads themselves.
The balanced LRA deck carries each condition as a delivered V-n parent scaled to its FAR
pairing, plus these mount loads. The 23.367 one-engine-out condition, though titled
"unsymmetrical loads due to engine failure", delivers a vertical-tail load and is in
[chapter 5](ch05_empennage_loads.md); the deck carries it with the engine pair's thrust
and windmill drag beside the fin.

**Units.** The calculation runs in the original program's Imperial units: torque ft-lb,
force lb, length in, inertia slug-ft². The values in this chapter are LIMIT loads, and so
is every deliverable: the safety factor is stated beside each load and applied nowhere
(`docs/10_standard/CONVENTIONS.md` §3).

**Sign convention (preserved from ENGLOADS).** The engine-mount reaction torque is reported
negative; "clockwise from the pilot's view is positive" for rotor RPM and stoppage torque.
The sign and truncation conventions preserved from the original are `CONVENTIONS.md` §5.

## Method

Code: `modules.engine.run`

The module always evaluates three conditions per engine; a turbopropeller adds three more.
On the Part 25 basis (`Project.is_part25`; turbopropeller only) it appends the
non-duplicative Part 25 cases (`reference/14CFR_Part25_engine_torque.md`).

### Shared quantities

Every condition is built from a small set of quantities computed once per engine.

**Combined propeller and engine weight.** The propeller and engine are one rigid mass hung
on the mount:

```
PPWT = prop_weight + engine_weight        [lb]
```

**Combined centre of gravity (XPP, YPP, ZPP).** The weight-averaged CG of propeller and
engine, per axis. ENGLOADS truncates each coordinate to three decimals
(`INT(x*1000)/1000`); sloads keeps the truncation because it affects compared figures:

```
XPP = trunc3( (prop_weight·prop_x + engine_weight·engine_x) / PPWT )
```

and likewise for Y and Z. Every vertical and side load below is applied at this point.

**Engine torque from horsepower.** For a reciprocating engine the mean shaft torque comes
from rated power and RPM:

```
T = HP · 33000 / (2π · RPM)               [ft-lb]
```

at the take-off rating (`TOTORQ`) and the max-continuous rating (`CONTTORQ`). A
turbopropeller supplies its mean torque directly (`max_engine_torque` for take-off,
`cruise_torque` for max-continuous).

**Torque multiplication factor.** The design torque is the mean torque times a factor for
the peak-to-mean ratio of the firing impulses (a four-stroke engine with fewer cylinders
fires less often per revolution, so the ratio rises):

| Engine | Factor |
|--------|--------|
| Reciprocating, ≥5 cylinders | 1.33 |
| Reciprocating, 4 cylinders | 2.0 |
| Reciprocating, 3 cylinders | 3.0 |
| Reciprocating, 2 cylinders | 4.0 |
| Turbopropeller | 1.25 |

(`reciprocating_torque_factor` and `TURBOPROP_TORQUE_FACTOR` in `sloads/constants.py`,
ENGLOADS.BAS lines 320 to 328.)

### The FAR conditions

| Function | FAR | Applies to | What it produces |
|----------|-----|-----------|------------------|
| `condition_361_a1` | 23.361(a)(1) | all | factor × mean take-off torque + 75 % limit maneuver vertical load |
| `condition_361_a2` | 23.361(a)(2) | all | factor × max-continuous torque + 100 % limit vertical load |
| `condition_363`    | 23.363(a), (b) | all | lateral (side) load, independent of other flight loads |
| `condition_361_a3` | 23.361(a)(3) | turboprop | propeller-control-malfunction torque (1.6 × 1.25 × mean take-off torque) |
| `condition_361_b1` | 23.361(b)(1) | turboprop | torque from sudden engine stoppage |
| `condition_371_b`  | 23.371(b) | turboprop | gyroscopic pitch and yaw moments at max-continuous RPM |

#### 23.361(a)(1): take-off torque and 75 % vertical

```
n        = 0.75 · limit_load_factor              (vertical load factor)
V_down   = n · PPWT                              [lb], applied at the combined CG
torque   = factor · mean_takeoff_torque          [ft-lb], reported negative
```

The factor on the take-off torque is an approved correction (Assumptions and limitations).

#### 23.361(a)(2): max-continuous torque and 100 % vertical

```
n        = limit_load_factor                     (full vertical load factor)
V_down   = n · PPWT                              [lb]
torque   = factor · max_continuous_torque        [ft-lb], reported negative
```

#### 23.363: side load

A lateral load on the mount, independent of the flight loads, applied at the CG:

```
n_y      = max( limit_load_factor / 3 , 1.33 )
side     = n_y · PPWT                            [lb]
```

#### The turbopropeller conditions

- **23.361(a)(3), propeller-control malfunction:** `torque = 1.6 · 1.25 ·
  mean_takeoff_torque` (= 2.0 × mean), with 1 g vertical. The base limit take-off torque
  carries 23.361(c)'s 1.25 turbopropeller mean-torque factor, as (a)(1) does (an approved
  correction); the 1.6 malfunction factor multiplies on top.
- **23.361(b)(1), sudden stoppage:** the propeller (and any compressor or turbine rotors)
  sheds all its angular momentum over the stop time `Δt`:
  ```
  torque = I_prop·(ω_prop/Δt) + Σ I_rotor·(ω_rotor/Δt)
  ```
  where `ω = RPM · 2π/60`. `I_prop` is the measured value if supplied, else the
  blades-only thin-rod approximation `I = m·L²/3`; rotors default to a solid disk
  `I = ½·m·r²`.
- **23.371(b), gyroscopic loads:** the spinning propeller and rotor angular momentum
  `T = Σ I·ω` (at max-continuous RPM, signed: clockwise from the pilot's seat positive,
  the propeller's term by `prop_direction` and each rotor's by its signed rpm) crossed
  with the airframe rates gives a pitching moment `Myy = 2.5·T` (2.5 rad/s yaw) and a
  yawing moment `Mzz = 1·T` (1 rad/s pitch). Both rates act in either direction, so all
  four sign combinations are enumerated, each combined with a steady 2.5 g vertical load
  and the thrust. A combination's signs are the airplane's rates, the same state on every
  engine. In the balanced deck each combination applies every engine's couples and thrust
  at once.

### The gyroscopic thrust

Code: `modules.engine.gyro_thrust`, `modules.engine.ideal_static_thrust`

23.371(b) asks for maximum continuous thrust. `gyro_thrust` is its one owner, for 23.371(b)
and 25.371 both. With `max_cont_hp` entered it is that power over `VSF`, bounded by the
ideal static disc:

```
T_ideal = (2·ρ·A·P²)^(1/3)
```

`ideal_static_thrust` is that bound: FLAPLOAD.BAS sub 500's momentum equation
(Reference 1 Appendix C), `P = ρA(U1 − V)(U1 + V)²/4` with `T = ρAU1²/2`, at V = 0. An
ideal disc makes less thrust at every V > 0 and a real propeller less than the ideal, so no
propeller of the diameter absorbing the power exceeds it at any speed. With `max_cont_hp`
blank the thrust is ENGLOADS's printed `max_engine_torque·ω/VSF` (take-off torque at
η = 1), labelled as such, and the condition's note says when it exceeds the bound: the
manual's PT6 example (Reference 1 Ch 19 p120) prints 4484.7 lb, above its 101 in disc's
3792 lb. A record with no propeller disc is not bounded.

## Assumptions and limitations

- **The propeller and engine are one rigid mass** at their combined CG; the mount sees
  the loads at that point.
- **The combined CG is truncated to three decimals**, as ENGLOADS does, because the
  printed figures depend on it.
- **The propeller's inertia, when not entered, is its blades alone** as thin rods
  (`m·L²/3`), and a rotor's is a solid disk (`½·m·r²`).
- **`π` is `math.pi`**, not the listing's 3.1416, which moves the printed figures in about
  the sixth significant digit, inside the ±0.1 % oracle tolerance.
- **The turbopropeller conditions have no printed oracle.** Appendix B is not in the
  available copy, so 23.361(a)(3) is formula-checked and 23.361(b)(1) closure-checked,
  not locked to a printed figure.

### Approved corrections: 23.361(a)(1) and (a)(3)

Two entries of [`02_approved_corrections.md`](02_approved_corrections.md) stand against
the printed source: *23.361(a)(1) takeoff-torque factor* and *23.361(a)(3)
turboprop-malfunction mean-torque factor*.

McMaster's manual paraphrases 23.361(c) narrowly, as applying only to the (a)(2)
max-continuous case, and leaves the (a)(1) take-off torque and the (a)(3) malfunction
torque unfactored. That paraphrase encodes the Amendment 23-26 drafting error. Per
AC 23-19A the omission was non-conservative (lower loads); the corrected 23.361(c)
(restored by Amendment 23-45) directs the mean-torque factor onto the limit engine torque
considered under all of paragraph (a). sloads applies it to both take-off-derived cases:

- **(a)(1):** `factor × mean take-off torque`. IO-520-BB: 1.33 × 554.39 = 737.34 ft-lb,
  where the manual prints the unfactored 554.39. For a turbopropeller the result
  (1.25 × mean take-off torque) is identical to 25.361(a)(1)(i). The manual's 554.39
  stands as the printed "mean takeoff torque" in `test_361_a1`.
- **(a)(3):** the malfunction torque's base, the "limit engine torque corresponding to
  takeoff power and propeller speed", is the same quantity as (a)(1), so 23.361(c)'s 1.25
  turbopropeller factor applies before the 1.6 malfunction factor:
  `torque = 1.6 × 1.25 × mean take-off torque` (= 2.0 × mean). The manual and ENGLOADS.BAS
  (`TTP = 1.6*ENGTORQ`) apply 1.6 × mean only. With no printed Appendix B output, (a)(3) is
  formula-checked (`test_361_a3_applies_mean_torque_factor`).

The FAA User's Guide §17.2.1 prints the post-1994 CFR text of 23.361(c), which directs the
mean-torque factor onto all of paragraph (a): independent corroboration that the manual's
narrow paraphrase is the defect, not the regulation.

## Worked example

The reciprocating example of Appendix A, the GA single `ga6_normal`, as shipped (the same
inputs as `tests/fixtures.py::io520bb`):

| Input | Value |
|-------|-------|
| Engine type | Reciprocating, 6 cylinders |
| Limit load factor | 3.8 |
| Engine weight / CG | 505 lb @ (22.0, 0.0, 92.0) in |
| Propeller weight / CG | 74 lb @ (−10.0, 0.0, 100.0) in |
| Take-off rating | 285 HP @ 2700 RPM |
| Max-continuous rating | 265 HP @ 2500 RPM |

**Shared quantities.** `PPWT = 74 + 505 = 579` lb. `XPP = (74·(−10) + 505·22)/579 = 17.91`
in, `YPP = 0`, `ZPP = (74·100 + 505·92)/579 = 93.022` in: the point Appendix A p229 prints
as "APPLIED AT X,Y,Z". The factor is 1.33 (six cylinders). The mean take-off torque is
`285·33000/(2π·2700) = 554.39` ft-lb and the mean max-continuous torque
`265·33000/(2π·2500) = 556.72` ft-lb.

**23.361(a)(1).** `n = 0.75·3.8 = 2.85`, `V_down = 2.85·579 = 1650.15` lb, torque
`1.33·554.39 = 737.34` ft-lb, reported −737.34.

**23.361(a)(2).** `n = 3.8`, `V_down = 3.8·579 = 2200.2` lb, torque
`1.33·556.72 = 740.44` ft-lb, reported −740.44.

**23.363.** `n_y = max(3.8/3, 1.33) = max(1.267, 1.33) = 1.33`, side load
`1.33·579 = 770.07` lb.

Each load is its load factor times the one weight `PPWT`, and each torque the factor times
its mean torque: the invariants the printed figures are checked against first. They match
Appendix A p229 within ±0.1 %, the take-off torque apart, which is the approved correction
above (the page prints 554.39). The deliverable load-case CSV and the exported deck carry
the same LIMIT values with the 1.5 factor of safety stated beside them and not applied;
the load factors and the CG are not loads and state no factor.

```check
shown("ga6_normal", "engine", "loc_x", condition="takeoff")  ->  17.91
shown("ga6_normal", "engine", "loc_z", condition="takeoff")  ->  93.022
shown("ga6_normal", "engine", "vertical_load_factor", condition="takeoff")  ->  2.85
shown("ga6_normal", "engine", "fz_vertical", condition="takeoff")  ->  1650.15
shown("ga6_normal", "engine", "mean_takeoff_torque", condition="takeoff")  ->  554.39
shown("ga6_normal", "engine", "mx_mount_torque", condition="takeoff")  ->  -737.34
shown("ga6_normal", "engine", "fz_vertical", condition="max continuous")  ->  2200.2
shown("ga6_normal", "engine", "max_continuous_torque", condition="max continuous")  ->  556.72
shown("ga6_normal", "engine", "mx_mount_torque", condition="max continuous")  ->  -740.44
shown("ga6_normal", "engine", "side_load_factor", condition="side load")  ->  1.33
shown("ga6_normal", "engine", "fy_side", condition="side load")  ->  770.07
```

**The gyroscopic thrust on a turbopropeller.** On `atr42_300` (1,700 hp max-continuous,
156 in propeller) power over `VSF` is 9,239 lb, above the ideal-disc bound of 8,203 lb, so
the bound is the thrust. The invariant is that the thrust never exceeds the bound. No
printed figure exists for this airplane.

```check
from sloads.modules.engine import gyro_thrust, ideal_static_thrust, resolved_engines
from sloads.constants import FT_LB_S_PER_HP
eng = resolved_engines(example("atr42_300"))[0]
gyro_thrust(eng)[0]  ->  8203
ideal_static_thrust(eng.max_cont_hp * FT_LB_S_PER_HP, eng.prop_diameter_in)  ->  8203
```

## Validation

**Oracle.** The reciprocating conditions are held to Appendix A p229 at ±0.1 %: the
combined weight and CG (all three components), the mean torques, the factored torques, the
vertical and side loads (`tests/test_engine.py`). The gyroscopic thrust on ENGLOADS's basis
is held to the manual's PT6 figure (`test_gyro_thrust_matches_manual`), and the propeller
inertia to the manual's hand calculation (Reference 1 Ch 19 p119).

**Closure and formula.** 23.361(a)(3) is formula-checked
(`test_361_a3_applies_mean_torque_factor`); 23.361(b)(1) closes on `I·ω/Δt` summed over the
propeller and rotors (`test_361_b1_closes_on_the_angular_momentum_formula`); the gyro
thrust never exceeds the ideal-disc bound
(`test_gyro_thrust_never_exceeds_the_ideal_disc_bound`). The Part 25 supplement is formula
against formula.

The per-module status is [`VALIDATION.md`](VALIDATION.md) and
[`../60_guide/SCORECARD.md`](../60_guide/SCORECARD.md); the `engine` row of
[`00_theory_sources.md`](00_theory_sources.md) holds the detail. What the chapter said of
its own history is in the [record](../90_record/68_ch07_engine_loads_record.md).

## Sources

- Reference 1 ([MCMASTER-1996]) the engine-mount chapter; Ch 19 p119 (propeller inertia)
  and p120 (PT6 gyro thrust); Appendix A p131 and p229 (the IO-520-BB oracle); Appendix C
  ENGLOADS.BAS (lines 320 to 328, the torque factors) and FLAPLOAD.BAS sub 500 (the
  momentum equation).
- 14 CFR 23.361(a)(1), (a)(2), (a)(3), (b)(1), (c); 23.363(a), (b); 23.367; 23.371(b);
  25.361(a)(1)(i); 25.371. Amendments 23-26 and 23-45; AC 23-19A
  (`reference/AC_23-19A_engine_torque.md`); FAA User's Guide §17.2.1. Part 25 engine
  torque: `reference/14CFR_Part25_engine_torque.md`.
- [`02_approved_corrections.md`](02_approved_corrections.md): *23.361(a)(1) takeoff-torque
  factor*; *23.361(a)(3) turboprop-malfunction mean-torque factor*.
- Decisions: the ±0.1 % oracle tolerance with `math.pi` is Decision 3; the deck's engine
  cases are design note [66](../25_notes/66_engine_and_oei_deck_cases_note.md) (each
  combination applying every engine at once, D-66.4a); the gyro combinations' signs as the
  airplane's rates are #319; the gyro thrust and its ideal-disc bound are #408; the Part 25
  basis is design note [80](../25_notes/80_certification_basis_note.md).

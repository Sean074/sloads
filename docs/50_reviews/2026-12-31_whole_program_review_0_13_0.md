# Whole-program review before the 0.13.0 cut: calculation, data flow and delivered output

**Date:** 2026-12-31 · **Baseline:** `dev/v0.13.0` @ `0a8f9900` · **Issue:** #501 ·
**Method:** `docs/10_standard/CODE_REVIEW_PROCESS.md` §8, whole-program review. No code was
changed and no reviewer wrote in the tree.

## 1. How it was run

Four slices, each read by three reviewers that did not see each other's work or the
implementation sessions, on three different models: twelve reviewers. Each was given the
repository, the standards, the sources in `reference/` and a slice brief, and no list of
what to expect. A finding two reviewers raised independently stands. A finding one reviewer
raised went to a verifier on a different model, asked to refute it with its own
reproduction: 19 such findings, 18 confirmed (four at a lower severity), one refuted as
already covered by #489.

| Slice | Question | Airplanes |
|---|---|---|
| Technical | Does each method compute what its cited source says? | the methods of `METHODS.md`, by priority of what changed since 2026-11-01 |
| Numeric | Are the delivered numbers right, scored outside the code? | `ga6_normal`, `atr42_300` |
| Data flow | One owner per value; does the program return a guess (#477)? | all five examples, with edited copies |
| Output | Is the package consistent, labelled and honest about its limits? | `ga6_normal`, `atr42_300`, imperial and SI |

**Severity as applied.** `[CRITICAL]`: wrong on a shipped example as delivered. `[MAJOR]`:
wrong only with an edited or blank input, or a false statement or a broken standard with no
wrong load value. The rest are in the collector.

## 2. Result

**The LRA deck's load values were found right on every shipped example**, with two
qualifications below. Six reviewers summed the cards independently: all 189 subcases of the
two airplanes close in six freedoms, and all 481 assembled cases of the five examples close
to rounding; the deck's case set equals the case index; each case states its factor and the
factor is applied nowhere; the SI package is the imperial one converted (134,000 cells and
35,000 cards, no mismatch). The qualifications: the tail torsion of the two
checked-manoeuvre cases (#506), and the side gust, 3 to 5 % high against the
regulation while equal to the printed oracle (#510).

The defects are in the package's CSV files, in the report's tables and statements, and in
what the program does with an edited or blank input.

### 2.1 `[CRITICAL]`

| Issue | Finding | Independent reviewers | What is affected |
|---|---|---|---|
| #504 | engine_applied_loads.csv gives zero gyroscopic My and Mz in three of the four sign cases | 5 | package file |
| #505 | engine_applied_loads.csv states Fx, Fz and Mx opposite to its own axes, the report and the deck | 5 | package file |
| #506 | Checked-manoeuvre tail increment (23.423(b)) is on the 25 % chord load; Reference 1 uses the 50 % | 2 | package, report, deck tail torsion |
| #507 | baron_58 fuselage cases F-02, F-04, F-51 and F-53 are delivered with every weight row aboard, 69 % too heavy | 1, verified | package, report |
| #508 | Wing torsion differs between wing_applied_loads.csv and the deck for one case id | 1, verified | package against deck |
| #509 | Fuselage beam puts the tail load off the trim station; concept_heavy aft bending 26 % low | 3, verified | package, report |

### 2.2 `[MAJOR]`

| Issue | Finding | Independent reviewers | What is affected |
|---|---|---|---|
| #510 | Side gust lateral mass ratio divides by (K/l)² where 14 CFR 23.443(c) multiplies; the departure is unrecorded | 4 | package, report, deck (3 to 5 % high) |
| #511 | Part 25 paragraphs incomplete after #498: one_engine_out.csv and deck comments cite Part 23 | 5 | package file, deck comments |
| #512 | Mass-properties table gives lumped-item inertias under a "distributed" header, 27 to 66 % low | 4 | package, report, `mass` target |
| #513 | Report appendices D and E say an applied-load row is the deck card; no row matches a card | 3 | report, file headers |
| #514 | A stored envelope slice in the project file is used as it stands after the inputs change | 2 | all, on such a file only |
| #515 | A blank physical input is read as zero or replaced, and a load is delivered from it with no message | 3 | all, on an incomplete project only |
| #516 | LIMIT or ULTIMATE is decided from the factor's value 1.0, not from the load type's class | 1, verified | labels, on an edited factor only |
| #517 | Fin root table leaves out the T-tail load while its wording says it is what the root carries | 1, verified | report |
| #518 | Horizontal tail root table prints the port side only and does not name it; handed cases read 19 to 71 % low | 1, verified | report |
| #519 | "Total fuselage load on wing" leaves wing fuel on the body; two report tables differ by 44 % | 1, verified | report; choice of the F-01 point |
| #520 | Report says "no usable fuel is entered" and lists zero-fuel cases as run, against its own case index | 1, verified | report |
| #521 | Infeasible-state flags (note 73 D-73.9) reach neither the report nor the deck | 2, verified | report and deck, by omission |
| #522 | One-engine-out and tab read the entered VC and VD, not the design speeds; a blank VD drops the governing case | 1, verified | deck and package, blank or low VD only |
| #523 | Whole case families vanish from the LRA deck with no statement when an input is missing | 1, verified | deck, missing input only |
| #524 | wing_applied_loads.csv holds the right wing only, with half the centre row, and does not say so | 1, verified | package file |
| #525 | fuselage_applied_loads.csv carries the wing carry-through reaction as an unnamed ordinary row | 1, verified | package file |
| #526 | aileron_loads.csv files the up-aileron load under W-50 with the down-aileron factor; the report says W-51 | 1, verified | package file |
| #527 | An entered wing case speed or CL moves the wing files and not the deck, under one case id | 1, verified | package against deck, entered case only |
| #528 | An edited safety factor does not reach the report's engine-out tables or its fixed prose | 1, verified | report, edited factor only |

### 2.3 The rest

The `[MINOR]` and `[NIT]` findings are the collector #529. Numbers for items
already open went to them as comments: accelerated roll (#440, #14), the printed report's
reduced project (#489), and the sweep for returned guesses (#477: 2,029 sites in twelve
patterns classed; the guesses demonstrated are #515).

## 3. Rulings asked of the owner

| Issue | Question |
|---|---|
| #508 | Wing torsion: the wing chain takes the item's chordwise position as the deck does (note 86), or the deck returns to the half-chord line, or the difference is intended and stated |
| #510 | Side gust: correct to 23.443(c) as an approved deviation, or keep SELECT.BAS's form and record it |
| #506 | Checked manoeuvre: follow the printed 50 % chord split, or keep the 25 % chord and record it; and its severity, since no governing value moves |
| #509 | Fuselage tail station: the trim station, as the deck, or the 25 % chord station stated |
| #519 | "Total fuselage load on wing": take every wing-carried mass off, which moves the F-01 pick, or keep the manual's quantity and say what it leaves on the body |

## 4. Checked independently and found correct

Merged across the twelve reviewers (three a slice) and the four verifiers, 2026-12-31, tree `dev/v0.13.0` at `0a8f9900`. "p." is the printed page of Reference 1 (`reference/FAR23Loads_Code.pdf`) unless marked PDF. "Reading" means a term-by-term comparison with the source, with no number. Where two reviewers scored the same check, the worst difference is given.

### Slice 1: technical (method against its source)

| Check | Source | Expected | Got | Difference |
|---|---|---|---|---|
| SELECT checked-manoeuvre magnitude `39 n (n-1.5)/V`, arm `(XT50-XCG)/12` | Ch 9 p. 74; SELECT.BAS | ga6 totals -671.46 / 787.78 | -671.2 / 791.8 | 0.04 % / 0.5 % (the second inherits the balanced load) |
| SELECT horizontal tail: balanced, unchecked, gust, unsymmetrical; elevator load | Ch 9 pp. 71-72; listing pp. 434-449 | same terms and signs | same | reading |
| H-tail gust increment `KG·UDE·V·ST·AHT·(1-36·AW/57.3/ARW)/498`; UDE 50 to 25 and 25 to 12.5 fps, 20,000 to 50,000 ft | SELECT.BAS lines 5560-5590, 5870 | same | same | reading |
| Unsymmetrical tail, `PC = 100 - 10(n-1)` capped at 80 | listing lines 6010-6180; registered correction | same | same | reading |
| SELECT fin: sudden rudder, yaw to sideslip, 15° yaw; side gust form `KGT·UDE·V·AVT·SV/498`, `KGT = 0.88μ/(5.3+μ)` | listing pp. 438-449 | same | same (the μ term is #510) | reading |
| SELECT fuselage picks, "AFT UP BENDING" | subroutine 4000; p. 435 | same | same | reading |
| Appendix A chordwise split, rows other than conditions 7 and 8 | p. 237 (PDF 232) | printed LT25 / LT50 | within 3 lb | pass |
| Rod inertias `Iyy = 0.44·W·LF²/(12g)`; Izz default | p. 74; listing line 8880 | same | same | reading |
| TAILDIST chord stations | pp. 82-83 | same | same | reading |
| ONENGOUT march, moment, thrust and drag; fin sense; load classes | listing pp. 492-493; 25.367 extract | same | same | reading |
| Engine-out march at a tenth of the step | own march | - | 0.2 to 1.9 % | step size |
| Engine torque and side load: 23.363 `max(n/3, 1.33)`; 1.25 and 1.6 torque factors; gyroscopic rates 2.5 and 1 rad/s; 25.361(a)(3) at 1 g | regulation extracts | same | same (turbofan: collector) | reading |
| Ideal static thrust, ATR 1700 hp at 101.2 ft/s | momentum theory by hand | 9,239 lb; static bound 8,203 lb | same | 0 |
| Engine-failure factors: VC ultimate at 1.0, VD limit at 1.5 | 25.367 extract | same | same | reading |
| `structural_speeds`: `VD ≥ 1.25 VC`; Mach margin 0.07, floor 0.05; `n = 2.1 + 24000/(W+10000)` capped 3.8; -0.4n; VA = VS√n | 25.335(b) extract; Ref 1 | same | same | reading |
| T-tail induced roll `0.3·q·S_H·b_H·β` | AC 23-9 ¶5a p. 3 | same, senses add per ¶5d | same | reading |
| Rolling unbalanced moment | Appendix A | -149,043 lb-in from 514,475 at 71.03 % | reproduced | 0 |
| Aileron deflections with speed; flap slipstream `P = ρA(U1-V)(U1+V)²/4` | pp. 91-96; pp. 109-110 | same | same | reading |
| LANDLOAD weights, reactions, factors, pitch moments, cases 1-24; `N = n_j + L` | listing lines 820-2880; 23.473(e), p. 125 | same | same (approved correction #401) | reading |
| `fuselage_moment` | `reference/fuselage_pitching_moment.md` | same | same | reading |
| `rigid_body` relief `f = -w(n + ω̇×r)`, tensor, parallel axis; `mass_points` strip inertia; `wing_variants` root torsion transfer; `body_loads` signs; `trim_tail_set` | hand derivation; note 86 D-86.5, D-86.8 | same | same | reading |
| `mass_points.mass_properties`, ATR, eight loadings | own sums | aft gross 36,817 lb, 390.800 in, 164,251 and 352,057 slug-ft² | equal to the printed digits | 0 |
| Placed mass closes on the rows, 26 loadings of 5 fixtures | own sums | 0 | \|ΔW\| 0, \|ΔX\| ≤ 1.4e-14 in, \|ΔZ\| ≤ 2.8e-14 in | 0 |
| Fuel tank centroid and strips | own 200,000-step integration | x 389.8793, y 217.0018 in; second moment 11,032.7 in² | same; 11,011.6 | 0; 0.19 % |
| Assembled cases of all five examples (481), loads summed independently | zero acceleration in six freedoms | 0 | about 1e-15 | none |
| Modelled centroid against entered CG, same cases | equal | - | within 0.23 in x, 0.43 in z (`baron_58`) | small |
| Body beam closure residual, 28 cases | 0 | - | ≤ 6e-9 lb or lb-in | none |
| Safety factor table: no default factor; unregistered load type refused; override needs a positive finite factor | note 90 | same | same | reading |

### Slice 2: numeric (delivered numbers, scored outside the code)

| Check | Source | Expected | Got | Difference |
|---|---|---|---|---|
| Deck equilibrium, ga6, 67 subcases, six resultants | statics | 0 | max 0.0018 lb, 0.16 lb-in | pass |
| Deck equilibrium, ATR, 122 subcases | statics | 0 | max 0.019 lb, 6.7 lb-in | pass |
| Deck cards on clean nodes = mass deck × one rigid field (ga6 40, ATR 95 flight cases) | own mass deck sum | 0 lb | max 0.0005 and 0.005 lb | pass |
| ga6 mass, all items | p. 137 | X 84.99936, Z 92.57932, Ixx 5,566,051, Iyy 9,534,613, Izz 14,002,901, Ixz 622,634 | 84.99947, 92.57894, 5,566,066, 9,534,656, 14,002,930, 622,619 | ≤ 0.003 % |
| ga6 CG4 from items | own sum | W 2063, x 73.0924, z 90.7249, Ixx 4,854,239, Iyy 7,249,949, Izz 11,385,499 | equal | 0 |
| Weight and CG from mass deck MASSSETs, ga6 4 and ATR 8 cases | project rows | e.g. 3400 at 85.10, 93; 36,817 at 390.80, 142.96 | equal | 0 |
| ga6 wing geometry | Appendix A | S 184.125 ft², MAC 69.246, XLE 63.641, XW 80.953 | 184.157, 69.276, 63.619, 80.937 | ≤ 0.04 % |
| ga6 V-n, 276 rows; ATR 552 power-off (1,032 with power on) | FLTLOADS equations, own solver | - | ga6 LZW ≤ 22 lb (0.17 %), LT ≤ 1.5 lb; ATR LZ ≤ 196 lb of about 80,000, LT ≤ 16.2 lb | pass (the q constant) |
| `(LZW + LT)/W = NZ`, every row, both projects | statics | equal | max 0.0050 | source's tolerance |
| ga6 CG1, 0 ft, STALL +N | p. 179 | V 115.0, α 14.69, M 25,128, LZW 12,404, LT 517, DX -1962 | 115.1, 14.67, 25,097, 12,392, 517, -1967 | ≤ 0.25 % (constants, registered) |
| Gust load factor, ga6 56 rows and ATR 208 | Pratt, own | ga6 5.8046, -2.7996; ATR 3.5109 | 5.805, -2.80; 3.51 | within 0.009 |
| ga6 gust PMAA load factor; F-04 load factor | pp. 194-199 | 4.2419; 5.8087 | 4.246; 5.805 | +0.1 %; -0.1 % |
| ga6 tail loads HT-01 to HT-08 | pp. 195-197 | 519.85, -613.92, -1397.8, 1227.24, -671.46, 787.78, 908.59, -1292.8 | 522, -613, -1401, 1226, -671, 792, 910, -1292 | ≤ 0.5 % |
| ga6 HT-10 to HT-13, flaps down | pp. 195-197 | -96.6, -1030.1, -473.6, -1249.8 | -98, -1029, -475, -1249 | 1.4 lb; ≤ 0.3 % |
| ga6 HT-09 | printed -1112 | approved 23.427 correction | -1204 | approved |
| ga6 HT-03 I·α | printed | 243,203.5 | 243,779 (deck 243,751) | 0.2 % |
| ga6 fin VT-01 to VT-04 | p. 199 | 591, -92, -526, 604 | 586, -98, -526, 604 | VT-01 -0.85 %: rudder factor 1.0 by ruling #453 (own 585.7) |
| ga6 fuselage F-01 to F-03 | pp. 194-199 | 13347.6, 12569.6, -6390.3 | 13356, 12559, -6403 | ≤ 0.2 % |
| ga6 wing W-01 at y = 5.025 | p. 222 | Sz 5837, Sx -1025, Mxx 455,555, Mzz -81,483, Myy -60,940 | 5832, -1024, 455,138, -81,417, -60,878 | ≤ 0.1 % |
| ga6 W-01 torsion moved to the LRA (40 % chord) | own transfer | 25,008 (and 24,935 from own Schrenk) | 24,990 | 0.07 % to 0.3 % |
| ga6 W-06 at the root | p. 222 | Sz 3823, Mxx 282,393, Myy -46,283, Mzz 1842 | 3819, 282,133, -46,237, 1839 | ≤ 0.1 % |
| ATR wing roots W-01, W-07, W-26, W-29, W-06 | own Schrenk air load and inertia | W-01 35,262 lb / 7,067,078 / 132,010 lb-in | 35,336 / 7,084,946 / 131,473 | ≤ 0.33 % of the peak over all stations |
| Deck wing cut against the station table | Appendix B rows | ga6 W-01 Sz 4524, Mxx 306,320 | 4532, 306,857 | +0.2 %; ATR symmetric flaps-up within 0.4 % |
| ATR HT-02 elevator and total; HT-11; HT-05 increment | own balance | -27.65 deg, -3,437 lb; -3,982; 2,455 | -27.59, -3,430; -3,983; 2,455 | ≤ 0.2 % |
| ATR HT-07, HT-08 gust | own | 8,938, -9,465 | 9,054, -9,580 | +1.3 % (own downwash detail) |
| ATR fin VT-01 to VT-04 | own | 7,255; -10,708 fin part; -8,237; 7,612 | 7,247; -10,702; -8,233; 7,612 | ≤ 0.1 % |
| ATR engine out VT-30: thrust, windmill drag, yaw rate, fin load | own | 1,846 lb, 14,091 lb, 4.28 deg/s, 16,318 lb | 1,845, 14,110, 4.28, 16,324 | ≤ 0.2 % |
| ATR VT-31, VT-32 | own, no feather | 24,052; 6,221 | 23,651; 6,197 | -1.7 %; -0.4 % (feather credited, note 74) |
| Deck air by component against select.csv, ATR tail, fin and engine out | select.csv | HT-03 -9061, VT-01 7247, VT-30 -16,324 | -9060.9, 7246.6, -16,324.0 | ≤ 0.26 % |
| ga6 engine mount | p. 229 | vertical 1650.15, 2200.2; side 770.07; EM-02 torque -740.44 | 1650.1, 2200.2, 770.1, -740 | pass (magnitudes) |
| ga6 EM-01 torque | 554.39 × 1.33 (approved correction) | 737.3 | 737 | pass |
| ATR engine torques EM-01, 02, 04; stoppage EM-05; gyroscopic EM-06 | own | 10,937.5 / 7,500 / 17,500; 24,478; 30,598 and 12,239 ft-lb | 10,938 / 7,500 / 17,500; 24,473; 30,590 and 12,236 | ≤ 0.03 % |
| ga6 aileron, flap, tab | pp. 200-202 | 271.44, -180.96; 629, 819; 84.62 | 272, -181; 629, 818; 85 | pass |
| ga6 landing LG-01, 02, 04, 07 resultants | p. 231 | nose 1879, main 3305; 2706 / 2892; 4245; 4038 | 1878.6, 3305.5; 2705.7 / 2892; 4244.7; 4037.5 | ≤ 0.02 % |
| ga6 LG-01 moment about the CG; total | statics | 0; 8489 | 2 lb-in; 8489.6 | pass |
| ga6 LG-13, LG-14 nose reaction | p. 231 prints 1,714 and 2,044 | own statics 1,476 and 1,804 | 1,498 and 1,825 | approved correction #133; +1.5 % from own |
| ATR LG-01 vertical; braked roll | 2.3755 × 36,155 | 85,884 | 85,884.6; 48,967 | 0.02 % |
| Fuselage: ga6 F-02 at station 22.0, deck cut against table; ATR at x = 410 | own cut | -3,433 lb, -17,558 lb-in; F-01 -14,081 lb, -3,437,682 | -3,439, -17,580; -14,101, -3,434,541 | ≤ 0.2 % |
| Roll: `p_dot`, UNB | own 3×3 solve | 9.131 rad/s²; 0.25 × 516,566 | 9.127; -129,142 | 0.04 % |

### Slice 3: data flow (one owner, no guess)

| Check | Expected | Got |
|---|---|---|
| One owner of the safety factor: all 103 load types of `atr42_300` edited to distinct factors, every SF column of 25 data files scanned | no unedited value | 0 found; 163 index rows and 122 deck cases, 0 mismatches (the report's engine-out tables aside, #528) |
| Safety factor overrides, 13 load types on ga6 | each reaches the applied file, deck and module file | all but the aileron pair (#526) |
| Case identity: deck case map against case index (id, SID, CG, run, altitude, configuration) | equal | `atr42_300` 122/122, `ga6_normal` 67/67, `baron_58` 92/92; 289 applied cases, 709 load-case ids, 281 deck subcases, no difference in factor, altitude or subcase number |
| Mass state per case: `BalancedCaseResult.weight_lb` against the loading of that name | equal | relative difference 0 on 114, 84 and 59 cases |
| Run order: 23 modules forwards and backwards, deck before and after | identical | identical; the project is unchanged |
| Wing chain against selection, root bending, `atr42_300` | equal | PHAA 7,084,946, TORS 2,973,746, ACRL 6,252,511 lb-in, equal to the pound |
| Flaps-down identity: landing coefficient set renamed | labels only | no load moves |
| Units, ATR deck imperial against SI: 22,778 card keys | 4.448222; 112.9848 | FORCE 4.448219 to 4.448225; MOMENT 112.9847 to 112.9849 |
| Physical constants | one owner | `constants.py` only |
| Refusals that hold | named error or warning | unknown override load type, unknown category, misspelt keys, power-on with no `max_cont_hp` or `prop_diameter_in`, NaN in a mass item |
| Part 25 paragraph in the case index (#498) | VT-30 states 25.367(a)(2) | it does |

### Slice 4: output (what the stress team receives)

| Check | Expected | Got |
|---|---|---|
| Deck subcases against the index's assembled column, both directions, both unit systems | equal sets | ga6 67/67, ATR 122/122 |
| Case ids unique | no repeats | ga6 92 rows, ATR 163 rows, none |
| Deck equilibrium from the cards | about 0 | ga6 0.0018 lb / 0.16 lb-in; ATR 0.019 lb / 6.7 lb-in; SI 0.076 N / 750 N·mm |
| Stated pre-closure residual | within the stated 2.5 % | ATR max 2.42 % of n·W, stated per case |
| SI package = imperial converted | 0 mismatches | ATR 98,456 cells, ga6 36,163 cells, 0 at 2e-6 |
| SI deck = imperial deck converted | equal | ga6 12,550 and ATR 22,778 cards, worst 1e-6; MAT1 and PBAR converted; SI channel N, mm, N·mm, t (GRAV 9806.65) |
| Mass deck Σ CONM2 × g per MASSSET | stated weight and CG | all 8 ATR and 4 ga6 states (36,817.0 lb at x 390.8); OEW deck 23,550 lb |
| LRA mass deck mass, CG, inertia against its own statement | equal | at most 4e-7 relative |
| SF and paragraph per index row against `safety_factors.csv` and `load_types.LOAD_TYPES` | equal | 0 mismatches; 103 of 103; ATR 159 × 1.500 and 4 × 1.000 (VT-30, VT-33, HT-24, HT-27); ga6 92 × 1.500 |
| SF in each deck case comment against the index | equal | 189 of 189 subcases |
| `-ULT` marker | ultimate rows only | VT-30 and VT-33 rows only |
| Deck Nz, run, CG, altitude against `vn_conditions.csv` | equal | at most 0.006 on Nz |
| `landing_gear_applied_loads.csv` against deck gear grids, 21 cases each project | equal | forces identical, moment within 42 lb-in in 2.9e7 |
| `gear_loads.csv` transfer moment LG-01 by hand | -247,583 | -247,582.8 |
| Fin root moment with the tip set, VT-30, summed from the CSV | 1,772,484 | 1,772,483 |
| Grid coordinates, applied CSVs against deck | equal | at most 0.002 in |
| `wing_loads.csv` root against Appendix B station 1 | equal | equal |
| Torsion axis named on every torsion row | named | "LRA 40% chord", "fuselage loads reference axis", "n/a (point load)" |
| Report limitations against `LIMITATIONS.md` | no claim of a missing case | none found; deck header states "not a complete Part 25 load set" |
| Manifest | sha256 of every file | all match; no unlisted or missing file in four packages |
| ga6 pull-up summary | PDF p. 193: -1397.8; 243,203.5 | -1401; 243,779 (0.24 %) |

## 5. Not reached

Technical: `net_loads`, `wing_inertia`, the Schrenk core of `airloads`, `gear_loads`,
`mach_limit`, the `weight_*` modules, `export.lra_model`, the v-tail chart fits, Part 25 VF
against 25.335(e). Numeric: an independent ATR span-load distribution, fuselage shear and
bending from the mass deck, power-on rows, control-surface loads, a solver run of the deck.
Data flow: the sweep of #477 classed the sites of `report/` and `validation.py` by file role,
not one by one. Output: `baron_58`, `concept_heavy` and `concept_regional_jet` in full, the
compiled PDF, the figures against their CSVs, the GUI's exports.

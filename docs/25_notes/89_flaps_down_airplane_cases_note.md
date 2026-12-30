# Flaps-down wing and tail conditions become airplane cases (design note 89; #491)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: SHIPPED 2026-12-29** (#491), reviewed independently against §6. Where the result differs:
G-89.5's `BAL UP EXTENDED` is 1.2 lb off the printed −96.62, over 0.4 % of so small a load; D-89.9's
warning uses DATCOM's ±0.053 alone; the ATR's aft root bending is 236,277 lb-in, not §3's 227,544,
because its drag set is integrated from the section data; and G-89.3's 6 % holds for `ga6_normal`
only, the ATR's flap load being 13 to 17 % under a lifting line in root bending.
**AGREED 2026-12-29** by the owner: Q1 to Q6 (§7), and D-89.10 with its 10 %
chord extension and the change to the ATR's flap panel loads. **Corrected 2026-12-29 (owner):** D-89.5's ids
are `W-26` to `W-29`, not `W-11` to `W-14`, which notes 77, 78 and 79 had reserved. The hand-authored
band becomes `W-20` to `W-25`, and a seventh hand-authored wing case is refused by name.

**Scope.** With a landing coefficient set and landing section data entered, sloads computes the
flaps-down wing load, selects the critical flaps-down wing conditions, and assembles them and
SELECT's flaps-extended tail conditions as balanced airplane cases in the LRA deck.

Out of scope: flap panel loads (FLAPLOAD, unchanged); en-route flaps, 25.345(c); the dynamic gust
of 25.345(a)(2) (#432); flaps with aileron or sideslip; and whatever §7 rules out.

Conventions: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md) §1 (axes, signs), §3 (loads LIMIT).

**Correction to #491 and #163.** Both say Appendix A prints no flaps-down span load. It does:
[MCMASTER-1996] pp. 171-179 is the landing run of AIRLOADS for the reference airplane. The method
gap is smaller than filed: the existing code reproduces it once it is given the landing inputs.

## 1. Assumptions that stop holding

| Today | After |
|---|---|
| A wing has one set of section data (`twist`, `profile_drag`, `section_cm`) | Two: clean and landing. The V-n point's configuration chooses |
| `wing_air_set`, `wing_variants._assess` and `net_loads` read the wing's one aero row | They ask one owner for the row of that point |
| `trim_tail_set` is always given `xtc` | `xtf` for a flaps-down point: 7.7 in on `ga6_normal`, 1.5 % of `n·W·MAC` at 2 g, over the 1 % gate |
| The residual gates divide by `n·W` | Zero at MAN 0G VF. Flaps-down cases divide by `max(abs(n), 1)·W` |
| The wing search reads clean condition families only, as SELECT.BAS does | It gains four flaps-down slots |
| A flaps-extended condition is never assembled (note 88 D-88.7) | Assembled when landing section data exist; otherwise listed, with that as the reason |
| Zero-g and negative-gust flaps-down points sit near −12 deg angle of attack | The body-axial clamp (note 20 D-4) may act on them; each clamped case is stated and gated by its own number |

## 2. Theory and sources

| Item | Equation or rule | Source |
|---|---|---|
| Span load | Unchanged: `c·cl = CL·additive + basic`, `basic = (mo/2)(ac − Awo)·c`. A flap moves `ac` over its span, so its lift is in `basic` and in `Awo` | [MCMASTER-1996] Ch 7 pp. 45-47 |
| Section moment | The deflected section's own `cm` over the flap span, about the quarter chord. This is the added wing torsion | [MCMASTER-1996] p. 49 (data), p. 175 (used) |
| Edge fairing | A cosine over a distance L each side of the flap edge | [MCMASTER-1996] p. 47; not used in Appendix A, p. 173 |
| ATR section lift | `Δcl = 2π·ηδ·αδ'·δf·(c'/c) + cl0·(c'/c − 1)`, flap with a fixed vane; zero-lift shift is `Δcl` over the section slope | [TORENBEEK-1982] Eq. G-8, G-9, Fig. G-6 p. 532, as coded and cited in sprelim |
| ATR section moment | `Δcm = Δcl·[0.25 − 0.44·(c'/c)]` about the quarter chord, slotted flaps | [AFWAL-TR-83-3048] Eq. 6.1.2.1-a p. 6.1.2.1-4, Fig. 6.1.2.1-35a p. 6.1.2.1-35; mean error 9.8 % on 25 double-slotted tests, p. 6.1.2.1-32 |
| ATR section drag | `Δcd` of a flap with a fixed vane | [TORENBEEK-1982] Eq. G-46, Fig. G-20 p. 544, as coded in sprelim |
| Envelope | 2.0 g manoeuvre; ±25 fps gusts at VF. Sloads' 0 g corner is FLTLOADS' | 14 CFR 23.345(a); 25.345(a) |
| Thrust, slipstream, pitch acceleration | May be taken as zero for the airplane as a whole | 14 CFR 23.345(c) (61 FR 5144); paragraph (d) in the older text Reference 1 prints, p. 109 |
| Part 25 extras | Slipstream and a 25 fps head-on gust at `n` ≤ 1; 1.5 g at MTOW, landing flap | 14 CFR 25.345(b), (d) |
| VF, Part 25 | ≥ 1.6 VS1 take-off flap at MTOW, ≥ 1.8 VS0 landing flap at landing weight | 14 CFR 25.335(e)(3) |

The regulation text was read from the eCFR on 2026-12-29 (Part 23 as of 2017-01-03, Part 25 as of
2026-07-01) and goes into `reference/` with step 1. 25.345(d) is inside the 2 g envelope, which
already runs at every FLIGHT weight.

## 3. Measured (prototypes at `ef9105e6`; not in the tree)

**Against the printed oracle, `ga6_normal` with Appendix A's landing data:**

| Quantity | Printed | sloads |
|---|---|---|
| Wing zero-lift angle `Awo`, p. 173 | 13.56389 | 13.56389 |
| `c·cl` basic, 20 strips, p. 173 | | worst 0.0001 % |
| Section `cl` at wing CL 1.91, 20 strips, p. 174 | | worst 0.0006 % |
| Wing CM, p. 175 | −0.3327 | −0.33265 |
| Tail load, lb: BAL DN, GUST UP, GUST DN extended, pp. 196-197 | −1,030.1, −473.6, −1,249.8 | −1,028.9, −475.2, −1,249.2 |

**Moment closure.** What is left of the airplane-less-tail moment after the wing's own must be the
fuselage's, which Appendix A prints separately (pp. 177-178). In CM:

| Point (CG1) | Fuselage, printed fit | Assembled, landing data | Assembled, clean wing |
|---|---|---|---|
| STALL 2G | 0.0800 | 0.0789 | −0.2225 |
| MAN 2G VF | 0.0511 | 0.0501 | −0.2514 |
| MAN 0G VF | 0.0038 | 0.0016 | −0.2997 |

**Span shape.** A Prandtl lifting line (120 terms) on the same wing, zero total lift:

| | Schrenk, unfaired | Schrenk, faired | Lifting line |
|---|---|---|---|
| Root bending of the basic load (`c·cl·y`, in³) | −286,735 (+4.8 %) | −281,169 (+2.8 %) | −273,564 |
| Net lift it adds, CL | 0 | −0.0066 | 0 |

**Effect on delivered wing loads** (rule 6: the base method is 5-10 %). Net, LIMIT, lb-in, about
the 40 % chord LRA, against all delivered clean slots, power-on twins included:

| Project, VF | Nose-down torsion at the root, clean / flaps down | Stations exceeded | Aft bending `Mzz` at the root, clean / flaps down |
|---|---|---|---|
| `ga6_normal`, 105.5 kt, printed data | −49,743 / **−77,684** (×1.56) | 4 of 20 | 2,736 / **18,538** |
| `atr42_300`, 150 kt, D-89.10 data | −312,540 / **−502,764** (×1.61; ×1.78 at BL 60) | 11 of 20 | 112,155 / **227,544** |
| `baron_58`, 131.6 kt, *assumed data* | −34,606 / **−73,857** (×2.13) | 5 of 20 | 4,159 / 4,915 |
| `concept_regional_jet`, 169.6 kt, *assumed data* | not exceeded | 0 | 56,960 / **261,153** |

Flaps-down never governs shear or up and down bending. *Assumed data* scales Reference 1's 23000
section values (zero-lift shift 15 deg, `cm` change −0.42 at 40 deg) by deflection; those two rows
rank the item and are not results.

The ATR's open input is the chord extension `c'/c`. At 1.00 its root torsion is −393,050 lb-in, 22 %
below the 1.10 value. At VF 145.9 kt, today's computed value, it is −475,395. Take-off flap (15 deg,
185 kt, `c'/c` 1.055) gives −433,606: 86 % of landing, but above the clean value.

## 4. Decisions

| ID | Decision | Why |
|---|---|---|
| D-89.1 | `AeroSurfaceInput` gains an optional `flaps_down` group: `twist`, `profile_drag`, `section_cm`. Schema step; blank by default | Reference 1's own input shape (p. 51). An entered step in the table is the flap edge |
| D-89.2 | One function returns a wing's section data for a V-n point. A flaps-down point with no landing data is refused by name, never given the clean wing | P1 rules 3 and 9; §3's closure is 0.30 CM wrong otherwise |
| D-89.3 | The span load carries all of the flap's air load. FLAPLOAD's panel load sizes the flap and its supports and is never added to an airplane case | Both hold the same lift; adding them counts it twice |
| D-89.4 | The span load is unfaired | Appendix A's is; the fairing moves root bending 2 % and leaves a false lift. Parked with that number |
| D-89.5 | Four slots, each the extreme over every flaps-down point at every FLIGHT case: `FDUP` and `FDDN` (largest, smallest root `Mxx`), `FDTN` (most nose-down root torsion about the LRA), `FDAF` (largest aft root `Mzz`). Ids `W-11` to `W-14` | They capture at least 99 % of the flaps-down envelope wherever it exceeds the clean one, on `ga6_normal` and the ATR |
| D-89.6 | One point picked by two slots is one case, under the first slot's id | Note 62 D-62.8; on `ga6_normal` GUST −VF is both `FDDN` and `FDTN` |
| D-89.7 | SELECT's flaps-extended tail conditions become cases under note 88's rules (load replaces trim, no hand, fuselage mapping, substitutes), and 23.427(a) follows when one governs it | Closes the 23.427(a) gap named in #491 |
| D-89.8 | New cases follow the existing flight cases; no existing id, load or subcase moves | D-88.8 |
| D-89.9 | A warning when the landing `cm` and twist disagree with the landing coefficient set's moment by more than the clean set's own remainder allows | Two entered descriptions of one wing; §3 shows the size of a mismatch |
| D-89.10 | `atr42_300` carries landing data, tagged as estimated: flap 27 deg, BL 53-340, 30 % chord with the vane, `c'/c` 1.10. Over the flap: zero-lift angle −14.12 deg, `cm` −0.355, `cd` +0.021, all changes from clean. Stall CL 2.822 as now, VF 150 kt. The coefficient set is integrated from the same section data | 27 deg is the flap's actual angle at the lever's 30: NTSB AAR-11/02 p. 9, footnote 16 (via sprelim). `c'/c` and `cm` match the nearest test in DATCOM's table: 23012, flap 30 deg, `c'/c` 1.101, measured −0.342. 150 kt is the airplane's flap limit speed; VF may not be below it |

**Steps:** (1) section data, span load, printed oracle; (2) slots and wing cases; (3) tail cases,
report figure, deck text, documents. Each step leaves the gate green; the item closes once.

## 5. Gates

| Gate | Expected |
|---|---|
| **G-89.1** printed landing distributions, pp. 173-176 | ±0.1 % on every strip |
| **G-89.2** landing data equal to the clean data | Span load identical to the clean one, bit for bit |
| **G-89.3** lifting line, independent of Schrenk | Root bending of the basic load within 6 % of −273,564 in³ (4.8 % measured) |
| **G-89.4** fuselage moment left over, `ga6_normal` | Printed fit ±0.003 CM; giving the point the clean wing must fail it by about 0.30 |
| **G-89.5** flaps-extended tail loads, pp. 196-197 | Printed values within the balance's load-factor band, 0.4 % |
| **G-89.6** wing cases in the deck | Force and pitch residuals inside the existing gates, on `max(abs(n), 1)·W` |
| **G-89.7** tail cases | Sum of tail cards equals SELECT's load, ±0.1 % |
| **G-89.8** every flaps-down condition selected | A case, a named covering case, a substitute, or listed with a true reason |
| **G-89.9** sbeam SOL 101 | Free-free equilibrium to the deck's existing tolerance |
| **G-89.10** projects with no landing data; existing `ga6_normal` and ATR airplane cases | Byte-identical. The ATR's flap panel loads alone move, from 30 to 27 deg and 145.9 to 150 kt, and are re-pinned with the predicted ratio |
| **G-89.11** delivered torsion, `ga6_normal` root | −77,684 lb-in ±1 %; predicted from §3, scored from the deck's cards |
| **G-89.12** delivered torsion, `atr42_300` root | −502,764 lb-in ±1 %, same scoring; no printed oracle, stated as an estimate |

## 6. Known limits, to be stated in the deck

- Schrenk keeps a sharp load step at the flap edge. On the strip beside it the basic `c·cl` is 18 in
  above the lifting line's, about 20 % of that strip's load at 2 g and VF. Root loads are within §3.
- On a wing using the AIRLOAD4 sweep branch, the renormalisation scales the flap's basic load too.
- Lift from a flap that extends the chord is only in the entered section data; the chord is not changed.

## 7. Questions, ruled by the owner 2026-12-29

| Q | Question | Ruling |
|---|---|---|
| Q1 | Flap settings | Landing only. Take-off is listed as not covered, with §3's 86 % |
| Q2 | Fairing at the flap edge | Left out (D-89.4) |
| Q3 | Flap load carried by the span load only | Agreed (D-89.3) |
| Q4 | 25.345(b) slipstream and head-on gust | Its own Part 25 issue; the deck states the gap. On the ATR the gust raises dynamic pressure 21 % over the flap, take-off power 37 % over about half of it |
| Q5 | Landing data in `ga6_normal`, from Appendix A pp. 171-179 | Agreed. It adds four tail conditions and the wing slots and changes no existing one |
| Q6 | The ATR as well | Yes, on sprelim's data: a vaned flap, 27 deg at landing (D-89.10) |

Before step 1: the NTSB report gets its key in the sstandards citation register, and its p. 9 is read
directly (sprelim quotes it through a web reader).

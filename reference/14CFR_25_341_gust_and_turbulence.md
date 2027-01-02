# 14 CFR 25.341: gust and turbulence loads

Captured 2027-01-01 for #432, the rule 6 ranking of the dynamic gust that
sloads does not calculate. Issue #432 stated its regulation figures from
memory; they are checked against this text below (§Check of #432's figures).

Source: the eCFR versioner API, title 14, part 25, section 25.341, the snapshot
dated 2026-12-30 (`https://www.ecfr.gov/api/versioner/v1/full/2026-12-30/title-14.xml?part=25&section=25.341`),
retrieved 2027-01-01. The eCFR lists two versions of the section: the last
substantive one is dated 2016-12-30, and a non-substantive reissue is dated
2023-03-31. The eCFR prints the section's equations as images that this session
could not fetch. They are transcribed here from the GPO annual edition, which
sets them as type: *Code of Federal Regulations*, title 14, chapter I,
1-1-25 edition, § 25.341, printed pp. 248–250
(`https://www.govinfo.gov/content/pkg/CFR-2025-title14-vol1/pdf/CFR-2025-title14-vol1-sec25-341.pdf`).
The prose of the two is the same. Equations are written in plain text; each
image's eCFR file name is kept beside it.

**Source citation (amendment history), as the eCFR prints it:**

> [Doc. No. 27902, 61 FR 5221, Feb. 9, 1996; 61 FR 9533, Mar. 8, 1996; Doc. No.
> FAA-2013-0142; 79 FR 73467, Dec. 11, 2014; Amdt. 25-141, 80 FR 4762, Jan. 29,
> 2015; 80 FR 6435, Feb. 5, 2015]

Doc. No. 27902 is **Amdt. 25-86**, the discrete tuned gust (final rule,
61 FR 5218–5222, Feb. 9, 1996; the amendment number is printed in its header,
"[Docket No. 27902; Amdt. No. 25-86]", p. 5218). The continuous-turbulence
paragraph (b) and the engine-support paragraph (c) in their present form come
from the 2014 rule, Amdt. 25-141.

---

> **§ 25.341 Gust and turbulence loads.**
>
> (a) *Discrete Gust Design Criteria.* The airplane is assumed to be subjected to
> symmetrical vertical and lateral gusts in level flight. Limit gust loads must
> be determined in accordance with the provisions:
>
> (1) Loads on each part of the structure must be determined by dynamic
> analysis. The analysis must take into account unsteady aerodynamic
> characteristics and all significant structural degrees of freedom including
> rigid body motions.
>
> (2) The shape of the gust must be:
>
>     U = (U_ds / 2) · [1 − cos(π s / H)]        [er09fe96.018]
>
> for 0 ≤ s ≤ 2H
>
> where—
>
> s = distance penetrated into the gust (feet);
>
> U_ds = the design gust velocity in equivalent airspeed specified in paragraph
> (a)(4) of this section; and
>
> H = the gust gradient which is the distance (feet) parallel to the airplane's
> flight path for the gust to reach its peak velocity.
>
> (3) A sufficient number of gust gradient distances in the range 30 feet to 350
> feet must be investigated to find the critical response for each load
> quantity.
>
> (4) The design gust velocity must be:
>
>     U_ds = U_ref · F_g · (H / 350)^(1/6)        [er09fe96.019]
>
> where—
>
> U_ref = the reference gust velocity in equivalent airspeed defined in
> paragraph (a)(5) of this section.
>
> F_g = the flight profile alleviation factor defined in paragraph (a)(6) of
> this section.
>
> (5) The following reference gust velocities apply:
>
> (i) At airplane speeds between V_B and V_C: Positive and negative gusts with
> reference gust velocities of 56.0 ft/sec EAS must be considered at sea level.
> The reference gust velocity may be reduced linearly from 56.0 ft/sec EAS at
> sea level to 44.0 ft/sec EAS at 15,000 feet. The reference gust velocity may
> be further reduced linearly from 44.0 ft/sec EAS at 15,000 feet to 20.86
> ft/sec EAS at 60,000 feet.
>
> (ii) At the airplane design speed V_D: The reference gust velocity must be 0.5
> times the value obtained under § 25.341(a)(5)(i).
>
> (6) The flight profile alleviation factor, F_g, must be increased linearly
> from the sea level value to a value of 1.0 at the maximum operating altitude
> defined in § 25.1527. At sea level, the flight profile alleviation factor is
> determined by the following equation:
>
>     F_g = 0.5 (F_gz + F_gm)                      [en08mr96.004]
>
>     Where:
>
>     F_gz = 1 − Z_mo / 250000;
>
>     F_gm = √( R_2 · Tan(π R_1 / 4) );
>
>     R_1 = Maximum Landing Weight / Maximum Take-off Weight;
>
>     R_2 = Maximum Zero Fuel Weight / Maximum Take-off Weight;
>
> Z_mo = Maximum operating altitude defined in § 25.1527 (feet).
>
> (7) When a stability augmentation system is included in the analysis, the
> effect of any significant system nonlinearities should be accounted for when
> deriving limit loads from limit gust conditions.
>
> (b) *Continuous turbulence design criteria.* The dynamic response of the
> airplane to vertical and lateral continuous turbulence must be taken into
> account. The dynamic analysis must take into account unsteady aerodynamic
> characteristics and all significant structural degrees of freedom including
> rigid body motions. The limit loads must be determined for all critical
> altitudes, weights, and weight distributions as specified in § 25.321(b), and
> all critical speeds within the ranges indicated in § 25.341(b)(3).
>
> (1) Except as provided in paragraphs (b)(4) and (5) of this section, the
> following equation must be used:
>
>     P_L = P_L−1g ± U_σ Ā
>
> Where—
>
> P_L = limit load;
>
> P_L−1g = steady 1g load for the condition;
>
> Ā = ratio of root-mean-square incremental load for the condition to
> root-mean-square turbulence velocity; and
>
> U_σ = limit turbulence intensity in true airspeed, specified in paragraph
> (b)(3) of this section.
>
> (2) Values of Ā must be determined according to the following formula:
>
>     Ā = √( ∫₀^∞ |H(Ω)|² Φ(Ω) dΩ )              [er11de14.025]
>
> Where—
>
> H(Ω) = the frequency response function, determined by dynamic analysis, that
> relates the loads in the aircraft structure to the atmospheric turbulence; and
>
> Φ(Ω) = normalized power spectral density of atmospheric turbulence given by—
>
>     Φ(Ω) = (L / π) · [1 + (8/3)(1.339 Ω L)²] / [1 + (1.339 Ω L)²]^(11/6)
>                                                  [er11de14.026]
>
> Where—
>
> Ω = reduced frequency, radians per foot; and
>
> L = scale of turbulence = 2,500 ft.
>
> (3) The limit turbulence intensities, U_σ, in feet per second true airspeed
> required for compliance with this paragraph are—
>
> (i) At airplane speeds between V_B and V_C:
>
>     U_σ = U_σref F_g
>
> Where—
>
> U_σref is the reference turbulence intensity that varies linearly with
> altitude from 90 fps (TAS) at sea level to 79 fps (TAS) at 24,000 feet and is
> then constant at 79 fps (TAS) up to the altitude of 60,000 feet.
>
> F_g is the flight profile alleviation factor defined in paragraph (a)(6) of
> this section;
>
> (ii) At speed V_D: U_σ is equal to 1/2 the values obtained under paragraph
> (b)(3)(i) of this section.
>
> (iii) At speeds between V_C and V_D: U_σ is equal to a value obtained by
> linear interpolation.
>
> (iv) At all speeds, both positive and negative incremental loads due to
> continuous turbulence must be considered.
>
> (4) When an automatic system affecting the dynamic response of the airplane is
> included in the analysis, the effects of system non-linearities on loads at
> the limit load level must be taken into account in a realistic or
> conservative manner.
>
> (5) If necessary for the assessment of loads on airplanes with significant
> non-linearities, it must be assumed that the turbulence field has a
> root-mean-square velocity equal to 40 percent of the U_σ values specified in
> paragraph (b)(3) of this section. The value of limit load is that load with
> the same probability of exceedance in the turbulence field as ĀU_σ of the
> same load quantity in a linear approximated model.
>
> (c) *Supplementary gust conditions for wing-mounted engines.* For airplanes
> equipped with wing-mounted engines, the engine mounts, pylons, and wing
> supporting structure must be designed for the maximum response at the nacelle
> center of gravity derived from the following dynamic gust conditions applied
> to the airplane:
>
> (1) A discrete gust determined in accordance with § 25.341(a) at each angle
> normal to the flight path, and separately,
>
> (2) A pair of discrete gusts, one vertical and one lateral. The length of each
> of these gusts must be independently tuned to the maximum response in
> accordance with § 25.341(a). The penetration of the airplane in the combined
> gust field and the phasing of the vertical and lateral component gusts must
> be established to develop the maximum response to the gust pair. In the
> absence of a more rational analysis, the following formula must be used for
> each of the maximum engine loads in all six degrees of freedom:
>
>     P_L = P_L−1g ± 0.85 √( L_V² + L_L² )        [er11de14.027]
>
> Where—
>
> P_L = limit load;
>
> P_L-1g = steady 1g load for the condition;
>
> L_V = peak incremental response load due to a vertical gust according to
> § 25.341(a); and
>
> L_L = peak incremental response load due to a lateral gust according to
> § 25.341(a).

---

## Check of #432's figures

Each figure issue #432 stated from memory, against the text above.

| #432 stated | The regulation | Verdict |
|---|---|---|
| 25.341(a) from Amdt 25-86 | Doc. No. 27902 = Amdt. 25-86, 61 FR 5218, Feb. 9, 1996 | Confirmed |
| 25.341(b) from Amdt 25-141, formerly Appendix G | Amdt. 25-141 in the history line; Appendix G codified 1980 (61 FR 5218) | Confirmed |
| 1−cos gust, H 30 to 350 ft | (a)(2), (a)(3) | Confirmed |
| `Uds = Uref·Fg·(H/350)^(1/6)` | (a)(4) | Confirmed |
| Uref 56 fps EAS at sea level, 44 at 15,000 ft, 20.86 at 60,000 ft | (a)(5)(i), linear between | Confirmed |
| (not stated) Uref at VD | 0.5 × the (a)(5)(i) value, (a)(5)(ii) | Added |
| Fg from R1, R2 and Zmo | `Fg = 0.5(Fgz + Fgm)`, `Fgz = 1 − Zmo/250000`, `Fgm = √(R2·tan(πR1/4))`, rising linearly to 1.0 at Zmo, (a)(6) | Confirmed; #432's ATR value 0.92 reproduces (0.918 from its R1, R2; 0.920 from the fixture's weights) |
| von Kármán spectrum, L = 2500 ft | (b)(2) | Confirmed |
| Uσref 90 fps TAS at sea level, 79 fps from 24,000 ft up | (b)(3)(i), linear to 24,000 ft, constant to 60,000 ft | Confirmed |
| Uσ "×1.32 at VB" | No 1.32 in 25.341(b). Uσ = Uσref·Fg for all speeds from VB to VC, (b)(3)(i). The 1.32 is 25.335(a)(2)'s `VC ≥ VB + 1.32 Uref` | **Corrected** |
| Uσ "×0.5 at VD" | ½ at VD, (b)(3)(ii), and linear between VC and VD, (b)(3)(iii) | Confirmed; the interpolation was not stated |
| Uσ "times Fg" | (b)(3)(i) | Confirmed |

---

*Maintained under the doc-sync rule: this file records the regulation text at
the amendment level cited above. Cited by `scripts/gust_tuned_vs_pratt.py`,
`docs/30_future/04_far25_gap_analysis.md` and
`docs/20_theory/04_scope_and_applicability.md`.*

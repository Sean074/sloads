# Chapter 4 (wing loads): the record moved from the chapter

*Record (P1 §3.3, §10.2). Moved from `docs/20_theory/ch04_wing_loads.md` on 2027-01-01,
when the chapter took the six-section form (#541, design note 91 D-91.10). What the chapter
said of its own history and its gate records, as it stood; the chapter states the present.*

## The chapter as a stub

Until 2027-01-01 the chapter opened with this note (review finding D-4, #414):

*(Chapter stub — template, cases, assumptions and validation populated; the
full method walk-through with worked examples follows in a later step. The
per-module equation citations remain authoritative in
[`00_theory_sources.md`](00_theory_sources.md) §Per-module equation citations.)*

## The rolling case's roll closure, as first stated (step B7, 2026-08-08)

The chapter carried this gate record under the heading "The rolling case's roll closure
(moved from the hub; step B7, 2026-08-08)". Its exact-equality form (ratio 1.000000) and
its `ga6_normal` couple (−149,043, the manual's 71.03 %) are those of that date: B8a-2
restated the gate as shape-exact with the magnitude pinned per fixture, and design note 52
replaced the couple with the amended 75 %. The chapter's §Validation states the gate as it
now is.


The balanced-case residual gate (chapter 9) is a *smallness* gate: the
residual before closure must be under 1 %. An **antisymmetric** case cannot be
gated that way, because what it is out of balance in is not an error. On an
accelerated-roll condition (FAR 23.349) the applied aileron couple is 6.71 %
of `n·W·b/2` on `ga6_normal` and 2.00 % on `concept_regional_jet`, and the
airplane is *supposed* not to balance it — it rolls. The couple is reacted by
roll acceleration, exactly as drag is reacted by `nx`: nothing else in a
free-free model can.

So the gate here is an **identity against an independent producer** instead.
Closing the roll residual with mass-proportional relief `k·w_i·y_i`
(physically `−m_i·ṗ·y_i`) must reproduce **WINGINER's own unit-roll inertia
distribution** — `fz_r[i] = w_i·y_i·10⁵/Iwxx`, WINGINER.BAS's
accelerated-roll case, which is oracle-locked FAR 23 code that this step did
not touch and that knows nothing about the balance layer:

| | ga6_normal ACRL | concept_regional_jet ACRL |
|---|---|---|
| UNB (in-lb) | −149,043 | −600,000 |
| per-strip closure ÷ `ur·fz_r` | **1.000000** | **1.000000** |
| net force added by the roll term | 6.4e-14 lb | 2.3e-13 lb |
| `residual_mx` vs `−UNB` | exact | exact |
| all six DOF after relief | machine precision | machine precision |

The wing-item/WINGINER-panel scale (0.9903 and 1.0100) **cancels
identically**, because the closure normalises on the same masses the assembled
model carries — which is why the agreement is exact rather than approximate,
and why it is a gate rather than a coincidence. Both twins then solve in the
real sbeam with determinate-support reactions ≈ 0.

Sign, recovered rather than assumed: WINGINER's unit-roll set produces a
rolling moment of exactly `+UNB` (its normalisation makes `Σ y·fz_r =
100,000` for a unit case, verified), and NETLOADS enters inertia opposing the
air load — so the *aero* couple is `−UNB`. The strip-for-strip identity is
what confirms that sign is right rather than merely self-consistent.


# Chapter 5 (empennage loads): the record moved from the chapter

*Record (P1 §3.3, §10.2). Moved from `docs/20_theory/ch05_empennage_loads.md` on 2027-01-01,
when the chapter took the six-section form (#541, design note 91 D-91.10). What the chapter
said of its own history, as it stood; the chapter states the present.*

## The stub notice the chapter opened with

*(Chapter stub — template, cases, assumptions and validation populated; the
full method walk-through with worked examples follows in a later step. The
per-module equation citations remain authoritative in
[`00_theory_sources.md`](../20_theory/00_theory_sources.md) §Per-module equation citations;
the lateral *balanced-airplane* cases built on these loads are chapter 9 —
[`ch09_balanced_airplane.md`](../20_theory/ch09_balanced_airplane.md) §7.)*

## Where the spanwise gates came from

Appendix A gives the tail's **totals** (SELECT) and its **chordwise** profile
(TAILDIST) and stops — both oracle-locked per the hub's rows. Everything
spanwise is gated by the closure set below (moved from the hub; steps T1–T7,
2026-08-08/13), whose strength is that every target is **analytic** rather
than a re-run of the quadrature. Gates in `tests/test_tail_span.py`.

The section headings of the gate record were "The spanwise closures (T1–T5)",
"The discrete control-surface path and the first hinge moment (T6)" and "The T-tail
transfer (T7)"; the closures themselves are stated in the chapter's Validation.

## The one-engine-out fin sign

**Its sign, and where it reaches the deck** (design note 66, #285). The fin
load is published in airplane axes with the sense that *resists* the failed
engine's yaw — a starboard engine's failure loads the fin to starboard (`+y`),
the sense SELECT's static conditions use (a nose-left sideslip `β > 0` carries
a negative fin load). The published yaw angle is the nose's, toward the failed
engine. Note 44 OR-173 stated the reverse fin sense, which added to the engine's
yaw; it was invisible while each engine's case was delivered alone and was
corrected when #285 put the fin beside the engine pair. The recovered cases
reach the LRA deck as the one-engine-out balanced family
(`balance.engine_out_cases`, chapter 9).

## The yaw-damping limitation

The chapter recorded the unconservative yaw-damping angle as "(parked; registered in
LIMITATIONS)"; the chapter keeps the statement and the register link.

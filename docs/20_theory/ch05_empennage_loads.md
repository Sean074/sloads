# Chapter 5 — Empennage Loads: Horizontal Tail, Vertical Tail, and One Engine Out

*(Chapter stub — template, cases, assumptions and validation populated; the
full method walk-through with worked examples follows in a later step. The
per-module equation citations remain authoritative in
[`00_theory_sources.md`](00_theory_sources.md) §Per-module equation citations;
the lateral *balanced-airplane* cases built on these loads are chapter 9 —
[`ch09_balanced_airplane.md`](ch09_balanced_airplane.md) §7.)*

## Scope & regulatory basis

The empennage's design conditions and distributed loads: horizontal-tail
balancing (FAR 23.421), maneuvering (23.423), gust (23.425) and unsymmetrical
(23.427) conditions; vertical-tail maneuvering (23.441), gust (23.443),
outboard-fin/T-tail interaction (23.445) and the one-engine-out yaw transient
(23.367); the chordwise pressure profile (TAILDIST, Reference 1 Ch 10), the
spanwise distribution (`tail_span`), the discrete control-surface path with
the hinge moment, and the T-tail transfer.

## Cases analyzed — two pipelines, no SELECT pruning

Unlike the wing (chapter 4), the empennage's cases never pass through a
critical-condition prune. Two pipelines feed it:

**Envelope-derived balancing loads.** For every balanced V-n point (chapter 3
§13) there is a balancing horizontal-tail load; SELECT resolves each into the
angle-of-attack load at 25 % tail MAC and the camber (elevator) load at 50 %,
and selects the largest up and largest down balancing load flaps-retracted
(23.421). These cases trace to the envelope inventory.

**Regulation-prescribed discrete conditions**, evaluated *at* the chapter-3
design speeds but not selected from the matrix:

| Surface | Condition | FAR basis |
|---|---|---|
| H-tail | unchecked / checked pitch maneuvers | 23.423 |
| H-tail | vertical gust at VC/VD | 23.425 |
| H-tail | unsymmetrical distribution (100 % / (100 − 10·n) % sides of the symmetric case) | 23.427(a) |
| V-tail | sudden full rudder at VA | 23.441(a)(1) |
| V-tail | yaw to 19.5° sideslip, rudder held | 23.441(a)(2) |
| V-tail | 15° yaw, rudder neutral | 23.441(a)(3) |
| V-tail | lateral gust at VC | 23.443(c) |
| V-tail | **one engine out** — the yaw transient after critical-engine failure | 23.367 |
| T-tail | h-tail loads carried by the fin — the transfer pairing | 23.445 / note 51 (AC 23-9 method) |

**The down-select is deferred, not absent:** all conditions run, and
criticality is decided by the **two-sided spanwise envelope** (max *and* min
per station, both edges — chapter 2 §2.3). SELECT prunes *before* analysis;
the empennage envelopes *after*. Both chapters state this contrast because
losing it is how a governing down-load case disappears.

### One engine out (23.367) — three ways unlike everything else here

1. **It is the suite's only time-marching simulation.** ONENGOUT (Ch 11)
   integrates the post-failure yaw transient — thrust/windmill-drag asymmetry,
   pilot applying full rudder at peak yaw rate but not before 2 s
   (23.367(b)), recovery — by explicit Euler steps, and reports the maximum
   vertical-tail load. Every other v-tail case is static.
2. **It is one of the two ULT families.** 23.367(a)(2)'s
   disconnection/blade-loss loads are prescribed already ultimate
   (`ULT SF=1.0`, apply nothing further) — one of only two conditions in the
   project carrying the `-ULT` marker (chapter 2 §2.7).
3. **Its oracle is the deferred one.** The printed one-engine-out oracle is
   Appendix B (the 10-place twin), absent from the available copy of Reference 1, so the module
   is closure-locked at the sub-formula level against `ONENGOUT.BAS` — the
   most exposed family in the provenance table
   ([`00_theory_sources.md`](00_theory_sources.md) §The families still
   running on internal identities only).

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

It shares the v-tail aero terms (lift-curve slope, rudder effectiveness, the
large-deflection factor) with the static rudder cases through one owner
(`sloads/modules/_vtail.py`), which is why it lives in this chapter; the
engine-mount chapter (7) only cross-references it.

## Method (outline)

- **Chordwise:** TAILDIST (Ch 10) places the angle-of-attack load at 25 %
  chord and the camber load at 50 %, building the per-chord-station pressure
  profile whose net trailing-edge pressure is identically zero.
- **Spanwise:** `tail_span` distributes SELECT's `LT25`/`LT50` totals
  chord-proportionally per strip, with d'Alembert inertia signed by the load
  factor alone; the h-tail beam is full-span tip-to-tip, the v-tail a single
  surface in `fy`/`mzz` (chapter 2 §2.5).
- **Control surfaces:** the elevator/rudder load is SELECT's, decomposed and
  re-entered at the hinges with the hinge moment `HM = L_cs·(c_e/3)` — exact,
  because the aft-of-hinge pressure block is always a triangle.
- **T-tail:** the fin is the horizontal tail's supporting structure
  (23.427(c)), and its last node carries three horizontal-tail sets:
  - each v-tail case's balancing h-tail load and that surface's inertia at its
    own V-n point, or, for a one-engine-out case, at the 1 g parent the deck
    assembles it on;
  - the AC 23-9 ¶5a induced rolling moment `M_r = 0.3 q S_H b_H β`, in the
    sense of the fin's own bending (¶5d);
  - the 23.427(a) case itself, as the fin condition `HTAIL UNSYM`.

  The method and its limits are design note 51 §9.

## Control-surface effectiveness

A tail surface carries two loads: one from its angle of attack and one from
the deflection of its control. Both use the surface's own lift-curve slope
`a = 2π/(1 + 2/AR)` per radian; the control's load is that slope applied to an
*equivalent* angle of attack, the deflection scaled by two factors:

```
L25 = a · α        · q · S         angle-of-attack load, at 25 % chord
L50 = a · τ · EF · δ · q · S       camber (deflection) load, at 50 % chord
```

- **`τ = dα/dδ`** is the small-deflection effectiveness: the angle of attack
  that one degree of control is worth. It depends on how much of the surface
  the control is.
- **`EF(δ, ratio)`** is the large-deflection factor: the fraction of that
  linear effectiveness still delivered at deflection `δ`. It is 1 for small
  deflections and falls as the flow over the deflected control separates.

Both come from the same test data — Dommasch, Sherby & Connolly, *Airplane
Aerodynamics*, §12:3 (pp. 382–386): section lift of an NACA 0009 with a plain,
unsealed flap of chord ratio 0.15 to 0.40. The programs enter the charts with
the control-to-surface **area** ratio in place of the book's chord ratio, which
is the same number only for a full-span control of constant chord fraction.

### Small deflections: `τ`

The book's fig 12:4 gives the flap effectiveness parameter `dC_L/dδ` against
chord ratio; dividing by the section lift slope `dC_L/dα` gives `τ` (the book's
Eq. 12:1). Each surface gets its `τ` differently:

| Surface | `τ` | Owner |
|---|---|---|
| Rudder | `EFFECTV`, a cubic in `S_R/S_V` that both SELECT.BAS and ONENGOUT.BAS list | `_vtail.rudder_effectiveness` |
| Elevator | entered (`EFFECT` in the manual, "dependent on `S_e/S_t`") | `tail_loads.elevator_effectiveness` |

![Small-deflection effectiveness: the EFFECTV cubic against Dommasch fig 12:4](figures/control_effectiveness.svg)

The listings name no source for the cubic. Against fig 12:4 it agrees within
5 % at area ratios 0.30 to 0.38, and sits above the figure at smaller ratios —
by a quarter at 0.15 — which is the larger-load direction. Fig 12:4 is itself
the secant slope to 15°, a little below the initial slope.

### Large deflections: `EF`

The book's fig 12:3 plots the lift change `ΔC_L` against deflection for the
four chord ratios. The curves are near linear to about 15° and flatten beyond.
Dividing a curve by its own small-deflection slope `k` gives the factor:

```
EF(δ) = ΔC_L(δ) / (k · δ)
```

Subroutine 10000 of the programs is a polynomial fit of `EF` in `δ` at each of
the four ratios. Between ratios it interpolates linearly; below 0.15 it
interpolates towards `EF = 1` at ratio 0; above 0.40 it extrapolates on the
0.30–0.40 slope.

**The two listings carry different fits.** The 0.20 and 0.40 curves are the
same; the 0.15 and 0.30 curves are not. ONENGOUT.BAS's follow the figure;
SELECT.BAS's 0.30 curve sits about 15 % below it:

![Subroutine 10000's two listings against Dommasch fig 12:3](figures/ef_chart_fits.svg)

`_vtail.large_deflection_factor` therefore holds both sets and its caller names
the surface. The families each surface actually uses:

![EF against deflection for a family of area ratios, per surface](figures/ef_family.svg)

### Where each load applies them

| Load | `τ` | `EF` |
|---|---|---|
| SELECT unchecked elevator manoeuvre (23.423) | entered | chart, SELECT.BAS's curves, at the full elevator deflection |
| SELECT sudden rudder and yaw to sideslip (23.441) | `EFFECTV` | **entered**, `rudder_large_deflection_factor`, 1.0 |
| One engine out (23.367) | `EFFECTV` | chart, ONENGOUT.BAS's curves, at the rudder deflection of each time step |

The second row is deliberately linear. SELECT.BAS as listed calls the chart for
the rudder without setting the deflection, and the printed Appendix A fin loads
correspond to a factor of 1.009 — no large-deflection reduction. At 1.0 the
static fin manoeuvre loads are within 1 % of the page and conservative against
the chart, which at 30° and area ratio 0.35 delivers about 0.6 of the linear
load:

![Rudder camber load against deflection, linear and with EF](figures/rudder_camber_load.svg)

### Limits of the method

- **Section data for one aerofoil and one flap type.** NACA 0009, plain flap,
  unsealed 0.005c gap. Sealing the gap or adding aerodynamic balance raises the
  effectiveness (the book, p386); a horn or a tab changes it either way.
- **Area ratio stands in for chord ratio.** A part-span control has a smaller
  area ratio than its local chord ratio.
- **Above ratio 0.40 `EF` is extrapolated**, with no data behind either fit. On
  SELECT.BAS's curves the extrapolation exceeds 1 near 5° at ratio 0.50.
- **The elevator stays on SELECT.BAS's curves** although they follow the figure
  less well: the Appendix A unchecked-manoeuvre loads were printed from them,
  and above 0.40 they give the larger load. The ruling and its numbers are in
  [`02_approved_corrections.md`](02_approved_corrections.md) (§Subroutine 10000).

The digitised figures are one data file, `tests/data/dommasch_fig_12.json`,
read by the closure tests in `tests/test_one_engine_out.py` and by
`scripts/render_theory_figures.py`, which draws the four figures above from the
calc package's own chart functions.

## Assumptions & limitations

- **The spanwise shape is chord-proportional** (decision T-2) — not a
  lifting-surface solution. Deliberate: it makes every closure target analytic
  (below), and the base-method uncertainty band already covers the shape
  difference.
- **Tail inertia is signed by `−n` unconditionally** (decision T-9). The
  intuitive "inertia opposes air load" rule is wrong for a tail in the
  unconservative direction: the conditions that size a GA horizontal tail are
  down-load, and an opposing rule would relieve exactly them.
- **The attachment stations are geometry, not load** (T-8a): no Appendix A
  figure moves with them, so the h-tail attachment is a single owner returning
  stations *with their provenance*, and the consumer reads the stated basis
  rather than inferring one.
- **Conditions publishing no control-surface load of their own** get one
  *derived* by integrating the aft-of-hinge block, and every artifact marks it
  derived — derive-and-mark, never silently filled.
- **The one-engine-out transient is explicit Euler** at the entered time step,
  with the manual's thrust/windmill schedule (Glauert windmill drag); its twin
  oracle is deferred (above). Its yaw-damping angle divides a true lateral speed
  by the equivalent airspeed, as `ONENGOUT.BAS` does ([MCMASTER-1996] p. 493),
  which is unconservative on the fin load: +1.0 % at the ATR 42's VD on true
  airspeed, +2.3 % with a 0.005 s step (parked; registered in
  [LIMITATIONS](../60_guide/LIMITATIONS.md)).
- The lateral *airplane* response built on these fin loads (n_y, ψ̈, ṗ, the
  wing-body sideslip term and its conservatism statement) is chapter 9's; the
  fin's own inertia relief and its stated unconservative direction is
  chapter 10 §fin-inertia.

## How it is validated

Appendix A gives the tail's **totals** (SELECT) and its **chordwise** profile
(TAILDIST) and stops — both oracle-locked per the hub's rows. Everything
spanwise is gated by the closure set below (moved from the hub; steps T1–T7,
2026-08-08/13), whose strength is that every target is **analytic** rather
than a re-run of the quadrature. Gates in `tests/test_tail_span.py`.

### The spanwise closures (T1–T5)

Per strip `j` of the **whole** planform area `S`, with `LT25`/`LT50` read
from SELECT and never recomputed (T-7):

    w25 = k_side·LT25·(c_j·dy)/S      w50 = k_side·LT50·(c_j·dy)/S
    fz  = w25 + w50                  tor = w25·(x_lra − x_25) + w50·(x_lra − x_50)
    fi  = −n_n·W_surf·(c_j·dy)/S     (d'Alembert, T-9; n_n = the surface's own normal-axis factor)
    fa  = −n_a·W_surf·(c_j·dy)/S     (axial along the span — the vertical tail only)

`W_surf` is derived from the `htail`/`vtail`-tagged `weight.items`, not
entered (chapter 10).

| Closure | Analytic target | Why it is not a tautology |
|---|---|---|
| **Force** | Σ air = `LT25 + LT50` exactly | The target is SELECT's own total; a factor-of-two in the half/full bookkeeping lands here |
| **Bending** | root = `L_half · ȳ`, with `ȳ = (b/3)(c_r + 2c_t)/(c_r + c_t)` | The centroid is computed from the planform, not from the load table |
| **Centreline rolling** | `(L_RH − L_LH)·ȳ` — **identically zero for every symmetric case** | The gate the full-span topology buys; a per-side deck cannot state it, and a mirrored-wrong half or mis-signed side scale is invisible to a force sum |
| **Torsion** | `(LT25+LT50)·x̄_lra − LT25·x̄_25 − LT50·x̄_50`, area-weighted | Assembled from area-weighted chordwise means, a different computation from the per-strip sum |
| **Inertia** | Σ = `−n·W_surf`, **signed by `n` alone** | Companion test asserts a *down*-load case comes out **larger** in magnitude than air alone |
| **Reduction** | LRA at 25 % chord ⇒ the `LT25` torsion term vanishes identically | Same property the wing's LRA transfer is pinned by |

All six closures are additionally checked against a **tapered and swept**
planform, because every shipped fixture takes the derived rectangle — without
that, the torsion transfer term (identically zero on an unswept surface)
would never be exercised. Deck-side, the same conditions are gated twice
more: the invariant sweep gains a spanwise h-tail row (force, and the
centreline rolling moment: zero symmetric, non-zero for 23.427(a)) and a
v-tail row (the load is `Fy` and the torsion `Mzz` — a force-only check in
the wrong component would still "close"), and the round-trip harness solves
both decks in the real sbeam (chapter 11).

### The discrete control-surface path and the first hinge moment (T6)

Also without a printed oracle, and gated the same way. The control-surface
load itself is **not** new physics — it is SELECT's elevator load and its
rudder counterpart, Appendix-A-locked and here only *read*, decomposed into
the two parts it is the sum of so each can leave the spanwise distribution
from the chord station TAILDIST placed it at. What is new is where that load
enters the structure, and the moment it makes about the hinge line:

    c_e   = (Saft/S)·CAVE                 aft-of-hinge chord              (TAILDIST)
    e     = c_e/3                         centroid of the aft-of-hinge block
    HM    = L_cs·e                        the hinge moment
    hinge i: F_i = k_side·L_cs·t_i        chord-weighted tributary, Σ t_i = 1
             M_i = F_i·(x_lra − x_hl)
    actuator: M_a = −HM

**The third is exact, not a rule of thumb.** TAILDIST's net trailing-edge
pressure is identically zero, so the pressure block aft of the hinge line is
*always* a triangle running from its hinge-line value to nothing — whatever
the condition, whatever the deflection — and a triangle's centroid is a third
of its base. That is what lets the suite's first hinge-moment output be gated
by a closed form instead of a quadrature.

| Closure | Analytic target | Why it is not a tautology |
|---|---|---|
| **Cross-mode force** | `ΣF(discrete) == ΣF(smeared)`, `rel_tol 1e-12` | The identity is a property of the *construction* (exactly `L_cs` removed, exactly `L_cs` applied), not of the strip quadrature |
| **Hinge set** | `Σ F_hinge == L_cs`; the actuator carries no force at all | The load arrives from SELECT and is shared by a tributary rule the test derives independently |
| **Chordwise identity** | hinge torsion + actuator couple = `L_cs·(x_lra − x_cp)`, `x_cp = x_hl + c_e/3` | Reverse the actuator's sign and the sum lands on the hinge *line* — a 4.86 in chordwise error on ga6 with nothing else in the deck to notice it |
| **Cross-mode torsion** | moves by exactly `att·x_25 + cam·x_50 − L_cs·x_cp` | Stated as an identity rather than "within a tolerance", so the difference is *explained* rather than merely bounded |
| **Mode isolation** | no attachment geometry ⇒ every shipped deck and Imperial digest unchanged | The default path is pinned byte-for-byte, so a discrete-mode defect cannot leak into the mode nobody selected |

### The T-tail transfer (T7)

A rational-pairing decision (T-5) rather than a closure: for each v-tail
case, the **balancing** horizontal-tail load at that case's own V-n point
plus that point's h-tail inertia, carried at the fin's last node. Its gate is
a free-body statement read from the deck's own card text — the fin deck's
resultant about the origin equals the v-tail-only resultant plus the
transferred set at its stated node — plus byte-level gating isolation: flip
`tail_type` back to conventional and the deck returns exactly.

**The asymmetric half** (design note 51 §9, #328). The pairing is symmetric,
and the two loads a T-tail adds are not.

- **The 23.427(a) case through the fin.** Its roll reaches the fin root in the
  LRA deck exactly, as strips on a centreline rigid to the fin tip. The fin view
  carries it as `HTAIL UNSYM` (VT-20).
- **The sideslip- and rudder-induced rolling moment.**
  - **Formula.** `M_r = 0.3 q S_H b_H β`, from FAA AC 23-9 ¶5a p3.
  - **β.** The fin's own side load, expressed as an angle on SELECT's lift
    slope; the side gust uses the AC's `1.2 U/V` instead.
  - **Sense.** It adds to the fin's own bending (¶5d p5–6).
  - **Where it goes.** A couple at the fin tip in the deck, and
    `TipTransfer.mxx` in the fin view, in all four 23.441/23.443 conditions and
    the one-engine-out ones.
  - **What is not modelled.** It is sized for the fin. The horizontal tail's
    own loads do not carry it, and each case states `M_r/2` per side against
    the horizontal tail's governing root bending, warning above 100 %.
  - **Limits.** No compressibility (Mach stated, and warned above 0.6), no
    dihedral effect (stated and warned), static strength only.

These are closure gates, not an oracle: Appendix A has no T-tail. They are the
formula identity, the (b) roll at the deck's fin root, the deck fin root equal
to the fin's own load plus `M_r`, and the AC's own 4–6× band
(`tests/test_ttail_induced_roll.py`). The shipped T-tails are
`concept_regional_jet` and `atr42_300`.

### One engine out

Closure-locked: each step exact to `ONENGOUT.BAS` (thrust, windmill drag, the
two tail-load terms, the moment equation and the integration), the
large-deflection chart closed against the published figure it fits
(§Control-surface effectiveness), plus the two
twin-turboprop fixtures executing the module end to end in
`tests/test_one_engine_out.py`. The printed twin oracle remains a deferred
item, recorded as such in the hub's provenance table.

## Sources

- Reference 1 Ch 9 (SELECT — tail criticals), Ch 10 (TAILDIST), Ch 11
  (ONENGOUT); Appendix A oracle pages per the hub's per-module rows.
- FAR 23.367, 23.421–23.427, 23.441–23.445; AC 23-9 (T-tail method, note 51).
- Dommasch, Sherby & Connolly, *Airplane Aerodynamics* (Pitman), §12:3 Control
  Effectiveness, figs 12:3 and 12:4 — the source of the control-effectiveness
  charts.
- `docs/25_notes/51_ttail_asymmetric_transfer_note.md` — the T-tail
  asymmetric transfer design note.

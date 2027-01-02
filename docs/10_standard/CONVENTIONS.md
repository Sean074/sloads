# Conventions Charter — Axes, Signs, Units, Load Contract, Case Identity

**Authoritative single source** for every axis/sign/unit/reference convention in sloads
(2026-08-05 process review, R8). The rules:

1. **Every physics or export step's design note must cite the sections of this charter
   it relies on, before code is written** (CLAUDE.md rule 1).
2. **Make it structural:** any cross-cutting convention gets a single-source code owner
   **plus a drift-guard test** the first time it is needed (§7 table) — never a prose
   rule alone. The units/SI history (three rebuilds before M4-20) is the cautionary
   precedent.
3. **A change to any convention here is a breaking change** — L-tier step, update this
   file, sweep every consumer.

**Complies with sstandards Rev B** (design note 68, #354). sstandards
(`../sstandards/CONVENTIONS.md`, a sibling repository) is the shared
frames/signs/units standard for the sconfig → sloads → sbeam chain. Where it and
this charter overlap, the standard is the shared authority, and this charter is
sloads' own statement of it. Everything sstandards §9 leaves out remains
sloads-specific and is owned here: the n_x sign, the gear V/D/S axes, case
identity, and the internal-load signs. Gate: `tests/test_sstandards.py`. It
checks sloads' owners against the vendored vectors
(`tests/data/sstandards_rev_B.json`, a copy that is never imported or fetched),
records the skipped blocks with their reasons, and asserts both deviations at
their recorded values. A new revision is adopted as its own tier-L item.

| Deviation | sloads value | Standard | Reason |
|---|---|---|---|
| **D-SL1** | `constants.RHO_SL = 0.002378 slug/ft³` | ISA 0.0023769 (+0.047 %) | the ported BASIC programs reproduce their printed Appendix A oracles |
| **D-SL2** | `constants.KT_TO_FPS_SUITE = 1.15·88/60` ft/s per kt, for `VSF` only | exact 1.6878099 (−0.068 %) | the same: the ENGLOADS gyro-thrust oracle; the exact `KT_TO_FPS` serves everything else |

Facts verified against code 2026-08-05, with citations. Line numbers drift — the cited
file + symbol is the anchor.

---

## 1. Frames and axes

- **sloads internal frame:** Imperial airplane axes, all lengths in **inches** —
  `x` = fuselage station, **+aft**; `y` = butt line, **+right** (starboard);
  `z` = waterline, **+up**. Loads: `fz` = lift (+up), `fx` = drag (+aft), `myy` = wing
  torsion about the spanwise y-axis (`sloads/export/coordinates.py:3-11`).
- **sbeam deck frame:** NASTRAN basic CID 0, right-handed; the sloads frame already
  matches, so the transform is the **identity** (`coordinates.py:13-16`,
  `SBEAM_CID = 0`).
- **`export/coordinates.py` is the single edit-point** for any sign flip, axis swap, or
  unit scale in the export channel — the **only** place a load or coordinate is
  multiplied by anything on its way to a deck. `report/applied.py` arithmetic is unit-free
  and routes every dimensional value through `to_grid`/`to_force`/`to_moment`/
  `to_pressure`; `_checked()` rejects dimensionally inconsistent unit sets at
  deck-write time.
- **Every delivered file states the frame, and states it from that owner (#242,
  2026-09-13).** A CSV forwarded to a stress engineer has no source beside it,
  and until #242 none of them said which way `+x` pointed — the per-file blocks
  said "right-handed about the airplane axes" and named torsion axes, which
  presumes the frame rather than stating it. The words are
  `export/coordinates.AIRPLANE_AXES` / `AXES_NOTES`, beside the map they
  describe, rendered into an **AXES** stanza of the methods stamp by
  `report/methods._axes_block` and by nothing else, so an axis that is ever
  flipped is flipped in one file and the sentence follows it. A file that is
  **not** wholly in that frame states its own exception in band: the gear
  report's `Ground-line V/D/S` are the manual's ground-line frame at the contact
  patch, and every other coordinate and load column on the row is airplane axes.
  A column name may not assert an axis its own file contradicts — hence
  `TorsionAxis`, not `MyyAxis`, on the applied files, the fin's torsion being
  `Mz`.
- **Reporting rules** (`SUMMARY_REPORT.md` §3.3): torsion always names its axis (wing
  LRA as %chord); moments state their sign convention; maxima carry a station;
  envelopes are two-sided.
- **Mass units are a distinct channel, and the one exemption from the all-1.0
  Imperial identity (C-5, 2026-08-08).** `CONM2` carries **mass**; the database
  stores **weight**. `DeliverableUnits.mass`/`.mass_inertia` on the SOLVER channel
  are lbf·s²/in and t; the HUMAN channel keeps lb and kg. The identity is
  `force / (mass × length) == g` — exact, and the *same number* in both systems
  (one standard gravity, expressed per length unit, derived once) — plus
  `mass_inertia == mass × length²`. `is_mass_consistent` is separate from
  `is_consistent` so the human channel can fail it without changing what any
  existing caller sees, and a writer refuses a set that fails it.
- **Inertia is never applied twice (C-6).** The `FORCE`/`MOMENT` deck is the
  *total* applied load and already contains inertia. No deck may both apply it
  and accelerate a mass set: the mass-check deck therefore carries **no load
  cards at all**, and sloads' inertia-only set is marked a comparison artifact
  in-band. This is structural, not a warning, because the failure reads as a
  heavier airplane rather than as a crash.
- **`weight.items` is the mass single source of truth (B-2, 2026-08-08).** One mass
  model, owned by `sloads/mass_distribution.py`. `MassItem.component` tags which
  structural component reacts each item's weight (`wing` / `fuselage` / `htail` /
  `vtail`); the tag is **explicit**, because every item in every project sits at
  `y = 0` (lumped airplane totals on the centreline) and no geometric inference can
  separate a wing-mounted engine from a fuselage one. The Ch 15 fuselage beam is
  *derived* from the tagged database; `fuselage_mass.stations` is an explicit
  override, and the difference is always reported, never silently taken. **The
  empennage surface weights follow the same rule since 2026-08-10**
  (`tail_surface_weight`, with `TailMassInput.panel_weight_lb` as the override) —
  they were the one consumer B1 left on a parallel model, and the cost was six
  airplanes' worth of air-only h-tail decks. **A row the wing carries part of
  states the share (design note 29, 2026-08-17):** `MassItem.wing_fraction` is the
  fraction of a row — weight and own inertias — reacted by the wing (both sides
  together), the remainder by `component`; both parts sit at the row's position,
  so WTONECG/WTENV read rows and are unchanged, and only the reaction partition
  splits — through **one owner, `mass_distribution.reacted_parts`**, which every
  by-component consumer (the partition and `balance`; the CONM2 header was a
  third until note 56 D-56.6 retired its wing-total sentence, every mass now
  sitting on a grid at its own CG) reads.
  `component_of` is exact only on a part. It is a fraction, not a pound figure,
  so G-5 burn-down and a D-25 loading fraction leave the split invariant. Written
  for the wing-tank fuel that sat inside an undivided fuel row on three fixtures
  and so rode both beams (3,800 / 4,000 / 1,200 lb).
- **The case's loading is the mass state of every inertia load (design note 63,
  #289, 2026-09-17).** One mass model, read once per case: WINGINER, NETLOADS,
  `body_loads` and the balanced deck take their masses from
  `reacted_parts(loading.items)` for the case they run — the entered D-25 loading,
  else the `derive_case_loadings` search, bit-for-bit the pre-v67 fallback — and
  `wing_mass` holds no mass of its own. The panel WINGINER integrates is **derived**
  (half the `WING`-tagged `PANEL` items, `mass_distribution.panel_weight`;
  `panel_weight_override_lb` the OV-1 override) and its concentrated masses are the
  `POINT`-carriage `WING` rows of the case's loading (`MassItem.carriage`, a typed
  tag: the taper cannot tell an engine from a spar by inspection). The item
  database is full span — every row at its own butt line — and the half-span
  models (WINGINER, the deck's mirrored wing set, the tie) are fed through **one
  projection**, `mass_distribution.half_span`: every off-centreline `WING` part,
  `PANEL` or `POINT`, must have its mirror image, or the state is refused with
  the parts named (`WingAsymmetric`), never run as one side doubled (#301). The
  search and the seed search test candidates — base and subset together —
  through it, an asymmetric entered loading is not derivable, and a database
  that fails is `wing_mass_asymmetric`. The per-case identity `Σ WING parts of the loading ==
  2 × (panel + Σ points)` is `mass_distribution.wing_state_tie` (G-63.1); the only
  second opinion left on the wing's mass is the panel override, reported by
  `wing_mass_tie` / `wing_panel_override_open` the way the fuselage's entered table
  is. Every `WingLoadResult`/`BodyLoadResult` names its `mass_state`.
- **The fuselage beam carries everything except the wing.** The empennage included
  — it hangs off the aft fuselage, so that beam reacts its weight. The wing is the
  one exclusion: it enters as the carry-through *reaction*, and applying it as mass
  as well would count it twice (the seam rule below). Hence the invariant
  `Σ(wing items) + Σ(beam stations) == Σ(all items) == W`, guarded by
  `mass_distribution.partition_closes`.
- **A cumulative torsion is not a free moment (2026-08-08).** `WingStationLoad.myy`
  is the torsion about the *root* reference and already contains the sweep and
  dihedral transfer of outboard shear inboard. Only the section `Cm` is a free
  moment. Any assembly that applies a strip's position offset must use the free
  moment alone, or it double-counts the transfer — worth 20 % of n·W·MAC.
- **An assembled balanced case closes in six DOF, by one rigid-body field**
  (plan 13 decision L-2, 2026-08-09 — this replaces the three-symmetric-DOF rule
  B2 shipped with). The relief is the d'Alembert field `f_i = −m_i(a_cg + ω̇ × r_i)`,
  owned by `sloads/rigid_body.py`. The three translational DOF stay decoupled
  ratios `n = F/W`, because the loading's centroid *is* the CG; the three
  rotational DOF are **one coupled 3×3 solve** on the assembled inertia tensor,
  because `Ixz` is 8 % of the ga6's pitch inertia and larger on the regional jet.
  The x DOF is not optional: nothing else in an assembled model reacts drag, and
  FAR 23's `nx` is that quantity. From the hub thrust card (§7) it reacts thrust
  too — `n_x = (D − ΣT)/W` — so a case whose entered thrust cancels its drag
  closes at `n_x = 0`.
  - **Every angular acceleration applies two force components, not one.** That is
    the difference between `Σw·d²` and a moment of inertia, and it is not
    uniformly small: pitch's omitted companion was worth ≤ 0.08 % of a node load,
    roll's was *larger than the roll term already in the deck*, and yaw's would
    have been 55 %. Slicing the field per axis is how a suite acquires three
    different errors from one omission.
  - **Every mass contributes its inertia about its own centre as a free moment**
    (decision L-3): a point row its entered inertia, a spread strip `w·c²/12` in
    pitch and in yaw. A spread row's *entered* inertia is dropped, or the spread
    is counted twice. A fuselage row spread along the body keeps its entered
    *roll* inertia, shared by strip weight: that spread is its pitch and yaw
    inertia only. The one owner is `sloads/mass_points.py`.
  - Angular accelerations are carried in **weight-space `1/in`** (g per inch of
    arm), the same convention that makes the translational DOF come out directly
    as load factors. `rigid_body.radians_per_s2` is the only conversion.
- **The residual is part of the deliverable.** A balanced case states its
  pre-closure residual and the relief applied, in the result, the UI and the deck
  header — the gate is on the physics, not on the correction.
  - **The scale is `n·W` with `n` floored at 1 g** (`BalancedCaseResult.gate_load_factor`,
    #288, 2026-09-17). A case near 0 g still balances a weight of lift against a
    weight of inertia; the *net* is what is near zero, and a residual stated
    against the net reads 37 % where it is 0.9 % of the loads the case carries
    (`concept_heavy`'s NLAA, a −0.024 g VD gust; re-measured at #291). Every case above 1 g is
    unchanged by the floor; the relief fraction reads the same owner.
  - **The force residual grows with α, and that is a stated characteristic of
    the assembly, not a defect in the strip integration** (#391, measured
    2026-10-20). The strips integrate to the balanced point's lift to 0.1 %;
    what differs is the resolution into body axes. The point's normal force is
    `lz = L cos α + D sin α` with `D` the **airplane** polar's drag, while the
    distributed set carries two things short of it: the **non-wing drag's
    normal component** `D_nw sin α`, because `body_axial_set` applies the
    non-wing drag along `x` alone; and the **angle difference**, because the
    strips resolve at their own `CL/m − Awo` and the point at the polar's `α`.
    At the stall points the shortfall is 2.2 % of `lz` on the ATR fixture as measured at #391 (1.9 drag,
    0.4 angle), 1.0 % on `baron_58`, 0.3 % on `ga6_normal`, and an excess of
    1.5 % on `concept_regional_jet`, whose angle term (−3.3 %) outweighs its
    drag term. The closure spreads it as a uniform load factor over every mass,
    so equilibrium holds and only the wing/body split moves: carrying the drag
    term on the body instead moves the governing wing-root bending by at most
    0.24 % and the governing body bending by at most 0.62 % on the four
    fixtures, and one non-governing case by 9.7 % (the ATR's VS engine-out body
    bending). That is inside the base-method band (`theory_sources.md`
    §Base-method uncertainty), so the carrier is parked with that number. Which
    aerodynamic forces the body carries is the open question of the power-on
    balance study (#226 with #218), and this term is measured there. The one
    1 % gate it crosses, the ATR's VS engine-out cases, is pinned with its
    number in G-66.16.
- **A residual the airplane is not meant to balance is reported, never gated**
  (plan 11 §10, extended by plan 13 decision L-5, 2026-08-09). Two of the six DOF
  can carry an *applied* load by design: `residual_mx` on a rolling case is the
  aileron couple (FAR 23.349), and on a **lateral** case `residual_fy`/`residual_mz`
  are the fin's side load **in full** — nothing in an airplane cancels a rudder
  kick; it yaws and rolls, and the closure *is* that motion. Applying a 1 % gate
  to those components would either be vacuous or force a fictitious balancing
  load into the case. What is gated instead is the case's **symmetric half**:
  remove the fin set and the force and pitch residuals must be what they always
  were. They are, to the last digit, because a fin set carries `fy` and `mz` only
  — asserted rather than argued, since a frame-map slip landing the fin's normal
  force back on `fz` is exactly what would break it.
  - Where a residual ceiling has to be stated above the 1 % gate, it is stated
    **per fixture and per family** (`symmetric`/`lateral`), never widened for
    everyone: the lateral cases sit at V-n points the symmetric families never
    visit, and one merged number would stop the symmetric bounds from biting.
- **A lateral balanced case states its wing-body sideslip term, in-band**
  (decision L-7; design note 19 rev. 3, shipped 2026-08-17). Beside the fin's
  load the suite computes the **wing-body side force and yawing moment in
  sideslip** — `Cy_β`/`Cn_β` per degree from DATCOM 5.2.1.1 / 5.2.3.1 on the
  fuselage outline (`sloads/lateral_body_aero.py`, oracle-locked to Digital
  DATCOM's printed sample output at ±0.1 %) — and applies them as one
  `body-aero` load (side force at the body side-area centroid, free couple
  closing `Cn_β` about `xw`) when `aero_coeffs.lateral_body_aero.enabled`.
  **Off by default**, because the term is not conservative in one direction:
  the body's yawing couple is destabilizing and **opposes** the fin's, so with
  the term off the yaw acceleration is **over-stated** and the inertia it drives
  conservative; the body-and-wing side force acts the same way as the fin's
  restoring load at `+β` — it **adds** — so with the term off `n_y` is
  **under-stated** and the lateral translational inertia it drives is **not**
  conservative on any component. Every lateral case states which it did
  (decision L-7.16): the *estimated* force and moment it does not carry, or the
  applied numbers, and either way the fin + body `Cn_β` about `xw` with its
  static-directional-stability verdict (FAR 23.177; flagged, never silently
  emitted). Signs: DATCOM's `+Cy` = starboard matches this frame; DATCOM's
  `+Cn` = nose starboard is **negated** into `+mz` = nose to port, so a
  destabilizing body `Cn_β` is *positive* here. The fin's own design load is
  SELECT's, unchanged; SELECT publishes each condition's `β` and the fin's own
  derivatives, and the balance re-derives neither. The caveat travels as a case
  note into the deck `$` header and the report; it does not live only in
  documentation.
- **A ground case is a balanced free-free case, and it carries no base load
  factor** (decision **G-1**/**G-6**, step 10 piece 3). Ground conditions are born
  in the assembled deck — a ground case is irreducibly three-dimensional (drag and
  side load at a contact patch well below and off the fuselage beam line), so
  building it in a planar per-component view first would put the primary
  deliverable second. Its inertia set enters at `n_z = 0` and the **whole**
  rigid-body field is solved, which is what FAR **23.471** asks for: *"the
  external reactions must be placed in equilibrium with the linear and angular
  inertia forces in a rational or conservative manner."*
  - LANDLOAD's `NVP`/`NDP`/`NS` are **never consumed** — they are translation
    only, and they are stated about the **ground line**, so consuming them would
    put a frame rotation in the load path. They are the independent closed-form
    **check**: rotate the solved field back to the ground line through the case's
    own `ρ` and it reproduces all three, exactly. The rotation lives in the gate,
    where an error is loud.
  - `RESIDUAL_GATE` does **not** apply to the ground family, and that is physics
    rather than an exemption — the same standing as the lateral and h-tail
    cases. A ground case has nothing to trim against, so its pre-closure residual
    *is* the applied gear load by construction.
- **The ground reaction is applied at the point Appendix A's own column names,
  and transferred to the gear reference point** (decisions **G-2**/**G-12**,
  amended by design note 39 **AP-1**, 2026-08-29). The point is per family and is
  the manual's, not a choice: the **axle** on the landing attitudes (cases 1–12)
  and on 25/26, 28/29, 31/32; the **ground contact point** on the handling ones
  (13–24) and on 27, 30, 33. The split is physical — the level-landing drag is a
  *spin-up* load reacted through the bearing at the axle, while braking torque is
  internal to the wheel/leg free body and leaves the patch force where it acts —
  and it is measurable: applying every case at the patch instead invents up to
  524,302 lb-in of pitching moment on the landing attitudes (#139).
  The move to the trunnion
  is ours and carries the lever-arm couple, which makes it a change of
  *description* and not of load. The reference point is an **explicit input**
  with an explicit carrier (`BODY`/`WING`): a wing-carried reaction relieves or
  reverses inboard wing bending and reaches the fuselage only through the
  carry-through, so applying it to the body beam over-loads the fuselage *and*
  hides a real wing sizing case — wrong in both directions at once. `±tread/2` is
  not the answer; that is a **wheel** dimension, and the axle butt line is not the
  trunnion butt line. **The mass model must agree with the carrier** (guard
  `gear_carrier_mass_disagrees`): a `WING`-carried leg's weight belongs to
  `MassComponent.WING`, per side at carriage `POINT` (note 63), or the same
  structure carries the load but not the weight and the wing loses the inertia
  relief its own gear provides. Corrected on `dhc8_dash8`, 2026-08-15.
- **Ground and flight are separate governing families** (decision **G-9**). They
  are never compared for a maximum and no single envelope over both is claimed:
  the two load different structure by different paths, and the value of a
  governing table is naming *which* case governs, which a cross-family `max()`
  destroys. Stated as a standing limitation, not left to be inferred from the
  absence of a comparison. The engineer's opt-out filter *does* reach `LG-` ids —
  a family that is scopable, but never auto-enveloped. **The combined station
  envelope G-9 filed as a follow-on is decided against permanently** (**D-28**,
  2026-08-18, issue #11 closed as decided): on the fuselage the two families are
  assessed with *different internal-pressure companion cases*, so their station
  extremes belong to different total load states, and sloads — which excludes
  pressurization permanently (**D-24**) — cannot form the correct combined state
  from its own outputs at all. Wing and empennage carry no such companion; the
  deliverable stays per family uniformly rather than per component. Combining is
  the consumer's act, performed with their own pressure cases in hand.
- **A surface's inertia is built on the acceleration along *its own* normal axis**
  (2026-08-10, superseding decision L-8 for the per-condition view). The h-tail's
  normal axis is the airplane's vertical, so one term does it: `−n_z·W_ht`,
  bending. The **fin's normal axis is lateral**, so the same acceleration does
  something else entirely to it and it takes two terms: `−n_y·W_vt` bending
  (sideways) and `−n_z·W_vt` **axial** along the span, which compresses the
  surface and bends nothing. `n_y` is the fin's own side load over the case
  weight — the free-free lateral response to the only lateral aero this suite
  models, so it carries decision L-7's caveat and its **relieving** effect
  (exactly `W_vt/W_case`) is stated in-band as unconservative. A condition naming
  no V-n point has no case weight and therefore no lateral term, said rather than
  guessed. Owner: `tail_span.distribute`'s separate `n_normal`/`n_axial`
  parameters, so a vertical factor cannot be passed for a fin's bending direction.
- **The assembled case still applies each mass exactly once** (decision L-8's
  surviving half). The balanced case accelerates the `VTAIL`-tagged mass items in
  its closure field at its own `n_y`/`ω̇`, so the **applied aerodynamic set** it
  reads from `tail_span` must be air only: `balance.vtail_sets` takes
  `fz - f_inertia`, never `fz`. The applied load set and the assembled case each
  carry the fin's mass — in different fields, once each.
- **An empennage surface's weight comes from the mass SSOT** (2026-08-10).
  `mass_distribution.tail_surface_weight` sums the `htail`/`vtail`-tagged
  `weight.items`; `TailMassInput.panel_weight_lb` is an explicit override only,
  marked by `weight_is_override`, and the gap is reported by
  `tail_reconciliation` either way. This is plan 11 B-2/B1's rule applied to the
  surface the step left behind — before it, no fixture set a `tail_mass` and
  every h-tail deck the suite shipped was silently air-only.
- **A load that a free-body cut introduces is never applied in the assembled model**
  (plan 11 §4). *Retired as a live rule by design note 56 D-56.2, kept as the reason
  the surviving artifact is shaped the way it is.* The five per-component decks each
  took a cut and carried the cut reaction as an applied load, and the standing hazard
  was one of those reactions reappearing in the assembled model, where the solver
  recovers it instead. No cut model ships now: the LRA beam model is the whole
  free-free airplane, so there is no cut reaction anywhere in the package to
  double-apply. A new component view would reinstate the rule with itself.
- **Per-component moment reference for an exported deck (E-2, 2026-08-08).**
  *Also retired by D-56.2, and for the opposite reason: the premise it argued
  against is now the fact.* A deck's moment resultant is meaningless without the
  point it is about, and E-2 held that no single airplane-wide point served,
  because the decks were per-component beam models rather than an assembled
  airframe — so each stated its closure about its own reference, read from its own
  `GRID` cards (wing → its root station, body → its aft-most station, tail → its
  leading-edge chord station; the control decks carried no geometry and stated a
  force closure only). One assembled airframe ships, so it has one reference and
  states it once.
- **Beam torsion is not a rigid-body moment.** The exported wing `Myy` is a beam torsion
  about the LRA. Because the station `x` sweeps aft and the station `z` rises with
  dihedral, the rigid transfer term `Σ (p − ref) × F` is of the *same order* as the
  torsion itself (≈ −93,300 lb-in against a −91,400 lb-in root torsion on `ga6_normal`
  PHAA). A deck's torsion claim is therefore about its applied `MOMENT` cards; only the
  bending claim integrates the `FORCE` lever arms. `export/equilibrium.Resultant` carries
  both sums (`m0` and `m`) so a checker cannot silently use the wrong one.
- **Torsion reference = the LRA = the assumed elastic axis (closed 2026-08-16,
  note 24 R-7d).** The formerly-open load-application-axis vs elastic-axis
  question is closed by one sentence, stamped in the LRA model's deck header:
  *grid line = LRA = the assumed elastic axis at the entered `ref_axis_pct`
  chord; torsion is about it.* The fixtures enter 0.40; the schema default
  stays unset (effective 0.25, the original reporting), and the LRA beam-model
  exporter **refuses** an unset axis rather than assuming one (R-7c). An
  **imported** beam line (step 12 import) is the consumer's elastic axis by
  definition, so the question does not arise there.

### 1.1 Airplane state and control signs (verified extraction 2026-08-09; SC-1…SC-6 approved 2026-08-10)

Documented from code — clarifications of existing behavior, not changes. Full
evidence trail: `docs/25_notes/20_sign_convention_report_section.md`. The
formerly-absent conventions are now **decisions of record** (user-approved
2026-08-10, labels only — no computed number changed):

- **SC-1 — Sideslip:** `+β` = relative wind from **starboard** (nose left of
  the flight path); the fin's restoring load is then `−fy`, so SELECT's
  negative entered yaw angles (−19.5°/−15°) are the `+β` cases.
- **SC-2 — Rudder:** positive `δr` = trailing edge toward **port** (left
  pedal), producing `+fy` and `+mz` (nose-left) — matching the code's unsigned
  `RD → +fy`.
- **SC-3 — Rates:** rates/accelerations are stated right-handed about
  `(x, y, z)` with the physical senses below; attitude angles are stated **not
  modelled**, never given an invented sign.
- **SC-4 — Twist:** twist-table entries are the section zero-lift angle,
  **nose-up-positive in the same α sense**, relative to the waterline
  ("WL to section zero-lift", `airloads.py` `_twist_angle` use); washout (tip
  nose-down) enters as more-negative tip values. Verified in the basic-lift
  formula `c·cl_b = (mo/2)(ac − Awo)c` — a more positive entry lifts more.
- **SC-5 — Gear reactions:** stated per wheel in airplane axes — V +up,
  D +aft, S +starboard; the FAR 23.485 inboard/outboard literals keep their
  printed signs.
- **SC-6 — Aileron hand:** deflections stay per-direction magnitudes; a handed
  rolling case names its pair from the case suffix ("R = right TE-down / left
  TE-up"), never a global `δa` sign.

The report states all of this once, in its required **"Axes and sign
conventions"** section (`SUMMARY_REPORT.md` §4.2.1), single-sourced in
`sloads/report/conventions_tex.py` (§7 table).

- **Physical senses of positive moments** (forced by the right-handed
  +aft/+right/+up frame, not a choice): `+mx` = starboard wing up (roll to
  port), `+my` = nose-up pitch (the one stated instance: `validation.py:609`),
  `+mz` = nose to port (yaw left).
- **α is nose-up positive, waterline to relative wind** (`alpha_wl`); +α ⇒
  +lift, `C1 > 0` enforced (`flight_envelope.py:154-176`, `validation.py:631`).
  Tail: `AT = alpha_wl + IT − E`, downwash `E` positive-defined and
  subtractive; +IT = tail chord nose-up vs the waterline; +AT ⇒ up (+`fz`)
  tail load (`select.py:237-250`).
- **Elevator is TE-down positive** ("TE dn +", `select.py:216, 303`); travel
  limits `EUP`/`EDN` are stored magnitudes, the −1 applied at use
  (`select.py:369-376`). **Aileron** deflections are stored magnitudes per
  direction (down = TE-down +, up applied negative, `aileron.py:68-75`); which
  wing is deliberately unstated — hand exists only at assembly (§7.1).
  **Rudder** `RD` is an unsigned magnitude; +RD always yields +`fy`
  (starboard) fin load (`select.py:591-595`); sideslip yaw angles enter
  negative (−19.5°/−15°, `select.py:646-662`), so the yaw and rudder terms
  oppose.
- **Load factors:** `nz` +up; `nx = −DX/W` (the inertia/deceleration factor,
  negative for ordinary aft drag, `select.py:117-169`); `n_y = L_v/W` +
  starboard (`modules/balance/`, the package docstring's lateral section). Station inertia `fz = −NZ·w`
  (`body_loads.py:188`); wing-inertia inputs enter as `Nz = −NZ`
  (`wing_inertia.py:22-25`).
- **Gusts:** `Ude` is a positive magnitude; the ±hand is the caller's factor
  (`ng = ±1`, `flight_envelope.py:227`) or, laterally, reflection
  (`select.py:603-616`).
- **Wing torsion physical sense:** `+Myy` = leading-edge-up (derived from
  `my = (x_lra − x_load)·fz`, `coordinates.py:218-222`); a lift resultant aft
  of the axis gives the negative root torsion the Appendix-A oracles print.
  Spanwise bending `Mxx`/`Mzz` are positive-magnitude integrals; the CID-0
  vector map (owner `bending_moment_vector`, reached for the applied set through
  `report/applied.py::applied_body_moments`) sends `Mxx → +x` unchanged and
  `Mzz → −z` negated (`coordinates.py:93-122`).
- **Attitude angles (φ/θ/ψ) and body rates as state do not exist in the
  suite** — only the closure accelerations `p̈/q̈/r̈` (§1) and the unsigned
  gyroscopic body rates (§5, all four sign permutations enumerated,
  `engine.py:294-339`). No document may imply otherwise.

## 2. Units

- **Imperial is canonical internal**; calc runs in the original program's units. SI is
  presentation only, converted at the boundary (`sloads/units.py:1-12`,
  `00_program_overview.md` Units).
- **Two deliverable channels (M4-20 decision D-19):** `Channel.HUMAN` (the report,
  CSVs, the issue package's `data/` tables: N·m, kPa) vs `Channel.SOLVER` (sbeam span CSVs + bulk data: **N·mm**,
  **MPa** — every derived unit is the base units combined). Resolve the set **once per
  bundle** with `units.deliverable_units(system, channel)` and pass it to every writer;
  never mint one per file. `DeliverableUnits.is_consistent` enforces
  moment = force×length and pressure = force/length².
- **Airspeed/altitude carve-out:** KEAS and ft in both systems, never converted
  (`units.py:95-99`).
- **In-band statement mandatory:** every deliverable file states its unit set
  (`units_statement`, `units.py:530`).
- **An SI artifact states every number in SI, its prose included (#338).**
  `convert_results` converts values, never text, so a number a calc builder
  formats into a string stays Imperial in every channel. Two rules close it:
  - A **computed** sentence that states a quantity is a `units.UnitText`
    (built with `unit_text(..., Quantity(value, "in"), ...)`). It holds its
    numbers as Imperial values and renders them only when a writer calls
    `render(system)`. It has no implicit `str()`. The provenance notes are
    built this way: side of body, spar stations, wing post, h-tail
    attachment and waterline, fin root, fuselage LRA and centre line. So is
    every `Joint.note` and every LRA-deck `ASSUMED:` line.
  - A **persisted** record keeps the number out of its text. The number is
    a value the record carries, and the writer states it in its own
    channel. Examples:
    - the body result's `wing_station_note` is a clause with no number in
      it, and §8 states the station from `x_wing`;
    - WTENV's `(none -- ...)` ballast marker names no station, because the
      moment-balance station and the fuselage extent are value rows.
  - **Case names and the project name are identifiers.** They are the same
    in every system, so a re-weighted ground case keeps its "at 36,817 lb",
    and the SI LRA deck says so once above its case map.
  - A result's persisted `notes` are rendered in Imperial
    (`tail_span.imperial_notes`).
  - **An analysis page follows the toggle in its words too (#339).** Every
    input-consistency warning's `message` is a `UnitText`;
    `render_consistency_warnings` renders it in `active_system()`. The page
    advisories take the page's system. A check whose contract is equality
    gives its quantities an `apart=` group, so they print apart in kg as in lb.
  - Gate: `tests/test_si_artifacts.py` (SA-4 for the pages).
- **The `-ULT` marker is part of the units string** — it converts with the unit
  (`lbs-ULT`/`N-ULT`, `lb-in-ULT`/`Nmm-ULT`, `lb/in^2-ULT`/`MPa-ULT`); mapping table
  `_ULT_UNITS` in `sloads/report/render.py:101`. Non-load units never carry it.

## 3. LIMIT load contract — stated, never applied

- **Every load sloads delivers is LIMIT.** The calc emits LIMIT and so does every
  surface: the module pages, the case index, the oracle technical report, the
  exported CSVs **and the sbeam deck**. The safety factor of
  14 CFR 23.303 is **stated per case and applied nowhere** — there is no
  render/export boundary multiply left to point at (design note 49 **OR-116**,
  which overrules note 48's OR-87 and OR-93).
- **The sizing step applies it** (**OR-117**). A deck goes to a solver that sizes
  structure to ultimate, so the deck **states, per subcase, the factor it did not
  apply** (`export.deck_format.basis_sentence`) and the recipient applies it.
  The sentence cites the factor paragraph of the project's certification basis
  (`safety_factors.factor_paragraph`: 23.303, or 25.303 on Part 25), and a file
  that prints a paragraph beside a case id prints the case reference's, through
  `case_ids.stated_paragraph` (guard `tests/test_stated_paragraph_agrees.py`).
  That statement is the obligation which *replaces* the multiply, and it is
  gated: **G-OR-73** (`tests/test_deck_basis.py`) holds every deck and its
  companion document to it, and **G-OR-74** (`tests/test_basis_statements.py`)
  holds every rendered document, **every string the GUI puts on screen** and
  **every page of the user guide** to the same claim — captions, headers and
  download-button labels alike, swept from the `tests.helpers.GUI_TREES`
  sources rather than driven through Streamlit, so no page can escape by
  having an unvisited branch (#192), and `docs/60_guide/` walked as Markdown
  (#282). **The guide is the channel that teaches the contract**, and it was
  the last one asserting it with no owner: `03_conventions.md` stated *"Every
  deliverable load is ULTIMATE … applied exactly once, at the render/export
  boundary"* — the rule OR-116 inverted — through the whole of the milestone
  that removed the multiply, because no gate read prose written in Markdown.
  The sweep kept the eight uses of the word that are true (the two
  prescribed-ultimate families, and the blocks that are not loads) and
  corrected the other sixteen. It also cost the checker four new claim shapes:
  a chapter states a block's basis in a parenthetical with no verb in it —
  *"(ULTIMATE, `-ULT` units, SF stated)"* — and every pattern until then was
  built around one, while `LIMIT × 1.5` written in the deliverable's own
  capitals read straight past an ASCII-lowercase pattern.
- **No path in `sloads/` multiplies a load by a safety factor** — **G-OR-71**,
  a scan over the whole tree (`tests/test_limit_channel.py`). The structural form
  of the rule, because prose could not hold it: the multiply came out of 81 sites
  across 7 files, and one creeping back would be invisible to every other gate
  except G-OR-72, which sees only the balanced deck.
- **No render surface takes a basis argument.** Note 48 built `report.LoadChannel`
  as a switch and defaulted it to ULTIMATE so the frozen `oracle_app` needed no
  edit (OR-77); note 49 OR-116 put the project on one basis and removed the
  `ULTIMATE` member, and #29 (2026-10-18) removed the type and every `channel=`
  parameter with it. A caller that wants a second basis has nothing to ask;
  **G-OR-44** (`tests/test_limit_channel.py`) asserts no renderer, CSV writer or
  stamp takes one and no shipped source names `LoadChannel`.
- **The `-ULT` marker survives on exactly two families** (**OR-118**):
  23.367(a)(2) engine-failure unsymmetrical loads and 23.561(b) emergency-landing
  inertia are prescribed as ultimate loads and cannot be un-factored. They are
  the only ultimate loads in the project, which makes the marker rare enough to
  be conspicuous — its whole purpose. A **shared column header** is marked only
  when *every* case in its table is already ultimate (**OR-118a**); otherwise it
  is plain and the per-case `SF` column carries the basis. **G-OR-51** pins the
  marker in both directions across every fixture.
- **LIMIT or ULTIMATE is the load type's class, never the factor's value (#516).**
  The owner is `load_types.LoadType.load_class`, read through
  `safety_factors.is_ultimate` (one case) and `shared_ultimate` (a table). Any
  positive factor may be entered against a load type (design note 90 D-90.4): a LIMIT type stated
  at 1.0 is still a limit load, and an ULTIMATE type stated at another factor
  is still ultimate. The marker, the deck's basis sentence and the report's
  banner follow the class and state the factor beside it as entered. Nothing in
  `sloads/export/` or `sloads/report/` compares a value with 1.0 (guard
  `tests/test_load_class_owner.py`).
- The `safety_factor` field states the factor. The record that a load is already
  ultimate is its load type.
- **Loads only** — forces/moments/pressures. Never geometry, weights, inertias, areas,
  speeds, angles, or dimensionless load factors (`units.is_load_unit` — moved there at
  note 48 OR-83 and read by both the render boundary and
  `safety_factors.prescribes_factor`; `load_keys.py` marks application points
  "geometry, never scaled"). **The unit string is not sufficient and the producer has
  the last word (#170):** a value carrying load dimension that is not a load declares
  itself with a `units.NON_LOAD_QUANTITIES` hint on its `LoadValue.quantity` —
  `"mass"` (a weight in `lb`), `"characteristic"` (an engine's own torque *rating*, the
  input to a design torque), `"diagnostic"` (`balance`'s pre-closure residual, a
  statement about how well the case closed). Each takes no `SF` cell and no `-ULT`
  marker, while the real loads of the same condition keep both. A hint answers
  load-ness only — SI dimension is a separate question about the same field, and a
  characteristic still converts `ft-lb` → `N·m`.
- **The load type table owns the policy** (`sloads/load_types.py`, design note 90;
  `sloads/safety_factors.py` is its view with the project's overrides laid over it).
  **Table 1, the input:** one row per load type, the kind of analysis case, with its
  Part 23 paragraph, its Part 25 paragraph where one applies, and its safety factor.
  Part 23 is the baseline: `N/A` under Part 23 is a load type that exists only for
  Part 25, and a blank under Part 25 means no Part 25 paragraph is assigned yet. A
  load type has one factor; a 25.302 failure case is a row of its own with the factor
  its probability gives. The list is the program's and a project cannot add a row.
  **The register is every case type sloads calculates; the delivered set is a
  selection from it**, so a calculated case has its load type and factor whether or
  not it is delivered. **Table 2, the output:** the case index, which states each
  load condition's id, load type and factor; its `Run` column is the flight point a
  pick was taken at, itself a load type. **Every case names its load type where it is
  minted** (`CaseRef.load_type`, or `load_type` on a load-stating condition with no
  case id), and `GoverningTable.factor_for(case)` reads that row. **A case states the
  paragraph its load type holds for the project's basis** (#498): the stamp that
  writes the factor states `CaseRef.far_reference` from the row (on a replaced
  reference: a stamp never changes the project), the Part 25
  paragraph on a Part 25 project where the row has one, else Part 23, and every
  table that prints a case id reads it through `case_ids.stated_paragraph`. A
  result's own `far_reference` stays the module's citation, which the coverage
  table reads. No regulation
  reference is read to decide a factor, and a load case that names no registered load
  type is refused by name, never defaulted:
  `tests/test_safety_factors.py::test_a_load_case_that_names_no_load_type_is_refused_by_name`.
  A power-on twin and a substitute are their parent's load type. A derived condition
  is a load type of its own, one per parent type: the T-tail's induced roll
  (23.427(c)) has one per fin load type, so the load induced by the 23.367(a)(2)
  engine failure is stated at 1.0 from its own row and nothing is inherited when the
  case is built. **A project edits a factor per load type**
  (`safety_factors.overrides[]`: `load_type`, `factor`, `basis`). Any positive factor
  is accepted; the basis is required; one below the regulation's value warns and one
  below 1.0 warns again; a project file with a malformed override is refused on load.
  **An edit reaches every statement of the case (#528).** A case type that mints
  its own factor away from a stamped carrier takes it from the table where it is
  minted (ONENGOUT's `_load_cases`); no sentence in `sloads/report/`,
  `sloads/export/` or `sloads/modules/` states a factor as a number of its own; a
  note under a table with no `SF` column reads its rows' factors
  (`_stated_factor_phrase`); and the deck's basis sentence says *entered* for an
  edited load type and does not attribute the number to the regulation
  (`safety_factors.is_edited`). Guard `tests/test_edited_factor_everywhere.py`
  edits every load type at once.
  The regulation groups (14 CFR Subpart C's section groupings) are a column of the
  table and the source of a row's basis text, and decide nothing. **A case has one
  factor**: the case index refuses to be built when two deliverables name one case id
  at different factors. A row no module produces a case for (water loads, emergency
  landing) says *Not computed* first in its basis, and `tests/test_load_types.py`
  ties the list to what the fixtures produce in both directions. No current text may
  say a factor is applied: `tests/test_safety_factors.py` sweeps the code and the
  present-tense documents for that wording.
  **No reader of a factor defaults one either** (#180, review R-10): a dedicated
  load carrier's factor is read through `export.deck_format.case_sf` and a
  condition's off the condition, never through a `getattr` fallback — the field
  is minted by every producer, so a fallback is dead the day it is written and
  would silently resurrect a flat 1.5 under a rename. A condition that
  prescribes no factor carries `None`, which is neither 1.5 nor 1.0, and every
  SF cell is rendered by `report.render.sf_cell`, which prints it `N/A`.
  `tests/test_safety_factors.py::test_no_factor_is_read_through_a_getattr_fallback`
  parses the package and fails on the pattern's return.
  **And no surface reads a module's own minting instead of the table** (#177,
  review R-6): `sloads.registry.register` stores every runner *wrapped to
  stamp*, so a result that has not been past the governing table is not
  something a caller can obtain — `registry.get(name)` is the only door, and
  importing a module's `run` directly fails
  `tests/test_safety_factors.py::test_no_module_runner_is_reachable_unstamped`.
  The load **builders** are the second door, and are closed the same way: every
  `build_*` that returns factor carriers is decorated `safety_factors.stamps_factors`,
  because the applied-load files and the report's station tables are written
  from the builders, not from a `run`. An edited load type states its edit in
  every file of the issue package
  (`test_an_edited_factor_is_the_one_every_package_file_states`).
  Stamping had lived in `run_all_modules` alone, so the five callers that ran
  one module — the GUI's per-module blocks, the oracle report's own run point,
  the step figures, the engine rows behind the deck, the fleet view — silently
  ignored a project override and printed the dataclass 1.5 where the table
  prescribes no factor. A producer's `far_reference` names the
  **case**, never the component; it is what a reader sees, and decides no factor.
  The other way a case can miss the table is by having nowhere to put the answer:
  `stamp()` writes the factor onto each result's `safety_factor` carrier and used
  to pass over an item without one on a bare `hasattr` gate. That is recorded in
  `GoverningTable.unstampable` (review CR-B-6, #43) — an unstamped result is one whose report figure and
  whose bulk-data card can still state different factors, which is the F-R1
  defect class — and a test asserts it is empty on every shipped path.
  Layer 1 is `DERIVED_FACTOR`: `LIMIT → 1.5`, `ULTIMATE → 1.0` (14 CFR 23.303/25.303).
- **Comparisons between load cases are made on the ultimate basis; deliveries
  stay LIMIT** (design note 58, 2026-09-11). A governing-case pick or a
  cross-case envelope taken over cases whose *prescribed* factors differ ranks
  quantities the structure is not sized to — the fin is where it bites,
  23.367(a)(2) being ULTIMATE SF 1.0 among LIMIT 1.5 cases (note 44 OR-172) —
  so any such comparison keys on `safety_factors.ultimate_basis`
  (`|value| × SF`; on a uniform set this is the raw ranking, so nothing moves
  where factors agree), and a pointwise *value* envelope is a same-basis
  construct: `safety_factors.uniform_factor` decides, and a mixed-factor
  selection is **refused by name** — there is no honest mixed value to
  publish, and an ultimate-scaled trace would deliver a factored load (the
  G-OR-71 class). No output draws such an envelope; one that does asks
  `uniform_factor` first. The comparison basis is
  a key, never a delivered value: note 49 OR-116 stands by explicit ruling
  (#193 closed decided-not-done). Guards:
  `tests/test_safety_factors.py::test_the_ultimate_basis_is_magnitude_times_the_prescribed_factor`
  + `::test_uniform_factor_names_the_shared_factor_or_refuses`,
  and G-OR-113 re-keyed with the no-flip pin
  (`tests/test_oracle_report_oei.py`).
- `ConditionResult.safety_factor` is the **carrier** (`Optional[float]`, default
  `constants.ULTIMATE_FACTOR = 1.5`). Three values, three meanings, and they are
  not interchangeable: **1.5** a limit load, with 1.5 stated and left for the
  sizing analysis; **1.0** "already at ultimate" — apply nothing further, marked
  `ULT SF=1.0`; **`None`**
  *not a load case at all*, rendered `N/A` (#154, design note 48 OR-82).
  `safety_factors.prescribes_factor` is the single owner of that last
  distinction — a condition prescribes no factor exactly when it states no value
  in load units **and** carries no `case_ref`. The `case_ref` clause is
  load-bearing: SELECT's critical wing conditions publish no load value (their
  loads live on `WingLoadResult`) but are load cases whose deck cards state a
  factor. Measured, 38 conditions prescribe no factor on both shipped
  airframes. The table **writes** the carrier at three
  boundaries (`registry.run_all_modules`, `report.content.component_loads`,
  `balanced_run`), so the report's SF column and a deck's `SF=` marker cannot
  disagree about one case (the defect class review finding **F-R1** closed).
- **The table is fully user-editable, including the regulation rows**
  (`Project.safety_factors`, schema v46) — safe for every number sloads prints,
  since no number is scaled by it, but *not* for the deliverable: it changes the
  factor **stated** against a case, and so the ultimate load a sizing analysis
  will derive. Four mitigations are part of the contract: an override is declared in the report **and**
  the methods stamp, it must state a basis, an override **below** the derived value
  raises a certification-risk warning (`validation._check_safety_factor_overrides`),
  and no shipped fixture carries one.
- Closure is exact rather than scaled: `sum(dFz) == root`. **G-OR-72**
  (`tests/test_export_equilibrium.py`) asserts the deck's `FORCE` resultant closes
  against `nz × W` **without** the factor — every other deck check in the suite is
  scale-invariant and so cannot see the basis at all, which is why this one had
  to be written rather than inferred from a green suite.
- Every artifact still states its basis **in band**, per **M4-15**
  (`PROGRAM_SPEC.md`) — a stamped file travelling on its own says what it is,
  and now says who applies the factor. One basis for the project does not make
  the statement redundant: it makes it uniform, and it is the only thing standing
  between a recipient and a 1.5× error now that the numbers themselves no longer
  carry the answer.

## 4. Case identity

- `CaseRef` (`models/results.py:17-40`): `case_id = "<component>-<seq>"` (`W-01`,
  `HT-03`, `VT-02`, `F-04`, `EM-01`, `LG-05`), minted **once** by the first module that
  names the condition, never re-minted. Prefix taxonomy + banded allocator:
  `sloads/case_ids.py`.
- Row identity: stable `LoadValue.key` (machine identity) vs cosmetic `label` (M4-9);
  cross-module keys centralized in `sloads/load_keys.py`.
- **One ID per physical condition (M4-2).** Two modules delivering the same case carry
  the *same* `CaseRef` — SELECT's wing `CriticalCondition` and the WINGINER/NETLOADS
  distribution derived from it are one case with one id, not two. The wing `seq` is a
  property of the condition (`case_ids.WING_SLOTS`), not of its position in a list, so
  ids do not float when the envelope or the case list changes. Modules that mint their
  own sequence into a shared prefix are **banded** (`case_ids.py`; ONENGOUT at
  `VT-30..`), and `tests/test_case_ids.py` fails on any collision.
- **An assessment id is `ASM-nn`, and is no release id (design note 92 D-92.10, #535).**
  A case of an assessment set (`sloads assess`) takes `ASM-01` on by its position in the set
  (`case_ids.assessment_case_id`), deck subcase 5900 + nn. No component mints into the prefix,
  so no SELECT search and no case index reaches it; `assessment_cases.csv` is the table that
  answers the id. Guard: `tests/test_assessment.py`.
- **Every id is a key that a delivered table answers (design note 92, ruled at build).**
  A balanced flight condition is known by its V-n case number, a delivered case by its
  release id. Each is unique in its table: `data/vn_conditions.csv` by `Case`,
  `data/case_index.csv` by `ID`. The case index states the `V-n case` of every case
  taken from a flight condition, so a release id is looked up to its run in one step,
  and the V-n file lists the release ids that picked each row. The V-n case number is a
  position: it holds within one package, and across revisions of a project a run is
  matched on condition, configuration, mass case and altitude (D-63.11). Every ground
  and engine case that is computed is delivered, so its release id is its only id. No
  second id series exists. Owner: `report/tables.py` (`VN_CASE_COLUMN`,
  `vn_case_numbers`); guard: `tests/test_case_lookup.py`.
- **An id does not depend on the certification basis (design note 87).** ENGLOADS'
  Part 23 conditions mint from `EM-01` and its Part 25 conditions from `EM-50`, each
  engine by engine, so selecting Part 25 adds ids and moves none.
- **The deck and the package's load files share one project (design note 87).** Both
  are built on the project as entered, so an id in `data/case_index.csv` or an
  applied-load CSV names the deck's case. The CSV holds the applied loads alone; the
  assembled deck adds the inertia that balances them. The printed report is built
  on the FAR 23 reduction and says so.
- **Deck-side identity (M4-2).** A solver deck's `SUBCASE` and load-set `SID` are one
  integer derived from the case id — `case_ids.subcase_id` (`W-03` → 103) — never the
  case's position in the export, so a filtered export cannot renumber what survives.
  Each deck carries a `$` subcase-map block, led by the case id in every family.
  The **assembled full-span deck** mints through `case_ids.balanced_subcase_id`
  (**D-R7**, 2026-08-10): the same map inside a per-hand block — symmetric `5000`,
  starboard `7000`, port `8000`, so `W-05R` → `7105` and its twin `W-05L` → `8105`.
  Handedness is a block, not a suffix, because a `SUBCASE` id is an integer; the
  unhanded id still names the physical condition. Minted ids can collide where
  positional ones could not, so `balanced_deck.case_sids` refuses two cases sharing
  one id and hand. Subcases are written in ascending id order, which NASTRAN
  requires (`balanced_deck.in_subcase_order`, design note 81).
- **The slot id is the deliverable's number; the run key is the condition's
  name (design note 63 D-63.11, #289, 2026-09-17).** `CaseRef` carries `run` (the
  V-n point's manoeuvre label, `"GUST +C"`) and `config` beside `cg` and
  `altitude_ft`: the composite that names a balanced point without reference to
  its position in the matrix — the tuple G-62.2 froze picks by and the one #164's
  renumber cannot move (`CaseRef.run_key` prints it). The V-n `case` integer stays
  a convenience on the condition and is never identity. `subcase_id` /
  `balanced_subcase_id` stay pure functions of the slot id, so persisted
  `selected_case_ids` and exported decks do not move; the deck's `$` case map and
  the case index (`Run`, `Config` columns) state both. Within the wing family a
  run key names one slot (D-62.8); the empennage families legitimately derive
  several conditions from one point. #292's variant table is where two runs of one
  slot first exist, and the slot is then a role the down-select assigns to one run.
- **A delivered row states its id, not only its description (#241, 2026-09-13).**
  A case's description is prose and is not an identity: LANDLOAD's 33 ground
  conditions share eight of them and a twin's two mounts shared all three of
  theirs, so a file keyed on the description collapses the set it delivers. Every
  applied-load CSV therefore leads with `Case ID`, `Case` and `Loading` — the
  minted id, the description, and the named CG the case was computed at — copied
  off the case's own `CaseRef` by one owner, `report/applied.case_identity`. The
  id is the key into the package's `data/case_index.csv` (the name is
  `report/tables.CASE_INDEX_FILENAME`, one owner), and a delivered id the index
  lists under a shorter name (a handed twin `W-05R`; the 23.371(b) gyro
  condition's `EM-06a…d`, four sign combinations one `ConditionResult` cannot
  carry four `CaseRef`s for) joins through `case_ids.index_case_id`, which owns
  the strip and the suffix alphabet `case_ids.GYRO_SUBCASE_SUFFIXES` that
  `report/render._gyro_subcase_id` mints from. A condition's identity must also
  be **unique within its module's own set**, which is what `modules/engine
  .engine_tags` restores for a twin fitting two engines of one model — the tag is
  applied before the `CaseRef` is minted, so the index says which engine `EM-04`
  is.
- **One identity, three notations (design note 17).** The case id *is* the deck's
  `LABEL`, and the `LOAD` selecting a card set *is* that deck's `SUBCASE` integer
  (`LOAD = 103` inside `SUBCASE 103`). Two minters mean one case can hold two
  numbers, so every deliverable states them **qualified by deck family** and never
  as one unqualified column: the case index (report + CSV) carries
  `LOAD/SUBCASE (component)` and `LOAD/SUBCASE (assembled)`, filled only where the
  case is in that deck; the report's governing tables and every GUI case label
  quote the one family they are showing. A case with no number in that family
  shows an em dash — never the `sid_base + index` fallback, which is the
  position-dependent id M4-2 decision 8 retired.

## 5. Preserved ENGLOADS conventions (verified in code)

- Engine-mount reaction torque is reported **negative**
  (`sloads/modules/engine.py:165, 195, 256, 285`).
- **Clockwise from the pilot's view is positive** for rotor RPM and stoppage torque
  (`engine.py:8`, `models/inputs.py:50`).
- **BASIC truncation is preserved where the `.BAS` truncated, and only there** — never
  added or removed without checking the Appendix C listing. Both forms (the 3-decimal
  `INT(v*1000)/1000` and the whole-integer `INT()` of ENGLOADS line 944's reported
  stoppage torque) go through the one owner, `sloads/basic.py`
  (`basic_trunc3`/`basic_int`), because **GW-BASIC `INT()` floors where Python `int()`
  truncates toward zero**: they agree on non-negative arguments and differ by exactly
  one unit on every negative one. That is not academic — the 23.361(b)(1) reaction
  torque is negative by construction (row above), a left-hand engine's Y c.g. is
  negative, and LANDLOAD's printed lever arms go negative forward of the datum. Guard:
  `tests/test_basic_semantics.py`.

## 6. Concept-mode benchmark rule (R10)

Where a printed oracle exists, the ±0.1% page-cited oracle test is the gate. Where none
exists (concept mode), the gate is a **stated physics-closure or invariant test in CI,
written with the feature** — e.g. free-free closure residuals, ΣF/ΣM equilibrium at the
export boundary, reduction-to-FAR23 identity on GA inputs. "No oracle" never means
"no gate".

## 7. Single-source owners and their drift guards

| Convention | Owner | Guard test |
|---|---|---|
| Nav / step graph | `sloads/workflow.py` (`STEPS`, `PHASES`) | `tests/test_workflow.py::test_every_registered_module_has_a_step` |
| **What pages the GUI has** — the derived analysis pages (`oracle_steps()`: *runs a `.BAS` program, or produces a slice such a step requires*) plus the stated set that no analysis can derive, each row saying why it is not a step. Derived, not listed, is gate G2; the stated half is note 44's OR-16 exception made a declaration instead of three hand-appended blocks in the entry point, so a retired page is in neither half and therefore unreachable (note 57, D-57.1, #270) | `sloads/workflow.py` (`gui_pages`, `oracle_steps`, `NON_STEP_PAGES`, `non_step_page`); `oracle_app/Oracle.py` owns only which callable renders each | `tests/test_oracle_gui.py::test_there_is_no_page_list_in_the_gui` + `::test_the_entry_point_navigates_the_derived_step_set` + `tests/test_workflow.py` |
| **How an `Optional` project slice comes into being** — #143's rule: a record whose *absence* is a statement about the airplane is created by a **named gesture** and removed by a named gesture, never attached because a widget inside it was touched. A page that attached one on Apply wrote a whole zero-valued slice into the project, which then saved into the `.project.json`; a zero-area `flap_loads` and a zero-cylinder engine took two pages down on three of the seven bundled examples (#145). The removal half is the same rule read backwards, and is the only way out of a slice added by mistake (#72, #144). *(The Apply-button form of this rule, `app_shell/optional_slice.py`, retired at the end of 0.8.4 with the front-end that had an Apply step — note 57 §8. The surviving GUI has the gestures themselves, which is the stronger form.)* | `oracle_app/form.py` (`_attach_record` / `_detach_record`, reached through `_offer_record_add` / `_offer_record_remove`) | `tests/test_oracle_journey.py` (the walk makes the Add gesture on every page) and `tests/test_dirty_flag.py` |
| **The derive-by-default collapsed overrides** (note 36 OV-1…OV-12, #97) — an input that duplicates a value the project already holds is **falsy-means-derive / typed-means-override at calc level**: one named resolver per quantity (`value or derive(project)`, the `select.py` idiom generalized), the derivation an existing owned computation, and the copy's registry row linked to its owner. The collapsed set is enumerated once; the resolvers the captions show are the same functions the calc calls, so the shown and used numbers cannot drift | `sloads/field_registry.py` (`COLLAPSED_OVERRIDES` + `EXTERNAL_VALUES`) with the derivations at their owners: `derived_geometry.planform_aspect_ratio`/`wing_aspect_ratio`/`taper_ratio_from_planform`/`tip_ratio_from_planform`, `flight_envelope.gust_at_vf`, `select.wing_lift_slope_per_rad`/`effective_tail_inputs`/`resolved_full_down_aileron_deg`, `flap.resolved_ng`, `engine.effective_engine`/`resolved_engines`, `airloads.resolved_tau`/`resolve_aero_surfaces`, `cg_cases.max_takeoff_weight`, `gear_loads.leg_weight`/`derived_leg_weight` (the gear leg weight from the `gear`-tagged rows, #384), `structural_speeds.design_weight_lb` (STRSPEED's W from MTOW, design note 71 D-71.2) | `tests/test_derive_override.py::test_every_collapsed_path_is_linked_and_resolvable` (OV-11: every member carries `derived_from`, `governs` and a resolver) + `::test_no_owned_quantity_copy_lacks_its_link` + the G-OV-2 derive-equals-owner identities (rel 1e-9; NG/LIMNZ exact) + the G-OV-3 defect-dies set |
| **Fields the user must state are never filtered off the oracle pages** (#98, C210-46/49/29) — the OG-2/OG-5 reduction may omit only a field whose declared default is a real answer. Two classes are not: a **row selector** (a `name`/`surface` leaf on a list record — a page resolves a scalar selector positionally, never a row's, so hiding it hardcodes every row), and a **sentinel default** (a value the consumers refuse, assume-with-a-note or leave a free body open on — "leave it at its default" is not available). Both are rendered (`supplied=True`, each mark demonstrated in `tests/test_oracle_inputs.py`); an **empty list table** captions what it hides, generated from the page's own field set, never hand-written | `sloads/field_registry.py` (`SENTINEL_DEFAULTS` — the register of sentinel-default fields, each entry citing the consumer that refuses it; `ROW_SELECTOR_CHOICES` — the fixed row-selector vocabularies, owned in `models/inputs.py` as `TAB_SURFACES`/`TAIL_SURFACES` with `require_surface` the refusal) + `oracle_app/form.py` (`_empty_table_note`) | `tests/test_field_registry.py::test_a_list_row_selector_is_always_asked` (structural: any hidden `name`/`surface` leaf on a built list record fails) + `::test_a_sentinel_default_field_is_always_asked` + `tests/test_selectors.py::test_the_tab_component_map_matches_the_vocabulary` + `tests/test_oracle_gui.py::test_an_empty_list_table_says_what_it_hides` |
| **One summary-table shape per module, both channels** (#95, C210-8/26/27 — owner directive: "one line per case, and every summary table so far revised"; CSV ruling 2026-08-26: the screen and the module CSV are the same rows) — the shape a module's conditions summarise in is registered once and every channel renders through the one dispatch: SELECT one row per condition with its per-case SF (sharing `governing_loads_table`'s one-line core, M2-4), WTENV one row per (weight, station) point, everything else the data-shaped generic floor (all-empty columns dropped). Re-shaping one channel alone prints the same data two ways | `sloads/report/render.py` (`summary_rows` — the dispatch; `SUMMARY_SHAPES` — the per-module registrations, `critical_rows` / `weight_station_rows`; `_union_rows` — the shared one-line core; `SUMMARY_GROUP_BY` — the screen's per-component grouping, presentation only) — read by `io.load_cases_csv`, `oracle_app/results.py` | `tests/test_summary_shapes.py` (`test_the_select_csv_is_the_screen_table`, `test_the_oracle_page_shows_the_same_rows_the_csv_holds`, `test_the_dispatch_is_the_single_source_of_summary_shapes`, `test_select_load_cells_match_the_governing_loads_table`) |
| **The wing scalars every slice used to copy** — MAC, reference area S, the 25 %-MAC station and waterline, the wing plane (root waterline + dihedral), and the tricycle-gear geometry. They were fields on `flight_loads`/`wing_mass`/`landing`, filled from geometry on every run and never persisted, so one number was editable in up to four places and two modules resolved the wing area with **opposite** precedence (note 33 §2.1). Removed as fields (note 33, DS-1): resolved at the point of use, and absent geometry is a refusal naming the page rather than a silent zero | `sloads/derived_geometry.py` (`wing_reference` / `require_wing_reference` / `wing_plane` / `planform_area_sqft` — the strip integral itself, #70; `require_integrable_planform` / `require_positive_planform_area` — its precondition, #71: five functions walk the edge polylines strip by strip and each one used to decide for itself, so two carried the check, one carried half of it and two carried none and answered a half-entered planform with a raw `IndexError`; the callers keep only their *policy* for an absent planform) + `sloads/modules/landing.py` (`gear_geometry`) | `tests/test_field_registry.py::test_no_quantity_regains_a_second_field` (the surviving multi-copy quantities pinned **by name**, not counted) + `::test_the_consolidated_quantities_have_exactly_one_field` + `tests/test_derived_geometry.py::test_no_module_integrates_the_wing_planform_behind_the_resolvers_back` (all of `sloads/` since #70 — it scanned `modules/` alone, so `validation.py` grew a third copy unseen; checked against a deliberate violation) + `::test_the_landing_and_speeds_wing_areas_agree_on_every_fixture` + `::test_every_strip_sweep_asks_the_precondition_owner` + `::test_a_mid_entry_planform_is_refused_by_name_not_by_traceback` (every module, every fixture, every surface, in each state a planform passes through while it is being typed) |
| **The two quantities that were persisted twice** — the MC/MD shoulder altitude (`speeds.shoulder_altitude_ft`; the MACHLIM copy let the Mach-limit table start at one altitude while MC/MD were derived at another) and SELECT's airplane length LF (`geometry.empennage.airplane_length_in`; each tail carried its own for its own inertia default). Retired at v55 (note 33 §8, #52): the hop that folded each pair kept the value that governed the shipped output and warned on disagreement, and went out with the rest of the chain at #93 — the shipped files were re-stamped through it, so what is left to guard is that neither quantity regains a second field | `StructuralSpeedsInput.shoulder_altitude_ft` (passed to `mach_limit_lines` as an argument beside MC/MD) + `sloads/derived_geometry.py` (`airplane_length_in`) | `tests/test_field_registry.py::test_no_quantity_regains_a_second_field` (the pinned set shrank by these two) + `tests/test_mach_limit.py` (Appendix A p160 unchanged) |
| **GW-BASIC `INT()` semantics** — `INT()` returns the largest integer ≤ x (floor); Python's `int()` truncates toward zero. They agree on non-negative arguments and differ by exactly one unit on every negative one, so a port that spells one as the other is correct only until the truncated quantity first goes negative — which 23.361(b)(1)'s reported stoppage torque is *by construction* (reaction torque is reported negative, §5), and where the port under-reported by 1 ft-lb in the non-conservative direction (CR-B-3, #40). Both truncation forms — whole-integer and the 3-decimal `INT(v*1000)/1000` — read the owner rather than re-deriving it per site (the open-coded copies in `engine.py`, `landing.py`, `wing_inertia.py`, `weight_estimate.py` were the defect class) | `sloads/basic.py` (`basic_int` / `basic_trunc3`) | `tests/test_basic_semantics.py::test_basic_int_floors_where_python_int_truncates` + `::test_no_open_coded_basic_int_in_the_calc_modules` + `::test_the_three_decimal_idiom_has_one_owner` + the closure gates `tests/test_engine.py::test_361_b1_closes_on_the_angular_momentum_formula` / `::test_361_b1_torque_is_floored_as_basic_int_did` |
| **How an iterative solve ended** — a bounded fixed-point search reports **converged**, **clamped** or **failed**, never just its last iterate. *Clamped* is the iterate reaching a fixed point outside its acceptance band, so no further trip can move it: the Mach-capped stall-limited corners that decision **D-30** ruled ordinary flight — on `baron_58` corner A/C at 20,000 ft at `fwd gross`, at the POH's 4.2 g (#331); the ATR's 25,000 ft corners left with #260's redrawn wing, and `tests/test_convergence.py` also reaches the state on that airplane balanced at 35,000 ft (**23.333(b)** applies the manoeuvring envelope "except where limited by maximum (static) lift coefficients"), and exiting on it is bit-identical to spinning the loop out. *Failed* is trips exhausted with the iterate still moving, and **raises** (`SolverFailure`, a `ValueError` per the error contract) — a load is never reported from a solve that did not close. The clamped set is the one owner of that predicate, so the marker #32 publishes reads the state the balance reached rather than re-deriving it from the published CL (#33; the silent shape was `_balance`'s two loops, WINGINER's root density and FLAPLOAD's slipstream search) | `sloads/convergence.py` (`SolveState`, `SolverFailure`, `solver_failure`) + `models/results.py` (`EnvelopeResult.clamped_cases` / `is_clamped`, derived and never persisted) | `tests/test_convergence.py::test_no_bounded_search_in_the_package_falls_out_in_silence` (an **AST** walk: a trip-counted loop that `break`s and has no `else: raise` fails, or is classified with its reason) + `::test_a_clamped_solve_is_a_fixed_point_not_an_abandoned_search` + `::test_every_shipped_fixture_balances_or_says_why` (the clamped rows pinned by condition/CG/altitude) + `::test_an_unreachable_load_factor_is_refused_instead_of_reported` |
| **Which balanced cases the pre-closure residual acceptances apply to, and at what value** — the ground (23.471-23.499), h-tail (SELECT's own tail load in place of the trim load: 23.427(a) and, since design note 88, the symmetric 23.421-23.425 conditions) and powered families are exempt because their pre-closure `Fz`/`My` **is** an applied load in full; the lateral family is **not**, because what 23.441/23.443 exempts is `Fy`/`Mz` and neither appears in the two gated fractions. Every surface that summarises a *worst* residual reads this predicate, so the report, the Balanced Cases page, the deck `$` header and the case-table note cannot disagree about what the maximum was taken over (CR-C-2, #41 — they did: 143.885 % in §6, 100.000 % on the page, 0.624 % in fact) | `sloads/modules/balance/queries.py` (`residual_gate_applies` + `residual_gate_exemptions` + `residual_gate_family`) and `balance/constants.py` (the two acceptances themselves: `RESIDUAL_GATE` 1 % for pitch, `FORCE_RESIDUAL_ACCEPTANCE` 2.5 % for force — owner's decision 2026-08-22, the value `tests/test_balance.py` already enforced as its hard stop, since the balanced model has no printed oracle behind it; the per-fixture `_FORCE_RESIDUAL_RATCHET` stays test-side as the regression guard, and a **clamped** case, out of trim by exactly the un-applied non-wing axial force, is split out by `residual_gate_family` and gated per case). **A gated case past `FORCE_RESIDUAL_ACCEPTANCE` is refused, not delivered** (#529): `over_residual_acceptance` finds it and `over_residual_sentence` names it (id, residual, mass/CG case, acceptance); the LRA deck, the import deck and the issue package raise it | `tests/test_balance.py::test_the_residual_gate_family_is_the_predicates` + `::test_the_judged_family_excludes_the_clamped_cases` + `tests/test_residual_refusal.py` (the **rendered** sentence was pinned in the summary report's §6 until that document retired at #270; the deck's `$` header and the case-table note are gated at their own writers) |
| **The load factor a balanced case's inertia set carries** (`nz + delta_n`; a ground case's `delta_n`, its closure field being its inertia) beside the Nz it states, and on an h-tail condition the statement that the stated Nz is before the pitch acceleration (#529) | `modules/balance/queries.py` (`inertia_nz`, `nz_statement`) — the LRA deck's case map and case header | `tests/test_deck_text.py::test_the_case_map_states_both_load_factors` |
| **Which balanced cases are one load set** (identical card for card; a co-rotating installation's gyroscopic cases) and the one sentence that names them (#529) | `modules/balance/queries.py` (`identical_load_sets`, `identical_load_set_statement`) — the LRA deck's IDENTICAL LOAD SETS block, the case index header, `engine_applied_loads.csv`'s header | `tests/test_deck_text.py::test_identical_gyroscopic_load_sets_are_named` + `tests/test_case_index_statements.py` |
| **A deck line's characters and a subcase's TITLE** — every deck line ASCII (`--` for an em dash, `+/-` for ±, folded before wrapping so no line passes 72 columns); a TITLE holds the handed id and `(Nz=…, <mass/CG case>)` whole and shortens only the condition name (#529) | `export/deck_format.py` (`deck_ascii`, `dollar_lines`, `case_title`, `subcase_title`) | `tests/test_deck_text.py` (ASCII on every deck of every example; no two titles of one deck alike unless their load sets are) |
| **The name of a ground case run at another design weight than its loading's** (`"aft max landing at 36,817 lb"`, 23.473(a)); `GearReactionCase.cg_name` stays the loading's own name, the join key (#529) | `cg_cases.design_weight_name` — the assembled ground case, the landing module's `CaseRef.cg`, `gear_loads.csv`, the report's ground tables | `tests/test_case_index_statements.py::test_a_ground_case_names_its_design_weight` |
| **Why a delivered condition that is not SELECT's has no deck subcase** (`surface-only`: an aileron, flap or tab load; `carried-inside`: a T-tail's induced-roll h-tail load or `HTAIL UNSYM`, with its carrying cases named) (#529) | `modules/balance/skipped.py` (`not_balanced_conditions`, worded by `skipped_condition_lines`) — the LRA deck's CONDITIONS NOT ASSEMBLED block and the case index header | `tests/test_case_index_statements.py::test_every_unassembled_row_states_why` |
| **Whether a balanced case's tail state is reachable** (design note 73, #404): elevator or stabiliser authority, tail α and C_L,h, and fin α, all judged once per condition and stated, never solved with. A flag on a prescribed state (23.423(a), 23.441) is worded as the rule's | `sloads/feasibility.py` (the checks, `FLAG_PREFIX`, `is_prescribed`) + `select.stamp_feasibility` (the one call site) + `balance/queries.FEASIBILITY_FAMILIES` (which families are checked) | `tests/test_feasibility.py` (constructed trips G-73.4; the drift guard G-73.6 over every fixture) |
| **Conformance with the shared standard** — sstandards Rev B (note 68, #354): every vector block is tested against its sloads owner or skipped with its reason, every `constants` key is bound, recorded as a deviation (D-SL1, D-SL2) or declared ownerless with its reason, and each Rev B practice clause names the gate that holds it. A block or key that a later revision adds fails until it is decided | the vendored vectors `tests/data/sstandards_rev_B.json`, bound to `constants.py`, `units.py`, `modules/wing_geometry.surface_properties` and `derived_geometry.pct_mac_to_station`/`station_to_pct_mac` | `tests/test_sstandards.py` (`::test_every_block_is_tested_or_skipped_with_a_reason`, `::test_every_constant_is_bound_deviated_or_ownerless`, `::test_the_recorded_deviations_hold_their_recorded_values`, `::test_the_cited_gates_still_exist`) |
| Deliverable unit sets | `units.deliverable_units` | `tests/test_deliverable_units.py` (identity, consistency, channel) |
| **Which unit set a deck may be written in** — the solver channel, resolved once per writer from a *system*, so no caller can hand one file a different set from the file beside it. Distinct from the row above: that owns what each channel *is*, this owns *which one an export picks*. It was a private `_units` helper copied into four export modules and written inline in four more until note 56 D-56.1; `report/` still names the channel legitimately, where it **compares** the human and solver sets rather than picking one | `export/deck_format.solver_units` | `tests/test_deliverable_units.py::test_only_deck_format_resolves_the_solver_channel_in_the_export_package` (no `Channel.SOLVER` anywhere in `sloads/export/` but its owner) |
| **The per-case factor a deliverable states and does not apply** — the basis sentence, the `-ULT` column marker and the read of a result's own `safety_factor`. One owner for the *rendering* of what `safety_factors.py` decides (M4-8 / G-11 stay the authority for the factor itself) | `export/deck_format` (`basis_sentence`, `load_label`, `ult_label`, `case_sf`, `SUITE_SF`) | `tests/test_deck_basis.py` (G-OR-73) + `tests/test_limit_channel.py::test_no_path_in_sloads_multiplies_a_load_by_a_safety_factor` (G-OR-71, whose scan pattern names `case_sf` explicitly — `\b sf \b` does not match inside it) |
| **Human-channel Imperial→SI display factors** (one row per dimension; `SI_PER_IMPERIAL`, `UNIT_LABELS`, `_RESULT_TO_SI`, `_SI_BY_QUANTITY`, `_SCALAR_TO_SI`, `_KIND_FACTORS` and `report/content._EXTRA_DIMENSIONS` are *views* of it — finding (d)/CH-7, 2026-08-17) | `units.HUMAN_SI` (every factor a named constant, products derived: `FT2_TO_M2 = FT_TO_M**2`, `SLUG_FT2_TO_KG_M2 = FT_LB_TO_N_M`, …) | `tests/test_units.py::test_every_si_view_reads_the_one_owner` + `::test_si_factor_literals_have_one_owner` |
| **Every shared physical constant and suite-internal unit factor** — ρ₀ (`0.002378 slug/ft³`), the atmosphere (σ **and** the speed of sound; FLTLOADS' private 518.688 °R retired), `G`, `DEG_PER_RAD`/`RAD_PER_DEG`, `IN_PER_FT`/`IN2_PER_FT2`, `KT_TO_FPS`, `FT_LB_S_PER_HP`/`HP_TO_TORQUE`, dynamic pressure (`dynamic_pressure_psf`/`eas_from_dynamic_pressure`, the `.BAS` `V²/295`), the FAR 23.341(c) gust numbers (`gust_alleviation_factor`, `GUST_LOAD_FACTOR_DIVISOR` 498). **Value policy: exact by default** — a `.BAS`-truncated value survives only as a named `*_SUITE` twin beside its exact owner with the printed oracle that pins it cited (today one: `KT_TO_FPS_SUITE` for `VSF`, the ENGLOADS gyro-thrust `/101.2`); each survivor and each value move has a line in `02_approved_corrections.md`. A per-module engineering parameter (a cited FAR ratio, a tolerance) stays in its module — but a value that has an owner is never re-declared (`_DEG = 57.3`, `_G = 32.2`, `_SQIN_PER_SQFT` were the defect class; CH-6 generalised, issue #26, 2026-08-17) | `sloads/constants.py` (`flight_envelope.density_ratio`/`_speed_of_sound` delegate — M4-23) | `tests/test_constants.py::test_imperial_factors_have_one_owner` (the literal set — 57.3/57.29…, 114.6, 32.2/32.17, 295, 498, 0.88/5.3, 144, 550/33000, 1.688/1.15·88, 518.x/35332/575/29.02436/0.003566, 3.1416, 0.002378 — in code lines of no other file under `sloads/`, `app/`, `app_shell/`, `oracle_app/`, `scripts/`, `cli.py`) + `::test_no_private_aliases_of_owned_constants` + `::test_exact_by_default_values` + `::test_sigma_is_read_from_the_shared_atmosphere` + `::test_flight_envelope_reads_the_shared_speed_of_sound` |
| **What unit a project-JSON field carries** — a **three-way, total** classification of every numeric schema leaf: *converted* (a quantity with a factor), *aviation-standard* (KEAS/ft, stated and never converted), or *dimensionless* (with its reason). Name-keyed, so a force and a weight sharing the `_lb` suffix must be classified apart — the factors are ~9.8× different. A classified key converts whether its value is a scalar or a list of numbers; an `[[a, b], …]` curve is classified per member, because the planform edges are (station, station) and a spanwise curve is (station, coefficient). **The totality is the point** (2026-08-19): the guard used to ask *does this name look dimensional?* from a suffix regex, so a length whose name breaks the suffix convention was invisible to it rather than reported by it — thirty-four were, `xt25` showing 261.0 unconverted beside `htail_semispan_in`'s 1856.7 mm on the same record | `units._PROJECT_FIELD_KIND` + `units._PROJECT_PAIR_KIND` + `units.AVIATION_STANDARD` + `units._DIMENSIONLESS_RULES` + `units._NOT_DIMENSIONAL`, read through `units.field_classification` | `tests/test_project_units.py::test_every_numeric_project_field_is_classified` — walks the **type graph** from `Project`'s input slices (the set from `field_registry.schema_paths`, not one example's, so `one_engine_out` and `tail_mass` are covered), not the fixtures, so a field no project has set is still covered (how `thrust_lb` slipped: unclassified, unset everywhere, and lossless in round trip) + `::test_no_field_is_classified_twice` + `::test_every_classification_is_of_a_field_that_exists` + `::test_every_exemption_states_a_reason` + `::test_every_dimensionless_rule_still_covers_something` |
| **The `constants.py` / `units.py` demarcation** — `constants.py` holds physical constants, FAR-mandated numbers and every **Imperial↔Imperial** factor; `units.py` holds **only the Imperial↔SI boundary** (base factors, `HUMAN_SI` and its views, `deliverable_units`, the deck channel's ISO gravity `G_MM_S2`/`G_IN_S2` — deliberately exact and distinct from `constants.G`, see the note there); `units.py` imports `constants`, never the reverse (`FT_PER_NMI` states its SI origin as a comment and is asserted against `units.FT_TO_M` in the guard, so kt→ft/s can live on the Imperial side) | `sloads/constants.py` ↔ `sloads/units.py` | `tests/test_units.py::test_si_factor_literals_have_one_owner` (every factor `units.py` declares, derived from it rather than transcribed, matched numerically against the float literals of `sloads/`, `app/`, `app_shell/` and `oracle_app/` — the two hand-kept regex lists it replaced each missed factors the other had and neither read the GUI packages, PB-12) + `tests/test_constants.py::test_si_factors_live_only_in_units_py` (the dependency direction: no `units` import in `constants.py`) |
| **Deck `LOAD`/`SUBCASE` number a deliverable quotes** (which minter, which deck family, and what a case without one in that family shows) | `case_ids.deck_load_id` (+ `case_label` for display; `report/tables.LOAD_ID_COLUMN` names the two columns) | `tests/test_case_ids.py::test_the_index_quotes_the_decks_own_numbers` (against the decks' own text) + `::test_a_case_in_the_index_always_carries_at_least_one_deck_number` + `::test_a_handed_case_is_numbered_in_the_assembled_deck_only` + `::test_the_shipped_case_index_states_the_same_pairs_as_the_csv` |
| **What a delivered row says about which case it is** — the identity columns of every applied-load CSV (`Case ID`, `Case`, `Loading`), the join back into the case index, and the uniqueness of a condition's name inside its module's own set. A description is not an identity (§4): 33 gear cases shared eight descriptions and a twin's two mounts shared three, and the minted id was populated on every row and emitted on none (#241) | `report/applied.case_identity` (the two strings, off the case's own `CaseRef`, for every producer) + `case_ids.index_case_id` / `case_ids.GYRO_SUBCASE_SUFFIXES` (which suffixes a delivered id may carry over the id the index lists) + `modules/engine.engine_tags` (a condition's name is unique in its installation) | `tests/test_applied_case_identity.py::test_every_applied_row_joins_to_the_case_index` + `::test_the_loading_column_is_the_index_s_cg_and_is_never_invented` (both over every bundled example and all six components) + `::test_every_applied_row_takes_its_identity_from_the_one_owner` (an **AST** walk: an `AppliedLoad` construction that does not state its identity fails) + `::test_the_gear_file_tells_its_thirty_three_cases_apart` + `::test_a_twins_two_mounts_no_longer_share_one_case_string` + `::test_a_gyro_sub_case_is_a_case_the_index_lists` |
| **What a delivered file says about the frame its numbers are in** — the axis symbols, names and positive senses, the origin, the right-handed moment convention and the identity of the solver deck's frame. Stated nowhere before #242: the data was in airplane global coordinates and the self-description was not (2026-09-08 review C2) | `export/coordinates.AIRPLANE_AXES` / `AXES_NOTES` (the words, beside the map §1 already names the single edit-point for) rendered by `report/methods._axes_block` into the one stamp every channel wraps; `report/tables._GEAR_REPORT_FRAMES` is the one declared exception, for the one delivered file that carries two frames (it is the fixed opening of that file's header block, which `report/tables._gear_report_notes` assembles) | `tests/test_delivered_frame_statement.py::test_every_stamped_channel_states_which_way_the_axes_point` + `::test_the_axis_words_have_exactly_one_home` (no second spelling anywhere under `sloads/`) + `::test_the_frame_statement_does_not_depend_on_the_airplane` + `::test_the_gear_report_names_the_frame_of_every_column_it_has` (checked against the field list, so a column added later is unclassified-and-failing rather than silently uncovered) + `::test_no_delivered_header_still_says_myyaxis` + `::test_a_surfaces_torsion_is_in_the_moment_column_of_its_own_span_axis` |
| **Which of a delivered file's load columns are zero, and why** — OR-140's rule that a zero column is published with its reason. The *claim* is measured from the rows being written and only the *reason* is prose: it was prose on both halves until #242, and note 56 D-56.9's re-aggregation onto the LRA grids put lever-arm couples on three axes that four of the six files still called zero "throughout". A zero this configuration happens to leave is distinguished from one the model cannot fill | `report/applied.zero_columns` (measured) + `report/applied._APPLIED_ZERO_REASONS` (the reasons) + `report/applied._APPLIED_CSV_GRIDS` (why a re-aggregated file's moment columns carry arms), keyed off `AppliedLoad.at_grid` | `tests/test_delivered_frame_statement.py::test_no_applied_file_claims_a_zero_its_own_rows_fill` + `::test_no_structural_zero_reason_outlives_its_column` + `::test_every_zero_column_is_accounted_for_in_the_file` + `::test_a_file_at_grids_says_it_is_at_grids` (all four over every bundled example and all six components) |
| **A delivered CSV's line ending** — LF, one per file, prose block and data rows alike. They were LF and CRLF respectively in every stamped file, the prose being joined by hand and the data coming from `csv`'s default (2026-09-08 review C4) | `sloads/csv_text.py` (`CSV_LINE_TERMINATOR`, `writer`, `dict_writer` — the two constructions the package makes) | `tests/test_delivered_frame_statement.py::test_no_delivered_channel_mixes_its_line_endings` (every channel of every example, decks included) + `::test_the_line_ending_has_one_owner` (no `csv.writer`/`csv.DictWriter` anywhere under `sloads/` but its owner) |
| **What tabular file a report issue ships, and from which owner** — the contents of the issue package's `data/`, which since #245 is the oracle GUI's **only** tabular channel: the per-module CSV/text buttons and the sidebar's results zip retired into it with no replacement download. A named set the report's own prose cites is never a generated name (Appendix F cited `landing_gear_applied_loads.csv` while nothing wrote it); a table a named file carries declares it and is not written twice (2026-09-08 review §4, note 57 §1.3, note 60 D-60.12) | `report/package_data.py` (`data_files` decides the set, `data_header` makes each file self-describing, `table_csv`/`figure_csv` are the generic emitters) + `content.Table.data_file` (the producer's "mine already ships") — the load files on the project as entered, the page files on the reduction (design note 87) — `report/oracle_package.py` places what this decides and re-exports `DATA_DIR` rather than spelling it | `tests/test_package_data.py::test_every_retired_per_module_csv_is_in_the_package_byte_for_byte` (the column inventory, against `io.load_cases_csv` itself) + `::test_the_yaw_transient_march_reaches_a_file` + `::test_a_table_a_named_file_carries_is_not_written_twice` + `::test_the_data_directory_has_one_owner` + `tests/test_package_matches_deck.py` (the deck text against the packaged index and applied files) + `tests/test_oracle_report_package.py` (G-OR-15/G-OR-17 on the written package) + `tests/test_oracle_gui.py::test_the_gui_offers_no_download_but_the_project_it_was_given` |
| Export axes/scale | `export/coordinates.py` | `tests/test_export_equilibrium.py::test_body_grids_match_station_geometry` + `tests/test_deliverable_units.py::test_si_deck_is_the_imperial_deck_times_the_solver_factors` + closure/SF tests |
| **Centreline reflection** (`y -> -y`; force is a true vector, moment an axial one) | `export/coordinates.py` (`reflect_point`/`reflect_force`/`reflect_moment`/`reflect_side`) | `tests/test_balance.py::test_the_reflection_operator_is_an_involution` + `::test_the_handed_twins_are_mirror_images` |
| **The applied wing load set's moments → body axes** (all six components published; which of them are zero is measured per file since #242 — the row above — because the delivered rows are at the LRA grids and carry the couple of their own offset) | `report/applied.py` (`applied_body_moments`, over `coordinates.bending_moment_vector`) — the report's Appendix B.1 and `wing_applied_loads.csv` are both views of it and neither restates the sign | `tests/test_applied.py::test_the_applied_set_states_all_six_components` + `::test_the_applied_set_reproduces_the_whole_vmt_at_every_station` + `tests/test_oracle_report.py::test_the_appendix_table_and_the_exported_csv_are_one_load_set` |
| **Empennage local frame → airplane axes** (h-tail spans `y`/loads `fz`/twists `myy`; v-tail spans `z`/loads `fy`/twists **`mzz`**; a span-axis *axial* load follows the span, so `y` for the h-tail and `z` for the fin) | `export/coordinates.py` (`tail_station_to_airplane`/`tail_force_to_airplane`/`tail_torsion_to_airplane`/`tail_axial_to_airplane`) | `tests/test_tail_transforms.py` (direct: axial follows the span, torsion sign closes on `r × F`, T-tail transfer is `Fz`/`Myy` plus the roll `Mx` it passes through) + `tests/test_oracle_report_applied.py::test_the_fin_torsion_is_mz_and_the_htail_torsion_is_my` (the delivered load set takes the same map; the per-component deck resultant sweeps that also covered it went with note 56 D-56.2) |
| **An empennage surface's mass, and which acceleration acts on it** (derived from the tagged items; the fin's bending factor is lateral, its axial factor vertical) | `sloads/mass_distribution.py` (`tail_surface_weight`) + `modules/tail_span.py` (`lateral_load_factor`, `distribute`'s `n_normal`/`n_axial`) | `tests/test_tail_span.py::test_the_surface_weight_is_derived_from_the_tagged_items` + `::test_the_fin_lateral_inertia_is_exactly_the_weight_ratio_of_the_air_load` + `::test_no_shipped_fixture_produces_an_air_only_htail_deck` |
| **Whether a mass reconciliation reaches the reader** (the suite carries one mass model — the itemized `weight.items` database — beside the entered `fuselage_mass.stations` / `tail_mass.panel_weight_lb` / `wing_mass.panel_weight_override_lb` overrides, and every check that compares them, and the per-case wing identity `wing_state_tie`, is stated in the **issued document**, not only on the Weight & Mass screen. Before #257 three of the four were screen-only or had no consumer at all, while the entered station table sits 13–41 % under the beam on every shipped fixture. A new check is stated or carries a written exemption; it is never silently unread) | `sloads/mass_distribution.py` (`partition_closes`, `wing_mass_tie`, `wing_state_tie`, `fuselage_reconciliation`, `tail_reconciliation`, `untagged_tail_surfaces`) — read by `report/oracle_sections.py` (`_beam_reconciliation`, `_untagged_surface_statement`, `_tail_mass_provenance`, `_wing_mass_tie_sentence`) | `tests/test_mass_distribution.py::test_every_mass_reconciliation_is_read_by_the_issued_document` (by name, `ast`-parsed) + `::test_the_unstated_check_exemptions_are_not_stale` + `::test_the_issued_document_states_every_mass_gap_it_ships_with` (by effect, on the rendered document) + `tests/test_oracle_report_fuselage.py::test_the_beam_states_how_far_the_entered_table_is_from_it` + `::test_a_surface_no_weight_item_claims_is_stated_on_the_beam_that_carries_it` |
| **Empennage planform vs. the scalar area/span** (1 % agreement; scalars stay oracle-authoritative) | `sloads/tail_geometry.py` (`resolve_tail_planform`/`validate_tail_planform`) | `tests/test_tail_geometry.py` |
| **How a control-surface load enters its parent surface** (smeared vs. discrete; the load is SELECT's where published and TAILDIST-derived-and-marked where not; the hinge moment's arm is a third of the aft-of-hinge chord and the actuator reacts `−HM`) | `modules/tail_span.py` (`control_load_mode`/`control_load_parts`/`control_point_loads`/`control_centre_of_pressure`) — `modules/select.py` owns the load itself (`elevator_load_parts`/`rudder_load_parts`) and `modules/taildist.py` the hinge line (`surface_geom`) | `tests/test_tail_span.py::test_the_two_modes_apply_exactly_the_same_total_force` + `::test_the_hinge_moment_is_a_third_of_the_aft_of_hinge_chord` + `::test_the_hinge_and_actuator_torsion_is_the_load_at_its_own_cp` + `::test_the_cross_mode_torsion_difference_is_the_chordwise_relocation` |
| **The T-tail transfer** (gated on `tail_type`; the set is the concurrent balancing h-tail load + its inertia at the fin case's V-n point — a one-engine-out case's at its deck parent (note 51 D-51.1a) — applied at the fin's **last** `GRID`, `Fz`/`Myy` in airplane axes, **plus `Mxx`**: the AC 23-9 induced rolling moment on a fin condition, the 23.427(a) case's net roll on `HTAIL UNSYM` (note 51 D-51.1, T-16 narrowed to the symmetric pairing); yaw zero, D-51.6) | `modules/tail_span.py` (`ttail_transfer`) + `export/coordinates.py` (`ttail_transfer_to_airplane`) | `tests/test_tail_span.py::test_only_a_t_tail_carries_a_tip_transfer` + `::test_the_transferred_moment_is_the_two_lever_arms` + `tests/test_ttail_induced_roll.py::test_htail_unsym_carries_the_htail_tables_own_set` |
| **The T-tail induced rolling moment** (AC 23-9 ¶5a `M_r = 0.3 q S_H b_H β` at the fin tip, one β rule — the fin's own side load as an angle on SELECT's AVT, the side gust the AC's `1.2 U/V` — in the sense of the fin's own root roll; stated per fin condition with its Mach and the entered dihedral. **The horizontal tail carries it** (note 51 D-51.12, #334): one shape owner, the 23.427(a) case's chord-proportional strips at 25 % chord, antisymmetric, `Σ fz = 0`, `Σ fz·y = M_r`; each fin condition carrying it gets an h-tail condition `INDUCED ROLL — <fin condition>` (HT-20…, the fin condition's SF) of its T-5 trim pairing plus those strips; the deck applies the strips alone, source `htail-induced-roll`, never a fin-tip couple and never `Mxx`) | `modules/tail_span.py` (`induced_roll_moment` → `InducedRoll`, `induced_roll_stations` → `InducedRoll.stations`, `_induced_roll_htail`, `vtail_root_roll`); `case_ids.HTAIL_BAND_TTAIL`; constants `AC23_9_ROLL_COEFF`/`AC23_9_GUST_BETA_FACTOR`/`AC23_9_MACH_WARN`; deck: `balance.applied.vtail_sets`; warnings: `validation._check_ttail_induced_roll` | `tests/test_ttail_induced_roll.py` (G-51.1…G-51.16) |
| **A one-engine-out case's 1 g parent** (`OEI_PARENT` at the FLIGHT loading whose march governs, a substitute's when the weight items cannot produce that one, and the V-n altitude nearest ONENGOUT's own) | `modules/balance/engine_out_cases.py` (`oei_parent_point`) — read by the balanced deck and by `tail_span`'s T-tail pairing; the march altitude by `one_engine_out.case_altitude_ft` | `tests/test_ttail_induced_roll.py::test_an_engine_out_fin_result_pairs_with_the_decks_parent` |
| **The derived gust velocity `U_de`** (50 ft/s at VC, 25 at VD and VF, halved linearly from 20,000 to 50,000 ft, 23.333(c)) | `constants.py` (`gust_ude_fps`) — FLTLOADS' gust load factor, the V-n diagram, SELECT's h-tail and lateral gusts and the T-tail gust sideslip; four copies until #328 | `tests/test_ttail_induced_roll.py::test_the_gust_velocity_rule_has_one_owner` (AST) |
| **Vertical-tail root waterline** (where the fin sits; entered polyline → explicit scalar → T-tail relation → fuselage top → a loud zero) | `sloads/tail_geometry.py` (`vtail_root_waterline`) — read by both the load path and the three-view | `tests/test_tail_geometry.py::test_the_three_view_and_the_load_path_place_one_fin_once` + `::test_the_fin_root_waterline_is_pinned_per_fixture` + `::test_no_fixture_places_its_fin_twice` |
| **Horizontal-tail waterline** (where the h-tail sits; fin tip on a declared T-tail — an entered `h_tail_z` that contradicts it is named **NOT USED**, the D-54.4 two-spellings rule — mid-fin on a defaulted cruciform → entered `h_tail_z` → the h-tail mass items' weight-weighted `z` marked ASSUMED → the wing-root plane, loud and last. It enters no load; it places stations and exported `GRID`s, which is exactly why the placeholder survived unstated until review R12) | `sloads/tail_geometry.py` (`h_tail_waterline`, returning `HTailWaterline` with basis + note) — read by `tail_span`, the three-view sketch (`configuration.tail_planform`), and the report's provenance sentences | `tests/test_tail_geometry.py::test_the_three_view_and_the_load_path_place_one_htail_once` + `::test_the_htail_waterline_owner_reads_the_mass_items` + `::test_a_t_tail_h_tail_z_that_contradicts_the_fin_is_named_not_used` + `tests/test_oracle_report.py::test_the_htail_station_waterline_states_its_provenance_in_both_directions` |
| **The body beam's cantilever sign** (design note 64 D-64.4, 2026-09-21) — the fuselage is integrated as two cantilevers, nose → front spar and tail → rear spar, and in either body the running shear and bending are **positive for an up load**: forward `V(x) = Σ fz_i (x_i ≤ x)`, `M(x) = Σ fz_i (x − x_i)`; aft `V(x) = Σ fz_i (x_i ≥ x)`, `M(x) = Σ fz_i (x_i − x)`. A positive load factor bends both bodies down. The aft body's published bending is therefore the **negative** of the right-handed `My` about the cut, and every consumer that states a body internal load reads that sign from the owner rather than restating it. Nothing is integrated at or between the spars: those stations are the box's, applied and never carried | `modules/body_loads.py` (`cantilever_sign`, read by `_cantilever` and `closure_residuals`; `report/lumping.py`'s fuselage curves read it for Appendix G) | `tests/test_body_loads.py::test_a_positive_load_factor_bends_both_bodies_down` + `::test_the_two_cantilevers_and_the_box_close_the_free_body` + `tests/test_lumping.py::test_the_fuselage_comparison_reads_its_aft_sign_from_the_integrator` |
| **Where the h-tail beam is reacted** (T-tail fin-tip joint → fuselage outline interpolated at the h-tail LRA station → the innermost strip pair; the **maximum** section is never used, and the outline branch is marked assumed) | `modules/tail_span.py` (`htail_attachment`, returning `HTailAttachment`) + `derived_geometry.py` (`fuselage_width_at` — the single owner of "how wide is the body *here*", as `fuselage_summary` is of "how wide at most") | `tests/test_tail_span.py::test_the_ttail_htail_is_reacted_at_the_fin_tip_not_at_the_fuselage` + `::test_the_attachment_interpolates_the_body_at_the_htail_and_never_its_maximum` + `::test_the_attachment_falls_back_to_the_strip_pair_without_a_body_outline` |
| **A tail station's frame** (`WingStationLoad.x/y/z` on a *tail* result are the surface's **own** frame, not airplane axes: on the fin `y` is the span coordinate in the surface's plane and `z` is the root waterline it is measured from. Wing and h-tail coincide with airplane axes, which is exactly why reading them directly worked for three sections and drew the fin's loads reference axis flat along its root waterline in the fourth. Nothing reads the three off as a point) | `sloads/export/coordinates.py` (`tail_station_to_airplane`, and its force/axial siblings) — read by the sbeam deck, by Appendices D and E, and by the report's loads-reference-axis figure and station table | `tests/test_oracle_report_vtail.py::test_the_loads_reference_axis_runs_up_the_fin_not_along_its_root` + `::test_the_horizontal_tails_axis_still_spans_a_butt_line` + `::test_the_tail_axis_figure_is_drawn_in_the_surfaces_own_plane` + `::test_appendix_e_places_every_load_where_the_deck_places_it` |
| **The plane a surface is defined in** (butt-line span — wing, h-tail, their controls — vs waterline span — fin, rudder: it decides the polylines' second coordinate, the local→airplane axis maps, the three-view panel, and mirroring — never `SurfaceInput.symmetric`, which `baron_58` sets `true` on its fin. Was five per-call-site name tests until note 54 D-54.2 / #220; no user-selected plane field until V-tail/cruciform support) | `sloads/tail_geometry.py` (`surface_plane`, returning `SurfacePlane`) — read by `export/coordinates.py`'s four maps and the three-view's `lra_overlays`; the report's declared frame/span-axis data is guarded against it | `tests/test_tail_geometry.py::test_the_plane_a_surface_spans_has_one_owner` + `::test_the_local_to_airplane_maps_follow_the_plane_owner` + `::test_the_reports_declared_frames_agree_with_the_plane_owner` |
| **How wide a table column may be** (a column is never narrower than its longest **unbreakable** token — a `p` column wraps between words and never inside one, so a narrower column does not wrap, it overprints its neighbour. The floor is absolute: a table that cannot hold every token at `\small` or `\footnotesize` is **turned onto a landscape page**, never scaled past the floor. Widths are measured against the page the table is actually set on — landscape `\linewidth` is 652.85pt, not the 719.9pt the paper size suggests — and orientation is inherited by a section's subsections, where the appendix tables live) | `sloads/report/latex.py` (`_column_asks_pt`, `_column_widths_pt`, `table_orientation`, `_table_size_and_spec`) | `tests/test_report_latex.py::test_no_column_is_narrower_than_its_longest_unbreakable_token` + `::test_a_table_is_turned_only_when_it_cannot_be_set_upright` + `::test_a_turned_table_opens_exactly_one_landscape_environment` |
| **The empennage arrangement** (`geometry.parametric.tail_type` — a **structural** classification since note 44 OR-134, not a layout sketch: `CONVENTIONAL` is a horizontal and a vertical surface each carried by the fuselage and each loaded independently; `T_TAIL` adds the tip transfer (plan 09 T7) and, since design note 51 §9 (#328), the 23.427(a) case through the fin (`HTAIL UNSYM`) and the AC 23-9 induced rolling moment — so a T-tail's fin carries the h-tail's load path, and publishes its spanwise loads (D-51.11); `V_TAIL` and `CRUCIFORM` make the fin the h-tail's supporting structure in the sense of 23.427(a) with none of that path carried, so the oracle report withholds their vertical tail's spanwise loads and Appendix E on the strength of the omitted case and the 27–73 % asymmetry. The calc, decks, CLI and GUI are untouched. **The report's wording is per arrangement and is read off this owner** (#254): until then it said flatly that the path was not modelled, which T7 had made false on every T-tail) | `sloads/tail_geometry.py` (`tail_layout`, `is_conventional_tail`, `is_t_tail`) — read by `modules/tail_span.py` and `report/oracle_sections.py`, never off the field | `tests/test_oracle_report_vtail.py::test_a_v_tail_and_a_cruciform_withhold_the_span_loads_and_a_t_tail_does_not` + `::test_the_shipped_t_tails_publish_the_fin_and_state_its_tip_sets` + `::test_the_withholding_reaches_nothing_it_was_not_agreed_to_reach` + `::test_the_withholding_stays_inside_the_report` + `::test_an_undeclared_arrangement_reads_as_conventional` |
| **An entered field the oracle document states must survive the oracle reduction** (the document is a function of `reduce_to_oracle_inputs` (OR-43), so a field outside the oracle input set is silently replaced by its dataclass default between the project and the page — not absent, *different*. Two shipped fields were, both found 2026-09-07: `tail_type` (every airplane read as a conventional tail, three T-tails among them) and `ref_axis_pct` (all seven examples enter 40 % of chord; the document stated 25 %, moving `ga6_normal`'s h-tail root torsion 60.8 → 34.5 lb-in and every Appendix D/E applied-load X 3–6 in off the deck card it claims to be the same load as — against OR-51, which had ruled the opposite). A field a delivered number depends on is `supplied` under `SUPPLIED_RULE`, therefore rendered. A field that moves no oracle number but sets the **mass state a case runs at** — the `consumable` flag, an entered `loading` — is `KEPT_BY_REDUCTION` instead, with its reason: the reduction keeps it and the GUI tiers do not move (#221)) | `sloads/field_registry.py` (`supplied`, `KEPT_BY_REDUCTION`, `oracle_input_paths`, `reduce_to_oracle_inputs`) | `tests/test_oracle_inputs.py::test_the_reduction_keeps_every_case_mass_state` (every shipped example) + `tests/test_oracle_report_vtail.py::test_the_reduction_preserves_the_geometry_the_document_states_loads_about` (every shipped example, both surfaces) + `::test_the_two_airplanes_the_report_is_built_for_keep_their_loads_too` + `::test_the_tail_arrangement_survives_the_oracle_reduction` + `tests/test_oracle_report.py::test_every_wing_torsion_names_the_axis_it_is_stated_about` |
| **The half-span wing mass** — the item database is full span; WINGINER, the balanced deck's mirrored wing set and the per-case tie are fed only its starboard half, and only when every off-centreline `WING` part (PANEL or POINT) has its mirror image; otherwise the state is refused with the parts named, never delivered as one side doubled (#301) | `sloads/mass_distribution.py` (`half_span`, `wing_symmetric`, `WingAsymmetric`) | `tests/test_mass_distribution.py::test_a_one_sided_wing_part_is_refused_by_name`, `::test_every_shipped_mass_state_is_an_exact_half_span` |
| **Where two components meet** (a joint is a first-class entity — an owned location, a stated offset arm to its counterpart, a DOF set and a basis — not a coincidence of separately-resolved surfaces: the fin root→fuselage tie, the T-tail fin-tip↔h-tail-centreline pair *and its x-arm*, the conventional attachment pair, the wing side of body and the two spar posts. Each adopts its resolving owner's location, ASSUMED/entered grade and in-band note **verbatim**; the register resolves nothing itself. `export/lra_model` places every tie node by reading it, so the two ends of a tie cannot be two spellings of one formula — before D-54.5 they were, and the T-tail R-6 arm was out by up to 5.8 in (22 %) with 6.9 in of `z` the airplane does not have. Since note 56 D-56.4 every owned location is also a **mesh point by construction** — the beam's equally spaced grids are laid strictly between the owned points, never through them — so a joint is a node because the register owns it, not because a load station happened to fall near it) | `sloads/joints.py` (`joints()`, returning `JointRegister` of `Joint`) — read by `export/lra_model.py` for node placement and refusals | `tests/test_joints.py::test_every_joint_is_exported_where_the_register_puts_it` + `::test_the_joint_set_partitions_by_layout` + `::test_the_walk_would_have_caught_the_tip_joint_arm` + `::test_the_register_states_the_note_54_gate_numbers` + `tests/test_lra_model.py::test_the_lra_mesh_is_load_blind` |
| **The chord-fraction line** (the fuselage station of `pct` of the chord at a span station — the loads reference axis, the 25/50 % load points, the hinge. Evaluated on the **edges' own slopes**, never on the closed polygon's clamped chord (D-54.3). Was written out separately in the empennage planform and in the wing's LRA transfer; the joint register would have made it a third) | `modules/wing_geometry.py` (`chord_fraction_x`) — read by `tail_geometry.TailPlanform.x_at`, `net_loads.to_loads_ref_axis` and `joints.py` | `tests/test_joints.py::test_every_joint_is_exported_where_the_register_puts_it` + `tests/test_tail_geometry.py::test_the_ga6_fin_axis_runs_straight_through_the_raked_root` |
| **Where the wing beam is at a span** (the loads-reference-axis point at a butt line — the joint register's SOB and hub locations, and since note 56 D-56.4 every node of the wing chain. Public so the exporter meshes from geometry instead of reading the load stations, which is what kept the LM-1 transfer an identity in CI) | `joints.py` (`wing_lra_point`) — over `wing_geometry.chord_fraction_x`; read by `joints` itself and by `export/lra_model` | `tests/test_lra_model.py::test_the_lra_mesh_is_load_blind` |
| **A skeleton a solver will factor** (no `GRID` is an `RBE2` dependent *and* an independent — that is a chain of rigid elements, which sbeam refuses; no element is shorter than `_MIN_ELEMENT_FRACTION` of its member's own target element length — and since note 56 D-56.4 lays the equally spaced grids strictly *between* the owned points, nothing is inserted, so the floor no longer catches an sloads defect: what is left is two **owned** locations genuinely close together in the entered geometry, which the refusal names and asks about rather than asking for a bug report (note 55's merge band, `JOINT_MERGE_FRACTION`, retired with the insertion it existed to absorb); and the clamped support is in **no** `RBE2`, neither end, because `recover_reactions` never subtracts a load a rigid element transfers onto a constrained node and it returns as reaction) | `sloads/export/lra_model.py` (`_refuse_unsolvable_skeleton`, `_MIN_ELEMENT_FRACTION`, the support picker) — sole owner since note 56 D-56.8; `export/roundtrip.py`'s `_supportable` applied the same rule to the component decks and retired with the wrapper | `tests/test_lra_model.py::test_no_grid_is_rigidly_tied_on_both_sides` + `::test_no_member_can_carry_a_sliver_element` + `::test_the_support_node_is_in_no_rbe2_at_all` + `tests/test_sbeam_roundtrip.py::test_the_lra_model_solves_and_reacts_only_the_residual` (every CLI-exportable fixture) |
| **Fuselage LRA waterline** (where the body beam runs; entered `geometry.fuselage.beam_waterline_z` — `fuselage_mass.ref_waterline` until v80, design note 71 D-71.7 — → the fuselage section-centre line → a loud zero. A waterline outside the body it describes is stated as such — four of six shipped fixtures placed it below their own fuselage floor and one made the ATR-42 LRA deck singular) | `sloads/derived_geometry.py` (`fuselage_lra`) — read by `export/lra_model` for the body chain and by the report for Appendix C's station positions | `tests/test_derived_geometry.py::test_the_fuselage_lra_leads_the_centre_line` + `::test_a_waterline_outside_its_own_body_says_so` + `::test_no_fixture_places_its_body_beam_outside_its_body` |
| **Body drag waterline** (where the assembled model applies the airplane's non-wing drag; explicit → the wing reference plane with a loud note. Deliberately **two** branches: the suite has no body-centreline datum, and `root_waterline_z` is the *wing* root — deriving from it puts `ga6_normal` over the 1 % pitch gate) | `sloads/derived_geometry.py` (`body_drag_waterline`) — the only free parameter of `balance/applied.py`'s `body_axial_set`, whose magnitude is fixed by definition and whose fuselage station carries no pitching moment | `tests/test_balance.py::test_the_body_drag_waterline_is_stated_and_is_the_only_free_parameter` + `::test_the_applied_axial_force_is_the_airplanes_drag_not_the_wings` + `::test_the_longitudinal_closure_is_the_trims_own_drag` |
| **Entered engine thrust** (one user-entered value per engine, applied as an axial `FORCE` at that engine's hub — `prop_cg`, falling back to `engine_cg`, and a **refusal** when neither exists; `fx = −T`, §1's `x` being +aft; **flight cases only**, ground cases state the entered value and do not take it. Nothing balances it: `n_x = (D − ΣT)/W` and `q̇` carry it, so the 1 % pre-closure gate does not apply to a powered case's `My`. The thrust line is axial — the incidence/toe angles and every wake term stay parked with design note 21. An **asymmetric** entry yaws the airplane and is stated, not handled: no twin is minted from it, and a twin got from another source mirrors the installation — note 21 §4.4's parked decision) | `modules/balance/applied.py` (`hub_thrust_set`, `HUB_THRUST_SOURCE`) + `balance/queries.py` (`is_powered`, `hub_thrust`) — read by `export/lra_model.py`, which routes it to the engine member's hub node | `tests/test_hub_thrust.py` (G-1…G-11; G-3 the closed-form residual, G-4 `ΣT = D ⇒ n_x = 0`, G-6 the hub node with a zero transfer couple) |
| **Rigid-body relief field and the inertia tensor** (`f = −m(a + ω̇ × r)`; products of inertia stored as sums `Σw·a·b`, negated only in `matrix()`; weight-space `1/in`) | `sloads/rigid_body.py` (`InertiaTensor`/`inertia_tensor`/`relief_force`/`relief_moment`) | `tests/test_rigid_body.py::test_the_field_produces_exactly_minus_the_inertia_times_omega_dot` |
| **Which rows are spread, and what inertia each mass has of its own** (a spread row's entered inertia is dropped, a point's is kept — L-3, note 86 D-86.8; a strip's acts in yaw as in pitch, #485) | `sloads/mass_points.py` (`place_rows`) | `tests/test_mass_points.py::test_a_rectangular_tail_has_the_flat_plates_inertia` + `::test_a_cases_tensor_is_its_loadings_placed_masses` |
| **The balancing tail load along the tail** (strip area at 25 % chord, the trim's force and moment kept by a free pitching couple; one force on the centreline with no tail planform — #485) | `sloads/modules/balance/applied.py` (`trim_tail_set`) | `tests/test_mass_points.py::test_the_spread_trim_tail_load_is_the_trims_force_and_moment` |
| **A database row's reacted parts** (`wing_fraction` → the wing share and the `component` share, one position, weight and own inertias in the fraction; the only place a row becomes the masses the beams react — design note 29 WF-3) | `sloads/mass_distribution.py` (`reacted_parts`, `wing_parts`) — read by `distribution()`, `modules/balance/applied.py`, `export/mass_cards.py`, `wing_mass_state` | `tests/test_mass_distribution.py::test_reacted_parts_splits_a_row_by_weight_and_inertia_at_one_position` + `::test_every_consumer_agrees_with_the_owner_on_the_wing_share`; validator `wing_panel_override_open` (`tests/test_validation.py`) |
| **The mass state of a case** (the D-25 loading, entered or searched, resolved to the panel WINGINER integrates and the per-side `POINT` masses it hangs; the whole database with every row aboard only as the stated fallback of a wing case a caller states with no weight and CG case (a project's case always has one); a fuselage condition whose named case has no derivable loading is withheld and its substitute delivered, `body_loads.withheld_conditions`, #507 — design note 63 D-63.1/D-63.6, #289) | `sloads/mass_distribution.py` (`wing_mass_state`, `panel_weight`, `derived_panel_weight`, `database_mass_state`) — read by `modules/wing_inertia.py` (`case_mass_state`, `resolve_mass_case`), `modules/net_loads.py`, `modules/body_loads.py`, `modules/balance/applied.py` | `tests/test_one_mass_model.py` (G-63.1, gate 1, G-63.4, G-63.5); validators `wing_case_loading_not_derivable`, `wing_mass_asymmetric`, `wing_panel_empty`, `case_loading_missing` (#290). **The entered form of a searched loading** and the per-case read-only views are the same owner's (`loading_definition_of`, `mass_case_summary`, `wing_parts_summary` — design note 63 D-63.9; the GUI renders them and computes nothing) |
| **Whether an envelope point is a loading** (an entered structural limit or a weight/CG case reached by some loading within every row's limits — discretionary rows at any fraction, ballast only inside the fuselage and within the 10 % credibility gate; an unreachable point makes the envelope not valid and is flagged, #309, owner ruling 2026-09-27) | `sloads/mass_distribution.py` (`envelope_point_reach`, `PointReach`) on `sloads/modules/weight_envelope.py` (`structural_limit_points`, `sweep_order` — WTENV's own limits and sort) — read by `validation._check_envelope_reach` and the oracle report's 2.2 case table (`_envelope_reach_statement`) | `tests/test_envelope_reach.py` (R-1 the interval is WTENV's edges, R-2 the five fixtures, R-7 warning and document agree); validators `envelope_point_unreachable`, `case_loading_search_missed` |
| **Whether a load set has a hand** (reads the *applied* distribution `Σ\|fy\|`, not the resultant, and pre-closure so it cannot feed on its own relief — L-6) | `modules/balance/queries.py` (`is_handed`) | `tests/test_balance.py::test_the_handedness_predicate` |
| **The load-transfer rule** (a load at `p` applied at node `n` carries the exact couple `(p − n) × F` — every mover in the export channel is an instance: the gear point→trunnion transfer, the concentrated-mass offset couples, `sob_internal_loads`, the LRA model's routing) | `sloads/gear_loads.py` (`transfer_couple`, note 24 R-11 / note 25 LM-1), re-exported by `export/coordinates.py` so no export call site moves — it was implemented **twice, identically**, each copy's docstring claiming to be R-11's single owner, until #139 consolidated it onto the layer the calc side can reach | `tests/test_lra_model.py::test_the_transfer_couple_is_the_exact_lever_arm_cross_product` + `::test_the_transferred_set_has_the_balanced_decks_resultant` (the plan-07 invariant on the whole transferred set) |
| **Where a ground reaction acts** (design note 39 **AP-1**/**AP-2**) — Appendix A's printed column per family, one construction of the point, read by the transfer to the reference node, the gear free-body report and the landing module's emitted location. A load and its point are one statement; a second construction is how they come apart, and it did — the deck transferred cases 1–12 from the tyre while the manual applied them at the axle, with an exact transfer and a green suite on both sides of the disagreement (#139). **The word travels with the value** (#141, schema v59): the point is a vocabulary on `LoadValue.point`, exactly as the frame is, and the delivered CSV states it in an `Applied at` column beside a `Frame` column — before it, the point reached a standalone consumer as coordinates alone, the word living in a condition note and GUI captions the CSV drops | `sloads/gear_loads.py` (`application_point` / `application_point_of`, `AXLE` / `GROUND_CONTACT` / `POINTS`; `GearLegLoad.point`, `AppliedWheel.point`; carried out on `sloads/models.LoadValue.point`, read once in `report.render.results_to_rows`) | `tests/test_gear_report.py::test_the_application_point_is_the_manuals_printed_column` (against a transcription of the column, never against the code) + `::test_the_application_point_is_built_in_exactly_one_place` + `::test_the_ground_closure_reproduces_landloads_unbalanced_moments` (G-AP-1: `residual My − the G-7a lift moment == PITCHP` on every balanced ground case of every fixture, 1e-4 · n·W·MAC) + `::test_the_static_contact_patch_breaks_the_level_landing_gate` + `tests/test_landing_deliverable.py::test_the_delivered_csv_states_its_frame_and_its_application_point` + `::test_the_csv_point_is_appendix_as_printed_column_case_by_case` + `::test_the_reference_node_names_no_application_point` + `::test_every_landing_value_names_a_known_point_or_none` + `::test_a_module_that_names_neither_gets_neither_column` |
| **The frame a ground load is stated in**, its words, and the rotation between them (design note 38 **GF-6**/**GF-7**). LANDLOAD prints its whole matrix twice — "VALUES ARE WITH RESPECT TO GROUND LINE -- DENOTED BY P (PRIME)" and "VALUES ARE WITH RESPECT TO AIRPLANE DATUM" — and the replication carried both sets and named neither, while the deck consumed one of them. The frame now rides on the value (`LoadValue.frame`, schema v58), the render boundary reads it to keep the delivered CSV in the body frame while the text report keeps both, and both GUIs caption their tables from the one function that has the manual's words. `ρ` is **measured** from a case's own two resolutions of one reaction, never written out as `±GRA`: the two sign defects of #133 and #134 were both a ground angle typed longhand | `sloads/frames.py` (`GROUND_LINE` / `AIRPLANE_DATUM`, `caption`, `is_report_only`, `rotation_deg`, `to_airplane_datum` / `to_ground_line`) | `tests/test_landing_deliverable.py::test_the_delivered_csv_is_body_frame_and_the_text_report_keeps_both` (both directions) + `::test_the_frame_split_is_owned_by_one_predicate` + `::test_no_surface_writes_the_frame_words_itself` + `::test_every_landing_value_names_a_known_frame_or_none` |
| **The delivered ground load: three wheels, each with its point** (design note 38 **GF-6**). Nose, left main and right main on **every** case — an unloaded gear at zero rather than omitted — built *from* the deck's own wheels rather than beside them, so the statement a stress model reads and the load the deck applies cannot come to differ. The LANDLOAD case families (lift / one-wheel / side / balanced) are owned by the module that draws them | `sloads/gear_loads.py` (`DeliveredLeg`, `delivered_legs` / `delivered_gear_legs`, `MAIN_LEFT` / `MAIN_RIGHT`); `sloads/modules/landing.py` (`GROUND_LIFT_CASES`, `GROUND_ONE_WHEEL_CASES`, `GROUND_SIDE_CASES`, `BALANCED_GROUND_CASES`, `side_partner`, `attitude_of` — moved here from `balance`/`gear_loads` by #134) | `tests/test_landing_deliverable.py::test_every_case_of_every_example_carries_all_three_legs` + `::test_the_unloaded_wheels_are_the_families_that_should_be_unloaded` + `::test_the_three_delivered_legs_sum_to_the_printed_page` + `::test_the_side_family_puts_different_side_loads_on_the_two_wheels` |
| **The named-node identity contract** (`$ SLOADS-NODE <family> <side>` on every special GRID; families each in their own registered band; import maps by tag with nearest-node as the marked-assumed fallback and validates tagged positions at `LRA_IMPORT_TOL_IN`) | `export/lra_model.py` (tags + families, decision BM-5 / note 24 R-10) + `export/bands.py` (the bands) + `export/lra_import.py` (`read_lra_model`/`validate_imported_model`) | `tests/test_lra_model.py::test_the_skeleton_carries_every_named_node_family` + `::test_an_exported_model_reimports_with_every_family_mapped` + `::test_a_divergent_tagged_node_fails_loudly` + `tests/test_bands.py` |
| **What a balanced case's source-case number is called** (`BalancedCaseResult.vn_case` holds FLTLOADS' V-n point on a flight case and LANDLOAD's case number on a ground one — two tables that both number from 1, so the label must name the family; short form for the case map and the parenthesised titles, none for the ground stem) | `modules/balance/queries.py` (`source_case_name` / `case_source_name`, family from `is_ground`) | `tests/test_balance.py::test_no_surface_calls_a_ground_case_a_v_n_point` + `::test_the_source_case_label_has_one_owner` |
| **What makes a case *lateral*, and how lateral** (the sole readers of the `vtail-air` source tag, for the deck header, the row table and the gates) | `modules/balance/queries.py` (`is_lateral` / `vtail_load`) | `tests/test_balance.py::test_the_lateral_cases_are_pinned` + `::test_the_symmetric_half_of_a_lateral_case_still_closes` |
| **What the shipped package carries** — the member list, each member named together with the manifest row that states its basis, so §4.7's two SHALLs (name every file, name no absent file) are gated against the **real namelist** in both directions instead of against a hand-kept list. A row whose artifact can refuse (the LRA model) is gated on the artifact *building*, never on its inputs existing (CR-C-1, #42 — three members had drifted past the manifest). **Re-homed at #270:** the owner was `report/bundle.py`, the Export page's zip, and both retired with the front-end; the issue package is the surviving bundle and carries the same contract, with the file list printed in the document itself as front matter since #278 | `sloads/report/oracle_package.py` (`package_members`, `control_members`) + `sloads/report/package_data.py` (`data_files`) + `sloads/report/front_sections.py` (`package_files_section`, the printed list) | `tests/test_oracle_report_package.py::test_the_package_contains_exactly_what_the_manifest_lists` + `::test_the_manifest_lists_itself` + `::test_every_manifest_hash_matches_the_file` + `::test_every_manifest_row_carries_the_four_required_facts` + `tests/test_front_sections.py::test_every_merged_section_is_built_and_carries_content` |
| **The cross-cutting sections the report prints** — axes and sign conventions, the governing safety-factor table, the FAR 23 Subpart C coverage matrix and the bundle manifest. Both documents printed them while both existed, from **one builder**, so the merge could not become a copy that drifts; the summary report retired with `app/views/` at #270 and the oracle report carries them as front matter. What the retired document left is declared key by key, in a table a test reads (note 60 D-60.7…D-60.11, #278/#270) | `sloads/report/front_sections.py` (`conventions_section`, `governing_factors_section`, `coverage_section`, `package_files_section`, `SUMMARY_DISPOSITION` audited against `RETIRED_SUMMARY_SECTIONS`); the slot is `oracle_content.FRONT_SECTIONS`, and the heading is an argument so no builder writes a section number | `tests/test_front_sections.py::test_every_merged_section_is_built_and_carries_content` + `::test_every_retiring_section_is_declared_merged_or_superseded` + `::test_the_merged_owners_keep_a_consumer_that_outlives_the_summary_report` |
| **Report sign-convention statements** (the "Axes and sign conventions" section: prose, table rows, the three static TikZ figures) | `sloads/report/conventions_tex.py` | `tests/test_report_conventions.py` (frame fragments vs `export/coordinates.py`; §3.3 sentences verbatim; SC-1…SC-6 cited; figures static/greyscale/ASCII) |
| **Deck id bands** (every GID/EID/SID run: who owns it, how wide, and that no two collide) | `export/bands.py` (`BANDS`, `Band.allocate`) — `case_ids.SUBCASE_BLOCK` allocates the per-component subcase SIDs and the registry mirrors it | `tests/test_bands.py::test_no_two_bands_overlap` + `::test_every_export_base_constant_is_a_registered_band` |
| **Whose grids a shipped deck writes** (every `GRID` in a deliverable comes from **one contiguous band that deliverable owns**: the LRA model's `20001-30999`, eleven 999-wide sub-bands on a 1000 stride so `gid // 1000 - 20` is the family index, and the mass model's `mass-cg` run at `13001`. Before note 56 D-56.3 the LRA imported `station_gid`, `tail_span_gid`, `tail_control_gid` and `sob_gid` from three artifacts that were **not** deliverables and have since been deleted — the shipped deck's id space was defined by files nobody shipped, and the failure that risks is one GID naming two positions across the shipped set) | `sloads/export/lra_model.py` (the run and its sub-bands, `sob_gid`) + `export/bands.py` (the registry that answers *who allocated this id*) + `export/mass_cards.py` (`mass_cg_gid`) | `tests/test_lra_model.py::test_every_lra_grid_comes_from_the_lra_s_own_band` (**gate 3**) + `::test_no_gid_is_defined_at_two_positions_across_the_shipped_decks` (**gate 4**) + `::test_the_lra_run_is_contiguous_and_the_family_is_readable_off_the_id` |
| **The V-n envelope and the critical set a module works from** ("the persisted `Project.envelope`, else built from the flight-loads inputs" — one rule, one place, because `registry.run_all_modules` never assigns `Project.envelope` and every deliverable goes down that path). The owner also **checks what it hands back**: a persisted matrix naming a CG case the project no longer carries is refused, not read as a case at zero weight (CR-B-4, #43 — it used to become `nx = 0.0` in a WINGINER case and a dropped candidate in the 23.421 h-tail search). **"Persisted" means assigned in memory, never read from a file (#514):** `io.project_from_dict` does not read a file's `envelope` or `loads` slice and warns once naming it, because a result in a file may belong to inputs the file no longer holds (design note 82 D-82.7: read-only means replaced). Guard `tests/test_stored_results_not_read.py` | `modules/select.py` (`default_envelope` + `_check_envelope_cg_cases`, `default_critical`, the per-read `_cg_weight`/`_cg_case`, and `vn_points`/`vn_by_case` for consumers with a documented in-band fallback) — `modules/wing_inertia.py` (`wing_case_sources`) resolves both once per build and threads them. **Within one build each is resolved once**: `sloads/resolution.py` (`resolution_scope`, entered by the report build, a page's read-only blocks, `run_all_modules`, the consistency checks and the deck exports) hands every consumer the same matrix and set, and refuses a project edited inside a scope. The matrix is therefore shared: a caller that stamps part of the selection mints its ids without re-stamping the points (`_stamp_case_refs(onto_points=False)`); guard `tests/test_resolution.py` | `tests/test_envelope_owner.py::test_no_calc_code_reads_project_envelope_outside_the_owners` (AST scan of `sloads/`, allowlist with stated reasons) + the per-site behaviour gates in the same file + `tests/test_select.py::test_a_persisted_envelope_naming_a_lost_cg_case_is_refused` + `::test_no_calc_code_calls_build_critical_outside_the_owner` (#272 — the other way past the owner: `build_critical` is the search, `default_critical` is the set, and note 44 OR-172's admission of the 23.367 fin conditions lives between them) + `tests/test_oracle_report_vtail.py::test_every_case_keyed_table_in_the_section_names_the_same_conditions` |
| **A field a project file lacks** (#515, P1 rule 9: the reader keeps the model default for an absent key, and the default of a physical input is a zero a load is then delivered from). The file is compared with what the writer writes for the project read from it, not with any one reader, so a field read by a hand-written `d.get(key, 0.0)` is found and a field added tomorrow is covered. Every numeric field the file lacks, every field written as `null` whose key is absent, a list shorter than the one written, a whole section the writer fills, and a table or coordinate the file lacks (#477: a deleted axle position was read as the datum, a deleted wing twist as none) are named in one sentence, as a load warning and as a consistency warning (the migration-note channel). A field with no default is refused by name, and so is a coordinate that is not the numbers its field holds (an empty `attach`, a wing edge point of one number). A file sloads wrote lacks nothing and is told nothing. A zero that is present is the next row's | `sloads/io.py` (`absent_inputs`, called by `project_from_dict`; `_need` and `_filtered` for a field with no default) | `tests/test_absent_inputs.py::test_no_numeric_input_can_be_deleted_in_silence` (each numeric input of `ga6_normal` and `atr42_300` deleted in turn: a refusal naming it, a warning naming it, the deck naming it, or no change in any module file or the LRA deck) + `::test_no_table_or_coordinate_can_be_deleted_in_silence` (every list of the same two files) + `::test_a_file_sloads_wrote_lacks_nothing` + `::test_a_zero_rpm_on_an_engine_with_a_propeller_is_refused_by_name` |
| **What a zero means is stated per field** (design note 93, #537, P1 rule 9). Every numeric input field carries `zero` on its registry row: `VALUE` (a real value: a waterline on the datum, sea level), `BLANK` (not entered: the field derives from its owner, or is optional), `NEVER` (never a value: a tail area, a tyre diameter, a stall CL), or `NEVER_IF_ENTERED` (never zero once the record that holds it is entered: a rotor's diameter, a blade count on an engine with a propeller). A `NEVER` zero refuses the delivery by field: the issue package, the LRA deck, the printed report, `sloads assess` and every export route of the command line (gear, mass, OEW and imported-model files included). The project still opens and each page's module still runs, and the page that edits the field carries the same sentence as the consistency warning `zero_never_a_value`. Two older rules stand: a blank tail field the drawn tail supplies is not refused (design note 54 D-54.1), and a stall CL entered in one of its two places fills the other at load (design note 36 OV-3), so only both at zero is refused. Both exceptions, and the never-zero ruling of the negative and flaps-down stall CLs and the elevator stops, are the owner's of 2027-01-01, after the note. A zero that matters only in one context is `VALUE` and refused where it is used (`landing.strut_stroke_in` with no entered load factor; a zero rpm on an engine with a propeller, `modules/engine.py` `_prop_rpm`). The generated input reference prints the column as *A zero is* | `sloads/field_registry.py` (`Zero`, `FieldEntry.zero`, `zero_refusals`, `refuse_never_zero`); `sloads/validation.py` (`_check_zero_never_a_value`) | `tests/test_zero_ruling.py::test_every_numeric_field_is_ruled_and_no_other` (a new field cannot land unruled) + `::test_each_never_field_zeroed_refuses_the_deck_by_field_and_warns_on_its_page` (`ga6_normal`, `atr42_300`, `baron_58`) + `::test_a_shipped_example_holds_no_zero_that_is_never_a_value` + `::test_a_blank_tail_field_is_refused_only_when_no_tail_is_drawn` + `::test_every_tail_field_the_drawing_can_supply_is_refused_with_no_tail_drawn` + `::test_an_assessment_and_the_printed_report_refuse_on_the_same_sentence` + `::test_every_export_route_of_the_command_line_refuses` (every target in `cli.EXPORT_TARGETS`) + `::test_the_issue_package_refuses` |
| **What a project leaves out is stated, and nothing is refused** (#538, the owner's ruling of 2027-01-01, P1 rule 9). An optional section a project lacks and a wing table that holds no point are legal and keep their meaning: an empty `twist` is an untwisted wing. The delivery says so. Stated: `geometry.parametric` (the wing is analysed at zero dihedral with its root on the zero waterline: an assumption, not an absence), `geometry.empennage.htail` and `.vtail` (no tail load or case is delivered), `weight.envelope`, `weight.estimation`, `aileron_loads`, `flap_loads`, `tab_loads` (the analysis is not run and its file is not delivered), and the wing's `twist`, `profile_drag` and `section_cm` tables when empty. Each sentence starts with the input's path and is printed on three surfaces from one owner: the consistency warning `input_not_entered` on the page that enters it, the LRA deck header under `INPUT NOT ENTERED` (printed only when there is one), and the notes of the package's case index. The landing gear, the landing slice, the engine-out slice and the flaps-down data are stated by the record of conditions not assembled (#523, design note 89) | `sloads/input_statements.py` (`input_statements`, `statement_lines`) | `tests/test_absent_inputs.py::test_no_section_can_be_deleted_in_silence` (every record-valued key of `ga6_normal` and `atr42_300` deleted in turn: a new warning, refusal or deck header line, or no change) + `::test_a_section_the_project_lacks_is_stated_by_path` + `::test_a_wing_table_with_no_point_is_stated` + `::test_the_case_index_of_the_package_states_it_too` + `::test_a_project_that_enters_everything_states_nothing` |
| **A wing case a project enters is a name** (design note 92 D-92.7, #534, v91). `wing_mass.cases[]` holds `WingCaseEntry`: the label of a wing condition SELECT picked, with an unbalanced rolling moment and a mass state (`cg`). The case's load factors, CL, speed and V-n point are the point's, resolved into `WingLoadCase` by `wing_inertia.resolve_wing_cases`; a project file, the GUI and the field registry carry none of them, so the wing files and the deck compute one case id at one condition. A name SELECT did not pick is refused by field and name. An entered list is a filter: the wing distributions (the wing applied-load file, the wing load-case files, Appendix B) hold the entered slots only, and `input_statements.wing_case_filter_statement` names every selected condition they leave out, by case id, in the notes of all four (#529). `_hop_90` drops the typed values from an older file and names each. A caller that states a condition of its own hands resolved cases to `build_net_loads` / `build_wing_inertia` (`cases=`): the Appendix A gates do, with the manual's typed inputs | `sloads/models/inputs.py` (`WingCaseEntry`, `WingLoadCase`), `sloads/modules/wing_inertia.py` (`resolve_wing_cases`), `sloads/migrations.py` (`_hop_90`) | `tests/test_wing_case_derivation.py` (the entry's fields are name, couple and mass state; an entered list filters the slots; an unpicked name is refused; `::test_the_wing_files_name_the_conditions_the_filter_leaves_out`), `tests/test_migrations.py` (a schema 90 file's typed values are dropped and named; the examples raise no note), `tests/fixtures.py` (`manual_wing_cases`) |
| **A stored derived slice is held to twelve significant figures** (#532). `Project.mass` is stored in the file and compared with its derivation at exact equality. On the distributed basis an inertia passes through `tan`, `exp`, `sin` and `cos`, which differ in the last bit between macOS and linux, so a slice written on one failed the comparison on the other. Each stored number is rounded at the slice's one builder; the calculation itself is not rounded | `sloads/modules/weight_onecg.py` (`stored_figure`, `STORED_SIGNIFICANT_FIGURES`, applied in `_mass_case`) | `tests/test_derived.py::test_a_stored_figure_is_the_same_on_every_platform` (the two values CI and macOS gave are one stored value; every stored number of every example is at twelve figures) + `::test_every_example_stores_the_mass_it_derives` on the CI platform |
| **A sentence that states a number** (#338) — a calc-side note whose quantity must follow the unit system it is written in. It holds the number as an Imperial value and renders it at the writer, through the same conversion tables and `format_value` precision a `LoadValue` takes, with no implicit `str()`. A persisted record carries the number as a value instead (§2). | `sloads/units.py` (`UnitText`, `unit_text`, `Quantity`, `NO_TEXT`) | `tests/test_si_artifacts.py` (SA-1: the rule; SA-2: every provenance record a deck reads types `note` as `UnitText`; SA-3: no Imperial-unit number in the SI LRA and mass decks of every fixture, or (slow) in the SI document and its `data/`, once identifiers are removed; SA-4: none in any fixture's SI page warnings or advisories) |
| **Platform-stable deliverable bytes** (a byte in a deck or report must not depend on libm build, FMA, or the Python version's `sum()`: (a) **every** keyed pick — a critical case, a nearest node, a pivot row — between candidates whose keys agree to `TIE_REL` relative goes to the **first in list order**, never to whichever landed an ulp higher, and no built-in `min`/`max` with a `key=` argument survives anywhere in `sloads/`; (b) a FORCE/MOMENT/GRID/CONM2 component below `CARD_TOL ×` its own card's scale prints as `0.000000E+00`, never as its residue and never as `-0.000000E+00`; (c) every float summation is `math.fsum` — exactly rounded, so identical whatever the interpreter — never the built-in `sum()`, whose rounding is the interpreter's own (CPython changed it to compensated summation at 3.12, #324's class); (d) a printed report/CSV cell is **quantized to twelve significant figures before it is formatted**, so a rounding tie in its last printed digit cannot turn on the last bit (found when the formatter still had two far-apart spellings, an integral value in full and everything else at `%.4g`: `-687258.0` printed `-687258` and `-687257.9999999999` printed `-6.873e+05`, both in one landing case, because macOS and glibc disagree in the last ulp of `sin`/`cos` — #147; design note 65 retired the two spellings and kept the quantization); (e) the **solver channel is quantized the same way, to the same twelve figures**, before its seven are printed: `deck_format.fmt` states finer digits than a computed load reproduces, so a value on the decimal rounding tie of its seventh digit takes round-half-even off the last bit — `-341426.25` in the regional jet's `MOMENT` cards printed `-3.414262E+05` on the developer's Mac and `-3.414263E+05` on the Linux CI leg, for one load. Found the same way (d) was, one channel over, which is why the twelve-figure rule became **one owner** rather than a second copy of it) | `picks.py` (`extreme` — the owner of every keyed pick in the package) + `export/deck_format.py` (`fmt3` for every vector card; `snap_zero` for stated totals — the owner of every card-writing primitive since #15, imported by every writer in the package rather than reached for through `sbeam_bridge`'s underscore) + `math.fsum` at every summation site in `sloads/` + **`units.canonical` — the one owner of the twelve-figure quantization for every channel**, read by `report/render.py` (`format_value`, every printed human-channel cell) and `export/deck_format.py` (`fmt`, every emitted deck/CSV value) | `tests/test_platform_stability.py::test_extreme_pick_is_first_in_order_across_a_platform_ulp_tie` + `::test_every_keyed_pick_in_sloads_goes_through_picks_extreme` (an **AST** walk over the package: a built-in `min`/`max` call with `key=`, however it is spelled — a pick written as an accumulation loop is outside any static walk and outside this row's claim) + `tests/test_applied.py::test_card_components_snap_dust_and_negative_zero` + `tests/test_platform_stability.py::test_every_float_summation_in_sloads_is_fsum` (the latter two grep for bypasses; the pick guard walks the AST — review 2026-08-20 CR-B-1: a substring grep missed a live `(min if want_min else max)(…, key=…)` and four multi-line calls) + `tests/test_platform_stability.py::test_no_printed_deliverable_cell_hangs_on_the_last_ulp` (every value of every condition of the trig-heaviest module of the example that failed, invariant under ±4 ulp) + `::test_no_emitted_deck_value_hangs_on_the_last_ulp` (the solver channel's half: every value every deck actually emits, all six examples, invariant under ±3 ulp — the population, so a new emitter that formats a solved scalar by hand fails here the day it is written) + the frozen Imperial digest run on the Linux CI matrix |
| **Where a `CONM2` of the item-CG mass files sits** (one `GRID` per mass item, at that item's **own CG**, with a **zero** offset; the grids are **unconnected by design** — no element, no `SPC`, no tie — so the mass model is read by a grid-point weight recovery and a stiffness solve over it is singular, which the deck header states along with the `RBE2`-per-grid remedy. The card used to hang on the nearest fuselage beam station with `x1/x2/x3` carrying the item back to its true position: exact in mass and CG, but it made the attachment a presentational choice and made a *wing* mass on a fuselage station a standing limitation — note 56 D-56.6, ruling 9) | `export/mass_cards.py` (`mass_cg_gid`, the `mass-cg` band at `13001`; one counter over the built card list, so a card is one mass at one point by construction rather than by three construction sites agreeing) | `tests/test_mass_cards.py::test_every_conm2_sits_on_its_own_grid_at_its_own_cg` (all three claims together — one grid each, at the CG, zero offset: any one alone is satisfiable by an accident) + `::test_the_mass_model_carries_no_structure_and_says_a_solve_is_singular` (the header statement is the gate, not a nicety — #173's defect class arriving at a different file) + `tests/test_sbeam_roundtrip.py::test_gpwg_recovers_each_payload_case_from_the_shipped_mass_deck` (**gate 6**: sbeam's own recovery against `mass_properties`, per payload case, both unit systems, at the deck's own seven-figure print precision) |
| **The airplane's pitch and yaw inertia in a loads analysis** (23.423(b), 23.443(c), 23.367: the distributed tensor of the payload case the condition is assessed at, slug-ft² about that loading's own CG; the original program's rods or an entered yaw inertia only on `weight.inertia_basis` `rod_estimate` — note 86 D-86.9) | `sloads/airplane_inertia.py` (`flight_inertias`) — read by `select` and `one_engine_out.march_states` | `tests/test_airplane_inertia.py::test_every_reader_uses_the_balanced_cases_tensor` + `::test_a_checked_manoeuvre_accelerates_the_airplane_as_the_rule_says` |
| **Where each mass is** (the masses the airplane model carries: a `PANEL` wing row spread over WINGINER's strips and centred on its own CG, a `POINT` wing row at its own station, a tail row spread over its surface's load strips by strip area (a point on the tail when its CG is over 20 % of the span from the surface's centroid, `SPREAD_BAND`, and the case says so), a fuselage row tagged `PANEL` spread along the body outline (D-86.7), fuel whose row names a tank spread along that tank, everything else a point at its own CG; each row placed on its own, so a loading is the sum of its rows; computed on every read, never written back to `weight.items` — note 86 D-86.1/D-86.12) | `sloads/mass_points.py` (`place_rows`; the panel shape is `sloads/wing_panel.py`'s, the body's `sloads/fuselage_panel.py`'s, which the Ch 15 station table reads too) — read by the balanced cases and by `export/lra_mass.py`, which ties each mass to the grid its inertia load is applied at through the LRA transfer's own `_member_key` + `nearest_node` | `tests/test_lra_mass.py::test_each_payload_state_has_the_balanced_cases_tensor` + `::test_mass_times_acceleration_is_the_applied_inertia_node_by_node` (sbeam's mass matrix times the case's rigid-body acceleration is the applied inertia load at every grid) + `::test_the_gates_see_a_wrong_deck` |
| **Where a tank's fuel is** (a fuel row that names a tank, `MassItem.tank`, has the tank's `x` and `y` in the weight and CG as in the loads, and keeps its own waterline; along a wing tank fuel per inch goes as chord squared, along a body tank it is uniform; a row that names none stays a point, no extent is ever assumed, and a tank whose ends are marked assumed says so in the fuel basis every stamped file carries — note 86 D-86.14 to D-86.17, #111) | `sloads/fuel_tanks.py` (`weight_rows`, the one read of a row's position; `tank_strips`, the one distribution, which WINGINER, the balanced cases, the Ch 15 stations and the mass deck share) | `tests/test_fuel_tanks.py::test_every_reader_of_a_rows_position_goes_through_weight_rows` + `::test_a_constant_chord_tank_is_a_uniform_band` + `::test_no_fuel_is_outside_the_tank_and_every_reader_has_the_same_fuel` |
| **No silent defaults in the deck and applied-load namespace** (a result field is read as the typed attribute it is; a name lookup is an explicit map that refuses an unknown key; `getattr(obj, name, default)` does not occur — CH-2, 2026-08-16) | every `sloads/export/*.py` reader **plus `sloads/report/applied.py`** — note 56 D-56.1 moved the applied-load model out of the export package and the rule travelled with the code, not with the directory (the rest of `report/` renders whatever a project carries and reads optional slices with defaults by design, so the swept set is named rather than a second package walk); `00_program_overview.md` §Error handling states the rule | `tests/test_applied.py::test_the_deck_and_applied_load_surface_takes_no_silent_defaults` (AST walk) + `::test_tail_span_export_refuses_an_unknown_component` |
| **The wing-body sideslip derivatives and where they act** (`Cy_β`/`Cn_β` per degree, suite sign, `Cn_β` about `xw`; the side force at the body side-area centroid, the free couple closing the moment; DATCOM's yaw sign negated into `+mz` = nose to port — L-7) | `sloads/lateral_body_aero.py` (`estimate`, `transfer_cn_beta`) + `modules/balance/lateral.py` (`lateral_aero_terms` / `body_aero_loads`, the only writer of the `body-aero` source) | `tests/test_lateral_body_aero.py` (Digital DATCOM printed oracle, G1) + `tests/test_l7_lateral_balance.py` (G2–G12) |
| **A lateral condition's sideslip and the fin's own derivatives** (`beta_deg` in the SC-1 sense, `cy_beta_fin`/`cn_beta_fin` about `xw`, from the same `AVT`/`S_v`/arm as the load; the balance never re-derives them — L-7.6/L-7.11) | `modules/select.py` (`select_vtail`, `_vt_side_gust_terms`, `vtail_sideslip_derivatives`) | `tests/test_l7_lateral_balance.py::test_select_publishes_the_sideslip_and_the_fin_derivatives`, `…::test_a_persisted_critical_set_without_beta_says_so_instead_of_guessing` |
| **Air viscosity / Reynolds number** (Sutherland on the suite's own temperature law, TAS — L-7.13; `standard_temperature_f` is the lapse-rate owner) | `sloads/atmosphere.py` (+ `constants.standard_temperature_f`) | `tests/test_lateral_body_aero.py::test_sea_level_viscosity_and_reynolds` |
| Case IDs | `sloads/case_ids.py` | `tests/test_case_ids.py` |
| **Where a %MAC is measured from, and the relation itself** (`X = XLEMAC + (pct/100)·MAC` and its inverse — plus the prior question the relation cannot answer for itself: *which* XLEMAC and MAC. The typed `weight.envelope.xlemac`/`mac` pair wins, else the WINGGEOM planform (the C210-13 blank-derive fallback), and the resolved reference carries which of the two it was so a display can say so. Aerodynamic sites — the tail-volume neutral point, the 25%-MAC station — deliberately pass a planform reference rather than resolve one, and share the relation only) | `sloads/derived_geometry.py` (`MacReference`, `mac_reference`, `require_mac_reference`, `pct_mac_to_station`, `station_to_pct_mac`) | `tests/test_derived_geometry.py::test_no_second_spelling_of_the_mac_station_relation` (AST scan over `sloads/`, `app/`, `app_shell/`, `oracle_app/` for arithmetic combining an XLEMAC-ish name with a MAC-ish one outside the owner) + `::test_the_report_column_and_wtenv_measure_the_same_wing` (an override made to disagree with the planform on purpose — no shipped example carries one, which is why the two frames could part unnoticed) |
| **Airspeed measure conversion** (KEAS ↔ KCAS ↔ KTAS over the suite's own atmosphere, both directions of one relation: KEAS is what the manual and every module mean by a speed, KCAS is what a POH and a placard quote) | `sloads/constants.py` (`convert_airspeed`, `eas_from_airspeed`) | `tests/test_constants.py::test_eas_from_airspeed_inverts_convert_airspeed_exactly` + `::test_airspeeds_order_themselves_the_way_altitude_makes_them` |
| Load-case row keys | `sloads/load_keys.py` | **flagged — see §8** |
| Data dictionary | `scripts/generate_data_dict.py` (generated doc) | `tests/test_data_dictionary.py::test_committed_doc_matches_generator` |
| Project-file schema, for outside tools (design note 82) | `sloads/project_schema.py`, generated from `models/`; the class of a field is `field_registry.field_class`, its stored unit `units.stored_unit` | `tests/test_project_schema.py` |
| ULT unit mapping | `report/render.py` `_ULT_UNITS` | render/SF tests in `tests/test_report_render.py` |
| **The mass slice a project carries** (`Project.mass` is WTONECG over `weight.items`, rebuilt by one refresher after every write of the items — the `app/` Weight page's Apply, the oracle form's persist, gate G5's reduction — and `None` when the items derive nothing; never a second fact an ulp off its source) | `sloads/derived.py` (`DERIVED_SLICES`, `refresh_derived`) + `modules/weight_onecg.py::refresh_mass` | `tests/test_derived.py::test_every_example_stores_the_mass_it_derives` (bit-identical on every shipped example) + `tests/test_oracle_inputs.py::test_the_reduction_drops_the_stored_slices_and_rederives_the_mass` + `tests/test_oracle_journey.py` (a typed-from-blank twin reaches One Engine Out) |
| **Selector names and coded inputs** (a surface / CG case / coefficient-set name is a key: seeded meaningfully, unique by `same_name` — case and edge spaces forgiven — and refused when duplicated rather than collapsed; a FAR 23 category or strut type is a code from its table, upper-cased at construction and refused by name when unknown, never read as the default) | `sloads/selectors.py` (`NAME_SEEDS`, `keyed`, `duplicate_selectors`) + `models/inputs.py` (`same_name`, `CATEGORIES`, `STRUT_TYPES`, `normalise_code`) + `field_registry.CODED_FIELDS` | `tests/test_selectors.py` (every supplied `.name` has a seed; every coded path is a registered `str`; SELECT refuses the review's blank-name reproduction; the page withholds results) |
| **Override cross-check warnings** (a typed value set beside the owner it overrides or copies warns only when the two differ by more than `CROSS_CHECK_REL` — the ±0.1 % oracle band — **and** print differently, so no warning fires on rounding noise or prints one number twice; a check whose contract is exact equality warns on any difference and prints its numbers through `shown_apart`, widened to the first common decimal count that tells them apart; a check with its own stated band — wing area 5 %, hinge halves 1 % — keeps it, reason on the line) | `sloads/cross_check.py` (`cross_check_disagrees`; `shown_apart`, owned by `sloads/units.py` and applied per `Quantity(apart=)` group in the system rendered), read by `validation` and `oracle_app/form.py` | `tests/test_cross_check.py` (the 2026-09-08 review's G6 pairs; a pound-row pair past the band stays quiet; `::test_no_cross_check_compares_below_the_band_on_its_own` — an **AST** walk refusing an `abs(a - b) > c` below the band in either file unless its function prints through `shown_apart` or an `apart=` group) |
| **Test tolerance band** — every relative tolerance in a test (`rel_tol=`, `rel=`, a helper's default, a named constant) is within the ±0.1 % oracle band (Decision 3) or carries `# band: <reason>` on its statement: an approved correction names its register entry, an open disagreement its issue; a print resolution goes in `abs_tol` (half the printed last digit), not in a wider band. A tolerance imported from `sloads` states its reason at its owner (#304) | `tests/test_tolerance_band.py` (`BAND`) | `tests/test_tolerance_band.py::test_no_tolerance_is_looser_than_the_band_without_a_reason` (an AST walk of every test file; a tolerance it cannot resolve fails) |
| **How many digits a value is shown at — precision is a property of the quantity, never of the page or table rendering it.** Two channels, one file. *Entered* (a GUI widget): a dimensionless coefficient at `%g`, so FLTLOADS' `0.004128` is not displayed `0.0041`; a value with a unit at four decimals, where `%g`'s six significant figures would lose precision instead (PB-22). *Delivered* (every report, case-index, CSV, text-view and results-table cell, and every sentence the calc builds around a number — a result note, a validation warning, a caption — design note 65): the unit string the value carries names its row — a load, moment, inertia or in² area to the whole unit; a ft² area to 0.1 ft² (a control surface is a few square feet); a station to 0.1 in and an altitude to 0.1 ft; a speed to 0.1 kt; an angle, a pressure in psf, a percentage and a load factor to 0.01; a pressure in psi to 0.001 (a control-surface pressure is a tenth of a psi, #529); a dimensionless quantity at four significant figures with its trailing zeros kept — with no exponent form inside the delivered window, a non-zero cell smaller than one unit of its row's last decimal falling to four significant figures (a 0.7 lb cell prints `0.7000`, not `1`), a NaN or an infinity refused (`NonFiniteValue`) rather than printed, an SI cell at the decimals that resolve no coarser than the Imperial cell it converted from (the Imperial row plus one decimal per decade the conversion factor divides by, so a 31.2 ft² tail prints `2.8986` m², not `3`), and a unit string with no row printing at four significant figures *and* failing the gate. The safety-factor cell takes the dimensionless rule like any other unitless number (a factor is not always 1.0 or 1.5), in `safety_factors.csv` and the overrides statement as in the report. A GUI table keeps its cells numeric so a column sorts, each read back from `format_value` under the label its header shows; a row builder hands over the calc's floats, never a string at a digit count of its own. The solver channel is outside both: `deck_format.fmt` prints its own seven figures | `sloads/units.py` (`display_format`, `DIMENSIONLESS_FORMAT` / `DIMENSIONAL_FORMAT` for the entered channel; `DELIVERED_PRECISION`, `DELIVERED_PRECISION_SI`, `delivered_precision` for the delivered one, read by `units.format_value` — re-exported from `report/render.py` — and nowhere else) | `tests/test_oracle_gui.py::test_no_renderer_writes_a_number_format_of_its_own` (AST scan over `oracle_app/` + `app_shell/`) + `::test_a_coefficient_is_shown_at_the_precision_it_was_entered` + `tests/test_platform_stability.py::test_every_delivered_cell_prints_at_its_units_precision` (the table by example, both channels) + `::test_no_delivered_cell_is_in_exponent_form` (every human channel of every example) + `::test_no_si_load_case_cell_is_in_exponent_form` + `::test_no_si_document_cell_is_in_exponent_form` (slow: the SI document and its `data/`) + `::test_every_unit_string_a_fixture_emits_has_a_precision_row` + `::test_no_renderer_writes_a_digit_count_of_its_own` (AST scan over `sloads/`, `app_shell/` and `oracle_app/`: any float format spec or `%` format, bare `:g` included, and any `round` to a digit count; exemptions stated on the statement — a solver deck's comment, an identifier, an arithmetic rounding — and a `raise` statement exempt by rule, its message being the author's, not a delivered cell) + `tests/test_limit_csv.py::test_every_station_cell_keeps_its_units_digits_and_stays_a_number` |
| **What the airspeed unit is called on screen** (`KEAS`, one word — a renderer appends a unit as `label (unit)`, so a parenthesised unit string nests) | `sloads/units.py` (`KEAS`, re-exported by `app_shell/components.py` as the widgets' `fixed_unit=`) | `tests/test_oracle_gui.py::test_no_widget_label_nests_its_units_in_parentheses` + `::test_the_aviation_units_agree_with_the_shell` |
| **The applied load set of any airframe component** (one row shape and one column set for the wing, the fuselage and both tails: the case, the point the load acts at, all six body-axis components — structural zeros printed, with the producer each lacks named beside them — and the factor. Every applied appendix of the oracle report, every `*_applied_loads.csv`, and the FORCE/MOMENT cards are views of one list; four assemblers of one load set is how Appendices D and E came to omit the strip torsion and the fin's span-axis axial that the deck had been emitting all along, under a sentence saying the row and the card were the same load — note 44 §18 OR-139/OR-141/OR-143) | `sloads/report/applied.py` (`AppliedLoad`, `applied_loads` — the one entry point, one producer per component — `APPLIED_CSV_NAMES`, `_APPLIED_CSV_NOTES`) + `sloads/report/oracle_sections.py` (`applied_load_table`, the one appendix table) | `tests/test_oracle_report_tail.py::test_appendix_d_and_the_applied_load_csv_are_one_load_set` + `tests/test_oracle_report_fuselage.py::test_the_appendix_table_and_the_exported_csv_are_one_load_set` (G-OR-90: the appendix's row at a GID is the delivered row at that GID, case by case. Its deck-comparison leg was retired by note 56 D-56.2/D-56.9 — with one authority the two renderings cannot disagree — and returns against the LRA deck when D-56.4's mesh lands) + `tests/test_oracle_report_applied.py::test_every_applied_appendix_prints_the_same_columns` + `::test_every_applied_appendix_says_why_its_zero_columns_are_zero` + `::test_no_applied_appendix_calls_a_live_component_absent` |
| **Which airplane axis a beam's free torsion is about** (a surface's torsion is about its **span** axis: the wing's and the horizontal tail's span is `y`, so theirs is `My`; a fin spans `z`, so its torsion is `Mz`, and negated. One mapper, read by the deck, the CSVs and the report alike — a component that defaults into the wing's map puts a fin torsion on an axis a lateral load cannot make a moment about at all, which is what section 6.5 printed as `Myy` and the appendix as `My`: 4,561 lb-in of `ga6_normal` fin root torsion under the name of a component whose true value is zero — note 44 §18 OR-142/OR-146) | `sloads/export/coordinates.py` (`tail_torsion_to_airplane`, the sign derived rather than asserted) + `sloads/report/applied.py` (`applied_body_moments`, component-aware) + `sloads/report/oracle_sections.py` (`_TAIL_TORSION_SYMBOL`) | `tests/test_oracle_report_applied.py::test_the_fin_torsion_is_mz_and_the_htail_torsion_is_my` (asserted through the mapper, not on a column, so a component added later cannot inherit the wing's map by defaulting into it) + `::test_neither_tail_prints_the_others_torsion_symbol` (both directions, both sections) |
| **An engine's thrust line, and the airplane-axis resolution of the torque and thrust that act about it** (the line is an **input** — two entered points, `thrust_line_aft` and `thrust_line_fwd`, the forward one stated by name and never inferred from the smaller station, which is what lets a pusher be expressed without a special case. An engine that states none is resolved about airplane **−x** and every deliverable marks it ASSUMED; one that states **half** a line is refused by name. Two grades of provenance, not three: the line is **never** taken from the engine CG to the hub, which is a line between two *mass* stations and inherits every error in either — 14.0° off `x` on `ga6_normal`, 71.6° on `cessna_210` (design note 53 D-53.1…D-53.3, superseding note 44 OR-161). "Clockwise from the pilot's view is positive" **is** the right-hand sense about that line, because the pilot looks along it, so the module's scalar is rotated and never flipped. Written here rather than at a call site because it is an axis resolution, which §1 already makes this module's — note 44 §20 OR-161/OR-162) | `sloads/export/coordinates.py` (`engine_thrust_axis`, `engine_applied_load`, `ASSUMED_THRUST_AXIS`) | `tests/test_oracle_report_engine.py::test_the_printed_components_are_the_resolution_of_the_printed_scalars` (asserted **through** the owner, so a component added later cannot inherit a literal) + `tests/test_engine_thrust_line.py::test_an_entered_line_is_the_axis` + `::test_an_unentered_line_is_the_airplanes_forward_axis_and_says_so` + `::test_the_axis_is_not_derived_from_the_mount_and_hub_stations` + `::test_half_a_thrust_line_is_refused_by_name` + `::test_a_pusher_resolves_to_the_same_torque_sign_as_a_tractor` |
| **Which sense an engine-mount load is published in** (the oracle's `ENG MOUNT TORQUE`, and the load-case file the Engine Mount page writes, are a single scalar about a **forward**-pointing thrust line and print negative for a conventional propeller; the oracle report's section 10, the deck's cards and `engine_applied_loads.csv` publish the same load in airplane axes (a forward thrust a negative `Fx`, a downward load a negative `Fz`), where it is a **positive** `Mx` — the left roll a clockwise propeller produces. Two senses, deliberately, each in its own deliverable and each named there: the load-case file `load_cases/engine_mount.csv` states every column's sense in its header (`coordinates.ENGINE_MOUNT_SENSES`, #529: vertical positive down, side positive right, thrust positive forward, torque right-handed about the forward thrust line, Myy/Mzz about airplane y and z); the failure this forecloses is a third appearing between them, or one silently adopting the other — note 44 §20 OR-160) | `sloads/export/coordinates.py` (`engine_applied_load` — the one place the two are related — and `ENGINE_MOUNT_SENSES`, the sentence read off it) with `sloads/report/render.py` (`load_cases_to_rows`) keeping the oracle's own columns | `tests/test_oracle_report_engine.py::test_the_document_and_the_csv_carry_opposite_torque_signs` (opposite signs always; equal magnitudes where the thrust line is the airplane's own axis) + `::test_the_section_states_that_it_publishes_the_applied_load` + `tests/test_engine_applied_loads.py::test_the_engine_mount_file_states_the_sense_the_resolution_uses` |
| **Which way a propeller turns, and the one sign it sets** (`EngineInput.prop_direction`, per engine, reusing `RotorDirection`'s existing viewpoint — *viewed from the rear of the engine looking forward*, which is the pilot's. Clockwise by default, so nothing written before the field existed moves. It reverses **every** torque the engine delivers to the airframe — 23.361(a)(1)/(a)(2)/(a)(3), 23.361(b)(1) and both FAR 25 torque cases — in every deliverable that carries one, because a direction honoured in the report and assumed in the load-case file is two conventions for one load. The torques the engine **drives** take the sign through `torque_sense`; the torques that come from its **spin** — the gyroscopic couples and the sudden-stoppage torque — read it through the engine's **signed spin momentum**, the propeller's term signed by `prop_direction` and each rotor's by its signed `max_rpm`, which is the rotor's **one** spin owner (`Rotor` carries no direction field; the one it carried was read by nothing and retired at #332). A gyroscopic sub-case's signs are the airplane's rates and its couples those rates times the momentum, so a counter-rotating engine carries both couples reversed at one airplane state (D-53.6 as amended at #319); a stoppage publishes the reaction to the momentum shed, floored on its **magnitude** with the sign read from the total, so a mirrored engine — propeller and rotors — publishes the exact negative (#332). Per engine because a counter-rotating twin is the configuration the field exists for — design note 53 D-53.4…D-53.6) | `sloads/modules/engine.py` (`torque_sense` for the driven torques; `spin_momentum` — with `spin_sense` for the propeller's term — for the gyroscopic couples and the stoppage; `_floored_torque` where BASIC's flooring `INT` makes the sign non-commutative with the rounding) — the whole of that frozen file's part in note 53, under the owner's OR-15 admission of 2026-09-07 | `tests/test_engine_thrust_line.py::test_a_counter_clockwise_engine_reverses_every_torque` + `::test_the_reversal_reaches_every_deliverable_that_carries_the_torque` + `::test_a_counter_clockwise_propeller_reverses_its_gyroscopic_couples` + `::test_the_default_is_what_every_project_already_assumed` + `tests/test_engine_mount_cases.py::test_a_sub_case_is_the_airplanes_rates_on_every_engine` + `tests/test_engine.py::test_a_mirrored_engine_publishes_the_exact_negative_stoppage` + `::test_the_stoppage_signs_the_propeller_as_the_gyro_does` + `::test_a_rotors_spin_sense_has_one_reader` |
| **The fuselage's drawn outline** (`GeometryInput.fuselage`'s section table as a closed polyline in each of the three views — side from the centre line ± half-height, plan from ± half-width, front as the largest section drawn as the ellipse `FuselageSection` already commits to. The side view's datum is `fuselage_centreline`, so a body whose centre line was defaulted carries that owner's existing assumption rather than a second guess made at the figure — note 44 §20 OR-169) | `sloads/derived_geometry.py` (`fuselage_outline`, `FUSELAGE_VIEWS`) | `tests/test_oracle_report_engine.py::test_the_body_outline_has_one_owner_and_three_views` (all three views, an unknown view refused, and no geometry answering `None`) |
| **The sign of a control-surface pressure, and which airplane axis its normal is** (pressure is positive acting normal to the control surface's own plane, in the sense a trailing-edge-down deflection produces: a positive pressure gives a nose-down moment about that surface's own hinge line, a negative pressure a trailing-edge-down moment. The airplane axis that normal is belongs to the **host**, not to the control surface — `z` for a wing- or horizontal-tail-borne surface, `y` for a rudder — and a tab reads its host chain through the control surface it is cut into. One statement in one wording across sections 7, 8 and 9; three sections phrasing one convention three ways is three conventions — note 44 §19 OR-149/OR-150) | `sloads/report/oracle_sections.py` (`_CONTROL_HOSTS` — host, frame and normal axis declared as data, so a surface added to the schema without a normal fails the suite rather than inheriting one — `_TAB_HOSTS`, `_control_sign_convention`) | `tests/test_oracle_report_control.py::test_every_control_section_states_the_sign_convention_in_the_same_words` (the sentence itself is the gate) + `::test_the_aileron_prints_both_throws_with_opposite_signs` (the rule read from both throws, which is why both are printed) |
| **How a control surface's pressure varies over it** (uniform along the span, with the chordwise profile in fractions of the **local** surface chord — recovered from the analysis rather than assumed: each of the three equations divides a load by an area, so the pressure is uniform over that area by construction. The pressure has one owner, the module, and a drawn planform outline is never a divisor: an outline 44 % under the area its loads were run on — which `concept_regional_jet` entered until #216 — would make a figure that shaded it and divided by it print a pressure 78 % high for a load nothing had changed — note 44 §19 OR-151/OR-152) | `sloads/modules/{aileron,flap,tab}.py` (the pressure) + `sloads/report/oracle_sections.py` (`_SPANWISE_RULE`, `_area_discrepancy` — the statement a disagreeing pair of entered areas earns) | `tests/test_oracle_report_control.py::test_the_printed_profile_integrates_back_to_the_printed_load` (G-OR-97: mean pressure times the entered area is the printed load, every case of every shipped example) + `::test_no_pressure_is_computed_from_a_drawn_outline` + `::test_a_disagreeing_pair_of_entered_areas_is_stated` / `::test_an_agreeing_pair_is_not_stated` (both directions, both built by contradicting a shipped outline since #216 left none disagreeing) + `::test_every_shipped_outline_encloses_the_area_its_loads_were_run_on` (that the reconciliation stays done) |
| **What a grid tells the user about committing a cell** (Streamlit's `st.data_editor` keeps the cell editor open on Enter and the next keystroke discards the value — upstream behaviour, reproduced in a bare app, so the remedy is one sentence and every page must say the same one) | `app_shell/components.py` (`GRID_COMMIT_NOTE`) | `tests/test_oracle_gui.py::test_a_page_with_a_grid_says_how_a_cell_commits` (two-sided: every page that renders a grid says it, every page that does not stays silent) + `::test_the_grid_commit_note_is_spelled_once` |
| **What a figure is, and which front-end may draw one** (design note 60 D-60.1/D-60.2) — `content.PlotData` is the single owner of a figure's *data*; `plots_tex` (LaTeX/TikZ) and `app_shell/plots.py` (Plotly) are **peers over it**, and a front-end may decide how a line looks and nothing else. Which figures exist, which page shows each, and whether it is **pre-run** (entered data drawn) or **post-run** (a result) is one table, `sloads/report/figures.py`. The alternative — note 57 D-57.4's *written fresh from the result slices* — was withdrawn by note 60 because it puts the screen figure and the printed figure under two owners free to disagree, which is #239's drift class. | `sloads/report/figures.py` (`catalogue`, `Stage`), `sloads/report/content.py` (`PlotData`, `Figure.family`) | `tests/test_figures.py` — gate 9 (every family builds for every bundled example or states why it cannot) and gate 10 (parity both ways against the **built** oracle report, never against a hand-kept list); `tests/test_oracle_gui.py::test_the_gui_renders_the_producers_figure_and_derives_none_of_its_own` |
| **Which airplanes a design is compared against, and where each of its own numbers comes from** (the bundled reference fleet is nominal published specifications — Imperial, never converted and never a FAR input — and the **subject**'s metrics each have a stated priority chain: MTOW from `cg_cases.max_takeoff_weight` then WTESTIMA, empty weight from the item database then WTESTIMA, area/AR/span from the parametric layout then the WINGGEOM wing surface. The chain is the part of this page with a defect history — the item-database total sat at the head of it until 2026-08-15 and plotted a regional jet 1,800 lb heavy — so it has one owner and the page asks it. Note 57 D-57.5's *rewritten, not imported* is superseded here by note 60 D-60.1's reasoning: a second derivation is a second owner) | `sloads/fleet.py` (`REFERENCE_CSV`, `reference_fleet`, `subject_from_project`, `fleet_stats`) with `sloads/report/fleet_figures.py` for the six scatters and `app_shell/fleet_view.py` for the rendering | `tests/test_fleet_figures.py::test_the_reference_csv_has_exactly_one_reader` + `::test_the_page_derives_neither_the_subject_nor_the_figures` + `::test_every_bundled_example_places_against_the_fleet`; `tests/test_reference_aircraft.py` guards the data's shape |
| **What seeding the weight data base from WTESTIMA does to rows already entered, and what a seeded row still owes** (note 57 D-57.7, #269, closing #78: of *merge, refuse or replace* the answer is **merge** — matched on item name, adds only what the data base does not name, never overwrites and never deletes, so a second seed is a no-op — and it is stated above the button rather than captioned after the click. A row seeded or counted into existence carries a weight and nothing else: at station 0 with no `component` tag it rides the fuselage beam at zero moment arm, so it is named as unplaced for as long as it stays that way) | `sloads/modules/weight_estimate.py` (`SEED_CONTRACT`, `SeedPlan`, `seed_plan`, `seeded_items`) and `sloads/mass_distribution.py` (`unplaced_items`, `unplaced_warning`); offered to the oracle GUI through `field_registry.TABLE_SEEDS` | `tests/test_weight_seed.py::test_seeding_adds_and_never_replaces_an_entered_row` + `::test_seeding_twice_adds_nothing_the_second_time` + `::test_a_seeded_row_is_named_as_unplaced_until_it_is_positioned_and_tagged` + `::test_the_estimate_to_item_expansion_has_exactly_one_caller` |
| **The FAR 23.349(a) other-side percentage `p`** (design note 52 D-52.1/D-52.11, #306) — 75 % flat for normal, utility, commuter and concept under Amdt 23-48, where the manual's 70→75 % linear rule is the pre-1996 wording (register §23.349(a)(2)); an acrobatic project is **refused by name** (`UnsupportedCategoryError`, D-52.7/D-52.13), never given the normal rule. FLTLOADS's `AC ROLL` load factor `(100 + p)/200 · n₁` reads it; no second literal | `sloads/constants.py` (`other_side_percent`, `ROLL_OTHER_SIDE_PERCENT`); `sloads/modules/rolling.py` (`roll_other_side_percent`, the project's call at the design maximum weight, D-52.8) | `tests/test_rolling_conditions.py::test_the_percentage_is_75_flat` + `::test_the_retired_rule_lives_nowhere` + `::test_an_acrobatic_project_is_flagged_not_defaulted` |
| **The unbalanced rolling moment of the accelerated roll** (design note 52 D-52.2/D-52.3) — `UNB = −(1 − p/100) × condition A root Mxx`, WINGINER's sign; derived wherever none is entered (entered wins), and read by WINGINER/NETLOADS, the variant table and the balanced deck from the same owner, so no two readers carry two couples for one condition. No aileron geometry enters it (D-52.9) | `sloads/modules/rolling.py` (`accel_roll_unbalanced_moment`, the only producer; `complete_rolling_case`, `derive_accel_roll`); consumers `wing_inertia.resolve_wing_cases`, `balance/air.unbalanced_rolling_moment` | `tests/test_rolling_conditions.py::test_one_producer_of_the_derived_couple` + `::test_the_derived_unb_is_the_amended_quarter_of_the_root` + `tests/test_balance.py::test_roll_closure_reproduces_winginer` |
| **What an engine-mount case applies, and where** (design note 66 D-66.4…D-66.7, #286) — a flight case in SELECT's PHAA block scaled to ENGLOADS's `vertical ÷ PPWT`, plus the engine's torque/gyro couples at its mount node and thrust at its hub, resolved by `coordinates.engine_applied_load`; ENGLOADS's vertical is **never** re-applied (the engine's mass is in the parent's inertia); the torque is trimmed by an equal and opposite `aileron-trim` couple (note 21 P-9); a gyroscopic case applies **every** engine's couples and thrust at one airplane state, the same sub-case on each (D-66.4a, #319); per engine, never mirrored — a reflection keeps a propeller's couples (`reflect_load`'s rotation-fixed sources) | `sloads/modules/balance/engine_cases.py` (`build_engine_cases`, `EM_BALANCED`, `EM_MOUNT_LOCAL`); `sloads/modules/balance/applied.py` (`ROTATION_FIXED_SOURCES`, `engine_member`) | `tests/test_engine_mount_cases.py` (G-66.2…G-66.7, G-66.17) |
| **What a one-engine-out balanced case applies, and the sign of its fin load** (design note 66 D-66.10…D-66.16, #285) — ONENGOUT's peak instant on a 1 g parent, the fin distribution, and the engine pair at that instant from the march's own schedule; the fin load **resists** the failed engine's yaw (a starboard engine's failure loads the fin `+y`; `beta_deg` is the nose's, toward the failed engine) — OR-173's reverse sense corrected; the failed hub's windmill drag is the entered disc coefficient's, else the Glauert bound stated as a bound (D-66.12a, #319), and the march that sets the fin load is forced by the same drag (D-66.12b, #334) | `sloads/modules/one_engine_out.py` (`_vtail_sense`, `engine_forces_at`, `windmill_drag` — the one drag owner, `windmill_drag_from_cd`, `disc_drag_coefficient`); `sloads/modules/balance/engine_out_cases.py` | `tests/test_engine_out_cases.py` (G-66.8…G-66.16, `test_the_fin_opposes_the_engine`) |
| **The safety factor a balanced case states** (design note 66 D-66.1) — the governing table's answer for the FAR reference its `CaseRef` carries, stamped once over every assembled case; the deck's basis sentence reads it | `sloads.safety_factors.stamp`, called at the end of `balance.air.build_balanced_cases` | `tests/test_engine_mount_cases.py::test_every_balanced_case_states_the_tables_factor` |
| **The air point of the delivered accelerated roll** (design note 52 D-52.10) — condition A (`STALL +N`) at the picked `AC ROLL` point's weight, altitude, CG and configuration: the 100 % side's air load, never the roll point's airplane-average lift; the inertia stays the `AC ROLL` point's own. D-29 is superseded for every delivered path | `sloads/modules/rolling.py` (`condition_a_point`, `condition_a_root_mxx`); consumers `wing_variants.wing_variant_table`, `rolling.complete_rolling_case` | `tests/test_rolling_conditions.py::test_the_delivered_acrl_air_is_condition_as` + `tests/test_wing_case_derivation.py::test_a_derived_acrl_flies_condition_a` |
| **The methods stamp a bundle carries** — the `(csv, bdf)` pair built once per export from the resolved unit system and the tool version, so the files of one export cannot disagree about their basis or their units; the version is `sloads/_version.py`'s, never `importlib.metadata`'s install-time snapshot. It lived in `cli.py` until note 67 D-67.6, where the Beam Model page could only have copied it | `report/methods.bundle_stamps` | `tests/test_cli.py::test_the_cli_builds_no_stamp_and_spells_no_file_name` + `::test_the_stamp_carries_the_version_owners_version` |
| **What a delivered file is called, and the one render-then-write both routes take** — the CLI's `lra`/`oew`/`mass`/`gear` targets and the Beam Model page ask for a file name and a rendered text rather than spelling either; a set is rendered whole before any file opens, so a refusal leaves nothing on disk (note 67 D-67.8/D-67.9) | `export/deliverables` (`SUFFIXES`, `deliverable_path`, `render`/`render_set`/`render_page_set`, `write_set`, `page_prefix`) | `tests/test_beam_model_page.py::test_the_page_and_the_cli_write_the_same_bytes` (gate 1, every buildable example, both systems) + `tests/test_cli.py::test_the_cli_builds_no_stamp_and_spells_no_file_name` |
| **The folder a page writes into** — the OS dialog first, the in-app browser as the fallback, the TCC warning, one session-state key per page so a deck folder never moves a report folder (note 67 D-67.7) | `app_shell/folder_picker.folder_picker` | `tests/test_beam_model_page.py::test_the_folder_chooser_has_one_owner` |
| **The mass properties of a CG case** — weight, CG and inertia belong to a *loading*, never to the data base as a whole; the all-rows sum is the ceiling (G-14) and is produced only under its own label, last. One owner computes every row from the case's loading of record, and every single-CG reader (the Geometry gear angles, the landing seed's waterline, the SELECT inertia advisory) takes the same basis row (design note 70 D-70.1/D-70.2/D-70.4) | `sloads/modules/weight_onecg.py` (`case_mass_properties`, `basis_row`, `mass_basis`, `CEILING_TITLE`; `MassCase.ceiling`) | `tests/test_weight_onecg.py::test_every_case_row_is_wtonecg_over_that_cases_loading_of_record` + `::test_the_ceiling_row_run_emits_is_the_appendix_a_oracle` + `tests/test_one_engine_out.py::test_the_march_reads_its_mass_state_from_wtonecgs_one_owner` + `tests/test_configuration.py::test_every_fixtures_gear_rows_name_a_case` |
| **The operating empty weight, as rows** — `EMPTY` + `MINIMUM` less every row tagged `usable_fuel` (tank and half-hour rows alike; unusable fuel and oil is not usable fuel). A typed tag, never a name match (note 63 OV-1); the OEW mass set names every `MINIMUM` row on each side of the partition, so an untagged fuel row is visible rather than silently aboard (note 67 D-67.10/D-67.11) | `mass_distribution.oew_items` (read by `export/mass_cards.oew_fragment`) | `tests/test_mass_cards.py::test_the_oew_is_empty_plus_minimum_less_usable_fuel` + `::test_every_fixture_tags_exactly_its_usable_fuel` + `tests/test_sbeam_roundtrip.py::test_gpwg_recovers_the_operating_empty_weight` |
| **The fuel basis every load rests on** — the minimum-weight rule (23.25(b); a `MINIMUM` usable-fuel row only where entered), the structural reserve fuel not selected (23.343(c), 25.343(a)), so a zero-fuel weight carries no usable fuel, and the zero-fuel cases run or "not run; assumed not critical". Stated in band in every artifact through the methods statement, and on the Weight & Mass page (design note 75 §5) | `mass_distribution.fuel_basis` (read by `report/methods.methods_statement`, `oracle_app/results.weight_envelope_advisory`); guard `validation._check_minimum_fuel_in_zero_fuel_weight` | `tests/test_reserve_fuel.py` (G-75.6 … G-75.9) |
| **A payload case's loading** — note 75 §2's corners and the envelope limit points' loadings come from one solver: fuel spread over the tanks in proportion, at most two payload units part-filled, the CG on the target or the rows' stated extreme, never ballast; each case's fuel vector is drawn from the same loading (design note 76) | `mass_distribution.place_payload` (`payload_corner`, `limit_point_loading`; read by `cg_cases.seed_flight_cases` / `seed_landing_cases`); `mass_distribution.fuel_vector` (read by `report/content.weight_cg_plot_data`) | `tests/test_payload_corners.py` (G-76.1 … G-76.7) |
| **Whether a figure is a drawing** — both axes positions in one length unit, held to equal scale on screen and in print. Stated by the producer (`PlotData.to_scale`), on `log_x`'s reasoning, after the derived rule ("every series closed") drew every drawing with an open line on it — an engine's thrust arrow, a beam — on free axes in both renderers (note 67 §10) | `report/content.PlotData.to_scale`, read by `app_shell/plots.is_to_scale` and `report/plots_tex.plot_tex` | `tests/test_figures.py::test_both_renderers_read_the_producers_to_scale_statement` + `::test_a_caption_that_says_to_scale_is_drawn_to_scale` |
| **A count a keystroke can blow up** — every row counter and every `COUNT_RULES` field: capped, a raise of more than `COUNT_CONFIRM_JUMP` held for a named click, the widget re-seeded when the model moved underneath it (#244: one stray digit committed 4,501 rows). The LRA mesh range is the exporter's own, so the widget cannot enter what the exporter refuses, and a file that carries one is refused by name (note 67 D-67.12) | `app_shell/components.count_input`; `field_registry` (`ROW_COUNT_CAP`, `COUNT_CONFIRM_JUMP`, `COUNT_RULES`); `models/inputs.LRA_GRID_BOUNDS` | `tests/test_bounded_count.py` |

When a new sign/unit/ID-sensitive quantity appears, create its owner + guard test first
and add the row here.

### 7.1 Handedness (plan 11 decisions B-6/B-7)

Every asymmetric load case has an **opposite-hand twin** — `+beta` yaw implies
`-beta`, an aileron roll right implies roll left, an engine-out on the left
implies the right. The convention, stated once:

* the twin is **derived by reflection at the balanced-case assembly**, never
  recomputed and never obtained by re-running SELECT or the V-n core — so the
  oracle-locked FAR 23 path never sees handedness at all;
* reflection is `y -> -y`. A **force** is a true vector, so only `fy` changes
  sign; a **moment** is an axial vector, so `mx` and `mz` reverse and `my` does
  not. Applying the force rule to a moment mirrors a rolling case into itself
  and negates its pitch — it balances, and it means nothing;
* handedness is a **suffix on the existing case id** (`W-05L` / `W-05R`), minted
  by the balance layer via `case_ids.handed_case_id`. The unhanded id remains the
  physical condition; this is not a new ID series (naming rule, 2026-08-05);
* a **symmetric case has no hand** and gets no twin: it is its own mirror image,
  and minting one would put the same load set in the deck twice. Whether a case
  has a hand is decided by **content, not by name** — one predicate,
  `balance.is_handed` (§7), asked of the **applied** set before closure.

**Worked example: the ±β empennage family** (plan 13 decision L-6, 2026-08-09).
The four vertical-tail conditions are the family this convention was written for,
and they exercise three parts of it the rolling family never did:

* **The predicate reads the distribution, not the resultant.** `ga6_normal`'s
  `YAW TO SIDESLIP` nets only −97.8 lb of side force out of parts worth −683
  (yaw) and +586 (rudder): `Σ|fy| ≈ 1270` against `|Σfy| ≈ 98`. A net-based test
  would mint a rudder-kick case **unhanded** on the strength of a
  near-cancellation and assemble it as a symmetric one — the same silent-symmetry
  failure plan 11 §10 records for `TORS`, reached from the opposite direction.
* **It is evaluated pre-closure.** From B8a-2 the closure gives any rolling case
  a lateral relief field, so a predicate reading the *final* load set would find
  lateral content in every case that rolls and hand all of them.
* **The applied set is odd under the mirror, not just the closure.** The port
  twin of a rudder kick is the opposite kick — the `−β` of a `+β` case — so the
  fin's `fy` **and** its `mz` torsion both reverse. A rolling case's applied
  loads are all symmetric, so nothing before B8a-3 tested that half of the
  reflection rule.

Ids follow the same suffix rule: `VT-01R`/`VT-01L` … `VT-04R`/`VT-04L`, from the
unhanded `VT-0n` SELECT already minted.

### 7.2 Empennage axes and bookkeeping (plan 09 decisions T-1/T-8)

* **The horizontal tail maps exactly like the wing** — span along `y`, air load
  `fz`, torsion `myy` about the load reference axis. **The vertical tail does
  not**: it spans along `z`, its air load is the **side force `fy`**, and its
  torsion is about its own span axis, so it is **`mzz`** — with the sign of the
  stored strip torsion *negated*, because `r × F` reverses for a side force.
  Both mappings have one owner (§7) and a drift guard; a fin deck written with
  the h-tail's convention parses, solves, and loads the fin in the one direction
  it is not designed for.
* **Half and full.** `SurfaceInput` polylines are one side of a symmetric
  surface, while every *scalar* tail quantity in the suite is whole-surface:
  `htail_area_sqft` is both sides, and SELECT's `LT25`/`LT50` are both-sides
  totals. So the h-tail compares `2 × polyline_area` against the scalar and its
  polyline span against the **semi**span; the v-tail is a single surface and
  compares both directly, with no factor. Owned by `tail_geometry`.
* **The h-tail beam is full span, tip to tip through the centreline**, reacted at
  the fuselage attachment stations — not a semispan table doubled. It is the only
  topology that carries the FAR 23.427(a) left/right asymmetry in one model, and
  it keeps SELECT's both-sides totals end-to-end with no factor-of-two seam.
* **Tail inertia is d'Alembert**: `−n · W_surface`, signed by the case's load
  factor **alone**, never "opposing the air load". The conditions that size a GA
  horizontal tail are down-load ones, so an opposing rule would relieve exactly
  those.
* **The body beam has a waterline, and it is not the mass's (owner,
  2026-09-07).** `geometry.fuselage.beam_waterline_z` (`FuselageMassInput.ref_waterline`
  until v80, design note 71 D-71.7) is where the fuselage's loads
  reference axis runs; `FuselageStation.y`/`.z` (v62) are where each lumped mass
  acts. They are different statements about the same station and the difference
  is real — on `ga6_normal` the body mass spans waterline 52 to 105 about a beam
  at 87.7. Chapter 15 solves the body as a symmetric-flight vertical beam, so
  neither coordinate enters its shear or its bending; only the station does.
  What they do is place the mass and the beam in the exported model, in
  Appendix C's rows and in section 4.1's side view, and give any later
  longitudinal load the arm it needs. The resolution order is the entered
  waterline, then the section-centre line, then a loud zero — entered leading
  because it is a **structural** statement while the centre line is a **body
  geometry** one, and the two coincide only on a body whose structure runs down
  its middle. Until 2026-09-07 nothing read the entered value at all: the
  component deck put the beam at `z = 0` and the airplane model ran it on the
  centre line, so `ga6_normal`'s body beam sat 23.5 in from where its own project
  file said it was. **A waterline outside the body it belongs to is stated as
  such**, because four of the six shipped fixtures had one — the Dash-8's 47 in
  below its own floor, three unrelated airplanes all entering the same round
  100.0 — and dropping a body beam out of its body made the ATR-42's LRA deck
  singular.
* **The fin has a vertical position, and it is never implicitly zero (B8a-1,
  2026-08-09).** The roll moment a fin side load makes about the CG is
  `−Fy·(z − z_cg)`, so the fin's root waterline is a first-order load quantity,
  not presentation. It is resolved once by `tail_geometry.vtail_root_waterline` —
  the fin's own entered polyline, else the explicit input, else the T-tail
  relation, else the fuselage top, else a zero that says so — and both the load
  path and the three-view read that one owner.
  A fin placed on the waterline datum is not merely imprecise: on `ga6_normal` it
  sat 64.5 in *below* the CG and reversed the sign of the moment.
  **The entered polyline leads (2026-09-06, #160).** A `vtail` entry in
  `geometry.surfaces` states the fin's placement directly, in the waterline datum
  the rest of the geometry is entered in; every branch below it *reconstructs*
  that placement from something else. The two are therefore not the
  blank-derives / typed-overrides pair of note 36 OV-1 but **two spellings of one
  measurement**, so where both are stated and disagree the polyline is used and
  `VtailRoot.note` names the value it did not use — a resolution stated in band,
  not a refusal, because `vtail_root_waterline_z` is a shipped input field and
  has to stay typable. `tests/test_tail_geometry.py::test_no_fixture_places_its_fin_twice`
  is the drift guard: no shipped project may carry a disagreeing pair. It exists
  because `ga6_normal` carried one for 20 days — an `explicit` 78.5 (its *wing*
  root waterline, entered 2026-08-17 as note 19 §10.2 step (i)'s zero-movement
  pin and never removed) against a polyline stating 111.5. Being first in the
  order, the pin shadowed both the polyline and the body outline the same pass
  entered to supersede it, while reporting itself `assumed=False`.
* **The surface is called the vertical tail (owner, 2026-09-06).** One name, in
  prose and in identifiers: **"vertical tail"**, abbreviated **"v-tail"** where
  space requires it, and `vtail` as the code token. It matches the regulation
  (23.441/23.443), the schema (`vtail_loads`, `vtail_area_sqft`), the component
  key (`VTAIL`) and what the reports already print. **"Fin" is retired from
  identifiers** — before the sweep the split ran along an odd seam, with the
  *data* spelled `vtail_*` while the owners that place and load it were spelled
  `fin_*` (`fin_root`, `fin_root_waterline`, `FinRoot`), one thing under two
  names in the same call chain. The sweep landed with the 0.8.3 opening (#223)
  and is guarded:
  `tests/test_tail_geometry.py::test_no_fin_identifier_survives_or_returns`
  walks every production identifier; the only survivors are the two serialized
  field names `cy_beta_fin`/`cn_beta_fin` (a schema change, not a spelling
  fix), and English prose may still say "fin".
* **A fin is a single surface, and `SurfaceInput.symmetric` says so.** The flag
  is not decoration on a vertical tail: `wing_geometry.surface_properties` reads
  it for the area/span/AR bookkeeping (`total_area = 2·area`, `span = 2·ytip`),
  and `airloads.resolve_aero_surfaces` reads it as *the* predicate for "is this a
  lifting surface AIRLOADS analyses". A fin entered `symmetric: true` is
  therefore reported at twice its own area and span **and** issued a Schrenk
  symmetric spanwise lift distribution it does not have. Five shipped fixtures
  did exactly that until 2026-09-06 (#160); the guard is that WINGGEOM's reported
  fin area and span agree with the entered `vtail_area_sqft`/`vtail_span_in`,
  which catches the class by its effect rather than by the flag.
  **The fuselage-top branch has a body datum (2026-08-16, closing the T-8a
  finding).** With a fuselage outline present the branch is
  `z_centre(x_fin) + height(x_fin)/2` — the section-centre line
  (`derived_geometry.fuselage_centreline`, note 24 R-4, itself defaulted from
  the body-drag waterline and marked assumed) plus half the **local** body
  height, both at the fin's `xv25` — so the fin sits on the tail cone's own
  top. The formula it replaced, `root_waterline_z + fuselage_height/2`, read
  the **wing** root as the body centreline (the substitution the body-drag row
  of the table above refuses for D-1) and on the three high-wing outline
  fixtures stacked half a body above the real top (the ATR fixture 223.15 →
  191.17 in; `cessna_210`'s lateral `p_dot` came down ~24 %). It survives
  only as the no-outline fallback, and its note now names the substitution it
  makes. A pointed tail cone (zero local height at `x_fin`) states no top, so
  the outline branch declines and the fallback answers.
* **A v-tail station stores its root in `z` and its span in `y`.** The airplane
  waterline is composed by `export/coordinates.tail_station_to_airplane`, which
  is the only place the two are added. Reading a fin station's `z` as its
  waterline gives the root for every station on the surface.
* **The spanwise tail deck supersedes the fuselage deck's point tail-load
  station** (GID 1001 band) in any combined-airframe sum — apply one
  representation, never both. Stated in the deck's own `$` header.
* **A control surface's load enters its parent surface one of two ways, and the
  deck says which** (plan 09 T6, 2026-08-13). `"smeared"`: the control load is
  inside the spanwise distribution, because `LT50` *is* the camber/elevator load
  and it is spread with the rest. `"discrete"`: it leaves the strips and enters
  at the hinge stations, with the hinge-moment couple at the actuator. The load
  itself is **SELECT's** (`elevator_load` / `load_on_rudder`, oracle-locked) where
  the condition publishes one and derived from TAILDIST's aft-of-hinge block —
  marked — where it does not. Selecting `"discrete"` without hinge and actuator
  span stations **raises**: a silent fall back would report a localized load path
  the deck does not contain.
* **The hinge moment is on a third of the aft-of-hinge chord.** TAILDIST's net
  trailing-edge pressure is identically zero, so the block aft of the hinge line
  is always a triangle and its centroid is closed-form. `HM = L_cs · c_e/3` is
  the suite's first hinge-moment output, and the actuator reacts `−HM`, which is
  what makes hinge torsion plus actuator couple equal the control load acting at
  its **own** centre of pressure.
* **On a T-tail, the horizontal tail reaches the airplane through the fin, and
  the fin deck carries it at its tip node** (plan 09 T7, 2026-08-13). The
  transfer reference point is the **last v-tail `GRID`** — no new node — and the
  set is the concurrent balancing h-tail load at the fin case's own V-n point
  plus that point's h-tail inertia. It is the one load in a fin deck that is not
  in the fin's local frame: a vertical `Fz` and a pitching `Myy`, mapped by
  `coordinates.ttail_transfer_to_airplane`, never through the fin's side-force
  map. The pairing's roll is zero — a balancing condition is symmetric, so the
  h-tail's halves cancel about the centreline — and the transfer's `Mxx` carries
  what is not symmetric: the AC 23-9 induced rolling moment of the fin
  condition, and on `HTAIL UNSYM` the 23.427(a) case's net roll (design note 51
  §9). Yaw is zero (D-51.6). A conventional layout carries none of this, to the
  byte.

## 8. Flagged inconsistencies (2026-08-05 extraction — **all closed 2026-08-17**, backlog Pri 5)

1. ~~`tests/test_load_keys.py` does not exist~~ — written: asserts `LoadValue` key
   uniqueness within every `ConditionResult` across every registered module on every
   example project (the claim `load_keys.py` makes).
2. ~~`constants.py` cites 25.303 alone~~ — `constants.py` and `models/results.py` now cite
   "14 CFR 23.303 / 25.303", the phrasing of the SF authority `safety_factors.py`.
3. ~~`coordinates.py` module-level default undocumented~~ — already carries the explicit
   back-compat comment at `IMPERIAL`.
4. ~~three partially-shared SI factor maps in `units.py`~~ — consolidated under one owner,
   `units.HUMAN_SI` (§7 row); the six tables are views of it and drift-guarded.

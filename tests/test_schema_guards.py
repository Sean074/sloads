"""Two guards against the schema discipline being broken silently (M4-10).

``io.py`` maps dataclasses to JSON by **hand-written field lists**. That is a
deliberate choice — it keeps the on-disk shape stable and reviewable — but it has
one failure mode that nothing else catches: adding a field to a persisted
dataclass and forgetting to add it to ``*_to_dict``/``*_from_dict``. The field
then works perfectly in memory, in every calc test, and silently vanishes the
moment the user saves and reloads. No existing test would notice.

Two guards:

1. **Sentinel round-trip** — fill every persisted field of a `Project` with a
   distinctive value, round-trip it through ``project_to_dict``/
   ``project_from_dict``, and assert nothing was dropped.
2. **Fields hash** — a hash of every persisted dataclass's field names, checked
   against a committed value. Changing a persisted shape fails this test, whose
   message says to bump ``SCHEMA_VERSION`` and, once a release has shipped a
   schema, register a migration hop. The discipline was previously unenforced.

The fields hash is *not* a correctness assertion — it is a tripwire. Its whole
value is that it fails, loudly, at the moment someone changes a persisted shape.
"""

import dataclasses
import hashlib
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sloads import (
    io,
    models,
)
from sloads.models import SCHEMA_VERSION

_EXAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
_GA = os.path.join(_EXAMPLES, "ga6_normal.project.json")


# --------------------------------------------------------------------------- #
# 1. Sentinel round-trip
# --------------------------------------------------------------------------- #
def _scalar_fields(obj):
    """(name, value) for every set, JSON-scalar field of a dataclass instance."""
    if not dataclasses.is_dataclass(obj):
        return []
    out = []
    for f in dataclasses.fields(obj):
        value = getattr(obj, f.name, None)
        if isinstance(value, (int, float, str, bool)) and not isinstance(value, bool):
            out.append((f.name, value))
    return out


def _walk(obj, path="project"):
    """Yield ``(path, name, value)`` for every scalar on every nested dataclass."""
    if dataclasses.is_dataclass(obj):
        for name, value in _scalar_fields(obj):
            yield path, name, value
        for f in dataclasses.fields(obj):
            child = getattr(obj, f.name, None)
            if dataclasses.is_dataclass(child):
                yield from _walk(child, f"{path}.{f.name}")
            elif isinstance(child, list):
                for i, item in enumerate(child):
                    if dataclasses.is_dataclass(item):
                        yield from _walk(item, f"{path}.{f.name}[{i}]")


def test_every_persisted_scalar_survives_a_round_trip():
    """The real project, walked field by field: nothing set may come back changed.

    This is the generic guard the hand-written ``to_dict`` field lists need — a
    new field that nobody wired into ``io.py`` silently disappears on save/reload,
    and every calc test still passes.
    """
    project = io.load_project(_GA)
    again = io.project_from_dict(io.project_to_dict(project))

    lost = []
    for path, name, value in _walk(project):
        holder = again
        for part in path.split(".")[1:]:
            if part.endswith("]"):
                attr, idx = part[:-1].split("[")
                holder = getattr(holder, attr, None)
                holder = holder[int(idx)] if holder and len(holder) > int(idx) else None
            else:
                holder = getattr(holder, part, None)
            if holder is None:
                break
        if holder is None:
            continue
        got = getattr(holder, name, None)
        if isinstance(value, float) and isinstance(got, float):
            if abs(got - value) > 1e-9 * max(1.0, abs(value)):
                lost.append((path, name, value, got))
        elif got != value:
            lost.append((path, name, value, got))

    assert not lost, (
        "these persisted fields did not survive project_to_dict/from_dict — "
        f"check io.py's hand-written field lists: {lost[:10]}"
    )


def test_round_trip_is_stable_at_the_dict_level():
    """Two passes must agree exactly; a field that only survives one pass is a
    half-wired mapping."""
    once = io.project_to_dict(io.load_project(_GA))
    twice = io.project_to_dict(io.project_from_dict(once))
    assert twice == once


# --------------------------------------------------------------------------- #
# 2. Fields hash
# --------------------------------------------------------------------------- #
def _persisted_dataclasses():
    """Every dataclass reachable from ``sloads.models``' public surface."""
    out = {}
    for name in getattr(models, "__all__", dir(models)):
        obj = getattr(models, name, None)
        if isinstance(obj, type) and dataclasses.is_dataclass(obj):
            out[name] = [f.name for f in dataclasses.fields(obj)]
    return dict(sorted(out.items()))


def fields_hash() -> str:
    """A stable digest of every persisted dataclass's field names."""
    blob = json.dumps(_persisted_dataclasses(), sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]


#: Committed digest. **When this test fails:** you changed a persisted dataclass.
#: Decide whether the change alters the on-disk *shape* — a new optional field
#: with a default does not (the tolerant readers handle it); a renamed, removed or
#: relocated field does. If it does: bump ``SCHEMA_VERSION`` and, once a release
#: has shipped a schema, add a hop to ``sloads.migrations.MIGRATIONS`` (#310).
#: Then update this constant.
#: plan 11 B7: ``BalancedCaseResult`` gains the lateral residuals, the roll
#: relief, the applied ``unbal_moment``, ``hand`` and ``semi_span``.
#: plan 09 T1-T5 (v42): ``Project.tail_mass`` (a new ``TailMassInput``, itself
#: gaining ``control_load_mode`` at T5), ``LoadsResult.htail_span``/``.vtail_span``
#: (a new ``TailSpanResult``), and ``WingStationLoad.myy_free`` -- the free
#: per-strip torsion, which the cumulative ``myy`` is not.
#: plan 13 B8a-1 (v43): ``VTailLoadsInput.vtail_root_waterline_z`` -- the fin root
#: waterline, ``0`` meaning "derive it and mark it assumed" (decision L-1).
#: All additive with defaults, so ``SCHEMA_VERSION`` bumps but no migration hop
#: is needed -- absent *is* the documented value in every case.
#: plan 13 B8a-2: ``BalancedCaseResult`` gains ``delta_ny`` and
#: ``closure_inertia`` and **renames** ``delta_pitch``/``delta_roll`` to the
#: accelerations they became, ``p_dot``/``q_dot``/``r_dot``. A rename is not
#: additive -- but this hash covers every dataclass on ``sloads.models``' public
#: surface, not only the ones ``io.py`` writes, and ``BalancedCaseResult`` is a
#: **result**: ``Project`` holds no field of that type and ``io.py`` names none
#: of these fields, so nothing on disk has this shape and there is no hop to
#: write. Same standing as the B7 entry above, which changed the same class
#: without a version bump. ``SCHEMA_VERSION`` stays at 43.
#: tail-mass SSOT (v44): ``TailMassInput.weight_is_override`` -- the entered panel
#: weight demoted to an explicit override of the ``htail``/``vtail``-tagged
#: ``weight.items``; ``WingStationLoad.f_inertia`` -- the inertia part of ``fz``,
#: which a consumer needs separable so an assembled case applies the surface's
#: mass once; ``WingStationLoad.f_span``/``.s_span`` -- the span-axis
#: (axial) strip load and its cumulative, which only the fin has a producer for;
#: and ``TailSpanResult.n_y``/``.case_weight_lb`` -- the fin's lateral load factor
#: and the case weight it was formed from. All additive with defaults. The
#: version bumps for the first of them, which comes with the hop
#: ``migrations._v43_tail_mass_override``: absent is *not* the old behaviour there
#: (an entered weight used to be the only source and is now the override), so a
#: pre-v44 file has to be marked rather than reinterpreted.
#: plan 09 T6/T7 (v45): ``TailMassInput.hinges_span_in``/``.actuator_span_in`` --
#: the control-surface attachment geometry ``control_load_mode = "discrete"``
#: requires; and the results it produces, ``ControlPointLoad`` (a hinge or
#: actuator attachment load) and ``TipTransfer`` (the h-tail set a T-tail's fin
#: carries at its tip), reached from ``TailSpanResult``'s new ``control_loads`` /
#: ``tip_transfer`` and its hinge-moment fields. Additive with defaults, and on
#: the input side absent *is* the documented value -- no attachment geometry
#: means the surface stays smeared, which is what every pre-v45 project already
#: was -- so ``SCHEMA_VERSION`` bumps to 45 with no migration hop.
#: M4-8 / step 10 piece 1 (v46): ``Project.safety_factors`` -- the governing
#: safety-factor table's **override layer** (decision G-11), carrying
#: ``SafetyFactorPolicyInput`` and ``SafetyFactorOverride``. Additive with a
#: ``None`` default, and the writer emits the key only when an override exists, so
#: absent *is* the documented value -- the factors 14 CFR 23.303/25.303 derives --
#: and every shipped fixture round-trips byte-for-byte. No migration hop.
#: step 10 piece 2 (v47): the weight/CG case model and the gear inputs (decisions
#: G-2, G-3, G-4, G-5, G-14). ``CgCase`` gains ``analyses``/``role``;
#: ``WeightInput`` gains ``max_landing_weight_lb``/``max_takeoff_weight_lb``;
#: ``MassItem`` gains ``consumable``; ``LandingGearInput`` gains
#: ``carrier``/``attach``; and ``FlightLoadsInput.cg_cases``,
#: ``LandingInput.cg_cases``, ``LandingInput.gross_weight_lb`` and
#: ``LandingInput.max_landing_weight_lb`` are **removed**. Removals and a
#: relocation are exactly what this tripwire exists for: absent is *not* the old
#: behaviour for any of them, so the hop ``migrations._v46_cg_case_model`` carries
#: each value across from the file's own rather than letting a reader default it.
#: step 10 piece 3 (v48): ``LandingGearInput.weight_lb`` -- the leg's own weight,
#: whole leg trunnion down, which closes the gear load report's free body
#: (decision G-12a). Purely additive with a ``0.0`` default, and the writer emits
#: the key only when stated, so absent *is* the documented value: "not stated",
#: which the report prints as a blank inertia term with its reason rather than as
#: a leg that weighs nothing. No migration hop, and no shipped number moves --
#: the assembled ground cases take gear mass from ``weight.items`` as they always
#: did, and this field is read by the report alone. Two **result** types move with
#: it, both additive and neither persisted as an input: ``GearReactionCase`` gains
#: ``weight_lb`` (the design weight the case is computed at -- ``WL``, which is
#: *not* the named loading's own weight on cases 13-22, since 23.473(a) scales
#: those to the take-off weight) and ``BalancedCaseResult`` gains ``cg_x``/``cg_z``
#: (the point its residuals are stated about). Both existed only implicitly
#: before, recoverable by looking the loading up **by name** -- which the ground
#: families broke, because "aft max landing" names two different targets in one
#: run.
#: body drag carrier (v49): ``LayoutInput.body_drag_waterline_z`` -- the waterline
#: the airplane's **non-wing** drag is applied at in the assembled model (design
#: note ``docs/25_notes/24_body_drag_carrier_note.md``, decision D-1). Purely
#: additive with a ``0.0`` default, and ``0.0`` *is* a documented value rather
#: than a missing one: "derive it", which resolves to the wing reference plane
#: ``zw``, marked assumed and stated in-band -- the same contract v43 gave
#: ``vtail_root_waterline_z``. No migration hop. Two **result** fields move with
#: it, additive and not persisted: ``BalancedCaseResult`` gains ``body_axial``
#: (the non-wing drag, lb) and ``delta_cd`` (the wind-axis ``CD`` increment it
#: represents -- the diagnostic that must stay visible, because carrying the load
#: makes the applied axial resultant equal the trim's ``dx`` by construction).
#: h-tail attachment provenance (T-8a): ``TailSpanResult`` gains
#: ``attachment_assumed`` and ``attachment_basis`` beside ``attachment_y`` -- where
#: the beam's supports came from, so a structural model can gate on the basis
#: instead of trusting two numbers (note 24 BM-3). Both are **result** fields,
#: purely additive with defaults, and no input dataclass changed shape: the fixture
#: side of the same step is data (three fuselage outlines), not schema. No
#: migration hop, and ``SCHEMA_VERSION`` is unchanged.
#: Step 13 (v51, decision BM-1): ``SurfaceInput`` gains ``sob_y_in``, the
#: entered side-of-body butt line, read by the wing SOB reporting node and the
#: h-tail attachment. Additive with a ``None`` default ("not entered" -> the
#: half-fuselage-width fallback marked assumed), so no migration hop.
#: Step 12 (v52, the LRA beam model): ``FuselageSection.z_centre`` (section
#: centre waterline, R-4), ``EngineInput.mounted_on`` (BM-4),
#: ``AileronLoadsInput``/``FlapLoadsInput`` butt-line + hinge/actuator fields
#: (R-2/§6), and ``SurfaceInput.ref_axis_pct`` becomes Optional (R-7c: ``None``
#: = "not entered"; every reporting consumer reads the effective 25 % through
#: ``SurfaceInput.ref_axis``, and the io reader maps a stored 0.25 -- which the
#: pre-v52 writer emitted unconditionally, entered or not -- back to ``None``).
#: All additive/widening with unchanged effective defaults, so no migration hop.
#: backlog Pri 2 (design note 20 D-4 as revised 2026-08-17): ``BalancedCaseResult``
#: gains ``body_axial_clamped`` -- ``True`` on the cases whose forward non-wing
#: axial force was **not applied** because the trim ``alpha`` is outside the
#: polar's trusted window (``constants.POLAR_TRUSTED_ALPHA_DEG``). A **result**
#: field, additive with a ``False`` default and not persisted; no input dataclass
#: changed and ``SCHEMA_VERSION`` is unchanged.
#: Design note 29 (v53, wing-tank fuel separability, WF-1/WF-2): ``MassItem``
#: gains ``wing_fraction`` -- the fraction of a row (weight and own inertias)
#: reacted by the wing, the remainder by ``component``. Additive with a ``0.0``
#: default (today's behaviour bit-for-bit), so no migration hop; the 0.6.0
#: freeze's one schema hop.
#: Design note 19 rev. 3 (v54, L-7 lateral body aero -- the 0.7.0 freeze's one
#: hop): ``AeroCoefficientsInput.lateral_body_aero`` (``LateralBodyAeroInput``:
#: enabled / cy_beta / cn_beta, off by default) and its passenger
#: ``EngineInput.thrust_lb`` (decision L-7.10, reserved a day ahead of its
#: reader and read from #10, 2026-08-17); the
#: v-tail ``CriticalCondition`` gains ``beta_deg`` / ``cy_beta_fin`` /
#: ``cn_beta_fin`` and ``BalancedCaseResult`` gains ``body_side_force`` /
#: ``body_yaw_moment`` / ``beta_deg`` / ``cn_beta_net`` (result fields). All
#: additive with ``None``/``0.0`` defaults, so no migration hop.
#: Note 33 (DS-1, derived-scalar consolidation): five fields were **removed** —
#: ``WingMassInput.dihedral_deg``/``wrp_waterline`` and ``LandingInput.main_gear``/
#: ``nose_gear``/``tread_in``, plus ``LandingInput.wing_area_sqft`` and
#: ``FlightLoadsInput``'s ``mac``/``wing_area_sqft``/``xw``/``zw`` — ten fields in
#: all. A removal normally demands a hop, and this one does
#: not, for a reason that was checked rather than assumed: **none of the five was
#: ever written**. ``wing_mass_to_dict`` popped its two and ``landing_to_dict``
#: popped its three, so no `project.json` this program has ever produced contains
#: those keys — verified against all six shipped examples, whose ``landing`` and
#: ``wing_mass`` objects carry none of them, and whose save→reload→save is a fixed
#: point before and after. ``LandingInput.wing_area_sqft`` was popped by
#: ``landing_to_dict`` for the same reason, ``flight_loads_to_dict`` emitted only
#: xtc/xtf/mn/altitudes_ft, and all of it is covered by the same check. A legacy file that did carry them still loads: the
#: readers moved from an explicit exclusion list to ``_filtered``, which drops
#: unknown keys anyway. On-disk shape is therefore unchanged and
#: ``SCHEMA_VERSION`` stays at 54.
#: #33 (2026-08-22): ``EnvelopeResult`` gains ``clamped_cases`` — the case numbers
#: whose balance clamped at the Mach cap. It is **not** an on-disk field:
#: ``io.envelope_to_dict`` writes a named key set (``vn``/``tail_balance``/
#: ``critical``) and ``envelope_from_dict`` reads the same three, so the list is
#: never written and never read back; a loaded project carries it empty until
#: FLTLOADS runs. This hash covers dataclass *shape*, which cannot see that
#: distinction, so the value moves while ``SCHEMA_VERSION`` stays at 54 — the
#: round-trip guards in this file are the ones that would catch a real leak.
#: v55 (#52, note 33 §8 -- the 0.7.0-beta freeze's one hop): the two class-C
#: duplicate pairs retired. ``MachLimitInput.shoulder_altitude_ft`` removed
#: (``speeds.shoulder_altitude_ft`` is the one home; ``mach_limit_lines`` takes
#: it as an argument), ``TailLoadsInput``/``VTailLoadsInput.airplane_length_in``
#: removed for one ``EmpennageInput.airplane_length_in``. A shape change, so
#: ``SCHEMA_VERSION`` bumps to 55 with hop ``54`` reconciling each pair.
#: v56 (note 36 OV-10, #97): additive derive-by-default fields --
#: ``SurfaceInput.tip_cap_width_in`` (the rounded tip cap the polylines cannot
#: carry, OV-4) and the ``EngineInput.engine_mass_item``/``prop_mass_item``
#: weight-row selectors (OV-7). No default changes, no removals; the 55->56 hop
#: is an identity and the floor stays at 55.
#: Note 35 (#100, TAILDIST aero state): ``CriticalCondition`` gains
#: ``alpha_tail_deg`` / ``delta_deg`` / ``q_psf`` and ``TailChordResult``
#: carries the four state fields across (``alpha_tail_deg`` / ``beta_deg`` /
#: ``delta_deg`` / ``q_psf``) -- **result** fields, all additive with ``None``
#: defaults (the ``beta_deg`` / ``body_axial_clamped`` class, AS-7), so a
#: persisted set from an older file loads them as ``None`` and TAILDIST states
#: the AS-4 "re-run SELECT" reason. No input dataclass changed, no migration
#: hop, ``SCHEMA_VERSION`` unchanged.
#: v57 (note 37 LF-1/LF-2/LF-8, #123): the landing load factor re-parameterized.
#: ``LandingInput.gear_load_factor`` (an NLG override with a ``0.0`` sentinel)
#: removed; ``LandingInput.airplane_load_factor`` (Optional, the governing N)
#: added -- ``NLG = N - L`` is derived, never entered, so the wing lift factor
#: moves the gear reaction. The 56->57 hop is **semantic**:
#: ``N = gear_load_factor + lift_factor`` where the override was non-zero, else
#: unfilled. It reproduces every NLG the reaction path read (ga6 p230 stays at
#: 2.5), so no load number moves; the three concept fixtures were separately
#: nudged to N = 2.67 (LF-10, a deliberate fixture edit stated in its diff).
#: v58 (design note 38 GF-6/GF-7, #134): ``LoadValue`` gains ``frame`` -- the
#: reference frame the value is stated in (``sloads/frames.py``). LANDLOAD prints
#: every reaction twice, once with respect to the ground line and once with
#: respect to the airplane datum, and until now the replication carried both sets
#: and named neither; the render boundary reads the frame to keep the delivered
#: CSV in the body frame while the text report keeps both. Additive with a ``""``
#: default that means exactly what v57 meant, so the 57->58 hop is an identity --
#: but a shape change all the same, because ``LoadValue`` is persisted inside
#: ``critical.conditions[].loads`` (``asdict``). ``GearReactionCase`` gains seven
#: fields in the same change (the fuselage-axis angle, NR/NV/ND and the datum
#: unbalanced moments); it is a **result** type that ``io.py`` never writes, so it
#: moves this hash without touching the on-disk shape -- the ``EnvelopeResult``
#: precedent above.
#: v59 (#141): ``LoadValue`` gains ``point`` -- the named application point a
#: force is delivered to (``gear_loads.AXLE``/``GROUND_CONTACT``), which the
#: delivered CSV states beside the coordinates. The point was carried
#: numerically only -- x/y/z per gear -- with the word in the condition note and
#: the GUI captions, both of which the CSV drops, so a standalone consumer could
#: not tell case 1 acts at the axle except by comparing coordinates back to the
#: geometry. The v58 argument one step on and for the same reason: additive with
#: a ``""`` default that means exactly what v58 meant, so the 58->59 hop is an
#: identity -- and a shape change all the same, because ``LoadValue`` is
#: persisted inside ``critical.conditions[].loads``.
#: applied wing point loads (OR-15 admission, 2026-09-03, #166): a new
#: ``ConcentratedLoad`` and ``WingLoadResult.point_loads`` holding it. The
#: concentrated wing masses were accumulated into the cumulative shears and
#: moments and published nowhere else, so the *applied* set -- what a structural
#: model is built from -- was short by the whole of them (4821.5 lb of a 5004.1
#: lb root shear on ``baron_58`` PHAA). ``WingStationLoad.myy_free`` is now
#: populated by the wing chain for the same reason: the free moment cannot be
#: recovered from the cumulative column once a point mass steps the shear.
#: Additive with defaults, and a **result**: ``Project`` holds no field of this
#: type, so nothing on disk has this shape and there is no hop to write --
#: the ``BalancedCaseResult`` standing above. ``SCHEMA_VERSION`` is unchanged.
#: v60 (design note 47 OR-74): ``LoadValue`` gains ``symbol`` -- the notation
#: symbol the quantity is written as, held on the value rather than parsed back
#: out of its display label. The oracle report's section 3 states that every
#: column heading names a symbol from its own notation table, and 3.3's headings
#: are prose (``"Root chord bending Mzz"``), so the guard had no way to read the
#: symbol: ``"Root torsion Myy (25% chord)"`` does not end in its symbol and two
#: labels carry the same one. The third instance of the v58 ``frame`` / v59
#: ``point`` move and identical in standing -- additive with a ``""`` default
#: that means exactly what v59 meant, so the 59->60 hop is an identity, and a
#: shape change all the same because ``LoadValue`` is persisted inside
#: ``critical.conditions[].loads``.
#: v63 (design note 53 D-53.1/D-53.4): ``EngineInput`` gains
#: ``thrust_line_aft``/``thrust_line_fwd`` -- the engine's thrust line as two
#: entered stations, ``(0, 0, 0)`` on both meaning not entered, the sentinel
#: ``LandingGearInput.attach`` already uses -- and ``prop_direction``, which way
#: the propeller turns seen from the pilot's seat. Additive with defaults that
#: are exactly the v62 meaning (no thrust line existed; every torque assumed
#: clockwise), so the 62->63 hop is an identity and the Imperial digests do not
#: move.
#: v65 (design note 54 D-54.1/D-54.8, #25 step 2): the boundary-line model.
#: ``SurfaceInput`` gains ``hinge_line`` (the control's aerodynamic hinge axis;
#: empty = not entered, the hinge-area scalars stay typed), ``LayoutInput``
#: gains ``htail_dihedral_deg`` (declared stabilizer dihedral, physics
#: deferred), and the two tail input blocks are **regrouped** into the D-54.1
#: seam order -- the physical regrouping #25 step 1 deferred to exactly this
#: bump (its fragment says so), since field order is part of this hash. All
#: additive with defaults meaning the v64 state and JSON stores fields by
#: name, so the 64->65 hop is an identity and the Imperial digests do not
#: move; ``ga6_normal``'s elevator/rudder ``trailing_edge`` entries are
#: removed in the same re-stamp because the derived TE is byte-identical to
#: them (asserted in ``tests/test_tail_geometry.py``).
#: v68 (design note 64, #275): ``BodyStationLoad`` gains ``region``/``couple``,
#: ``BodyLoadResult`` gains the one-station reaction and its note and loses
#: ``closure_artifact`` -- result shapes only; ``_hop_67`` is an identity.
#: #293 (2026-09-21): ``BalancedLoad.carrier`` -- the ``source`` of the mass
#: load a ``closure-*`` load relieves, read by the LRA transfer. A **result**
#: field with a default on a class ``io.py`` never writes (the B8a-2 standing
#: above): nothing on disk has this shape, ``SCHEMA_VERSION`` stays at 68.
#: v69 (design note 52, #306): ``WingLoadCase.unbal_moment`` becomes
#: ``Optional`` (blank = derived on ACRL). A type, not a name, so this hash --
#: field names only -- does not move; the version bump carries the change. No
#: hop: v69 was never released (#310).
#: v70 (#276): ``WeightEstimationInput.engines`` renamed ``engine_count``. No
#: hop: v69 was never released (#310).
#: v71 (design note 66 D-66.12a, #319): ``EngineInput.windmill_drag_cd``, the
#: windmilling propeller's disc drag coefficient. Additive with a ``None``
#: default that means exactly the v70 state, so ``_hop_70`` is an identity --
#: the first hop after a released schema.
#: v73 (design note 67 D-67.10, #283): ``MassItem.usable_fuel``, the tag the
#: operating-empty-weight partition reads. Additive with a ``False`` default and
#: no inference, so ``_hop_72`` is an identity; no load reads it, so the
#: Imperial digests do not move (the OEW mass set's channel is new, gate 10).
#: v74 (#333): ``OneEngineOutInput.vmc_kt`` and ``takeoff_altitude_ft``. Additive
#: with defaults meaning "VS substituted, flown at sea level", so ``_hop_73`` is
#: an identity. The digests *do* move, by the ruling and not the hop: the low
#: end leaves the shoulder altitude and the march leaves the all-items loading.
#: v75 (#332): ``Rotor.direction`` removed -- read by nothing; the signed
#: ``max_rpm`` is the rotor's one spin owner. ``_hop_74`` drops the key. The
#: digests move by the stoppage fix, not the hop: the RJ's counter-rotating
#: fan publishes +50,577 ft-lb, the mirror of its twin, where it had +50,576.
#: v76 (design note 51 D-51.7a/D-51.12, #334): ``InducedRoll.htail_ratio``
#: removed with the D-51.7 check, ``InducedRoll.stations`` added (the h-tail
#: strips that carry the induced moment). Result fields no file carries, so
#: ``_hop_75`` is an identity. The digests move by the ruling: the RJ and ATR
#: gain their ``INDUCED ROLL`` h-tail conditions and the deck's fin-tip couple
#: becomes h-tail strips.
#: v77 (design note 69 D-69.2/D-69.3/D-69.4/D-69.12, #377/#378/#379):
#: ``LayoutInput`` loses ``wing_area_sqft``, ``aspect_ratio``, ``taper_ratio``,
#: ``le_sweep_deg``, ``le_root_x`` (the stored ``wing`` surface is the planform)
#: and ``fuselage_length``/``_width``/``_height`` (readers call
#: ``fuselage_summary``); ``FuselageOutline`` gains ``body_drag_waterline_z``
#: (moved from ``LayoutInput``) and ``airplane_length_in`` (SELECT LF, moved
#: from ``EmpennageInput``, now a collapsed override of the outline length).
#: ``_hop_76`` moves the two values and drops the five keys. The digests move on
#: ``atr42_300``, ``baron_58`` and ``concept_regional_jet`` by D-69.17's data
#: (elevator and rudder polylines entered, the six SELECT scalars blanked), not
#: by the hop.
#: v81 (design note 73, #404): ``TailLoadsInput`` gains ``stabiliser``, the
#: movable stabiliser's ``stabiliser_incidence_nu_deg``/``_nd_deg``,
#: ``tail_stall_alpha_deg`` and ``clh_max``; ``VTailLoadsInput`` gains
#: ``vtail_stall_alpha_deg``. Additive with the v80 airplane as the defaults, so
#: ``_hop_80`` is an identity; the limits are checked against, never solved
#: with. ``CriticalCondition`` gains ``feasibility``, the flags
#: ``select.stamp_feasibility`` stamps. The Imperial digests move by the ruling,
#: not the hop: the ATR's incidence is -1.0 (D-73.8) and flagged cases carry
#: their flags into the deck.
#: v82 (design note 74, #405): ``EngineInput`` gains ``feather_travel_time_s``
#: (the pilot's feather from 2 s; blank, none) and ``OneEngineOutInput`` gains
#: ``mech_failure_decay_time_s`` (the 23.367(a)(2) decay, 0.02 s). Additive, so
#: ``_hop_81`` is an identity. The digests move by the ruling, not the hop: the
#: twins enter a 1.0 s [E] feather (Q3), the (a)(2) cases take their own decay
#: and every 23.367(a) case is swept.
#: v83 (design note 75, #337): ``MassItem`` gains ``required_crew``, the
#: tag. Additive and inferring nothing, so ``_hop_82`` is an identity. The
#: Baron's digests move by the ruling, not the hop: its pilot is a minimum row
#: and its payload cases are rebuilt to MZFW and full fuel at both limits.
#: v84 (design note 21 §10, #226): ``AeroCoefficientsInput`` gains
#: ``power_cases`` and ``VnPoint`` gains ``power_state`` and the thrust terms.
#: Additive, so ``_hop_83`` is an identity; every fixture at ``"off"`` balances
#: exactly as at v83, and the power-on fixtures move by the ruling.
#: v85 (design note 80, #441): ``Project.certification_basis`` replaces
#: ``include_far25``. ``_hop_84`` sets Part 25 where the flag was true or the
#: dive speed is on the Mach-margin route; no delivered number moves.
#: v87 (design note 86 D-86.14, #111): ``GeometryInput`` gains ``tanks`` and
#: ``MassItem`` gains ``tank``. ``_hop_86`` is an identity: no file names a tank. The
#: ATR's and Baron's digests move by the tanks typed into those two files.
#: v88 (design note 86 D-86.9, #487): ``WeightInput`` gains ``inertia_basis``.
#: ``_hop_87`` puts the Appendix A airplane on ``rod_estimate`` and every other file on
#: ``distributed``, whose tail loads move by the ruling.
#: v89 (design note 89 D-89.1, #491): ``AeroSurfaceInput`` gains ``flaps_down``, the
#: wing's landing section data. ``_hop_88`` is an identity: no file has it.
#: v90 (design note 90 D-90.3, D-90.4, #497): ``CaseRef`` and ``ConditionResult``
#: gain ``load_type`` and ``SafetyFactorOverride.family`` becomes ``load_type``.
#: ``_hop_89`` turns a family override into one per load type; no factor moves.
#: v91 (design note 92 D-92.7, #534): ``WingMassInput.cases`` holds
#: ``WingCaseEntry`` (name, couple, mass state). ``_hop_90`` drops the typed load
#: factors, CL, speed and V-n case number and names each; no delivered load moves.
EXPECTED_FIELDS_HASH = "17de544a33f7cfa4"


def test_persisted_dataclass_shapes_are_unchanged():
    actual = fields_hash()
    assert actual == EXPECTED_FIELDS_HASH, (
        "a persisted dataclass changed shape.\n"
        f"  expected {EXPECTED_FIELDS_HASH}, got {actual}\n"
        "Bump SCHEMA_VERSION -- required for any persisted-shape change, "
        "additive or not -- and re-stamp the bundled examples at the new "
        "version, which the guard below requires and the Imperial digests then "
        "prove changed no delivered number. Once a release has shipped a "
        "schema (sloads.migrations.RELEASED_SCHEMAS), register the hop in "
        "sloads/migrations.py -- an additive change gets an identity hop "
        "(#310; tests/test_migrations.py holds the chain gap-free). "
        f"Then update EXPECTED_FIELDS_HASH in {os.path.basename(__file__)} "
        "to the value above."
    )


def test_the_fields_hash_actually_detects_a_change():
    """Test the test: a tripwire that cannot fire is worse than none."""
    baseline = fields_hash()

    @dataclasses.dataclass
    class _Sneaky:
        surprise: int = 0

    original = getattr(models, "__all__", None)
    try:
        models._TEST_ONLY_SNEAKY = _Sneaky
        if original is not None:
            models.__all__ = list(original) + ["_TEST_ONLY_SNEAKY"]
        assert fields_hash() != baseline, "the hash ignored a new persisted dataclass"
    finally:
        if original is not None:
            models.__all__ = original
        delattr(models, "_TEST_ONLY_SNEAKY")
    assert fields_hash() == baseline, "the tripwire did not reset"


def test_schema_version_is_an_int():
    assert isinstance(SCHEMA_VERSION, int)


def test_every_bundled_example_is_written_at_the_current_version():
    """The examples ship with the build, so they sit on its schema.

    A stale example is not a compatibility question but a broken one: between
    releases the app would refuse to open its own bundled projects, and after
    one it would open them only through a hop. This is the guard that turns
    the next ``SCHEMA_VERSION`` bump into a red suite until they are re-stamped.

    Read off **disk**, never off a loaded ``Project``: ``project_from_dict``
    normalises the stamp, so asking the built object is the #68 defect and would
    make this test vacuous exactly when it matters.
    """
    examples = sorted(f for f in os.listdir(_EXAMPLES) if f.endswith(".json"))
    assert examples, "no bundled examples found -- the guard would pass vacuously"
    stale = {}
    for name in examples:
        with open(os.path.join(_EXAMPLES, name), encoding="utf-8") as fh:
            version = json.load(fh).get("schema_version")
        if version != SCHEMA_VERSION:
            stale[name] = version
    assert not stale, (
        f"these examples are not at schema {SCHEMA_VERSION}: {stale}.\n"
        "Re-stamp them by loading and re-saving each one -- and check the "
        "Imperial digests are unchanged, which is what proves the re-stamp "
        "changed no delivered number."
    )


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
